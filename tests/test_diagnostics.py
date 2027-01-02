import csv
import gzip
import importlib.util
import json
import sqlite3
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event

import pytest
from test_comparison import observations

from pvprog.archive import ForecastArchive, utc_text
from pvprog.calibration import apply_calibration
from pvprog.config import HorizonPoint
from pvprog.diagnostics import classify, compare_archive, mean_power, plant_regime, quarter_result
from pvprog.engine import calculate_forecast
from pvprog.weather import CLOUD_VARIABLES


@pytest.fixture
def diagnostic_forecast(config, weather):
    for key in CLOUD_VARIABLES:
        weather.hourly[key] = 5.0
    weather = type(weather)(weather.hourly, weather.fetched_at, cloud_status="complete")
    # One clear-horizon array and one always hidden array exercise the plant mixed state.
    config = config.model_copy(update={"forecast_days": 1})
    start = datetime(2026, 6, 21, 5, 47, tzinfo=timezone.utc)
    base = {"ost": (HorizonPoint(azimuth_deg=0, elevation_deg=80),), "west": ()}
    data = calculate_forecast(
        config, weather, start=start, generated_at=start, base_horizon=base, diagnostics=True
    )
    return config, weather, base, data


def test_recording_is_optional_and_does_not_change_physics(diagnostic_forecast):
    config, weather, base, data = diagnostic_forecast
    ordinary = calculate_forecast(
        config,
        weather,
        start=data["forecast_start"],
        generated_at=data["generated_at"],
        base_horizon=base,
    )
    assert "diagnostics" not in ordinary
    assert data["intervals"] == ordinary["intervals"] and data["summary"] == ordinary["summary"]
    rows = data["diagnostics"]["intervals"]
    assert len(rows) == 95  # Unaligned edge quarters are omitted, never presented as full.
    first = rows[0]
    assert first["start"] == "2026-06-21T06:00:00+00:00"
    assert first["weather"]["cloud_cover"] == 5
    assert first["regime"] == "mixed"
    hidden = first["arrays"]["ost"]
    visible = first["arrays"]["west"]
    assert hidden["regime"] == "hidden" and visible["regime"] == "visible"
    assert hidden["direct_before_w_m2"] > 0
    assert hidden["direct_after_w_m2"] == hidden["circumsolar_after_w_m2"] == 0
    assert hidden["sky_after_w_m2"] > 0
    assert hidden["ground_before_w_m2"] == hidden["ground_after_w_m2"] > 0
    assert len(hidden["sun_visible_minutes"]) == len(hidden["horizon_minutes_deg"]) == 15
    assert not any(hidden["sun_visible_minutes"]) and all(visible["sun_visible_minutes"])
    assert hidden["horizon_margin_max_deg"] < 0 and hidden["horizon_deg"] == 80
    assert any(row["regime"] == "night" for row in rows)
    json.dumps(data, allow_nan=False)


@pytest.mark.parametrize(
    "visible,daylight,expected",
    [
        ([False] * 15, [False] * 15, "night"),
        ([False] * 15, [True] * 15, "hidden"),
        ([True] * 15, [True] * 15, "visible"),
        ([False] * 7 + [True] * 8, [True] * 15, "transition"),
        ([False] * 15, [False] * 7 + [True] * 8, "transition"),
    ],
)
def test_regimes_are_geometry_not_clouds(visible, daylight, expected):
    assert classify(visible, daylight) == expected
    assert plant_regime(["visible", "hidden"]) == "mixed"
    assert plant_regime(["transition", "hidden"]) == "transition"


def test_calibrated_diagnostic_power_matches_published_curve(diagnostic_forecast):
    config, _, _, raw = diagnostic_forecast
    corrected = apply_calibration(raw, config, {"factor": 1.2})
    for row in corrected["diagnostics"]["intervals"]:
        start, end = datetime.fromisoformat(row["start"]), datetime.fromisoformat(row["end"])
        assert row["raw_forecast_power_w"] == mean_power(raw["intervals"], start, end)
        assert row["forecast_power_w"] == mean_power(corrected["intervals"], start, end)
        assert row["calibration_factor"] == 1.2
    assert (
        raw["diagnostics"]["intervals"][0]["arrays"]
        == corrected["diagnostics"]["intervals"][0]["arrays"]
    )


def test_quarter_comparison_requires_complete_fresh_power(diagnostic_forecast):
    _, _, _, data = diagnostic_forecast
    row = data["diagnostics"]["intervals"][0]
    start, end = datetime.fromisoformat(row["start"]), datetime.fromisoformat(row["end"])
    samples = observations(start, end, "power", power=1000)
    compared = quarter_result(row, samples, "sensor.pv")
    assert compared["actual_power_w"] == 1000 and compared["actual"]["coverage_percent"] == 100
    assert compared["error_w"] == pytest.approx(1000 - row["forecast_power_w"])
    samples[7]["status"] = "unavailable"
    incomplete = quarter_result(row, samples, "sensor.pv")
    assert incomplete["status"] == "incomplete_actuals"
    assert incomplete["actual_power_w"] is None and incomplete["error_w"] is None
    assert quarter_result(row, samples, "sensor.other")["status"] == "no_actuals"


def seed(archive, config, data):
    issued = datetime.fromisoformat(data["generated_at"])
    configuration = {
        "plant": config.model_dump(mode="json"),
        "actual_sensors": {"power": "sensor.pv"},
    }
    saved = archive.save_forecast(data, configuration, "test", now=issued + timedelta(seconds=30))
    row = data["diagnostics"]["intervals"][0]
    start, end = datetime.fromisoformat(row["start"]), datetime.fromisoformat(row["end"])
    archive.save_actuals(observations(start, end, "power"), now=end + timedelta(minutes=1))
    return saved, configuration, start, end


def test_archived_quarters_pin_prior_forecast_and_export(diagnostic_forecast, tmp_path):
    config, _, _, raw = diagnostic_forecast
    data = apply_calibration(raw, config, {"factor": 1.2})
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    saved, configuration, start, end = seed(archive, config, data)
    late = deepcopy(data)
    late["generated_at"] = (start + timedelta(minutes=1)).isoformat()
    late["diagnostics"]["intervals"][0]["forecast_power_w"] = 1000
    archive.save_forecast(late, configuration, "test", now=start + timedelta(minutes=2))
    result = compare_archive(archive, config, "sensor.pv", now=end + timedelta(minutes=5))
    assert result["groups"]["mixed"]["compared_intervals"] == 1
    with sqlite3.connect(archive.path) as connection:
        blob = connection.execute(
            "SELECT payload_gzip FROM diagnostic_comparisons WHERE start=?", (utc_text(start),)
        ).fetchone()[0]
    compared = json.loads(gzip.decompress(blob))
    assert compared["forecast"]["id"] == saved["id"]
    assert compared["regime"] == "mixed" and compared["calibration_factor"] == 1.2
    assert compared["actual_power_w"] == 1000
    assert compared["arrays"]["ost"]["sun_visible_minutes"] == [False] * 15
    reopened = ForecastArchive(archive.path)
    assert compare_archive(reopened, config, "sensor.pv", now=end + timedelta(minutes=6)) == result
    spec = importlib.util.spec_from_file_location(
        "export_diagnostics", Path(__file__).parents[1] / "scripts/export-diagnostics.py"
    )
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    target = tmp_path / "diagnostics.csv"
    assert export.export(archive.path, target, array="ost") == 1
    with target.open(encoding="utf-8-sig", newline="") as handle:
        exported = list(csv.DictReader(handle))
    assert exported[0]["array_regime"] == "hidden" and exported[0]["actual_power_w"] == "1000.0"
    assert json.loads(exported[0]["array_sun_visible_minutes"]) == [False] * 15
    export.export(archive.path, tmp_path / "all.jsonl", format="jsonl")
    assert any(
        json.loads(line).get("status") == "ok"
        for line in (tmp_path / "all.jsonl").read_text().splitlines()
    )


def test_retention_and_incomplete_retries(diagnostic_forecast, tmp_path):
    config, _, _, data = diagnostic_forecast
    archive = ForecastArchive(tmp_path / "archive.sqlite3", retention_days=2)
    _, _, start, end = seed(archive, config, data)
    with sqlite3.connect(archive.path) as connection:
        connection.execute("DELETE FROM actuals")
    first = compare_archive(archive, config, "sensor.pv", now=end + timedelta(minutes=5))
    assert first["compared_intervals"] == 0
    archive.save_actuals(observations(start, end, "power"), now=end + timedelta(minutes=6))
    assert (
        compare_archive(archive, config, "sensor.pv", now=end + timedelta(minutes=7))[
            "compared_intervals"
        ]
        == 1
    )
    later = end + timedelta(days=3)
    archive.compare_days(now=later)
    with sqlite3.connect(archive.path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM diagnostic_runs").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM diagnostic_comparisons").fetchone()[0] == 0


def test_full_week_has_complete_quarters_and_json_safe_missing_clouds(config, weather):
    import pandas as pd

    from pvprog.weather import Weather

    config = config.model_copy(update={"forecast_days": 7})
    values = {column: [float(weather.hourly[column].iloc[0])] * 174 for column in weather.hourly}
    extended = Weather(
        pd.DataFrame(values, index=pd.date_range("2026-06-20T23:00Z", periods=174, freq="h")),
        weather.fetched_at,
    )
    data = calculate_forecast(config, extended, start="2026-06-21T00:00Z", diagnostics=True)
    assert len(data["diagnostics"]["intervals"]) == 672
    assert all(row["weather"]["cloud_cover"] is None for row in data["diagnostics"]["intervals"])
    json.dumps(data, allow_nan=False)


@pytest.mark.parametrize("legacy", [False, True])
def test_model_switch_does_not_repeatedly_unpack_incompatible_runs(
    diagnostic_forecast, tmp_path, monkeypatch, legacy
):
    config, _, _, data = diagnostic_forecast
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issued = datetime.fromisoformat(data["generated_at"])
    for i in range(3):
        archive.save_forecast(
            data,
            {"plant": config.model_dump(mode="json"), "actual_sensors": {"power": "sensor.pv"}},
            "0.9.1",
            now=issued + timedelta(seconds=i),
        )
    if legacy:
        with sqlite3.connect(archive.path) as connection:
            connection.execute("DELETE FROM diagnostic_contexts")
    original = gzip.decompress
    unpacked = []

    def counted(blob):
        decoded = original(blob)
        if decoded.startswith(b'{"archive_schema_version":'):
            unpacked.append(True)
        return decoded

    monkeypatch.setattr(gzip, "decompress", counted)
    changed = config.model_copy(update={"weather_mode": "icon_d2_hybrid"})
    now = datetime.fromisoformat(data["forecast_end"]) + timedelta(minutes=5)
    result = compare_archive(archive, changed, "sensor.pv", now=now)
    assert result["compared_intervals"] == 0
    assert len(unpacked) == (3 if legacy else 0)
    # The compatibility index is persistent across process restarts.
    unpacked.clear()
    compare_archive(ForecastArchive(archive.path), changed, "sensor.pv", now=now)
    assert unpacked == []
    with sqlite3.connect(archive.path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0] == 3


def test_diagnostic_work_can_pause_and_resume_without_pin_of_missing_forecasts(
    diagnostic_forecast, tmp_path
):
    config, _, _, data = diagnostic_forecast
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    _, _, start, end = seed(archive, config, data)
    now = end + timedelta(minutes=5)
    paused = compare_archive(archive, config, "sensor.pv", now=now, max_seconds=0)
    assert paused["analysis_complete"] is False
    with sqlite3.connect(archive.path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM diagnostic_comparisons").fetchone()[0] == 0
    resumed = compare_archive(archive, config, "sensor.pv", now=now, max_seconds=30)
    assert resumed["analysis_complete"] is True
    assert resumed["groups"]["mixed"]["compared_intervals"] == 1
    stopped = Event()
    stopped.set()
    assert not compare_archive(archive, config, "sensor.pv", now=now, stop_event=stopped)[
        "analysis_complete"
    ]


def test_budgeted_diagnostics_advance_across_unfinished_chunks(
    diagnostic_forecast, tmp_path, monkeypatch
):
    import pvprog.diagnostics as diagnostics

    config, _, _, data = diagnostic_forecast
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    _, _, _, end = seed(archive, config, data)
    now = end + timedelta(minutes=5)

    def run_chunk():
        ticks = iter(range(1000))
        monkeypatch.setattr(diagnostics, "monotonic", lambda: next(ticks))
        result = compare_archive(archive, config, "sensor.pv", now=now, max_seconds=4)
        assert not result["analysis_complete"]
        return next(iter(archive._diagnostic_cursors.values()))

    first = run_chunk()
    second = run_chunk()
    assert second > first
    # Unbounded completion includes the earlier chunks and clears the checkpoint.
    result = compare_archive(archive, config, "sensor.pv", now=now)
    assert result["groups"]["mixed"]["compared_intervals"] == 1
    assert archive._diagnostic_cursors == {}
