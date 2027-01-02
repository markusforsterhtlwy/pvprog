"""Validate real HA selectors and form serialization, without network or HA startup.

Run with Home Assistant 2026.12.4 and the integration requirements installed.
Only the hass.config values are supplied by a small stand-in; selector classes,
flow results, validation and serialization come from the installed HA package.
"""

import asyncio
import json
import sys
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import probatio
from homeassistant.const import __version__ as ha_version
from homeassistant.helpers.config_validation import custom_serializer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from custom_components.pvprog.config_flow import PVProgConfigFlow, PVProgOptionsFlow  # noqa: E402


def check_form(result):
    fields = probatio.to_field_list(result["data_schema"], custom_serializer=custom_serializer)
    json.dumps(fields)
    return fields


async def main():
    flow = PVProgConfigFlow()
    flow.hass = SimpleNamespace(
        config=SimpleNamespace(latitude=48.3069123, longitude=14.2858123, elevation=270)
    )
    flow.flow_id, flow.handler, flow.context = "selector-check", "pvprog", {"source": "user"}
    site = await flow.async_step_user()
    check_form(site)
    menu = await flow.async_step_site(site["data_schema"]({}))
    check_form(menu)
    inverter = await flow.async_step_inverters()
    check_form(inverter)
    await flow.async_step_inverter(inverter["data_schema"]({}))
    array = await flow.async_step_arrays()
    check_form(array)
    values = array["data_schema"]({})
    assert values["latitude"] == 48.3069123
    assert values["longitude"] == 14.2858123
    await flow.async_step_array(values)
    check_form(await flow.async_step_arrays())
    check_form(await flow.async_step_inverters())
    settings = await flow.async_step_settings()
    check_form(settings)
    values = settings["data_schema"]({})
    values.update(weather_mode="icon_d2_hybrid", compare_weather_models=True)
    await flow.async_step_settings(values)
    assert flow.draft["plant"]["weather_mode"] == "icon_d2_hybrid"
    assert flow.draft["plant"]["compare_weather_models"]
    calibration = await flow.async_step_radiation_calibration()
    check_form(calibration)
    parameters = await flow.async_step_radiation_calibration(calibration["data_schema"]({}))
    check_form(parameters)
    areas = await flow.async_step_radiation_parameters(parameters["data_schema"]({}))
    check_form(areas)
    area_id = flow.draft["plant"]["arrays"][0]["id"]
    delay = await flow.async_step_radiation_arrays({"action": "edit", "selected": area_id})
    check_form(delay)
    check_form(await flow.async_step_radiation_delay(delay["data_schema"]({})))
    check_form(await flow.async_step_calibration())
    check_form(await flow.async_step_diagnostics())
    from homeassistant.helpers import entity_registry as er

    # Registry access is the only additional HA service needed for this form.
    original_registry = er.async_get
    er.async_get = lambda hass: SimpleNamespace(entities={})
    try:
        check_form(await flow.async_step_recording())
    finally:
        er.async_get = original_registry

    class OptionsProbe(PVProgOptionsFlow):
        @property
        def config_entry(self):
            return SimpleNamespace(data=MappingProxyType(flow.draft), options=MappingProxyType({}))

    options = OptionsProbe()
    options.hass, options.flow_id, options.handler = flow.hass, "options-check", "pvprog"
    check_form(await options.async_step_init())
    assert options.draft is not flow.draft
    print(f"HA {ha_version}: all configuration selectors and form serialization passed")


if __name__ == "__main__":
    asyncio.run(main())
