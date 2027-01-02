"""UI configuration of the complete plant; no JSON editor or separate server."""

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

try:
    import probatio as schema
except ImportError:  # Older HA releases and the Python 3.10 development harness.
    import voluptuous as schema
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from ._engine.calibration import CalibrationSettings
from ._engine.comparison import ComparisonSettings
from ._engine.config import Array, Config, Inverter, RadiationCalibration, RadiationProfile, Site
from ._engine.radiation_calibration import reference_preset
from ._engine.weather import ICON_MODEL, MODEL
from .actuals import UNITS, own_entities, validate_actual_sensor
from .const import DEFAULT_REFRESH_MINUTES, DOMAIN


def number(minimum, maximum, step=0.1):
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def choice(options, translation_key=None):
    config = selector.SelectSelectorConfig(
        options=options,
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
    if translation_key is not None:
        config["translation_key"] = translation_key
    return selector.SelectSelector(config)


def check_horizon(plant, directory, force):
    from ._engine.voibos import load_voibos_horizons

    load_voibos_horizons(Config.model_validate(plant), directory, force=force)


class PlantFlow:
    """Shared add/edit/remove workflow for setup and later options."""

    def __init__(self):
        super().__init__()
        self.draft = None
        self.editing = None
        self.retry_horizon = False
        self.radiation_model = MODEL
        self.calibration_array = None

    def radiation_settings(self):
        stored = self.draft["plant"].get("radiation_calibration")
        if stored is not None and stored.get("profiles"):
            return RadiationCalibration.model_validate(stored)
        try:
            preset = reference_preset(Config.model_validate(self.draft["plant"]))
            return preset.model_copy(update={"enabled": stored["enabled"]}) if stored else preset
        except ValueError:
            return RadiationCalibration()

    @property
    def radiation_model_name(self):
        return "ICON-D2" if self.radiation_model == ICON_MODEL else "GeoSphere Seamless / Fallback"

    def invalidate_radiation_calibration(self):
        settings = self.draft["plant"].get("radiation_calibration")
        if settings:
            settings["enabled"] = False

    def initialize(self):
        self.draft = {
            "plant_id": uuid4().hex,
            "plant": {
                "site": {},
                "arrays": [],
                "inverters": [],
                "horizon": {
                    "source": "voibos",
                    "cache_days": 365,
                    "voibos": {"profile": "combined", "retry_hours": 24},
                },
            },
            "labels": {"arrays": {}, "inverters": {}},
            "refresh_minutes": DEFAULT_REFRESH_MINUTES,
            "archive": {"enabled": True, "retention_days": 90},
            "actual_sensors": {"power": None, "energy": None},
            "comparison": ComparisonSettings().model_dump(mode="json"),
            "calibration": CalibrationSettings().model_dump(mode="json"),
            "diagnostics": {"enabled": False},
        }

    async def async_step_site(self, user_input=None):
        if self.draft is None:
            self.initialize()
        errors = {}
        defaults = self.draft["plant"]["site"] or {
            "name": "PVPROG",
            "latitude": self.hass.config.latitude,
            "longitude": self.hass.config.longitude,
            "elevation_m": self.hass.config.elevation,
            "albedo": 0.2,
        }
        if user_input is not None:
            try:
                if not user_input["name"].strip():
                    raise ValueError("empty name")
                site = Site.model_validate({**user_input, "timezone": "Europe/Vienna"})
                previous = self.draft["plant"]["site"]
                if any(previous.get(k) != v for k, v in site.model_dump().items() if k != "name"):
                    self.invalidate_radiation_calibration()
                self.draft["plant"]["site"] = site.model_dump(mode="json")
                return await self.async_step_menu()
            except ValueError:
                errors["base"] = "invalid_site"
                defaults = user_input
        return self.async_show_form(
            step_id="site",
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("name", default=defaults["name"]): selector.TextSelector(),
                    schema.Required("latitude", default=defaults["latitude"]): number(
                        -90, 90, "any"
                    ),
                    schema.Required("longitude", default=defaults["longitude"]): number(
                        -180, 180, "any"
                    ),
                    schema.Required("elevation_m", default=defaults["elevation_m"]): number(
                        -500, 9000
                    ),
                    schema.Required("albedo", default=defaults["albedo"]): number(0, 1, 0.01),
                }
            ),
        )

    async def async_step_menu(self, user_input=None, errors=None):
        if user_input is not None:
            if user_input.get("action") not in (
                "site",
                "inverters",
                "arrays",
                "settings",
                "recording",
                "calibration",
                "radiation_calibration",
                "diagnostics",
                "finish",
            ):
                return await self.async_step_menu(errors={"base": "invalid_settings"})
            return await getattr(self, "async_step_" + user_input["action"])()
        plant = self.draft["plant"]
        return self.async_show_form(
            step_id="menu",
            errors=errors or {},
            description_placeholders={
                "name": plant["site"]["name"],
                "inverters": str(len(plant["inverters"])),
                "arrays": str(len(plant["arrays"])),
            },
            data_schema=schema.Schema(
                {
                    schema.Required("action", default="inverters"): choice(
                        [
                            "site",
                            "inverters",
                            "arrays",
                            "settings",
                            "recording",
                            "calibration",
                            "radiation_calibration",
                            "diagnostics",
                            "finish",
                        ],
                        "menu_action",
                    )
                }
            ),
        )

    async def manage(self, group, step, user_input):
        members = self.draft["plant"][group]
        if not members:
            self.editing = None
            return await getattr(self, "async_step_" + step)()
        errors = {}
        if user_input is not None:
            action, selected = user_input["action"], user_input.get("selected")
            if action == "back":
                return await self.async_step_menu()
            if action == "add":
                self.editing = None
                return await getattr(self, "async_step_" + step)()
            if selected not in {member["id"] for member in members}:
                errors["base"] = "choose_item"
            elif action == "remove":
                if group == "inverters" and any(
                    array["inverter_id"] == selected for array in self.draft["plant"]["arrays"]
                ):
                    errors["base"] = "inverter_in_use"
                else:
                    self.draft["plant"][group] = [m for m in members if m["id"] != selected]
                    self.draft["labels"][group].pop(selected, None)
                    self.invalidate_radiation_calibration()
                    if group == "arrays":
                        for profile in (
                            self.draft["plant"]
                            .get("radiation_calibration", {})
                            .get("profiles", {})
                            .values()
                        ):
                            profile["release_minutes"].pop(selected, None)
                    return await self.async_step_menu()
            elif action == "edit":
                self.editing = selected
                return await getattr(self, "async_step_" + step)()
            else:
                errors["base"] = "invalid_settings"
        options = [
            {"value": m["id"], "label": self.draft["labels"][group].get(m["id"], m["id"])}
            for m in members
        ]
        return self.async_show_form(
            step_id=group,
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("action", default="add"): choice(
                        ["add", "edit", "remove", "back"], "manage_action"
                    ),
                    schema.Optional("selected"): choice(options),
                }
            ),
        )

    async def async_step_inverters(self, user_input=None):
        return await self.manage("inverters", "inverter", user_input)

    async def async_step_arrays(self, user_input=None):
        if not self.draft["plant"]["inverters"]:
            return await self.async_step_menu(errors={"base": "add_inverter_first"})
        return await self.manage("arrays", "array", user_input)

    def existing(self, group):
        return next((m for m in self.draft["plant"][group] if m["id"] == self.editing), {})

    def store_member(self, group, member, name):
        members = self.draft["plant"][group]
        old = next((m for m in members if m["id"] == member["id"]), None)
        if old != member:
            self.invalidate_radiation_calibration()
        self.draft["plant"][group] = [m for m in members if m["id"] != member["id"]] + [member]
        self.draft["labels"][group][member["id"]] = name.strip()

    async def async_step_inverter(self, user_input=None):
        existing, errors = self.existing("inverters"), {}
        defaults = {
            "name": self.draft["labels"]["inverters"].get(self.editing, "WR"),
            "ac_power_w": existing.get("ac_power_w", 8000),
            "efficiency_percent": existing.get("efficiency", 0.96) * 100,
            "startup_dc_w": existing.get("startup_dc_w", 0),
        }
        if existing.get("ac_limit_w") is not None:
            defaults["ac_limit_w"] = existing["ac_limit_w"]
        if user_input is not None:
            try:
                if not user_input["name"].strip():
                    raise ValueError("empty name")
                inverter = Inverter.model_validate(
                    {
                        "id": self.editing or "wr_" + uuid4().hex[:12],
                        "ac_power_w": user_input["ac_power_w"],
                        "efficiency": user_input["efficiency_percent"] / 100,
                        "startup_dc_w": user_input["startup_dc_w"],
                        "ac_limit_w": user_input.get("ac_limit_w"),
                    }
                )
                self.store_member("inverters", inverter.model_dump(mode="json"), user_input["name"])
                return await self.async_step_menu()
            except (ValueError, TypeError):
                errors["base"] = "invalid_inverter"
                defaults = user_input
        limit = (
            schema.Optional("ac_limit_w", default=defaults["ac_limit_w"])
            if "ac_limit_w" in defaults
            else schema.Optional("ac_limit_w")
        )
        return self.async_show_form(
            step_id="inverter",
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("name", default=defaults["name"]): selector.TextSelector(),
                    schema.Required("ac_power_w", default=defaults["ac_power_w"]): number(
                        1, 1e9, 1
                    ),
                    schema.Required(
                        "efficiency_percent", default=defaults["efficiency_percent"]
                    ): number(1, 100, 0.1),
                    schema.Required("startup_dc_w", default=defaults["startup_dc_w"]): number(
                        0, 1e9, 1
                    ),
                    limit: number(0, 1e9, 1),
                }
            ),
        )

    async def async_step_array(self, user_input=None):
        existing, errors = self.existing("arrays"), {}
        site = self.draft["plant"]["site"]
        defaults = {
            "name": self.draft["labels"]["arrays"].get(self.editing, "PV"),
            "inverter_id": existing.get("inverter_id", self.draft["plant"]["inverters"][0]["id"]),
            "peak_power_kwp": existing.get("peak_power_kwp", 5),
            "tilt_deg": existing.get("tilt_deg", 30),
            "azimuth_deg": existing.get("azimuth_deg", 180),
            "height_above_ground_m": existing.get("height_above_ground_m", 8),
            "loss_percent": existing.get("loss_fraction", 0.08) * 100,
            "temperature_coefficient_percent_per_k": existing.get(
                "temperature_coefficient_per_k", -0.0035
            )
            * 100,
            "temperature_u0": existing.get("temperature_u0", 25),
            "temperature_u1": existing.get("temperature_u1", 6.84),
            "own_location": existing.get("latitude") is not None,
            "latitude": existing.get("latitude")
            if existing.get("latitude") is not None
            else site["latitude"],
            "longitude": existing.get("longitude")
            if existing.get("longitude") is not None
            else site["longitude"],
        }
        if user_input is not None:
            try:
                if not user_input["name"].strip():
                    raise ValueError("empty name")
                array = Array.model_validate(
                    {
                        "id": self.editing or "roof_" + uuid4().hex[:12],
                        **{
                            key: user_input[key]
                            for key in (
                                "inverter_id",
                                "peak_power_kwp",
                                "tilt_deg",
                                "azimuth_deg",
                                "height_above_ground_m",
                                "temperature_u0",
                                "temperature_u1",
                            )
                        },
                        "latitude": user_input["latitude"] if user_input["own_location"] else None,
                        "longitude": user_input["longitude"]
                        if user_input["own_location"]
                        else None,
                        "loss_fraction": user_input["loss_percent"] / 100,
                        "temperature_coefficient_per_k": user_input[
                            "temperature_coefficient_percent_per_k"
                        ]
                        / 100,
                        "manual_horizon": existing.get("manual_horizon", ()),
                    }
                )
                if array.inverter_id not in {i["id"] for i in self.draft["plant"]["inverters"]}:
                    raise ValueError("unknown inverter")
                self.store_member("arrays", array.model_dump(mode="json"), user_input["name"])
                return await self.async_step_menu()
            except (ValueError, TypeError):
                errors["base"] = "invalid_array"
                defaults = user_input
        inverters = [
            {"value": i["id"], "label": self.draft["labels"]["inverters"].get(i["id"], i["id"])}
            for i in self.draft["plant"]["inverters"]
        ]
        fields = {
            "name": selector.TextSelector(),
            "inverter_id": choice(inverters),
            "peak_power_kwp": number(0.001, 1e6, 0.001),
            "tilt_deg": number(0, 90),
            "azimuth_deg": number(0, 359.999, 0.1),
            "height_above_ground_m": number(0, 500),
            "loss_percent": number(0, 99.9, 0.1),
            "temperature_coefficient_percent_per_k": number(-2, 0, 0.01),
            "temperature_u0": number(0.1, 1000),
            "temperature_u1": number(0, 1000, 0.01),
            "own_location": selector.BooleanSelector(),
            "latitude": number(-90, 90, "any"),
            "longitude": number(-180, 180, "any"),
        }
        return self.async_show_form(
            step_id="array",
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required(key, default=defaults[key]): field
                    for key, field in fields.items()
                }
            ),
        )

    async def async_step_settings(self, user_input=None):
        errors = {}
        horizon = self.draft["plant"]["horizon"]
        defaults = {
            "refresh_minutes": self.draft["refresh_minutes"],
            "forecast_days": self.draft["plant"].get("forecast_days", 7),
            "weather_mode": self.draft["plant"].get("weather_mode", "geosphere"),
            "compare_weather_models": self.draft["plant"].get("compare_weather_models", True),
            "cache_days": horizon["cache_days"],
            **horizon["voibos"],
        }
        if user_input is not None:
            try:
                values = {
                    key: int(user_input[key])
                    for key in ("refresh_minutes", "forecast_days", "cache_days", "retry_hours")
                }
                if any(values[key] != user_input[key] for key in values):
                    raise ValueError("not an integer")
                if not 5 <= values["refresh_minutes"] <= 15:
                    raise ValueError("invalid interval")
                if not 1 <= values["forecast_days"] <= 7:
                    raise ValueError("invalid forecast range")
                weather_mode = user_input.get("weather_mode", defaults["weather_mode"])
                if weather_mode not in ("geosphere", "icon_d2_hybrid"):
                    raise ValueError("invalid weather model")
                from ._engine.config import HorizonSettings

                checked = HorizonSettings(
                    source="voibos",
                    cache_days=values["cache_days"],
                    voibos={"profile": user_input["profile"], "retry_hours": values["retry_hours"]},
                )
                if checked.voibos.profile != horizon.get("voibos", {}).get("profile", "combined"):
                    self.invalidate_radiation_calibration()
                self.draft["plant"]["horizon"] = checked.model_dump(mode="json")
                self.draft["refresh_minutes"] = values["refresh_minutes"]
                self.draft["plant"]["forecast_days"] = values["forecast_days"]
                self.draft["plant"]["weather_mode"] = weather_mode
                self.draft["plant"]["compare_weather_models"] = bool(
                    user_input.get("compare_weather_models", defaults["compare_weather_models"])
                )
                return await self.async_step_menu()
            except (ValueError, TypeError):
                errors["base"] = "invalid_settings"
                defaults = {**defaults, **user_input}
        return self.async_show_form(
            step_id="settings",
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("forecast_days", default=defaults["forecast_days"]): number(
                        1, 7, 1
                    ),
                    schema.Required("weather_mode", default=defaults["weather_mode"]): choice(
                        ["geosphere", "icon_d2_hybrid"], "weather_mode"
                    ),
                    schema.Required(
                        "compare_weather_models", default=defaults["compare_weather_models"]
                    ): selector.BooleanSelector(),
                    schema.Required("refresh_minutes", default=defaults["refresh_minutes"]): number(
                        5, 15, 1
                    ),
                    schema.Required("cache_days", default=defaults["cache_days"]): number(
                        1, 3650, 1
                    ),
                    schema.Required("retry_hours", default=defaults["retry_hours"]): number(
                        1, 168, 1
                    ),
                    schema.Required("profile", default=defaults["profile"]): choice(
                        ["combined", "terrain", "surface"], "horizon_profile"
                    ),
                }
            ),
        )

    async def async_step_diagnostics(self, user_input=None):
        enabled = self.draft.get("diagnostics", {}).get("enabled", False)
        if user_input is not None:
            self.draft["diagnostics"] = {"enabled": bool(user_input["diagnostics_enabled"])}
            return await self.async_step_menu()
        return self.async_show_form(
            step_id="diagnostics",
            data_schema=schema.Schema(
                {
                    schema.Required(
                        "diagnostics_enabled", default=enabled
                    ): selector.BooleanSelector(),
                }
            ),
        )

    async def async_step_radiation_calibration(self, user_input=None):
        if not self.draft["plant"]["arrays"]:
            return await self.async_step_menu(errors={"base": "incomplete_plant"})
        current = self.radiation_settings()
        errors = {}
        if user_input is not None:
            if user_input.get("radiation_model") not in (MODEL, ICON_MODEL):
                errors["base"] = "invalid_calibration"
            else:
                self.radiation_model = user_input["radiation_model"]
                self.draft["plant"]["radiation_calibration"] = current.model_copy(
                    update={"enabled": bool(user_input["radiation_enabled"])}
                ).model_dump(mode="json")
                return await self.async_step_radiation_parameters()
        return self.async_show_form(
            step_id="radiation_calibration",
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required(
                        "radiation_enabled", default=current.enabled
                    ): selector.BooleanSelector(),
                    schema.Required("radiation_model", default=self.radiation_model): choice(
                        [MODEL, ICON_MODEL], "radiation_model"
                    ),
                }
            ),
        )

    async def async_step_radiation_parameters(self, user_input=None):
        current = self.radiation_settings()
        profile = current.profiles.get(self.radiation_model, RadiationProfile())
        defaults = profile.model_dump(mode="json")
        errors = {}
        if user_input is not None:
            try:
                checked = RadiationProfile.model_validate({**defaults, **user_input})
                stored = current.model_dump(mode="json")
                stored["profiles"][self.radiation_model] = checked.model_dump(mode="json")
                self.draft["plant"]["radiation_calibration"] = stored
                return await self.async_step_radiation_arrays()
            except ValueError:
                errors["base"] = "invalid_calibration"
                defaults.update(user_input)
        return self.async_show_form(
            step_id="radiation_parameters",
            description_placeholders={"model": self.radiation_model_name},
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("beam_gain", default=defaults["beam_gain"]): number(
                        0.6, 1.5, "any"
                    ),
                    schema.Required(
                        "diffuse_gain_diffuse_rich", default=defaults["diffuse_gain_diffuse_rich"]
                    ): number(0.3, 1.3, "any"),
                }
            ),
        )

    async def async_step_radiation_arrays(self, user_input=None):
        errors = {}
        if user_input is not None:
            if user_input.get("action") == "back":
                return await self.async_step_menu()
            selected = user_input.get("selected")
            if selected in {a["id"] for a in self.draft["plant"]["arrays"]}:
                self.calibration_array = selected
                return await self.async_step_radiation_delay()
            errors["base"] = "choose_item"
        return self.async_show_form(
            step_id="radiation_arrays",
            description_placeholders={"model": self.radiation_model_name},
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("action", default="edit"): choice(
                        ["edit", "back"], "manage_action"
                    ),
                    schema.Optional("selected"): choice(
                        [
                            {
                                "value": a["id"],
                                "label": self.draft["labels"]["arrays"].get(a["id"], a["id"]),
                            }
                            for a in self.draft["plant"]["arrays"]
                        ]
                    ),
                }
            ),
        )

    async def async_step_radiation_delay(self, user_input=None):
        current = self.radiation_settings().model_dump(mode="json")
        profile = current["profiles"][self.radiation_model]
        value = profile["release_minutes"].get(self.calibration_array, 0)
        errors = {}
        if user_input is not None:
            try:
                checked = RadiationProfile.model_validate(
                    {
                        **profile,
                        "release_minutes": {
                            **profile["release_minutes"],
                            self.calibration_array: user_input["release_minutes"],
                        },
                    }
                )
                current["profiles"][self.radiation_model] = checked.model_dump(mode="json")
                self.draft["plant"]["radiation_calibration"] = current
                return await self.async_step_radiation_arrays()
            except ValueError:
                errors["base"] = "invalid_calibration"
                value = user_input["release_minutes"]
        return self.async_show_form(
            step_id="radiation_delay",
            description_placeholders={
                "model": self.radiation_model_name,
                "array": self.draft["labels"]["arrays"].get(
                    self.calibration_array, self.calibration_array
                ),
            },
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required("release_minutes", default=value): number(0, 60, "any"),
                }
            ),
        )

    async def async_step_calibration(self, user_input=None):
        current = CalibrationSettings.model_validate(self.draft.get("calibration", {}))
        defaults = {
            "enabled": current.enabled,
            "window_days": current.window_days,
            "min_days": current.min_days,
            "restart_learning": False,
        }
        errors = {}
        if user_input is not None:
            try:
                days = {key: int(user_input[key]) for key in ("window_days", "min_days")}
                if any(days[key] != user_input[key] for key in days):
                    raise ValueError("Whole days required")
                checked = CalibrationSettings(
                    enabled=user_input["enabled"],
                    **days,
                    since=datetime.now(timezone.utc)
                    if user_input.get("restart_learning")
                    else current.since,
                )
                self.draft["calibration"] = checked.model_dump(mode="json")
                return await self.async_step_menu()
            except (ValueError, KeyError, TypeError):
                errors["base"] = "invalid_calibration"
                defaults = {**defaults, **user_input}
        fields = {
            "enabled": selector.BooleanSelector(),
            "window_days": number(7, 90, 1),
            "min_days": number(3, 30, 1),
            "restart_learning": selector.BooleanSelector(),
        }
        return self.async_show_form(
            step_id="calibration",
            errors=errors,
            data_schema=schema.Schema(
                {
                    schema.Required(key, default=defaults[key]): field
                    for key, field in fields.items()
                }
            ),
        )

    async def async_step_finish(self, user_input=None):
        try:
            plant = Config.model_validate(self.draft["plant"])
        except ValueError:
            return await self.async_step_menu(errors={"base": "incomplete_plant"})
        directory = Path(self.hass.config.path(".storage", DOMAIN, self.draft["plant_id"]))
        try:
            await self.hass.async_add_executor_job(
                check_horizon,
                plant.model_dump(mode="json"),
                directory,
                self.retry_horizon,
            )
        except (OSError, ValueError):
            self.retry_horizon = True
            return await self.async_step_menu(errors={"base": "cannot_fetch_horizon"})
        self.draft["plant"] = plant.model_dump(mode="json")
        return await self.save_draft()

    async def async_step_recording(self, user_input=None):
        archive = self.draft.get("archive", {"enabled": True, "retention_days": 90})
        selected = self.draft.get("actual_sensors", {})
        comparison = ComparisonSettings.model_validate(self.draft.get("comparison", {}))
        defaults = {
            "archive_enabled": archive["enabled"],
            "retention_days": archive["retention_days"],
            "power_sensor": selected.get("power"),
            "energy_sensor": selected.get("energy"),
            **comparison.model_dump(mode="json"),
        }
        errors = {}
        if user_input is not None:
            try:
                days = int(user_input["retention_days"])
                if days != user_input["retention_days"] or not 1 <= days <= 365:
                    raise ValueError("Invalid retention")
                chosen = {
                    kind: user_input.get(kind + "_sensor") or None for kind in ("power", "energy")
                }
                for kind, entity_id in chosen.items():
                    validate_actual_sensor(self.hass, entity_id, kind)
                gap = user_input.get("counter_gap_max_minutes", comparison.counter_gap_max_minutes)
                if int(gap) != gap:
                    raise ValueError("Whole gap minutes required")
                checked = ComparisonSettings(
                    counter_gap_max_minutes=int(gap),
                    min_counter_observed_coverage_percent=user_input.get(
                        "min_counter_observed_coverage_percent",
                        comparison.min_counter_observed_coverage_percent,
                    ),
                )
                self.draft["archive"] = {
                    "enabled": bool(user_input["archive_enabled"]),
                    "retention_days": days,
                }
                self.draft["actual_sensors"] = chosen
                self.draft["comparison"] = checked.model_dump(mode="json")
                return await self.async_step_menu()
            except (ValueError, TypeError, KeyError):
                errors["base"] = "invalid_recording"
                defaults = {**defaults, **user_input}
        fields = {
            schema.Required(
                "archive_enabled", default=defaults["archive_enabled"]
            ): selector.BooleanSelector(),
            schema.Required("retention_days", default=defaults["retention_days"]): number(
                1, 365, 1
            ),
            schema.Required(
                "counter_gap_max_minutes", default=defaults["counter_gap_max_minutes"]
            ): number(5, 180, 1),
            schema.Required(
                "min_counter_observed_coverage_percent",
                default=defaults["min_counter_observed_coverage_percent"],
            ): number(0, 100, 0.1),
        }
        for kind in ("power", "energy"):
            key = kind + "_sensor"
            # Suggested values permit clearing an existing optional selection.
            marker = (
                schema.Optional(key, description={"suggested_value": defaults[key]})
                if defaults.get(key)
                else schema.Optional(key)
            )
            fields[marker] = selector.EntitySelector(
                selector.EntitySelectorConfig(
                    filter=selector.EntityFilterSelectorConfig(
                        domain="sensor", device_class=kind, unit_of_measurement=list(UNITS[kind])
                    ),
                    exclude_entities=own_entities(self.hass),
                    multiple=False,
                )
            )
        return self.async_show_form(
            step_id="recording", errors=errors, data_schema=schema.Schema(fields)
        )


class PVProgConfigFlow(PlantFlow, config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self.async_step_site(user_input)

    async def save_draft(self):
        await self.async_set_unique_id(self.draft["plant_id"])
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=self.draft["plant"]["site"]["name"], data=self.draft)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PVProgOptionsFlow()


class PVProgOptionsFlow(PlantFlow, config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if self.draft is None:
            self.draft = deepcopy(dict(self.config_entry.options or self.config_entry.data))
        return await self.async_step_menu(user_input)

    async def save_draft(self):
        return self.async_create_entry(title="", data=self.draft)
