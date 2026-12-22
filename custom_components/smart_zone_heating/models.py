"""Data models and formatting helpers for Smart Zone Heating."""
from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.components.climate import PRESET_NONE
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PRESET_ID,
    CONF_PRESET_NAME,
    CONF_PRESET_TEMP,
    CONF_TARGET_TEMP,
    CONF_TEMP_SENSOR,
    CONF_VALVE_ENTITY,
    CONF_WEEKLY_SCHEDULE,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONE_SCHEDULE_ENABLED,
    DEFAULT_PRESET_COUNT,
    DEFAULT_PRESET_SPECS,
    DEFAULT_TEMP_AWAY,
    DEFAULT_WINDOW_DELAY_MINUTES,
    LOOKAHEAD_WINDOW_MINUTES,
    MAX_PRESETS,
    MIN_PRESETS,
    PRESET_AWAY,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
    WEEKLY_SLOTS_PER_DAY,
)

LOGBOOK_NAME = "SZH"
NOTIFY_PREFIX = "[SZH]"
RESERVED_PRESET_NAMES: frozenset[str] = frozenset(
    {"away", "fuori casa", "off", "spento", "none", "nessuno"}
)
_HALF_HOUR_MINUTES = 30
_MIN_TEMP_C = 5.0
_MAX_TEMP_C = 35.0
_DEFAULT_DAY_START_SLOT = 14
_DEFAULT_DAY_END_SLOT = 44
_MIN_DISTINCT_NIGHT_PRESETS = 2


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


def default_preset_spec_for_index(idx: int) -> dict[str, Any]:
    """Return default preset dict (preset_id, name, temp) for a 1-based index."""
    if 1 <= idx <= len(DEFAULT_PRESET_SPECS):
        pid, name, temp = DEFAULT_PRESET_SPECS[idx - 1]
        return {CONF_PRESET_ID: pid, CONF_PRESET_NAME: name, CONF_PRESET_TEMP: temp}
    return {
        CONF_PRESET_ID: f"preset_{idx}",
        CONF_PRESET_NAME: f"Preset {idx}",
        CONF_PRESET_TEMP: 20.0,
    }


def build_default_presets(count: int = DEFAULT_PRESET_COUNT) -> list[dict[str, Any]]:
    """Build ordered list of 1..10 default global presets."""
    clamped = max(MIN_PRESETS, min(MAX_PRESETS, int(count)))
    return [default_preset_spec_for_index(idx) for idx in range(1, clamped + 1)]


def build_unique_preset_id(existing_ids: Collection[str]) -> str:
    """Return the lowest available canonical preset_id (preset_N)."""
    idx = 1
    while f"preset_{idx}" in existing_ids:
        idx += 1
    return f"preset_{idx}"


def preset_temp_map(presets: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Build {preset_id: temp} lookup from a global presets list."""
    return {
        str(p[CONF_PRESET_ID]): float(p[CONF_PRESET_TEMP])
        for p in presets
        if CONF_PRESET_ID in p and CONF_PRESET_TEMP in p
    }


def _normalize_single_preset(
    raw_item: Any,
    idx: int,
    seen_ids: set[str],
    seen_names: set[str],
) -> dict[str, Any] | None:
    """Normalize one raw preset mapping, enforcing unique id/name and clamped temp."""
    if not isinstance(raw_item, Mapping):
        return None
    raw_id = str(raw_item.get(CONF_PRESET_ID, "") or "").strip().lower()
    if not raw_id or raw_id in seen_ids or raw_id in RESERVED_PRESET_NAMES:
        raw_id = build_unique_preset_id(seen_ids)
    seen_ids.add(raw_id)

    raw_name = str(raw_item.get(CONF_PRESET_NAME, "") or "").strip()
    if not raw_name or raw_name.lower() in RESERVED_PRESET_NAMES:
        raw_name = f"Preset {idx}"
    if raw_name.lower() in seen_names:
        raw_name = f"{raw_name} ({idx})"
    seen_names.add(raw_name.lower())

    try:
        temp = round(float(raw_item.get(CONF_PRESET_TEMP, 20.0)), 1)
    except (ValueError, TypeError):
        temp = 20.0
    temp = max(_MIN_TEMP_C, min(_MAX_TEMP_C, temp))
    return {
        CONF_PRESET_ID: raw_id,
        CONF_PRESET_NAME: raw_name,
        CONF_PRESET_TEMP: temp,
    }


def normalize_presets(raw_presets: Any) -> list[dict[str, Any]]:
    """Normalize and bound raw global presets into 1..10 valid entries."""
    if not isinstance(raw_presets, list) or not raw_presets:
        return build_default_presets()

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for item in raw_presets[:MAX_PRESETS]:
        entry = _normalize_single_preset(
            item, len(normalized) + 1, seen_ids, seen_names
        )
        if entry is not None:
            normalized.append(entry)
    return normalized or build_default_presets()


def slot_index_for_datetime(dt: datetime) -> tuple[str, int]:
    """Return (weekday_key, 30-min index 0..47) for a local datetime."""
    day_key = WEEKDAYS[dt.weekday()]
    slot_idx = dt.hour * 2 + (1 if dt.minute >= _HALF_HOUR_MINUTES else 0)
    return day_key, slot_idx


def _normalize_weekly_cell(
    raw_val: Any, valid_preset_ids: Collection[str], fallback: str
) -> str:
    """Normalize a single weekly schedule cell into a valid preset_id, away, or off key."""
    if not isinstance(raw_val, str):
        return fallback
    cleaned = raw_val.strip().lower()
    if cleaned in (PRESET_AWAY, WEEKLY_PRESET_OFF) or cleaned in valid_preset_ids:
        return cleaned
    return fallback


def normalize_weekly_schedule(
    raw: Any,
    valid_preset_ids: Sequence[str],
    fallback: str | None = None,
) -> dict[str, list[str]] | None:
    """Validate and normalize a 7x48 weekly schedule mapping, or return None if unset."""
    if not isinstance(raw, Mapping) or not raw:
        return None
    valid_set = set(valid_preset_ids)
    effective_fallback = fallback or (
        valid_preset_ids[0] if valid_preset_ids else WEEKLY_PRESET_OFF
    )
    normalized: dict[str, list[str]] = {}
    for day in WEEKDAYS:
        raw_day = raw.get(day)
        if not isinstance(raw_day, list) or len(raw_day) != WEEKLY_SLOTS_PER_DAY:
            padded = list(raw_day) if isinstance(raw_day, list) else []
            padded = (padded + [effective_fallback] * WEEKLY_SLOTS_PER_DAY)[
                :WEEKLY_SLOTS_PER_DAY
            ]
        else:
            padded = raw_day
        normalized[day] = [
            _normalize_weekly_cell(val, valid_set, effective_fallback) for val in padded
        ]
    return normalized


def build_default_weekly_schedule(
    preset_ids: Sequence[str],
) -> dict[str, list[str]]:
    """Build a sensible default 7x48 weekly schedule (07:00-22:00 first preset, else last/first)."""
    if not preset_ids:
        empty_day = [WEEKLY_PRESET_OFF] * WEEKLY_SLOTS_PER_DAY
        return {day: list(empty_day) for day in WEEKDAYS}
    day_preset = preset_ids[0]
    night_preset = (
        preset_ids[-1]
        if len(preset_ids) >= _MIN_DISTINCT_NIGHT_PRESETS
        else preset_ids[0]
    )
    day_pattern = [
        day_preset
        if _DEFAULT_DAY_START_SLOT <= idx < _DEFAULT_DAY_END_SLOT
        else night_preset
        for idx in range(WEEKLY_SLOTS_PER_DAY)
    ]
    return {day: list(day_pattern) for day in WEEKDAYS}


def remap_invalid_presets_to_off(
    weekly_schedule: Mapping[str, list[str]],
    valid_preset_ids: Collection[str],
) -> dict[str, list[str]]:
    """Replace any cell referencing a deleted preset with WEEKLY_PRESET_OFF."""
    valid_set = set(valid_preset_ids) | {PRESET_AWAY, WEEKLY_PRESET_OFF}
    return {
        day: [
            cell if cell in valid_set else WEEKLY_PRESET_OFF
            for cell in weekly_schedule.get(day, [WEEKLY_PRESET_OFF] * WEEKLY_SLOTS_PER_DAY)
        ]
        for day in WEEKDAYS
    }


def should_start_heating(
    current_temp: float,
    target_temp: float,
    cold_tolerance: float,
    hot_tolerance: float,
) -> bool:
    """Return True if current_temp meets the start threshold for target_temp."""
    if cold_tolerance <= 0.0 and hot_tolerance <= 0.0:
        return current_temp < target_temp
    return round(current_temp, 4) <= round(target_temp - cold_tolerance, 4)


def resolve_effective_weekly_cell(
    weekly_schedule: Mapping[str, list[str]],
    day_key: str,
    slot_idx: int,
    valid_preset_ids: Collection[str],
) -> str | None:
    """Resolve effective preset/away/off value for (day_key, slot_idx) with backward lookup."""
    day_pos = WEEKDAYS.index(day_key)
    total_week_slots = len(WEEKDAYS) * WEEKLY_SLOTS_PER_DAY
    current_flat = day_pos * WEEKLY_SLOTS_PER_DAY + slot_idx
    valid_set = set(valid_preset_ids) | {PRESET_AWAY, WEEKLY_PRESET_OFF}
    for offset in range(total_week_slots):
        pos = (current_flat - offset) % total_week_slots
        d_key = WEEKDAYS[pos // WEEKLY_SLOTS_PER_DAY]
        s_idx = pos % WEEKLY_SLOTS_PER_DAY
        candidate = weekly_schedule[d_key][s_idx]
        if candidate in valid_set:
            return candidate
    return None


def resolve_lookahead_next_hour(
    zone: ZoneRuntimeState,
    now_local: datetime,
    preset_temps: Mapping[str, float],
    temp_away: float,
) -> tuple[bool, float | None]:
    """Inspect upcoming preset changes within the next 60 minutes returning (next_is_off, min_temp)."""
    window = timedelta(minutes=LOOKAHEAD_WINDOW_MINUTES)
    cur_day, cur_idx = slot_index_for_datetime(now_local)
    cur_cell = resolve_effective_weekly_cell(
        zone.weekly_schedule, cur_day, cur_idx, preset_temps
    )
    day_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    weekly_temps: list[float] = []
    for step in (1, 2):
        boundary = day_start + timedelta(minutes=(cur_idx + step) * 30)
        if (boundary - now_local) > window:
            continue
        b_day, b_idx = slot_index_for_datetime(boundary)
        b_cell = resolve_effective_weekly_cell(
            zone.weekly_schedule, b_day, b_idx, preset_temps
        )
        if b_cell == cur_cell:
            continue
        if b_cell in (None, WEEKLY_PRESET_OFF):
            return True, None
        cell_temp = (
            temp_away
            if b_cell == PRESET_AWAY
            else preset_temps.get(b_cell, zone.target_temp)
        )
        weekly_temps.append(cell_temp)
    return False, (min(weekly_temps) if weekly_temps else None)


def should_skip_by_lookahead(
    zone: ZoneRuntimeState,
    future_state: tuple[bool, float | None],
    cold_tolerance: float,
    hot_tolerance: float,
) -> tuple[bool, float | None, bool]:
    """Return (should_skip, future_target, next_is_off) for next-hour Gestione Anticipata."""
    next_is_off, future_min = future_state
    if zone.current_temp is None:
        return False, None, False
    if next_is_off:
        return True, None, True
    if (
        future_min is not None
        and future_min < zone.target_temp
        and not should_start_heating(
            zone.current_temp, future_min, cold_tolerance, hot_tolerance
        )
    ):
        return True, future_min, False
    return False, None, False


class ZoneRuntimeState:
    """Holds runtime state for a single heating zone."""

    def __init__(
        self,
        zone_cfg: Mapping[str, Any],
        initial_enabled: bool = True,
        preset_temps: Mapping[str, float] | None = None,
        temp_away: float = DEFAULT_TEMP_AWAY,
    ) -> None:
        self.zone_id: str = zone_cfg[CONF_ZONE_ID]
        self.name: str = zone_cfg[CONF_ZONE_NAME]
        self.valve_entity: str = zone_cfg[CONF_VALVE_ENTITY]
        self.temp_sensor: str = zone_cfg[CONF_TEMP_SENSOR]

        self.preset_temps: dict[str, float] = (
            dict(preset_temps)
            if preset_temps
            else preset_temp_map(build_default_presets())
        )
        self.temp_away: float = float(temp_away)

        self.zone_schedule_enabled: bool = bool(
            zone_cfg.get(CONF_ZONE_SCHEDULE_ENABLED, True)
        )
        preset_ids = list(self.preset_temps)
        first_preset = preset_ids[0] if preset_ids else WEEKLY_PRESET_OFF
        self.weekly_schedule: dict[str, list[str]] = (
            normalize_weekly_schedule(
                zone_cfg.get(CONF_WEEKLY_SCHEDULE),
                preset_ids,
                fallback=first_preset,
            )
            or build_default_weekly_schedule(preset_ids)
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

        self.preset_mode: str = first_preset
        self.target_temp: float = float(
            zone_cfg.get(
                CONF_TARGET_TEMP,
                self.preset_temps.get(first_preset, 20.0),
            )
        )
        self.last_scheduled_period: str | None = None
        self.manual_override_until: datetime | None = None
        self.manual_override_restore_preset: str | None = None
        self.hvac_mode_enabled: bool = initial_enabled
        self.current_temp: float | None = None
        self.last_valid_temp: float | None = None
        self.temp_unavailable_since: datetime | None = None
        self.requesting_heat: bool = False
        self.lookahead_inhibited: bool = False
        self.lookahead_skip_reason: str | None = None
        self.forced_open_reason: str | None = None
        self.climate_entity_id: str | None = None

        # Window group runtime state
        self.any_window_open: bool = False
        self.open_window_entities: list[str] = []
        self.window_inhibited: bool = False
        self.window_paused_hvac: bool = False
        self.window_timer_until: datetime | None = None
        self.window_binary_sensor_entity_id: str | None = None

    def get_preset_temp(self, preset: str) -> float | None:
        """Return fixed target temperature for a canonical preset, or None for temporary/none."""
        if preset == PRESET_AWAY:
            return self.temp_away
        return self.preset_temps.get(preset)

    def apply_preset(self, preset: str) -> None:
        """Apply preset mode and update target_temp to the fixed global preset temperature."""
        self.preset_mode = preset
        if preset == PRESET_NONE:
            return
        self.manual_override_until = None
        self.manual_override_restore_preset = None
        if (fixed_temp := self.get_preset_temp(preset)) is not None:
            self.target_temp = fixed_temp

    def _update_hardware_fields(self, zone_cfg: Mapping[str, Any]) -> None:
        """Refresh zone identity, valve entity, and temperature sensor."""
        if (raw_name := zone_cfg.get(CONF_ZONE_NAME)) is not None and str(raw_name).strip():
            self.name = str(raw_name).strip()
        if (raw_valve := zone_cfg.get(CONF_VALVE_ENTITY)) is not None and raw_valve:
            self.valve_entity = str(raw_valve)
        if (raw_sensor := zone_cfg.get(CONF_TEMP_SENSOR)) is not None and raw_sensor:
            self.temp_sensor = str(raw_sensor)

    def _update_schedule_fields(self, zone_cfg: Mapping[str, Any]) -> None:
        """Refresh per-zone schedule flag and weekly schedule matrix."""
        self.zone_schedule_enabled = bool(
            zone_cfg.get(CONF_ZONE_SCHEDULE_ENABLED, self.zone_schedule_enabled)
        )
        preset_ids = list(self.preset_temps)
        first_preset = preset_ids[0] if preset_ids else WEEKLY_PRESET_OFF
        if CONF_WEEKLY_SCHEDULE in zone_cfg:
            self.weekly_schedule = (
                normalize_weekly_schedule(
                    zone_cfg.get(CONF_WEEKLY_SCHEDULE),
                    preset_ids,
                    fallback=first_preset,
                )
                or build_default_weekly_schedule(preset_ids)
            )
        else:
            self.weekly_schedule = remap_invalid_presets_to_off(
                self.weekly_schedule, preset_ids
            )

    def _update_window_fields(self, zone_cfg: Mapping[str, Any]) -> None:
        """Refresh zone window sensor group settings."""
        if CONF_WINDOW_SENSORS in zone_cfg:
            self.window_sensors = [
                str(s) for s in (zone_cfg.get(CONF_WINDOW_SENSORS) or []) if s
            ]
        if CONF_WINDOW_ENABLED in zone_cfg:
            self.window_enabled = bool(zone_cfg[CONF_WINDOW_ENABLED])
        if CONF_WINDOW_DELAY_MINUTES in zone_cfg:
            self.window_delay_minutes = max(1, int(zone_cfg[CONF_WINDOW_DELAY_MINUTES]))

    def sync_global_presets(
        self,
        preset_temps: Mapping[str, float],
        temp_away: float,
    ) -> None:
        """Sync zone reference temperatures and cleanup deleted presets from weekly schedule."""
        self.preset_temps = dict(preset_temps)
        self.temp_away = float(temp_away)
        self.weekly_schedule = remap_invalid_presets_to_off(
            self.weekly_schedule, self.preset_temps
        )
        if (
            self.manual_override_restore_preset is not None
            and self.get_preset_temp(self.manual_override_restore_preset) is None
        ):
            self.manual_override_restore_preset = None
        if self.preset_mode != PRESET_NONE:
            if (fixed_temp := self.get_preset_temp(self.preset_mode)) is not None:
                self.target_temp = fixed_temp
            else:
                self.last_scheduled_period = None

    def update_from_config(
        self,
        zone_cfg: Mapping[str, Any],
        preset_temps: Mapping[str, float] | None = None,
        temp_away: float | None = None,
    ) -> None:
        """Refresh zone settings from updated OptionsFlow configuration."""
        if preset_temps is not None:
            self.preset_temps = dict(preset_temps)
        if temp_away is not None:
            self.temp_away = float(temp_away)
        self._update_hardware_fields(zone_cfg)
        self._update_schedule_fields(zone_cfg)
        self._update_window_fields(zone_cfg)

        if (
            self.preset_mode != PRESET_NONE
            and (fixed_temp := self.get_preset_temp(self.preset_mode)) is not None
        ):
            self.target_temp = fixed_temp

    @property
    def manual_override_remaining_minutes(self) -> int:
        """Return remaining minutes before temporary manual override expires, or 0 if inactive."""
        if self.preset_mode != PRESET_NONE or self.manual_override_until is None:
            return 0
        now = dt_util.utcnow()
        if now >= self.manual_override_until:
            return 0
        return max(1, int(((self.manual_override_until - now).total_seconds() + 59) // 60))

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
        return {
            CONF_ZONE_ID: self.zone_id,
            CONF_ZONE_NAME: self.name,
            CONF_VALVE_ENTITY: self.valve_entity,
            CONF_TEMP_SENSOR: self.temp_sensor,
            CONF_ZONE_SCHEDULE_ENABLED: self.zone_schedule_enabled,
            CONF_WEEKLY_SCHEDULE: {
                day: list(slots) for day, slots in self.weekly_schedule.items()
            },
            CONF_WINDOW_ENABLED: self.window_enabled,
            CONF_WINDOW_SENSORS: list(self.window_sensors),
            CONF_WINDOW_DELAY_MINUTES: self.window_delay_minutes,
            CONF_TARGET_TEMP: self.target_temp,
        }


__all__ = [
    "LOGBOOK_NAME",
    "NOTIFY_PREFIX",
    "PRESET_NONE",
    "RESERVED_PRESET_NAMES",
    "ZoneRuntimeState",
    "build_default_presets",
    "build_default_weekly_schedule",
    "build_unique_preset_id",
    "default_preset_spec_for_index",
    "fmt_temp",
    "normalize_presets",
    "normalize_weekly_schedule",
    "parse_time",
    "preset_temp_map",
    "remap_invalid_presets_to_off",
    "resolve_effective_weekly_cell",
    "resolve_lookahead_next_hour",
    "should_skip_by_lookahead",
    "should_start_heating",
    "slot_index_for_datetime",
]
