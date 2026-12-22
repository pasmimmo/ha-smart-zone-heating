"""Physical switch control, Exclusive Control enforcement, and Registry visibility controller."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Protocol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    CONF_EXCLUSIVE_CONTROL,
    DOMAIN,
    NOTIFY_LEVEL_DEBUG,
    NOTIFY_LEVEL_INFO,
)
from .models import ZoneRuntimeState

_LOGGER = logging.getLogger(__name__)


class SwitchControllerHostProtocol(Protocol):
    """Typed coordinator contract required by SwitchController."""

    hass: HomeAssistant
    entry: ConfigEntry
    heater_entity: str
    zones: dict[str, ZoneRuntimeState]
    exclusive_control: bool
    schedule_enabled: bool
    _last_desired_switch_state: dict[str, bool]
    _pending_switch_cmd: dict[str, tuple[bool, datetime]]
    _last_trigger_context: Context | None
    _is_stopping: bool

    def persist_config_option(self, key: str, value: Any) -> None: ...

    async def async_record_action(
        self,
        entity_id: str | None,
        action_desc: str,
        context: Context | None = None,
        level: str = NOTIFY_LEVEL_DEBUG,
        tag: str | None = None,
    ) -> Context: ...

    async def async_evaluate(self) -> None: ...


class SwitchController:
    """Manages switch service calls, Wi-Fi latency grace, and entity registry visibility."""

    def __init__(self, coord: SwitchControllerHostProtocol) -> None:
        self._coord = coord

    @callback
    def _set_entity_hidden_by_unique_id(
        self, unique_id: str, should_hide: bool
    ) -> None:
        """Hide or unhide one of our own config/control/diagnostic entities by its unique_id."""
        ent_reg = er.async_get(self._coord.hass)
        entity_id = None
        for domain in ("switch", "binary_sensor"):
            if entity_id := ent_reg.async_get_entity_id(domain, DOMAIN, unique_id):
                break
        if not entity_id:
            return
        reg_entry = ent_reg.async_get(entity_id)
        if reg_entry is None:
            return
        if should_hide and reg_entry.hidden_by is None:
            ent_reg.async_update_entity(
                entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
            )
        elif (
            not should_hide
            and reg_entry.hidden_by == er.RegistryEntryHider.INTEGRATION
        ):
            ent_reg.async_update_entity(entity_id, hidden_by=None)

    @callback
    def apply_dynamic_config_visibility(self) -> None:
        """Dynamically show/hide per-zone window group diagnostic entities."""
        for zone_id, zone in self._coord.zones.items():
            self._set_entity_hidden_by_unique_id(
                f"{self._coord.entry.entry_id}_{zone_id}_window_group",
                len(zone.window_sensors) == 0,
            )

    @callback
    def apply_exclusive_control_visibility(self, force_unhide: bool = False) -> None:
        """Hide or unhide managed physical switch entities in Entity Registry based on exclusive_control."""
        ent_reg = er.async_get(self._coord.hass)
        managed_switches = {self._coord.heater_entity} | {
            z.valve_entity for z in self._coord.zones.values()
        }
        should_hide = self._coord.exclusive_control and not force_unhide

        for entity_id in managed_switches:
            reg_entry = ent_reg.async_get(entity_id)
            if reg_entry is None:
                continue
            if should_hide and reg_entry.hidden_by is None:
                ent_reg.async_update_entity(
                    entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
                )
            elif (
                not should_hide
                and reg_entry.hidden_by == er.RegistryEntryHider.INTEGRATION
            ):
                ent_reg.async_update_entity(entity_id, hidden_by=None)

    async def async_set_exclusive_control(
        self, enabled: bool, entity_id: str | None = None, context: Context | None = None
    ) -> None:
        """Toggle exclusive control mode, update switch visibility, and evaluate."""
        self._coord.exclusive_control = enabled
        self._coord.persist_config_option(CONF_EXCLUSIVE_CONTROL, enabled)
        self._coord._last_trigger_context = context
        self.apply_exclusive_control_visibility()
        if enabled:
            self._coord._last_desired_switch_state.clear()

        state_str = "on" if enabled else "off"
        detail = (
            "switch fisici nascosti e bloccati"
            if enabled
            else "switch fisici visibili e sbloccati"
        )
        await self._coord.async_record_action(
            entity_id=entity_id,
            action_desc=f"-> {state_str}, {detail}",
            context=context,
        )
        await self._coord.async_evaluate()

    def _is_switch_command_in_flight(
        self, entity_id: str, turn_on: bool, now: datetime
    ) -> bool:
        """Return True if an identical command was sent to entity_id within the last 15 seconds."""
        pending = self._coord._pending_switch_cmd.get(entity_id)
        if pending is None:
            return False
        pend_target, pend_sent_at = pending
        return pend_target == turn_on and (now - pend_sent_at).total_seconds() < 15.0

    def _handle_offline_switch(self, entity_id: str) -> None:
        """Reset switch tracking when a switch entity is unavailable."""
        if self._coord.exclusive_control:
            self._coord._last_desired_switch_state.pop(entity_id, None)
        self._coord._pending_switch_cmd.pop(entity_id, None)

    def _build_switch_log_and_cause(
        self,
        turn_on: bool,
        desired_changed: bool,
        reason: str,
        state_context: Context,
        trigger_context: Context | None,
    ) -> tuple[str, Context | None]:
        """Build logbook message and select causal Context for a switch command."""
        target_str = "on" if turn_on else "off"
        if self._coord.exclusive_control and not desired_changed:
            return (
                f"ripristino stato -> {target_str}, {reason} (controllo esclusivo)",
                state_context,
            )
        return f"-> {target_str}, {reason}", trigger_context

    async def command_switch(
        self,
        entity_id: str,
        turn_on: bool,
        reason: str,
        trigger_context: Context | None = None,
    ) -> bool:
        """Command a switch respecting Exclusive Control, Wi-Fi switch latency, and fault tolerance."""
        if self._coord._is_stopping or self._coord.hass.is_stopping:
            return False
        state_obj = self._coord.hass.states.get(entity_id)
        if state_obj is None or state_obj.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            self._handle_offline_switch(entity_id)
            return False

        prev_desired = self._coord._last_desired_switch_state.get(entity_id)
        desired_changed = prev_desired is None or prev_desired != turn_on
        self._coord._last_desired_switch_state[entity_id] = turn_on

        if (state_obj.state == STATE_ON) == turn_on:
            self._coord._pending_switch_cmd.pop(entity_id, None)
            return False

        now = dt_util.utcnow()
        if not desired_changed and (
            not self._coord.exclusive_control
            or self._is_switch_command_in_flight(entity_id, turn_on, now)
        ):
            return False

        self._coord._pending_switch_cmd[entity_id] = (turn_on, now)
        log_msg, cause_ctx = self._build_switch_log_and_cause(
            turn_on, desired_changed, reason, state_obj.context, trigger_context
        )
        event_level = (
            NOTIFY_LEVEL_DEBUG
            if (self._coord.exclusive_control and not desired_changed)
            else NOTIFY_LEVEL_INFO
        )

        action_context = await self._coord.async_record_action(
            entity_id=entity_id,
            action_desc=log_msg,
            context=cause_ctx,
            level=event_level,
        )

        domain = entity_id.split(".", maxsplit=1)[0]
        if domain not in ("switch", "input_boolean", "homeassistant"):
            domain = "homeassistant"
        try:
            await self._coord.hass.services.async_call(
                domain,
                SERVICE_TURN_ON if turn_on else SERVICE_TURN_OFF,
                {ATTR_ENTITY_ID: entity_id},
                blocking=True,
                context=action_context,
            )
            return True
        except (HomeAssistantError, Exception) as err:
            self._coord._pending_switch_cmd.pop(entity_id, None)
            _LOGGER.warning("Errore nel comando switch %s: %s", entity_id, err)
            return False
