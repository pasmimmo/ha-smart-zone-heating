"""Diagnostics support for Smart Zone Heating."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_NOTIFY_SERVICE
from .coordinator import SmartZoneConfigEntry

TO_REDACT = {CONF_NOTIFY_SERVICE}


async def async_get_config_entry_diagnostics(
    _hass: HomeAssistant, entry: SmartZoneConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a Smart Zone Heating config entry."""
    coordinator = entry.runtime_data
    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "system": {
            "system_name": coordinator.system_name,
            "system_state": coordinator.system_state,
            "master_enabled": coordinator.master_enabled,
            "global_away_mode": coordinator.global_away_mode,
            "schedule_enabled": coordinator.schedule_enabled,
            "presets": list(coordinator.presets),
            "temp_away": coordinator.temp_away,
            "exclusive_control": coordinator.exclusive_control,
            "cold_tolerance": coordinator.cold_tolerance,
            "hot_tolerance": coordinator.hot_tolerance,
            "lookahead_enabled": coordinator.lookahead_enabled,
            "manual_override_minutes": coordinator.manual_override_minutes,
            "heater_entity": coordinator.heater_entity,
            "generator_phase": coordinator.generator_phase.value,
            "cooldown_enabled": coordinator.cooldown_enabled,
            "cooldown_zone_id": coordinator.cooldown_zone_id,
            "in_cooldown": coordinator.in_cooldown,
            "cooldown_until": (
                coordinator.cooldown_until.isoformat()
                if coordinator.cooldown_until is not None
                else None
            ),
            "cooldown_remaining_minutes": coordinator.cooldown_remaining_minutes,
            "use_power_sensor": coordinator.use_power_sensor,
            "power_sensor": coordinator.power_sensor,
            "power_threshold_watt": coordinator.power_threshold_watt,
            "current_power_watt": coordinator.current_power_watt,
            "manual_safety_enabled": coordinator.manual_safety_enabled,
            "manual_safety_zone_id": coordinator.manual_safety_zone_id,
            "manual_safety_active": coordinator.manual_safety_active,
            "problem_detected": coordinator.problem_detected,
            "unavailable_entities": list(coordinator.unavailable_entities),
        },
        "zones": {
            zone_id: {
                "name": zone.name,
                "valve_entity": zone.valve_entity,
                "temp_sensor": zone.temp_sensor,
                "hvac_mode_enabled": zone.hvac_mode_enabled,
                "preset_mode": zone.preset_mode,
                "manual_override_until": (
                    zone.manual_override_until.isoformat()
                    if zone.manual_override_until is not None
                    else None
                ),
                "manual_override_remaining_minutes": zone.manual_override_remaining_minutes,
                "current_temp": zone.current_temp,
                "target_temp": zone.target_temp,
                "requesting_heat": zone.requesting_heat,
                "lookahead_inhibited": zone.lookahead_inhibited,
                "lookahead_skip_reason": zone.lookahead_skip_reason,
                "forced_open_reason": zone.forced_open_reason,
                "zone_schedule_enabled": zone.zone_schedule_enabled,
                "window_enabled": zone.window_enabled,
                "window_sensors": list(zone.window_sensors),
                "open_window_entities": list(zone.open_window_entities),
                "window_inhibited": zone.window_inhibited,
                "window_paused_hvac": zone.window_paused_hvac,
                "schedule_paused_hvac": zone.schedule_paused_hvac,
                "has_custom_weekly_schedule": zone.weekly_schedule is not None,
                "weekly_schedule": coordinator.get_effective_weekly_schedule(zone),
            }
            for zone_id, zone in coordinator.zones.items()
        },
    }
