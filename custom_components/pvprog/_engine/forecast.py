"""Blocking forecast orchestration shared by the CLI and Home Assistant."""

from datetime import datetime, timezone
from pathlib import Path

from .config import Config
from .engine import calculate_forecast
from .horizon import load_horizon
from .storage import write_json
from .weather import fetch_weather


def build_forecast(config: Config, data_dir: Path, *, diagnostics=False) -> dict:
    horizon, metadata = load_horizon(config, data_dir)
    site = config.site
    if "site_ground_elevation_m" in metadata:
        site = site.model_copy(update={"elevation_m": metadata["site_ground_elevation_m"]})
    weather = fetch_weather(site, forecast_days=config.forecast_days, diagnostics=diagnostics)
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    result = calculate_forecast(
        config,
        weather,
        start=start,
        base_horizon=horizon,
        horizon_metadata=metadata,
        include_today=True,
        diagnostics=diagnostics,
    )
    write_json(data_dir / "forecast.json", result)
    return result
