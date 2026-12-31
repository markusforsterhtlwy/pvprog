import gzip
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from pvprog.archive import ForecastArchive


def forecast(now):
    return {
        "generated_at": now.isoformat(),
        "forecast_start": now.isoformat(),
        "forecast_end": (now + timedelta(hours=48)).isoformat(),
        "intervals": [{"power_w": 123.0, "energy_kwh": 0.03075}],
    }


def rows(path, table):
    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]


def test_archive_keeps_distinct_immutable_runs_and_configuration(tmp_path):
    now = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
    archive = ForecastArchive(tmp_path / "plant/archive.sqlite3")
    assert not archive.path.exists()  # No I/O while constructing a coordinator.
    data = forecast(now)
    config = {"plant": {"name": "Erste Anlage"}, "actual_sensors": {"power": "sensor.pv"}}
    first = archive.save_forecast(data, config, "0.4.0", now=now)
    config["plant"]["name"] = "Geänderte Anlage"
    data["intervals"][0]["power_w"] = 999
    second = archive.save_forecast(data, config, "0.4.0", now=now)
    records = {
        row["id"]: json.loads(gzip.decompress(row["payload_gzip"]))
        for row in rows(archive.path, "forecasts")
    }
    assert first["id"] != second["id"] and len(records) == 2
    stored = records[first["id"]]
    assert stored["configuration"]["plant"]["name"] == "Erste Anlage"
    assert stored["forecast"]["intervals"][0]["power_w"] == 123
    assert stored["archive_schema_version"] == 1
    assert stored["integration_version"] == "0.4.0"


def test_retention_uses_recording_time_and_cleans_forecasts_and_actuals(tmp_path):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    archive = ForecastArchive(tmp_path / "archive.sqlite3", retention_days=2)
    old = archive.save_forecast(forecast(now), {}, "test", now=now)
    archive.save_actuals(
        [
            {
                "recorded_at": now.isoformat(timespec="microseconds"),
                "kind": "energy",
                "entity_id": "sensor.yield",
                "value": 50,
            }
        ],
        now=now,
    )
    later = now + timedelta(days=3)
    new = archive.save_forecast(forecast(later), {}, "test", now=later)
    assert {row["id"] for row in rows(archive.path, "forecasts")} == {new["id"]}
    assert old["id"] != new["id"]
    assert rows(archive.path, "actuals") == []


def test_invalid_snapshot_does_not_replace_previous_data(tmp_path):
    now = datetime.now(timezone.utc)
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    archive.save_forecast(forecast(now), {}, "test")
    invalid = forecast(now)
    invalid["intervals"][0]["power_w"] = float("nan")
    with pytest.raises(ValueError):
        archive.save_forecast(invalid, {}, "test")
    assert len(rows(archive.path, "forecasts")) == 1
    with sqlite3.connect(archive.path) as connection:
        connection.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="version"):
        archive.save_forecast(forecast(now), {}, "test")
    assert len(rows(archive.path, "forecasts")) == 1


def test_actuals_keep_counter_reset_and_gap_instead_of_inventing_energy(tmp_path):
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    now = datetime.now(timezone.utc)
    observations = [
        {
            "recorded_at": (now + timedelta(minutes=i)).isoformat(timespec="microseconds"),
            "kind": "energy",
            "entity_id": "sensor.yield",
            "value": value,
            "unit": "kWh",
            "status": "unavailable" if value is None else "ok",
            "state_class": "total_increasing",
        }
        for i, value in enumerate((12.5, None, 0, 0.1))
    ]
    archive.save_actuals(observations, now=now)
    assert [json.loads(row["payload"])["value"] for row in rows(archive.path, "actuals")] == [
        12.5,
        None,
        0,
        0.1,
    ]
