"""Daily, out-of-sample forecast evaluation with explicit observation coverage."""

import math
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pydantic import Field

from .config import Model, Number

MAX_SAMPLE_GAP_SECONDS = 300
MAX_COUNTER_GAP_SECONDS = 1800
MAX_POWER_AGE_SECONDS = 1800
COMPARISON_VERSION = 1
ACTUAL_EVALUATION_VERSION = 3


class ComparisonSettings(Model):
    counter_gap_max_minutes: int = Field(
        default=MAX_COUNTER_GAP_SECONDS // 60, ge=5, le=180, strict=True
    )
    min_counter_observed_coverage_percent: Number = Field(default=0.0, ge=0, le=100)


def timestamp(value):
    value = (
        datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    )
    if value.tzinfo is None:
        raise ValueError("Comparison timestamps require a timezone")
    return value.astimezone(timezone.utc)


def day_bounds(day, zone):
    zone = ZoneInfo(zone)
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def forecast_energy(forecast, start, end):
    """Use only the original forward intervals, never retrospective today_intervals."""
    cursor, total = start, 0.0
    for row in forecast["intervals"]:
        left, right = timestamp(row["start"]), timestamp(row["end"])
        if right <= start or left >= end:
            continue
        duration = (right - left).total_seconds()
        clipped_left, clipped_right = max(left, start), min(right, end)
        value = row["energy_kwh"]
        if duration <= 0 or clipped_left != cursor or not math.isfinite(value) or value < 0:
            raise ValueError("Incomplete or invalid archived forecast")
        total += value * (clipped_right - clipped_left).total_seconds() / duration
        cursor = clipped_right
    if cursor != end:
        raise ValueError("Archived forecast does not cover the whole local day")
    return total


def valid_observation(row, kind, recorded):
    value = row.get("value")
    if (
        row.get("status") != "ok"
        or row.get("unit") != ("kWh" if kind == "energy" else "W")
        or type(value) not in (int, float)
        or not math.isfinite(value)
        or value < 0
    ):
        return False
    if kind == "energy":
        return row.get("state_class") in ("total", "total_increasing")
    try:
        reported = timestamp(row.get("last_reported") or row["last_updated"])
        return -60 <= (recorded - reported).total_seconds() <= MAX_POWER_AGE_SECONDS
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def counter_pairs(samples, start, end, max_gap_seconds):
    """A monotonic counter retains energy through short missing/unavailable periods."""
    previous = None
    interruptions = []
    for recorded, row in samples:
        if not valid_observation(row, "energy", recorded):
            if row.get("status") in ("unknown", "unavailable", "missing"):
                if previous is not None:
                    interruptions.append(row)
            else:
                # Invalid values, unit/class errors and conflicting duplicate samples are barriers.
                previous = None
                interruptions = []
            continue
        current = (recorded, row)
        if previous is not None:
            before, old = previous
            duration = (recorded - before).total_seconds()
            bridge = bool(interruptions) or duration > MAX_SAMPLE_GAP_SECONDS
            # Only short boundary interpolation, as with ordinary <=5-minute sample spacing.
            inside_day = start <= before and recorded <= end
            reset = old.get("last_reset")
            if not bridge or (
                0 < duration <= max_gap_seconds
                and (inside_day or duration <= MAX_SAMPLE_GAP_SECONDS)
                and row["value"] >= old["value"]
                and row.get("state_class") == old.get("state_class")
                and row.get("last_reset") == reset
                and all(
                    item.get("state_class") in (None, old.get("state_class"))
                    and item.get("unit") in (None, "kWh")
                    and item.get("last_reset") in (None, reset)
                    for item in interruptions
                )
            ):
                yield previous, current, bridge
        previous = current
        interruptions = []


def integrate_actuals(rows, kind, start, end, *, settings=None):
    """Integrate strict power samples or bounded, reset-free cumulative counter differences."""
    settings = settings or ComparisonSettings()
    gap_limit = settings.counter_gap_max_minutes * 60
    unique = {}
    for row in rows:
        recorded = timestamp(row["recorded_at"])
        previous = unique.get(recorded)
        if previous and any(
            previous.get(key) != row.get(key)
            for key in ("value", "status", "unit", "state_class", "last_reset")
        ):
            unique[recorded] = {**row, "status": "conflicting_samples"}
        else:
            unique[recorded] = row
    samples = sorted(unique.items())
    total, seconds, resets, ambiguous = 0.0, 0.0, 0, 0
    bridged_seconds, bridged_count, longest_gap, boundary_bridges = 0.0, 0, 0.0, 0
    pairs = (
        counter_pairs(samples, start, end, gap_limit)
        if kind == "energy"
        else ((previous, current, False) for previous, current in zip(samples, samples[1:]))
    )
    for (before, previous), (after, current), bridged in pairs:
        left, right = max(before, start), min(after, end)
        if right <= left:
            continue
        duration = (after - before).total_seconds()
        if (
            not 0 < duration <= (gap_limit if bridged else MAX_SAMPLE_GAP_SECONDS)
            or not valid_observation(previous, kind, before)
            or not valid_observation(current, kind, after)
        ):
            continue
        value0, value1 = previous["value"], current["value"]
        overlap = (right - left).total_seconds()
        if kind == "energy":
            if previous.get("state_class") != current.get("state_class"):
                continue
            reset_changed = current.get("last_reset") is not None and current.get(
                "last_reset"
            ) != previous.get("last_reset")
            if reset_changed:
                try:
                    reset_time = timestamp(current["last_reset"])
                    if not before <= reset_time <= after:
                        raise ValueError("Reset timestamp outside sample interval")
                except (ValueError, TypeError, AttributeError):
                    ambiguous += 1
                    continue
            if reset_changed or value1 < value0:
                # Positive post-reset readings need an explicit reset timestamp.
                if not reset_changed and not (
                    current["state_class"] == "total_increasing" and value1 == 0
                ):
                    ambiguous += 1
                    continue
                delta = value1
                resets += 1
            else:
                delta = value1 - value0
            total += delta * overlap / duration
        else:
            first = value0 + (value1 - value0) * (left - before).total_seconds() / duration
            last = value0 + (value1 - value0) * (right - before).total_seconds() / duration
            total += (first + last) / 2 * overlap / 3_600_000
        seconds += overlap
        if bridged:
            bridged_count += 1
            bridged_seconds += overlap
            longest_gap = max(longest_gap, duration)
            boundary_bridges += int(before < start or after > end)
    expected = (end - start).total_seconds()
    time_complete = abs(seconds - expected) < 0.01
    observed_coverage = min(100, 100 * (seconds - bridged_seconds) / expected)
    minimum_coverage = settings.min_counter_observed_coverage_percent if kind == "energy" else 0
    quality_passed = observed_coverage + 1e-9 >= minimum_coverage
    complete = time_complete and quality_passed
    return {
        "complete": complete,
        "time_coverage_complete": time_complete,
        "quality_passed": quality_passed,
        "quality_reason": "observed_coverage_below_minimum" if not quality_passed else None,
        "min_observed_coverage_percent": minimum_coverage if kind == "energy" else None,
        "coverage_percent": round(min(100, 100 * seconds / expected), 3),
        "observed_coverage_percent": round(observed_coverage, 3),
        "counter_gap_bridged_count": bridged_count,
        "counter_gap_bridged_seconds": round(bridged_seconds, 3),
        "counter_gap_longest_seconds": round(longest_gap, 3),
        "counter_gap_boundary_interpolations": boundary_bridges,
        "counter_gap_limit_seconds": gap_limit if kind == "energy" else None,
        "partial_energy_kwh": round(total, 6),
        "energy_kwh": round(total, 6) if complete else None,
        "counter_resets": resets,
        "ambiguous_resets": ambiguous,
        "method": "energy_counter" if kind == "energy" else "power_trapezoid",
        "samples": len(samples),
        "kind": kind,
    }


def choose_actuals(observations, start, end, *, settings=None):
    groups = {}
    for row in observations:
        if row.get("kind") in ("energy", "power"):
            groups.setdefault((row["kind"], row["entity_id"]), []).append(row)
    estimates = []
    for (kind, entity_id), rows in groups.items():
        result = integrate_actuals(rows, kind, start, end, settings=settings)
        result["entity_id"] = entity_id
        estimates.append(result)
    for kind in ("energy", "power"):
        complete = [result for result in estimates if result["kind"] == kind and result["complete"]]
        if len(complete) > 1:
            return {"status": "ambiguous_actuals", "coverage_percent": 100, "energy_kwh": None}
        if complete:
            return {"status": "ok", **complete[0]}
    if estimates:
        # A partial estimate is diagnostic only and never becomes the full-day actual yield.
        best = max(estimates, key=lambda row: row["coverage_percent"])
        status = (
            "insufficient_counter_coverage"
            if best["time_coverage_complete"] and not best["quality_passed"]
            else "incomplete_actuals"
        )
        return {"status": status, **best}
    return {"status": "no_actuals", "coverage_percent": 0, "energy_kwh": None}


def comparison_result(day, zone, forecast, observations, *, now, settings=None):
    settings = settings or ComparisonSettings()
    start, end = day_bounds(day, zone)
    actual = choose_actuals(observations, start, end, settings=settings)
    result = {
        "comparison_schema_version": COMPARISON_VERSION,
        "actual_evaluation_version": ACTUAL_EVALUATION_VERSION,
        "comparison_settings": settings.model_dump(mode="json"),
        "date": day.isoformat(),
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "timezone": zone,
        "calculated_at": timestamp(now).isoformat(),
        "formula": "actual_minus_forecast",
        "forecast_kwh": None,
        "actual_kwh": actual.get("energy_kwh"),
        "error_kwh": None,
        "error_percent": None,
        "actual": actual,
        "coverage_percent": actual["coverage_percent"],
        "status": actual["status"] if forecast is not None else "no_forecast",
    }
    if forecast is not None:
        result.update(forecast_kwh=round(forecast["energy_kwh"], 6), forecast=forecast["reference"])
    if result["status"] == "ok":
        error = result["actual_kwh"] - result["forecast_kwh"]
        result["error_kwh"] = round(error, 6)
        if result["forecast_kwh"] > 0:
            result["error_percent"] = round(100 * error / result["forecast_kwh"], 3)
    return result
