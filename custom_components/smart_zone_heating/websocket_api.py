"""WebSocket API endpoints for Smart Zone Heating visual weekly schedule."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    SCHEDULE_SLOTS,
    VALID_WEEKLY_VALUES,
    WEEKDAYS,
    WEEKLY_SLOTS_PER_DAY,
)
from .models import slot_index_for_datetime

_DAY_SLOTS_VALIDATOR = vol.All(
    [vol.In(VALID_WEEKLY_VALUES)],
    vol.Length(min=WEEKLY_SLOTS_PER_DAY, max=WEEKLY_SLOTS_PER_DAY),
)

_WEEKLY_SCHEDULE_SCHEMA = vol.Schema(
    {vol.Required(day): _DAY_SLOTS_VALIDATOR for day in WEEKDAYS}
)

_WS_REGISTERED_KEY = f"{DOMAIN}_ws_registered"


def _serialize_entry_schedule(entry_id: str, coordinator: Any) -> dict[str, Any]:
    """Serialize weekly schedules, slot definitions, and zone metadata for one entry."""
    day_key, slot_idx = slot_index_for_datetime(dt_util.now())
    slots = [
        {
            "key": slot,
            "name": coordinator.get_slot_name(slot),
            "enabled": coordinator.is_slot_enabled(slot),
        }
        for slot in SCHEDULE_SLOTS
    ]
    zones = [
        {
            "zone_id": zone.zone_id,
            "name": zone.name,
            "zone_schedule_enabled": zone.zone_schedule_enabled,
            "hvac_mode_enabled": zone.hvac_mode_enabled,
            "preset_mode": zone.preset_mode,
            "target_temp": zone.target_temp,
            "current_temp": zone.current_temp,
            "slot_temps": {
                **{slot: zone.slot_temps[slot] for slot in SCHEDULE_SLOTS},
                "away": zone.temp_away,
            },
            "slots_enabled": {
                slot: zone.is_slot_enabled(slot) for slot in SCHEDULE_SLOTS
            },
            "has_custom_weekly": zone.weekly_schedule is not None,
            "weekly_schedule": coordinator.get_effective_weekly_schedule(zone),
        }
        for zone in coordinator.zones.values()
    ]
    return {
        "entry_id": entry_id,
        "system_name": coordinator.system_name,
        "schedule_enabled": coordinator.schedule_enabled,
        "global_away_mode": coordinator.global_away_mode,
        "current_weekday": day_key,
        "current_slot_index": slot_idx,
        "slots": slots,
        "zones": zones,
    }


def _get_coordinators(hass: HomeAssistant) -> dict[str, Any]:
    """Return active entry_id -> coordinator mapping from loaded config entries."""
    result: dict[str, Any] = {}
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coord = getattr(entry, "runtime_data", None)
        if coord is not None:
            result[entry.entry_id] = coord
    return result


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_schedule",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_schedule(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return schedule configuration and live metadata for active SZH entries."""
    coordinators = _get_coordinators(hass)
    requested_entry = msg.get("entry_id")
    if requested_entry is not None:
        coord = coordinators.get(requested_entry)
        if coord is None:
            connection.send_error(
                msg["id"], "not_found", f"Config entry {requested_entry} not found"
            )
            return
        connection.send_result(
            msg["id"],
            {"entries": [_serialize_entry_schedule(requested_entry, coord)]},
        )
        return

    entries = [
        _serialize_entry_schedule(eid, coord) for eid, coord in coordinators.items()
    ]
    connection.send_result(msg["id"], {"entries": entries})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_schedule",
        vol.Required("entry_id"): str,
        vol.Required("zone_id"): str,
        vol.Required("weekly_schedule"): vol.Any(None, _WEEKLY_SCHEDULE_SCHEMA),
        vol.Optional("apply_to_all", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_set_schedule(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Save a 7x48 weekly schedule for a zone (or all zones) and evaluate immediately."""
    entry_id = msg["entry_id"]
    zone_id = msg["zone_id"]
    coord = _get_coordinators(hass).get(entry_id)
    if coord is None:
        connection.send_error(
            msg["id"], "not_found", f"Config entry {entry_id} not found"
        )
        return
    if zone_id not in coord.zones:
        connection.send_error(
            msg["id"], "not_found", f"Zone {zone_id} not found in {entry_id}"
        )
        return

    await coord.async_set_zone_weekly_schedule(
        zone_id=zone_id,
        weekly_schedule=msg["weekly_schedule"],
        apply_to_all=bool(msg.get("apply_to_all", False)),
        context=connection.context(msg),
    )
    connection.send_result(msg["id"], _serialize_entry_schedule(entry_id, coord))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_schedule_enabled",
        vol.Required("entry_id"): str,
        vol.Required("enabled"): bool,
        vol.Optional("zone_id"): str,
    }
)
@websocket_api.async_response
async def ws_set_schedule_enabled(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Enable or disable global or per-zone automatic schedule via WebSocket."""
    entry_id = msg["entry_id"]
    coord = _get_coordinators(hass).get(entry_id)
    if coord is None:
        connection.send_error(
            msg["id"], "not_found", f"Config entry {entry_id} not found"
        )
        return

    enabled = bool(msg["enabled"])
    ctx = connection.context(msg)
    if zone_id := msg.get("zone_id"):
        if zone_id not in coord.zones:
            connection.send_error(
                msg["id"], "not_found", f"Zone {zone_id} not found in {entry_id}"
            )
            return
        await coord.async_set_zone_schedule_enabled(zone_id, enabled, context=ctx)
    else:
        await coord.async_set_schedule_enabled(enabled, context=ctx)

    connection.send_result(msg["id"], _serialize_entry_schedule(entry_id, coord))


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register Smart Zone Heating WebSocket commands once per Home Assistant instance."""
    if hass.data.get(_WS_REGISTERED_KEY):
        return
    websocket_api.async_register_command(hass, ws_get_schedule)
    websocket_api.async_register_command(hass, ws_set_schedule)
    websocket_api.async_register_command(hass, ws_set_schedule_enabled)
    hass.data[_WS_REGISTERED_KEY] = True
