"""Native forecast sensors; forecast energies are never cumulative production meters."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower

from .entity import PVProgEntity, scopes

DESCRIPTIONS = (
    SensorEntityDescription(
        key="forecast_power_w",
        translation_key="forecast_power_w",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    *(
        SensorEntityDescription(
            key=key,
            translation_key=key,
            device_class=SensorDeviceClass.ENERGY,
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
        for key in (
            "energy_today_kwh",
            "energy_next_hour_kwh",
            "energy_remaining_today_kwh",
            "energy_tomorrow_kwh",
            "energy_next_24h_kwh",
            "energy_next_48h_kwh",
            "energy_forecast_kwh",
        )
    ),
    SensorEntityDescription(
        key="peak_power_w",
        translation_key="peak_power_w",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    SensorEntityDescription(
        key="peak_interval_start",
        translation_key="peak_interval_start",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(
        key="forecast_series",
        translation_key="forecast_series",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)
DAY_DESCRIPTIONS = tuple(
    SensorEntityDescription(
        key=f"energy_day_{offset}_kwh",
        translation_key=f"energy_day_{offset}_kwh",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    )
    for offset in range(2, 7)
)
DIAGNOSTICS = (
    SensorEntityDescription(
        key="calibration_factor",
        translation_key="calibration_factor",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="calibration_training_days",
        translation_key="calibration_training_days",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="calibration_status",
        translation_key="calibration_status",
        device_class=SensorDeviceClass.ENUM,
        options=["active", "learning", "disabled", "archive_disabled", "archive_error"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="generated_at",
        translation_key="generated_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=["ok", "degraded"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)
COMPARISON_DESCRIPTIONS = (
    *(
        SensorEntityDescription(
            key=key,
            translation_key=key,
            device_class=SensorDeviceClass.ENERGY,
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
        for key in (
            "comparison_forecast_yesterday_kwh",
            "comparison_actual_yesterday_kwh",
            "comparison_error_yesterday_kwh",
        )
    ),
    *(
        SensorEntityDescription(key=key, translation_key=key, native_unit_of_measurement="%")
        for key in ("comparison_error_yesterday_percent", "comparison_coverage_yesterday_percent")
    ),
    SensorEntityDescription(
        key="comparison_status",
        translation_key="comparison_status",
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=[
            "ok",
            "no_forecast",
            "no_actuals",
            "incomplete_actuals",
            "insufficient_counter_coverage",
            "ambiguous_actuals",
            "invalid_forecast",
            "archive_disabled",
            "archive_error",
            "pending",
        ],
    ),
    SensorEntityDescription(
        key="comparison_history",
        translation_key="comparison_history",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)
DIAGNOSTIC_MODE_DESCRIPTIONS = (
    SensorEntityDescription(
        key="diagnostic_status",
        translation_key="diagnostic_status",
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=[
            "disabled",
            "archive_disabled",
            "no_power_sensor",
            "waiting",
            "partial",
            "ready",
            "archive_error",
        ],
    ),
    *(
        SensorEntityDescription(
            key=f"diagnostic_{regime}_error_w",
            translation_key=f"diagnostic_{regime}_error_w",
            device_class=SensorDeviceClass.POWER,
            native_unit_of_measurement=UnitOfPower.WATT,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        for regime in ("visible", "hidden", "transition", "mixed")
    ),
)
MODEL_DESCRIPTIONS = (
    SensorEntityDescription(
        key="model_comparison_status",
        translation_key="model_comparison_status",
        device_class=SensorDeviceClass.ENUM,
        options=["active", "disabled", "waiting", "fallback"],
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    *(
        SensorEntityDescription(
            key=key,
            translation_key=key,
            device_class=SensorDeviceClass.ENERGY,
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
        for key in (
            "model_hybrid_today_kwh",
            "model_geosphere_today_kwh",
            "model_difference_today_kwh",
        )
    ),
    SensorEntityDescription(
        key="model_comparison_series",
        translation_key="model_comparison_series",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)
MODEL_DAILY_DESCRIPTIONS = tuple(
    SensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    )
    for key in (
        "model_hybrid_error_yesterday_kwh",
        "model_geosphere_error_yesterday_kwh",
        "model_improvement_yesterday_kwh",
    )
)
WEATHER_DESCRIPTIONS = (
    *(
        SensorEntityDescription(
            key=f"weather_{field}",
            translation_key=f"weather_{field}",
            native_unit_of_measurement="W/m²",
        )
        for field in ("ghi", "dni", "dhi")
    ),
    SensorEntityDescription(
        key="weather_cloud_cover",
        translation_key="weather_cloud_cover",
        native_unit_of_measurement="%",
    ),
    SensorEntityDescription(key="weather_condition", translation_key="weather_condition"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    entities = []
    for group, scope_id, name in scopes(coordinator):
        days = DAY_DESCRIPTIONS[: max(0, coordinator.plant.forecast_days - 2)]
        descriptions = (
            (*DESCRIPTIONS, *days, *DIAGNOSTICS) if group == "plant" else (*DESCRIPTIONS, *days)
        )
        entities.extend(
            PVProgSensor(coordinator, group, scope_id, name, description)
            for description in descriptions
        )
    entities.extend(
        PVProgComparisonSensor(coordinator, description) for description in COMPARISON_DESCRIPTIONS
    )
    entities.extend(
        PVProgDiagnosticSensor(coordinator, description)
        for description in DIAGNOSTIC_MODE_DESCRIPTIONS
    )
    entities.extend(
        PVProgWeatherSensor(coordinator, description) for description in WEATHER_DESCRIPTIONS
    )
    if coordinator.plant.weather_mode == "icon_d2_hybrid":
        entities.extend(
            PVProgModelSensor(coordinator, description) for description in MODEL_DESCRIPTIONS
        )
        entities.extend(
            PVProgComparisonSensor(coordinator, description)
            for description in MODEL_DAILY_DESCRIPTIONS
        )
    async_add_entities(entities)


class PVProgSensor(PVProgEntity, SensorEntity):
    def __init__(self, coordinator, group, scope_id, name, description):
        super().__init__(coordinator, group, scope_id, name)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry_id}:{group}:{scope_id}:{description.key}"
        # No state_class: predicted energy is neither a meter nor measured production.
        self._attr_state_class = None

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data:
            return None
        key = self.entity_description.key
        if key.startswith("calibration_"):
            return data.get("calibration", {}).get(
                {
                    "calibration_factor": "factor",
                    "calibration_training_days": "training_days",
                    "calibration_status": "status",
                }[key]
            )
        if key == "status":
            degraded = (
                data["horizon"].get("stale")
                or data.get("archive", {}).get("status") == "error"
                or self.coordinator.actuals_archive_error
                or self.coordinator.comparison_error
                or data.get("calibration", {}).get("status") == "archive_error"
                or self.coordinator.diagnostic_error
                or data.get("weather", {}).get("icon_status") == "fallback"
            )
            return "degraded" if degraded else "ok"
        if key == "generated_at":
            return datetime.fromisoformat(data["generated_at"])
        if key == "forecast_series":
            return len(data["intervals"])
        summary = (
            data["summary"] if self.group == "plant" else data["scopes"][self.group][self.scope_id]
        )
        value = summary.get(key)
        if self.entity_description.device_class == SensorDeviceClass.TIMESTAMP:
            return datetime.fromisoformat(value) if value is not None else None
        return value

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if not data:
            return None
        attributes = {
            "forecast_start": data["forecast_start"],
            "forecast_end": data["forecast_end"],
            "generated_at": data["generated_at"],
            "forecast_days": data.get("forecast_days", self.coordinator.plant.forecast_days),
            "weather_model": data["weather"].get("model"),
            "attribution": "Voibos / geoland.at; Open-Meteo / DWD / GeoSphere / ECMWF",
            "calibration_factor": data.get("calibration", {}).get("factor", 1),
            "calibration_status": data.get("calibration", {}).get("status"),
        }
        key = self.entity_description.key
        if key.startswith("calibration_"):
            details = data.get("calibration", {})
            attributes.update({key: value for key, value in details.items() if key != "training"})
            attributes["training"] = details.get("training", [])[-14:]
        if key.startswith("energy_day_"):
            offset = int(key.split("_")[2])
            day = (
                datetime.fromisoformat(data["forecast_start"])
                .astimezone(ZoneInfo(data["timezone"]))
                .replace(hour=0, minute=0, second=0, microsecond=0)
            )
            left = day + timedelta(days=offset)
            right = day + timedelta(days=offset + 1)
            attributes.update(
                date=left.date().isoformat(),
                period_start=left.isoformat(),
                period_end=right.isoformat(),
                complete=self.native_value is not None,
            )
        if self.entity_description.key == "status":
            attributes.update(
                warnings=data["warnings"],
                horizon_stale=data["horizon"].get("stale", False),
                forecast_archive=data.get("archive"),
                actuals_archive_error=self.coordinator.actuals_archive_error,
                actual_sensors=data.get("actual_sensors", {}),
                comparison_error=self.coordinator.comparison_error,
                diagnostic_error=self.coordinator.diagnostic_error,
            )
        if self.entity_description.key == "forecast_series":
            rows = []
            for row in data["intervals"]:
                values = row if self.group == "plant" else row[self.group][self.scope_id]
                rows.append(
                    {
                        "start": row["start"],
                        "end": row["end"],
                        "power_w": values.get("power_w", values.get("ac_power_w")),
                        "energy_kwh": values["energy_kwh"],
                    }
                )
            attributes["forecast"] = rows
        return attributes


class PVProgComparisonSensor(PVProgSensor):
    """Closed-day evaluation remains usable even during a current weather outage."""

    def __init__(self, coordinator, description):
        super().__init__(coordinator, "plant", "plant", coordinator.plant.site.name, description)

    @property
    def available(self):
        data = self.coordinator.comparison_data
        yesterday = (
            datetime.now(timezone.utc)
            .astimezone(ZoneInfo(self.coordinator.plant.site.timezone))
            .date()
            - timedelta(days=1)
        ).isoformat()
        return data is not None and data["yesterday"]["date"] == yesterday

    @property
    def native_value(self):
        data = self.coordinator.comparison_data
        if data is None:
            return None
        key = self.entity_description.key
        if key == "comparison_status":
            return data["yesterday"]["status"]
        if key == "comparison_history":
            return sum(day["status"] == "ok" for day in data["days"])
        if key.startswith("model_"):
            field = {
                "model_hybrid_error_yesterday_kwh": "hybrid_error_kwh",
                "model_geosphere_error_yesterday_kwh": "geosphere_error_kwh",
                "model_improvement_yesterday_kwh": "absolute_error_improvement_kwh",
            }[key]
            return data["yesterday"].get("model_comparison", {}).get(field)
        field = {
            "comparison_forecast_yesterday_kwh": "forecast_kwh",
            "comparison_actual_yesterday_kwh": "actual_kwh",
            "comparison_error_yesterday_kwh": "error_kwh",
            "comparison_error_yesterday_percent": "error_percent",
            "comparison_coverage_yesterday_percent": "coverage_percent",
        }[key]
        return data["yesterday"].get(field)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.comparison_data
        if data is None:
            return None
        result = dict(data["yesterday"])
        if self.coordinator.comparison_error:
            result["error"] = self.coordinator.comparison_error
        if self.entity_description.key == "comparison_history":
            result["days"] = data["days"]
        return result


class PVProgWeatherSensor(PVProgSensor):
    """Forecast weather inputs for the current UTC quarter, never measured weather."""

    def __init__(self, coordinator, description):
        super().__init__(coordinator, "plant", "plant", coordinator.plant.site.name, description)

    def _row(self):
        now = datetime.now(timezone.utc)
        for row in (self.coordinator.data or {}).get("weather_inputs", {}).get("intervals", []):
            if datetime.fromisoformat(row["start"]) <= now < datetime.fromisoformat(row["end"]):
                return row
        return {}

    @property
    def native_value(self):
        field = self.entity_description.key.removeprefix("weather_")
        return self._row().get("weather_condition" if field == "condition" else field)

    @property
    def extra_state_attributes(self):
        data = (self.coordinator.data or {}).get("weather_inputs", {})
        return {
            **self._row(),
            "generated_at": data.get("generated_at"),
            "fetched_at": data.get("fetched_at"),
            "kind": data.get("kind"),
            "cloud_time_basis": data.get("cloud_time_basis"),
            "weather_code_time_basis": data.get("weather_code_time_basis"),
            "native_cloud_resolution": data.get("native_cloud_resolution"),
        }


class PVProgModelSensor(PVProgSensor):
    """Paired uncalibrated AC forecasts; do not compare a corrected run to a raw one."""

    def __init__(self, coordinator, description):
        super().__init__(coordinator, "plant", "plant", coordinator.plant.site.name, description)

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        pair = data.get("model_comparison", {})
        key = self.entity_description.key
        if key == "model_comparison_status":
            if not self.coordinator.plant.compare_weather_models:
                return "disabled"
            if not pair:
                return "waiting"
            segments = data.get("weather", {}).get("radiation_segments", [])
            return (
                "active"
                if any(
                    segment["model"] == "dwd_icon_d2" and segment["end"] > data["forecast_start"]
                    for segment in segments
                )
                else "fallback"
            )
        if not pair:
            return None
        if key == "model_comparison_series":
            return len(pair["hybrid"]["intervals"])
        hybrid = pair["hybrid"]["summary"].get("energy_today_kwh")
        reference = pair["geosphere"]["summary"].get("energy_today_kwh")
        if key == "model_hybrid_today_kwh":
            return hybrid
        if key == "model_geosphere_today_kwh":
            return reference
        return (
            round(hybrid - reference, 6) if hybrid is not None and reference is not None else None
        )

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data or {}
        pair = data.get("model_comparison", {})
        attributes = {
            "basis": pair.get("basis"),
            "weather": data.get("weather"),
            "generated_at": data.get("generated_at"),
            "daily_comparison": (self.coordinator.comparison_data or {})
            .get("yesterday", {})
            .get("model_comparison", {"status": "not_recorded"}),
        }
        if self.entity_description.key == "model_comparison_series" and pair:
            attributes["forecast"] = [
                {
                    "start": hybrid["start"],
                    "end": hybrid["end"],
                    "hybrid_raw_power_w": hybrid["power_w"],
                    "geosphere_raw_power_w": reference["power_w"],
                }
                for hybrid, reference in zip(
                    pair["hybrid"]["intervals"], pair["geosphere"]["intervals"]
                )
            ]
        return attributes


class PVProgDiagnosticSensor(PVProgSensor):
    def __init__(self, coordinator, description):
        super().__init__(coordinator, "plant", "plant", coordinator.plant.site.name, description)

    @property
    def available(self):
        data = self.coordinator.diagnostic_data
        if data is None:
            return False
        if self.entity_description.key == "diagnostic_status":
            return True
        end = data.get("period_end")
        return (
            end is not None
            and 0
            <= (datetime.now(timezone.utc) - datetime.fromisoformat(end)).total_seconds()
            <= 3600
        )

    @property
    def native_value(self):
        data = self.coordinator.diagnostic_data
        if data is None:
            return None
        if self.entity_description.key == "diagnostic_status":
            return data["status"]
        regime = self.entity_description.key.split("_")[1]
        return data["groups"].get(regime, {}).get("mean_error_w")

    @property
    def extra_state_attributes(self):
        data = self.coordinator.diagnostic_data
        return {**data, "error": self.coordinator.diagnostic_error} if data else None
