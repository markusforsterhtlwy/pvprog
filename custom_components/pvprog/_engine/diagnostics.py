"""Optional radiation traces and honest, fixed-quarter power comparisons."""

import gzip
import json
import math
import sqlite3
import zlib
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from time import monotonic

from .comparison import integrate_actuals, timestamp

REGIMES = ("visible", "hidden", "transition", "mixed", "night")
DIAGNOSTIC_VERSION = 1


def mean_power(intervals, start, end):
    """Rebin the published mean powers without using a retrospective today series."""
    cursor, watt_seconds = start, 0.0
    for row in intervals:
        left, right = max(start, timestamp(row["start"])), min(end, timestamp(row["end"]))
        if right <= left:
            continue
        if left != cursor or not math.isfinite(row["power_w"]) or row["power_w"] < 0:
            raise ValueError("Incomplete diagnostic forecast")
        watt_seconds += row["power_w"] * (right - left).total_seconds()
        cursor = right
    if cursor != end:
        raise ValueError("Incomplete diagnostic forecast")
    return round(watt_seconds / (end - start).total_seconds(), 6)


def classify(visible, daylight):
    if not any(daylight):
        return "night"
    if not all(daylight) or (any(visible) and not all(visible)):
        return "transition"
    return "visible" if all(visible) else "hidden"


def plant_regime(states):
    values = set(states)
    if len(values) == 1:
        return next(iter(values))
    if "transition" in values:
        return "transition"
    return "mixed"


def radiation_intervals(times, met, details, intervals, cloud_status, *, weather_inputs=None):
    import numpy as np

    from .weather import CLOUD_VARIABLES

    rows = []
    recorded_weather = {row["end"]: row for row in (weather_inputs or {}).get("intervals", [])}
    # Minute centres must cover all 15 minutes; omit incomplete edge quarters.
    left = (times[0] - timedelta(seconds=30)).ceil("15min")
    limit = times[-1] + timedelta(seconds=30)
    while left + timedelta(minutes=15) <= limit:
        right = left + timedelta(minutes=15)
        section = (times >= left) & (times < right)
        if int(section.sum()) != 15:
            raise ValueError("Diagnostic quarter requires 15 model minutes")
        arrays = {}
        for key, detail in details.items():
            visible = detail["sun_visible"][section]
            daylight = detail["daylight"][section]
            margin = detail["horizon_margin_deg"][section]
            angles = np.radians(detail["sun_azimuth_deg"][section])
            values = {
                "regime": classify(visible, daylight),
                "sun_visible": bool(visible.all()),
                "sun_visible_fraction": round(float(visible.mean()), 6),
                "daylight_fraction": round(float(daylight.mean()), 6),
                "sun_azimuth_deg": round(
                    float(
                        np.degrees(np.arctan2(np.sin(angles).mean(), np.cos(angles).mean())) % 360
                    ),
                    6,
                ),
                "horizon_margin_min_deg": round(float(margin.min()), 6),
                "horizon_margin_max_deg": round(float(margin.max()), 6),
                # Preserve all minute decisions, including transitions inside the quarter.
                "sun_visible_minutes": [bool(value) for value in visible],
                "daylight_minutes": [bool(value) for value in daylight],
                "sun_elevation_minutes_deg": [
                    round(float(value), 6) for value in detail["sun_elevation_deg"][section]
                ],
                "sun_azimuth_minutes_deg": [
                    round(float(value), 6) for value in detail["sun_azimuth_deg"][section]
                ],
                "horizon_minutes_deg": [
                    round(float(value), 6) for value in detail["horizon_deg"][section]
                ],
            }
            for field, raw in detail.items():
                if field in ("sun_visible", "daylight", "sun_azimuth_deg"):
                    continue
                values[field] = round(
                    float(raw[section].mean() if isinstance(raw, np.ndarray) else raw), 6
                )
            arrays[key] = values
        weather = {}
        for field in ("ghi", "dni", "dhi", "temp_air", "wind_speed", *CLOUD_VARIABLES):
            values = met.loc[section, field].to_numpy() if field in met else np.array([np.nan])
            weather[field] = round(float(values.mean()), 6) if np.isfinite(values).all() else None
        start, end = left.to_pydatetime(), right.to_pydatetime()
        if end.isoformat() in recorded_weather:
            weather.update(
                {
                    key: value
                    for key, value in recorded_weather[end.isoformat()].items()
                    if key not in ("start", "end")
                }
            )
        raw_power = mean_power(intervals, start, end)
        rows.append(
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "regime": plant_regime(a["regime"] for a in arrays.values()),
                "arrays": arrays,
                "weather": weather,
                "raw_forecast_power_w": raw_power,
                "forecast_power_w": raw_power,
            }
        )
        left = right
    return {
        "version": DIAGNOSTIC_VERSION,
        "interval_minutes": 15,
        "minute_geometry": "samples at start + 30s + n * 60s",
        "visibility_definition": "apparent_sun_elevation > local_horizon; independent_of_clouds",
        "irradiance_unit": "W/m²",
        "cloud_unit": "%",
        "cloud_status": cloud_status,
        "cloud_time_basis": "recorded_API_instant_at_interval_end_with_explicit_fallbacks",
        "power_time_basis": "rebinned_published_15_minute_mean_power",
        "intervals": rows,
    }


def corrected_diagnostics(data):
    """Keep geometry/irradiance raw while recording the actual calibrated power forecast."""
    if "diagnostics" not in data:
        return
    for row in data["diagnostics"]["intervals"]:
        row["forecast_power_w"] = mean_power(
            data["intervals"], timestamp(row["start"]), timestamp(row["end"])
        )
        row["calibration_factor"] = data.get("calibration", {}).get("factor", 1)


def quarter_result(row, observations, source):
    start, end = timestamp(row["start"]), timestamp(row["end"])
    samples = [
        sample
        for sample in observations
        if sample.get("kind") == "power" and sample.get("entity_id") == source
    ]
    actual = integrate_actuals(samples, "power", start, end)
    result = {
        **row,
        "version": DIAGNOSTIC_VERSION,
        "status": "ok"
        if actual["complete"]
        else ("incomplete_actuals" if samples else "no_actuals"),
        "actual": {**actual, "entity_id": source},
        "actual_power_w": None,
        "error_w": None,
        "raw_error_w": None,
    }
    if actual["complete"]:
        # partial_energy_kwh retains the same six-decimal accuracy as the archive integrator.
        power = round(actual["energy_kwh"] * 3_600_000 / (end - start).total_seconds(), 6)
        result.update(
            actual_power_w=power,
            error_w=round(power - row["forecast_power_w"], 6),
            raw_error_w=round(power - row["raw_forecast_power_w"], 6),
        )
        if "geosphere_raw_forecast_power_w" in row:
            reference_error = power - row["geosphere_raw_forecast_power_w"]
            result.update(
                geosphere_raw_error_w=round(reference_error, 6),
                raw_absolute_error_improvement_w=round(
                    abs(reference_error) - abs(result["raw_error_w"]), 6
                ),
            )
    return result


def summary(rows, start, end):
    groups = {}
    for regime in REGIMES:
        all_rows = [row for row in rows if row.get("regime") == regime]
        valid = [row for row in all_rows if row["status"] == "ok"]
        values = {
            "intervals": len(all_rows),
            "compared_intervals": len(valid),
            "mean_error_w": None,
            "mean_raw_error_w": None,
            "mae_w": None,
            "raw_mae_w": None,
        }
        if valid:
            for field, column, absolute in (
                ("mean_error_w", "error_w", False),
                ("mean_raw_error_w", "raw_error_w", False),
                ("mae_w", "error_w", True),
                ("raw_mae_w", "raw_error_w", True),
            ):
                values[field] = round(
                    sum(abs(row[column]) if absolute else row[column] for row in valid)
                    / len(valid),
                    6,
                )
        paired = [row for row in valid if "geosphere_raw_error_w" in row]
        values["model_compared_intervals"] = len(paired)
        if paired:
            values["geosphere_raw_mae_w"] = round(
                sum(abs(row["geosphere_raw_error_w"]) for row in paired) / len(paired), 6
            )
            values["hybrid_raw_paired_mae_w"] = round(
                sum(abs(row["raw_error_w"]) for row in paired) / len(paired), 6
            )
            values["raw_mae_improvement_w"] = round(
                values["geosphere_raw_mae_w"] - values["hybrid_raw_paired_mae_w"], 6
            )
        groups[regime] = values
    valid_count = sum(row["status"] == "ok" for row in rows)
    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "status": "ready"
        if rows and valid_count == len(rows)
        else ("partial" if valid_count else "waiting"),
        "compared_intervals": valid_count,
        "intervals": len(rows),
        "groups": groups,
        "formula": "actual_minus_forecast",
        "interval_minutes": 15,
        "missing_cloud_intervals": sum(
            row.get("weather", {}).get("cloud_cover") is None for row in rows
        ),
    }


def compare_archive(archive, plant, source, *, now=None, max_seconds=None, stop_event=None):
    from .archive import utc_text
    from .calibration import plant_signature

    now = timestamp(now or datetime.now(timezone.utc))
    # Wait five minutes for an observation beyond the boundary; all quarters are UTC aligned.
    boundary = now - timedelta(minutes=5)
    end = boundary.replace(minute=boundary.minute // 15 * 15, second=0, microsecond=0)
    begin = end - timedelta(hours=48)
    signature = plant_signature(plant)
    context = signature + ":" + source
    rows = []
    deadline = None if max_seconds is None else monotonic() + max_seconds

    def interrupted():
        return (stop_event is not None and stop_event.is_set()) or (
            deadline is not None and monotonic() >= deadline
        )

    complete = True
    rejected = set()
    with archive._connection(now) as connection:
        measured = [
            json.loads(row[0])
            for row in connection.execute(
                "SELECT payload FROM actuals WHERE kind='power' AND entity_id=? "
                "AND recorded_at>=? AND recorded_at<=? ORDER BY recorded_at, id",
                (
                    source,
                    utc_text(begin - timedelta(minutes=5)),
                    utc_text(min(now, end + timedelta(minutes=5))),
                ),
            )
        ]
        measured_times = [timestamp(row["recorded_at"]) for row in measured]
        last_id, last_prediction, last_configuration = None, None, None
        last_intervals = {}
        cursor = archive._diagnostic_cursors.get(context, begin)
        if not begin <= cursor < end:
            cursor = begin
        while cursor < end:
            if interrupted():
                complete = False
                break
            right = cursor + timedelta(minutes=15)
            saved = connection.execute(
                "SELECT payload_gzip FROM diagnostic_comparisons WHERE start=? AND context=?",
                (utc_text(cursor), context),
            ).fetchone()
            cached = json.loads(gzip.decompress(saved[0])) if saved else None
            if cached and cached.get("version") == DIAGNOSTIC_VERSION and cached["status"] == "ok":
                result = cached
            else:
                result = {
                    "start": cursor.isoformat(),
                    "end": right.isoformat(),
                    "version": DIAGNOSTIC_VERSION,
                    "status": "no_forecast",
                }
                candidates = connection.execute(
                    "SELECT d.forecast_id, d.archived_at FROM diagnostic_runs d "
                    "LEFT JOIN diagnostic_contexts c ON c.forecast_id=d.forecast_id "
                    "WHERE d.archived_at<=? AND d.archived_at>=? "
                    "AND julianday(d.generated_at)<=julianday(?) "
                    "AND julianday(d.forecast_start)<=julianday(?) "
                    "AND julianday(d.forecast_end)>=julianday(?) "
                    "AND (c.context IS NULL OR c.context=?) "
                    "ORDER BY julianday(d.generated_at) DESC, d.archived_at DESC",
                    (
                        utc_text(cursor),
                        utc_text(cursor - timedelta(days=8)),
                        utc_text(cursor),
                        utc_text(cursor),
                        utc_text(right),
                        context,
                    ),
                )
                for record_id, archived_at in candidates:
                    if interrupted():
                        complete = False
                        break
                    if record_id in rejected:
                        continue
                    try:
                        if record_id != last_id:
                            stored = connection.execute(
                                "SELECT payload_gzip FROM forecasts WHERE id=?", (record_id,)
                            ).fetchone()
                            if stored is None:
                                rejected.add(record_id)
                                continue
                            blob = stored[0]
                            payload = json.loads(gzip.decompress(blob))
                            last_prediction = payload["forecast"]
                            last_configuration = payload["configuration"]
                            saved_context = (
                                plant_signature(last_configuration["plant"])
                                + ":"
                                + (last_configuration.get("actual_sensors", {}).get("power") or "")
                            )
                            connection.execute(
                                "INSERT OR REPLACE INTO diagnostic_contexts VALUES (?, ?)",
                                (record_id, saved_context),
                            )
                            if saved_context != context:
                                rejected.add(record_id)
                                continue
                            last_intervals = {
                                timestamp(row["start"]): row
                                for row in last_prediction["diagnostics"]["intervals"]
                            }
                            last_id = record_id
                        if (
                            plant_signature(last_configuration["plant"]) != signature
                            or last_configuration.get("actual_sensors", {}).get("power") != source
                            or timestamp(last_prediction["generated_at"]) > cursor
                            or timestamp(last_prediction["forecast_start"]) > cursor
                            or last_prediction["diagnostics"]["version"] != DIAGNOSTIC_VERSION
                        ):
                            continue
                        interval = last_intervals.get(cursor)
                        if interval is None or timestamp(interval["end"]) != right:
                            continue
                        nearby = measured[
                            bisect_left(
                                measured_times, cursor - timedelta(minutes=5)
                            ) : bisect_right(measured_times, right + timedelta(minutes=5))
                        ]
                        result = quarter_result(interval, nearby, source)
                        result["forecast"] = {
                            "id": record_id,
                            "archived_at": archived_at,
                            "generated_at": last_prediction["generated_at"],
                            "weather_model": last_prediction["weather"].get("model"),
                        }
                        result["cloud_status"] = last_prediction["diagnostics"]["cloud_status"]
                        break
                    except (
                        OSError,
                        EOFError,
                        zlib.error,
                        ValueError,
                        KeyError,
                        TypeError,
                        AttributeError,
                    ):
                        if record_id != last_id:
                            rejected.add(record_id)
                        last_id = None
                        result["status"] = "invalid_forecast"
                        continue
                if not complete:
                    # No candidate decision yet: do not pin a fake no_forecast result.
                    break
                connection.execute(
                    "INSERT INTO diagnostic_comparisons VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(start, context) DO UPDATE SET payload_gzip=excluded.payload_gzip",
                    (
                        utc_text(cursor),
                        utc_text(right),
                        context,
                        gzip.compress(json.dumps(result, allow_nan=False).encode(), mtime=0),
                    ),
                )
            cursor = right
        if complete:
            archive._diagnostic_cursors.pop(context, None)
        else:
            archive._diagnostic_cursors[context] = cursor
        # A resumed chunk must include earlier chunks in the visible 24-hour
        # summary, rather than silently dropping their already computed values.
        rows = [
            json.loads(gzip.decompress(row[0]))
            for row in connection.execute(
                "SELECT payload_gzip FROM diagnostic_comparisons WHERE context=? "
                "AND start>=? AND start<? ORDER BY start",
                (context, utc_text(end - timedelta(hours=24)), utc_text(end)),
            )
        ]
    result = summary(rows, end - timedelta(hours=24), end)
    if max_seconds is not None or stop_event is not None:
        result["analysis_complete"] = complete
    return result


def recent_comparisons(archive, plant, source, limit=96):
    """Read-only bounded download; callers run this in the executor."""
    from .calibration import plant_signature

    if not source or not archive.path.is_file():
        return []
    context = plant_signature(plant) + ":" + source
    with sqlite3.connect(archive.path.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "SELECT payload_gzip FROM diagnostic_comparisons WHERE context=? "
            "ORDER BY start DESC LIMIT ?",
            (context, limit),
        ).fetchall()
    return [json.loads(gzip.decompress(row[0])) for row in reversed(rows)]
