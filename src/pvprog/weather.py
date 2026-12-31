"""GeoSphere Seamless adapter: radiation timestamps end the preceding hour."""

from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

from .config import Site

MODEL = "geosphere_seamless"
API_URL = "https://api.open-meteo.com/v1/forecast"
VARIABLES = {
    "shortwave_radiation": ("ghi", "W/m²"),
    "direct_normal_irradiance": ("dni", "W/m²"),
    "diffuse_radiation": ("dhi", "W/m²"),
    "temperature_2m": ("temp_air", "°C"),
    "wind_speed_10m": ("wind_speed", "m/s"),
}
CLOUD_VARIABLES = ("cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high")


@dataclass(frozen=True)
class Weather:
    # Index = end of the hourly radiation interval, always UTC.
    hourly: pd.DataFrame
    fetched_at: datetime
    source: str = "Open-Meteo / GeoSphere Seamless (C-LAEF / ECMWF)"
    model: str = MODEL
    cloud_status: str = "not_requested"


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
    return Weather(frame, fetched_at, cloud_status=cloud_status)


def fetch_weather(site: Site, *, forecast_days=7, session=None, diagnostics=False) -> Weather:
    if type(forecast_days) is not int or not 1 <= forecast_days <= 7:
        raise ValueError("Prognosezeitraum muss 1–7 ganze Tage betragen")
    client = session or requests
    params = {
        "latitude": site.latitude,
        "longitude": site.longitude,
        "elevation": site.elevation_m,
        "hourly": ",".join([*VARIABLES, *(CLOUD_VARIABLES if diagnostics else ())]),
        "models": MODEL,
        "timezone": "UTC",
        "wind_speed_unit": "ms",
        "temperature_unit": "celsius",
        # Cover local midnight even on a 25-hour day, plus interpolation margin.
        "past_hours": 26,
        "forecast_hours": forecast_days * 24 + 2,
    }
    response = client.get(API_URL, params=params, timeout=(10, 45))
    # Optional unsupported cloud fields must not break the physical forecast.
    if diagnostics and getattr(response, "status_code", None) == 400:
        params["hourly"] = ",".join([*VARIABLES, "cloud_cover"])
        response = client.get(API_URL, params=params, timeout=(10, 45))
    if diagnostics and getattr(response, "status_code", None) == 400:
        params["hourly"] = ",".join(VARIABLES)
        response = client.get(API_URL, params=params, timeout=(10, 45))
    response.raise_for_status()
    return parse_response(response.json(), datetime.now(timezone.utc), clouds_requested=diagnostics)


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
    return result
