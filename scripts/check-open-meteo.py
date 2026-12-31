"""Explicit live smoke check; records normalized example-site weather for diagnosis."""

import json
from pathlib import Path

from pvprog.config import load_config
from pvprog.engine import calculate_forecast
from pvprog.storage import write_json
from pvprog.weather import fetch_weather

config = load_config(Path("examples/config.example.json"))
weather = fetch_weather(config.site, forecast_days=config.forecast_days)
Path("data").mkdir(exist_ok=True)
weather.hourly.to_json("data/weather-smoke-table.json", orient="table", date_format="iso")
start = weather.fetched_at.replace(second=0, microsecond=0)
result = calculate_forecast(
    config,
    weather,
    start=start,
    horizon_metadata={"source": "flat", "warning": "Expliziter Test ohne PVGIS"},
    include_today=True,
)
write_json(Path("data/live-smoke.json"), result)
print(json.dumps(result["summary"], indent=2))
