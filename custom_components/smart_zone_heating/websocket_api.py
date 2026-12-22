"""WebSocket API endpoints for Smart Zone Heating visual weekly schedule."""
from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import datetime
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PRESET_ID,
    CONF_PRESET_NAME,
    CONF_PRESET_TEMP,
    DOMAIN,
    PRESET_AWAY,
    PRESET_COLOR_PALETTE,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
    WEEKLY_SLOTS_PER_DAY,
)
from .models import slot_index_for_datetime

_DAY_SLOTS_VALIDATOR = vol.All(
    [str],
    vol.Length(min=WEEKLY_SLOTS_PER_DAY, max=WEEKLY_SLOTS_PER_DAY),
)

_WEEKLY_SCHEDULE_SCHEMA = vol.Schema(
    {vol.Required(day): _DAY_SLOTS_VALIDATOR for day in WEEKDAYS}
)

_WS_REGISTERED_KEY = f"{DOMAIN}_ws_registered"


def _find_invalid_weekly_cell(
    weekly_schedule: Mapping[str, list[str]], valid_cells: set[str]
) -> str | None:
    """Return the first invalid preset key in a 7x48 weekly schedule, or None."""
    for day_slots in weekly_schedule.values():
        for cell in day_slots:
            if cell.strip().lower() not in valid_cells:
                return cell
    return None


def _serialize_zone_schedule(
    coordinator: Any, zone: Any, now_utc: datetime
) -> dict[str, Any]:
    """Serialize live state, overview telemetry, and weekly schedule for one zone."""
    window_timer_mins = 0
    if zone.window_timer_until is not None:
        remaining_sec = (zone.window_timer_until - now_utc).total_seconds()
        window_timer_mins = max(1, math.ceil(remaining_sec / 60)) if remaining_sec > 0 else 0

    return {
        "zone_id": zone.zone_id,
        "name": zone.name,
        "climate_entity_id": zone.climate_entity_id,
        "valve_entity": zone.valve_entity,
        "valve_on": coordinator.is_zone_valve_on(zone),
        "requesting_heat": zone.requesting_heat,
        "lookahead_inhibited": zone.lookahead_inhibited,
        "lookahead_skip_reason": zone.lookahead_skip_reason,
        "forced_open_reason": zone.forced_open_reason,
        "zone_schedule_enabled": zone.zone_schedule_enabled,
        "hvac_mode_enabled": zone.hvac_mode_enabled,
        "preset_mode": zone.preset_mode,
        "target_temp": zone.target_temp,
        "current_temp": zone.current_temp,
        "weekly_schedule": coordinator.get_effective_weekly_schedule(zone),
        "window_enabled": zone.window_enabled,
        "window_sensors_count": len(zone.window_sensors),
        "open_window_count": len(zone.open_window_entities),
        "window_inhibited": zone.window_inhibited,
        "window_paused_hvac": zone.window_paused_hvac,
        "schedule_paused_hvac": zone.schedule_paused_hvac,
        "window_timer_minutes_left": window_timer_mins,
        "manual_override_remaining_minutes": zone.manual_override_remaining_minutes,
        "manual_override_until": (
            zone.manual_override_until.isoformat()
            if zone.manual_override_until is not None
            else None
        ),
    }


def _collect_tracked_entity_ids(
    coordinator: Any,
    entity_ids: dict[str, str | None],
    zone_counter_ids: list[str],
) -> list[str]:
    """Collect deduplicated entity IDs monitored by the frontend panel for live updates."""
    tracked: set[str] = {
        eid for eid in entity_ids.values() if eid
    }
    tracked.update(zone_counter_ids)
    if coordinator.heater_entity:
        tracked.add(coordinator.heater_entity)
    if coordinator.use_power_sensor and coordinator.power_sensor:
        tracked.add(coordinator.power_sensor)
    for zone in coordinator.zones.values():
        for eid in (zone.climate_entity_id, zone.valve_entity, zone.temp_sensor):
            if eid:
                tracked.add(eid)
        tracked.update(eid for eid in zone.window_sensors if eid)
    return sorted(tracked)


def _serialize_entry_schedule(
    hass: HomeAssistant, entry_id: str, coordinator: Any
) -> dict[str, Any]:
    """Serialize weekly schedules, slot definitions, and live overview metadata for one entry."""
    now_local = dt_util.now()
    now_utc = dt_util.utcnow()
    day_key, slot_idx = slot_index_for_datetime(now_local)
    ent_reg = er.async_get(hass)
    entity_ids = {
        "master_switch": ent_reg.async_get_entity_id(
            "switch", DOMAIN, f"{entry_id}_master_enabled"
        ),
        "away_switch": ent_reg.async_get_entity_id(
            "switch", DOMAIN, f"{entry_id}_global_away"
        ),
        "schedule_switch": ent_reg.async_get_entity_id(
            "switch", DOMAIN, f"{entry_id}_schedule_enabled"
        ),
        "system_state": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{entry_id}_system_state"
        ),
        "cooldown_remaining": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{entry_id}_cooldown_remaining"
        ),
        "problem": ent_reg.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{entry_id}_problem"
        ),
    }
    zone_counter_ids = [
        eid
        for z_id in coordinator.zones
        if (
            eid := ent_reg.async_get_entity_id(
                "sensor", DOMAIN, f"{entry_id}_{z_id}_override_remaining"
            )
        )
    ]
    presets: list[dict[str, Any]] = []
    for idx, preset in enumerate(coordinator.presets):
        bg_color, text_color = PRESET_COLOR_PALETTE[idx % len(PRESET_COLOR_PALETTE)]
        presets.append(
            {
                "id": str(preset[CONF_PRESET_ID]),
                "name": str(preset[CONF_PRESET_NAME]),
                "temp": float(preset[CONF_PRESET_TEMP]),
                "color": bg_color,
                "text_color": text_color,
            }
        )
    zones = [
        _serialize_zone_schedule(coordinator, zone, now_utc)
        for zone in coordinator.zones.values()
    ]
    return {
        "entry_id": entry_id,
        "system_name": coordinator.system_name,
        "system_state": coordinator.system_state,
        "generator_phase": coordinator.generator_phase.value,
        "heater_on": coordinator.is_heater_on,
        "master_enabled": coordinator.master_enabled,
        "schedule_enabled": coordinator.schedule_enabled,
        "global_away_mode": coordinator.global_away_mode,
        "lookahead_enabled": coordinator.lookahead_enabled,
        "manual_override_minutes": coordinator.manual_override_minutes,
        "use_power_sensor": coordinator.use_power_sensor,
        "current_power_watt": coordinator.current_power_watt,
        "in_cooldown": coordinator.in_cooldown,
        "cooldown_waiting_for_watt": (
            coordinator.in_cooldown and coordinator.cooldown_until is None
        ),
        "cooldown_remaining_minutes": coordinator.cooldown_remaining_minutes,
        "problem_detected": coordinator.problem_detected,
        "unavailable_labels": [
            coordinator.friendly_entity_label(eid)
            for eid in coordinator.unavailable_entities
        ],
        "entity_ids": entity_ids,
        "tracked_entity_ids": _collect_tracked_entity_ids(
            coordinator, entity_ids, zone_counter_ids
        ),
        "current_weekday": day_key,
        "current_slot_index": slot_idx,
        "temp_away": coordinator.temp_away,
        "presets": presets,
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
            {"entries": [_serialize_entry_schedule(hass, requested_entry, coord)]},
        )
        return

    entries = [
        _serialize_entry_schedule(hass, eid, coord)
        for eid, coord in coordinators.items()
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

    weekly_payload = msg["weekly_schedule"]
    if weekly_payload is not None:
        valid_cells = {*coord.preset_ids, PRESET_AWAY, WEEKLY_PRESET_OFF}
        if (bad_cell := _find_invalid_weekly_cell(weekly_payload, valid_cells)) is not None:
            connection.send_error(
                msg["id"],
                "invalid_format",
                f"Invalid preset key '{bad_cell}' in weekly_schedule",
            )
            return

    await coord.async_set_zone_weekly_schedule(
        zone_id=zone_id,
        weekly_schedule=weekly_payload,
        apply_to_all=bool(msg.get("apply_to_all", False)),
        context=connection.context(msg),
    )
    connection.send_result(msg["id"], _serialize_entry_schedule(hass, entry_id, coord))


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

    connection.send_result(msg["id"], _serialize_entry_schedule(hass, entry_id, coord))


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register Smart Zone Heating WebSocket commands once per Home Assistant instance."""
    if hass.data.get(_WS_REGISTERED_KEY):
        return
    websocket_api.async_register_command(hass, ws_get_schedule)
    websocket_api.async_register_command(hass, ws_set_schedule)
    websocket_api.async_register_command(hass, ws_set_schedule_enabled)
    hass.data[_WS_REGISTERED_KEY] = True
