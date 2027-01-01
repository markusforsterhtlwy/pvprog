from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
import requests
from test_comparison import observations, prediction

from pvprog.archive import ForecastArchive
from pvprog.calibration import apply_calibration, plant_signature
from pvprog.comparison import day_bounds
from pvprog.diagnostics import quarter_result, summary
from pvprog.model_comparison import daily_model_comparison, paired_forecast
from pvprog.weather import (
    HYBRID_MODEL,
    ICON_MODEL,
    fetch_icon_weather,
    minute_weather,
    parse_icon_response,
)


def icon_payload():
    return {
        "utc_offset_seconds": 0,
        "minutely_15_units": {
            key: "W/m²"
            for key in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation")
        },
        "minutely_15": {
            "time": [
                "2026-06-21T00:00",
                "2026-06-21T00:15",
                "2026-06-21T00:30",
                "2026-06-21T00:45",
                "2026-06-21T01:00",
            ],
            "shortwave_radiation": [0, 100, 200, 300, None],
            "direct_normal_irradiance": [0, 110, 220, 330, None],
            "diffuse_radiation": [0, 10, 20, 30, None],
        },
    }


def test_quarter_means_are_not_interpolated_and_triplets_fall_back_together(weather):
    data = icon_payload()
    data["minutely_15"]["diffuse_radiation"][2] = None
    met = replace(weather, model=HYBRID_MODEL, radiation_15=parse_icon_response(data))
    times = pd.to_datetime(
        [
            "2026-06-21T00:00:30Z",
            "2026-06-21T00:15:00Z",
            "2026-06-21T00:15:30Z",
            "2026-06-21T00:30:30Z",
            "2026-06-21T00:45:30Z",
            "2026-06-22T00:00:30Z",
        ]
    )
    result = minute_weather(met, times)
    assert result.ghi.tolist() == [100, 100, 800, 300, 800, 800]
    assert result.dni.tolist() == [110, 110, 700, 330, 700, 700]
    assert result.dhi.tolist() == [10, 10, 150, 30, 150, 150]
    assert result.radiation_resolution_minutes.tolist() == [15, 15, 60, 15, 60, 60]
    assert result.radiation_model.iloc[0] == ICON_MODEL
    baseline = minute_weather(weather, times)
    assert result.temp_air.equals(baseline.temp_air)
    assert result.wind_speed.equals(baseline.wind_speed)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda p: p.update(utc_offset_seconds=3600),
        lambda p: p["minutely_15_units"].update(shortwave_radiation="Wh/m²"),
        lambda p: p["minutely_15"]["time"].__setitem__(1, "2026-06-21T00:30"),
        lambda p: p["minutely_15"].update(diffuse_radiation=[0]),
        lambda p: p["minutely_15"].update(shortwave_radiation=[None] * 5),
    ],
)
def test_invalid_icon_metadata_is_rejected(mutation):
    payload = icon_payload()
    mutation(payload)
    with pytest.raises(ValueError, match="ICON"):
        parse_icon_response(payload)


def test_nonfinite_or_negative_components_invalidate_the_whole_quarter():
    payload = icon_payload()
    payload["minutely_15"]["direct_normal_irradiance"][1] = -1
    payload["minutely_15"]["diffuse_radiation"][2] = np.inf
    result = parse_icon_response(payload)
    assert result.iloc[1].isna().all() and result.iloc[2].isna().all()
    assert result.iloc[3].ghi == 300


def test_request_uses_d2_and_a_limited_15_minute_range(config, weather):
    class Client:
        def get(self, url, *, params, timeout):
            assert params["models"] == ICON_MODEL
            assert params["forecast_minutely_15"] == 192
            assert params["past_minutely_15"] >= 100
            assert "hourly" not in params
            assert params["minutely_15"].split(",") == [
                "shortwave_radiation",
                "direct_normal_irradiance",
                "diffuse_radiation",
            ]
            return self

        def raise_for_status(self):
            pass

        def json(self):
            return icon_payload()

    hybrid = fetch_icon_weather(weather, config.site, session=Client())
    assert hybrid.icon_status == "available" and hybrid.model == HYBRID_MODEL
    assert hybrid.hourly is weather.hourly


@pytest.mark.parametrize("failure", ["http", "malformed", "past_only"])
def test_optional_icon_failure_keeps_the_complete_baseline(config, weather, failure):
    class Client:
        def get(self, *args, **kwargs):
            if failure == "http":
                raise requests.ConnectionError("offline")
            return self

        def raise_for_status(self):
            pass

        def json(self):
            return {} if failure == "malformed" else icon_payload()

    base = replace(weather, fetched_at=datetime(2026, 6, 22, tzinfo=timezone.utc))
    hybrid = fetch_icon_weather(base, config.site, session=Client())
    assert hybrid.icon_status == "fallback" and hybrid.radiation_15 is None
    times = pd.date_range("2026-06-22T12:00:30Z", periods=60, freq="min")
    assert minute_weather(hybrid, times)[["ghi", "dni", "dhi"]].equals(
        minute_weather(weather, times)[["ghi", "dni", "dhi"]]
    )


def test_weather_mode_separates_calibration_but_comparison_switch_does_not(config):
    assert config.weather_mode == "geosphere"
    hybrid = config.model_copy(update={"weather_mode": "icon_d2_hybrid"})
    assert plant_signature(config) != plant_signature(hybrid)
    assert plant_signature(hybrid) == plant_signature(
        hybrid.model_copy(update={"compare_weather_models": False})
    )


def test_build_pairs_same_time_geometry_and_keeps_raw_pair_after_calibration(
    config, weather, tmp_path, monkeypatch
):
    from pvprog import forecast

    fixed = datetime(2026, 6, 21, 0, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed

    # Full quarter series covers both daylight and the switch back to GeoSphere.
    frame = pd.DataFrame(
        {"ghi": 200.0, "dni": 100.0, "dhi": 150.0},
        index=pd.date_range("2026-06-20T20:00Z", periods=100, freq="15min"),
    )
    hybrid = replace(weather, model=HYBRID_MODEL, radiation_15=frame, icon_status="available")
    monkeypatch.setattr(forecast, "datetime", Clock)
    monkeypatch.setattr(forecast, "load_horizon", lambda *a: ((), {}))
    monkeypatch.setattr(forecast, "fetch_weather", lambda *a, **k: weather)
    monkeypatch.setattr(forecast, "fetch_icon_weather", lambda *a, **k: hybrid)
    config = config.model_copy(update={"weather_mode": "icon_d2_hybrid"})
    result = forecast.build_forecast(config, tmp_path, diagnostics=True)
    pair = result["model_comparison"]
    assert pair["generated_at"] == result["generated_at"]
    assert len(pair["hybrid"]["intervals"]) == len(pair["geosphere"]["intervals"]) == 192
    assert (
        pair["hybrid"]["summary"]["energy_today_kwh"]
        != pair["geosphere"]["summary"]["energy_today_kwh"]
    )
    assert pair["hybrid"]["intervals"][-1] == pair["geosphere"]["intervals"][-1]
    assert {s["resolution_minutes"] for s in result["weather"]["radiation_segments"]} == {15, 60}
    assert "geosphere_raw_forecast_power_w" in result["diagnostics"]["intervals"][0]
    saved = deepcopy(pair)
    corrected = apply_calibration(result, config, {"factor": 0.8})
    assert corrected["model_comparison"] == saved
    config = config.model_copy(update={"compare_weather_models": False})
    assert "model_comparison" not in forecast.build_forecast(config, tmp_path)


@pytest.mark.parametrize("day,hours", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)])
def test_paired_daily_archive_uses_same_actuals_and_raw_predictions(tmp_path, day, hours):
    start, end = day_bounds(day, "Europe/Vienna")
    issue = start - timedelta(minutes=15)
    hybrid = prediction(issue, end, issue, power=900)
    reference = prediction(issue, end, issue, power=700)
    for data, power in ((hybrid, 900), (reference, 700)):
        for row in data["intervals"]:
            row["power_w"] = power
    hybrid["summary"] = reference["summary"] = {}
    hybrid["weather"] = {
        "model": HYBRID_MODEL,
        "radiation_segments": [
            {
                "start": issue.isoformat(),
                "end": end.isoformat(),
                "model": ICON_MODEL,
                "resolution_minutes": 15,
            }
        ],
    }
    hybrid["model_comparison"] = paired_forecast(hybrid, reference)
    # Published forecast is calibrated, paired model comparison must remain raw.
    for row in hybrid["intervals"]:
        row["energy_kwh"] *= 0.8
    archive = ForecastArchive(tmp_path / "archive.sqlite3")
    archive.save_forecast(hybrid, {}, "test", now=issue)
    archive.save_actuals(observations(start, end, power=1000), now=end)
    result = archive.compare_days(now=end + timedelta(hours=1))["yesterday"]
    pair = result["model_comparison"]
    assert pair["status"] == "ok" and pair["icon_minutes"] == hours * 60
    assert pair["hybrid_error_kwh"] == pytest.approx(hours * 0.1)
    assert pair["geosphere_error_kwh"] == pytest.approx(hours * 0.3)
    assert pair["absolute_error_improvement_kwh"] == pytest.approx(hours * 0.2)
    no_actual = daily_model_comparison(hybrid, start, end, {"status": "incomplete_actuals"})
    assert "hybrid_error_kwh" not in no_actual
    assert "model_comparison" not in reference


def test_paired_quarter_errors_and_mae_use_identical_valid_intervals():
    start = datetime(2026, 6, 21, 12, tzinfo=timezone.utc)
    end = start + timedelta(minutes=15)
    row = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "regime": "hidden",
        "forecast_power_w": 1100,
        "raw_forecast_power_w": 900,
        "geosphere_raw_forecast_power_w": 700,
    }
    result = quarter_result(row, observations(start, end, kind="power"), "sensor.pv")
    assert result["raw_error_w"] == 100 and result["geosphere_raw_error_w"] == 300
    assert result["raw_absolute_error_improvement_w"] == 200
    group = summary([result], start, end)["groups"]["hidden"]
    assert group["model_compared_intervals"] == 1
    assert group["raw_mae_improvement_w"] == 200
