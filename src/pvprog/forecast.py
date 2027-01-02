"""Blocking forecast orchestration shared by the CLI and Home Assistant."""

from datetime import datetime, timezone
from pathlib import Path

from .config import Config
from .engine import calculate_forecast
from .horizon import load_horizon
from .storage import write_json
from .weather import fetch_icon_weather, fetch_weather


def build_forecast(config: Config, data_dir: Path, *, diagnostics=False) -> dict:
    horizon, metadata = load_horizon(config, data_dir)
    site = config.site
    if "site_ground_elevation_m" in metadata:
        site = site.model_copy(update={"elevation_m": metadata["site_ground_elevation_m"]})
    weather = fetch_weather(
        site, forecast_days=config.forecast_days, diagnostics=diagnostics, record_weather=True
    )
    baseline_weather = weather
    if config.weather_mode == "icon_d2_hybrid":
        weather = fetch_icon_weather(
            weather, site, forecast_days=config.forecast_days, record_weather=True
        )
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    generated_at = datetime.now(timezone.utc)
    result = calculate_forecast(
        config,
        weather,
        start=start,
        base_horizon=horizon,
        horizon_metadata=metadata,
        include_today=True,
        diagnostics=diagnostics,
        generated_at=generated_at,
    )
    if config.weather_mode == "icon_d2_hybrid" and config.compare_weather_models:
        from .model_comparison import paired_forecast

        reference = calculate_forecast(
            config,
            baseline_weather,
            start=start,
            base_horizon=horizon,
            horizon_metadata=metadata,
            include_today=True,
            generated_at=generated_at,
        )
        result["model_comparison"] = paired_forecast(result, reference)
    write_json(data_dir / "forecast.json", result)
    return result
