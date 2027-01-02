"""Lightweight quarter-hour weather inputs, independent of geometry diagnostics."""

import math

import numpy as np
import pandas as pd

from .weather import CLOUD_FIELDS, HYBRID_MODEL, ICON_MODEL, MODEL

WMO_CONDITIONS = {
    0: "clear",
    1: "mainly_clear",
    2: "partly_cloudy",
    3: "overcast",
    45: "fog",
    48: "rime_fog",
    51: "light_drizzle",
    53: "drizzle",
    55: "heavy_drizzle",
    56: "light_freezing_drizzle",
    57: "freezing_drizzle",
    61: "light_rain",
    63: "rain",
    65: "heavy_rain",
    66: "light_freezing_rain",
    67: "freezing_rain",
    71: "light_snow",
    73: "snow",
    75: "heavy_snow",
    77: "snow_grains",
    80: "light_showers",
    81: "showers",
    82: "heavy_showers",
    85: "light_snow_showers",
    86: "snow_showers",
    95: "thunderstorm",
    96: "thunderstorm_hail",
    99: "thunderstorm_heavy_hail",
}


def finite_value(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return round(number, 6) if math.isfinite(number) else None


def raw_series(frame, model, resolution, basis):
    """Preserve API label/value pairs; never serialize JSON NaN."""
    if frame is None:
        return None
    return {
        "model": model,
        "api_resolution_minutes": resolution,
        "time_basis": basis,
        "validation": "validated_numeric_values; invalid_or_missing_values_null",
        "records": [
            {
                "time": time.isoformat(),
                **{field: finite_value(value) for field, value in row.items()},
            }
            for time, row in frame.iterrows()
        ],
    }


def cloud_at(weather, label, prefer_icon):
    base_model = MODEL if weather.model == HYBRID_MODEL else weather.model
    values, sources, bases = {}, {}, {}
    for field in CLOUD_FIELDS:
        value, model, basis = None, None, "missing"
        candidates = []
        if prefer_icon:
            candidates.append((weather.icon_clouds_15, ICON_MODEL))
        candidates.append((weather.clouds_15, base_model))
        for frame, source in candidates:
            if frame is not None and label in frame.index and field in frame:
                value = finite_value(frame.at[label, field])
                if value is not None:
                    model = source
                    basis = (
                        "api_15min_weather_code" if field == "weather_code" else "api_15min_instant"
                    )
                    break
        if value is None and field in weather.hourly:
            frame = weather.hourly
            if frame.index[0] <= label <= frame.index[-1]:
                if field == "weather_code":
                    position = frame.index.get_indexer([label], method="ffill")[0]
                    value = finite_value(frame.iloc[position][field])
                    basis = "hourly_code_previous_instant"
                else:
                    value = finite_value(np.interp(label.value, frame.index.asi8, frame[field]))
                    basis = "linear_interpolation_of_hourly_instants"
                if value is not None:
                    model = base_model
                else:
                    basis = "missing"
        values[field], sources[field], bases[field] = value, model, basis
    code = values["weather_code"]
    values["weather_code"] = int(code) if code is not None else None
    values["weather_condition"] = WMO_CONDITIONS.get(values["weather_code"])
    values["cloud_status"] = (
        "complete"
        if all(values[field] is not None for field in CLOUD_FIELDS)
        else "partial"
        if any(values[field] is not None for field in CLOUD_FIELDS)
        else "missing"
    )
    values["cloud_time"] = label.isoformat()
    values["cloud_field_models"] = sources
    values["cloud_field_time_basis"] = bases
    return values


def weather_inputs(weather, times, met, generated_at):
    """Record complete UTC quarters including modelled past hours of today.

    Irradiance is the mean used by the calculation. Cloud cover is an instant
    at interval end. WMO codes keep the provider time basis, with explicit fallbacks.
    Raw provider series retain their original labels alongside these rows.
    """
    left = (times[0] - pd.Timedelta(seconds=30)).ceil("15min")
    right = (times[-1] + pd.Timedelta(seconds=30)).floor("15min")
    section = met.loc[(met.index >= left) & (met.index < right)]
    rows = []
    for end, group in section.groupby(section.index.ceil("15min")):
        if len(group) != 15:
            continue
        models = set(group["radiation_model"])
        model = next(iter(models)) if len(models) == 1 else "mixed"
        rows.append(
            {
                "start": (end - pd.Timedelta(minutes=15)).isoformat(),
                "end": end.isoformat(),
                **{field: finite_value(group[field].mean()) for field in ("ghi", "dni", "dhi")},
                "radiation_model": model,
                "radiation_resolution_minutes": int(group["radiation_resolution_minutes"].max()),
                **cloud_at(weather, end, model == ICON_MODEL),
            }
        )
    base_model = MODEL if weather.model == HYBRID_MODEL else weather.model
    return {
        "version": 1,
        "generated_at": generated_at,
        "fetched_at": weather.fetched_at.isoformat(),
        "icon_fetched_at": weather.icon_fetched_at.isoformat() if weather.icon_fetched_at else None,
        "interval_minutes": 15,
        "irradiance_unit": "W/m²",
        "cloud_unit": "%",
        "radiation_time_basis": "preceding_15min_mean_used_by_calculation",
        "cloud_time_basis": "cloud_cover_instant_at_interval_end; see cloud_field_time_basis",
        "weather_code_time_basis": (
            "provider_defined; clouds/fog instant, precipitation preceding interval"
        ),
        "native_cloud_resolution": "not supplied; API 15min can be interpolated from hourly models",
        "kind": "forecast_model_inputs_not_measured_weather",
        "intervals": rows,
        "provider_series": {
            "baseline_hourly": raw_series(
                weather.hourly,
                base_model,
                60,
                "radiation_preceding_hour_mean; cloud/temp/wind_instant; WMO_code_provider_defined",
            ),
            "icon_radiation_15": raw_series(
                weather.radiation_15, ICON_MODEL, 15, "preceding_15min_mean"
            ),
            "baseline_clouds_15": raw_series(
                weather.clouds_15,
                base_model,
                15,
                "cloud_fraction_instant; WMO_code_provider_defined",
            ),
            "icon_clouds_15": raw_series(
                weather.icon_clouds_15,
                ICON_MODEL,
                15,
                "cloud_fraction_instant; WMO_code_provider_defined",
            ),
        },
    }
