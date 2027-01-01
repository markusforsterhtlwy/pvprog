"""Remove entities/devices belonging to roof faces removed through the options dialog."""

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN


def cleanup_removed_scopes(hass, entry, coordinator):
    valid = {("plant", "plant")}
    valid.update(("arrays", a.id) for a in coordinator.plant.arrays)
    valid.update(("inverters", i.id) for i in coordinator.plant.inverters)
    entities = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(entities, entry.entry_id):
        parts = entity.unique_id.split(":")
        if len(parts) == 4 and parts[0] == entry.entry_id:
            obsolete_day = parts[3].startswith("energy_day_") and parts[3] not in {
                f"energy_day_{day}_kwh" for day in range(2, coordinator.plant.forecast_days)
            }
            obsolete_model = (
                parts[3].startswith("model_")
                and coordinator.plant.weather_mode != "icon_d2_hybrid"
            )
            if (parts[1], parts[2]) not in valid or obsolete_day or obsolete_model:
                entities.async_remove(entity.entity_id)
    devices = dr.async_get(hass)
    valid_ids = {coordinator.entry_id} | {
        f"{coordinator.entry_id}:{group}:{scope_id}"
        for group, scope_id in valid
        if group != "plant"
    }
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        ours = {identifier for domain, identifier in device.identifiers if domain == DOMAIN}
        if ours and not ours.intersection(valid_ids) and device.config_entries == {entry.entry_id}:
            devices.async_remove_device(device.id)
