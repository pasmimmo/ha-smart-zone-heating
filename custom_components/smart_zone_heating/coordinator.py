"""Core Coordinator for Smart Zone Heating orchestrating zones, schedule, generator lifecycle, and switches."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_COLD_TOLERANCE,
    CONF_COOLDOWN_ENABLED,
    CONF_COOLDOWN_MINUTES,
    CONF_COOLDOWN_ZONE_ID,
    CONF_EXCLUSIVE_CONTROL,
    CONF_HEATER_ENTITY,
    CONF_HOT_TOLERANCE,
    CONF_LOOKAHEAD_ENABLED,
    CONF_MANUAL_OVERRIDE_MINUTES,
    CONF_MANUAL_SAFETY_ENABLED,
    CONF_MANUAL_SAFETY_ZONE_ID,
    CONF_MASTER_ENABLED,
    CONF_NOTIFY_ERROR_REPEAT_MINUTES,
    CONF_NOTIFY_LEVEL,
    CONF_NOTIFY_REPEAT_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_WARNING_REPEAT_MINUTES,
    CONF_POWER_GRACE_SECONDS,
    CONF_POWER_SENSOR,
    CONF_POWER_THRESHOLD_WATT,
    CONF_PRESET_ID,
    CONF_PRESET_NAME,
    CONF_PRESETS,
    CONF_SCHEDULE_ENABLED,
    CONF_SYSTEM_NAME,
    CONF_TEMP_AWAY,
    CONF_USE_POWER_SENSOR,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_ZONES,
    DEFAULT_COLD_TOLERANCE,
    DEFAULT_COOLDOWN_MINUTES,
    DEFAULT_HOT_TOLERANCE,
    DEFAULT_LOOKAHEAD_ENABLED,
    DEFAULT_MANUAL_OVERRIDE_MINUTES,
    DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES,
    DEFAULT_NOTIFY_LEVEL,
    DEFAULT_NOTIFY_REPEAT_ENABLED,
    DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES,
    DEFAULT_POWER_GRACE_SECONDS,
    DEFAULT_POWER_THRESHOLD_WATT,
    DEFAULT_TEMP_AWAY,
    DOMAIN,
    INTEGRATION_VERSION,
    NOTIFY_LEVEL_DEBUG,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_WARNING,
    PRESET_AWAY,
    STATE_DISABLED,
    STATE_IDLE,
    TEMP_SENSOR_UNAVAILABLE_GRACE_SECONDS,
    WEEKLY_PRESET_OFF,
    GeneratorPhase,
)
from .generator_lifecycle import GeneratorLifecycleManager
from .migration import LEGACY_PRESET_ALIASES
from .models import (
    LOGBOOK_NAME,
    NOTIFY_PREFIX,
    PRESET_NONE,
    ZoneRuntimeState,
    build_default_presets,
    build_default_weekly_schedule,
    fmt_temp,
    normalize_presets,
    normalize_weekly_schedule,
    preset_temp_map,
    resolve_effective_weekly_cell,
    resolve_lookahead_next_hour,
    should_skip_by_lookahead,
    should_start_heating,
    slot_index_for_datetime,
)
from .notifier import NotificationManager
from .repairs import sync_unavailable_repair_issue
from .switch_controller import SwitchController

__all__ = [
    "LOGBOOK_NAME",
    "NOTIFY_PREFIX",
    "SmartZoneConfigEntry",
    "SmartZoneHeatingCoordinator",
    "ZoneRuntimeState",
]


class SmartZoneHeatingCoordinator:
    """Manages multi-zone valves, presets/schedule, generator lifecycle estimation, and SZH logbook/debug."""

    config_entry: SmartZoneConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SmartZoneConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.config_entry = entry
        self._ignore_update_listener_count: int = 0
        self.notifier = NotificationManager(self)
        self.switches = SwitchController(self)
        self.lifecycle = GeneratorLifecycleManager(self)
        data = {**entry.data, **entry.options}

        self.system_name: str = str(
            data.get(CONF_SYSTEM_NAME, "Riscaldamento Casa") or "Riscaldamento Casa"
        )
        self.heater_entity: str = data[CONF_HEATER_ENTITY]
        self.master_enabled: bool = bool(data.get(CONF_MASTER_ENABLED, True))
        self.exclusive_control: bool = bool(data.get(CONF_EXCLUSIVE_CONTROL, False))
        self.cold_tolerance: float = DEFAULT_COLD_TOLERANCE
        self.hot_tolerance: float = DEFAULT_HOT_TOLERANCE
        self.lookahead_enabled: bool = DEFAULT_LOOKAHEAD_ENABLED
        self.manual_override_minutes: int = DEFAULT_MANUAL_OVERRIDE_MINUTES
        self.notify_service: str | None = None
        self.notify_level: str = DEFAULT_NOTIFY_LEVEL
        self.notify_repeat_enabled: bool = DEFAULT_NOTIFY_REPEAT_ENABLED
        self.notify_error_repeat_minutes: int = DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES
        self.notify_warning_repeat_minutes: int = DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES
        self._active_alert_last_sent: dict[str, datetime] = {}
        self._unsub_repeat_timer: Callable[[], None] | None = None
        self._load_general_and_notification_settings(data)
        self.system_state: str = STATE_IDLE

        self.schedule_enabled: bool = bool(data.get(CONF_SCHEDULE_ENABLED, True))
        self.presets: list[dict[str, Any]] = []
        self.preset_temps: dict[str, float] = {}
        self.preset_names: dict[str, str] = {}
        self.temp_away: float = DEFAULT_TEMP_AWAY
        self._load_schedule_settings(data)
        self.global_away_mode: bool = False

        self.zones: dict[str, ZoneRuntimeState] = {}
        self._listeners: list[Callable[[], None]] = []
        self._unsub_state_listener: Callable[[], None] | None = None
        self._unsub_cooldown_timer: Callable[[], None] | None = None
        self._unsub_grace_timer: Callable[[], None] | None = None
        self._unsub_startup_grace: Callable[[], None] | None = None
        self._unsub_unavail_confirm: Callable[[], None] | None = None
        self._unsub_periodic_tick: Callable[[], None] | None = None
        self._unsub_window_timers: dict[str, Callable[[], None]] = {}
        self._unsub_override_timers: dict[str, Callable[[], None]] = {}
        self._evaluating: bool = False
        self._eval_pending: bool = False

        self._init_zones(data)
        self._init_runtime_tracking(data)

    def _init_zones(self, data: Mapping[str, Any]) -> None:
        """Build ZoneRuntimeState objects from configuration."""
        for z_cfg in data.get(CONF_ZONES, []):
            z = ZoneRuntimeState(
                z_cfg,
                initial_enabled=self.master_enabled,
                preset_temps=self.preset_temps,
                temp_away=self.temp_away,
            )
            initial_preset = self.get_current_schedule_preset_for_zone(z)
            if (
                self.schedule_enabled
                and z.zone_schedule_enabled
                and initial_preset is not None
            ):
                self._apply_schedule_target_to_zone(z, initial_preset)
                z.last_scheduled_period = initial_preset
            self.zones[z.zone_id] = z

    def _init_runtime_tracking(self, data: Mapping[str, Any]) -> None:
        """Initialize cooldown, Watt safety, unavailability, and timer state."""
        self.cooldown_enabled: bool = True
        self.cooldown_minutes: int = DEFAULT_COOLDOWN_MINUTES
        self.cooldown_zone_id: str | None = None
        self.in_cooldown: bool = False
        self.cooldown_started_at: datetime | None = None
        self.cooldown_until: datetime | None = None
        self._was_heating: bool = False
        self._cooldown_fallback_warned: bool = False

        self.power_sensor: str | None = None
        self.use_power_sensor: bool = False
        self.power_threshold_watt: float = DEFAULT_POWER_THRESHOLD_WATT
        self.power_grace_seconds: int = DEFAULT_POWER_GRACE_SECONDS
        self.manual_safety_enabled: bool = False
        self.use_separate_manual_zone: bool = False
        self.manual_safety_zone_id: str | None = None
        self._load_advanced_settings(data)

        self.current_power_watt: float | None = None
        self.manual_safety_active: bool = False
        self._was_manual_safety_active: bool = False
        self.generator_phase: GeneratorPhase = GeneratorPhase.OFF

        self.unavailable_entities: list[str] = []
        self.problem_detected: bool = False
        self._prev_unavailable_set: set[str] = set()
        self._unavail_first_seen: dict[str, datetime] = {}
        self._unavail_cause_contexts: dict[str, Context] = {}
        self.problem_binary_sensor_entity_id: str | None = None
        self._repair_issue_active: bool = False
        self._startup_grace_until: datetime | None = dt_util.utcnow() + timedelta(
            seconds=45
        )
        self._is_stopping: bool = False

        self._last_desired_switch_state: dict[str, bool] = {}
        self._pending_switch_cmd: dict[str, tuple[bool, datetime]] = {}
        self._last_trigger_context: Context | None = None
        self.current_eval_context: Context | None = None

    def _load_general_and_notification_settings(self, data: Mapping[str, Any]) -> None:
        """Load system name, cold/hot tolerances, and notification settings from configuration."""
        if raw_name := str(data.get(CONF_SYSTEM_NAME, "") or "").strip():
            self.system_name = raw_name
        self.cold_tolerance = float(
            data.get(CONF_COLD_TOLERANCE, DEFAULT_COLD_TOLERANCE)
        )
        self.hot_tolerance = float(
            data.get(CONF_HOT_TOLERANCE, DEFAULT_HOT_TOLERANCE)
        )
        self.lookahead_enabled = bool(
            data.get(CONF_LOOKAHEAD_ENABLED, DEFAULT_LOOKAHEAD_ENABLED)
        )
        self.manual_override_minutes = max(
            0,
            int(
                data.get(
                    CONF_MANUAL_OVERRIDE_MINUTES,
                    DEFAULT_MANUAL_OVERRIDE_MINUTES,
                )
            ),
        )
        raw_notify = data.get(CONF_NOTIFY_SERVICE) or None
        if raw_notify and raw_notify != "none":
            self.notify_service = str(raw_notify)
        else:
            self.notify_service = None
        self.notify_level = str(data.get(CONF_NOTIFY_LEVEL, DEFAULT_NOTIFY_LEVEL))
        self.notify_repeat_enabled = bool(
            data.get(CONF_NOTIFY_REPEAT_ENABLED, DEFAULT_NOTIFY_REPEAT_ENABLED)
        )
        self.notify_error_repeat_minutes = max(
            0,
            int(
                data.get(
                    CONF_NOTIFY_ERROR_REPEAT_MINUTES,
                    DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES,
                )
            ),
        )
        self.notify_warning_repeat_minutes = max(
            0,
            int(
                data.get(
                    CONF_NOTIFY_WARNING_REPEAT_MINUTES,
                    DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES,
                )
            ),
        )

    def _load_schedule_settings(self, data: Mapping[str, Any]) -> None:
        """Load global schedule flag, dynamic presets (1..10), and global Away temperature."""
        self.schedule_enabled = bool(data.get(CONF_SCHEDULE_ENABLED, True))
        raw_presets = data.get(CONF_PRESETS)
        self.presets = (
            normalize_presets(raw_presets)
            if raw_presets is not None
            else build_default_presets()
        )
        self.preset_temps = preset_temp_map(self.presets)
        self.preset_names = {
            str(preset[CONF_PRESET_ID]): str(preset[CONF_PRESET_NAME])
            for preset in self.presets
        }
        self.temp_away = float(data.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY))

    def _load_advanced_settings(self, data: Mapping[str, Any]) -> None:
        """Load heater, exclusive control, cooldown, power threshold, and manual safety settings from config."""
        first_zone_id = next(iter(self.zones), None)
        if CONF_HEATER_ENTITY in data:
            self.heater_entity = data[CONF_HEATER_ENTITY]
        self.exclusive_control = bool(data.get(CONF_EXCLUSIVE_CONTROL, False))
        self.cooldown_enabled = bool(data.get(CONF_COOLDOWN_ENABLED, True))
        self.cooldown_minutes = int(
            data.get(CONF_COOLDOWN_MINUTES, DEFAULT_COOLDOWN_MINUTES)
        )
        self.cooldown_zone_id = data.get(CONF_COOLDOWN_ZONE_ID) or first_zone_id

        self.power_sensor = data.get(CONF_POWER_SENSOR) or None
        self.use_power_sensor = bool(
            data.get(CONF_USE_POWER_SENSOR, bool(self.power_sensor))
        )
        self.power_threshold_watt = float(
            data.get(CONF_POWER_THRESHOLD_WATT, DEFAULT_POWER_THRESHOLD_WATT)
        )
        self.power_grace_seconds = int(
            data.get(CONF_POWER_GRACE_SECONDS, DEFAULT_POWER_GRACE_SECONDS)
        )
        self.manual_safety_enabled = bool(
            data.get(CONF_MANUAL_SAFETY_ENABLED, bool(self.power_sensor))
        )
        manual_zone = data.get(CONF_MANUAL_SAFETY_ZONE_ID)
        use_sep_raw = data.get(CONF_USE_SEPARATE_MANUAL_ZONE)
        self.use_separate_manual_zone = (
            bool(use_sep_raw)
            if use_sep_raw is not None
            else bool(manual_zone and manual_zone != self.cooldown_zone_id)
        )
        if self.use_separate_manual_zone:
            self.manual_safety_zone_id = (
                manual_zone or self.cooldown_zone_id or first_zone_id
            )
        else:
            self.manual_safety_zone_id = (
                manual_zone
                if manual_zone and use_sep_raw is None
                else (self.cooldown_zone_id or first_zone_id)
            )

    def _sync_zones_from_options(self, data: Mapping[str, Any]) -> None:
        """Synchronize zone runtime state and preset fallbacks after options updates."""
        zones_cfg_by_id = {
            z_cfg["zone_id"]: z_cfg
            for z_cfg in data.get(CONF_ZONES, [])
            if isinstance(z_cfg, Mapping) and "zone_id" in z_cfg
        }
        valid_modes = (*self.preset_ids, PRESET_AWAY, PRESET_NONE)
        for zone_id, zone in self.zones.items():
            if zone_id in zones_cfg_by_id:
                zone.update_from_config(
                    dict(zones_cfg_by_id[zone_id]),
                    preset_temps=self.preset_temps,
                    temp_away=self.temp_away,
                )
            else:
                zone.sync_global_presets(self.preset_temps, self.temp_away)
            if zone.preset_mode not in valid_modes:
                zone.last_scheduled_period = None
                if not (self.schedule_enabled and zone.zone_schedule_enabled):
                    zone.apply_preset(self.default_preset_id)

    @callback
    def apply_options_in_place(self, data: Mapping[str, Any]) -> None:
        """Immediately apply updated OptionsFlow settings to the running coordinator."""
        self._load_general_and_notification_settings(data)
        self._load_schedule_settings(data)
        self._load_advanced_settings(data)
        if not self.cooldown_enabled and self.in_cooldown:
            self.lifecycle.cancel_cooldown()
        if not self.use_power_sensor:
            self.current_power_watt = None
            self.manual_safety_active = False
            self._was_manual_safety_active = False
        self._sync_zones_from_options(data)
        self._resync_override_timers()
        if not self._is_stopping and not self.hass.is_stopping:
            self.apply_exclusive_control_visibility()
            self.apply_dynamic_config_visibility()
            self._resubscribe_listeners()
            self.hass.async_create_task(self.async_evaluate())

    @property
    def generator_phase_label(self) -> str:
        """Return localized Italian label for the current estimated generator phase."""
        return self.lifecycle.generator_phase_label

    @property
    def cooldown_remaining_minutes(self) -> int:
        """Return remaining minutes of fallback cooldown timer when active."""
        return self.lifecycle.cooldown_remaining_minutes

    def friendly_entity_label(self, entity_id: str | None) -> str:
        """Return human-friendly label for an entity_id."""
        return self.notifier.friendly_entity_label(entity_id)

    async def async_record_action(
        self,
        entity_id: str | None,
        action_desc: str,
        context: Context | None = None,
        level: str = NOTIFY_LEVEL_DEBUG,
        tag: str | None = None,
    ) -> Context:
        """Record an action in Home Assistant Logbook and configured notify.* service."""
        return await self.notifier.async_record_action(
            entity_id=entity_id,
            action_desc=action_desc,
            context=context,
            level=level,
            tag=tag,
        )

    def mark_alert_sent(self, alert_key: str, when: datetime) -> None:
        """Record timestamp of latest repeat notification for an alert key."""
        self.notifier.mark_alert_sent(alert_key, when)

    def clear_alert(self, alert_key: str) -> None:
        """Clear repeat notification tracking for a resolved alert key."""
        self.notifier.clear_alert(alert_key)

    @callback
    def apply_dynamic_config_visibility(self) -> None:
        """Show/hide dynamic per-zone window binary sensor entities."""
        self.switches.apply_dynamic_config_visibility()

    @callback
    def apply_exclusive_control_visibility(self, force_unhide: bool = False) -> None:
        """Show/hide managed physical switch entities based on exclusive_control."""
        self.switches.apply_exclusive_control_visibility(force_unhide=force_unhide)

    async def async_set_exclusive_control(
        self, enabled: bool, entity_id: str | None = None, context: Context | None = None
    ) -> None:
        """Toggle exclusive physical switch control."""
        await self.switches.async_set_exclusive_control(
            enabled, entity_id=entity_id, context=context
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return DeviceInfo so all entities are grouped under a single Device."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=self.system_name,
            manufacturer="Smart Zone Heating",
            model="Multi-Zone Heating Controller",
            sw_version=INTEGRATION_VERSION,
        )

    @callback
    def consume_internal_update_flag(self) -> bool:
        """Return True and decrement counter if the config entry update was triggered internally by an entity."""
        if self._ignore_update_listener_count > 0:
            self._ignore_update_listener_count -= 1
            return True
        return False

    @callback
    def persist_config_option(self, key: str, value: Any) -> None:
        """Persist a configuration option into entry.data / entry.options without triggering a full reload."""
        new_data = {**self.entry.data, key: value}
        new_options = {**self.entry.options}
        if key in new_options:
            new_options[key] = value
        self._ignore_update_listener_count += 1
        changed = self.hass.config_entries.async_update_entry(
            self.entry, data=new_data, options=new_options
        )
        if not changed and self._ignore_update_listener_count > 0:
            self._ignore_update_listener_count -= 1

    @callback
    def persist_zones_config(self) -> None:
        """Persist current zone configurations (sensors and preset temperatures) into entry data."""
        zones_cfg = [z.to_config_dict() for z in self.zones.values()]
        self.persist_config_option(CONF_ZONES, zones_cfg)

    async def async_set_master_enabled(
        self, enabled: bool, entity_id: str | None = None, context: Context | None = None
    ) -> None:
        """Turn all zone thermostats ON (HEAT) or OFF via the master switch."""
        self.master_enabled = enabled
        self.persist_config_option(CONF_MASTER_ENABLED, enabled)
        self._last_trigger_context = context
        for zone in self.zones.values():
            zone.schedule_paused_hvac = False
            if not enabled:
                self._cancel_window_timer(zone)
                self.cancel_manual_override(zone)
                zone.hvac_mode_enabled = False
                zone.window_paused_hvac = False
            elif self.has_open_window(zone):
                zone.hvac_mode_enabled = False
                zone.window_paused_hvac = True
                zone.window_inhibited = True
            else:
                zone.hvac_mode_enabled = True
        self._sync_master_and_away_flags()
        self.current_eval_context = context
        self._notify_listeners()
        self.current_eval_context = None

        state_str = "on" if enabled else "off"
        hvac_str = "heat" if enabled else "off"
        await self.async_record_action(
            entity_id=entity_id,
            action_desc=f"-> {state_str}, tutti i termostati -> {hvac_str}",
            context=context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.async_evaluate()

    @property
    def preset_ids(self) -> list[str]:
        """Return ordered list of active global preset IDs."""
        return [str(p[CONF_PRESET_ID]) for p in self.presets]

    @property
    def default_preset_id(self) -> str:
        """Return the primary default global preset ID."""
        return self.preset_ids[0] if self.preset_ids else WEEKLY_PRESET_OFF

    def get_preset_name(self, preset_id: str) -> str:
        """Return custom display name for a global preset ID."""
        return self.preset_names.get(preset_id, preset_id)

    def get_preset_temp(self, preset_id: str) -> float | None:
        """Return configured target temperature for a preset ID or Away."""
        if preset_id == PRESET_AWAY:
            return self.temp_away
        return self.preset_temps.get(preset_id)

    def get_preset_label(self, preset: str) -> str:
        """Return human-readable label for a canonical preset key."""
        if preset == PRESET_NONE:
            return "Nessuno"
        if preset == PRESET_AWAY:
            return "Fuori Casa"
        if preset == WEEKLY_PRESET_OFF:
            return "Spento"
        return self.get_preset_name(preset)

    def resolve_preset_key(self, raw_preset: str | None) -> str | None:
        """Resolve a display name or canonical preset key into its canonical preset key."""
        if not raw_preset:
            return None
        lowered = raw_preset.strip().lower()
        special_aliases = {
            PRESET_NONE: PRESET_NONE,
            "nessuno": PRESET_NONE,
            "none": PRESET_NONE,
            PRESET_AWAY: PRESET_AWAY,
            "fuori casa": PRESET_AWAY,
        }
        if lowered in special_aliases:
            return special_aliases[lowered]
        if lowered in self.preset_temps:
            return lowered
        for pid, name in self.preset_names.items():
            if name.strip().lower() == lowered:
                return pid
        legacy_pid = LEGACY_PRESET_ALIASES.get(lowered)
        return legacy_pid if legacy_pid and legacy_pid in self.preset_temps else None

    def _get_weekly_schedule_value(
        self, zone: ZoneRuntimeState, local_now: datetime
    ) -> str | None:
        """Resolve current active value from a zone's 7x48 weekly grid."""
        day_key, slot_idx = slot_index_for_datetime(local_now)
        return resolve_effective_weekly_cell(
            zone.weekly_schedule,
            day_key,
            slot_idx,
            self.preset_temps,
        )

    def get_effective_weekly_schedule(
        self, zone: ZoneRuntimeState
    ) -> dict[str, list[str]]:
        """Return the zone's normalized 7x48 weekly schedule matrix."""
        return {day: list(slots) for day, slots in zone.weekly_schedule.items()}

    def get_current_schedule_preset_for_zone(
        self, zone: ZoneRuntimeState | None = None
    ) -> str | None:
        """Return the active preset/away/off value from the zone's weekly matrix."""
        if zone is None:
            return self.default_preset_id
        return self._get_weekly_schedule_value(zone, dt_util.now()) or self.default_preset_id

    def get_current_schedule_preset(self) -> str:
        """Return current fallback global preset ID."""
        return self.default_preset_id

    async def async_set_schedule_enabled(
        self, enabled: bool, entity_id: str | None = None, context: Context | None = None
    ) -> None:
        """Enable or disable the automatic weekly preset schedule."""
        self.schedule_enabled = enabled
        self.persist_config_option(CONF_SCHEDULE_ENABLED, enabled)
        if enabled:
            for zone in self.zones.values():
                zone.last_scheduled_period = None
        self._last_trigger_context = context
        self.apply_dynamic_config_visibility()
        self._notify_listeners()
        state_str = "on" if enabled else "off"
        detail = (
            "programmazione oraria attiva"
            if enabled
            else "programmazione oraria disattivata"
        )
        await self.async_record_action(
            entity_id=entity_id,
            action_desc=f"-> {state_str}, {detail}",
            context=context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.async_evaluate()

    async def async_set_zone_weekly_schedule(
        self,
        zone_id: str,
        weekly_schedule: dict[str, Any] | None,
        apply_to_all: bool = False,
        context: Context | None = None,
    ) -> None:
        """Update and persist one zone's (or all zones') 7x48 weekly schedule without reload."""
        if zone_id not in self.zones:
            return
        is_reset = weekly_schedule is None
        normalized = (
            build_default_weekly_schedule(self.preset_ids)
            if is_reset
            else (
                normalize_weekly_schedule(
                    weekly_schedule,
                    self.preset_ids,
                    fallback=self.default_preset_id,
                )
                or build_default_weekly_schedule(self.preset_ids)
            )
        )
        targets = (
            list(self.zones.values()) if apply_to_all else [self.zones[zone_id]]
        )
        for z in targets:
            z.weekly_schedule = {day: list(slots) for day, slots in normalized.items()}
            z.last_scheduled_period = None
        self.persist_zones_config()
        self._last_trigger_context = context
        target_names = ", ".join(z.name for z in targets)
        action = (
            "ripristino programmazione base"
            if is_reset
            else "programmazione settimanale aggiornata"
        )
        await self.async_record_action(
            entity_id=None,
            action_desc=f"-> {action} ({target_names})",
            context=context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.async_evaluate()

    async def async_set_zone_schedule_enabled(
        self,
        zone_id: str,
        enabled: bool,
        context: Context | None = None,
    ) -> None:
        """Toggle automatic schedule for a single zone without reloading the integration."""
        if zone_id not in self.zones:
            return
        zone = self.zones[zone_id]
        zone.zone_schedule_enabled = enabled
        if enabled:
            zone.last_scheduled_period = None
        self.persist_zones_config()
        self._last_trigger_context = context
        state_str = "on" if enabled else "off"
        await self.async_record_action(
            entity_id=zone.climate_entity_id,
            action_desc=f"-> {state_str}, programmazione oraria ({zone.name})",
            context=context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.async_evaluate()

    def get_zone_id_by_name(self, zone_name: str) -> str | None:
        """Find a zone_id from its friendly name."""
        for z_id, zone in self.zones.items():
            if zone.name == zone_name:
                return z_id
        return None

    def get_zone_name(self, zone_id: str | None) -> str | None:
        """Return friendly name for a zone_id."""
        if zone_id and zone_id in self.zones:
            return self.zones[zone_id].name
        return None

    def async_add_listener(
        self, update_callback: Callable[[], None]
    ) -> Callable[[], None]:
        """Register an entity callback to be notified on updates."""
        self._listeners.append(update_callback)

        def _remove() -> None:
            if update_callback in self._listeners:
                self._listeners.remove(update_callback)

        return _remove

    @callback
    def _notify_listeners(self) -> None:
        for listener in self._listeners.copy():
            listener()

    @callback
    def start_post_boot_grace(self, seconds: int = 30) -> None:
        """Start or refresh the post-boot grace timer so slow integrations can finish initializing."""
        if self._unsub_startup_grace:
            self._unsub_startup_grace()
            self._unsub_startup_grace = None
        if self._startup_grace_until is None:
            return
        self._startup_grace_until = dt_util.utcnow() + timedelta(seconds=seconds)

        @callback
        def _on_startup_grace_expired(_now: datetime) -> None:
            self._unsub_startup_grace = None
            self._startup_grace_until = None
            self.hass.async_create_task(self.async_evaluate())

        self._unsub_startup_grace = async_call_later(
            self.hass, seconds, _on_startup_grace_expired
        )

    async def async_start(self) -> None:
        """Start tracking entities, apply visibility rules, and evaluate initial state."""
        self.apply_exclusive_control_visibility()
        self.apply_dynamic_config_visibility()
        self._resubscribe_listeners()
        self.start_post_boot_grace(30)
        self._unsub_periodic_tick = async_track_time_interval(
            self.hass,
            self._async_periodic_tick,
            timedelta(seconds=30),
        )
        await self.async_evaluate()

    @callback
    def _resubscribe_listeners(self) -> None:
        """Subscribe to state changes of configured temperature sensors, power sensor, and switches."""
        if self._unsub_state_listener:
            self._unsub_state_listener()
            self._unsub_state_listener = None

        tracked_entities: set[str] = {self.heater_entity}
        if self.use_power_sensor and self.power_sensor:
            tracked_entities.add(self.power_sensor)
        for zone in self.zones.values():
            tracked_entities.add(zone.valve_entity)
            if zone.temp_sensor:
                tracked_entities.add(zone.temp_sensor)
            for window_eid in zone.window_sensors:
                if window_eid:
                    tracked_entities.add(window_eid)

        self._unsub_state_listener = async_track_state_change_event(
            self.hass,
            tracked_entities,
            self._async_on_state_change,
        )

    def stop(self) -> None:
        """Clean up listeners on unload or Home Assistant stop."""
        self._is_stopping = True
        for unsub_attr in (
            "_unsub_state_listener",
            "_unsub_cooldown_timer",
            "_unsub_grace_timer",
            "_unsub_startup_grace",
            "_unsub_unavail_confirm",
            "_unsub_periodic_tick",
            "_unsub_repeat_timer",
        ):
            unsub = getattr(self, unsub_attr, None)
            if unsub is not None:
                unsub()
                setattr(self, unsub_attr, None)
        for unsub in self._unsub_window_timers.values():
            unsub()
        self._unsub_window_timers.clear()
        for unsub in self._unsub_override_timers.values():
            unsub()
        self._unsub_override_timers.clear()

    def _read_sensor_float(self, entity_id: str | None) -> tuple[float | None, bool]:
        """Read float value from sensor/input_number. Returns (value, is_available)."""
        if not entity_id:
            return None, True
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None, False
        try:
            return float(state.state), True
        except (ValueError, TypeError):
            return None, False

    def _is_entity_on(self, entity_id: str | None) -> bool:
        """Return True if entity exists and its state is STATE_ON."""
        if not entity_id:
            return False
        state = self.hass.states.get(entity_id)
        return state is not None and state.state == STATE_ON

    @property
    def is_heater_on(self) -> bool:
        """Return True if the common heat generator switch is currently ON."""
        return self._is_entity_on(self.heater_entity)

    def is_zone_valve_on(self, zone: ZoneRuntimeState) -> bool:
        """Return True if the given zone's motorized valve switch is currently ON."""
        return self._is_entity_on(zone.valve_entity)

    def has_open_window(self, zone: ZoneRuntimeState) -> bool:
        """Return True if window control is enabled for zone and at least one window is open."""
        if not zone.window_enabled or not zone.window_sensors:
            return False
        return any(self._is_entity_on(eid) for eid in zone.window_sensors)

    def _cancel_window_timer(self, zone: ZoneRuntimeState) -> None:
        """Cancel any active window-open countdown timer for zone."""
        if unsub := self._unsub_window_timers.pop(zone.zone_id, None):
            unsub()
        zone.window_timer_until = None

    @callback
    def cancel_manual_override(self, zone: ZoneRuntimeState) -> None:
        """Cancel temporary manual override timer and metadata for zone."""
        if unsub := self._unsub_override_timers.pop(zone.zone_id, None):
            unsub()
        zone.manual_override_until = None
        zone.manual_override_restore_preset = None

    @callback
    def schedule_manual_override_timer(self, zone: ZoneRuntimeState) -> None:
        """Schedule exact expiration callback for an active zone.manual_override_until."""
        if unsub := self._unsub_override_timers.pop(zone.zone_id, None):
            unsub()
        if zone.manual_override_until is None or self.manual_override_minutes <= 0:
            return
        delay_seconds = max(
            1.0, (zone.manual_override_until - dt_util.utcnow()).total_seconds()
        )

        @callback
        def _on_override_expired(_now: datetime) -> None:
            self._unsub_override_timers.pop(zone.zone_id, None)
            if not self._is_stopping and not self.hass.is_stopping:
                self.hass.async_create_task(self.async_evaluate())

        self._unsub_override_timers[zone.zone_id] = async_call_later(
            self.hass, delay_seconds, _on_override_expired
        )

    @callback
    def start_manual_override(
        self, zone: ZoneRuntimeState, previous_preset: str | None = None
    ) -> None:
        """Start or refresh fixed-duration manual setpoint timer on PRESET_NONE."""
        if previous_preset and previous_preset != PRESET_NONE:
            zone.manual_override_restore_preset = previous_preset
        if self.manual_override_minutes <= 0:
            if unsub := self._unsub_override_timers.pop(zone.zone_id, None):
                unsub()
            zone.manual_override_until = None
            return
        zone.manual_override_until = dt_util.utcnow() + timedelta(
            minutes=self.manual_override_minutes
        )
        self.schedule_manual_override_timer(zone)

    @callback
    def _resync_override_timers(self) -> None:
        """Align active override timers after manual_override_minutes updates."""
        now_utc = dt_util.utcnow()
        for zone in self.zones.values():
            if zone.preset_mode != PRESET_NONE:
                self.cancel_manual_override(zone)
                continue
            if self.manual_override_minutes <= 0:
                if unsub := self._unsub_override_timers.pop(zone.zone_id, None):
                    unsub()
                zone.manual_override_until = None
                continue
            max_until = now_utc + timedelta(minutes=self.manual_override_minutes)
            if zone.manual_override_until is None or zone.manual_override_until > max_until:
                zone.manual_override_until = max_until
            self.schedule_manual_override_timer(zone)

    def _resolve_override_restore_preset(self, zone: ZoneRuntimeState) -> str:
        """Resolve preset to restore once a temporary manual setpoint timer expires."""
        if self.global_away_mode:
            return PRESET_AWAY
        if self.schedule_enabled and zone.zone_schedule_enabled:
            return self.get_current_schedule_preset_for_zone(zone) or self.default_preset_id
        if (
            zone.manual_override_restore_preset
            and zone.get_preset_temp(zone.manual_override_restore_preset) is not None
        ):
            return zone.manual_override_restore_preset
        return self.default_preset_id

    async def _async_check_manual_override_expirations(
        self, now_utc: datetime, eval_ctx: Context
    ) -> None:
        """Restore zones whose timed manual override has expired."""
        if self.manual_override_minutes <= 0:
            return
        expired_zones: list[tuple[ZoneRuntimeState, str]] = []
        for zone in self.zones.values():
            if (
                zone.preset_mode == PRESET_NONE
                and zone.manual_override_until is not None
                and now_utc >= zone.manual_override_until
            ):
                restore_preset = self._resolve_override_restore_preset(zone)
                self._apply_schedule_target_to_zone(zone, restore_preset)
                if self.schedule_enabled and zone.zone_schedule_enabled:
                    zone.last_scheduled_period = restore_preset
                expired_zones.append((zone, restore_preset))

        if not expired_zones:
            return

        self.current_eval_context = eval_ctx
        self._notify_listeners()
        self.current_eval_context = None
        for zone, restored_preset in expired_zones:
            detail = (
                "Spento"
                if restored_preset == WEEKLY_PRESET_OFF
                else f"{self.get_preset_label(restored_preset)} ({fmt_temp(zone.target_temp)}°C)"
            )
            await self.async_record_action(
                entity_id=zone.climate_entity_id,
                action_desc=(
                    f"-> {detail}, scaduta temperatura temporanea "
                    f"({self.manual_override_minutes} min)"
                ),
                context=eval_ctx,
                level=NOTIFY_LEVEL_INFO,
            )

    def _start_window_timer(self, zone: ZoneRuntimeState, now: datetime) -> None:
        """Start configurable countdown timer before turning off a heating zone with an open window."""
        self._cancel_window_timer(zone)
        delay_seconds = max(1, zone.window_delay_minutes) * 60
        zone.window_timer_until = now + timedelta(seconds=delay_seconds)

        @callback
        def _on_window_timer_expired(_now: datetime) -> None:
            self._unsub_window_timers.pop(zone.zone_id, None)
            if not self._is_stopping and not self.hass.is_stopping:
                self.hass.async_create_task(self.async_evaluate())

        self._unsub_window_timers[zone.zone_id] = async_call_later(
            self.hass, delay_seconds, _on_window_timer_expired
        )

    def _is_entity_available(self, entity_id: str | None) -> bool:
        """Check if a switch/sensor entity exists and is not unavailable."""
        if not entity_id:
            return True
        state = self.hass.states.get(entity_id)
        return state is not None and state.state not in (
            STATE_UNAVAILABLE,
            STATE_UNKNOWN,
        )

    @callback
    def _async_on_state_change(self, event: Event) -> None:
        """Handle state changes of tracked sensors or switches."""
        if self._is_stopping or self.hass.is_stopping:
            return
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if (
            old_state is not None
            and new_state is not None
            and old_state.state == new_state.state
        ):
            return

        entity_id = event.data.get("entity_id")
        managed_switches = {self.heater_entity} | {
            z.valve_entity for z in self.zones.values()
        }

        if entity_id in managed_switches and not self.exclusive_control:
            was_avail = old_state is not None and old_state.state not in (
                STATE_UNAVAILABLE,
                STATE_UNKNOWN,
            )
            now_avail = new_state is not None and new_state.state not in (
                STATE_UNAVAILABLE,
                STATE_UNKNOWN,
            )
            if was_avail == now_avail:
                return

        self._last_trigger_context = event.context
        self.hass.async_create_task(self.async_evaluate())

    @callback
    def _async_periodic_tick(self, _now: datetime) -> None:
        """Periodic check to update weekly preset transitions and cooldown timer."""
        if self._is_stopping or self.hass.is_stopping:
            return
        self.hass.async_create_task(self.async_evaluate())

    async def async_set_global_away(
        self, away: bool, entity_id: str | None = None, context: Context | None = None
    ) -> None:
        """Set or clear Away mode across all zones."""
        self.global_away_mode = away
        self._last_trigger_context = context
        for zone in self.zones.values():
            target_preset = (
                PRESET_AWAY
                if away
                else (
                    self.get_current_schedule_preset_for_zone(zone)
                    or self.get_current_schedule_preset()
                )
            )
            self._apply_schedule_target_to_zone(zone, target_preset)
        self.current_eval_context = context
        self._notify_listeners()
        self.current_eval_context = None
        state_str = "on" if away else "off"
        desc = (
            "preset tutte le zone -> Fuori Casa"
            if away
            else "ripristino programmazione oraria su tutte le zone"
        )
        await self.async_record_action(
            entity_id=entity_id,
            action_desc=f"-> {state_str}, {desc}",
            context=context,
            level=NOTIFY_LEVEL_INFO,
        )
        await self.async_evaluate()

    async def async_evaluate(self) -> None:
        """Evaluate schedule, zones, generator lifecycle (Watt/timer), safety, and switch commands."""
        if self._is_stopping or self.hass.is_stopping:
            return
        if self._evaluating:
            self._eval_pending = True
            return
        self._evaluating = True
        try:
            await self._async_evaluate_inner()
            while (
                self._eval_pending
                and not self._is_stopping
                and not self.hass.is_stopping
            ):
                self._eval_pending = False
                await self._async_evaluate_inner()
        finally:
            self._evaluating = False

    def _sync_master_and_away_flags(self) -> None:
        """Synchronize master_enabled, global_away_mode, and manual_safety_zone_id."""
        if self.zones:
            self.master_enabled = any(z.hvac_mode_enabled for z in self.zones.values())
            if all(z.preset_mode == PRESET_AWAY for z in self.zones.values()):
                self.global_away_mode = True
            elif any(z.preset_mode != PRESET_AWAY for z in self.zones.values()):
                self.global_away_mode = False

        if not self.use_separate_manual_zone:
            self.manual_safety_zone_id = self.cooldown_zone_id

    def _apply_schedule_target_to_zone(
        self, zone: ZoneRuntimeState, target_preset: str
    ) -> None:
        """Apply a scheduled target (preset_id, away, or off) managing scheduled HVAC pause."""
        self.cancel_manual_override(zone)
        if target_preset == WEEKLY_PRESET_OFF:
            self._cancel_window_timer(zone)
            if zone.hvac_mode_enabled:
                zone.schedule_paused_hvac = True
                zone.hvac_mode_enabled = False
            zone.requesting_heat = False
            return

        if zone.schedule_paused_hvac:
            zone.schedule_paused_hvac = False
            if self.has_open_window(zone):
                zone.hvac_mode_enabled = False
                zone.window_paused_hvac = True
                zone.window_inhibited = True
            else:
                zone.hvac_mode_enabled = True
        zone.apply_preset(target_preset)

    def _apply_zone_schedule_transition(self, zone: ZoneRuntimeState) -> str | None:
        """Advance a single zone's scheduled slot; return new slot if notified."""
        if not zone.zone_schedule_enabled:
            return None
        current_period = self.get_current_schedule_preset_for_zone(zone)
        if current_period is None or current_period == zone.last_scheduled_period:
            return None
        prev_period = zone.last_scheduled_period
        zone.last_scheduled_period = current_period
        override_timed_active = (
            zone.preset_mode == PRESET_NONE
            and self.manual_override_minutes > 0
            and zone.manual_override_until is not None
            and dt_util.utcnow() < zone.manual_override_until
        )
        if override_timed_active:
            return None
        is_manual_away = self.global_away_mode or (
            zone.preset_mode == PRESET_AWAY and prev_period != PRESET_AWAY
        )
        if is_manual_away:
            return None
        self._apply_schedule_target_to_zone(zone, current_period)
        return current_period if prev_period is not None else None

    def _format_transition_detail(self, zone: ZoneRuntimeState, slot: str) -> str:
        """Format human-readable schedule transition detail for a zone."""
        if slot == WEEKLY_PRESET_OFF:
            return f"{zone.name}: Spento"
        return f"{zone.name}: {self.get_preset_label(slot)} ({fmt_temp(zone.target_temp)}°C)"

    async def _async_record_schedule_transitions(
        self,
        transitioned: list[tuple[ZoneRuntimeState, str]],
        eval_ctx: Context,
    ) -> None:
        """Notify listeners and log an info entry when scheduled presets change."""
        self.current_eval_context = eval_ctx
        self._notify_listeners()
        self.current_eval_context = None
        presets_unique = {preset for _, preset in transitioned}
        main_preset = (
            self.get_preset_label(next(iter(presets_unique)))
            if len(presets_unique) == 1
            else "cambio preset"
        )
        details = ", ".join(
            self._format_transition_detail(z, preset) for z, preset in transitioned
        )
        await self.async_record_action(
            entity_id=None,
            action_desc=f"programmazione -> {main_preset} ({details})",
            context=eval_ctx,
            level=NOTIFY_LEVEL_INFO,
        )

    async def _async_check_schedule_transition(self, eval_ctx: Context) -> None:
        """Apply scheduled preset transition when schedule_enabled is active."""
        if not self.schedule_enabled:
            return
        transitioned = [
            (zone, new_preset)
            for zone in self.zones.values()
            if (new_preset := self._apply_zone_schedule_transition(zone)) is not None
        ]
        if transitioned:
            await self._async_record_schedule_transitions(transitioned, eval_ctx)

    def _check_heater_and_power(self, unavailable: list[str]) -> tuple[bool, bool]:
        """Check heater switch and optional power sensor availability."""
        if not self._is_entity_available(self.heater_entity):
            unavailable.append(self.heater_entity)

        power_sensor_configured = bool(self.use_power_sensor and self.power_sensor)
        if not power_sensor_configured:
            self.current_power_watt = None
            return False, False

        power_val, power_ok = self._read_sensor_float(self.power_sensor)
        self.current_power_watt = power_val
        if not power_ok and self.power_sensor:
            unavailable.append(self.power_sensor)
        return True, power_ok

    def _can_use_lookahead(
        self, zone: ZoneRuntimeState, now_local: datetime
    ) -> tuple[bool, float | None, bool]:
        """Return (should_skip, future_target, next_is_off) if 1h Gestione Anticipata skips start."""
        if (
            not self.lookahead_enabled
            or not self.schedule_enabled
            or not zone.zone_schedule_enabled
            or self.global_away_mode
            or zone.preset_mode == PRESET_NONE
        ):
            return False, None, False
        future_state = resolve_lookahead_next_hour(
            zone,
            now_local,
            self.preset_temps,
            self.temp_away,
        )
        return should_skip_by_lookahead(
            zone, future_state, self.cold_tolerance, self.hot_tolerance
        )

    def _read_zone_hardware_status(
        self, zone: ZoneRuntimeState, unavailable: list[str], now: datetime
    ) -> bool:
        """Read zone valve availability and temperature, holding brief unavailable glitches."""
        valve_ok = self._is_entity_available(zone.valve_entity)
        if not valve_ok:
            unavailable.append(zone.valve_entity)
        temp_val, temp_ok = self._read_sensor_float(zone.temp_sensor)
        if temp_ok:
            zone.current_temp = temp_val
            zone.last_valid_temp = temp_val
            zone.temp_unavailable_since = None
        else:
            self._apply_unavailable_temp_grace(zone, unavailable, now)
        return valve_ok

    def _apply_unavailable_temp_grace(
        self, zone: ZoneRuntimeState, unavailable: list[str], now: datetime
    ) -> None:
        """Hold last valid room temperature briefly before treating sensor as unavailable."""
        unavailable.append(zone.temp_sensor)
        if zone.temp_unavailable_since is None:
            zone.temp_unavailable_since = now
        elapsed = (now - zone.temp_unavailable_since).total_seconds()
        if (
            zone.last_valid_temp is not None
            and elapsed < TEMP_SENSOR_UNAVAILABLE_GRACE_SECONDS
        ):
            zone.current_temp = zone.last_valid_temp
            self._schedule_unavail_confirm(TEMP_SENSOR_UNAVAILABLE_GRACE_SECONDS + 0.5)
        else:
            zone.current_temp = None

    def _evaluate_single_zone_pass1(
        self,
        zone: ZoneRuntimeState,
        now_local: datetime,
        now_utc: datetime,
        unavailable: list[str],
    ) -> tuple[ZoneRuntimeState, float | None, bool, bool] | None:
        """Evaluate one zone's demand and return lookahead hold tuple if cold start is held."""
        valve_ok = self._read_zone_hardware_status(zone, unavailable, now_utc)
        zone.forced_open_reason = None
        was_inhibited = zone.lookahead_inhibited
        zone.lookahead_inhibited = False
        zone.lookahead_skip_reason = None

        if zone.requesting_heat:
            self._update_single_zone_request(zone, valve_available=valve_ok)
            return None

        open_block = self.has_open_window(zone)
        if (
            not valve_ok
            or not zone.hvac_mode_enabled
            or zone.current_temp is None
            or zone.window_inhibited
            or open_block
        ):
            return None

        if not should_start_heating(
            zone.current_temp,
            zone.target_temp,
            self.cold_tolerance,
            self.hot_tolerance,
        ):
            return None

        should_skip, next_target, next_is_off = self._can_use_lookahead(zone, now_local)
        if should_skip:
            return (zone, next_target, next_is_off, was_inhibited)
        zone.requesting_heat = True
        return None

    def _finalize_lookahead_holds(
        self,
        lookahead_held: list[tuple[ZoneRuntimeState, float | None, bool, bool]],
    ) -> list[tuple[ZoneRuntimeState, float | None, bool]]:
        """Release held zones if stove is already demanded elsewhere, or confirm skip alerts."""
        if not lookahead_held:
            return []
        if any(z.requesting_heat for z in self.zones.values()):
            for zone, _, _, _ in lookahead_held:
                zone.requesting_heat = True
            return []

        newly_skipped: list[tuple[ZoneRuntimeState, float | None, bool]] = []
        for zone, next_target, next_is_off, was_inhibited in lookahead_held:
            zone.lookahead_inhibited = True
            zone.lookahead_skip_reason = (
                "prossima ora Spento"
                if next_is_off
                else f"prossima ora target {fmt_temp(next_target)}"
            )
            if not was_inhibited:
                newly_skipped.append((zone, next_target, next_is_off))
        return newly_skipped

    def _evaluate_zone_heat_requests(
        self, unavailable: list[str], now_utc: datetime
    ) -> list[tuple[ZoneRuntimeState, float | None, bool]]:
        """Update current_temp, tolerance requests, and 1-hour Gestione Anticipata skips."""
        now_local = dt_util.now()
        lookahead_held = [
            held
            for zone in self.zones.values()
            if (
                held := self._evaluate_single_zone_pass1(
                    zone, now_local, now_utc, unavailable
                )
            )
        ]
        return self._finalize_lookahead_holds(lookahead_held)

    def _update_single_zone_request(
        self,
        zone: ZoneRuntimeState,
        valve_available: bool = True,
    ) -> None:
        """Apply cold/hot tolerance thresholds to a zone's heat request (requires available valve)."""
        if (
            not zone.hvac_mode_enabled
            or zone.current_temp is None
            or not valve_available
        ):
            zone.requesting_heat = False
            return
        if zone.requesting_heat:
            if zone.current_temp >= zone.target_temp + self.hot_tolerance:
                zone.requesting_heat = False
        elif should_start_heating(
            zone.current_temp,
            zone.target_temp,
            self.cold_tolerance,
            self.hot_tolerance,
        ):
            zone.requesting_heat = True

    async def _async_evaluate_single_zone_window(
        self, zone: ZoneRuntimeState, now: datetime, eval_ctx: Context
    ) -> None:
        """Evaluate window sensor group and immediate/timed thermostat inhibition for one zone."""
        zone.open_window_entities = [
            eid for eid in zone.window_sensors if self._is_entity_on(eid)
        ]
        zone.any_window_open = zone.window_enabled and len(zone.open_window_entities) > 0
        open_labels = ", ".join(
            self.friendly_entity_label(eid) for eid in zone.open_window_entities
        )

        if zone.any_window_open:
            await self._async_handle_open_window(zone, now, eval_ctx, open_labels)
        else:
            await self._async_handle_closed_windows(zone, eval_ctx)

    async def _async_handle_open_window(
        self,
        zone: ZoneRuntimeState,
        now: datetime,
        eval_ctx: Context,
        open_labels: str,
    ) -> None:
        """Inhibit idle zone immediately, or start/check countdown timer if zone is heating."""
        if not zone.requesting_heat:
            was_timer_active = zone.window_timer_until is not None
            self._cancel_window_timer(zone)
            zone.window_inhibited = True
            if zone.hvac_mode_enabled:
                zone.window_paused_hvac = True
                zone.hvac_mode_enabled = False
                reason = (
                    f"finestra aperta e riscaldamento terminato: spegnimento termostato {zone.name}"
                    if was_timer_active
                    else f"finestra aperta con riscaldamento spento: spegnimento termostato {zone.name}"
                )
                await self.async_record_action(
                    entity_id=zone.climate_entity_id,
                    action_desc=f"-> off, {reason} ({open_labels})",
                    context=eval_ctx,
                    level=NOTIFY_LEVEL_WARNING,
                    tag=f"szh-window-{zone.zone_id}",
                )
                self.mark_alert_sent(f"window:{zone.zone_id}", now)
            return

        if zone.window_timer_until is None:
            self._start_window_timer(zone, now)
            await self.async_record_action(
                entity_id=zone.climate_entity_id,
                action_desc=(
                    f"-> finestra aperta, {zone.name} in riscaldamento: "
                    f"spegnimento tra {zone.window_delay_minutes} min ({open_labels})"
                ),
                context=eval_ctx,
                level=NOTIFY_LEVEL_WARNING,
                tag=f"szh-window-{zone.zone_id}",
            )
            self.mark_alert_sent(f"window:{zone.zone_id}", now)
            return

        if now >= zone.window_timer_until:
            self._cancel_window_timer(zone)
            if zone.hvac_mode_enabled:
                zone.window_paused_hvac = True
            zone.hvac_mode_enabled = False
            zone.requesting_heat = False
            zone.window_inhibited = True
            await self.async_record_action(
                entity_id=zone.climate_entity_id,
                action_desc=(
                    f"-> off, finestra aperta da {zone.window_delay_minutes} min: "
                    f"spegnimento termostato {zone.name} ({open_labels})"
                ),
                context=eval_ctx,
                level=NOTIFY_LEVEL_WARNING,
                tag=f"szh-window-{zone.zone_id}",
            )
            self.mark_alert_sent(f"window:{zone.zone_id}", now)

    async def _async_handle_closed_windows(
        self, zone: ZoneRuntimeState, eval_ctx: Context
    ) -> None:
        """Cancel pending window timer and restore thermostat HEAT if paused by open window."""
        self.clear_alert(f"window:{zone.zone_id}")
        if zone.window_timer_until is not None:
            self._cancel_window_timer(zone)
            await self.async_record_action(
                entity_id=zone.climate_entity_id,
                action_desc=f"-> finestre chiuse, annullato spegnimento programmato ({zone.name})",
                context=eval_ctx,
                level=NOTIFY_LEVEL_INFO,
            )
        if zone.window_inhibited:
            zone.window_inhibited = False
            if zone.window_paused_hvac:
                zone.window_paused_hvac = False
                zone.hvac_mode_enabled = True
                valve_ok = self._is_entity_available(zone.valve_entity)
                self._update_single_zone_request(zone, valve_available=valve_ok)
                await self.async_record_action(
                    entity_id=zone.climate_entity_id,
                    action_desc=f"-> heat, finestre chiuse: riaccensione termostato {zone.name}",
                    context=eval_ctx,
                    level=NOTIFY_LEVEL_INFO,
                )

    async def _async_evaluate_windows(self, now: datetime, eval_ctx: Context) -> bool:
        """Evaluate window states across all zones and return updated any_heating flag."""
        for zone in self.zones.values():
            await self._async_evaluate_single_zone_window(zone, now, eval_ctx)
        self._sync_master_and_away_flags()
        return any(z.requesting_heat for z in self.zones.values())

    @callback
    def _schedule_unavail_confirm(self, delay: float = 5.5) -> None:
        """Schedule a re-evaluation after the unavailability confirmation window."""
        if self._unsub_unavail_confirm or self._is_stopping or self.hass.is_stopping:
            return

        @callback
        def _on_confirm(_now: datetime) -> None:
            self._unsub_unavail_confirm = None
            if not self._is_stopping and not self.hass.is_stopping:
                self.hass.async_create_task(self.async_evaluate())

        self._unsub_unavail_confirm = async_call_later(self.hass, delay, _on_confirm)

    def _record_first_seen_unavailable(
        self, current_unavail_set: set[str], now: datetime
    ) -> None:
        """Track first-seen timestamp and original Context for unavailable entities."""
        stale_ids = [
            eid for eid in self._unavail_first_seen if eid not in current_unavail_set
        ]
        for eid in stale_ids:
            self._unavail_first_seen.pop(eid, None)
            self._unavail_cause_contexts.pop(eid, None)
        for eid in current_unavail_set:
            if eid not in self._unavail_first_seen:
                self._unavail_first_seen[eid] = now
                if st := self.hass.states.get(eid):
                    self._unavail_cause_contexts[eid] = st.context

    def _filter_confirmed_unavailable(
        self, current_unavail_set: set[str], now: datetime
    ) -> set[str]:
        """Return entities unavailable for at least 5s so shutdown/reboot teardown does not trigger false alerts."""
        self._record_first_seen_unavailable(current_unavail_set, now)
        confirmed = {
            eid
            for eid in current_unavail_set
            if eid in self._prev_unavailable_set
            or (now - self._unavail_first_seen[eid]) >= timedelta(seconds=5)
        }
        if len(confirmed) < len(current_unavail_set):
            self._schedule_unavail_confirm(5.5)
        return confirmed

    def _resolve_problem_cause_context(
        self, newly_unavailable: list[str], newly_restored: list[str]
    ) -> Context | None:
        """Return the Context of the entity that caused the problem state transition."""
        if newly_unavailable:
            eid = newly_unavailable[0]
            if ctx := self._unavail_cause_contexts.get(eid):
                return ctx
            st = self.hass.states.get(eid)
            return st.context if st else None
        if newly_restored:
            st = self.hass.states.get(newly_restored[0])
            return st.context if st else None
        return None

    def _update_unavailability_tracking(
        self, unavailable: list[str], now: datetime
    ) -> tuple[list[str], list[str], Context | None]:
        """Track newly unavailable/restored entities respecting startup grace and shutdown suppression."""
        if self._is_stopping or self.hass.is_stopping:
            return [], [], None

        current_unavail_set = set(unavailable)
        if not current_unavail_set and self._startup_grace_until is not None:
            self._startup_grace_until = None
            if self._unsub_startup_grace:
                self._unsub_startup_grace()
                self._unsub_startup_grace = None

        in_startup_grace = not self.hass.is_running or (
            self._startup_grace_until is not None and now < self._startup_grace_until
        )
        if in_startup_grace:
            self.unavailable_entities = []
            self.problem_detected = False
            return [], [], None

        confirmed_unavail_set = self._filter_confirmed_unavailable(
            current_unavail_set, now
        )
        newly_unavailable = sorted(confirmed_unavail_set - self._prev_unavailable_set)
        newly_restored = sorted(self._prev_unavailable_set - current_unavail_set)
        self._prev_unavailable_set = confirmed_unavail_set
        self.unavailable_entities = sorted(confirmed_unavail_set)
        self.problem_detected = len(self.unavailable_entities) > 0

        return (
            newly_unavailable,
            newly_restored,
            self._resolve_problem_cause_context(newly_unavailable, newly_restored),
        )

    def _format_cooldown_state(self, cooldown_mode: str) -> str:
        """Format Stato Sistema string for power or timer cooldown."""
        cd_zone = self.get_zone_name(self.cooldown_zone_id) or ""
        if cooldown_mode == "power":
            w_str = (
                f"{self.current_power_watt:.0f}W"
                if self.current_power_watt is not None
                else "attesa W"
            )
            detail = (
                f"{w_str}, {self.cooldown_remaining_minutes} min"
                if self.cooldown_until is not None
                else w_str
            )
        else:
            detail = f"{self.cooldown_remaining_minutes} min"
        return f"Smaltimento: {cd_zone} ({detail})"

    def _window_paused_zone_names(self) -> str:
        """Return comma-separated names of zones currently paused by windows."""
        return ", ".join(
            z.name for z in self.zones.values() if z.window_paused_hvac
        )

    def _compute_idle_or_disabled_state(self, prob_labels: str) -> str:
        """Format non-heating, non-cooldown system status."""
        if self.manual_safety_active:
            saf_zone = self.get_zone_name(self.manual_safety_zone_id) or ""
            w_val = (
                f"{self.current_power_watt:.0f}W"
                if self.current_power_watt is not None
                else ""
            )
            return f"Accensione manuale: {saf_zone} ({w_val})"

        window_paused_names = self._window_paused_zone_names()
        if not self.master_enabled:
            return (
                f"Inibito (Finestra: {window_paused_names})"
                if window_paused_names
                else STATE_DISABLED
            )
        if self.problem_detected:
            return f"Problema: {prob_labels}"
        if window_paused_names:
            return f"Inattivo (Finestra: {window_paused_names})"
        return "Inattivo (Fuori Casa)" if self.global_away_mode else STATE_IDLE

    def _compute_system_state_string(
        self, any_heating: bool, cooldown_mode: str | None
    ) -> str:
        """Build expressive Stato Sistema text including active zone or problem names."""
        prob_labels = ", ".join(
            self.friendly_entity_label(eid) for eid in self.unavailable_entities
        )
        if any_heating:
            heating_names = ", ".join(
                z.name for z in self.zones.values() if z.requesting_heat
            )
            state_str = f"Riscaldamento: {heating_names}"
            if self.problem_detected:
                state_str = f"{state_str} (⚠️ Problema: {prob_labels})"
        elif cooldown_mode in ("power", "timer"):
            state_str = self._format_cooldown_state(cooldown_mode)
        else:
            state_str = self._compute_idle_or_disabled_state(prob_labels)

        return state_str[:247] + "..." if len(state_str) > 250 else state_str

    def _build_zone_valve_commands(
        self, cooldown_mode: str | None
    ) -> list[tuple[ZoneRuntimeState, bool, str]]:
        """Determine target valve state and reason for each zone."""
        valve_commands: list[tuple[ZoneRuntimeState, bool, str]] = []
        for zone in self.zones.values():
            should_open, reason = self._resolve_single_zone_valve(zone, cooldown_mode)
            valve_commands.append((zone, should_open, reason))
        return valve_commands

    def _format_cooldown_reason(self, cooldown_mode: str) -> str:
        """Build human-readable valve reason during generator heat dissipation."""
        if cooldown_mode != "power":
            return f"smaltimento timer ({self.cooldown_remaining_minutes}m)"
        if self.cooldown_until is not None:
            w_val = (
                f"{self.current_power_watt:.0f}W"
                if self.current_power_watt is not None
                else "<soglia"
            )
            return f"smaltimento ({w_val}, {self.cooldown_remaining_minutes}m)"
        w_str = (
            f"{self.current_power_watt:.0f}W>={self.power_threshold_watt:g}W"
            if self.current_power_watt is not None
            else "attesa potenza"
        )
        return f"smaltimento calore ({w_str})"

    def _format_idle_valve_reason(
        self, zone: ZoneRuntimeState, t_curr: str, t_targ: str
    ) -> str:
        """Build human-readable reason when a zone valve remains closed."""
        if not zone.hvac_mode_enabled:
            if zone.window_inhibited:
                return f"Termostato {zone.name} off (finestra aperta)"
            return f"Termostato {zone.name} off"
        if zone.current_temp is None:
            return f"sensore {self.friendly_entity_label(zone.temp_sensor)} indisponibile"
        if zone.lookahead_inhibited:
            detail = zone.lookahead_skip_reason or "prossima ora <=60m"
            return f"gestione anticipata ({t_curr}, {detail})"
        return f"nessuna richiesta ({t_curr}>={t_targ})"

    def _resolve_single_zone_valve(
        self, zone: ZoneRuntimeState, cooldown_mode: str | None
    ) -> tuple[bool, str]:
        """Compute (should_open_valve, valve_reason) and update zone.forced_open_reason."""
        t_curr = fmt_temp(zone.current_temp)
        t_targ = fmt_temp(zone.target_temp)

        if zone.requesting_heat:
            return True, f"Termostato {zone.name} ({t_curr}<{t_targ})"

        if cooldown_mode is not None and zone.zone_id == self.cooldown_zone_id:
            zone.forced_open_reason = self._format_cooldown_reason(cooldown_mode)
            return True, zone.forced_open_reason

        if self.manual_safety_active and zone.zone_id == self.manual_safety_zone_id:
            zone.forced_open_reason = (
                f"sicurezza accensione manuale ({fmt_temp(self.current_power_watt)}W>="
                f"{fmt_temp(self.power_threshold_watt)}W)"
            )
            return True, zone.forced_open_reason

        return False, self._format_idle_valve_reason(zone, t_curr, t_targ)

    def _resolve_zone_context(
        self,
        zone: ZoneRuntimeState,
        trigger_ctx: Context | None,
        eval_ctx: Context,
    ) -> Context:
        """Return the best causal Context for a zone valve command."""
        if trigger_ctx is not None:
            return trigger_ctx
        if zone.climate_entity_id and (
            clim_st := self.hass.states.get(zone.climate_entity_id)
        ):
            return clim_st.context
        if zone.temp_sensor and (temp_st := self.hass.states.get(zone.temp_sensor)):
            return temp_st.context
        return eval_ctx

    def _resolve_heater_context(
        self, trigger_ctx: Context | None, eval_ctx: Context
    ) -> Context:
        """Return the best causal Context for the main heater switch command."""
        if trigger_ctx is not None:
            return trigger_ctx
        for z in self.zones.values():
            if (
                z.requesting_heat
                and z.climate_entity_id
                and (clim_st := self.hass.states.get(z.climate_entity_id))
            ):
                return clim_st.context
        return eval_ctx

    async def _async_actuate_valves_and_heater(
        self,
        any_heating: bool,
        valve_commands: list[tuple[ZoneRuntimeState, bool, str]],
        trigger_ctx: Context | None,
        eval_ctx: Context,
    ) -> None:
        """Actuate switches in hydraulically safe order (Turn-ON: Valves -> Heater; Turn-OFF: Heater -> Valves)."""
        if any_heating:
            active_zones_str = ", ".join(
                f"{z.name} {fmt_temp(z.current_temp)}<{fmt_temp(z.target_temp)}"
                for z in self.zones.values()
                if z.requesting_heat
            )
            heater_reason = f"richiesta calore ({active_zones_str})"
            for zone, should_open_valve, valve_reason in valve_commands:
                await self.switches.command_switch(
                    entity_id=zone.valve_entity,
                    turn_on=should_open_valve,
                    reason=valve_reason,
                    trigger_context=self._resolve_zone_context(
                        zone, trigger_ctx, eval_ctx
                    ),
                )
            await self.switches.command_switch(
                entity_id=self.heater_entity,
                turn_on=True,
                reason=heater_reason,
                trigger_context=self._resolve_heater_context(trigger_ctx, eval_ctx),
            )
        else:
            await self.switches.command_switch(
                entity_id=self.heater_entity,
                turn_on=False,
                reason="nessuna richiesta",
                trigger_context=self._resolve_heater_context(trigger_ctx, eval_ctx),
            )
            for zone, should_open_valve, valve_reason in valve_commands:
                await self.switches.command_switch(
                    entity_id=zone.valve_entity,
                    turn_on=should_open_valve,
                    reason=valve_reason,
                    trigger_context=self._resolve_zone_context(
                        zone, trigger_ctx, eval_ctx
                    ),
                )

    async def _async_evaluate_inner(self) -> None:
        """Inner evaluation routine protected against re-entrancy."""
        unavailable: list[str] = []
        trigger_ctx = self._last_trigger_context
        self._last_trigger_context = None
        eval_ctx = trigger_ctx if trigger_ctx is not None else Context()

        now = dt_util.utcnow()
        self._sync_master_and_away_flags()
        await self._async_check_manual_override_expirations(now, eval_ctx)
        await self._async_check_schedule_transition(eval_ctx)
        self._sync_master_and_away_flags()

        power_sensor_configured, power_sensor_available = self._check_heater_and_power(
            unavailable
        )
        newly_skipped = self._evaluate_zone_heat_requests(unavailable, now)
        for skipped_zone, next_target, next_is_off in newly_skipped:
            detail = (
                "prossima ora Spento"
                if next_is_off
                else f"prossima ora target {fmt_temp(next_target)}"
            )
            await self.async_record_action(
                entity_id=skipped_zone.climate_entity_id or skipped_zone.valve_entity,
                action_desc=(
                    f"-> accensione skippata, gestione anticipata: "
                    f"{detail} (temp attuale {fmt_temp(skipped_zone.current_temp)})"
                ),
                context=eval_ctx,
                level=NOTIFY_LEVEL_INFO,
            )

        any_heating = await self._async_evaluate_windows(now, eval_ctx)
        use_watt_for_cooldown = self.use_power_sensor and power_sensor_configured
        cooldown_mode = await self.lifecycle.evaluate_cooldown(
            any_heating, use_watt_for_cooldown, power_sensor_available, now, trigger_ctx
        )

        await self.lifecycle.evaluate_manual_safety(
            any_heating,
            cooldown_mode,
            power_sensor_available,
            trigger_ctx,
        )

        self.lifecycle.update_generator_phase(
            any_heating,
            cooldown_mode,
            power_sensor_configured,
            power_sensor_available,
        )

        newly_unavailable, newly_restored, problem_cause_ctx = (
            self._update_unavailability_tracking(unavailable, now)
        )
        if problem_cause_ctx is not None:
            eval_ctx = problem_cause_ctx

        self.system_state = self._compute_system_state_string(
            any_heating, cooldown_mode
        )
        valve_commands = self._build_zone_valve_commands(cooldown_mode)

        self.current_eval_context = eval_ctx
        self._notify_listeners()
        self.current_eval_context = None

        await self.notifier.emit_problem_logbook_entries(
            newly_unavailable, newly_restored, eval_ctx, now=now
        )
        if (
            self.problem_detected != self._repair_issue_active
            or newly_unavailable
            or newly_restored
        ):
            issue_labels = (
                [
                    f"{self.friendly_entity_label(eid)} ({eid})"
                    for eid in self.unavailable_entities
                ]
                if self.problem_detected
                else []
            )
            sync_unavailable_repair_issue(
                self.hass,
                self.entry.entry_id,
                self.system_name,
                issue_labels,
            )
            self._repair_issue_active = self.problem_detected
        await self.notifier.process_repeat_notifications(now)

        await self._async_actuate_valves_and_heater(
            any_heating, valve_commands, trigger_ctx, eval_ctx
        )


type SmartZoneConfigEntry = ConfigEntry[SmartZoneHeatingCoordinator]
