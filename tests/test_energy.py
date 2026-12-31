from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from pvprog.energy import hourly_forecast
from pvprog.engine import calculate_forecast, summarize
from pvprog.weather import Weather


def interval(left, right, power=1000):
    return {
        "start": left.isoformat(),
        "end": right.isoformat(),
        "energy_kwh": power * (right - left).total_seconds() / 3_600_000,
    }


def test_hourly_conversion_splits_shifted_intervals_and_does_not_double_count_today():
    midnight = datetime(2026, 6, 21, tzinfo=timezone.utc)
    start = midnight + timedelta(minutes=67)
    today = [
        interval(midnight + timedelta(minutes=15 * i), midnight + timedelta(minutes=15 * (i + 1)))
        for i in range(96)
    ]
    upcoming = [
        interval(start + timedelta(minutes=15 * i), start + timedelta(minutes=15 * (i + 1)))
        for i in range(192)
    ]
    converted = hourly_forecast(
        {"forecast_start": start.isoformat(), "today_intervals": today, "intervals": upcoming}
    )["wh_hours"]
    assert converted[midnight.isoformat()] == 1000
    assert converted[(midnight + timedelta(hours=1)).isoformat()] == 1000
    assert sum(converted.values()) == pytest.approx((48 + 67 / 60) * 1000)
    assert list(converted) == sorted(converted)


def test_forecast_does_not_require_daily_rows_for_legacy_snapshots():
    start = datetime(2026, 12, 29, 11, 50, tzinfo=timezone.utc)
    data = {
        "forecast_start": start.isoformat(),
        "intervals": [interval(start, start + timedelta(minutes=15), 2000)],
    }
    hours = hourly_forecast(data)["wh_hours"]
    assert list(hours.values()) == pytest.approx([2000 / 6, 2000 / 12])
    assert sum(hours.values()) == 500


@pytest.mark.parametrize(
    "start,hours",
    [
        ("2026-03-29T13:07+02:00", 23),
        ("2026-10-25T13:07+01:00", 25),
        ("2026-06-21T13:07+02:00", 24),
    ],
)
def test_today_is_complete_local_day_with_unchanged_48_hour_window(config, start, hours):
    start = pd.Timestamp(start).tz_convert("UTC")
    midnight = start.tz_convert("Europe/Vienna").normalize().tz_convert("UTC")
    frame = pd.DataFrame(
        {"ghi": 800.0, "dni": 700.0, "dhi": 150.0, "temp_air": 20.0, "wind_speed": 2.0},
        index=pd.date_range(midnight - pd.Timedelta(hours=2), periods=80, freq="h"),
    )
    weather = Weather(frame, start.to_pydatetime(), "test")
    regular = calculate_forecast(config, weather, start=start)
    result = calculate_forecast(config, weather, start=start, include_today=True)
    day = result["today_intervals"]
    assert len(day) == hours * 4
    assert day[0]["start"] == midnight.isoformat()
    assert pd.Timestamp(day[-1]["end"]) - midnight == pd.Timedelta(hours=hours)
    assert result["summary"]["energy_today_kwh"] == pytest.approx(
        sum(row["energy_kwh"] for row in day), abs=1e-6
    )
    assert result["summary"]["energy_today_kwh"] > result["summary"]["energy_remaining_today_kwh"]
    assert len(result["intervals"]) == 192
    assert result["intervals"] == regular["intervals"]
    assert result["direct_sun_windows"] == regular["direct_sun_windows"]


def test_today_requires_weather_coverage_instead_of_reporting_partial_yield(config, weather):
    # This fixture covers only the previous four hours, not the whole day before start.
    shifted = weather.hourly.copy()
    shifted.index += pd.Timedelta(hours=12)
    with pytest.raises(ValueError, match="vollständigen Prognosezeitraum"):
        calculate_forecast(
            config,
            Weather(shifted, weather.fetched_at),
            start="2026-06-21T12:00Z",
            include_today=True,
        )


@pytest.mark.parametrize("days", [1, 3, 7])
@pytest.mark.parametrize("date", ["2026-03-29T13:07+02:00", "2026-10-25T13:07+01:00"])
def test_variable_range_daily_yields_and_hourly_energy_are_consistent(config, days, date):
    start = pd.Timestamp(date).tz_convert("UTC")
    day_start = start.tz_convert("Europe/Vienna").normalize().tz_convert("UTC")
    frame = pd.DataFrame(
        {"ghi": 800.0, "dni": 700.0, "dhi": 150.0, "temp_air": 20.0, "wind_speed": 2.0},
        index=pd.date_range(day_start - pd.Timedelta(hours=2), periods=days * 24 + 30, freq="h"),
    )
    result = calculate_forecast(
        config.model_copy(update={"forecast_days": days}),
        Weather(frame, start.to_pydatetime()),
        start=start,
        include_today=True,
    )
    assert len(result["intervals"]) == days * 96
    assert pd.Timestamp(result["forecast_end"]) - start == pd.Timedelta(hours=days * 24)
    assert result["forecast_days"] == days
    assert result["summary"]["energy_forecast_kwh"] == pytest.approx(
        sum(row["energy_kwh"] for row in result["intervals"]), abs=1e-6
    )
    if days == 1:
        assert result["summary"]["energy_next_48h_kwh"] is None
        assert result["summary"]["energy_tomorrow_kwh"] is None
    if days == 7:
        assert result["summary"]["energy_day_6_kwh"] > 0
        assert result["weather"]["model"] == "geosphere_seamless"
        assert "ecmwf_ifs" in result["weather"]["model_components"]
        assert "provider_managed" in result["weather"]["model_transition"]
    energy = hourly_forecast(result)["wh_hours"]
    assert len(energy) > days * 24
    assert max(map(pd.Timestamp, energy)) < pd.Timestamp(result["forecast_end"])
    day_end = pd.Timestamp(result["today_intervals"][-1]["end"])
    current_day_wh = sum(
        value for timestamp, value in energy.items() if pd.Timestamp(timestamp) < day_end
    )
    assert current_day_wh == pytest.approx(result["summary"]["energy_today_kwh"] * 1000, abs=0.002)


def test_one_day_at_fall_clock_change_keeps_full_today_separate_from_selected_horizon(config):
    start = pd.Timestamp("2026-10-25T00:00+02:00").tz_convert("UTC")
    frame = pd.DataFrame(
        {"ghi": 800.0, "dni": 700.0, "dhi": 150.0, "temp_air": 20.0, "wind_speed": 2.0},
        index=pd.date_range(start - pd.Timedelta(hours=2), periods=30, freq="h"),
    )
    result = calculate_forecast(
        config.model_copy(update={"forecast_days": 1}),
        Weather(frame, start.to_pydatetime()),
        start=start,
        include_today=True,
    )
    assert len(result["intervals"]) == 96
    assert len(result["today_intervals"]) == 100
    assert pd.Timestamp(result["forecast_end"]) - start == pd.Timedelta(hours=24)
    hours = hourly_forecast(result)["wh_hours"]
    assert len(hours) == 24
    assert max(map(pd.Timestamp, hours)) == start + pd.Timedelta(hours=23)


def test_remaining_today_uses_complete_25_hour_day_when_forecast_is_only_24_hours():
    start = datetime(2026, 10, 24, 22, tzinfo=timezone.utc)
    day = [
        dict(
            interval(start + timedelta(minutes=i * 15), start + timedelta(minutes=(i + 1) * 15)),
            power_w=1000,
        )
        for i in range(100)
    ]
    summary = summarize(day[:96], start, "Europe/Vienna", day)
    assert summary["energy_remaining_today_kwh"] == 25
    assert summary["energy_today_kwh"] == 25
    assert summary["energy_forecast_kwh"] == 24
    assert summarize(day[:96], start, "Europe/Vienna")["energy_remaining_today_kwh"] is None
