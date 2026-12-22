"""Generator Lifecycle Estimation (Watt & Timer fallback) and Manual Ignition Safety."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    GENERATOR_PHASE_LABELS,
    NOTIFY_LEVEL_DEBUG,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_WARNING,
    GeneratorPhase,
)
from .models import ZoneRuntimeState, fmt_temp


class GeneratorLifecycleHostProtocol(Protocol):
    """Typed coordinator contract required by GeneratorLifecycleManager."""

    hass: HomeAssistant
    heater_entity: str
    zones: dict[str, ZoneRuntimeState]
    cooldown_enabled: bool
    cooldown_minutes: int
    cooldown_zone_id: str | None
    in_cooldown: bool
    cooldown_started_at: datetime | None
    cooldown_until: datetime | None
    _was_heating: bool
    _cooldown_fallback_warned: bool
    power_sensor: str | None
    use_power_sensor: bool
    power_threshold_watt: float
    power_grace_seconds: int
    current_power_watt: float | None
    manual_safety_enabled: bool
    manual_safety_zone_id: str | None
    manual_safety_active: bool
    _was_manual_safety_active: bool
    generator_phase: GeneratorPhase
    _unsub_cooldown_timer: Callable[[], None] | None
    _unsub_grace_timer: Callable[[], None] | None

    def get_zone_name(self, zone_id: str | None) -> str | None: ...

    def mark_alert_sent(self, alert_key: str, when: datetime) -> None: ...

    def clear_alert(self, alert_key: str) -> None: ...

    async def async_record_action(
        self,
        entity_id: str | None,
        action_desc: str,
        context: Context | None = None,
        level: str = NOTIFY_LEVEL_DEBUG,
        tag: str | None = None,
    ) -> Context: ...

    async def async_evaluate(self) -> None: ...


class GeneratorLifecycleManager:
    """Estimates generator lifecycle phase (Off, Starting, Running, Cooldown, Manual Override)."""

    def __init__(self, coord: GeneratorLifecycleHostProtocol) -> None:
        self._coord = coord

    @property
    def generator_phase_label(self) -> str:
        """Return localized Italian label for the current estimated generator phase."""
        return GENERATOR_PHASE_LABELS.get(self._coord.generator_phase, "Spento")

    @property
    def cooldown_remaining_minutes(self) -> int:
        """Return remaining minutes of fallback cooldown timer when active."""
        if not self._coord.in_cooldown or not self._coord.cooldown_until:
            return 0
        now = dt_util.utcnow()
        if now >= self._coord.cooldown_until:
            return 0
        delta = self._coord.cooldown_until - now
        return max(1, int((delta.total_seconds() + 59) // 60))

    def _cancel_cooldown_timer_only(self) -> None:
        """Cancel running shutdown timer without exiting cooldown phase."""
        if self._coord._unsub_cooldown_timer:
            self._coord._unsub_cooldown_timer()
            self._coord._unsub_cooldown_timer = None
        self._coord.cooldown_until = None

    def _arm_cooldown_timer(self, now: datetime) -> None:
        """Arm the shutdown timer for cooldown_minutes from now."""
        self._cancel_cooldown_timer_only()
        if self._coord.cooldown_minutes <= 0:
            return
        self._coord.cooldown_until = now + timedelta(
            minutes=self._coord.cooldown_minutes
        )

        @callback
        def _on_cooldown_timer_expired(_now: datetime) -> None:
            self._coord._unsub_cooldown_timer = None
            self._coord.hass.async_create_task(self._coord.async_evaluate())

        self._coord._unsub_cooldown_timer = async_call_later(
            self._coord.hass,
            self._coord.cooldown_minutes * 60,
            _on_cooldown_timer_expired,
        )

    def _start_cooldown(
        self, now: datetime | None = None, wait_for_watt_drop: bool = False
    ) -> None:
        """Start heat dissipation phase (wait < threshold first when Watt sensor active, else start timer)."""
        self.cancel_cooldown()
        current_now = now or dt_util.utcnow()
        self._coord.in_cooldown = True
        self._coord.cooldown_started_at = current_now
        self._coord._cooldown_fallback_warned = False

        if not wait_for_watt_drop:
            self._arm_cooldown_timer(current_now)

        grace = max(5, self._coord.power_grace_seconds)

        @callback
        def _on_grace_expired(_now: datetime) -> None:
            self._coord._unsub_grace_timer = None
            self._coord.hass.async_create_task(self._coord.async_evaluate())

        self._coord._unsub_grace_timer = async_call_later(
            self._coord.hass, grace, _on_grace_expired
        )

    def restore_cooldown_state(
        self,
        started_at: datetime,
        cooldown_until: datetime | None,
        cooldown_zone_id: str | None,
    ) -> None:
        """Restore an interrupted heat dissipation cycle after reload/restart."""
        now = dt_util.utcnow()
        if cooldown_until is not None and now >= cooldown_until:
            return
        if cooldown_until is None and (now - started_at) > timedelta(hours=6):
            return
        self.cancel_cooldown()
        self._coord.in_cooldown = True
        self._coord.cooldown_started_at = started_at
        if cooldown_zone_id and cooldown_zone_id in self._coord.zones:
            self._coord.cooldown_zone_id = cooldown_zone_id
        if cooldown_until is not None:
            remaining_sec = max(1.0, (cooldown_until - now).total_seconds())
            self._coord.cooldown_until = cooldown_until

            @callback
            def _on_restored_timer_expired(_now: datetime) -> None:
                self._coord._unsub_cooldown_timer = None
                self._coord.hass.async_create_task(self._coord.async_evaluate())

            self._coord._unsub_cooldown_timer = async_call_later(
                self._coord.hass, remaining_sec, _on_restored_timer_expired
            )

    def cancel_cooldown(self) -> None:
        """Cancel active cooldown phase and timers."""
        if self._coord._unsub_cooldown_timer:
            self._coord._unsub_cooldown_timer()
            self._coord._unsub_cooldown_timer = None
        if self._coord._unsub_grace_timer:
            self._coord._unsub_grace_timer()
            self._coord._unsub_grace_timer = None
        self._coord.in_cooldown = False
        self._coord.cooldown_started_at = None
        self._coord.cooldown_until = None
        self._coord._cooldown_fallback_warned = False

    async def evaluate_cooldown(
        self,
        any_heating: bool,
        use_watt_for_cooldown: bool,
        power_sensor_available: bool,
        now: datetime,
        trigger_ctx: Context | None,
    ) -> str | None:
        """Manage heat dissipation phase (Watt lifecycle primary, timer fallback)."""
        if not self._coord.cooldown_enabled or any_heating:
            self._coord._was_heating = any_heating
            if self._coord.in_cooldown:
                self.cancel_cooldown()
            return None

        if self._coord._was_heating:
            self._coord._was_heating = False
            wait_for_watt_drop = use_watt_for_cooldown and power_sensor_available
            self._start_cooldown(now, wait_for_watt_drop=wait_for_watt_drop)
            cooldown_zone_name = (
                self._coord.get_zone_name(self._coord.cooldown_zone_id) or ""
            )
            await self._coord.async_record_action(
                entity_id=self._coord.heater_entity,
                action_desc=(
                    f"-> smaltimento calore, avvio smaltimento su "
                    f"{cooldown_zone_name} ({self._coord.cooldown_minutes} min)"
                ),
                context=trigger_ctx,
                level=NOTIFY_LEVEL_INFO,
            )

        if (
            not self._coord.in_cooldown
            or self._coord.cooldown_zone_id not in self._coord.zones
        ):
            return None

        if use_watt_for_cooldown and power_sensor_available:
            return await self._async_check_power_cooldown(now, trigger_ctx)
        return await self._async_check_timer_cooldown(
            use_watt_for_cooldown, power_sensor_available, now, trigger_ctx
        )

    async def _async_check_power_cooldown(
        self, now: datetime, trigger_ctx: Context | None
    ) -> str | None:
        """Wait for Watt < threshold, reset timer if Watts rise again, and close after cooldown_minutes."""
        in_initial_grace = (
            self._coord.cooldown_started_at is not None
            and (now - self._coord.cooldown_started_at).total_seconds()
            < max(5, self._coord.power_grace_seconds)
        )
        above_threshold = (
            self._coord.current_power_watt is not None
            and self._coord.current_power_watt >= self._coord.power_threshold_watt
        )
        if above_threshold or in_initial_grace:
            self._cancel_cooldown_timer_only()
            self._coord._cooldown_fallback_warned = False
            return "power"

        if self._coord.cooldown_until is None and self._coord.cooldown_minutes > 0:
            self._arm_cooldown_timer(now)
            return "power"

        if self._coord.cooldown_until is not None and now < self._coord.cooldown_until:
            return "power"

        self.cancel_cooldown()
        await self._coord.async_record_action(
            entity_id=self._coord.heater_entity,
            action_desc=(
                f"-> spento, fine smaltimento calore ({fmt_temp(self._coord.current_power_watt)}W "
                f"< {fmt_temp(self._coord.power_threshold_watt)}W per {self._coord.cooldown_minutes} min)"
            ),
            context=trigger_ctx,
            level=NOTIFY_LEVEL_INFO,
        )
        return None

    async def _async_check_timer_cooldown(
        self,
        use_watt_for_cooldown: bool,
        power_sensor_available: bool,
        now: datetime,
        trigger_ctx: Context | None,
    ) -> str | None:
        """Evaluate timer-based cooldown (or fallback when power sensor is offline)."""
        if (
            use_watt_for_cooldown
            and not power_sensor_available
            and not self._coord._cooldown_fallback_warned
        ):
            self._coord._cooldown_fallback_warned = True
            await self._coord.async_record_action(
                entity_id=self._coord.power_sensor,
                action_desc=(
                    "-> indisponibile, attivo timer fallback smaltimento "
                    f"({self._coord.cooldown_minutes} min)"
                ),
                context=trigger_ctx,
                level=NOTIFY_LEVEL_WARNING,
                tag="szh-cooldown-fallback",
            )
            self._coord.mark_alert_sent("cooldown_fallback", now)

        if self._coord.cooldown_until is None and self._coord.cooldown_minutes > 0:
            self._arm_cooldown_timer(now)

        if self._coord.cooldown_until is not None and now < self._coord.cooldown_until:
            return "timer"

        self.cancel_cooldown()
        await self._coord.async_record_action(
            entity_id=self._coord.heater_entity,
            action_desc=(
                "-> spento, fine smaltimento calore "
                f"(scaduto timer {self._coord.cooldown_minutes} min)"
            ),
            context=trigger_ctx,
            level=NOTIFY_LEVEL_INFO,
        )
        return None

    async def evaluate_manual_safety(
        self,
        any_heating: bool,
        cooldown_mode: str | None,
        power_sensor_available: bool,
        trigger_ctx: Context | None,
    ) -> None:
        """Evaluate Manual Ignition Detection (> threshold W while thermostats are idle)."""
        now = dt_util.utcnow()
        power_sensor_configured = bool(
            self._coord.use_power_sensor and self._coord.power_sensor
        )
        power_above_threshold = (
            self._coord.manual_safety_enabled
            and power_sensor_configured
            and power_sensor_available
            and self._coord.current_power_watt is not None
            and self._coord.current_power_watt >= self._coord.power_threshold_watt
        )
        self._coord.manual_safety_active = (
            not any_heating
            and cooldown_mode is None
            and power_above_threshold
            and self._coord.manual_safety_zone_id in self._coord.zones
        )

        if (
            self._coord.manual_safety_active
            and not self._coord._was_manual_safety_active
        ):
            safety_zone_name = (
                self._coord.get_zone_name(self._coord.manual_safety_zone_id) or ""
            )
            await self._coord.async_record_action(
                entity_id=self._coord.power_sensor,
                action_desc=(
                    f"-> acceso manualmente, apertura sicurezza {safety_zone_name} "
                    f"({fmt_temp(self._coord.current_power_watt)}W >= "
                    f"{fmt_temp(self._coord.power_threshold_watt)}W)"
                ),
                context=trigger_ctx,
                level=NOTIFY_LEVEL_WARNING,
                tag="szh-manual-safety",
            )
            self._coord.mark_alert_sent("manual_safety", now)
        elif (
            not self._coord.manual_safety_active
            and self._coord._was_manual_safety_active
            and not any_heating
        ):
            self._coord.clear_alert("manual_safety")
            await self._coord.async_record_action(
                entity_id=self._coord.power_sensor,
                action_desc=(
                    "-> spento, fine sicurezza accensione manuale "
                    f"({fmt_temp(self._coord.current_power_watt)}W "
                    f"< {fmt_temp(self._coord.power_threshold_watt)}W)"
                ),
                context=trigger_ctx,
                level=NOTIFY_LEVEL_INFO,
            )
        elif not self._coord.manual_safety_active:
            self._coord.clear_alert("manual_safety")
        self._coord._was_manual_safety_active = self._coord.manual_safety_active

    def update_generator_phase(
        self,
        any_heating: bool,
        cooldown_mode: str | None,
        power_sensor_configured: bool,
        power_sensor_available: bool,
    ) -> GeneratorPhase:
        """Compute the estimated lifecycle phase of the heat generator."""
        use_watt_lifecycle = self._coord.use_power_sensor and power_sensor_configured
        watt_above_threshold = (
            use_watt_lifecycle
            and power_sensor_available
            and self._coord.current_power_watt is not None
            and self._coord.current_power_watt >= self._coord.power_threshold_watt
        )

        if any_heating:
            if use_watt_lifecycle and power_sensor_available:
                self._coord.generator_phase = (
                    GeneratorPhase.RUNNING
                    if watt_above_threshold
                    else GeneratorPhase.STARTING
                )
            else:
                self._coord.generator_phase = GeneratorPhase.RUNNING
        elif cooldown_mode is not None:
            self._coord.generator_phase = GeneratorPhase.STOPPING_COOLDOWN
        elif self._coord.manual_safety_active or watt_above_threshold:
            self._coord.generator_phase = GeneratorPhase.MANUAL_OVERRIDE
        else:
            self._coord.generator_phase = GeneratorPhase.OFF

        return self._coord.generator_phase
