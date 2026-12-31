import json

import pandas as pd
import pytest

from pvprog.config import HorizonPoint
from pvprog.demo import demo_forecast
from pvprog.engine import calculate_forecast, summarize


def test_48h_intervals_energy_night_and_shared_clipping(config, weather):
    inverter = config.inverters[0].model_copy(update={"ac_power_w": 1000.0})
    config = config.model_copy(update={"inverters": (inverter,)})
    result = calculate_forecast(config, weather, start="2026-06-21T00:00Z")
    rows = result["intervals"]
    assert len(rows) == 192
    assert result["forecast_end"] == "2026-06-23T00:00:00+00:00"
    assert rows[0]["power_w"] == 0
    assert max(r["power_w"] for r in rows) == pytest.approx(1000)
    for row in rows:
        assert 0 <= row["power_w"] <= 1000
        assert row["energy_kwh"] == pytest.approx(row["power_w"] / 4000, abs=1e-8)
        assert sum(a["ac_power_w"] for a in row["arrays"].values()) == pytest.approx(
            row["power_w"], abs=2e-6
        )
    assert result["summary"]["energy_next_48h_kwh"] == pytest.approx(
        sum(r["energy_kwh"] for r in rows), abs=1e-6
    )
    json.dumps(result, allow_nan=False)


def test_horizon_blocks_direct_but_retains_diffuse(config, weather):
    baseline = calculate_forecast(config, weather, start="2026-06-21T00:00Z")
    shaded = calculate_forecast(
        config,
        weather,
        start="2026-06-21T00:00Z",
        base_horizon=(HorizonPoint(azimuth_deg=0, elevation_deg=80),),
    )
    assert 0 < shaded["summary"]["energy_next_48h_kwh"] < baseline["summary"]["energy_next_48h_kwh"]
    assert shaded["direct_sun_windows"] == {"ost": [], "west": []}


def test_separate_inverters_and_zero_export_limit(config, weather):
    inverter1 = config.inverters[0].model_copy(update={"ac_limit_w": 0.0})
    inverter2 = inverter1.model_copy(update={"id": "wr2", "ac_limit_w": 500.0})
    west = config.arrays[1].model_copy(update={"inverter_id": "wr2"})
    config = config.model_copy(
        update={
            "inverters": (inverter1, inverter2),
            "arrays": (config.arrays[0], west),
        }
    )
    result = calculate_forecast(config, weather, start="2026-06-21T00:00Z")
    assert result["summary"]["peak_power_w"] == pytest.approx(500)
    assert all(row["arrays"]["ost"]["ac_power_w"] == 0 for row in result["intervals"])


def test_naive_start_rejected(config, weather):
    with pytest.raises(ValueError, match="Zeitzone"):
        calculate_forecast(config, weather, start="2026-06-21T00:00")


@pytest.mark.parametrize(
    "start, expected",
    [
        ("2026-03-28T00:00+01:00", 23),
        ("2026-10-24T00:00+02:00", 25),
    ],
)
def test_local_calendar_day_energy_handles_dst(start, expected):
    first = pd.Timestamp(start).tz_convert("UTC")
    rows = []
    # 72 hours also covers the complete 25-hour tomorrow after a 24-hour today.
    for index in range(72 * 4):
        left = first + pd.Timedelta(minutes=index * 15)
        rows.append(
            {
                "start": left.isoformat(),
                "end": (left + pd.Timedelta(minutes=15)).isoformat(),
                "power_w": 1000,
            }
        )
    assert summarize(rows, start, "Europe/Vienna")["energy_tomorrow_kwh"] == expected


def test_demo_is_labelled_synthetic_and_has_no_pvgis_dependency(config):
    result = demo_forecast(config, "2026-06-21T12:00+02:00")
    assert result["status"] == "demo"
    assert result["weather"]["model"] == "synthetic_ineichen"
    assert len(result["intervals"]) == 192
    assert result["summary"]["energy_next_48h_kwh"] > 0


@pytest.mark.parametrize("dni, ghi", [(0, 0), (700, 800)])
def test_zero_diffuse_at_daylight_is_finite(config, weather, dni, ghi):
    # Real C-LAEF answers can report zero radiation at the start of daylight.
    weather.hourly["dhi"] = 0.0
    weather.hourly["dni"] = float(dni)
    weather.hourly["ghi"] = float(ghi)
    result = calculate_forecast(config, weather, start="2026-06-21T00:00Z")
    json.dumps(result, allow_nan=False)
    energy = result["summary"]["energy_next_48h_kwh"]
    assert energy == 0 if dni == 0 else energy > 0


def test_48h_window_does_not_claim_a_complete_25h_tomorrow():
    start = pd.Timestamp("2026-10-24T00:00+02:00").tz_convert("UTC")
    rows = [
        {
            "start": (start + pd.Timedelta(minutes=i * 15)).isoformat(),
            "end": (start + pd.Timedelta(minutes=(i + 1) * 15)).isoformat(),
            "power_w": 1000,
        }
        for i in range(192)
    ]
    summary = summarize(rows, start, "Europe/Vienna")
    assert summary["tomorrow_complete"] is False
    assert summary["energy_tomorrow_kwh"] is None
    assert summary["energy_next_48h_kwh"] == 48
