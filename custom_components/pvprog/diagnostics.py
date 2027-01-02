"""Download bounded radiation diagnostics through Home Assistant's native UI."""

import sqlite3
import zlib
from copy import deepcopy

from ._engine.diagnostics import recent_comparisons
from .const import VERSION


def redact(value):
    # Keep physical traces while excluding configuration, coordinates, labels and sensor IDs.
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        return {
            key: "**REDACTED**" if key in ("entity_id", "source") else redact(item)
            for key, item in value.items()
        }
    return value


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None:
        return {"version": VERSION, "status": "not_loaded"}
    result = {
        "version": VERSION,
        "diagnostic_mode_enabled": coordinator.diagnostics_enabled,
        "summary": deepcopy(coordinator.diagnostic_data),
        "comparisons": [],
        "radiation_calibration": deepcopy(
            (coordinator.data or {}).get("radiation_calibration", {})
        ),
    }
    inputs = (coordinator.data or {}).get("weather_inputs")
    if inputs:
        result["weather_inputs"] = deepcopy(inputs)
        result["weather_inputs"]["intervals"] = inputs["intervals"][:800]
        result["weather_inputs"]["download_interval_limit"] = 800
    pair = (coordinator.data or {}).get("model_comparison")
    if pair:
        result["model_comparison"] = deepcopy(pair)
        for name in ("hybrid", "geosphere"):
            result["model_comparison"][name]["intervals"] = pair[name]["intervals"][:192]
        result["model_comparison"]["daily"] = deepcopy(coordinator.comparison_data)
        result["model_comparison"]["download_interval_limit"] = 192
    if coordinator.diagnostics_enabled:
        data = coordinator.data or {}
        if "diagnostics" in data:
            latest = deepcopy(data["diagnostics"])
            latest["intervals"] = latest["intervals"][:96]
            result["latest_forecast"] = {
                "generated_at": data["generated_at"],
                "weather": deepcopy(data["weather"]),
                "calibration_factor": data.get("calibration", {}).get("factor", 1),
                "radiation": latest,
            }
        if coordinator.archive is not None:
            try:
                result["comparisons"] = await hass.async_add_executor_job(
                    recent_comparisons,
                    coordinator.archive,
                    coordinator.plant,
                    coordinator.actual_sensors.get("power"),
                )
            except (OSError, EOFError, zlib.error, sqlite3.Error, ValueError, TypeError, KeyError):
                result["download_status"] = "archive_error"
    return redact(result)
