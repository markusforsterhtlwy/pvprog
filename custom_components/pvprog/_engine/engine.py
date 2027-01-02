"""One-minute physical calculation, integrated into 15-minute output intervals."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pvlib

from . import __version__
from .config import Config
from .horizon import horizon_angles
from .radiation_calibration import calibration_factors, released_sun
from .weather import HYBRID_MODEL, ICON_MODEL, MODEL, Weather, minute_weather, radiation_segments


def utc_timestamp(value) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        raise ValueError("Zeitpunkt benötigt eine Zeitzone, z. B. +01:00 oder Z")
    return timestamp.tz_convert("UTC")


def integrate_energy(intervals: list[dict], start, end) -> float:
    """Integrate mean AC power, clipping intervals at calendar/window boundaries."""
    start, end = utc_timestamp(start), utc_timestamp(end)
    total = 0.0
    for row in intervals:
        left = max(start, utc_timestamp(row["start"]))
        right = min(end, utc_timestamp(row["end"]))
        if right > left:
            total += row["power_w"] * (right - left).total_seconds() / 3_600_000
    return total


def summarize(intervals: list[dict], start, tz: str, today_intervals=()) -> dict:
    start = utc_timestamp(start)
    local_day = start.tz_convert(tz).normalize()
    # DateOffset follows local calendar days, including 23/25-hour DST days.
    tomorrow = local_day + pd.DateOffset(days=1)
    day_after = local_day + pd.DateOffset(days=2)
    tomorrow_complete = utc_timestamp(intervals[-1]["end"]) >= day_after
    end = utc_timestamp(intervals[-1]["end"])
    remaining = today_intervals or intervals
    remaining_complete = utc_timestamp(remaining[-1]["end"]) >= tomorrow
    peak = max(intervals, key=lambda row: row["power_w"])
    result = {
        "as_of": start.isoformat(),
        "forecast_power_w": intervals[0]["power_w"],
        "energy_next_hour_kwh": round(
            integrate_energy(intervals, start, start + pd.Timedelta(hours=1)), 6
        ),
        "energy_remaining_today_kwh": (
            round(integrate_energy(remaining, start, tomorrow), 6) if remaining_complete else None
        ),
        "energy_tomorrow_kwh": (
            round(integrate_energy(intervals, tomorrow, day_after), 6)
            if tomorrow_complete
            else None
        ),
        "tomorrow_complete": tomorrow_complete,
        "energy_next_24h_kwh": round(
            integrate_energy(intervals, start, start + pd.Timedelta(hours=24)), 6
        )
        if end >= start + pd.Timedelta(hours=24)
        else None,
        "energy_next_48h_kwh": round(
            integrate_energy(intervals, start, start + pd.Timedelta(hours=48)), 6
        )
        if end >= start + pd.Timedelta(hours=48)
        else None,
        "energy_forecast_kwh": round(integrate_energy(intervals, start, end), 6),
        "energy_today_kwh": (
            round(integrate_energy(today_intervals, local_day, tomorrow), 6)
            if today_intervals
            and utc_timestamp(today_intervals[0]["start"]) <= local_day
            and utc_timestamp(today_intervals[-1]["end"]) >= tomorrow
            else None
        ),
        "peak_power_w": peak["power_w"],
        "peak_interval_start": peak["start"],
    }
    for offset in range(2, 7):
        left = local_day + pd.DateOffset(days=offset)
        right = local_day + pd.DateOffset(days=offset + 1)
        result[f"energy_day_{offset}_kwh"] = (
            round(integrate_energy(intervals, left, right), 6) if end >= right else None
        )
    return result


def calculate_forecast(
    config: Config,
    weather: Weather,
    *,
    start,
    base_horizon=(),
    horizon_metadata=None,
    generated_at=None,
    include_today=False,
    diagnostics=False,
) -> dict:
    start = utc_timestamp(start)
    today_start = start.tz_convert(config.site.timezone).normalize().tz_convert("UTC")
    today_end = (today_start.tz_convert(config.site.timezone) + pd.DateOffset(days=1)).tz_convert(
        "UTC"
    )
    if include_today and start != start.floor("min"):
        raise ValueError("Ganztagesprognose benötigt einen Start auf einer vollen Minute")
    offset = int((start - today_start).total_seconds() // 60) if include_today else 0
    calculation_start = today_start if include_today else start
    forecast_minutes = config.forecast_days * 24 * 60
    today_minutes = int((today_end - today_start).total_seconds() / 60)
    calculation_minutes = max(offset + forecast_minutes, today_minutes if include_today else 0)
    times = pd.date_range(
        calculation_start + pd.Timedelta(seconds=30), periods=calculation_minutes, freq="min"
    )
    met = minute_weather(weather, times)
    dc = {}
    visibility = {}
    diagnostic_minutes = {}
    warnings = [
        (
            "Strahlungsmittel gelten konstant für ihr jeweiliges 15-/60-Minuten-Intervall."
            if weather.model == HYBRID_MODEL
            else "Stündliche Strahlungsmittel werden innerhalb der Stunde konstant angesetzt; "
            "keine eigenständige 15-Minuten-Wettervorhersage."
        ),
        "Diffuse Horizontkorrektur ist eine Näherung; keine elektrische Teilverschattung.",
    ]
    if weather.model == MODEL:
        warnings.append(
            "GeoSphere Seamless kombiniert C-LAEF und ECMWF; der Anbieter bestimmt den Übergang. "
            "Die Unsicherheit nimmt mit dem Vorhersageabstand zu."
        )
    if include_today:
        warnings.append(
            "Ertrag heute enthält modellierte vergangene Stunden; keine Ist-Produktion."
        )
    if weather.model == HYBRID_MODEL:
        warnings.append(
            "ICON-D2-Strahlung: Viertelstundenmittel, soweit verfügbar; sonst GeoSphere. "
            "Temperatur und Wind bleiben aus GeoSphere Seamless; Bewölkung separat gekennzeichnet."
        )
        if weather.icon_status == "fallback":
            warnings.append("ICON-D2 nicht verfügbar; vollständiger Rückfall auf GeoSphere.")
    if horizon_metadata and horizon_metadata.get("warning"):
        warnings.append(horizon_metadata["warning"])
    grid_azimuth = np.arange(0, 360, 0.25)
    for array in config.arrays:
        supplied = base_horizon[array.id] if isinstance(base_horizon, dict) else base_horizon
        observer = (horizon_metadata or {}).get("observers", {}).get(array.id, {})
        location = pvlib.location.Location(
            config.site.latitude if array.latitude is None else array.latitude,
            config.site.longitude if array.longitude is None else array.longitude,
            altitude=observer.get(
                "module_elevation_m", config.site.elevation_m + array.height_above_ground_m
            ),
            tz="UTC",
        )
        beam_gain, diffuse_gain, delays = calibration_factors(
            config.radiation_calibration,
            met.radiation_model.to_numpy(),
            array.id,
            met.ghi.to_numpy(),
            met.dhi.to_numpy(),
        )
        # A forecast starting in sunlight must not restart the shadow-release clock.
        # Only geometry needs a lookback; no extra historical weather is invented.
        history = 60 if np.any(delays > 0) else 0
        geometry_times = times
        if history:
            geometry_times = pd.date_range(
                times[0] - pd.Timedelta(minutes=history), periods=len(times) + history, freq="min"
            )
        geometry_sun = location.get_solarposition(geometry_times, method="nrel_numpy")
        geometry_horizon = np.maximum(
            horizon_angles(supplied, geometry_sun.azimuth),
            horizon_angles(array.manual_horizon, geometry_sun.azimuth),
        )
        geometry_visible = (geometry_sun.apparent_elevation.to_numpy() > geometry_horizon) & (
            geometry_sun.apparent_zenith.to_numpy() < 90
        )
        released = released_sun(geometry_visible, delays, history=history)
        sun = geometry_sun.iloc[history:]
        zenith = sun["apparent_zenith"]
        azimuth = sun["azimuth"]
        horizon = np.maximum(
            horizon_angles(supplied, azimuth),
            horizon_angles(array.manual_horizon, azimuth),
        )
        visible = sun["apparent_elevation"].to_numpy() > horizon
        visibility[array.id] = visible
        day = zenith < 90
        effective = pd.Series(0.0, index=times)
        thermal_poa = pd.Series(0.0, index=times)
        if diagnostics:
            detail = {
                "sun_elevation_deg": sun["apparent_elevation"].to_numpy(),
                "sun_azimuth_deg": azimuth.to_numpy(),
                "horizon_deg": np.asarray(horizon),
                "horizon_margin_deg": sun["apparent_elevation"].to_numpy() - horizon,
                "daylight": day.to_numpy(),
                "sun_visible": visible & day.to_numpy(),
            }
            for key in (
                "direct_before",
                "direct_after",
                "direct_effective",
                "isotropic_before",
                "isotropic_after",
                "circumsolar_before",
                "circumsolar_after",
                "horizon_before",
                "horizon_after",
                "sky_before",
                "sky_after",
                "ground_before",
                "ground_after",
            ):
                detail[key + "_w_m2"] = np.zeros(len(times))
        if day.any():
            z, az = zenith[day], azimuth[day]
            dni, dhi, ghi = met.loc[day, "dni"], met.loc[day, "dhi"], met.loc[day, "ghi"]
            aoi = pvlib.irradiance.aoi(array.tilt_deg, array.azimuth_deg, z, az)
            beam_before = pvlib.irradiance.beam_component(
                array.tilt_deg, array.azimuth_deg, z, az, dni
            )
            beam = beam_before * released[day] * beam_gain[day]
            diffuse = pvlib.irradiance.perez(
                array.tilt_deg,
                array.azimuth_deg,
                dhi,
                dni,
                pvlib.irradiance.get_extra_radiation(z.index),
                z,
                az,
                pvlib.atmosphere.get_relative_airmass(z),
                return_components=True,
            )
            # Perez's clearness ratio is undefined at DHI=0. Physically there is
            # then no sky diffuse irradiance, including with a positive DNI.
            diffuse.loc[dhi == 0, :] = 0.0
            # Horizontal sky-view approximation, not an exact tilted-sky integration.
            grid_horizon = np.maximum(
                horizon_angles(supplied, grid_azimuth),
                horizon_angles(array.manual_horizon, grid_azimuth),
            )
            sky_view = np.mean(np.cos(np.radians(grid_horizon)) ** 2)
            sky = (
                (diffuse["poa_isotropic"] + diffuse["poa_horizon"]) * sky_view
                + diffuse["poa_circumsolar"] * released[day]
            ).clip(lower=0) * diffuse_gain[day]
            ground = pvlib.irradiance.get_ground_diffuse(
                array.tilt_deg, ghi, albedo=config.site.albedo
            )
            thermal_poa.loc[day] = beam + sky + ground
            effective.loc[day] = beam * pvlib.iam.physical(aoi) + sky + ground
            if diagnostics:
                detail["sky_view_factor"] = float(sky_view)
                components = {
                    "direct_before": beam_before,
                    "direct_after": beam,
                    "direct_effective": beam * pvlib.iam.physical(aoi),
                    "isotropic_before": diffuse["poa_isotropic"],
                    "isotropic_after": diffuse["poa_isotropic"] * sky_view * diffuse_gain[day],
                    "circumsolar_before": diffuse["poa_circumsolar"],
                    "circumsolar_after": diffuse["poa_circumsolar"]
                    * released[day]
                    * diffuse_gain[day],
                    "horizon_before": diffuse["poa_horizon"],
                    "horizon_after": diffuse["poa_horizon"] * sky_view * diffuse_gain[day],
                    "sky_before": diffuse["poa_sky_diffuse"],
                    "sky_after": sky,
                    "ground_before": ground,
                    "ground_after": ground,
                }
                for key, values in components.items():
                    detail[key + "_w_m2"][day.to_numpy()] = np.asarray(values)
        temperature = pvlib.temperature.faiman(
            thermal_poa,
            met["temp_air"],
            met["wind_speed"],
            u0=array.temperature_u0,
            u1=array.temperature_u1,
        )
        if diagnostics:
            detail["thermal_poa_w_m2"] = thermal_poa.to_numpy()
            detail["effective_poa_w_m2"] = effective.to_numpy()
            detail["cell_temperature_c"] = temperature.to_numpy()
            diagnostic_minutes[array.id] = detail
        power = pvlib.pvsystem.pvwatts_dc(
            effective,
            temperature,
            array.peak_power_kwp * 1000,
            array.temperature_coefficient_per_k,
        )
        dc[array.id] = np.maximum(0, power.to_numpy()) * (1 - array.loss_fraction)

    inverter_ac = {}
    array_ac = {}
    for inverter in config.inverters:
        members = [array.id for array in config.arrays if array.inverter_id == inverter.id]
        total_dc = sum(dc[key] for key in members)
        # pdc0 is the inverter DC input rating, NOT the module STC rating.
        ac = np.asarray(
            pvlib.inverter.pvwatts(
                total_dc,
                inverter.ac_power_w / inverter.efficiency,
                eta_inv_nom=inverter.efficiency,
            )
        )
        ac[total_dc < inverter.startup_dc_w] = 0
        if inverter.ac_limit_w is not None:
            ac = np.minimum(ac, inverter.ac_limit_w)
        inverter_ac[inverter.id] = ac
        # Attribute shared inverter losses/clipping proportionally to DC contributions.
        for key in members:
            array_ac[key] = ac * np.divide(
                dc[key], total_dc, out=np.zeros_like(total_dc), where=total_dc > 0
            )

    all_power = [*dc.values(), *inverter_ac.values(), *array_ac.values()]
    if not all(np.isfinite(power).all() for power in all_power):
        raise ValueError("Physikalische Berechnung hat ungültige Werte geliefert")

    def make_intervals(left_start, section):
        def averages(series):
            return {
                key: values[section].reshape(-1, 15).mean(axis=1) for key, values in series.items()
            }

        dc_avg, ac_avg, inv_avg = averages(dc), averages(array_ac), averages(inverter_ac)
        total_ac = sum(inv_avg.values())
        rows = []
        for index in range(len(total_ac)):
            left = left_start + pd.Timedelta(minutes=15 * index)
            right = left + pd.Timedelta(minutes=15)
            power = float(total_ac[index])
            rows.append(
                {
                    "start": left.isoformat(),
                    "end": right.isoformat(),
                    "power_w": round(power, 6),
                    "energy_kwh": round(power / 4000, 9),
                    "arrays": {
                        key: {
                            "dc_power_w": round(float(dc_avg[key][index]), 6),
                            "ac_power_w": round(float(ac_avg[key][index]), 6),
                            "energy_kwh": round(float(ac_avg[key][index]) / 4000, 9),
                        }
                        for key in dc
                    },
                    "inverters": {
                        key: {
                            "ac_power_w": round(float(values[index]), 6),
                            "energy_kwh": round(float(values[index]) / 4000, 9),
                        }
                        for key, values in inv_avg.items()
                    },
                }
            )
        return rows

    section = slice(offset, offset + forecast_minutes)
    intervals = make_intervals(start, section)
    today_intervals = make_intervals(today_start, slice(0, today_minutes)) if include_today else []
    summary = summarize(intervals, start, config.site.timezone, today_intervals)

    result = {
        "schema_version": 1,
        "software_version": __version__,
        "status": "ok",
        "generated_at": utc_timestamp(generated_at or datetime.now(timezone.utc)).isoformat(),
        "forecast_start": start.isoformat(),
        "forecast_end": (start + pd.Timedelta(days=config.forecast_days)).isoformat(),
        "forecast_days": config.forecast_days,
        "forecast_hours": config.forecast_days * 24,
        "timezone": config.site.timezone,
        "site_name": config.site.name,
        "interval_minutes": 15,
        "weather": {
            "source": weather.source,
            "model": weather.model,
            "model_components": (
                ([ICON_MODEL] if weather.model == HYBRID_MODEL else [])
                + ["geosphere_claef_austria", "ecmwf_ifs"]
                if weather.model in (MODEL, HYBRID_MODEL)
                else [weather.model]
            ),
            "model_transition": (
                "provider_managed; exact transition time not supplied"
                if weather.model in (MODEL, HYBRID_MODEL)
                else None
            ),
            "fetched_at": utc_timestamp(weather.fetched_at).isoformat(),
            "resolution_minutes": 15 if weather.radiation_15 is not None else 60,
            "radiation_timestamp": "end_of_preceding_interval",
            "radiation_segments": radiation_segments(times, met),
            "icon_status": weather.icon_status,
            "icon_error": weather.icon_error,
            "cloud_model": MODEL if weather.model == HYBRID_MODEL else weather.model,
            "icon_selection": (
                "provider_managed_ICON-D2/RUC; native_run_time_not_supplied"
                if weather.model == HYBRID_MODEL
                else None
            ),
            "model_run_at": None,
        },
        "horizon": horizon_metadata or {"source": "supplied"},
        "models": {
            "solar_position": "NREL SPA",
            "transposition": "Perez",
            "temperature": "Faiman",
            "dc": "PVWatts",
            "inverter": "PVWatts",
        },
        "radiation_calibration": {
            "enabled": config.radiation_calibration.enabled,
            "method": "source_specific_DC_gains_and_geometric_release",
            "profiles": {
                model: profile.model_dump(mode="json")
                for model, profile in config.radiation_calibration.profiles.items()
                if config.radiation_calibration.enabled and model in set(met.radiation_model)
            },
        },
        "warnings": warnings,
        "summary": summary,
        "direct_sun_windows": {
            key: sunlight_windows(times[section], visible[section], config.site.timezone)
            for key, visible in visibility.items()
        },
        "intervals": intervals,
        "today_intervals": today_intervals,
    }
    from .weather_archive import weather_inputs

    result["weather_inputs"] = weather_inputs(weather, times, met, result["generated_at"])
    cloud_models = sorted(
        {
            model
            for row in result["weather_inputs"]["intervals"]
            for model in row["cloud_field_models"].values()
            if model is not None
        }
    )
    result["weather"]["cloud_models"] = cloud_models
    result["weather"]["cloud_model"] = (
        cloud_models[0] if len(cloud_models) == 1 else "mixed" if cloud_models else None
    )
    if diagnostics:
        from .diagnostics import radiation_intervals

        result["diagnostics"] = radiation_intervals(
            times[section],
            met.iloc[section],
            {
                key: {
                    field: value[section] if isinstance(value, np.ndarray) else value
                    for field, value in detail.items()
                }
                for key, detail in diagnostic_minutes.items()
            },
            intervals,
            weather.cloud_status,
            weather_inputs=result["weather_inputs"],
        )
    return result


def sunlight_windows(times, visible, timezone_name):
    """All visible-sun windows, rather than a misleading single dawn/dusk pair."""
    padded = np.r_[False, visible, False].astype(int)
    opens = np.flatnonzero(np.diff(padded) == 1)
    closes = np.flatnonzero(np.diff(padded) == -1)
    half_minute = pd.Timedelta(seconds=30)
    return [
        {
            "start": (times[left] - half_minute).tz_convert(timezone_name).isoformat(),
            "end": (times[right - 1] + half_minute).tz_convert(timezone_name).isoformat(),
        }
        for left, right in zip(opens, closes)
    ]
