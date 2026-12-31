"""Shared device identities and time-based availability of forecast snapshots."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VERSION


def snapshot_current(data, now=None):
    if not data:
        return False
    now = now or datetime.now(timezone.utc)
    try:
        fetched = datetime.fromisoformat(data["weather"]["fetched_at"])
        start = datetime.fromisoformat(data["forecast_start"])
        end = datetime.fromisoformat(data["forecast_end"])
        if any(value.tzinfo is None for value in (fetched, start, end)):
            return False
        age = (now - fetched).total_seconds()
        zone = ZoneInfo(data["timezone"])
        return (
            -60 <= age <= 1800
            and start <= now < end
            and start.astimezone(zone).date() == now.astimezone(zone).date()
        )
    except (KeyError, ValueError, TypeError):
        return False


def scopes(coordinator):
    yield "plant", "plant", coordinator.plant.site.name
    for group, members in (
        ("arrays", coordinator.plant.arrays),
        ("inverters", coordinator.plant.inverters),
    ):
        for member in members:
            yield group, member.id, coordinator.labels.get(group, {}).get(member.id, member.id)


class PVProgEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, group, scope_id, name):
        super().__init__(coordinator)
        self.group, self.scope_id = group, scope_id
        identifier = (
            coordinator.entry_id
            if group == "plant"
            else f"{coordinator.entry_id}:{group}:{scope_id}"
        )
        info = {
            "identifiers": {(DOMAIN, identifier)},
            "name": name,
            "manufacturer": "PVPROG",
            "model": "Solar forecast Austria",
            "entry_type": DeviceEntryType.SERVICE,
            "sw_version": VERSION,
        }
        if group != "plant":
            info["via_device"] = (DOMAIN, coordinator.entry_id)
        self._attr_device_info = DeviceInfo(**info)

    @property
    def available(self):
        return self.coordinator.last_update_success and snapshot_current(self.coordinator.data)
