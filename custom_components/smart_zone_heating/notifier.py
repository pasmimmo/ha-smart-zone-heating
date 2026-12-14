"""Logbook event recording and notification dispatching manager for Smart Zone Heating."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Protocol

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    NOTIFY_LEVEL_DEBUG,
    NOTIFY_LEVEL_ERROR,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_OFF,
    NOTIFY_LEVEL_WARNING,
)
from .models import LOGBOOK_NAME, NOTIFY_PREFIX, ZoneRuntimeState, fmt_temp

_LOGGER = logging.getLogger(__name__)

NOTIFY_LEVEL_RECOVERY = "recovery"

_LEVEL_PRIORITY = {
    NOTIFY_LEVEL_OFF: 0,
    NOTIFY_LEVEL_ERROR: 4,
    NOTIFY_LEVEL_RECOVERY: 4,
    NOTIFY_LEVEL_WARNING: 3,
    NOTIFY_LEVEL_INFO: 2,
    NOTIFY_LEVEL_DEBUG: 1,
}

_LEVEL_EMOJI = {
    NOTIFY_LEVEL_ERROR: "🚨",
    NOTIFY_LEVEL_RECOVERY: "✅",
    NOTIFY_LEVEL_WARNING: "⚠️",
    NOTIFY_LEVEL_INFO: "ℹ️",
    NOTIFY_LEVEL_DEBUG: "🔧",
}

_LEVEL_TAG = {
    NOTIFY_LEVEL_ERROR: "ERROR",
    NOTIFY_LEVEL_RECOVERY: "OK",
    NOTIFY_LEVEL_WARNING: "WARN",
    NOTIFY_LEVEL_INFO: "INFO",
    NOTIFY_LEVEL_DEBUG: "DEBUG",
}


class NotificationHostProtocol(Protocol):
    """Typed coordinator contract required by NotificationManager."""

    hass: HomeAssistant
    notify_service: str | None
    notify_level: str
    notify_repeat_enabled: bool
    notify_error_repeat_minutes: int
    notify_warning_repeat_minutes: int
    problem_binary_sensor_entity_id: str | None
    problem_detected: bool
    unavailable_entities: list[str]
    zones: dict[str, ZoneRuntimeState]
    power_sensor: str | None
    current_power_watt: float | None
    power_threshold_watt: float
    in_cooldown: bool
    _cooldown_fallback_warned: bool
    manual_safety_active: bool
    manual_safety_zone_id: str | None
    _is_stopping: bool
    _unavail_cause_contexts: dict[str, Context]
    _active_alert_last_sent: dict[str, datetime]
    _unsub_repeat_timer: Callable[[], None] | None

    @property
    def cooldown_remaining_minutes(self) -> int: ...

    def get_zone_name(self, zone_id: str | None) -> str | None: ...

    async def async_evaluate(self) -> None: ...


class NotificationManager:
    """Handles Home Assistant Logbook attribution, notify.* calls, and alert repetition."""

    def __init__(self, coord: NotificationHostProtocol) -> None:
        self._coord = coord

    def friendly_entity_label(self, entity_id: str | None) -> str:
        """Return a human-friendly name for an entity_id (stripping leading non-breaking space)."""
        if not entity_id:
            return LOGBOOK_NAME
        if (
            (state := self._coord.hass.states.get(entity_id))
            and state.name
            and state.name != entity_id
        ):
            return state.name.lstrip("\u00a0").strip()
        ent_reg = er.async_get(self._coord.hass)
        if reg_entry := ent_reg.async_get(entity_id):
            if reg_entry.name:
                return reg_entry.name.lstrip("\u00a0").strip()
            if reg_entry.original_name:
                return reg_entry.original_name.lstrip("\u00a0").strip()
        return entity_id

    @staticmethod
    def _parse_action_parts(
        entity_label: str, action_desc: str
    ) -> tuple[str, str, str | None]:
        """Decompose action_desc into (status_str, reason_str, value_str)."""
        desc = action_desc.strip()
        if ", " in desc:
            state_part, rest = desc.split(", ", 1)
            status_str = f"{entity_label} {state_part.strip()},"
        elif desc.startswith("->"):
            status_str = f"{entity_label} {desc}"
            rest = desc.removeprefix("->").strip()
        else:
            status_str = entity_label
            rest = desc

        rest_clean = rest.strip()
        open_idx = rest_clean.rfind("(")
        if rest_clean.endswith(")") and open_idx != -1:
            reason_str = rest_clean[:open_idx].strip() or rest_clean
            value_str: str | None = rest_clean[open_idx + 1 : -1].strip()
        else:
            reason_str = rest_clean
            value_str = None

        return status_str, reason_str, value_str

    def _format_notification_payload(
        self,
        event_level: str,
        entity_id: str | None,
        action_desc: str,
    ) -> tuple[str, str]:
        """Format notification (title, message) using friendly names and structured lines."""
        emoji = _LEVEL_EMOJI.get(event_level, "ℹ️")
        tag = _LEVEL_TAG.get(event_level, "DEBUG")
        entity_label = self.friendly_entity_label(entity_id)
        status_str, reason_str, value_str = self._parse_action_parts(
            entity_label, action_desc
        )

        title = f"{emoji}{NOTIFY_PREFIX} - {reason_str}"
        lines = [
            f"[{tag}] Status: {status_str}",
            f"[{tag}] Reason: {reason_str}",
        ]
        if value_str:
            lines.append(f"[{tag}] Value: {value_str}")
        return title, "\n".join(lines)

    def _fire_logbook_entry(
        self,
        entity_id: str | None,
        message: str,
        context: Context | None = None,
    ) -> Context:
        """Fire a Home Assistant logbook_entry event sharing the exact trigger Context."""
        action_context = context if context is not None else Context()
        if self._coord._is_stopping or self._coord.hass.is_stopping:
            return action_context
        entity_label = self.friendly_entity_label(entity_id) if entity_id else ""
        clean_msg = message.strip()
        log_text = (
            f"{entity_label} {clean_msg}"
            if entity_label and clean_msg.startswith("->")
            else clean_msg
        )

        prefixed_msg = (
            log_text
            if log_text.startswith(NOTIFY_PREFIX)
            else f"{NOTIFY_PREFIX} {log_text}"
        )
        log_data: dict[str, Any] = {
            "name": LOGBOOK_NAME,
            "message": prefixed_msg,
            "domain": DOMAIN,
        }
        if entity_id:
            log_data["entity_id"] = entity_id
        self._coord.hass.bus.async_fire("logbook_entry", log_data, context=action_context)
        return action_context

    def _should_notify(self, event_level: str) -> bool:
        """Return True if the configured notify_level includes event_level."""
        if not self._coord.notify_service or self._coord.notify_level == NOTIFY_LEVEL_OFF:
            return False
        configured_prio = _LEVEL_PRIORITY.get(self._coord.notify_level, 0)
        event_prio = _LEVEL_PRIORITY.get(event_level, 99)
        if configured_prio == 0:
            return False
        return event_prio >= configured_prio

    async def _async_notify(
        self,
        event_level: str,
        entity_id: str | None,
        action_desc: str,
    ) -> None:
        """Send structured notification via configured notify.* service if level matches."""
        if self._coord._is_stopping or self._coord.hass.is_stopping:
            return
        title, full_msg = self._format_notification_payload(
            event_level, entity_id, action_desc
        )
        _LOGGER.debug("%s | %s", title, full_msg.replace("\n", " | "))
        if not self._should_notify(event_level):
            return

        svc = self._coord.notify_service
        if not svc:
            return
        domain, _, service_name = svc.partition(".")
        if not service_name:
            domain = "notify"
            service_name = svc

        try:
            target_domain = (
                "persistent_notification"
                if domain == "notify" and service_name == "persistent_notification"
                else domain
            )
            target_service = (
                "create"
                if domain == "notify" and service_name == "persistent_notification"
                else service_name
            )
            await self._coord.hass.services.async_call(
                target_domain,
                target_service,
                {"title": title, "message": full_msg},
                blocking=False,
            )
        except Exception as err:
            _LOGGER.warning("Impossibile inviare notifica su %s: %s", svc, err)

    async def async_record_action(
        self,
        entity_id: str | None,
        action_desc: str,
        context: Context | None = None,
        level: str = NOTIFY_LEVEL_DEBUG,
    ) -> Context:
        """Record a unified action in both Home Assistant Logbook and Notifications."""
        ctx = self._fire_logbook_entry(
            entity_id=entity_id,
            message=action_desc,
            context=context,
        )
        await self._async_notify(level, entity_id, action_desc)
        return ctx

    def mark_alert_sent(self, alert_key: str, when: datetime) -> None:
        """Record the timestamp of the latest notification for an active condition."""
        self._coord._active_alert_last_sent[alert_key] = when

    def clear_alert(self, alert_key: str) -> None:
        """Clear repeat notification tracking once a condition is resolved."""
        self._coord._active_alert_last_sent.pop(alert_key, None)

    def _build_problem_alert(
        self,
    ) -> tuple[str, str, str | None, str, int] | None:
        """Return repeat alert tuple for unavailable entities, or clear state."""
        if not (self._coord.problem_detected and self._coord.unavailable_entities):
            self.clear_alert("problem")
            return None
        unavail_names = ", ".join(
            self.friendly_entity_label(eid) for eid in self._coord.unavailable_entities
        )
        unavail_ids = ", ".join(self._coord.unavailable_entities)
        return (
            "problem",
            NOTIFY_LEVEL_ERROR,
            self._coord.problem_binary_sensor_entity_id,
            f"-> on, promemoria dispositivo ancora indisponibile: {unavail_names} ({unavail_ids})",
            self._coord.notify_error_repeat_minutes,
        )

    def _build_manual_safety_alert(
        self,
    ) -> tuple[str, str, str | None, str, int] | None:
        """Return repeat alert tuple for active manual power safety, or clear."""
        if not self._coord.manual_safety_active:
            self.clear_alert("manual_safety")
            return None
        saf_zone = self._coord.get_zone_name(self._coord.manual_safety_zone_id) or ""
        return (
            "manual_safety",
            NOTIFY_LEVEL_WARNING,
            self._coord.power_sensor,
            (
                f"-> acceso manualmente, promemoria sicurezza {saf_zone} ancora attiva "
                f"({fmt_temp(self._coord.current_power_watt)}W >= {fmt_temp(self._coord.power_threshold_watt)}W)"
            ),
            self._coord.notify_warning_repeat_minutes,
        )

    def _build_cooldown_fallback_alert(
        self,
    ) -> tuple[str, str, str | None, str, int] | None:
        """Return repeat alert tuple for cooldown timer fallback, or clear."""
        if not (self._coord.in_cooldown and self._coord._cooldown_fallback_warned):
            self.clear_alert("cooldown_fallback")
            return None
        return (
            "cooldown_fallback",
            NOTIFY_LEVEL_WARNING,
            self._coord.power_sensor,
            (
                "-> indisponibile, promemoria smaltimento su timer fallback "
                f"({self._coord.cooldown_remaining_minutes} min residui)"
            ),
            self._coord.notify_warning_repeat_minutes,
        )

    def _collect_window_alerts(
        self,
    ) -> list[tuple[str, str, str | None, str, int]]:
        """Collect active repeat alert tuples for open zone windows."""
        alerts: list[tuple[str, str, str | None, str, int]] = []
        for zone_id, zone in self._coord.zones.items():
            key = f"window:{zone_id}"
            if not (
                zone.any_window_open
                and (zone.window_paused_hvac or zone.window_timer_until is not None)
            ):
                self.clear_alert(key)
                continue
            open_labels = ", ".join(
                self.friendly_entity_label(eid) for eid in zone.open_window_entities
            )
            msg = (
                f"-> finestra ancora aperta, {zone.name} in riscaldamento ({open_labels})"
                if zone.window_timer_until is not None
                else f"-> off, promemoria finestra ancora aperta su {zone.name} ({open_labels})"
            )
            alerts.append(
                (
                    key,
                    NOTIFY_LEVEL_WARNING,
                    zone.climate_entity_id,
                    msg,
                    self._coord.notify_warning_repeat_minutes,
                )
            )
        return alerts

    def _collect_active_repeat_alerts(
        self,
    ) -> list[tuple[str, str, str | None, str, int]]:
        """Build active (key, level, entity_id, action_desc, interval_min) alert tuples."""
        builders = (
            self._build_problem_alert,
            self._build_manual_safety_alert,
            self._build_cooldown_fallback_alert,
        )
        active = [alert for build in builders if (alert := build()) is not None]
        active.extend(self._collect_window_alerts())
        return active

    @callback
    def _schedule_repeat_check(
        self,
        now: datetime,
        active_alerts: list[tuple[str, str, str | None, str, int]],
    ) -> None:
        """Schedule timer for the next due repeat notification, or cancel if none apply."""
        if self._coord._unsub_repeat_timer:
            self._coord._unsub_repeat_timer()
            self._coord._unsub_repeat_timer = None

        if (
            self._coord._is_stopping
            or self._coord.hass.is_stopping
            or not self._coord.notify_repeat_enabled
            or not self._coord.notify_service
        ):
            return

        earliest_due: datetime | None = None
        for key, level, _, _, interval_min in active_alerts:
            if interval_min <= 0 or not self._should_notify(level):
                continue
            last_sent = self._coord._active_alert_last_sent.get(key, now)
            due = last_sent + timedelta(minutes=interval_min)
            if earliest_due is None or due < earliest_due:
                earliest_due = due

        if earliest_due is None:
            return

        delay = max(1.0, (earliest_due - now).total_seconds())

        @callback
        def _on_repeat_due(_now: datetime) -> None:
            self._coord._unsub_repeat_timer = None
            if not self._coord._is_stopping and not self._coord.hass.is_stopping:
                self._coord.hass.async_create_task(self._coord.async_evaluate())

        self._coord._unsub_repeat_timer = async_call_later(
            self._coord.hass, delay, _on_repeat_due
        )

    async def process_repeat_notifications(self, now: datetime) -> None:
        """Re-send persistent Error/Warning alerts at configured intervals until resolved."""
        active_alerts = self._collect_active_repeat_alerts()
        for key, level, entity_id, action_desc, interval_min in active_alerts:
            last_sent = self._coord._active_alert_last_sent.setdefault(key, now)
            if (
                self._coord.notify_repeat_enabled
                and interval_min > 0
                and self._should_notify(level)
                and (now - last_sent) >= timedelta(minutes=interval_min)
            ):
                self._coord._active_alert_last_sent[key] = now
                await self._async_notify(level, entity_id, action_desc)

        self._schedule_repeat_check(now, active_alerts)

    async def emit_problem_logbook_entries(
        self,
        newly_unavailable: list[str],
        newly_restored: list[str],
        eval_ctx: Context,
        now: datetime | None = None,
    ) -> None:
        """Record Logbook and notification entries when entities become unavailable or restored."""
        ts = now or dt_util.utcnow()
        if newly_unavailable:
            unavail_names = ", ".join(
                self.friendly_entity_label(eid) for eid in newly_unavailable
            )
            unavail_ids = ", ".join(newly_unavailable)
            await self.async_record_action(
                entity_id=self._coord.problem_binary_sensor_entity_id,
                action_desc=f"-> on, dispositivo indisponibile: {unavail_names} ({unavail_ids})",
                context=eval_ctx,
                level=NOTIFY_LEVEL_ERROR,
            )
            self.mark_alert_sent("problem", ts)
            for eid in newly_unavailable:
                st = self._coord.hass.states.get(eid)
                cause_ctx = self._coord._unavail_cause_contexts.get(eid) or (
                    st.context if st is not None else eval_ctx
                )
                self._fire_logbook_entry(
                    entity_id=eid,
                    message=f"entità indisponibile ({self.friendly_entity_label(eid)})",
                    context=cause_ctx,
                )

        if newly_restored:
            restored_names = ", ".join(
                self.friendly_entity_label(eid) for eid in newly_restored
            )
            restored_ids = ", ".join(newly_restored)
            await self.async_record_action(
                entity_id=self._coord.problem_binary_sensor_entity_id,
                action_desc=f"-> off, problema risolto: {restored_names} ({restored_ids})",
                context=eval_ctx,
                level=NOTIFY_LEVEL_RECOVERY,
            )
            for eid in newly_restored:
                st = self._coord.hass.states.get(eid)
                self._fire_logbook_entry(
                    entity_id=eid,
                    message=f"entità ripristinata ({self.friendly_entity_label(eid)})",
                    context=st.context if st is not None else eval_ctx,
                )

        if not self._coord.problem_detected:
            self.clear_alert("problem")
