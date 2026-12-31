"""Capture selected HA sensors on the event loop, preserving gaps and counter resets."""

import math
from datetime import datetime, timezone

from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

UNITS = {"power": {"W": 1, "kW": 1000, "MW": 1e6}, "energy": {"Wh": 0.001, "kWh": 1, "MWh": 1000}}
TARGET_UNITS = {"power": "W", "energy": "kWh"}


def own_entities(hass):
    return [
        entry.entity_id
        for entry in er.async_get(hass).entities.values()
        if entry.platform == DOMAIN
    ]


def validate_actual_sensor(hass, entity_id, kind):
    if not entity_id:
        return
    if not isinstance(entity_id, str) or not entity_id.startswith("sensor."):
        raise ValueError("A sensor entity is required")
    state = hass.states.get(entity_id)
    if entity_id in own_entities(hass) or state is None:
        raise ValueError("A measured sensor outside PVPROG is required")
    if (
        state.attributes.get("device_class") != kind
        or state.attributes.get("unit_of_measurement") not in UNITS[kind]
    ):
        raise ValueError("Unsupported sensor class or unit")
    if kind == "energy" and state.attributes.get("state_class") not in (
        "total",
        "total_increasing",
    ):
        raise ValueError("An accumulated energy counter is required")


def capture_actuals(hass, selected, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Observations require a timezone")
    now = now.astimezone(timezone.utc)
    rows = []
    for kind in ("power", "energy"):
        entity_id = selected.get(kind)
        if not entity_id:
            continue
        state = hass.states.get(entity_id)
        row = {
            "recorded_at": now.isoformat(timespec="microseconds"),
            "kind": kind,
            "entity_id": entity_id,
            "value": None,
            "unit": TARGET_UNITS[kind],
            "status": "missing",
        }
        if state is not None:
            attributes = state.attributes
            row.update(
                raw_state=state.state,
                source_unit=attributes.get("unit_of_measurement"),
                device_class=attributes.get("device_class"),
                state_class=attributes.get("state_class"),
                last_reset=attributes.get("last_reset"),
                last_updated=state.last_updated.isoformat(),
                last_reported=getattr(state, "last_reported", state.last_updated).isoformat(),
            )
            if row["last_reset"] is not None:
                row["last_reset"] = str(row["last_reset"])
            row["status"] = state.state if state.state in ("unknown", "unavailable") else "invalid"
            try:
                value = float(state.state)
                factor = UNITS[kind][row["source_unit"]]
                counter_ok = kind != "energy" or row["state_class"] in ("total", "total_increasing")
                if (
                    math.isfinite(value)
                    and math.isfinite(value * factor)
                    and row["device_class"] == kind
                    and counter_ok
                ):
                    row.update(value=value * factor, status="ok")
            except (TypeError, ValueError, KeyError):
                pass
        rows.append(row)
    return rows
