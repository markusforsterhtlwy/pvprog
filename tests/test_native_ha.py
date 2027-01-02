"""Exercise the actual integration with small public-API doubles on Python 3.10.

Home Assistant 2026.12 requires Python 3.14/Linux. These tests do not claim to
replace running the integration in HA; see tests/ha_runtime for that suite.
"""

import asyncio
import importlib
import json
import sys
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import get_ident
from types import MappingProxyType, ModuleType, SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

ROOT = Path(__file__).parents[1]


@pytest.fixture
def ha_api(monkeypatch, tmp_path):
    def module(name):
        value = ModuleType(name)
        value.__path__ = []
        monkeypatch.setitem(sys.modules, name, value)
        return value

    ha = module("homeassistant")
    core = module("homeassistant.core")
    core.callback = lambda fn: fn
    core.HomeAssistant = object
    entries = module("homeassistant.config_entries")
    ha.config_entries = entries

    class BaseFlow:
        def __init_subclass__(cls, **kwargs):
            pass

        def async_show_form(self, **kwargs):
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs):
            return {"type": "create_entry", **kwargs}

        async def async_set_unique_id(self, value):
            self.unique_id = value

        def _abort_if_unique_id_configured(self):
            pass

        @property
        def config_entry(self):
            return self._config_entry

    entries.ConfigFlow = entries.OptionsFlow = BaseFlow

    class Entry:
        def __init__(self, data, options=None):
            self.entry_id = "entry01"
            # Real HA ConfigEntry wraps the outer settings mappings read-only.
            self.data = MappingProxyType(data)
            self.options = MappingProxyType(options or {})
            self.unload_callbacks, self.listeners = [], []

        def async_on_unload(self, callback):
            self.unload_callbacks.append(callback)

        def add_update_listener(self, listener):
            self.listeners.append(listener)
            return lambda: None

        def async_create_background_task(self, hass, target, name):
            calls.append(("background", name))
            target.close()
            return None

    entries.ConfigEntry = Entry
    helpers = module("homeassistant.helpers")
    selectors = module("homeassistant.helpers.selector")
    helpers.selector = selectors

    class Selector:
        def __init__(self, config=None):
            self.config = config or {}
            if "translation_key" in self.config and not isinstance(
                self.config["translation_key"], str
            ):
                raise ValueError("translation_key must be a string when present")

        def __call__(self, value):
            return value

    class NumberSelector(Selector):
        def __init__(self, config=None):
            super().__init__(config)
            # HA 2026.12.4 validates this when constructing the selector, not
            # when submitting a value. Coordinates must use step="any".
            step = self.config.get("step", 1)
            if step != "any" and float(step) < 0.001:
                raise vol.Invalid("number selector step must be at least 0.001")

        def __call__(self, value):
            result = float(value)
            if not self.config["min"] <= result <= self.config["max"]:
                raise vol.Invalid("out of range")
            return result

    selectors.NumberSelector = NumberSelector
    selectors.TextSelector = selectors.BooleanSelector = selectors.SelectSelector = Selector
    selectors.NumberSelectorConfig = selectors.SelectSelectorConfig = dict
    selectors.EntitySelector = Selector
    selectors.EntitySelectorConfig = selectors.EntityFilterSelectorConfig = dict
    selectors.NumberSelectorMode = SimpleNamespace(BOX="box")
    selectors.SelectSelectorMode = SimpleNamespace(DROPDOWN="dropdown")
    const = module("homeassistant.const")
    const.EntityCategory = SimpleNamespace(DIAGNOSTIC="diagnostic", CONFIG="config")
    const.UnitOfPower = SimpleNamespace(WATT="W")
    const.UnitOfEnergy = SimpleNamespace(KILO_WATT_HOUR="kWh")
    update = module("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class Coordinator:
        def __init__(self, hass, logger, **kwargs):
            self.hass = hass
            self.interval = kwargs["update_interval"]
            self.data, self.last_update_success = None, False
            self.ticks = 0

        async def async_config_entry_first_refresh(self):
            self.data = await self._async_update_data()
            self.last_update_success = True

        async def async_request_refresh(self):
            try:
                await self.async_config_entry_first_refresh()
            except UpdateFailed:
                self.last_update_success = False

        def async_update_listeners(self):
            self.ticks += 1

    class CoordinatorEntity:
        def __init__(self, coordinator):
            self.coordinator = coordinator

    update.DataUpdateCoordinator, update.UpdateFailed = Coordinator, UpdateFailed
    update.CoordinatorEntity = CoordinatorEntity
    components = module("homeassistant.components")
    sensor = module("homeassistant.components.sensor")
    components.sensor = sensor
    sensor.SensorEntity = type("SensorEntity", (), {})
    sensor.SensorDeviceClass = SimpleNamespace(
        POWER="power", ENERGY="energy", TIMESTAMP="timestamp", ENUM="enum"
    )

    @dataclass
    class Description:
        key: str
        translation_key: str
        device_class: str = None
        native_unit_of_measurement: str = None
        entity_category: str = None
        entity_registry_enabled_default: bool = True
        options: list = None

    sensor.SensorEntityDescription = Description
    button = module("homeassistant.components.button")
    button.ButtonEntity = type("ButtonEntity", (), {})
    devices, entities = {}, {}
    dr = module("homeassistant.helpers.device_registry")
    er = module("homeassistant.helpers.entity_registry")
    helpers.device_registry, helpers.entity_registry = dr, er
    dr.DeviceEntryType, dr.DeviceInfo = SimpleNamespace(SERVICE="service"), dict
    dr.async_get = lambda hass: SimpleNamespace(async_remove_device=lambda key: devices.pop(key))
    dr.async_entries_for_config_entry = lambda reg, entry_id: list(devices.values())
    er.async_get = lambda hass: SimpleNamespace(
        entities=entities, async_get=entities.get, async_remove=lambda key: entities.pop(key)
    )
    er.async_entries_for_config_entry = lambda reg, entry_id: list(entities.values())
    event = module("homeassistant.helpers.event")
    ticks = []
    event.async_track_time_interval = lambda hass, callback, interval: (
        ticks.append(callback) or (lambda: None)
    )
    calls = []

    class Hass:
        def __init__(self):
            self.states = SimpleNamespace(get=lambda entity_id: None)
            self.config = SimpleNamespace(
                latitude=48.3069,
                longitude=14.2858,
                elevation=270,
                path=lambda *parts: str(tmp_path.joinpath(*parts)),
            )
            self.config_entries = SimpleNamespace(
                async_update_entry=lambda entry, **kwargs: calls.append(("update", kwargs)),
                async_reload=self.reload,
                async_forward_entry_setups=self.forward,
                async_unload_platforms=self.unload,
            )

        async def async_add_executor_job(self, fn, *args):
            calls.append(("executor", fn.__name__))
            return await asyncio.to_thread(fn, *args)

        def async_create_task(self, awaitable):
            # The synchronous timer probe does not run an event loop.
            calls.append(("task", awaitable.cr_code.co_name))
            awaitable.close()

        async def reload(self, entry_id):
            calls.append(("reload", entry_id))

        async def forward(self, entry, platforms):
            calls.append(("forward", platforms))

        async def unload(self, entry, platforms):
            calls.append(("unload", platforms))
            return True

    for name in list(sys.modules):
        if name.startswith("custom_components.pvprog"):
            monkeypatch.delitem(sys.modules, name)
    component = importlib.import_module("custom_components.pvprog")
    flow = importlib.import_module("custom_components.pvprog.config_flow")
    coordinator = importlib.import_module("custom_components.pvprog.coordinator")
    native_sensor = importlib.import_module("custom_components.pvprog.sensor")
    entity = importlib.import_module("custom_components.pvprog.entity")
    native_button = importlib.import_module("custom_components.pvprog.button")
    yield SimpleNamespace(
        hass=Hass(),
        Entry=Entry,
        flow=flow,
        component=component,
        coordinator=coordinator,
        sensor=native_sensor,
        entity=entity,
        button=native_button,
        UpdateFailed=UpdateFailed,
        calls=calls,
        devices=devices,
        entities=entities,
        ticks=ticks,
    )
    for name in list(sys.modules):
        if name.startswith("custom_components.pvprog"):
            sys.modules.pop(name)


def settings(config):
    return {
        "plant_id": "a" * 32,
        "plant": json.loads(config.model_dump_json()),
        "refresh_minutes": 15,
        "labels": {"arrays": {"ost": "Ost", "west": "West"}, "inverters": {"wr1": "WR1"}},
    }


def run(awaitable):
    return asyncio.run(awaitable)


def test_coordinate_selectors_accept_precise_values_on_ha_2026_12(ha_api):
    flow = ha_api.flow.PVProgConfigFlow()
    flow.hass = ha_api.hass
    result = run(flow.async_step_user())
    fields = {str(key): value for key, value in result["data_schema"].schema.items()}
    for key in ("latitude", "longitude"):
        assert fields[key].config["step"] == "any"
    assert fields["latitude"](48.3069123) == 48.3069123
    assert fields["longitude"](14.2858123) == 14.2858123


def test_site_calibration_profiles_survive_options_and_are_isolated(ha_api, config):
    entry = ha_api.Entry(settings(config))
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, entry
    run(flow.async_step_init())
    assert not flow.radiation_settings().enabled
    form = run(
        flow.async_step_radiation_calibration(
            {
                "radiation_enabled": True,
                "radiation_model": "dwd_icon_d2",
            }
        )
    )
    assert form["step_id"] == "radiation_parameters"
    assert (
        run(
            flow.async_step_radiation_parameters(
                {
                    "beam_gain": 1.058,
                    "diffuse_gain_diffuse_rich": 0.884,
                }
            )
        )["step_id"]
        == "radiation_arrays"
    )
    run(flow.async_step_radiation_arrays({"action": "edit", "selected": "ost"}))
    assert (
        run(flow.async_step_radiation_delay({"release_minutes": 29.5}))["step_id"]
        == "radiation_arrays"
    )
    assert run(flow.async_step_radiation_delay({"release_minutes": 70}))["errors"]
    run(
        flow.async_step_radiation_calibration(
            {
                "radiation_enabled": True,
                "radiation_model": "geosphere_seamless",
            }
        )
    )
    run(
        flow.async_step_radiation_parameters(
            {"beam_gain": 1.010, "diffuse_gain_diffuse_rich": 0.682}
        )
    )
    run(flow.async_step_radiation_arrays({"action": "edit", "selected": "ost"}))
    run(flow.async_step_radiation_delay({"release_minutes": 29.2}))
    profiles = flow.radiation_settings().profiles
    assert profiles["dwd_icon_d2"].release_minutes["ost"] == 29.5
    assert profiles["geosphere_seamless"].release_minutes["ost"] == 29.2
    assert not entry.data["plant"]["radiation_calibration"]["enabled"]
    flow._config_entry = ha_api.Entry(flow.draft)
    reopened = ha_api.flow.PVProgOptionsFlow()
    reopened.hass, reopened._config_entry = ha_api.hass, flow._config_entry
    run(reopened.async_step_init())
    assert reopened.radiation_settings() == flow.radiation_settings()
    # Moving this configuration to a different physical site disables its fits.
    moved = dict(flow.draft["plant"]["site"], latitude=47.0)
    run(flow.async_step_site(moved))
    assert not flow.radiation_settings().enabled
    # Removing a module area must not leave an invalid delay reference.
    run(flow.async_step_arrays({"action": "remove", "selected": "ost"}))
    assert all("ost" not in p.release_minutes for p in flow.radiation_settings().profiles.values())


@pytest.mark.parametrize("use_options", [False, True])
def test_read_only_config_entry_can_be_copied_without_mutating_original(
    ha_api, config, use_options
):
    original = settings(config)
    changed = deepcopy(original)
    changed["plant"]["site"]["name"] = "Gespeicherte Optionen"
    entry = ha_api.Entry(original, options=changed if use_options else None)
    assert isinstance(entry.data, MappingProxyType)
    assert isinstance(entry.options, MappingProxyType)
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    expected_name = "Gespeicherte Optionen" if use_options else original["plant"]["site"]["name"]
    assert coordinator.plant.site.name == expected_name
    coordinator.configuration["plant"]["site"]["name"] = "Archivkopie"
    assert original["plant"]["site"]["name"] != "Archivkopie"
    assert changed["plant"]["site"]["name"] != "Archivkopie"
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, entry
    assert run(flow.async_step_init())["step_id"] == "menu"
    assert flow.draft["plant"]["site"]["name"] == expected_name
    flow.draft["plant"]["site"]["name"] = "Entwurf"
    assert original["plant"]["site"]["name"] != "Entwurf"
    assert changed["plant"]["site"]["name"] != "Entwurf"


def test_complete_configuration_dialog_creates_valid_plant(ha_api, monkeypatch):
    flow = ha_api.flow.PVProgConfigFlow()
    flow.hass = ha_api.hass
    first = run(flow.async_step_user())
    assert first["step_id"] == "site"
    data = first["data_schema"]({})
    data["name"] = "Testanlage"
    assert run(flow.async_step_site(data))["step_id"] == "menu"
    assert run(flow.async_step_finish())["errors"]["base"] == "incomplete_plant"
    form = run(flow.async_step_inverters())
    inverter = form["data_schema"]({})
    inverter.update(name="WR Süd", efficiency_percent=97, ac_limit_w=6000)
    run(flow.async_step_inverter(inverter))
    form = run(flow.async_step_arrays())
    roof = form["data_schema"]({})
    roof.update(name="Dach Süd", loss_percent=6, temperature_coefficient_percent_per_k=-0.4)
    run(flow.async_step_array(roof))
    inv = flow.draft["plant"]["inverters"][0]
    array = flow.draft["plant"]["arrays"][0]
    assert inv["efficiency"] == 0.97 and inv["ac_limit_w"] == 6000
    assert array["loss_fraction"] == 0.06 and array["temperature_coefficient_per_k"] == -0.004
    assert array["inverter_id"] == inv["id"]
    checked = []
    monkeypatch.setattr(
        ha_api.flow,
        "check_horizon",
        lambda plant, path, force: checked.append((plant, path, force)),
    )
    result = run(flow.async_step_finish())
    assert result["type"] == "create_entry" and result["title"] == "Testanlage"
    assert checked[0][2] is False
    assert checked[0][1].name == result["data"]["plant_id"]


def test_options_edit_preserves_ids_and_original_data(ha_api, config, monkeypatch):
    entry = ha_api.Entry(settings(config))
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, entry
    run(flow.async_step_init())
    form = run(flow.async_step_arrays({"action": "edit", "selected": "ost"}))
    values = form["data_schema"]({})
    values.update(name="Dach Ost neu", peak_power_kwp=7.5)
    run(flow.async_step_array(values))
    assert entry.data["plant"]["arrays"][0]["peak_power_kwp"] == 5
    edited = next(a for a in flow.draft["plant"]["arrays"] if a["id"] == "ost")
    assert edited["peak_power_kwp"] == 7.5
    monkeypatch.setattr(ha_api.flow, "check_horizon", lambda *args: None)
    result = run(flow.async_step_finish())
    assert result["data"]["labels"]["arrays"]["ost"] == "Dach Ost neu"
    assert result["data"]["plant_id"] == entry.data["plant_id"]


def test_cannot_remove_assigned_inverter_and_can_remove_array(ha_api, config):
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(settings(config))
    run(flow.async_step_init())
    result = run(flow.async_step_inverters({"action": "remove", "selected": "wr1"}))
    assert result["errors"]["base"] == "inverter_in_use"
    run(flow.async_step_arrays({"action": "remove", "selected": "ost"}))
    assert {a["id"] for a in flow.draft["plant"]["arrays"]} == {"west"}


def test_horizon_failure_stays_in_dialog_and_explicit_retry_forces(ha_api, config, monkeypatch):
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(settings(config))
    run(flow.async_step_init())
    flags = []

    def validate(plant, directory, force):
        flags.append(force)
        if not force:
            raise OSError("network unavailable")

    monkeypatch.setattr(ha_api.flow, "check_horizon", validate)
    result = run(flow.async_step_finish())
    assert result["type"] == "form" and result["errors"]["base"] == "cannot_fetch_horizon"
    assert run(flow.async_step_finish())["type"] == "create_entry"
    assert flags == [False, True]


@pytest.fixture
def forecast_data(config, weather):
    import pandas as pd

    from pvprog.engine import calculate_forecast

    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    weather.hourly.index += pd.Timestamp(now).floor("h") - pd.Timestamp("2026-06-21T00:00Z")
    extended = (
        weather.hourly.reindex(
            pd.date_range(
                pd.Timestamp(now).floor("h") - pd.Timedelta(hours=26), periods=78, freq="h"
            )
        )
        .ffill()
        .bfill()
    )
    weather = type(weather)(extended, now, weather.source)
    return calculate_forecast(config, weather, start=now, include_today=True)


def test_setup_executor_sensor_rollups_and_unload(ha_api, config, forecast_data, monkeypatch):
    forecast_module = importlib.import_module("custom_components.pvprog._engine.forecast")
    main_thread, worker_threads = get_ident(), []

    def build(plant, data_dir):
        worker_threads.append(get_ident())
        return deepcopy(forecast_data)

    monkeypatch.setattr(forecast_module, "build_forecast", build)
    entry = ha_api.Entry(settings(config))
    assert run(ha_api.component.async_setup_entry(ha_api.hass, entry))
    assert worker_threads and worker_threads[0] != main_thread
    coordinator = entry.runtime_data
    assert coordinator.interval == timedelta(minutes=15)
    assert coordinator.data_dir.name == entry.data["plant_id"]
    entities = []
    run(ha_api.sensor.async_setup_entry(ha_api.hass, entry, entities.extend))
    assert len(entities) == 66  # Includes five current-quarter forecast weather sensors.
    power = next(e for e in entities if e._attr_unique_id == "entry01:plant:plant:forecast_power_w")
    assert power.native_value == forecast_data["summary"]["forecast_power_w"]
    assert power.available and power._attr_state_class is None
    energy = next(
        e for e in entities if e._attr_unique_id == "entry01:arrays:ost:energy_next_48h_kwh"
    )
    assert energy.native_value == pytest.approx(
        sum(r["arrays"]["ost"]["energy_kwh"] for r in forecast_data["intervals"]), abs=1e-6
    )
    series = next(e for e in entities if e._attr_unique_id == "entry01:plant:plant:forecast_series")
    assert len(series.extra_state_attributes["forecast"]) == 192
    assert not series.entity_description.entity_registry_enabled_default
    ha_api.ticks[0](datetime.now(timezone.utc))
    assert coordinator.ticks == 1
    assert run(ha_api.component.async_unload_entry(ha_api.hass, entry))
    run(entry.listeners[0](ha_api.hass, entry))
    assert ("reload", entry.entry_id) in ha_api.calls


def test_hybrid_options_sensor_comparison_archive_and_return_to_baseline(
    ha_api, config, forecast_data, monkeypatch
):
    from pvprog.model_comparison import paired_forecast

    original = settings(config)
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(original)
    run(flow.async_step_init())
    form = run(flow.async_step_settings())
    values = form["data_schema"]({})
    assert values["weather_mode"] == "geosphere" and values["compare_weather_models"]
    values.update(weather_mode="icon_d2_hybrid", compare_weather_models=True)
    assert run(flow.async_step_settings(values))["step_id"] == "menu"
    assert flow.draft["plant"]["weather_mode"] == "icon_d2_hybrid"
    assert original["plant"].get("weather_mode", "geosphere") == "geosphere"
    values["weather_mode"] = "invalid"
    assert run(flow.async_step_settings(values))["errors"]["base"] == "invalid_settings"

    configured = config.model_copy(update={"weather_mode": "icon_d2_hybrid"})
    raw = deepcopy(forecast_data)
    raw["weather"].update(
        model="icon_d2_15min_geosphere_seamless",
        icon_status="available",
        radiation_segments=[
            {
                "start": raw["forecast_start"],
                "end": raw["forecast_end"],
                "model": "dwd_icon_d2",
                "resolution_minutes": 15,
            }
        ],
    )
    reference = deepcopy(raw)
    reference["summary"]["energy_today_kwh"] *= 0.8
    raw["model_comparison"] = paired_forecast(raw, reference)
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a: deepcopy(raw))
    entry = ha_api.Entry(settings(configured))
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    entry.runtime_data = coordinator
    run(coordinator.async_config_entry_first_refresh())
    entities = []
    run(ha_api.sensor.async_setup_entry(ha_api.hass, entry, entities.extend))
    assert len(entities) == 74
    model = {e.entity_description.key: e for e in entities if "model_" in e.entity_description.key}
    assert model["model_comparison_status"].native_value == "active"
    assert model["model_hybrid_today_kwh"].native_value == raw["summary"]["energy_today_kwh"]
    assert model["model_difference_today_kwh"].native_value == pytest.approx(
        raw["summary"]["energy_today_kwh"] * 0.2, abs=1e-6
    )
    assert len(model["model_comparison_series"].extra_state_attributes["forecast"]) == 192
    coordinator.comparison_data = {
        "yesterday": {
            "date": (
                datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Vienna")).date()
                - timedelta(days=1)
            ).isoformat(),
            "model_comparison": {
                "hybrid_error_kwh": -1,
                "geosphere_error_kwh": -3,
                "absolute_error_improvement_kwh": 2,
            },
        },
        "days": [],
    }
    assert model["model_improvement_yesterday_kwh"].native_value == 2
    coordinator.data["weather"]["icon_status"] = "fallback"
    coordinator.data["weather"]["radiation_segments"] = []
    assert model["model_comparison_status"].native_value == "fallback"
    status = next(e for e in entities if e.entity_description.key == "status")
    assert status.native_value == "degraded"
    ha_api.entities["sensor.model_test"] = SimpleNamespace(
        entity_id="sensor.model_test", unique_id="entry01:plant:plant:model_comparison_status"
    )
    baseline = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))
    ha_api.component.cleanup_removed_scopes(ha_api.hass, entry, baseline)
    assert "sensor.model_test" not in ha_api.entities


def test_failed_update_marks_sensors_unavailable(ha_api, config, forecast_data, monkeypatch):
    forecast_module = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(forecast_module, "build_forecast", lambda *args: deepcopy(forecast_data))
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))
    run(coordinator.async_config_entry_first_refresh())

    def fail(*args):
        raise ValueError("bad weather")

    monkeypatch.setattr(forecast_module, "build_forecast", fail)
    run(coordinator.async_request_refresh())
    assert not coordinator.last_update_success
    sensor = ha_api.sensor.PVProgSensor(
        coordinator, "plant", "plant", "PV", ha_api.sensor.DESCRIPTIONS[0]
    )
    assert not sensor.available


def test_availability_expires_on_age_or_local_midnight(ha_api):
    start = datetime(2026, 6, 21, 21, 59, tzinfo=timezone.utc)
    data = {
        "forecast_start": start.isoformat(),
        "forecast_end": (start + timedelta(hours=48)).isoformat(),
        "weather": {"fetched_at": start.isoformat()},
        "timezone": "Europe/Vienna",
    }
    assert ha_api.entity.snapshot_current(data, start)
    assert not ha_api.entity.snapshot_current(data, start + timedelta(minutes=2))
    assert not ha_api.entity.snapshot_current(data, start + timedelta(minutes=31))


def test_registry_cleanup_only_removes_deleted_scopes(ha_api, config):
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))
    ha_api.entities.update(
        {
            "sensor.keep": SimpleNamespace(
                entity_id="sensor.keep", unique_id="entry01:arrays:ost:forecast_power_w"
            ),
            "sensor.remove": SimpleNamespace(
                entity_id="sensor.remove", unique_id="entry01:arrays:deleted:forecast_power_w"
            ),
        }
    )
    ha_api.devices.update(
        {
            "keep": SimpleNamespace(
                id="keep",
                identifiers={("pvprog", "entry01:arrays:ost")},
                config_entries={"entry01"},
            ),
            "remove": SimpleNamespace(
                id="remove",
                identifiers={("pvprog", "entry01:arrays:deleted")},
                config_entries={"entry01"},
            ),
        }
    )
    ha_api.component.cleanup_removed_scopes(
        ha_api.hass, ha_api.Entry(settings(config)), coordinator
    )
    assert set(ha_api.entities) == {"sensor.keep"}
    assert set(ha_api.devices) == {"keep"}


def test_button_requests_one_explicit_horizon_refresh(ha_api, config):
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))
    calls = []

    async def request():
        calls.append(coordinator._force_horizon)

    coordinator.async_request_refresh = request
    button = ha_api.button.PVProgRefreshHorizonButton(coordinator)
    run(button.async_press())
    assert calls == [True] and button.available


def test_native_bundled_engine_executes_complete_pipeline(ha_api, config, weather, monkeypatch):
    import pandas as pd

    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    voibos = importlib.import_module("custom_components.pvprog._engine.voibos")
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    weather.hourly.index += pd.Timestamp(now).floor("h") - pd.Timestamp("2026-06-21T00:00Z")
    extended = (
        weather.hourly.reindex(
            pd.date_range(
                pd.Timestamp(now).floor("h") - pd.Timedelta(hours=26), periods=78, freq="h"
            )
        )
        .ffill()
        .bfill()
    )
    weather = type(weather)(extended, now, weather.source)
    monkeypatch.setattr(engine, "fetch_weather", lambda *a, **kw: weather)

    def profile(query):
        return {
            "abfragestatus": "erfolgreich",
            "abfragekoordinaten": {
                "CRS": 4326,
                "rechtswert": query.longitude,
                "hochwert": query.latitude,
            },
            "abfragehoehe": f"261.4 (+{query.height_m:.1f})",
            "horizont": [
                {"azimuth": azimuth, "hoehenwinkelDTM": 2, "hoehenwinkelDSM": 4}
                for azimuth in range(360)
            ],
        }

    monkeypatch.setattr(voibos, "fetch_response", profile)
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))
    run(coordinator.async_config_entry_first_refresh())
    assert len(coordinator.data["intervals"]) == 192
    assert len(coordinator.data["today_intervals"]) in (92, 96, 100)
    assert coordinator.data["summary"]["energy_today_kwh"] >= 0
    assert coordinator.data["horizon"]["source"] == "voibos"
    assert set(coordinator.data["scopes"]["arrays"]) == {"ost", "west"}
    assert (coordinator.data_dir / "forecast.json").is_file()


def measured_state(value, kind, unit, state_class=None):
    return SimpleNamespace(
        state=str(value),
        last_updated=datetime.now(timezone.utc),
        attributes={
            "device_class": kind,
            "unit_of_measurement": unit,
            "state_class": state_class,
            "last_reset": None,
        },
    )


def test_recording_options_accept_measurements_preserve_config_and_can_clear(ha_api, config):
    states = {
        "sensor.pv_power": measured_state(1.5, "power", "kW", "measurement"),
        "sensor.pv_yield": measured_state(23.5, "energy", "kWh", "total_increasing"),
    }
    ha_api.hass.states = SimpleNamespace(get=states.get)
    entry = ha_api.Entry(settings(config))  # Existing v0.3.1 entry has no new settings.
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, entry
    run(flow.async_step_init())
    form = run(flow.async_step_recording())
    values = form["data_schema"]({})
    assert values == {
        "archive_enabled": True,
        "retention_days": 90.0,
        "counter_gap_max_minutes": 30.0,
        "min_counter_observed_coverage_percent": 0.0,
    }
    values.update(
        power_sensor="sensor.pv_power", energy_sensor="sensor.pv_yield", retention_days=30
    )
    assert run(flow.async_step_recording(values))["step_id"] == "menu"
    assert flow.draft["actual_sensors"] == {"power": "sensor.pv_power", "energy": "sensor.pv_yield"}
    assert flow.draft["archive"] == {"enabled": True, "retention_days": 30}
    assert "actual_sensors" not in entry.data  # Cancel would keep the original entry untouched.
    form = run(flow.async_step_recording())
    cleared = form["data_schema"]({})  # An omitted selection must not restore its previous value.
    run(flow.async_step_recording(cleared))
    assert flow.draft["actual_sensors"] == {"power": None, "energy": None}
    assert flow.draft["plant"] == entry.data["plant"]


@pytest.mark.parametrize(
    "field,entity_id,kind,unit,state_class",
    [
        ("power_sensor", "sensor.bad", "energy", "kWh", "total"),
        ("energy_sensor", "sensor.bad", "energy", "kWh", "measurement"),
        ("power_sensor", "sensor.bad", "power", "V", "measurement"),
        ("power_sensor", "sensor.own", "power", "W", "measurement"),
    ],
)
def test_recording_rejects_wrong_units_counters_and_own_predictions(
    ha_api, config, field, entity_id, kind, unit, state_class
):
    states = {entity_id: measured_state(20, kind, unit, state_class)}
    ha_api.hass.states = SimpleNamespace(get=states.get)
    ha_api.entities["sensor.own"] = SimpleNamespace(entity_id="sensor.own", platform="pvprog")
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(settings(config))
    run(flow.async_step_init())
    result = run(
        flow.async_step_recording({"archive_enabled": True, "retention_days": 90, field: entity_id})
    )
    assert result["errors"]["base"] == "invalid_recording"
    assert "actual_sensors" not in flow.draft


def test_actuals_normalize_units_and_keep_unknown_nan_and_missing(ha_api, config):
    actuals = importlib.import_module("custom_components.pvprog.actuals")
    states = {
        "sensor.p": measured_state(2.5, "power", "kW", "measurement"),
        "sensor.e": measured_state(1234, "energy", "Wh", "total_increasing"),
    }
    ha_api.hass.states = SimpleNamespace(get=states.get)
    selected = {"power": "sensor.p", "energy": "sensor.e"}
    rows = actuals.capture_actuals(ha_api.hass, selected)
    assert [row["value"] for row in rows] == [2500, 1.234]
    assert [row["unit"] for row in rows] == ["W", "kWh"]
    assert rows[0]["last_updated"] and rows[0]["last_reported"]
    states["sensor.p"].state = "unknown"
    states["sensor.e"].state = "nan"
    rows = actuals.capture_actuals(ha_api.hass, selected)
    assert [row["status"] for row in rows] == ["unknown", "invalid"]
    assert all(row["value"] is None for row in rows)
    states.clear()
    assert all(row["status"] == "missing" for row in actuals.capture_actuals(ha_api.hass, selected))


def test_forecast_and_actuals_are_archived_without_hurting_forecast_on_disk_error(
    ha_api, config, forecast_data, monkeypatch
):
    import gzip
    import sqlite3

    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a: deepcopy(forecast_data))
    selected = settings(config)
    selected["actual_sensors"] = {"power": "sensor.pv_power"}
    states = {"sensor.pv_power": measured_state(2000, "power", "W", "measurement")}
    ha_api.hass.states = SimpleNamespace(get=states.get)
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(selected))
    run(coordinator.async_config_entry_first_refresh())
    run(coordinator.async_record_actuals())
    path = coordinator.data_dir / "archive.sqlite3"
    with sqlite3.connect(path) as connection:
        blob = connection.execute("SELECT payload_gzip FROM forecasts").fetchone()[0]
        snapshot = json.loads(gzip.decompress(blob))
        sample = json.loads(connection.execute("SELECT payload FROM actuals").fetchone()[0])
    assert snapshot["configuration"]["archive"] == {"enabled": True, "retention_days": 90}
    assert len(snapshot["forecast"]["intervals"]) == 192
    assert snapshot["forecast"]["scopes"]["arrays"]["ost"]
    assert sample["value"] == 2000 and sample["entity_id"] == "sensor.pv_power"

    def broken(*args):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(coordinator.archive, "save_forecast", broken)
    monkeypatch.setattr(coordinator.archive, "save_actuals", broken)
    run(coordinator.async_request_refresh())
    run(coordinator.async_record_actuals())
    assert coordinator.last_update_success
    assert coordinator.data["archive"]["status"] == "error"
    assert coordinator.actuals_archive_error == "disk full"
    status = ha_api.sensor.PVProgSensor(
        coordinator,
        "plant",
        "plant",
        "PV",
        next(desc for desc in ha_api.sensor.DIAGNOSTICS if desc.key == "status"),
    )
    assert status.native_value == "degraded"
    assert status.extra_state_attributes["forecast_archive"]["status"] == "error"


def test_disabling_archive_does_not_create_database(ha_api, config, forecast_data, monkeypatch):
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a: deepcopy(forecast_data))
    configured = settings(config)
    configured["archive"] = {"enabled": False, "retention_days": 90}
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(configured))
    run(coordinator.async_config_entry_first_refresh())
    run(coordinator.async_record_actuals())
    assert coordinator.data["archive"]["status"] == "disabled"
    assert not (coordinator.data_dir / "archive.sqlite3").exists()


def test_energy_platform_and_full_day_sensors_use_same_forecast(
    ha_api, config, forecast_data, monkeypatch
):
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a: deepcopy(forecast_data))
    entry = ha_api.Entry(settings(config))
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    run(coordinator.async_config_entry_first_refresh())
    entry.runtime_data = coordinator
    ha_api.hass.config_entries.async_get_entry = lambda ident: (
        entry if ident == entry.entry_id else None
    )
    energy = importlib.import_module("custom_components.pvprog.energy")
    series = run(energy.async_get_solar_forecast(ha_api.hass, entry.entry_id))["wh_hours"]
    day_end = datetime.fromisoformat(forecast_data["today_intervals"][-1]["end"])
    total_today = sum(
        value for timestamp, value in series.items() if datetime.fromisoformat(timestamp) < day_end
    )
    assert total_today == pytest.approx(
        forecast_data["summary"]["energy_today_kwh"] * 1000, abs=0.002
    )
    description = next(d for d in ha_api.sensor.DESCRIPTIONS if d.key == "energy_today_kwh")
    sensor = ha_api.sensor.PVProgSensor(coordinator, "plant", "plant", "PV", description)
    assert sensor.native_value == forecast_data["summary"]["energy_today_kwh"]
    array = ha_api.sensor.PVProgSensor(coordinator, "arrays", "ost", "Ost", description)
    assert array.native_value == pytest.approx(
        sum(row["arrays"]["ost"]["energy_kwh"] for row in forecast_data["today_intervals"]),
        abs=1e-6,
    )
    assert run(energy.async_get_solar_forecast(ha_api.hass, "missing")) is None
    coordinator.last_update_success = False
    assert run(energy.async_get_solar_forecast(ha_api.hass, entry.entry_id)) is None


def test_forecast_range_dialog_preserves_readonly_config_and_validates_whole_days(ha_api, config):
    original = settings(config)
    original["plant"].pop("forecast_days")  # Old entry upgrades to the seven-day default.
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(original)
    run(flow.async_step_init())
    form = run(flow.async_step_settings())
    values = form["data_schema"]({})
    assert values["forecast_days"] == 7
    values["forecast_days"] = 3.5
    assert run(flow.async_step_settings(values))["errors"]["base"] == "invalid_settings"
    values["forecast_days"] = 4
    assert run(flow.async_step_settings(values))["step_id"] == "menu"
    assert flow.draft["plant"]["forecast_days"] == 4
    assert "forecast_days" not in original["plant"]


def test_weekly_sensor_creation_and_cleanup_when_shortening_horizon(ha_api, config):
    configured = settings(config.model_copy(update={"forecast_days": 7}))
    entry = ha_api.Entry(configured)
    entry.runtime_data = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    entities = []
    run(ha_api.sensor.async_setup_entry(ha_api.hass, entry, entities.extend))
    assert len(entities) == 86
    assert {
        e.entity_description.key for e in entities if "energy_day_" in e.entity_description.key
    } == {f"energy_day_{offset}_kwh" for offset in range(2, 7)}
    ha_api.entities.update(
        {
            f"sensor.day_{offset}": SimpleNamespace(
                entity_id=f"sensor.day_{offset}",
                unique_id=f"entry01:plant:plant:energy_day_{offset}_kwh",
            )
            for offset in range(2, 7)
        }
    )
    shorter = ha_api.coordinator.PVProgCoordinator(
        ha_api.hass, ha_api.Entry(settings(config.model_copy(update={"forecast_days": 3})))
    )
    ha_api.component.cleanup_removed_scopes(ha_api.hass, entry, shorter)
    assert set(ha_api.entities) == {"sensor.day_2"}


def test_daily_comparison_sensors_read_archive_and_survive_weather_failure(
    ha_api, config, forecast_data, monkeypatch
):
    from pvprog.comparison import day_bounds

    now = datetime.now(timezone.utc)
    yesterday = now.astimezone(ZoneInfo("Europe/Vienna")).date() - timedelta(days=1)
    start, end = day_bounds(yesterday, "Europe/Vienna")
    now = end + timedelta(hours=1)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(ha_api.coordinator, "datetime", FrozenDateTime)
    monkeypatch.setattr(ha_api.sensor, "datetime", FrozenDateTime)
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))
    issue = start - timedelta(minutes=15)
    rows = [
        {
            "start": (start + timedelta(minutes=i)).isoformat(),
            "end": (start + timedelta(minutes=i + 15)).isoformat(),
            "energy_kwh": 0.25,
        }
        for i in range(0, int((end - start).total_seconds() / 60), 15)
    ]
    saved = coordinator.archive.save_forecast(
        {
            "generated_at": issue.isoformat(),
            "forecast_start": start.isoformat(),
            "forecast_end": end.isoformat(),
            "intervals": rows,
        },
        {},
        "test",
        now=issue,
    )
    observations = []
    actuals = importlib.import_module("custom_components.pvprog.actuals")
    current = start - timedelta(minutes=1)
    while current <= end + timedelta(minutes=1):
        state = measured_state(1.5, "power", "kW", "measurement")
        state.last_updated = state.last_reported = current
        ha_api.hass.states = SimpleNamespace(get=lambda ident: state)
        observations.extend(actuals.capture_actuals(ha_api.hass, {"power": "sensor.pv"}, current))
        current += timedelta(minutes=1)
    coordinator.archive.save_actuals(observations, now=now)
    run(coordinator.async_refresh_comparisons())
    descriptions = {desc.key: desc for desc in ha_api.sensor.COMPARISON_DESCRIPTIONS}
    sensors = {
        key: ha_api.sensor.PVProgComparisonSensor(coordinator, desc)
        for key, desc in descriptions.items()
    }
    expected_forecast = (end - start).total_seconds() / 3600
    error = sensors["comparison_error_yesterday_kwh"]
    assert error.available and error.native_value == expected_forecast * 0.5
    assert sensors["comparison_error_yesterday_percent"].native_value == 50
    assert sensors["comparison_status"].native_value == "ok"
    assert error.extra_state_attributes["forecast"]["id"] == saved["id"]
    assert error.extra_state_attributes["actual"]["method"] == "power_trapezoid"
    assert error._attr_state_class is None
    assert not descriptions["comparison_history"].entity_registry_enabled_default
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")

    def broken(*args):
        raise ValueError("weather offline")

    monkeypatch.setattr(engine, "build_forecast", broken)
    run(coordinator.async_request_refresh())
    assert not coordinator.last_update_success and error.available
    assert error.native_value == expected_forecast * 0.5
    coordinator.comparison_data["yesterday"]["date"] = (yesterday - timedelta(days=1)).isoformat()
    assert not error.available


def test_comparison_error_is_diagnostic_and_does_not_break_current_forecast(
    ha_api, config, forecast_data, monkeypatch
):
    import sqlite3

    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(settings(config)))

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("archive locked")

    monkeypatch.setattr(coordinator.archive, "compare_days", broken)
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *args: deepcopy(forecast_data))
    run(coordinator.async_config_entry_first_refresh())
    assert coordinator.last_update_success
    run(coordinator.async_refresh_comparisons())
    assert coordinator.comparison_error == "archive locked"
    desc = next(d for d in ha_api.sensor.COMPARISON_DESCRIPTIONS if d.key == "comparison_status")
    sensor = ha_api.sensor.PVProgComparisonSensor(coordinator, desc)
    assert sensor.available and sensor.native_value == "archive_error"
    assert sensor.extra_state_attributes["error"] == "archive locked"


def test_calibration_options_validate_reset_and_preserve_existing_settings(ha_api, config):
    original = settings(config)
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(original)
    run(flow.async_step_init())
    form = run(flow.async_step_menu({"action": "calibration"}))
    values = form["data_schema"]({})
    assert values == {"enabled": True, "window_days": 30, "min_days": 7, "restart_learning": False}
    values.update(window_days=7, min_days=8)
    assert run(flow.async_step_calibration(values))["errors"]["base"] == "invalid_calibration"
    values.update(window_days=30, min_days=3.5)
    assert run(flow.async_step_calibration(values))["errors"]["base"] == "invalid_calibration"
    values.update(min_days=3, restart_learning=True)
    assert run(flow.async_step_calibration(values))["step_id"] == "menu"
    since = flow.draft["calibration"]["since"]
    assert datetime.fromisoformat(since.replace("Z", "+00:00")).tzinfo is not None
    assert "calibration" not in original and flow.draft["plant"] == original["plant"]
    values.update(enabled=False, restart_learning=False)
    run(flow.async_step_calibration(values))
    assert flow.draft["calibration"]["since"] == since
    assert not flow.draft["calibration"]["enabled"]


def test_calibration_updates_forecast_scopes_energy_and_archive(
    ha_api, config, forecast_data, monkeypatch
):
    import gzip
    import sqlite3

    entry = ha_api.Entry(settings(config))
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a: deepcopy(forecast_data))
    threads = []

    def samples(*args):
        threads.append(get_ident())
        return (
            [
                {"date": f"2026-12-{i + 1:02}", "raw_forecast_kwh": 20, "actual_kwh": 28.8}
                for i in range(7)
            ],
            {},
        )

    monkeypatch.setattr(coordinator.archive, "calibration_samples", samples)
    run(coordinator.async_config_entry_first_refresh())
    assert threads and threads[0] != get_ident()
    data = coordinator.data
    assert data["calibration"]["factor"] == 1.2
    assert data["calibration"]["status"] == "active"
    assert data["summary"]["energy_today_kwh"] > forecast_data["summary"]["energy_today_kwh"]
    assert data["scopes"]["arrays"]["ost"]["energy_today_kwh"] > 0
    assert data["uncalibrated"]["intervals"] == forecast_data["intervals"]
    with sqlite3.connect(coordinator.archive.path) as connection:
        stored = json.loads(
            gzip.decompress(connection.execute("SELECT payload_gzip FROM forecasts").fetchone()[0])
        )
    assert stored["forecast"]["calibration"]["factor"] == 1.2
    assert stored["forecast"]["uncalibrated"]["summary"] == forecast_data["summary"]
    assert stored["configuration"]["calibration"]["enabled"]
    latest = json.loads((coordinator.data_dir / "forecast.json").read_text(encoding="utf-8"))
    assert latest["summary"] == data["summary"]
    entry.runtime_data = coordinator
    ha_api.hass.config_entries.async_get_entry = lambda ident: entry
    energy = importlib.import_module("custom_components.pvprog.energy")
    series = run(energy.async_get_solar_forecast(ha_api.hass, entry.entry_id))["wh_hours"]
    day_end = datetime.fromisoformat(data["today_intervals"][-1]["end"])
    total_today = sum(
        value for timestamp, value in series.items() if datetime.fromisoformat(timestamp) < day_end
    )
    assert total_today == pytest.approx(data["summary"]["energy_today_kwh"] * 1000, abs=0.002)
    for desc in ha_api.sensor.DIAGNOSTICS:
        if desc.key.startswith("calibration_"):
            sensor = ha_api.sensor.PVProgSensor(coordinator, "plant", "plant", "PV", desc)
            assert sensor.native_value in (1.2, 7, "active")
            assert len(sensor.extra_state_attributes["training"]) == 7


@pytest.mark.parametrize(
    "mode,status",
    [("disabled", "disabled"), ("archive_off", "archive_disabled"), ("error", "archive_error")],
)
def test_calibration_falls_back_to_raw_forecast(
    ha_api, config, forecast_data, monkeypatch, mode, status
):
    configured = settings(config)
    if mode == "disabled":
        configured["calibration"] = {"enabled": False}
    if mode == "archive_off":
        configured["archive"] = {"enabled": False, "retention_days": 90}
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(configured))
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a: deepcopy(forecast_data))
    if mode == "error":

        def broken(*args):
            raise OSError("calibration archive offline")

        monkeypatch.setattr(coordinator.archive, "calibration_samples", broken)
    run(coordinator.async_config_entry_first_refresh())
    assert coordinator.last_update_success
    assert coordinator.data["calibration"]["status"] == status
    assert coordinator.data["calibration"]["factor"] == 1
    assert (
        coordinator.data["summary"]["energy_today_kwh"]
        == forecast_data["summary"]["energy_today_kwh"]
    )


def test_comparison_options_persist_and_reach_coordinator(ha_api, config):
    original = settings(config)
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(original)
    run(flow.async_step_init())
    values = run(flow.async_step_recording())["data_schema"]({})
    values.update(counter_gap_max_minutes=60, min_counter_observed_coverage_percent=97)
    assert run(flow.async_step_recording(values))["step_id"] == "menu"
    entry = ha_api.Entry(original, options=flow.draft)
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    assert coordinator.comparison_settings.counter_gap_max_minutes == 60
    assert coordinator.comparison_settings.min_counter_observed_coverage_percent == 97
    assert coordinator.configuration["comparison"] == flow.draft["comparison"]
    seen = []

    def compare(zone, *, now, settings):
        seen.append(settings.model_dump(mode="json"))
        return {"yesterday": {"date": "2026-01-01", "status": "insufficient_counter_coverage"}}

    coordinator.archive.compare_days = compare
    coordinator._compare(datetime.now(timezone.utc))
    assert seen == [flow.draft["comparison"]]
    assert "comparison" not in original


@pytest.mark.parametrize(
    "field,value",
    [
        ("counter_gap_max_minutes", 4),
        ("counter_gap_max_minutes", 181),
        ("counter_gap_max_minutes", 30.5),
        ("min_counter_observed_coverage_percent", -1),
        ("min_counter_observed_coverage_percent", 101),
    ],
)
def test_invalid_comparison_options_do_not_change_settings(ha_api, config, field, value):
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(settings(config))
    run(flow.async_step_init())
    values = run(flow.async_step_recording())["data_schema"]({})
    values[field] = value
    assert run(flow.async_step_recording(values))["errors"]["base"] == "invalid_recording"
    assert "comparison" not in flow.draft


def test_diagnostics_options_are_opt_in_and_preserve_plant(ha_api, config):
    original = settings(config)
    flow = ha_api.flow.PVProgOptionsFlow()
    flow.hass, flow._config_entry = ha_api.hass, ha_api.Entry(original)
    run(flow.async_step_init())
    form = run(flow.async_step_menu({"action": "diagnostics"}))
    assert form["data_schema"]({}) == {"diagnostics_enabled": False}
    assert run(flow.async_step_diagnostics({"diagnostics_enabled": True}))["step_id"] == "menu"
    assert flow.draft["diagnostics"] == {"enabled": True}
    assert flow.draft["plant"] == original["plant"] and "diagnostics" not in original
    run(flow.async_step_diagnostics({"diagnostics_enabled": False}))
    assert flow.draft["diagnostics"] == {"enabled": False}
    download = importlib.import_module("custom_components.pvprog.diagnostics")
    assert (
        run(download.async_get_config_entry_diagnostics(ha_api.hass, ha_api.Entry(original)))[
            "status"
        ]
        == "not_loaded"
    )


@pytest.mark.parametrize(
    "mode,status,requested",
    [
        ("off", "disabled", False),
        ("archive_off", "archive_disabled", False),
        ("no_power", "no_power_sensor", True),
        ("error", "archive_error", True),
    ],
)
def test_diagnostics_guardrails_do_not_break_forecast(
    ha_api, config, forecast_data, monkeypatch, mode, status, requested
):
    configured = settings(config)
    configured["diagnostics"] = {"enabled": mode != "off"}
    configured["actual_sensors"] = {"power": "sensor.pv"} if mode != "no_power" else {}
    if mode == "archive_off":
        configured["archive"] = {"enabled": False, "retention_days": 90}
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, ha_api.Entry(configured))
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    calls = []

    def build(*args, **kwargs):
        calls.append(kwargs.get("diagnostics", False))
        return deepcopy(forecast_data)

    monkeypatch.setattr(engine, "build_forecast", build)
    if mode == "error":

        def broken(*args):
            raise OSError("diagnostic disk offline")

        monkeypatch.setattr(coordinator, "_diagnose", broken)
    run(coordinator.async_config_entry_first_refresh())
    assert coordinator.last_update_success and calls == [requested]
    run(coordinator.async_refresh_diagnostics())
    assert coordinator.diagnostic_data["status"] == status
    if mode == "error":
        assert coordinator.diagnostic_error == "diagnostic disk offline"


def test_native_diagnostic_comparison_records_visibility_and_sensor_errors(
    ha_api, config, weather, monkeypatch
):
    from test_diagnostics import seed

    from pvprog.config import HorizonPoint
    from pvprog.engine import calculate_forecast

    config = config.model_copy(update={"forecast_days": 1})
    start = datetime(2026, 6, 21, 5, 47, tzinfo=timezone.utc)
    now = datetime(2026, 6, 21, 6, 20, tzinfo=timezone.utc)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(ha_api.coordinator, "datetime", FrozenDateTime)
    monkeypatch.setattr(ha_api.sensor, "datetime", FrozenDateTime)
    archive_module = importlib.import_module("custom_components.pvprog._engine.archive")
    monkeypatch.setattr(archive_module, "datetime", FrozenDateTime)
    data = calculate_forecast(
        config,
        weather,
        start=start,
        generated_at=start,
        diagnostics=True,
        base_horizon={"ost": (HorizonPoint(azimuth_deg=0, elevation_deg=80),), "west": ()},
    )
    configured = settings(config)
    configured.update(diagnostics={"enabled": True}, actual_sensors={"power": "sensor.pv"})
    entry = ha_api.Entry(configured)
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    entry.runtime_data = coordinator
    seed(coordinator.archive, config, data)
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    threads = []

    def build(*args, **kwargs):
        assert kwargs["diagnostics"]
        threads.append(get_ident())
        return deepcopy(data)

    monkeypatch.setattr(engine, "build_forecast", build)
    run(coordinator.async_config_entry_first_refresh())
    assert threads and threads[0] != get_ident()
    run(coordinator.async_refresh_diagnostics())
    assert coordinator.diagnostic_data["groups"]["mixed"]["compared_intervals"] == 1
    descriptions = {desc.key: desc for desc in ha_api.sensor.DIAGNOSTIC_MODE_DESCRIPTIONS}
    sensor = ha_api.sensor.PVProgDiagnosticSensor(
        coordinator, descriptions["diagnostic_mixed_error_w"]
    )
    assert sensor.available and sensor.native_value is not None
    assert sensor.extra_state_attributes["formula"] == "actual_minus_forecast"
    assert sensor._attr_state_class is None
    download = importlib.import_module("custom_components.pvprog.diagnostics")
    exported = run(download.async_get_config_entry_diagnostics(ha_api.hass, entry))
    assert exported["diagnostic_mode_enabled"] and len(
        exported["latest_forecast"]["radiation"]["intervals"]
    ) == min(96, len(data["diagnostics"]["intervals"]))
    assert any(row["status"] == "ok" for row in exported["comparisons"])
    encoded = json.dumps(exported, allow_nan=False)
    assert "sensor.pv" not in encoded and "latitude" not in encoded and "longitude" not in encoded
    assert "sun_visible_minutes" in encoded
    # Current weather availability does not hide an already archived power comparison.
    coordinator.last_update_success = False
    assert sensor.available
    coordinator.diagnostic_data["period_end"] = (now - timedelta(hours=2)).isoformat()
    assert not sensor.available


def test_setup_and_forecast_do_not_wait_for_pending_archive_analysis(
    ha_api, config, forecast_data, monkeypatch
):
    engine = importlib.import_module("custom_components.pvprog._engine.forecast")
    monkeypatch.setattr(engine, "build_forecast", lambda *a, **k: deepcopy(forecast_data))

    async def scenario():
        entered, release = asyncio.Event(), asyncio.Event()
        created = []

        async def pending(self):
            entered.set()
            await release.wait()

        monkeypatch.setattr(
            ha_api.coordinator.PVProgCoordinator, "async_refresh_diagnostics", pending
        )
        configured = settings(config.model_copy(update={"weather_mode": "icon_d2_hybrid"}))
        configured["diagnostics"] = {"enabled": True}
        entry = ha_api.Entry(configured)

        def background(hass, target, name):
            task = asyncio.create_task(target)
            created.append(task)
            return task

        monkeypatch.setattr(entry, "async_create_background_task", background)
        assert await asyncio.wait_for(ha_api.component.async_setup_entry(ha_api.hass, entry), 2)
        coordinator = entry.runtime_data
        assert coordinator.last_update_success
        await asyncio.wait_for(entered.wait(), 2)
        assert not created[0].done()
        # An unfinished archive coroutine must not block forecast refresh either.
        await asyncio.wait_for(coordinator.async_config_entry_first_refresh(), 2)
        ha_api.ticks[0](datetime.now(timezone.utc))
        ha_api.ticks[0](datetime.now(timezone.utc))
        assert len(created) == 1
        coordinator.async_stop_maintenance()
        release.set()
        await asyncio.wait_for(created[0], 2)
        coordinator.async_start_maintenance()
        assert len(created) == 1
        assert coordinator._stopping.is_set()

    run(scenario())


def test_weather_sensors_and_download_work_without_strict_radiation_diagnostics(
    ha_api, config, forecast_data
):
    entry = ha_api.Entry(settings(config))
    coordinator = ha_api.coordinator.PVProgCoordinator(ha_api.hass, entry)
    entry.runtime_data = coordinator
    coordinator.data = deepcopy(forecast_data)
    coordinator.last_update_success = True
    now = datetime.now(timezone.utc)
    left = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    row = {
        "start": left.isoformat(),
        "end": (left + timedelta(minutes=15)).isoformat(),
        "ghi": 123.4,
        "dni": 234.5,
        "dhi": 45.6,
        "cloud_cover": 88.0,
        "weather_code": 3,
        "weather_condition": "overcast",
        "cloud_status": "complete",
        "radiation_model": "dwd_icon_d2",
        "radiation_resolution_minutes": 15,
    }
    coordinator.data["weather_inputs"]["intervals"] = [row]
    for description in ha_api.sensor.WEATHER_DESCRIPTIONS:
        sensor = ha_api.sensor.PVProgWeatherSensor(coordinator, description)
        field = description.key.removeprefix("weather_")
        assert sensor.available
        assert sensor.native_value == row["weather_condition" if field == "condition" else field]
        assert sensor.extra_state_attributes["weather_code"] == 3
        assert sensor.extra_state_attributes["radiation_resolution_minutes"] == 15
        assert sensor._attr_state_class is None
    download = importlib.import_module("custom_components.pvprog.diagnostics")
    data = run(download.async_get_config_entry_diagnostics(ha_api.hass, entry))
    assert not data["diagnostic_mode_enabled"]
    assert data["weather_inputs"]["intervals"][0]["ghi"] == 123.4
    assert data["weather_inputs"]["provider_series"]["baseline_hourly"]["records"]
