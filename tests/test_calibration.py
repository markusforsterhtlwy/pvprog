from copy import deepcopy
from datetime import date, datetime, timedelta

import pytest
from test_comparison import observations, prediction

from pvprog.archive import ForecastArchive
from pvprog.calibration import (
    CalibrationSettings,
    apply_calibration,
    fit_calibration,
    plant_signature,
)
from pvprog.comparison import day_bounds
from pvprog.engine import calculate_forecast


def training(ratios):
    return [
        {"date": f"2026-12-{index + 1:02}", "raw_forecast_kwh": 20, "actual_kwh": 20 * ratio}
        for index, ratio in enumerate(ratios)
    ]


def test_learning_minimum_robust_ratio_and_neutral_prior():
    settings = CalibrationSettings()
    result = fit_calibration(training([1.2] * 6), settings)
    assert result["status"] == "learning" and result["factor"] == 1
    result = fit_calibration(training([1.2] * 6 + [3]), settings)
    assert result["status"] == "active" and result["training_days"] == 7
    assert result["median_ratio"] == 1.2
    assert result["factor"] == pytest.approx(1.2**0.5, abs=1e-6)
    assert fit_calibration(training([1] * 7), settings)["factor"] == 1


@pytest.mark.parametrize("ratio,expected", [(4, 1.3), (0.25, 0.7)])
def test_factor_is_bounded_and_invalid_days_do_not_train(ratio, expected):
    rows = training([ratio] * 8)
    rows += [
        {"date": "2026-12-20", "raw_forecast_kwh": 0.1, "actual_kwh": 0.1},
        {"date": "2026-12-21", "raw_forecast_kwh": 20, "actual_kwh": 0},
        {"date": "2026-12-22", "raw_forecast_kwh": 20, "actual_kwh": float("nan")},
        rows[0],
        {"date": "2026-12-23", "raw_forecast_kwh": 0, "actual_kwh": 10},
    ]
    result = fit_calibration(rows, CalibrationSettings())
    assert result["factor"] == expected and result["limited"]
    assert result["training_days"] == 8 and result["rejected_days"] == 5


@pytest.mark.parametrize(
    "changes",
    [
        {"min_days": 8, "window_days": 7},
        {"min_days": 2},
        {"window_days": 90.5},
        {"since": "2026-01-01T00:00:00"},
    ],
)
def test_settings_are_validated(changes):
    with pytest.raises(ValueError):
        CalibrationSettings(**changes)


def test_signature_ignores_labels_and_operational_settings_but_not_physics(config):
    changed = config.model_dump(mode="json")
    changed["forecast_days"] = 7
    changed["site"]["name"] = "New name"
    changed["horizon"]["cache_days"] = 1
    changed["horizon"]["voibos"]["retry_hours"] = 12
    changed["arrays"].reverse()
    assert plant_signature(changed) == plant_signature(config)
    changed["arrays"][0]["tilt_deg"] += 1
    assert plant_signature(changed) != plant_signature(config)


@pytest.mark.parametrize("factor", [0.7, 1, 1.3])
def test_application_preserves_raw_output_caps_and_energy_conservation(config, weather, factor):
    inverter = config.inverters[0].model_copy(update={"ac_limit_w": 1000.0})
    config = config.model_copy(update={"inverters": (inverter,)})
    raw = calculate_forecast(config, weather, start="2026-06-21T00:00Z", include_today=True)
    original = deepcopy(raw)
    corrected = apply_calibration(raw, config, {"factor": factor, "status": "active"})
    assert raw == original and corrected["uncalibrated"]["intervals"] == raw["intervals"]
    assert corrected["uncalibrated"]["summary"] == raw["summary"]
    assert corrected["summary"]["energy_today_kwh"] > 0
    if factor < 1:
        assert corrected["summary"]["energy_forecast_kwh"] < raw["summary"]["energy_forecast_kwh"]
    for row in corrected["intervals"] + corrected["today_intervals"]:
        assert 0 <= row["power_w"] <= 1000
        assert row["power_w"] == pytest.approx(
            sum(a["ac_power_w"] for a in row["arrays"].values()), abs=2e-6
        )
        assert row["energy_kwh"] == pytest.approx(row["power_w"] / 4000, abs=1e-9)
    with pytest.raises(ValueError, match="already calibrated"):
        apply_calibration(corrected, config, {"factor": factor})
    with pytest.raises(ValueError, match="Invalid calibration"):
        apply_calibration(raw, config, {"factor": 10})


def seed_archive(archive, config, *, days=3, since_day=date(2026, 12, 24), calibrated=True):
    settings = {"plant": config.model_dump(mode="json"), "actual_sensors": {"energy": "sensor.pv"}}
    origin, _ = day_bounds(since_day, config.site.timezone)
    for offset in range(days):
        start, end = day_bounds(since_day + timedelta(days=offset), config.site.timezone)
        issue = start - timedelta(minutes=10)
        raw = prediction(issue, end, issue)
        forecast = deepcopy(raw)
        if calibrated:
            forecast["uncalibrated"] = raw
            forecast["calibration"] = {"factor": 0.8}
            for row in forecast["intervals"]:
                row["energy_kwh"] *= 0.8
        archive.save_forecast(forecast, settings, "test", now=issue)
        measured = observations(start, end, power=1200)
        for row in measured:
            elapsed = datetime.fromisoformat(row["recorded_at"]) - origin
            row["value"] = 100 + 1.2 * elapsed.total_seconds() / 3600
        archive.save_actuals(measured, now=end + timedelta(minutes=1))
    now = end + timedelta(hours=1)
    archive.compare_days(now=now)
    return now


@pytest.mark.parametrize("calibrated", [False, True])
def test_archive_learns_raw_not_corrected_and_survives_restart(tmp_path, config, calibrated):
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    now = seed_archive(archive, config, calibrated=calibrated)
    settings = CalibrationSettings(min_days=3)
    selected = {"energy": "sensor.pv"}
    samples, diagnostics = archive.calibration_samples(
        config, selected, settings, "geosphere_seamless", now=now
    )
    assert len(samples) == 3 and diagnostics["invalid_archive_days"] == 0
    assert all(row["raw_forecast_kwh"] == pytest.approx(24) for row in samples)
    assert all(row["actual_kwh"] == pytest.approx(28.8) for row in samples)
    result = fit_calibration(samples, settings)
    assert result["median_ratio"] == 1.2
    reopened = ForecastArchive(archive.path)
    assert (
        reopened.calibration_samples(config, selected, settings, "geosphere_seamless", now=now)[0]
        == samples
    )
    changed = config.model_dump(mode="json")
    changed["site"]["albedo"] = 0.3
    from pvprog.config import Config

    for plant, sources, model in [
        (Config.model_validate(changed), selected, "geosphere_seamless"),
        (config, {"energy": "sensor.new"}, "geosphere_seamless"),
        (config, selected, "different_model"),
    ]:
        assert reopened.calibration_samples(plant, sources, settings, model, now=now)[0] == []
    reset = settings.model_copy(update={"since": now})
    assert (
        reopened.calibration_samples(config, selected, reset, "geosphere_seamless", now=now)[0]
        == []
    )
    assert (
        reopened.calibration_samples(
            config, selected, settings, "geosphere_seamless", now=now + timedelta(days=31)
        )[0]
        == []
    )


def test_training_excludes_current_future_and_incomplete_days(tmp_path, config):
    import json
    import sqlite3

    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    now = seed_archive(archive, config)
    samples, _ = archive.calibration_samples(
        config,
        {"energy": "sensor.pv"},
        CalibrationSettings(),
        "geosphere_seamless",
        now=now - timedelta(days=1),
    )
    assert len(samples) == 2
    with sqlite3.connect(archive.path) as connection:
        day, text = connection.execute(
            "SELECT day, payload FROM daily_comparisons WHERE day=?", (samples[-1]["date"],)
        ).fetchone()
        payload = json.loads(text)
        payload["status"] = "incomplete_actuals"
        connection.execute(
            "UPDATE daily_comparisons SET payload=? WHERE day=?", (json.dumps(payload), day)
        )
    samples, _ = archive.calibration_samples(
        config, {"energy": "sensor.pv"}, CalibrationSettings(), "geosphere_seamless", now=now
    )
    assert len(samples) == 2


def test_missing_raw_calibrated_archive_is_rejected(tmp_path, config):
    import gzip
    import json
    import sqlite3

    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    now = seed_archive(archive, config)
    with sqlite3.connect(archive.path) as connection:
        record_id, blob = connection.execute(
            "SELECT id, payload_gzip FROM forecasts LIMIT 1"
        ).fetchone()
        payload = json.loads(gzip.decompress(blob))
        del payload["forecast"]["uncalibrated"]
        connection.execute(
            "UPDATE forecasts SET payload_gzip=? WHERE id=?",
            (gzip.compress(json.dumps(payload).encode()), record_id),
        )
    samples, diagnostics = archive.calibration_samples(
        config, {"energy": "sensor.pv"}, CalibrationSettings(), "geosphere_seamless", now=now
    )
    assert len(samples) == 2 and diagnostics["invalid_archive_days"] == 1


def test_zero_limit_and_multiple_inverters_stay_consistent(config, weather):
    from pvprog.config import Config

    values = config.model_dump(mode="json")
    values["inverters"][0]["ac_limit_w"] = 0
    values["inverters"].append({"id": "wr2", "ac_power_w": 2000, "ac_limit_w": 1500})
    values["arrays"][1]["inverter_id"] = "wr2"
    plant = Config.model_validate(values)
    raw = calculate_forecast(plant, weather, start="2026-06-21T00:00Z")
    corrected = apply_calibration(raw, plant, {"factor": 1.3})
    for row in corrected["intervals"]:
        assert row["inverters"]["wr1"]["ac_power_w"] == 0
        assert row["arrays"]["ost"]["ac_power_w"] == 0
        assert row["power_w"] == row["inverters"]["wr2"]["ac_power_w"] <= 1500


def test_calibration_accepts_complete_counter_days_with_bridged_gaps(tmp_path, config, monkeypatch):
    from pvprog.comparison import ComparisonSettings

    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    save = archive.save_actuals

    def interrupted(rows, **kwargs):
        rows[len(rows) // 2].update(status="unavailable", value=None)
        save(rows, **kwargs)

    monkeypatch.setattr(archive, "save_actuals", interrupted)
    now = seed_archive(archive, config)
    settings = CalibrationSettings(min_days=3)
    samples, _ = archive.calibration_samples(
        config, {"energy": "sensor.pv"}, settings, "geosphere_seamless", now=now
    )
    assert len(samples) == 3
    result = fit_calibration(samples, settings)
    assert result["status"] == "active" and result["median_ratio"] == 1.2
    archive.compare_days(
        now=now, settings=ComparisonSettings(min_counter_observed_coverage_percent=100)
    )
    samples, _ = archive.calibration_samples(
        config, {"energy": "sensor.pv"}, settings, "geosphere_seamless", now=now
    )
    assert not samples  # Failed counter quality must not enter calibration.
    archive.compare_days(now=now)
    samples, _ = archive.calibration_samples(
        config, {"energy": "sensor.pv"}, settings, "geosphere_seamless", now=now
    )
    assert len(samples) == 3


def test_geosphere_signature_remains_compatible_with_091_archive_contexts(config):
    # Golden compatibility key from the 0.9.1 example fixture. Changing an
    # operational default must not discard the persisted radiation cache.
    assert plant_signature(config) == (
        "6041f00de3a9153cb0c8e68d6db764bd61ac099d2f95c22e530dcea39f8bd77d"
    )
