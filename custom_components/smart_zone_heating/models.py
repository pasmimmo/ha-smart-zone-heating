"""Data models and formatting helpers for Smart Zone Heating."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.components.climate import PRESET_NONE
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HYSTERESIS,
    CONF_TARGET_TEMP,
    CONF_TEMP_AWAY,
    CONF_TEMP_SENSOR,
    CONF_VALVE_ENTITY,
    CONF_WEEKLY_SCHEDULE,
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
    SMART_PRE_SETBACK_MINUTES,
    VALID_WEEKLY_VALUES,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
    WEEKLY_SLOTS_PER_DAY,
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


def slot_index_for_datetime(dt: datetime) -> tuple[str, int]:
    """Return (weekday_key, 30-min index 0..47) for a local datetime."""
    day_key = WEEKDAYS[dt.weekday()]
    slot_idx = dt.hour * 2 + (1 if dt.minute >= 30 else 0)
    return day_key, slot_idx


def _normalize_weekly_cell(raw_val: Any, fallback: str) -> str:
    """Normalize a single weekly schedule cell into a canonical slot, away, or off key."""
    if not isinstance(raw_val, str):
        return fallback
    cleaned = raw_val.strip().lower()
    mapped = LEGACY_SLOT_MAP.get(cleaned, cleaned)
    return mapped if mapped in VALID_WEEKLY_VALUES else fallback


def normalize_weekly_schedule(
    raw: Any, fallback: str = SLOT_1
) -> dict[str, list[str]] | None:
    """Validate and normalize a 7x48 weekly schedule mapping, or return None if unset."""
    if not isinstance(raw, Mapping) or not raw:
        return None
    normalized: dict[str, list[str]] = {}
    for day in WEEKDAYS:
        raw_day = raw.get(day)
        if not isinstance(raw_day, list) or len(raw_day) != WEEKLY_SLOTS_PER_DAY:
            padded = list(raw_day) if isinstance(raw_day, list) else []
            padded = (padded + [fallback] * WEEKLY_SLOTS_PER_DAY)[:WEEKLY_SLOTS_PER_DAY]
            normalized[day] = [_normalize_weekly_cell(val, fallback) for val in padded]
        else:
            normalized[day] = [_normalize_weekly_cell(val, fallback) for val in raw_day]
    return normalized


def build_weekly_schedule_from_slots(
    slot_times: Mapping[str, time],
    slots_enabled: Mapping[str, bool],
) -> dict[str, list[str]]:
    """Build an initial 7x48 weekly matrix mirroring the active daily slot start times."""
    candidates: list[tuple[int, str]] = [
        (t.hour * 2 + (1 if t.minute >= 30 else 0), slot)
        for slot in SCHEDULE_SLOTS
        if slots_enabled.get(slot, True)
        and (t := slot_times.get(slot)) is not None
    ]
    if not candidates:
        base_day = [WEEKLY_PRESET_OFF] * WEEKLY_SLOTS_PER_DAY
        return {day: list(base_day) for day in WEEKDAYS}

    candidates.sort(key=lambda item: item[0])
    day_pattern: list[str] = []
    for idx in range(WEEKLY_SLOTS_PER_DAY):
        passed = [slot for start_idx, slot in candidates if start_idx <= idx]
        day_pattern.append(passed[-1] if passed else candidates[-1][1])
    return {day: list(day_pattern) for day in WEEKDAYS}


def should_trigger_smart_piggyback(
    current_temp: float,
    target_temp: float,
    cold_tolerance: float,
    hot_tolerance: float,
) -> bool:
    """Return True if an idle zone should piggyback on an already-active generator.

    Opinionated midpoint formula: target_temp - (cold_tolerance / 2.0), never exceeding
    target_temp (or strictly below target_temp when both tolerances are zero).
    """
    if cold_tolerance <= 0.0 and hot_tolerance <= 0.0:
        return current_temp < target_temp
    if cold_tolerance <= 0.0:
        return round(current_temp, 4) <= round(target_temp, 4)
    piggyback_threshold = round(target_temp - (cold_tolerance / 2.0), 4)
    return round(current_temp, 4) <= piggyback_threshold


def resolve_effective_weekly_cell(
    weekly_schedule: Mapping[str, list[str]],
    day_key: str,
    slot_idx: int,
    is_slot_enabled_fn: Callable[[str], bool],
) -> str | None:
    """Resolve effective slot/away/off value for (day_key, slot_idx) with backward lookup."""
    day_pos = WEEKDAYS.index(day_key)
    total_week_slots = len(WEEKDAYS) * WEEKLY_SLOTS_PER_DAY
    current_flat = day_pos * WEEKLY_SLOTS_PER_DAY + slot_idx
    for offset in range(total_week_slots):
        pos = (current_flat - offset) % total_week_slots
        d_key = WEEKDAYS[pos // WEEKLY_SLOTS_PER_DAY]
        s_idx = pos % WEEKLY_SLOTS_PER_DAY
        candidate = weekly_schedule[d_key][s_idx]
        if candidate in (PRESET_AWAY, WEEKLY_PRESET_OFF):
            return candidate
        if candidate in SCHEDULE_SLOTS and is_slot_enabled_fn(candidate):
            return candidate
    return None


def has_imminent_weekly_drop(
    zone: ZoneRuntimeState,
    now_local: datetime,
    is_slot_enabled_fn: Callable[[str], bool],
    cutoff_minutes: int = SMART_PRE_SETBACK_MINUTES,
) -> bool:
    """Return True if the 7x48 weekly matrix switches to Off or a colder temp within cutoff_minutes."""
    if zone.weekly_schedule is None:
        return False
    _, cur_idx = slot_index_for_datetime(now_local)
    day_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    next_boundary = day_start + timedelta(minutes=(cur_idx + 1) * 30)
    if (next_boundary - now_local).total_seconds() > cutoff_minutes * 60:
        return False
    next_day, next_idx = slot_index_for_datetime(next_boundary)
    next_key = resolve_effective_weekly_cell(
        zone.weekly_schedule, next_day, next_idx, is_slot_enabled_fn
    )
    if next_key in (None, WEEKLY_PRESET_OFF):
        return True
    if next_key == PRESET_AWAY:
        return zone.temp_away < zone.target_temp
    return zone.slot_temps.get(next_key, zone.target_temp) < zone.target_temp


def has_imminent_slot_drop(
    zone: ZoneRuntimeState,
    slot_times: Mapping[str, time],
    enabled_slots: list[str],
    now_local: datetime,
    cutoff_minutes: int = SMART_PRE_SETBACK_MINUTES,
) -> bool:
    """Return True if a base 4-slot transition to a colder temperature occurs within cutoff_minutes."""
    if not enabled_slots:
        return False
    cutoff = timedelta(minutes=cutoff_minutes)
    today_date = now_local.date()
    for slot in enabled_slots:
        start_t = slot_times.get(slot)
        if start_t is None:
            continue
        candidate = datetime.combine(today_date, start_t, tzinfo=now_local.tzinfo)
        if candidate <= now_local:
            candidate += timedelta(days=1)
        delta = candidate - now_local
        if (
            timedelta(0) < delta <= cutoff
            and zone.slot_temps.get(slot, zone.target_temp) < zone.target_temp
        ):
            return True
    return False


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
        self.weekly_schedule: dict[str, list[str]] | None = normalize_weekly_schedule(
            zone_cfg.get(CONF_WEEKLY_SCHEDULE)
        )
        self.schedule_paused_hvac: bool = False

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
        self.piggyback_active: bool = False
        self.pre_setback_inhibited: bool = False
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
        if CONF_WEEKLY_SCHEDULE in zone_cfg:
            self.weekly_schedule = normalize_weekly_schedule(
                zone_cfg.get(CONF_WEEKLY_SCHEDULE)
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
        if self.weekly_schedule is not None:
            result[CONF_WEEKLY_SCHEDULE] = {
                day: list(slots) for day, slots in self.weekly_schedule.items()
            }
        return result


__all__ = [
    "CONF_HYSTERESIS",
    "LOGBOOK_NAME",
    "NOTIFY_PREFIX",
    "PRESET_NONE",
    "SCHEDULE_SLOTS",
    "ZoneRuntimeState",
    "build_weekly_schedule_from_slots",
    "fmt_temp",
    "has_imminent_slot_drop",
    "has_imminent_weekly_drop",
    "normalize_weekly_schedule",
    "parse_time",
    "read_slot_enabled_from_cfg",
    "read_slot_temp_from_cfg",
    "resolve_effective_weekly_cell",
    "should_trigger_smart_piggyback",
    "slot_index_for_datetime",
]
