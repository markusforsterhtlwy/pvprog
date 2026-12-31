"""Explicitly synthetic clear-sky weather for offline demonstrations, never a fallback."""

from datetime import datetime, timezone

import pandas as pd
import pvlib

from .config import Config
from .engine import calculate_forecast, utc_timestamp
from .weather import Weather


def demo_forecast(config: Config, start) -> dict:
    start = utc_timestamp(start)
    first_end = start.floor("h") - pd.Timedelta(hours=1)
    ends = pd.date_range(first_end, periods=config.forecast_days * 24 + 5, freq="h")
    minute_times = pd.date_range(
        ends[0] - pd.Timedelta(hours=1) + pd.Timedelta(seconds=30),
        periods=len(ends) * 60,
        freq="min",
    )
    location = pvlib.location.Location(
        config.site.latitude, config.site.longitude, altitude=config.site.elevation_m
    )
    clear = location.get_clearsky(minute_times)
    frame = pd.DataFrame(
        {key: clear[key].to_numpy().reshape(-1, 60).mean(axis=1) for key in ("ghi", "dni", "dhi")},
        index=ends,
    )
    frame["temp_air"] = 20.0
    frame["wind_speed"] = 2.0
    weather = Weather(
        frame,
        datetime.now(timezone.utc),
        "Synthetische Ineichen-Klarhimmeldaten",
        model="synthetic_ineichen",
    )
    result = calculate_forecast(
        config,
        weather,
        start=start,
        horizon_metadata={"source": "demo-flat", "warning": "Kein PVGIS-Abruf im Demomodus"},
    )
    result["status"] = "demo"
    result["weather"]["model"] = "synthetic_ineichen"
    result["warnings"].insert(0, "DEMO: synthetisches Wetter, keine nutzbare Wetterprognose")
    return result
