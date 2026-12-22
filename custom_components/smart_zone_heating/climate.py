"""Climate entities for Smart Zone Heating zones with global dynamic presets, Away, and temporary override."""
from __future__ import annotations

import contextlib
from typing import Any, ClassVar

from homeassistant.components.climate import (
    ATTR_PRESET_MODE,
    PRESET_NONE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PRESET_NAME,
    CONF_PRESET_TEMP,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_WARNING,
    PRESET_AWAY,
)
from .coordinator import SmartZoneConfigEntry, SmartZoneHeatingCoordinator
from .entity import SmartZoneEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: SmartZoneConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up zone thermostats from config entry."""
    coordinator = entry.runtime_data
    entities = [
        SmartZoneThermostat(coordinator, zone_id)
        for zone_id in coordinator.zones
    ]
    async_add_entities(entities)


class SmartZoneThermostat(SmartZoneEntity, ClimateEntity, RestoreEntity):
    """Virtual Thermostat for a single heating zone with global presets / Away and temporary override."""

    _attr_translation_key = "zone_thermostat"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes: ClassVar[list[HVACMode]] = [HVACMode.HEAT, HVACMode.OFF]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 5.0
    _attr_max_temp = 30.0
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, coordinator: SmartZoneHeatingCoordinator, zone_id: str) -> None:
        super().__init__(coordinator, zone_id)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{zone_id}_climate"
        self._attr_translation_placeholders = {"zone_name": self.zone.name}

    async def async_added_to_hass(self) -> None:
        """Restore previous HVAC mode, window pause state, preset mode, and temporary temperature."""
        await super().async_added_to_hass()
        self.zone.climate_entity_id = self.entity_id

        last_state = await self.async_get_last_state()
        if last_state is not None:
            self._restore_from_last_state(last_state)

    def _restore_from_last_state(self, last_state: Any) -> None:
        """Apply restored HVAC mode, window pause state, preset mode, and temporary target temperature."""
        if last_state.state in (HVACMode.HEAT, HVACMode.OFF):
            self.zone.hvac_mode_enabled = last_state.state == HVACMode.HEAT
        self.zone.window_paused_hvac = bool(
            last_state.attributes.get("window_paused_hvac", False)
        )
        self.zone.window_inhibited = bool(
            last_state.attributes.get("window_inhibited", False)
        )
        self.zone.schedule_paused_hvac = bool(
            last_state.attributes.get("schedule_paused_hvac", False)
        )

        restored_raw = last_state.attributes.get(ATTR_PRESET_MODE)
        canonical = self.coordinator.resolve_preset_key(restored_raw)
        if canonical == PRESET_NONE:
            self.zone.preset_mode = PRESET_NONE
            self._try_restore_float_attr(
                last_state.attributes.get(ATTR_TEMPERATURE), "target_temp"
            )
            self._restore_override_timing(last_state.attributes)
        elif canonical in (*self.coordinator.preset_ids, PRESET_AWAY):
            self.zone.apply_preset(canonical)

    def _restore_override_timing(self, attrs: dict[str, Any]) -> None:
        """Restore manual override timer and fallback preset across restarts."""
        restore_raw = attrs.get("manual_override_restore_preset")
        restore_key = self.coordinator.resolve_preset_key(restore_raw)
        if restore_key and restore_key != PRESET_NONE:
            self.zone.manual_override_restore_preset = restore_key

        if self.coordinator.manual_override_minutes <= 0:
            self.zone.manual_override_until = None
            return

        until_raw = attrs.get("manual_override_until")
        if until_raw is None:
            self.coordinator.start_manual_override(self.zone)
            return

        parsed_until = dt_util.parse_datetime(str(until_raw))
        if parsed_until is None:
            self.coordinator.start_manual_override(self.zone)
            return

        self.zone.manual_override_until = dt_util.as_utc(parsed_until)
        if dt_util.utcnow() < self.zone.manual_override_until:
            self.coordinator.schedule_manual_override_timer(self.zone)

    def _try_restore_float_attr(self, raw_val: Any, attr_name: str) -> None:
        """Safely parse and assign a float attribute on self.zone."""
        if raw_val is None:
            return
        with contextlib.suppress(ValueError, TypeError):
            setattr(self.zone, attr_name, float(raw_val))

    @property
    def native_current_temperature(self) -> float | None:
        return self.zone.current_temp

    @property
    def native_target_temperature(self) -> float | None:
        return self.zone.target_temp

    @property
    def preset_mode(self) -> str | None:
        if self.zone.preset_mode in self.coordinator.preset_ids:
            return self.coordinator.get_preset_name(self.zone.preset_mode)
        return self.zone.preset_mode

    @property
    def preset_modes(self) -> list[str]:
        modes: list[str] = [PRESET_NONE]
        for preset_id in self.coordinator.preset_ids:
            preset_name = self.coordinator.get_preset_name(preset_id)
            if preset_name not in modes:
                modes.append(preset_name)
        modes.append(PRESET_AWAY)
        current = self.preset_mode
        if current and current not in modes:
            modes.append(current)
        return modes

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT if self.zone.hvac_mode_enabled else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction:
        if not self.zone.hvac_mode_enabled:
            return HVACAction.OFF
        return HVACAction.HEATING if self.zone.requesting_heat else HVACAction.IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "valve_entity": self.zone.valve_entity,
            "temp_sensor": self.zone.temp_sensor,
            "active_preset_key": self.zone.preset_mode,
            "presets": {
                str(p[CONF_PRESET_NAME]): float(p[CONF_PRESET_TEMP])
                for p in self.coordinator.presets
            },
            "temp_away": self.coordinator.temp_away,
            "requesting_heat": self.zone.requesting_heat,
            "lookahead_inhibited": self.zone.lookahead_inhibited,
            "lookahead_skip_reason": self.zone.lookahead_skip_reason,
            "forced_open_reason": self.zone.forced_open_reason,
            "window_sensors": self.zone.window_sensors,
            "window_inhibited": self.zone.window_inhibited,
            "window_paused_hvac": self.zone.window_paused_hvac,
            "schedule_paused_hvac": self.zone.schedule_paused_hvac,
            "has_custom_weekly_schedule": self.zone.weekly_schedule is not None,
            "open_windows": [
                self.coordinator.friendly_entity_label(eid)
                for eid in self.zone.open_window_entities
            ],
            "window_timer_remaining_minutes": self.zone.window_timer_remaining_minutes,
            "manual_override_until": (
                self.zone.manual_override_until.isoformat()
                if self.zone.manual_override_until is not None
                else None
            ),
            "manual_override_remaining_minutes": (
                self.zone.manual_override_remaining_minutes
            ),
            "manual_override_restore_preset": self.zone.manual_override_restore_preset,
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set a temporary target temperature (switching preset to 'none') without altering fixed presets."""
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            old_temp = self.zone.target_temp
            prev_preset = self.zone.preset_mode
            new_temp = float(temp)
            self.zone.target_temp = new_temp
            self.zone.preset_mode = PRESET_NONE
            self.coordinator.start_manual_override(
                self.zone, previous_preset=prev_preset
            )
            self.coordinator._last_trigger_context = self._context
            self.async_write_ha_state()
            await self.coordinator.async_record_action(
                entity_id=self.entity_id,
                action_desc=(
                    f"-> {new_temp:g}°C, temperatura temporanea "
                    f"({old_temp:g}°C -> {new_temp:g}°C, preset -> nessuno)"
                ),
                context=self._context,
                level=NOTIFY_LEVEL_INFO,
            )
            await self.coordinator.async_evaluate()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode (none, global preset name, or away) using fixed preset temperatures."""
        canonical = self.coordinator.resolve_preset_key(preset_mode)
        if canonical is None:
            return
        prev_preset = self.zone.preset_mode
        old_label = self.coordinator.get_preset_label(prev_preset)
        if canonical == PRESET_NONE:
            self.zone.apply_preset(PRESET_NONE)
            self.coordinator.start_manual_override(
                self.zone, previous_preset=prev_preset
            )
        else:
            self.coordinator.cancel_manual_override(self.zone)
            self.zone.apply_preset(canonical)
        new_label = self.coordinator.get_preset_label(canonical)
        self.coordinator._last_trigger_context = self._context
        self.async_write_ha_state()
        await self.coordinator.async_record_action(
            entity_id=self.entity_id,
            action_desc=(
                f"-> {new_label}, cambio profilo "
                f"({old_label} -> {new_label}, target {self.zone.target_temp:g}°C)"
            ),
            context=self._context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.coordinator.async_evaluate()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set new target hvac mode, respecting active window inhibition."""
        if hvac_mode == HVACMode.HEAT and self.coordinator.has_open_window(self.zone):
            self.zone.hvac_mode_enabled = False
            self.zone.schedule_paused_hvac = False
            self.zone.window_paused_hvac = True
            self.zone.window_inhibited = True
            self.coordinator._last_trigger_context = self._context
            self.async_write_ha_state()
            open_labels = ", ".join(
                self.coordinator.friendly_entity_label(eid)
                for eid in self.zone.open_window_entities
            )
            await self.coordinator.async_record_action(
                entity_id=self.entity_id,
                action_desc=(
                    f"-> off, finestra aperta su {self.zone.name} ({open_labels}): "
                    "riaccensione rimandata alla chiusura"
                ),
                context=self._context,
                level=NOTIFY_LEVEL_WARNING,
            )
            self.coordinator.mark_alert_sent(
                f"window:{self.zone.zone_id}", dt_util.utcnow()
            )
            await self.coordinator.async_evaluate()
            return

        if hvac_mode == HVACMode.OFF:
            self.coordinator.cancel_manual_override(self.zone)
            self.coordinator._cancel_window_timer(self.zone)
            self.coordinator.clear_alert(f"window:{self.zone.zone_id}")
            self.zone.window_paused_hvac = False
            self.zone.schedule_paused_hvac = False
            self.zone.hvac_mode_enabled = False
        else:
            self.zone.window_paused_hvac = False
            self.zone.schedule_paused_hvac = False
            self.zone.hvac_mode_enabled = True

        self.coordinator._last_trigger_context = self._context
        self.async_write_ha_state()
        mode_str = "heat" if self.zone.hvac_mode_enabled else "off"
        await self.coordinator.async_record_action(
            entity_id=self.entity_id,
            action_desc=f"-> {mode_str}, cambio modalità termostato ({self.zone.name})",
            context=self._context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.coordinator.async_evaluate()
