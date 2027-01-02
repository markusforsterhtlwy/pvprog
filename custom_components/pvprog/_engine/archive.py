"""Local, versioned forecast snapshots and raw actual observations.

Connections and all filesystem work belong in a worker. Retention uses recording
time, not forecast target time. Stored forecasts are immutable gzip JSON blobs.
"""

import gzip
import json
import sqlite3
import zlib
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

SCHEMA_VERSION = 1


def utc_text(value):
    if value.tzinfo is None:
        raise ValueError("Archive timestamps require a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


class ForecastArchive:
    def __init__(self, path: Path, retention_days=90):
        if type(retention_days) is not int or not 1 <= retention_days <= 365:
            raise ValueError("Archive retention must be 1–365 days")
        self.path, self.retention_days = path, retention_days
        self._lock = Lock()
        self._last_prune_day = None
        self._diagnostic_cursors = {}

    @contextmanager
    def _connection(self, now):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=10)
            try:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, SCHEMA_VERSION):
                    raise ValueError("Unsupported forecast archive version")
                with connection:
                    connection.execute("""CREATE TABLE IF NOT EXISTS forecasts (
                        id TEXT PRIMARY KEY, archived_at TEXT NOT NULL,
                        generated_at TEXT NOT NULL, forecast_start TEXT NOT NULL,
                        forecast_end TEXT NOT NULL, payload_gzip BLOB NOT NULL)""")
                    connection.execute("""CREATE INDEX IF NOT EXISTS forecasts_archived_at
                        ON forecasts(archived_at)""")
                    connection.execute("""CREATE TABLE IF NOT EXISTS actuals (
                        id INTEGER PRIMARY KEY, recorded_at TEXT NOT NULL,
                        kind TEXT NOT NULL, entity_id TEXT NOT NULL,
                        payload TEXT NOT NULL)""")
                    connection.execute("""CREATE INDEX IF NOT EXISTS actuals_recorded_at
                        ON actuals(recorded_at)""")
                    connection.execute("""CREATE TABLE IF NOT EXISTS daily_comparisons (
                        day TEXT PRIMARY KEY, period_end TEXT NOT NULL, payload TEXT NOT NULL)""")
                    connection.execute("""CREATE TABLE IF NOT EXISTS daily_comparison_history (
                        day TEXT NOT NULL, policy TEXT NOT NULL, period_end TEXT NOT NULL,
                        payload TEXT NOT NULL, PRIMARY KEY(day, policy))""")
                    connection.execute("""CREATE TABLE IF NOT EXISTS diagnostic_runs (
                        forecast_id TEXT PRIMARY KEY, archived_at TEXT NOT NULL,
                        generated_at TEXT NOT NULL, forecast_start TEXT NOT NULL,
                        forecast_end TEXT NOT NULL)""")
                    connection.execute("""CREATE INDEX IF NOT EXISTS diagnostic_runs_archived_at
                        ON diagnostic_runs(archived_at)""")
                    # Separate additive table: older versions still insert five
                    # values into diagnostic_runs, so do not add a column there.
                    connection.execute("""CREATE TABLE IF NOT EXISTS diagnostic_contexts (
                        forecast_id TEXT PRIMARY KEY, context TEXT NOT NULL)""")
                    connection.execute("""CREATE TABLE IF NOT EXISTS diagnostic_comparisons (
                        start TEXT NOT NULL, end TEXT NOT NULL, context TEXT NOT NULL,
                        payload_gzip BLOB NOT NULL, PRIMARY KEY(start, context))""")
                    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                    yield connection
                    today = now.astimezone(timezone.utc).date()
                    if self._last_prune_day != today:
                        cutoff = utc_text(now - timedelta(days=self.retention_days))
                        connection.execute("DELETE FROM forecasts WHERE archived_at < ?", (cutoff,))
                        connection.execute("DELETE FROM actuals WHERE recorded_at < ?", (cutoff,))
                        connection.execute(
                            "DELETE FROM daily_comparisons WHERE period_end < ?", (cutoff,)
                        )
                        connection.execute(
                            "DELETE FROM daily_comparison_history WHERE period_end < ?", (cutoff,)
                        )
                        connection.execute(
                            "DELETE FROM diagnostic_runs WHERE forecast_id NOT IN "
                            "(SELECT id FROM forecasts)"
                        )
                        connection.execute(
                            "DELETE FROM diagnostic_comparisons WHERE end < ?", (cutoff,)
                        )
                        connection.execute(
                            "DELETE FROM diagnostic_contexts WHERE forecast_id NOT IN "
                            "(SELECT id FROM forecasts)"
                        )
                self._last_prune_day = today
            finally:
                connection.close()

    def save_forecast(self, forecast, configuration, integration_version, *, now=None):
        now = now or datetime.now(timezone.utc)
        archived_at = utc_text(now)
        record_id = uuid4().hex
        payload = {
            "archive_schema_version": SCHEMA_VERSION,
            "id": record_id,
            "archived_at": archived_at,
            "integration_version": integration_version,
            "configuration": configuration,
            "forecast": forecast,
        }
        blob = gzip.compress(
            json.dumps(payload, ensure_ascii=False, allow_nan=False).encode(),
            compresslevel=6,
            mtime=0,
        )
        with self._connection(now) as connection:
            connection.execute(
                "INSERT INTO forecasts VALUES (?, ?, ?, ?, ?, ?)",
                (
                    record_id,
                    archived_at,
                    forecast["generated_at"],
                    forecast["forecast_start"],
                    forecast["forecast_end"],
                    blob,
                ),
            )
            if "diagnostics" in forecast:
                connection.execute(
                    "INSERT INTO diagnostic_runs VALUES (?, ?, ?, ?, ?)",
                    (
                        record_id,
                        archived_at,
                        forecast["generated_at"],
                        forecast["forecast_start"],
                        forecast["forecast_end"],
                    ),
                )
                try:
                    from .calibration import plant_signature

                    context = plant_signature(configuration["plant"]) + ":" + (
                        configuration.get("actual_sensors", {}).get("power") or ""
                    )
                except (ValueError, KeyError, TypeError):
                    context = None
                if context is not None:
                    connection.execute(
                        "INSERT INTO diagnostic_contexts VALUES (?, ?)", (record_id, context)
                    )
        return {"status": "ok", "id": record_id, "archived_at": archived_at}

    def save_actuals(self, observations, *, now=None):
        if not observations:
            return
        now = now or datetime.now(timezone.utc)
        with self._connection(now) as connection:
            connection.executemany(
                "INSERT INTO actuals(recorded_at, kind, entity_id, payload) VALUES (?, ?, ?, ?)",
                [
                    (
                        row["recorded_at"],
                        row["kind"],
                        row["entity_id"],
                        json.dumps(row, ensure_ascii=False, allow_nan=False),
                    )
                    for row in observations
                ],
            )

    def compare_days(self, zone="Europe/Vienna", *, now=None, settings=None):
        """Backfill closed days; completed results remain pinned to their original inputs."""
        from zoneinfo import ZoneInfo

        from .comparison import (
            ACTUAL_EVALUATION_VERSION,
            COMPARISON_VERSION,
            ComparisonSettings,
            comparison_result,
            day_bounds,
            forecast_energy,
            timestamp,
        )

        now = now or datetime.now(timezone.utc)
        settings = ComparisonSettings.model_validate(settings or {})

        def policy_key(value):
            normalized = ComparisonSettings.model_validate(value or {}).model_dump(mode="json")
            return json.dumps(normalized, sort_keys=True, separators=(",", ":"))

        policy = policy_key(settings)

        def remember(connection, value, day, end):
            connection.execute(
                "INSERT INTO daily_comparison_history VALUES (?, ?, ?, ?) "
                "ON CONFLICT(day, policy) DO UPDATE SET payload=excluded.payload",
                (
                    day.isoformat(),
                    policy_key(value.get("comparison_settings")),
                    utc_text(end),
                    json.dumps(value, allow_nan=False),
                ),
            )

        local_today = now.astimezone(ZoneInfo(zone)).date()
        yesterday = local_today - timedelta(days=1)
        with self._connection(now) as connection:
            earliest = connection.execute("""SELECT MIN(value) FROM (
                SELECT MIN(archived_at) AS value FROM forecasts
                UNION ALL SELECT MIN(recorded_at) AS value FROM actuals
                UNION ALL SELECT MIN(period_end) AS value FROM daily_comparisons)""").fetchone()[0]
            first = timestamp(earliest).astimezone(ZoneInfo(zone)).date() if earliest else yesterday
            first = max(first, local_today - timedelta(days=self.retention_days))
            first = min(first, yesterday)
        results = []
        day = first
        while day <= yesterday:
            start, end = day_bounds(day, zone)
            with self._connection(now) as connection:
                saved = connection.execute(
                    "SELECT payload FROM daily_comparisons WHERE day=?", (day.isoformat(),)
                ).fetchone()
                cached = json.loads(saved[0]) if saved else None
                restore_history = False
                pinned_id = (cached or {}).get("forecast", {}).get("id")
                if cached and policy_key(cached.get("comparison_settings")) != policy:
                    remember(connection, cached, day, end)
                    previous_policy_result = connection.execute(
                        "SELECT payload FROM daily_comparison_history WHERE day=? AND policy=?",
                        (day.isoformat(), policy),
                    ).fetchone()
                    cached = (
                        json.loads(previous_policy_result[0]) if previous_policy_result else None
                    )
                    restore_history = cached is not None
                if (
                    cached
                    and cached.get("comparison_schema_version") == COMPARISON_VERSION
                    and cached.get("timezone") == zone
                    and (
                        cached["status"] == "ok"
                        or (
                            cached.get("actual_evaluation_version", 1) >= ACTUAL_EVALUATION_VERSION
                            and day < yesterday - timedelta(days=2)
                        )
                    )
                ):
                    if restore_history:
                        connection.execute(
                            "INSERT INTO daily_comparisons VALUES (?, ?, ?) "
                            "ON CONFLICT(day) DO UPDATE SET payload=excluded.payload",
                            (day.isoformat(), utc_text(end), json.dumps(cached, allow_nan=False)),
                        )
                    results.append(cached)
                elif now < end + timedelta(minutes=5):
                    results.append(
                        {"date": day.isoformat(), "status": "pending", "coverage_percent": 0}
                    )
                else:
                    candidates = connection.execute(
                        """SELECT id, archived_at, payload_gzip
                        FROM forecasts WHERE archived_at <= ? AND archived_at >= ?
                        AND julianday(forecast_start) <= julianday(?)
                        AND julianday(forecast_end) >= julianday(?)
                        ORDER BY (id = ?) DESC, julianday(generated_at) DESC,
                        archived_at DESC, id DESC""",
                        (
                            utc_text(start),
                            utc_text(start - timedelta(days=8)),
                            utc_text(start),
                            utc_text(end),
                            pinned_id,
                        ),
                    )
                    selected = None
                    selected_prediction = None
                    invalid_forecasts = 0
                    for record_id, archived_at, blob in candidates:
                        try:
                            payload = json.loads(gzip.decompress(blob))
                            prediction = payload["forecast"]
                            issued = timestamp(prediction["generated_at"])
                            if issued > start:
                                continue
                            energy = forecast_energy(prediction, start, end)
                            weather_model = prediction.get("weather", {}).get("model")
                        except (
                            OSError,
                            EOFError,
                            zlib.error,
                            ValueError,
                            KeyError,
                            TypeError,
                            AttributeError,
                        ):
                            invalid_forecasts += 1
                            continue
                        selected = {
                            "energy_kwh": energy,
                            "reference": {
                                "id": record_id,
                                "generated_at": issued.isoformat(),
                                "archived_at": archived_at,
                                "lead_hours": round((start - issued).total_seconds() / 3600, 4),
                                "weather_model": weather_model,
                            },
                        }
                        selected_prediction = prediction
                        break
                    samples = connection.execute(
                        """SELECT payload FROM actuals
                        WHERE recorded_at >= ? AND recorded_at <= ? ORDER BY recorded_at, id""",
                        (
                            utc_text(start - timedelta(minutes=5)),
                            utc_text(min(now, end + timedelta(minutes=5))),
                        ),
                    )
                    result = comparison_result(
                        day,
                        zone,
                        selected,
                        [json.loads(row[0]) for row in samples],
                        now=now,
                        settings=settings,
                    )
                    result["skipped_invalid_forecasts"] = invalid_forecasts
                    if selected_prediction is not None:
                        from .model_comparison import daily_model_comparison

                        result["model_comparison"] = daily_model_comparison(
                            selected_prediction, start, end, result
                        )
                    if selected is None and invalid_forecasts:
                        result["status"] = "invalid_forecast"
                    connection.execute(
                        "INSERT INTO daily_comparisons VALUES (?, ?, ?) "
                        "ON CONFLICT(day) DO UPDATE SET period_end=excluded.period_end, "
                        "payload=excluded.payload",
                        (day.isoformat(), utc_text(end), json.dumps(result, allow_nan=False)),
                    )
                    remember(connection, result, day, end)
                    results.append(result)
            day += timedelta(days=1)
        return {
            "calculated_at": utc_text(now),
            "timezone": zone,
            "yesterday": results[-1],
            "days": results[-14:],
        }

    def calibration_samples(self, plant, selected, settings, weather_model, *, now=None):
        """Read raw reference runs for complete comparisons, including pre-calibration archives."""
        from .calibration import plant_signature
        from .comparison import day_bounds, forecast_energy, timestamp

        now = now or datetime.now(timezone.utc)
        from zoneinfo import ZoneInfo

        today = now.astimezone(ZoneInfo(plant.site.timezone)).date()
        first = today - timedelta(days=settings.window_days)
        signature = plant_signature(plant)
        samples, skipped = [], 0
        with self._connection(now) as connection:
            results = connection.execute(
                "SELECT payload FROM daily_comparisons WHERE day>=? AND day<? ORDER BY day",
                (first.isoformat(), today.isoformat()),
            ).fetchall()
            for (text,) in results:
                try:
                    result = json.loads(text)
                    if result["status"] != "ok":
                        continue
                    start, end = day_bounds(
                        timestamp(result["period_start"])
                        .astimezone(ZoneInfo(plant.site.timezone))
                        .date(),
                        plant.site.timezone,
                    )
                    if result["timezone"] != plant.site.timezone or end > now:
                        continue
                    if settings.since is not None and start < settings.since:
                        continue
                    actual = result["actual"]
                    if (
                        not actual["complete"]
                        or actual["entity_id"] != selected.get(actual["kind"])
                        or actual.get("ambiguous_resets", 0)
                    ):
                        continue
                    saved = connection.execute(
                        "SELECT archived_at, payload_gzip FROM forecasts WHERE id=?",
                        (result["forecast"]["id"],),
                    ).fetchone()
                    if not saved:
                        continue
                    payload = json.loads(gzip.decompress(saved[1]))
                    if plant_signature(payload["configuration"]["plant"]) != signature:
                        continue
                    prediction = payload["forecast"]
                    if (
                        timestamp(saved[0]) > start
                        or timestamp(prediction["generated_at"]) > start
                        or prediction.get("weather", {}).get("model") != weather_model
                    ):
                        continue
                    # Check the measured source was selected when the run was recorded too.
                    old_sources = payload["configuration"].get("actual_sensors", {})
                    if old_sources.get(actual["kind"]) != actual["entity_id"]:
                        continue
                    if (
                        prediction.get("calibration", {}).get("factor", 1) != 1
                        and "uncalibrated" not in prediction
                    ):
                        raise ValueError("Calibrated archive is missing its raw forecast")
                    raw = prediction.get("uncalibrated", prediction)
                    samples.append(
                        {
                            "date": result["date"],
                            "forecast_id": result["forecast"]["id"],
                            "raw_forecast_kwh": forecast_energy(raw, start, end),
                            "actual_kwh": result["actual_kwh"],
                            "source": actual["entity_id"],
                            "method": actual["method"],
                        }
                    )
                except (
                    OSError,
                    EOFError,
                    zlib.error,
                    ValueError,
                    KeyError,
                    TypeError,
                    AttributeError,
                ):
                    skipped += 1
        return samples, {"invalid_archive_days": skipped, "plant_signature": signature}
