"""Real HA flow-manager and entity-platform tests. No network calls."""

import asyncio
from copy import deepcopy
from datetime import datetime, timezone

import pytest

pytest.importorskip("homeassistant")

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_real_flow_manager_creates_entry(hass, monkeypatch):
    from custom_components.pvprog import config_flow

    monkeypatch.setattr(config_flow, "check_horizon", lambda *args: None)
    result = await hass.config_entries.flow.async_init(
        "pvprog", context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "site"
    import probatio
    from homeassistant.helpers.config_validation import custom_serializer

    # Include the HTTP form serialization omitted by the lightweight API doubles.
    fields = probatio.to_field_list(result["data_schema"], custom_serializer=custom_serializer)
    coordinates = {
        field["name"]: field for field in fields if field["name"] in ("latitude", "longitude")
    }
    assert len(coordinates) == 2
    assert all(field["selector"]["number"]["step"] == "any" for field in coordinates.values())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "PV Test",
            "latitude": 48.3069,
            "longitude": 14.2858,
            "elevation_m": 270.0,
            "albedo": 0.2,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"action": "inverters"}
    )
    assert result["step_id"] == "inverter"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "WR1",
            "ac_power_w": 8000.0,
            "efficiency_percent": 96.0,
            "startup_dc_w": 20.0,
        },
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"action": "arrays"})
    assert result["step_id"] == "array"
    fields = probatio.to_field_list(result["data_schema"], custom_serializer=custom_serializer)
    inverter_field = next(field for field in fields if field["name"] == "inverter_id")
    inverter_id = inverter_field["selector"]["select"]["options"][0]["value"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "Dach Süd",
            "inverter_id": inverter_id,
            "peak_power_kwp": 5.0,
            "tilt_deg": 30.0,
            "azimuth_deg": 180.0,
            "height_above_ground_m": 8.0,
            "loss_percent": 8.0,
            "temperature_coefficient_percent_per_k": -0.35,
            "temperature_u0": 25.0,
            "temperature_u1": 6.84,
            "own_location": False,
            "latitude": 48.3069,
            "longitude": 14.2858,
        },
    )

    # Prevent a weather request from the automatic setup following flow completion.
    async def setup_entry(*args):
        return True

    monkeypatch.setattr("custom_components.pvprog.async_setup_entry", setup_entry)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"action": "finish"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["plant"]["arrays"][0]["inverter_id"] == inverter_id
    await hass.async_block_till_done()


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("weather_mode", ["geosphere", "icon_d2_hybrid"])
async def test_real_platform_setup_reload_unload(hass, config, weather, monkeypatch, weather_mode):
    import pandas as pd

    from custom_components.pvprog._engine import forecast as engine
    from pvprog.engine import calculate_forecast

    config = config.model_copy(update={"weather_mode": weather_mode})
    stalled = weather_mode == "icon_d2_hybrid"
    entered, release = asyncio.Event(), asyncio.Event()
    if stalled:
        from custom_components.pvprog.coordinator import PVProgCoordinator

        async def pending_diagnostics(self):
            entered.set()
            await release.wait()

        monkeypatch.setattr(PVProgCoordinator, "async_refresh_diagnostics", pending_diagnostics)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    weather.hourly.index += pd.Timestamp(now).floor("h") - pd.Timestamp("2026-06-21T00:00Z")
    weather = type(weather)(weather.hourly, now, weather.source)
    data = calculate_forecast(config, weather, start=now)
    monkeypatch.setattr(engine, "build_forecast", lambda *args, **kwargs: deepcopy(data))
    entry = MockConfigEntry(
        domain="pvprog",
        title="PV Test",
        version=1,
        unique_id="a" * 32,
        data={
            "plant_id": "a" * 32,
            "plant": config.model_dump(mode="json"),
            "refresh_minutes": 15,
            "labels": {"arrays": {}, "inverters": {}},
            "diagnostics": {"enabled": stalled},
            "actual_sensors": {"power": "sensor.test_pv"} if stalled else {},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    if stalled:
        await asyncio.wait_for(entered.wait(), 2)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    coordinator = entry.runtime_data
    assert coordinator.last_update_success
    # Actual ConfigEntry mappings are read-only; opening options must copy them safely.
    options = await hass.config_entries.options.async_init(entry.entry_id)
    assert options["type"] is FlowResultType.FORM
    assert options["step_id"] == "menu"
    hass.config_entries.options.async_abort(options["flow_id"])
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", "pvprog", f"{entry.entry_id}:plant:plant:forecast_power_w"
    )
    assert entity_id and hass.states.get(entity_id).state != "unavailable"
    irradiance_id = registry.async_get_entity_id(
        "sensor", "pvprog", f"{entry.entry_id}:plant:plant:weather_ghi"
    )
    assert irradiance_id
    assert hass.states.get(irradiance_id).attributes["unit_of_measurement"] == "W/m²"
    comparison_id = registry.async_get_entity_id(
        "sensor", "pvprog", f"{entry.entry_id}:plant:plant:comparison_status"
    )
    assert comparison_id and hass.states.get(comparison_id).state in ("no_forecast", "pending")
    deviation_id = registry.async_get_entity_id(
        "sensor", "pvprog", f"{entry.entry_id}:plant:plant:comparison_error_yesterday_kwh"
    )
    assert deviation_id and hass.states.get(deviation_id).state == "unknown"
    calibration_id = registry.async_get_entity_id(
        "sensor", "pvprog", f"{entry.entry_id}:plant:plant:calibration_status"
    )
    assert calibration_id and hass.states.get(calibration_id).state == "learning"
    diagnostic_id = registry.async_get_entity_id(
        "sensor", "pvprog", f"{entry.entry_id}:plant:plant:diagnostic_status"
    )
    assert diagnostic_id and hass.states.get(diagnostic_id).state == (
        "waiting" if stalled else "disabled"
    )
    from homeassistant.components.energy.websocket_api import async_get_energy_platforms

    platforms = await async_get_energy_platforms(hass)
    assert "pvprog" in platforms  # Auto-discovered; no manual energy platform registration.
    solar_forecast = await platforms["pvprog"](hass, entry.entry_id)
    assert solar_forecast is not None and solar_forecast["wh_hours"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        registry.async_get_entity_id(
            "sensor", "pvprog", f"{entry.entry_id}:plant:plant:forecast_power_w"
        )
        == entity_id
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
