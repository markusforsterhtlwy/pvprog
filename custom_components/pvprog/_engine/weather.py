"""GeoSphere Seamless adapter: radiation timestamps end the preceding hour."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

from .config import Site

MODEL = "geosphere_seamless"
ICON_MODEL = "dwd_icon_d2"
HYBRID_MODEL = "icon_d2_15min_geosphere_seamless"
API_URL = "https://api.open-meteo.com/v1/forecast"
VARIABLES = {
    "shortwave_radiation": ("ghi", "W/m²"),
    "direct_normal_irradiance": ("dni", "W/m²"),
    "diffuse_radiation": ("dhi", "W/m²"),
    "temperature_2m": ("temp_air", "°C"),
    "wind_speed_10m": ("wind_speed", "m/s"),
}
CLOUD_VARIABLES = ("cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high")
CLOUD_FIELDS = (*CLOUD_VARIABLES, "weather_code")


@dataclass(frozen=True)
class Weather:
    # Index = end of the hourly radiation interval, always UTC.
    hourly: pd.DataFrame
    fetched_at: datetime
    source: str = "Open-Meteo / GeoSphere Seamless (C-LAEF / ECMWF)"
    model: str = MODEL
    cloud_status: str = "not_requested"
    radiation_15: pd.DataFrame | None = None
    icon_status: str = "disabled"
    icon_error: str | None = None
    clouds_15: pd.DataFrame | None = None
    icon_clouds_15: pd.DataFrame | None = None
    icon_fetched_at: datetime | None = None


def parse_response(payload: dict, fetched_at: datetime, *, clouds_requested=False) -> Weather:
    try:
        if payload.get("utc_offset_seconds") != 0:
            raise ValueError("Wetterzeitachse ist nicht UTC")
        hourly = payload["hourly"]
        units = payload["hourly_units"]
        times = pd.to_datetime(hourly["time"], utc=True)
        frame = pd.DataFrame(index=times)
        for key, (column, unit) in VARIABLES.items():
            if units[key] != unit:
                raise ValueError(f"Unerwartete Einheit für {key}: {units[key]}")
            frame[column] = pd.to_numeric(hourly[key], errors="raise")
        if len(frame) < 2 or not frame.index.is_monotonic_increasing:
            raise ValueError("Wetterzeitachse ist leer oder unsortiert")
        if not (frame.index.to_series().diff().iloc[1:] == pd.Timedelta(hours=1)).all():
            raise ValueError("Wetterdaten enthalten doppelte Zeitpunkte oder Stundenlücken")
        if not np.isfinite(frame.to_numpy()).all():
            raise ValueError("Wetterdaten enthalten fehlende oder ungültige Werte")
        if (frame[["ghi", "dni", "dhi", "wind_speed"]] < 0).any().any():
            raise ValueError("Negative Strahlung oder Windgeschwindigkeit")
        if not frame["temp_air"].between(-100, 70).all():
            raise ValueError("Unplausible Lufttemperatur")
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Ungültige Wetterantwort: {error}") from error
    cloud_status = "not_requested"
    if clouds_requested:
        for key in CLOUD_VARIABLES:
            values = hourly.get(key, [])
            if units.get(key) == "%" and isinstance(values, list) and len(values) == len(frame):
                series = pd.to_numeric(pd.Series(values, index=times), errors="coerce")
                frame[key] = series.where(series.between(0, 100))
            else:
                frame[key] = np.nan
        cloud_status = "complete" if frame[list(CLOUD_VARIABLES)].notna().all().all() else "partial"
        codes = optional_cloud_field(hourly, units, "weather_code", times)
        frame["weather_code"] = codes
    return Weather(frame, fetched_at, cloud_status=cloud_status, clouds_15=parse_clouds_15(payload))


def fetch_weather(
    site: Site, *, forecast_days=7, session=None, diagnostics=False, record_weather=False
) -> Weather:
    if type(forecast_days) is not int or not 1 <= forecast_days <= 7:
        raise ValueError("Prognosezeitraum muss 1–7 ganze Tage betragen")
    client = session or requests
    params = {
        "latitude": site.latitude,
        "longitude": site.longitude,
        "elevation": site.elevation_m,
        "hourly": ",".join(
            [
                *VARIABLES,
                *(CLOUD_FIELDS if record_weather else CLOUD_VARIABLES if diagnostics else ()),
            ]
        ),
        "models": MODEL,
        "timezone": "UTC",
        "wind_speed_unit": "ms",
        "temperature_unit": "celsius",
        # Cover local midnight even on a 25-hour day, plus interpolation margin.
        "past_hours": 26,
        "forecast_hours": forecast_days * 24 + 2,
    }
    if record_weather:
        params.update(
            minutely_15=",".join(CLOUD_FIELDS),
            past_minutely_15=104,
            forecast_minutely_15=forecast_days * 96 + 8,
        )
    response = client.get(API_URL, params=params, timeout=(10, 45))
    if record_weather and getattr(response, "status_code", None) == 400:
        # Optional quarter-hour cloud context must never remove the PV forecast.
        for key in ("minutely_15", "past_minutely_15", "forecast_minutely_15"):
            params.pop(key, None)
        response = client.get(API_URL, params=params, timeout=(10, 45))
    # Optional unsupported cloud fields must not break the physical forecast.
    if (diagnostics or record_weather) and getattr(response, "status_code", None) == 400:
        params["hourly"] = ",".join([*VARIABLES, "cloud_cover"])
        response = client.get(API_URL, params=params, timeout=(10, 45))
    if (diagnostics or record_weather) and getattr(response, "status_code", None) == 400:
        params["hourly"] = ",".join(VARIABLES)
        response = client.get(API_URL, params=params, timeout=(10, 45))
    response.raise_for_status()
    return parse_response(
        response.json(), datetime.now(timezone.utc), clouds_requested=diagnostics or record_weather
    )


def minute_weather(weather: Weather, times: pd.DatetimeIndex) -> pd.DataFrame:
    """Keep hourly radiation means; interpolate instantaneous temperature/wind.

    At 10:00:30 the radiation sample ending at 11:00 describes 10:00–11:00.
    We deliberately do not invent sub-hourly cloud movement.
    """
    frame = weather.hourly
    labels = times.ceil("h")
    if not labels.isin(frame.index).all():
        raise ValueError("Wetterdaten decken den vollständigen Prognosezeitraum nicht ab")
    if times[0] < frame.index[0] or times[-1] > frame.index[-1]:
        raise ValueError("Wetterdaten reichen für Temperatur-/Windinterpolation nicht aus")
    result = frame.loc[labels, ["ghi", "dni", "dhi"]].copy()
    result.index = times
    for column in ("temp_air", "wind_speed"):
        result[column] = np.interp(times.asi8, frame.index.asi8, frame[column])
    for column in CLOUD_VARIABLES:
        if column in frame:
            result[column] = np.interp(times.asi8, frame.index.asi8, frame[column])
    result["radiation_model"] = MODEL if weather.model == HYBRID_MODEL else weather.model
    result["radiation_resolution_minutes"] = 60
    if weather.radiation_15 is not None:
        # A label at 11:15 is the mean over (11:00, 11:15]. At an exact
        # interval boundary ceil deliberately keeps the preceding interval.
        quarters = weather.radiation_15.reindex(times.ceil("15min"))
        quarters.index = times
        valid = quarters[["ghi", "dni", "dhi"]].notna().all(axis=1)
        for column in ("ghi", "dni", "dhi"):
            result.loc[valid, column] = quarters.loc[valid, column]
        result.loc[valid, "radiation_model"] = ICON_MODEL
        result.loc[valid, "radiation_resolution_minutes"] = 15
    return result


def parse_icon_response(payload):
    """Keep valid mean-irradiance triplets; missing quarters fall back as a unit."""
    try:
        if payload.get("utc_offset_seconds") != 0:
            raise ValueError("ICON-Zeitachse ist nicht UTC")
        block, units = payload["minutely_15"], payload["minutely_15_units"]
        if not isinstance(block, dict) or not isinstance(units, dict):
            raise ValueError("Ungültiger ICON-Datenblock")
        times = pd.to_datetime(block["time"], utc=True)
        if len(times) < 2 or not times.is_monotonic_increasing:
            raise ValueError("Ungültige ICON-Zeitachse")
        if not (times.to_series().diff().iloc[1:] == pd.Timedelta(minutes=15)).all():
            raise ValueError("ICON-Zeitachse enthält Lücken oder doppelte Zeitpunkte")
        if not (times == times.floor("15min")).all():
            raise ValueError("ICON-Zeitpunkte liegen nicht auf Viertelstunden")
        frame = pd.DataFrame(index=times)
        for key in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation"):
            column, unit = VARIABLES[key]
            if units[key] != unit or len(block[key]) != len(times):
                raise ValueError("Ungültige ICON-Einheit oder Datenlänge")
            frame[column] = pd.to_numeric(block[key], errors="raise")
        valid = np.isfinite(frame).all(axis=1) & (frame >= 0).all(axis=1)
        frame.loc[~valid, :] = np.nan
        if not valid.any():
            raise ValueError("Keine vollständigen ICON-Strahlungswerte verfügbar")
        return frame
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Ungültige ICON-Antwort: {error}") from error


def fetch_icon_weather(
    base: Weather, site: Site, *, forecast_days=7, session=None, record_weather=False
):
    """Overlay only ICON radiation; retain baseline temperature, wind and cloud context.

    dwd_icon_d2 may include ICON-D2 RUC at the provider's discretion. Values
    beyond the requested short range are never taken from an ICON seamless mix.
    """
    client = session or requests
    params = {
        "latitude": site.latitude,
        "longitude": site.longitude,
        "elevation": site.elevation_m,
        "models": ICON_MODEL,
        "minutely_15": "shortwave_radiation,direct_normal_irradiance,diffuse_radiation",
        "past_minutely_15": 104,
        "forecast_minutely_15": min(forecast_days * 96 + 1, 192),
        "timezone": "UTC",
    }
    if record_weather:
        params["minutely_15"] += "," + ",".join(CLOUD_FIELDS)
    clouds = None
    fetched_at = None
    try:
        response = client.get(API_URL, params=params, timeout=(10, 45))
        if record_weather and getattr(response, "status_code", None) == 400:
            params["minutely_15"] = "shortwave_radiation,direct_normal_irradiance,diffuse_radiation"
            response = client.get(API_URL, params=params, timeout=(10, 45))
        response.raise_for_status()
        payload = response.json()
        fetched_at = datetime.now(timezone.utc)
        frame = parse_icon_response(payload)
        clouds = parse_clouds_15(payload)
        if not frame.loc[frame.index > base.fetched_at].notna().all(axis=1).any():
            raise ValueError("Keine zukünftigen ICON-Strahlungswerte verfügbar")
        status, error = "available", None
    except (requests.RequestException, ValueError, TypeError) as exc:
        # HTTP exception text can contain the request URL and private coordinates.
        frame, status = None, "fallback"
        error = str(exc)[:300] if isinstance(exc, ValueError) else type(exc).__name__
    return replace(
        base,
        source="Open-Meteo / DWD ICON-D2 (provider-managed RUC) / GeoSphere / ECMWF",
        model=HYBRID_MODEL,
        radiation_15=frame,
        icon_status=status,
        icon_error=error,
        icon_clouds_15=clouds,
        icon_fetched_at=fetched_at,
    )


def optional_cloud_field(block, units, field, times):
    """Missing or malformed optional context stays unknown, not zero or clear."""
    values = block.get(field)
    unit = "wmo code" if field == "weather_code" else "%"
    if not isinstance(values, list) or len(values) != len(times) or units.get(field) != unit:
        return pd.Series(np.nan, index=times)
    series = pd.to_numeric(pd.Series(values, index=times), errors="coerce")
    valid = np.isfinite(series) & series.between(0, 99 if field == "weather_code" else 100)
    if field == "weather_code":
        valid &= series == series.round()
    return series.where(valid)


def parse_clouds_15(payload):
    """Cloud fractions are instants; WMO codes keep their provider-defined label."""
    try:
        if payload.get("utc_offset_seconds") != 0:
            return None
        block, units = payload["minutely_15"], payload["minutely_15_units"]
        if not isinstance(block, dict) or not isinstance(units, dict):
            return None
        times = pd.to_datetime(block["time"], utc=True)
        if len(times) < 2 or not times.is_monotonic_increasing:
            return None
        if not (times.to_series().diff().iloc[1:] == pd.Timedelta(minutes=15)).all():
            return None
        if not (times == times.floor("15min")).all():
            return None
        frame = pd.DataFrame(
            {field: optional_cloud_field(block, units, field, times) for field in CLOUD_FIELDS},
            index=times,
        )
        return frame if frame.notna().any().any() else None
    except (KeyError, ValueError, TypeError):
        return None


def radiation_segments(times, met):
    """Persist actual radiation sources and resolutions, including holes and fallback."""
    segments = []
    for time, model, resolution in zip(
        times, met["radiation_model"], met["radiation_resolution_minutes"]
    ):
        left, right = time - pd.Timedelta(seconds=30), time + pd.Timedelta(seconds=30)
        if segments and segments[-1]["model"] == model:
            segments[-1]["end"] = right.isoformat()
        else:
            segments.append(
                {
                    "start": left.isoformat(),
                    "end": right.isoformat(),
                    "model": model,
                    "resolution_minutes": int(resolution),
                }
            )
    return segments
