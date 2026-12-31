import json
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from pvprog.archive import ForecastArchive
from pvprog.comparison import (
    ComparisonSettings,
    choose_actuals,
    comparison_result,
    day_bounds,
    forecast_energy,
)


def prediction(start, end, issued, power=1000):
    cursor, rows = start, []
    while cursor < end:
        right = min(end, cursor + timedelta(minutes=15))
        rows.append(
            {
                "start": cursor.isoformat(),
                "end": right.isoformat(),
                "energy_kwh": power * (right - cursor).total_seconds() / 3_600_000,
            }
        )
        cursor = right
    return {
        "generated_at": issued.isoformat(),
        "forecast_start": start.isoformat(),
        "forecast_end": end.isoformat(),
        "intervals": rows,
        "weather": {"model": "geosphere_seamless"},
    }


def observations(start, end, kind="energy", power=1000, entity="sensor.pv", every=60):
    cursor, rows = start - timedelta(seconds=every), []
    while cursor <= end + timedelta(seconds=every):
        value = (
            100 + power * (cursor - start).total_seconds() / 3_600_000
            if kind == "energy"
            else power
        )
        rows.append(
            {
                "recorded_at": cursor.isoformat(timespec="microseconds"),
                "kind": kind,
                "entity_id": entity,
                "status": "ok",
                "value": value,
                "unit": "kWh" if kind == "energy" else "W",
                "last_reset": None,
                "state_class": "total_increasing" if kind == "energy" else "measurement",
                "last_reported": cursor.isoformat(),
            }
        )
        cursor += timedelta(seconds=every)
    return rows


@pytest.mark.parametrize(
    "day,hours", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 12, 28), 24)]
)
@pytest.mark.parametrize("kind", ["energy", "power"])
def test_daily_energy_and_sign_with_clock_changes(day, hours, kind):
    start, end = day_bounds(day, "Europe/Vienna")
    predicted = prediction(start, end, start - timedelta(minutes=15), power=900)
    reference = {"energy_kwh": forecast_energy(predicted, start, end), "reference": {"id": "run1"}}
    result = comparison_result(
        day,
        "Europe/Vienna",
        reference,
        observations(start, end, kind),
        now=end + timedelta(hours=1),
    )
    assert result["status"] == "ok"
    assert result["actual_kwh"] == hours
    assert result["forecast_kwh"] == hours * 0.9
    assert result["error_kwh"] == pytest.approx(hours * 0.1)
    assert result["error_percent"] == pytest.approx(11.111)
    assert result["coverage_percent"] == 100


def test_counter_is_preferred_and_complete_power_can_replace_incomplete_counter():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    counters = observations(start, end, "energy", power=2000)
    power = observations(start, end, "power", power=1000)
    result = choose_actuals(counters + power, start, end)
    assert result["method"] == "energy_counter" and result["energy_kwh"] == 48
    counters[len(counters) // 2]["status"] = "unavailable"
    result = choose_actuals(counters + power, start, end)
    assert result["method"] == "energy_counter" and result["energy_kwh"] == 48
    counters[len(counters) // 2]["status"] = "invalid"
    result = choose_actuals(counters + power, start, end)
    assert result["method"] == "power_trapezoid" and result["energy_kwh"] == 24


@pytest.mark.parametrize("failure", ["gap", "unknown", "stale_power", "negative", "conflict"])
def test_missing_or_untrusted_samples_do_not_become_a_full_day(failure):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = observations(start, end, "power")
    middle = len(rows) // 2
    if failure == "gap":
        del rows[middle : middle + 10]
    elif failure == "unknown":
        rows[middle]["status"] = "unknown"
        rows[middle]["value"] = None
    elif failure == "stale_power":
        rows[middle]["last_reported"] = (start - timedelta(hours=1)).isoformat()
    elif failure == "negative":
        rows[middle]["value"] = -1
    else:
        rows.append({**rows[middle], "value": 2000})
    result = choose_actuals(rows, start, end)
    assert result["status"] == "incomplete_actuals"
    assert 0 < result["coverage_percent"] < 100
    assert result["energy_kwh"] is None


def test_daily_resets_and_ambiguous_resets_are_distinguished():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = observations(start, end)
    for row in rows:
        when = datetime.fromisoformat(row["recorded_at"])
        if when >= start:
            row["value"] -= 100
        if when >= end:
            row["value"] = 0
    result = choose_actuals(rows, start, end)
    assert result["status"] == "ok" and result["energy_kwh"] == pytest.approx(24 - 1 / 60)
    assert result["counter_resets"] == 1
    # A positive reading after an unexplained drop cannot identify the lost yield.
    rows[len(rows) // 2]["value"] = 0.5
    result = choose_actuals(rows, start, end)
    assert result["status"] == "incomplete_actuals" and result["ambiguous_resets"] > 0


def test_percent_is_undefined_for_zero_forecast_and_multiple_full_sources_are_ambiguous():
    day = date(2026, 12, 28)
    start, end = day_bounds(day, "Europe/Vienna")
    samples = observations(start, end, power=0)
    result = comparison_result(
        day,
        "Europe/Vienna",
        {"energy_kwh": 0, "reference": {}},
        samples,
        now=end + timedelta(hours=1),
    )
    assert result["error_kwh"] == 0 and result["error_percent"] is None
    samples += observations(start, end, entity="sensor.another")
    assert choose_actuals(samples, start, end)["status"] == "ambiguous_actuals"


def test_archive_uses_latest_run_before_day_start_and_freezes_completed_result(tmp_path):
    day = date(2026, 12, 28)
    start, end = day_bounds(day, "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    old = start - timedelta(hours=2)
    archive.save_forecast(prediction(old, end, old, 500), {}, "test", now=old)
    issue = start - timedelta(minutes=10)
    chosen = archive.save_forecast(prediction(issue, end, issue, 1000), {}, "test", now=issue)
    # Better-looking later forecasts must not leak into yesterday's reference.
    later = start + timedelta(hours=12)
    archived = prediction(start, end, later, 2000)
    archive.save_forecast(archived, {}, "test", now=later)
    archive.save_actuals(observations(start, end, power=1100), now=end + timedelta(minutes=1))
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    assert result["forecast"]["id"] == chosen["id"]
    assert result["forecast_kwh"] == 24
    assert result["actual_kwh"] == 26.4
    assert result["error_kwh"] == 2.4 and result["error_percent"] == 10
    assert archive.compare_days(now=end + timedelta(hours=2))["yesterday"] == result
    with sqlite3.connect(archive.path) as connection:
        stored = json.loads(
            connection.execute(
                "SELECT payload FROM daily_comparisons WHERE day=?", (day.isoformat(),)
            ).fetchone()[0]
        )
    assert stored == result
    reopened = ForecastArchive(archive.path)
    assert reopened.compare_days(now=end + timedelta(hours=2))["yesterday"] == result


def test_no_retrospective_daily_prediction_or_late_archival_is_accepted(tmp_path):
    day = date(2026, 12, 28)
    start, end = day_bounds(day, "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issue = start + timedelta(hours=12)
    retrospective = prediction(issue, end, issue)
    retrospective["today_intervals"] = prediction(start, end, issue)["intervals"]
    archive.save_forecast(retrospective, {}, "test", now=issue)
    archive.save_forecast(
        prediction(start, end, start - timedelta(minutes=1)), {}, "test", now=issue
    )
    archive.save_actuals(observations(start, end), now=end + timedelta(minutes=1))
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    assert result["status"] == "no_forecast" and result["forecast_kwh"] is None
    assert result["actual_kwh"] == 24 and result["error_kwh"] is None


def test_partial_first_day_and_pending_close_are_not_reported_as_complete(tmp_path):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issue = start - timedelta(hours=1)
    archive.save_forecast(prediction(issue, end, issue), {}, "test", now=issue)
    archive.save_actuals(
        observations(start + timedelta(hours=2), end), now=end + timedelta(minutes=1)
    )
    assert archive.compare_days(now=end + timedelta(minutes=2))["yesterday"]["status"] == "pending"
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    assert result["status"] == "incomplete_actuals"
    assert result["actual_kwh"] is None and result["error_percent"] is None


def test_forecast_missing_interval_is_rejected():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    data = prediction(start, end, start - timedelta(hours=1))
    del data["intervals"][10]
    with pytest.raises(ValueError):
        forecast_energy(data, start, end)


def test_explicit_reset_marker_and_linear_power_integration():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    end = start + timedelta(minutes=2)
    samples = observations(start, end)
    for row in samples:
        when = datetime.fromisoformat(row["recorded_at"])
        row["state_class"] = "total"
        if when >= start + timedelta(minutes=1):
            row["value"] = (when - start).total_seconds() / 3600
            row["last_reset"] = start.isoformat()
    counter = choose_actuals(samples, start, end)
    assert counter["status"] == "ok" and counter["counter_resets"] == 1
    assert counter["energy_kwh"] == pytest.approx(2 / 60, abs=1e-6)
    power = observations(start, end, "power")
    for row in power:
        row["value"] = (
            1000 * (datetime.fromisoformat(row["recorded_at"]) - start).total_seconds() / 60
        )
    power = [row for row in power if row["value"] >= 0]
    assert choose_actuals(power, start, end)["energy_kwh"] == pytest.approx(2 / 60, abs=1e-6)


def test_corrupt_prediction_falls_back_to_valid_run_and_results_expire(tmp_path):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3", retention_days=2)
    issue = start - timedelta(hours=1)
    valid = archive.save_forecast(prediction(issue, end, issue), {}, "test", now=issue)
    issue += timedelta(minutes=30)
    broken = archive.save_forecast(prediction(issue, end, issue), {}, "test", now=issue)
    with sqlite3.connect(archive.path) as connection:
        connection.execute(
            "UPDATE forecasts SET payload_gzip=? WHERE id=?", (b"corrupt", broken["id"])
        )
    archive.save_actuals(observations(start, end), now=end + timedelta(minutes=1))
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    assert result["status"] == "ok" and result["skipped_invalid_forecasts"] == 1
    assert result["forecast"]["id"] == valid["id"]
    later = end + timedelta(days=3)
    archive.save_forecast(
        prediction(later, later + timedelta(days=1), later), {}, "test", now=later
    )
    with sqlite3.connect(archive.path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM daily_comparisons").fetchone()[0] == 0


def test_invalid_only_reference_and_incomplete_day_can_be_rechecked(tmp_path):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issue = start - timedelta(minutes=15)
    data = prediction(issue, end, issue)
    del data["intervals"][10]
    archive.save_forecast(data, {}, "test", now=issue)
    rows = observations(start, end)
    archive.save_actuals(rows[: len(rows) // 2], now=end + timedelta(minutes=1))
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    assert result["status"] == "invalid_forecast" and result["error_kwh"] is None
    archive.save_forecast(prediction(issue, end, issue), {}, "test", now=issue)
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    assert result["status"] == "incomplete_actuals"
    archive.save_actuals(rows[len(rows) // 2 :], now=end + timedelta(hours=1))
    assert archive.compare_days(now=end + timedelta(hours=2))["yesterday"]["status"] == "ok"


@pytest.mark.parametrize("state_class", ["total", "total_increasing"])
@pytest.mark.parametrize("failure", ["missing_samples", "unknown", "unavailable", "missing"])
def test_cumulative_counter_retains_energy_through_short_gaps(state_class, failure):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = observations(start, end, power=1200)
    left, right = start + timedelta(hours=12), start + timedelta(hours=12, minutes=30)
    kept = []
    for row in rows:
        row["state_class"] = state_class
        when = datetime.fromisoformat(row["recorded_at"])
        if left < when < right:
            if failure == "missing_samples":
                continue
            row.update(status=failure, value=None)
        kept.append(row)
    result = choose_actuals(kept, start, end)
    assert result["status"] == "ok" and result["energy_kwh"] == 28.8
    assert result["coverage_percent"] == 100
    assert result["observed_coverage_percent"] < 100
    assert result["counter_gap_bridged_count"] == 1
    assert result["counter_gap_bridged_seconds"] == result["counter_gap_longest_seconds"] == 1800
    assert result["counter_gap_boundary_interpolations"] == 0


@pytest.mark.parametrize(
    "failure", ["too_long", "reset", "reset_marker", "conflict", "invalid_value", "class_change"]
)
def test_counter_gap_rejects_long_or_ambiguous_intervals(failure):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = observations(start, end)
    middle = len(rows) // 2
    if failure == "too_long":
        del rows[middle : middle + 30]  # 31 minutes between valid endpoints.
    elif failure == "conflict":
        rows.append({**rows[middle], "value": 0})
    elif failure == "invalid_value":
        rows[middle]["value"] = -1
    else:
        rows[middle].update(status="unavailable", value=None)
        if failure == "reset":
            rows[middle + 1]["value"] = 0.5
        elif failure == "reset_marker":
            # A reset can be hidden even if the post-gap reading is larger.
            for row in rows[middle + 1 :]:
                row["last_reset"] = rows[middle]["recorded_at"]
        else:
            rows[middle]["state_class"] = "total"
    result = choose_actuals(rows, start, end)
    assert result["status"] == "incomplete_actuals"
    assert result["energy_kwh"] is None and result["coverage_percent"] < 100
    assert result["counter_gap_bridged_count"] == 0


def test_only_short_boundary_interpolation_is_allowed():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = observations(start, end)
    rows[1].update(status="unavailable", value=None)  # Midnight, between 23:59 and 00:01.
    result = choose_actuals(rows, start, end)
    assert result["status"] == "ok" and result["energy_kwh"] == 24
    assert result["counter_gap_boundary_interpolations"] == 1
    long_boundary = observations(start, end)
    del long_boundary[1:11]
    result = choose_actuals(long_boundary, start, end)
    assert result["status"] == "incomplete_actuals" and result["energy_kwh"] is None
    long_end_boundary = observations(start, end)
    del long_end_boundary[-12:-1]
    assert choose_actuals(long_end_boundary, start, end)["status"] == "incomplete_actuals"


def test_zero_counter_and_source_switch_are_not_confused_with_gap_filling():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = observations(start, end)
    for row in rows:
        row["value"] = 0
    rows[720].update(status="unknown", value=None)
    result = choose_actuals(rows, start, end)
    assert result["status"] == "ok" and result["energy_kwh"] == 0
    assert result["counter_resets"] == 0 and result["counter_gap_bridged_count"] == 1
    for row in rows[721:]:
        row["entity_id"] = "sensor.replacement"
    result = choose_actuals(rows, start, end)
    assert result["status"] == "incomplete_actuals" and result["energy_kwh"] is None


def test_old_incomplete_days_are_rechecked_but_complete_results_remain_frozen(tmp_path):
    start, end = day_bounds(date(2026, 12, 20), "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issue = start - timedelta(minutes=10)
    archive.save_forecast(prediction(issue, end, issue), {}, "test", now=issue)
    measured = observations(start, end)
    measured[720].update(status="unknown", value=None)
    archive.save_actuals(measured, now=end + timedelta(minutes=1))
    now = end + timedelta(days=6, hours=1)
    old = {
        "comparison_schema_version": 1,
        "date": date(2026, 12, 20).isoformat(),
        "timezone": "Europe/Vienna",
        "status": "incomplete_actuals",
    }
    target_day = date(2026, 12, 20).isoformat()
    with sqlite3.connect(archive.path) as connection:
        connection.execute(
            "INSERT INTO daily_comparisons VALUES (?, ?, ?)",
            (target_day, end.isoformat(), json.dumps(old)),
        )
    archive.compare_days(now=now)
    with sqlite3.connect(archive.path) as connection:
        current = json.loads(
            connection.execute(
                "SELECT payload FROM daily_comparisons WHERE day=?", (target_day,)
            ).fetchone()[0]
        )
    assert current["status"] == "ok" and current["actual_evaluation_version"] == 3
    assert current["actual"]["counter_gap_bridged_count"] == 1
    # Existing successful v1 results remain unchanged even after the policy update.
    old.update(status="ok", actual_kwh=123, error_kwh=99)
    with sqlite3.connect(archive.path) as connection:
        connection.execute(
            "UPDATE daily_comparisons SET payload=? WHERE day=?", (json.dumps(old), target_day)
        )
    archive.compare_days(now=now)
    with sqlite3.connect(archive.path) as connection:
        assert (
            json.loads(
                connection.execute(
                    "SELECT payload FROM daily_comparisons WHERE day=?", (target_day,)
                ).fetchone()[0]
            )
            == old
        )


def counter_with_gaps(start, end, gaps):
    return [
        row
        for row in observations(start, end)
        if not any(
            left < datetime.fromisoformat(row["recorded_at"]) < right for left, right in gaps
        )
    ]


def test_configured_counter_gap_and_coverage_quality_are_independent():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    rows = counter_with_gaps(
        start, end, [(start + timedelta(hours=12), start + timedelta(hours=13))]
    )
    assert choose_actuals(rows, start, end)["status"] == "incomplete_actuals"
    permissive = ComparisonSettings(counter_gap_max_minutes=60)
    result = choose_actuals(rows, start, end, settings=permissive)
    assert result["status"] == "ok" and result["energy_kwh"] == 24
    assert result["counter_gap_limit_seconds"] == 3600
    strict = permissive.model_copy(update={"min_counter_observed_coverage_percent": 97})
    result = choose_actuals(rows, start, end, settings=strict)
    assert result["status"] == "insufficient_counter_coverage"
    assert result["coverage_percent"] == 100 and result["time_coverage_complete"]
    assert result["observed_coverage_percent"] < 97 and result["energy_kwh"] is None
    assert result["partial_energy_kwh"] == 24 and not result["quality_passed"]
    # A complete independent power curve can still provide the actual yield.
    with_power = rows + observations(start, end, "power")
    assert choose_actuals(with_power, start, end, settings=strict)["method"] == "power_trapezoid"


def test_daily_coverage_limits_multiple_short_gaps_and_never_scales_missing_energy():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    settings = ComparisonSettings(min_counter_observed_coverage_percent=97)
    gaps = [
        (start + timedelta(hours=hour), start + timedelta(hours=hour, minutes=20))
        for hour in (8, 12, 16)
    ]
    result = choose_actuals(counter_with_gaps(start, end, gaps), start, end, settings=settings)
    assert result["counter_gap_bridged_count"] == 3
    assert result["status"] == "insufficient_counter_coverage" and result["energy_kwh"] is None
    rows = observations(start, end)
    rows[720]["status"] = "invalid"
    result = choose_actuals(rows, start, end, settings=settings)
    assert result["observed_coverage_percent"] > 97 and result["quality_passed"]
    assert result["status"] == "incomplete_actuals" and result["energy_kwh"] is None


def test_97_percent_boundary_uses_unrounded_coverage():
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    left = start + timedelta(hours=12)
    right = left + timedelta(seconds=2592)  # Exactly 3% of a 24-hour day.
    rows = counter_with_gaps(start, end, [(left, right)])
    extra = {
        **rows[0],
        "recorded_at": right.isoformat(),
        "value": 100 + (right - start).total_seconds() / 3600,
    }
    rows.append(extra)
    settings = ComparisonSettings(
        counter_gap_max_minutes=60, min_counter_observed_coverage_percent=97
    )
    result = choose_actuals(rows, start, end, settings=settings)
    assert result["observed_coverage_percent"] == 97 and result["status"] == "ok"
    settings = settings.model_copy(update={"min_counter_observed_coverage_percent": 97.001})
    assert (
        choose_actuals(rows, start, end, settings=settings)["status"]
        == "insufficient_counter_coverage"
    )


def test_policy_changes_recalculate_pin_reference_and_preserve_earlier_results(tmp_path):
    start, end = day_bounds(date(2026, 12, 28), "Europe/Vienna")
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    issue = start - timedelta(minutes=10)
    saved = archive.save_forecast(prediction(issue, end, issue), {}, "test", now=issue)
    rows = counter_with_gaps(
        start, end, [(start + timedelta(hours=12), start + timedelta(hours=12, minutes=20))]
    )
    archive.save_actuals(rows, now=end + timedelta(minutes=1))
    now = end + timedelta(hours=1)
    initial = archive.compare_days(now=now)["yesterday"]
    assert initial["status"] == "ok"
    # A newly inserted older forecast must not replace the pinned reference on policy changes.
    archive.save_forecast(
        prediction(issue, end, issue + timedelta(minutes=1), power=2000),
        {},
        "test",
        now=issue + timedelta(minutes=1),
    )
    limited = ComparisonSettings(min_counter_observed_coverage_percent=99)
    result = archive.compare_days(now=now, settings=limited)["yesterday"]
    assert result["status"] == "insufficient_counter_coverage"
    assert result["forecast"]["id"] == saved["id"] and result["forecast_kwh"] == 24
    assert archive.compare_days(now=now)["yesterday"] == initial
    with sqlite3.connect(archive.path) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM daily_comparison_history WHERE day=?", (initial["date"],)
            ).fetchone()[0]
            == 2
        )
    limited_gap = ComparisonSettings(counter_gap_max_minutes=10)
    assert (
        archive.compare_days(now=now, settings=limited_gap)["yesterday"]["status"]
        == "incomplete_actuals"
    )
    # Historical policies expire with the same retention as the selected daily result.
    reopened = ForecastArchive(archive.path, retention_days=2)
    reopened.compare_days(now=now + timedelta(days=3))
    with sqlite3.connect(archive.path) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM daily_comparison_history WHERE day=?", (initial["date"],)
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize(
    "values",
    [
        {"counter_gap_max_minutes": 4},
        {"counter_gap_max_minutes": 181},
        {"counter_gap_max_minutes": 30.5},
        {"min_counter_observed_coverage_percent": -1},
        {"min_counter_observed_coverage_percent": 101},
        {"min_counter_observed_coverage_percent": float("nan")},
    ],
)
def test_comparison_policy_validation(values):
    with pytest.raises(ValueError):
        ComparisonSettings(**values)
