"""Conservative plant-wide AC bias correction learned from closed, observed days."""

import hashlib
import json
import math
from copy import deepcopy
from datetime import datetime
from statistics import median

from pydantic import Field, model_validator

from .config import Config, Model

CALIBRATION_VERSION = 1
MIN_FACTOR, MAX_FACTOR = 0.7, 1.3
MIN_FORECAST_KWH = 1.0


class CalibrationSettings(Model):
    enabled: bool = True
    window_days: int = Field(default=30, ge=7, le=90, strict=True)
    min_days: int = Field(default=7, ge=3, le=30, strict=True)
    since: datetime | None = None

    @model_validator(mode="after")
    def valid_window(self):
        if self.min_days > self.window_days:
            raise ValueError("Minimum days exceed training window")
        if self.since is not None and self.since.tzinfo is None:
            raise ValueError("Learning reset requires a timezone")
        return self


def plant_signature(plant):
    """Normalize old configs; ignore labels and retrieval/forecast window settings."""
    physical = Config.model_validate(plant).model_dump(mode="json")
    physical.pop("forecast_days")
    physical.pop("compare_weather_models")
    # Disabled profiles do not change the physics or invalidate legacy archives.
    if not physical["radiation_calibration"]["enabled"]:
        physical.pop("radiation_calibration")
    # Keep the pre-0.10 GeoSphere signature, so upgrading does not invalidate
    # every cached radiation comparison. Hybrid remains a separate context.
    if physical["weather_mode"] == "geosphere":
        physical.pop("weather_mode")
    physical["site"].pop("name")
    physical["arrays"].sort(key=lambda row: row["id"])
    physical["inverters"].sort(key=lambda row: row["id"])
    physical["horizon"].pop("cache_days")
    physical["horizon"]["voibos"].pop("retry_hours")
    text = json.dumps(physical, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def fit_calibration(samples, settings, *, status=None, diagnostics=None):
    """Median daily ratios plus shrinkage to one; each complete date gets one vote."""
    accepted, rejected, seen = [], 0, set()
    for row in samples:
        raw, actual = row["raw_forecast_kwh"], row["actual_kwh"]
        if (
            row["date"] in seen
            or type(raw) not in (int, float)
            or type(actual) not in (int, float)
            or not math.isfinite(raw)
            or not math.isfinite(actual)
            or raw < MIN_FORECAST_KWH
            or not 0.25 <= actual / raw <= 4
        ):
            rejected += 1
            continue
        seen.add(row["date"])
        accepted.append(row)
    count = len(accepted)
    result = {
        "version": CALIBRATION_VERSION,
        "status": status or ("active" if count >= settings.min_days else "learning"),
        "factor": 1.0,
        "training_days": count,
        "min_days": settings.min_days,
        "window_days": settings.window_days,
        "factor_bounds": [MIN_FACTOR, MAX_FACTOR],
        "min_forecast_kwh": MIN_FORECAST_KWH,
        "method": "median_daily_ratio_log_shrinkage",
        "rejected_days": rejected,
        "training": accepted,
        "diagnostics": diagnostics or {},
    }
    if result["status"] == "active":
        ratio = median(row["actual_kwh"] / row["raw_forecast_kwh"] for row in accepted)
        # Seven prior neutral days reduce overreaction to a short or unusual period.
        weight = count / (count + 7)
        unbounded = math.exp(weight * math.log(ratio))
        result.update(
            factor=round(max(MIN_FACTOR, min(MAX_FACTOR, unbounded)), 6),
            median_ratio=round(ratio, 6),
            shrinkage_weight=round(weight, 6),
            limited=unbounded < MIN_FACTOR or unbounded > MAX_FACTOR,
        )
    return result


def apply_calibration(forecast, plant, calibration):
    """Keep raw output and cap each corrected inverter before allocating array shares."""
    from .engine import summarize

    if "uncalibrated" in forecast:
        raise ValueError("Forecast is already calibrated")
    factor = calibration["factor"]
    if not math.isfinite(factor) or not MIN_FACTOR <= factor <= MAX_FACTOR:
        raise ValueError("Invalid calibration factor")
    data = deepcopy(forecast)
    data["uncalibrated"] = {
        key: deepcopy(forecast.get(key, [] if key.endswith("intervals") else {}))
        for key in ("intervals", "today_intervals", "summary")
    }
    data["calibration"] = deepcopy(calibration)
    for row in [*data["intervals"], *data.get("today_intervals", [])]:
        duration_hours = (
            datetime.fromisoformat(row["end"]) - datetime.fromisoformat(row["start"])
        ).total_seconds() / 3600
        total = 0.0
        for inverter in plant.inverters:
            values = row["inverters"][inverter.id]
            raw_power = values["ac_power_w"]
            cap = (
                min(inverter.ac_power_w, inverter.ac_limit_w)
                if (inverter.ac_limit_w is not None)
                else inverter.ac_power_w
            )
            power = round(min(cap, raw_power * factor), 6)
            values.update(ac_power_w=power, energy_kwh=round(power * duration_hours / 1000, 9))
            share = power / raw_power if raw_power else 0
            for array in plant.arrays:
                if array.inverter_id == inverter.id:
                    member = row["arrays"][array.id]
                    member_power = round(member["ac_power_w"] * share, 6)
                    member.update(
                        ac_power_w=member_power,
                        energy_kwh=round(member_power * duration_hours / 1000, 9),
                    )
            total += power
        row.update(power_w=round(total, 6), energy_kwh=round(total * duration_hours / 1000, 9))
    data["summary"] = summarize(
        data["intervals"], data["forecast_start"], data["timezone"], data.get("today_intervals", [])
    )
    from .diagnostics import corrected_diagnostics

    corrected_diagnostics(data)
    return data
