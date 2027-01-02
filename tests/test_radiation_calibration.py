"""Physical/source integration tests, independent of the site's private workbook."""

from copy import deepcopy
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from pvprog.calibration import plant_signature
from pvprog.config import Config, RadiationCalibration
from pvprog.engine import calculate_forecast
from pvprog.radiation_calibration import calibration_factors, reference_preset, released_sun
from pvprog.weather import HYBRID_MODEL, ICON_MODEL, MODEL


def configured(config, profiles, enabled=True):
    raw = config.model_dump(mode="json")
    raw["radiation_calibration"] = {"enabled": enabled, "profiles": profiles}
    return Config.model_validate(raw)


def test_source_selection_including_unknowns_and_diffuse_blending():
    settings = RadiationCalibration.model_validate(
        {
            "enabled": True,
            "profiles": {
                MODEL: {
                    "beam_gain": 0.8,
                    "diffuse_gain_diffuse_rich": 0.5,
                    "release_minutes": {"a": 12},
                },
                ICON_MODEL: {
                    "beam_gain": 1.2,
                    "diffuse_gain_diffuse_rich": 0.9,
                    "release_minutes": {"a": 30},
                },
            },
        }
    )
    beam, diffuse, delay = calibration_factors(
        settings,
        np.array([ICON_MODEL, MODEL, ICON_MODEL, "synthetic"]),
        "a",
        np.array([100.0, 100.0, 100.0, 0.0]),
        np.array([80.0, 30.0, 55.0, 0.0]),
    )
    assert beam == pytest.approx([1.2, 0.8, 1.2, 1.0])
    assert diffuse == pytest.approx([0.9, 1.0, 0.95, 1.0])
    assert delay == pytest.approx([30.0, 12.0, 30.0, 0.0])


def test_release_continues_across_source_changes_and_resets_only_in_shadow():
    # Twelve visible minutes precede this forecast. Source switches at minute 4;
    # its longer delay is measured from the same geometric release.
    visible = np.array([False] * 2 + [True] * 12 + [True] * 6 + [False] + [True] * 2)
    delays = np.array([10.0, 10.0, 10.0, 10.0, 16.0, 16.0, 0.0, 1.0, 1.0])
    assert released_sun(visible, delays, history=14).tolist() == [
        True,
        True,
        True,
        True,
        True,
        True,
        False,
        False,
        True,
    ]


def test_profile_bounds_and_array_references_are_validated(config):
    for profile in [
        {"beam_gain": 0},
        {"diffuse_gain_diffuse_rich": float("nan")},
        {"release_minutes": {"ost": 61}},
        {"release_minutes": {"ost": "15"}},
        {"release_minutes": {"missing": 15}},
    ]:
        with pytest.raises(ValueError):
            configured(config, {MODEL: profile})
    with pytest.raises(ValueError):
        configured(config, {"unknown_weather": {}})


def test_neutral_or_disabled_profiles_preserve_physics_and_legacy_signature(config, weather):
    base = calculate_forecast(config, weather, start="2026-06-21T00:00Z")
    for plant in [
        configured(config, {MODEL: {}}),
        configured(config, {MODEL: {"beam_gain": 0.6}}, False),
    ]:
        result = calculate_forecast(plant, weather, start="2026-06-21T00:00Z")
        assert result["intervals"] == base["intervals"]
    disabled = configured(config, {MODEL: {"beam_gain": 0.8}}, False)
    assert plant_signature(disabled) == plant_signature(config)
    assert plant_signature(configured(config, {MODEL: {"beam_gain": 0.8}})) != plant_signature(
        config
    )


def test_per_interval_icon_holes_and_full_fallback_use_geosphere_profile(config, weather):
    config = config.model_copy(update={"forecast_days": 1})
    plant = configured(
        config,
        {
            MODEL: {"beam_gain": 0.8, "diffuse_gain_diffuse_rich": 0.8},
            ICON_MODEL: {"beam_gain": 1.2, "diffuse_gain_diffuse_rich": 1.2},
        },
    )
    index = pd.date_range("2026-06-21T08:00Z", periods=25, freq="15min")
    rad = weather.hourly[["ghi", "dni", "dhi"]].reindex(index).ffill()
    rad.loc[pd.Timestamp("2026-06-21T12:15Z")] = np.nan
    hybrid = replace(weather, model=HYBRID_MODEL, radiation_15=rad)
    fallback = calculate_forecast(plant, weather, start="2026-06-21T08:00Z")
    result = calculate_forecast(plant, hybrid, start="2026-06-21T08:00Z")
    by_time = {row["start"]: row for row in fallback["intervals"]}
    for row in result["intervals"]:
        if row["start"] in ["2026-06-21T12:00:00+00:00", "2026-06-21T16:00:00+00:00"]:
            assert row == by_time[row["start"]]
    icon_row = next(r for r in result["intervals"] if r["start"] == "2026-06-21T11:00:00+00:00")
    assert (
        icon_row["arrays"]["ost"]["dc_power_w"]
        > by_time[icon_row["start"]]["arrays"]["ost"]["dc_power_w"]
    )
    complete_fallback = calculate_forecast(
        plant,
        replace(weather, model=HYBRID_MODEL, icon_status="fallback"),
        start="2026-06-21T08:00Z",
    )
    assert complete_fallback["intervals"] == fallback["intervals"]
    assert set(result["radiation_calibration"]["profiles"]) == {MODEL, ICON_MODEL}


def test_midday_forecast_does_not_restart_the_shadow_delay(config, weather):
    config = config.model_copy(update={"forecast_days": 1})
    plant = configured(config, {MODEL: {"release_minutes": {"ost": 60.0, "west": 60.0}}})
    complete = calculate_forecast(plant, weather, start="2026-06-21T00:00Z")
    midday = calculate_forecast(plant, weather, start="2026-06-21T11:00Z")
    reference = {row["start"]: row for row in complete["intervals"]}
    assert midday["intervals"][0] == reference[midday["intervals"][0]["start"]]


def test_gains_change_dc_before_inverter_and_temperature(config, weather):
    # No diffuse or reflection and a zero temperature coefficient give an exact
    # independent scaling expectation, even with severe shared AC clipping.
    raw = config.model_dump(mode="json")
    raw["site"]["albedo"] = 0
    for array in raw["arrays"]:
        array["temperature_coefficient_per_k"] = 0
    raw["inverters"][0]["ac_power_w"] = 500
    plant = Config.model_validate(raw)
    weather.hourly["dhi"] = 0.0
    base = calculate_forecast(plant, weather, start="2026-06-21T00:00Z")
    changed = configured(plant, {MODEL: {"beam_gain": 0.8}})
    result = calculate_forecast(changed, weather, start="2026-06-21T00:00Z")
    for a, b in zip(base["intervals"], result["intervals"]):
        for key in ["ost", "west"]:
            assert b["arrays"][key]["dc_power_w"] == pytest.approx(
                a["arrays"][key]["dc_power_w"] * 0.8, abs=1e-6
            )
        assert b["power_w"] <= 500
    assert max(r["power_w"] for r in result["intervals"]) == 500


def test_unrelated_site_does_not_receive_reference_values(config):
    original = deepcopy(config.model_dump(mode="json"))
    assert not reference_preset(config).enabled
    assert config.model_dump(mode="json") == original


def test_reference_preset_binds_physics_but_maps_renamed_array_ids(config, monkeypatch):
    import pvprog.radiation_calibration as calibration

    raw = config.model_dump(mode="json")
    raw["arrays"][0]["peak_power_kwp"] = 7.4
    raw["arrays"][1]["peak_power_kwp"] = 4.44
    plant = Config.model_validate(raw)
    monkeypatch.setattr(
        calibration, "REFERENCE_2026_SIGNATURE", calibration.preset_signature(plant)
    )
    raw["site"]["name"] = "Renamed site"
    raw["arrays"][0]["temperature_coefficient_per_k"] = -0.35 / 100
    raw["arrays"][0]["id"], raw["arrays"][1]["id"] = "roof_a", "roof_b"
    renamed = Config.model_validate(raw)
    result = calibration.reference_preset(renamed)
    assert result.enabled and set(result.profiles) == {MODEL, ICON_MODEL}
    assert result.profiles[ICON_MODEL].release_minutes["roof_a"] == pytest.approx(29.4814614)
    assert result.profiles[MODEL].release_minutes["roof_b"] == pytest.approx(15.2255654)
    raw["site"]["latitude"] += 0.001
    assert not calibration.reference_preset(Config.model_validate(raw)).enabled
