"""Data models and formatting helpers for Smart Zone Heating."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time
from typing import Any

from homeassistant.components.climate import PRESET_NONE
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HYSTERESIS,
    CONF_TARGET_TEMP,
    CONF_TEMP_AWAY,
    CONF_TEMP_SENSOR,
    CONF_VALVE_ENTITY,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONE_SCHEDULE_ENABLED,
    DEFAULT_SLOT_TEMPS,
    DEFAULT_TEMP_AWAY,
    DEFAULT_WINDOW_DELAY_MINUTES,
    LEGACY_SLOT_MAP,
    PRESET_AWAY,
    SCHEDULE_SLOTS,
    SLOT_1,
    SLOT_ENABLE_KEYS,
    SLOT_LEGACY_ENABLE_KEYS,
    SLOT_LEGACY_TEMP_KEYS,
    SLOT_TEMP_KEYS,
)

LOGBOOK_NAME = "SZH"
NOTIFY_PREFIX = "[SZH]"


def parse_time(val: str | time | None, default_str: str) -> time:
    """Parse a time string HH:MM or HH:MM:SS into a datetime.time object."""
    if isinstance(val, time):
        return val
    if isinstance(val, str):
        parsed = dt_util.parse_time(val)
        if parsed is not None:
            return parsed
    return dt_util.parse_time(default_str) or time(7, 0)


def fmt_temp(val: float | None) -> str:
    """Format temperature or power number cleanly (e.g. 18.5 or 22, or '?' when None)."""
    if val is None:
        return "?"
    return f"{val:g}"


def read_slot_temp_from_cfg(zone_cfg: Mapping[str, Any], slot: str) -> float:
    """Read fixed slot temperature with automatic migration from legacy keys."""
    primary = zone_cfg.get(SLOT_TEMP_KEYS[slot])
    if primary is not None:
        return float(primary)
    for legacy_key in SLOT_LEGACY_TEMP_KEYS[slot]:
        if (legacy_val := zone_cfg.get(legacy_key)) is not None:
            return float(legacy_val)
    return DEFAULT_SLOT_TEMPS[slot]


def read_slot_enabled_from_cfg(cfg: Mapping[str, Any], slot: str) -> bool:
    """Read slot enabled flag with automatic migration from legacy keys."""
    primary_key = SLOT_ENABLE_KEYS[slot]
    if primary_key in cfg:
        return bool(cfg[primary_key])
    legacy_key = SLOT_LEGACY_ENABLE_KEYS[slot]
    if legacy_key in cfg:
        return bool(cfg[legacy_key])
    return True


class ZoneRuntimeState:
    """Holds runtime state for a single heating zone."""

    def __init__(self, zone_cfg: dict[str, Any], initial_enabled: bool = True) -> None:
        self.zone_id: str = zone_cfg[CONF_ZONE_ID]
        self.name: str = zone_cfg[CONF_ZONE_NAME]
        self.valve_entity: str = zone_cfg[CONF_VALVE_ENTITY]
        self.temp_sensor: str = zone_cfg[CONF_TEMP_SENSOR]

        self.slot_temps: dict[str, float] = {
            slot: read_slot_temp_from_cfg(zone_cfg, slot) for slot in SCHEDULE_SLOTS
        }
        self.temp_away: float = float(zone_cfg.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY))

        self.zone_schedule_enabled: bool = bool(
            zone_cfg.get(CONF_ZONE_SCHEDULE_ENABLED, True)
        )
        self.slots_enabled: dict[str, bool] = {
            slot: read_slot_enabled_from_cfg(zone_cfg, slot)
            for slot in SCHEDULE_SLOTS
        }

        raw_sensors = zone_cfg.get(CONF_WINDOW_SENSORS) or []
        self.window_sensors: list[str] = [str(s) for s in raw_sensors if s]
        self.window_enabled: bool = bool(
            zone_cfg.get(CONF_WINDOW_ENABLED, bool(self.window_sensors))
        )
        self.window_delay_minutes: int = max(
            1, int(zone_cfg.get(CONF_WINDOW_DELAY_MINUTES, DEFAULT_WINDOW_DELAY_MINUTES))
        )

        self.preset_mode: str = SLOT_1
        self.target_temp: float = float(
            zone_cfg.get(CONF_TARGET_TEMP, self.slot_temps[SLOT_1])
        )
        self.last_scheduled_period: str | None = None
        self.hvac_mode_enabled: bool = initial_enabled
        self.current_temp: float | None = None
        self.requesting_heat: bool = False
        self.forced_open_reason: str | None = None
        self.climate_entity_id: str | None = None

        # Window group runtime state
        self.any_window_open: bool = False
        self.open_window_entities: list[str] = []
        self.window_inhibited: bool = False
        self.window_paused_hvac: bool = False
        self.window_timer_until: datetime | None = None
        self.window_binary_sensor_entity_id: str | None = None

    def is_slot_enabled(self, slot: str) -> bool:
        """Return True if the given schedule slot is enabled for this zone."""
        return self.slots_enabled.get(slot, True)

    def get_preset_temp(self, preset: str) -> float | None:
        """Return fixed target temperature for a canonical preset, or None for temporary/none."""
        normalized = LEGACY_SLOT_MAP.get(preset, preset)
        if normalized == PRESET_AWAY:
            return self.temp_away
        return self.slot_temps.get(normalized)

    def apply_preset(self, preset: str) -> None:
        """Apply preset mode and update target_temp to the fixed preset temperature."""
        normalized = LEGACY_SLOT_MAP.get(preset, preset)
        self.preset_mode = normalized
        if normalized == PRESET_NONE:
            return
        if (fixed_temp := self.get_preset_temp(normalized)) is not None:
            self.target_temp = fixed_temp

    def _update_hardware_fields(self, zone_cfg: dict[str, Any]) -> None:
        """Refresh zone identity, valve entity, and temperature sensor."""
        if (raw_name := zone_cfg.get(CONF_ZONE_NAME)) is not None and str(raw_name).strip():
            self.name = str(raw_name).strip()
        if (raw_valve := zone_cfg.get(CONF_VALVE_ENTITY)) is not None and raw_valve:
            self.valve_entity = str(raw_valve)
        if (raw_sensor := zone_cfg.get(CONF_TEMP_SENSOR)) is not None and raw_sensor:
            self.temp_sensor = str(raw_sensor)

    def _update_schedule_fields(self, zone_cfg: dict[str, Any]) -> None:
        """Refresh zone 4-slot temperatures, enable flags, and away temp."""
        for slot in SCHEDULE_SLOTS:
            has_temp = SLOT_TEMP_KEYS[slot] in zone_cfg or any(
                k in zone_cfg for k in SLOT_LEGACY_TEMP_KEYS[slot]
            )
            if has_temp:
                self.slot_temps[slot] = read_slot_temp_from_cfg(zone_cfg, slot)
            has_enable = (
                SLOT_ENABLE_KEYS[slot] in zone_cfg
                or SLOT_LEGACY_ENABLE_KEYS[slot] in zone_cfg
            )
            if has_enable:
                self.slots_enabled[slot] = read_slot_enabled_from_cfg(zone_cfg, slot)

        if CONF_TEMP_AWAY in zone_cfg:
            self.temp_away = float(zone_cfg[CONF_TEMP_AWAY])
        self.zone_schedule_enabled = bool(
            zone_cfg.get(CONF_ZONE_SCHEDULE_ENABLED, self.zone_schedule_enabled)
        )

    def _update_window_fields(self, zone_cfg: dict[str, Any]) -> None:
        """Refresh zone window sensor group settings."""
        if CONF_WINDOW_SENSORS in zone_cfg:
            self.window_sensors = [
                str(s) for s in (zone_cfg.get(CONF_WINDOW_SENSORS) or []) if s
            ]
        if CONF_WINDOW_ENABLED in zone_cfg:
            self.window_enabled = bool(zone_cfg[CONF_WINDOW_ENABLED])
        if CONF_WINDOW_DELAY_MINUTES in zone_cfg:
            self.window_delay_minutes = max(1, int(zone_cfg[CONF_WINDOW_DELAY_MINUTES]))

    def update_from_config(self, zone_cfg: dict[str, Any]) -> None:
        """Refresh zone settings from updated OptionsFlow configuration."""
        self._update_hardware_fields(zone_cfg)
        self._update_schedule_fields(zone_cfg)
        self._update_window_fields(zone_cfg)

        if (
            self.preset_mode != PRESET_NONE
            and (fixed_temp := self.get_preset_temp(self.preset_mode)) is not None
        ):
            self.target_temp = fixed_temp

    @property
    def window_timer_remaining_minutes(self) -> int:
        """Return remaining minutes before window-open shutdown, or 0 if inactive."""
        if self.window_timer_until is None:
            return 0
        now = dt_util.utcnow()
        if now >= self.window_timer_until:
            return 0
        return max(1, int(((self.window_timer_until - now).total_seconds() + 59) // 60))

    def to_config_dict(self) -> dict[str, Any]:
        """Serialize persistent configuration fields for this zone."""
        result: dict[str, Any] = {
            CONF_ZONE_ID: self.zone_id,
            CONF_ZONE_NAME: self.name,
            CONF_VALVE_ENTITY: self.valve_entity,
            CONF_TEMP_SENSOR: self.temp_sensor,
            CONF_TEMP_AWAY: self.temp_away,
            CONF_ZONE_SCHEDULE_ENABLED: self.zone_schedule_enabled,
            CONF_WINDOW_ENABLED: self.window_enabled,
            CONF_WINDOW_SENSORS: list(self.window_sensors),
            CONF_WINDOW_DELAY_MINUTES: self.window_delay_minutes,
            CONF_TARGET_TEMP: self.target_temp,
        }
        for slot in SCHEDULE_SLOTS:
            result[SLOT_TEMP_KEYS[slot]] = self.slot_temps[slot]
            result[SLOT_ENABLE_KEYS[slot]] = self.slots_enabled.get(slot, True)
        return result


__all__ = [
    "CONF_HYSTERESIS",
    "LOGBOOK_NAME",
    "NOTIFY_PREFIX",
    "PRESET_NONE",
    "SCHEDULE_SLOTS",
    "ZoneRuntimeState",
    "fmt_temp",
    "parse_time",
    "read_slot_enabled_from_cfg",
    "read_slot_temp_from_cfg",
]
