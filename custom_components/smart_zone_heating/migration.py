"""Legacy v1.x -> v2.0.0 configuration and entity migration helpers."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_COLD_TOLERANCE,
    CONF_COOLDOWN_ZONE_ID,
    CONF_HOT_TOLERANCE,
    CONF_LOOKAHEAD_ENABLED,
    CONF_MANUAL_SAFETY_ZONE_ID,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_WEEKLY_SCHEDULE,
    CONF_ZONES,
    SCHEDULE_SLOTS,
    SLOT_1,
    SLOT_2,
    SLOT_3,
    SLOT_4,
    SLOT_ENABLE_KEYS,
    SLOT_TEMP_KEYS,
    SLOT_TIME_KEYS,
)

CONF_HYSTERESIS = "hysteresis"
CONF_SMART_MANAGEMENT_ENABLED = "smart_management_enabled"

_LEGACY_SLOT_ENABLE_KEYS: dict[str, str] = {
    SLOT_1: "slot_morning_enabled",
    SLOT_2: "slot_afternoon_enabled",
    SLOT_3: "slot_evening_enabled",
    SLOT_4: "slot_night_enabled",
}

_LEGACY_SLOT_TIME_KEYS: dict[str, tuple[str, ...]] = {
    SLOT_1: ("morning_start_time", "day_start_time"),
    SLOT_2: ("afternoon_start_time",),
    SLOT_3: ("evening_start_time",),
    SLOT_4: ("night_start_time",),
}

_LEGACY_ZONE_TEMP_KEYS: dict[str, tuple[str, ...]] = {
    SLOT_1: ("temp_morning", "temp_day"),
    SLOT_2: ("temp_afternoon", "temp_day"),
    SLOT_3: ("temp_evening", "temp_day"),
    SLOT_4: ("temp_night",),
}

LEGACY_PRESET_ALIASES: dict[str, str] = {
    "day": SLOT_1,
    "giorno": SLOT_1,
    "morning": SLOT_1,
    "mattina": SLOT_1,
    "afternoon": SLOT_2,
    "pomeriggio": SLOT_2,
    "evening": SLOT_3,
    "sera": SLOT_3,
    "night": SLOT_4,
    "notte": SLOT_4,
}

_LEGACY_SWITCH_SUFFIXES: tuple[str, ...] = (
    "_exclusive_control",
    "_slot_morning_enabled",
    "_slot_afternoon_enabled",
    "_slot_evening_enabled",
    "_slot_night_enabled",
)


def _normalize_weekly_cell_v1(raw_val: Any) -> Any:
    """Map legacy slot labels in stored weekly schedule cells to canonical slot_1..4 keys."""
    if not isinstance(raw_val, str):
        return raw_val
    cleaned = raw_val.strip().lower()
    return LEGACY_PRESET_ALIASES.get(cleaned, cleaned)


def _migrate_tolerances_and_lookahead(data: dict[str, Any]) -> None:
    """Convert v1.x single hysteresis and pre-v2 smart_management_enabled into v2.0 keys."""
    if CONF_HYSTERESIS in data:
        legacy_hyst = float(data.pop(CONF_HYSTERESIS))
        data.setdefault(CONF_COLD_TOLERANCE, legacy_hyst)
        data.setdefault(CONF_HOT_TOLERANCE, legacy_hyst)
    if CONF_SMART_MANAGEMENT_ENABLED in data:
        legacy_smart = bool(data.pop(CONF_SMART_MANAGEMENT_ENABLED))
        data.setdefault(CONF_LOOKAHEAD_ENABLED, legacy_smart)


def _first_non_none(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
    """Return the first non-None value matching any candidate key order."""
    for key in keys:
        if (val := mapping.get(key)) is not None:
            return val
    return None


def _migrate_global_schedule_keys(data: dict[str, Any]) -> None:
    """Convert v1.x slot start times and legacy enable flags into canonical slot_1..4 keys."""
    for slot in SCHEDULE_SLOTS:
        legacy_enable_key = _LEGACY_SLOT_ENABLE_KEYS[slot]
        if legacy_enable_key in data:
            legacy_enabled = bool(data.pop(legacy_enable_key))
            data.setdefault(SLOT_ENABLE_KEYS[slot], legacy_enabled)

        legacy_keys = _LEGACY_SLOT_TIME_KEYS[slot]
        if (resolved_time := _first_non_none(data, legacy_keys)) is not None:
            data.setdefault(SLOT_TIME_KEYS[slot], resolved_time)
        for legacy_time_key in legacy_keys:
            data.pop(legacy_time_key, None)


def _migrate_zone_dict(zone_raw: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a single zone configuration dict from v1.x into canonical v2.0 keys."""
    zone = dict(zone_raw)
    for slot in SCHEDULE_SLOTS:
        if (resolved_temp := _first_non_none(zone, _LEGACY_ZONE_TEMP_KEYS[slot])) is not None:
            zone.setdefault(SLOT_TEMP_KEYS[slot], float(resolved_temp))

        legacy_enable_key = _LEGACY_SLOT_ENABLE_KEYS[slot]
        if legacy_enable_key in zone:
            legacy_enabled = bool(zone.pop(legacy_enable_key))
            zone.setdefault(SLOT_ENABLE_KEYS[slot], legacy_enabled)

    for obsoleted in ("temp_day", "temp_morning", "temp_afternoon", "temp_evening", "temp_night"):
        zone.pop(obsoleted, None)

    if isinstance(raw_weekly := zone.get(CONF_WEEKLY_SCHEDULE), Mapping):
        zone[CONF_WEEKLY_SCHEDULE] = {
            day: [_normalize_weekly_cell_v1(cell) for cell in cells]
            for day, cells in raw_weekly.items()
            if isinstance(cells, list)
        }
    return zone


def migrate_v1_to_v2_data(raw_data: Mapping[str, Any]) -> dict[str, Any]:
    """Return a clean v2.0.0 configuration dictionary migrated from a v1.x entry."""
    migrated = dict(raw_data)
    _migrate_tolerances_and_lookahead(migrated)
    _migrate_global_schedule_keys(migrated)

    if isinstance(raw_zones := migrated.get(CONF_ZONES), list):
        migrated[CONF_ZONES] = [
            _migrate_zone_dict(z) for z in raw_zones if isinstance(z, Mapping)
        ]

    cooldown_zone = migrated.get(CONF_COOLDOWN_ZONE_ID)
    manual_zone = migrated.get(CONF_MANUAL_SAFETY_ZONE_ID)
    if cooldown_zone and manual_zone:
        migrated[CONF_USE_SEPARATE_MANUAL_ZONE] = bool(manual_zone != cooldown_zone)

    return migrated


def cleanup_legacy_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove obsolete v1.x number, select, time, and legacy switch entities from registry."""
    ent_reg = er.async_get(hass)
    legacy_switch_uids = {f"{entry.entry_id}{suffix}" for suffix in _LEGACY_SWITCH_SUFFIXES}
    for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if reg_entry.domain in ("number", "select", "time") or (
            reg_entry.domain == "switch" and reg_entry.unique_id in legacy_switch_uids
        ):
            ent_reg.async_remove(reg_entry.entity_id)
