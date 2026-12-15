"""Legacy v1.x/v2.0 -> v2.1.0 configuration and entity migration helpers."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import time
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
    CONF_PRESET_ID,
    CONF_PRESET_NAME,
    CONF_PRESET_TEMP,
    CONF_PRESETS,
    CONF_TEMP_AWAY,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_WEEKLY_SCHEDULE,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONES,
    DEFAULT_TEMP_AWAY,
    MAX_PRESETS,
    PRESET_AWAY,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
    WEEKLY_SLOTS_PER_DAY,
)
from .models import (
    build_default_presets,
    build_default_weekly_schedule,
    normalize_presets,
    normalize_weekly_schedule,
    parse_time,
)

CONF_HYSTERESIS = "hysteresis"
CONF_SMART_MANAGEMENT_ENABLED = "smart_management_enabled"

_LEGACY_SLOT_1 = "slot_1"
_LEGACY_SLOT_2 = "slot_2"
_LEGACY_SLOT_3 = "slot_3"
_LEGACY_SLOT_4 = "slot_4"
_LEGACY_SCHEDULE_SLOTS: tuple[str, ...] = (
    _LEGACY_SLOT_1,
    _LEGACY_SLOT_2,
    _LEGACY_SLOT_3,
    _LEGACY_SLOT_4,
)

_SLOT_ENABLE_KEYS: dict[str, str] = {
    _LEGACY_SLOT_1: "slot_1_enabled",
    _LEGACY_SLOT_2: "slot_2_enabled",
    _LEGACY_SLOT_3: "slot_3_enabled",
    _LEGACY_SLOT_4: "slot_4_enabled",
}

_SLOT_NAME_KEYS: dict[str, str] = {
    _LEGACY_SLOT_1: "slot_1_name",
    _LEGACY_SLOT_2: "slot_2_name",
    _LEGACY_SLOT_3: "slot_3_name",
    _LEGACY_SLOT_4: "slot_4_name",
}

_SLOT_TIME_KEYS: dict[str, str] = {
    _LEGACY_SLOT_1: "slot_1_start_time",
    _LEGACY_SLOT_2: "slot_2_start_time",
    _LEGACY_SLOT_3: "slot_3_start_time",
    _LEGACY_SLOT_4: "slot_4_start_time",
}

_SLOT_TEMP_KEYS: dict[str, str] = {
    _LEGACY_SLOT_1: "temp_slot_1",
    _LEGACY_SLOT_2: "temp_slot_2",
    _LEGACY_SLOT_3: "temp_slot_3",
    _LEGACY_SLOT_4: "temp_slot_4",
}

_DEFAULT_SLOT_NAMES: dict[str, str] = {
    _LEGACY_SLOT_1: "Fascia 1",
    _LEGACY_SLOT_2: "Fascia 2",
    _LEGACY_SLOT_3: "Fascia 3",
    _LEGACY_SLOT_4: "Fascia 4",
}

_DEFAULT_SLOT_TIMES: dict[str, str] = {
    _LEGACY_SLOT_1: "07:00:00",
    _LEGACY_SLOT_2: "13:00:00",
    _LEGACY_SLOT_3: "18:00:00",
    _LEGACY_SLOT_4: "22:00:00",
}

_DEFAULT_SLOT_TEMPS: dict[str, float] = {
    _LEGACY_SLOT_1: 20.5,
    _LEGACY_SLOT_2: 20.5,
    _LEGACY_SLOT_3: 21.0,
    _LEGACY_SLOT_4: 18.0,
}

_LEGACY_SLOT_ENABLE_KEYS: dict[str, str] = {
    _LEGACY_SLOT_1: "slot_morning_enabled",
    _LEGACY_SLOT_2: "slot_afternoon_enabled",
    _LEGACY_SLOT_3: "slot_evening_enabled",
    _LEGACY_SLOT_4: "slot_night_enabled",
}

_LEGACY_SLOT_TIME_KEYS: dict[str, tuple[str, ...]] = {
    _LEGACY_SLOT_1: ("morning_start_time", "day_start_time"),
    _LEGACY_SLOT_2: ("afternoon_start_time",),
    _LEGACY_SLOT_3: ("evening_start_time",),
    _LEGACY_SLOT_4: ("night_start_time",),
}

_LEGACY_ZONE_TEMP_KEYS: dict[str, tuple[str, ...]] = {
    _LEGACY_SLOT_1: ("temp_morning", "temp_day"),
    _LEGACY_SLOT_2: ("temp_afternoon", "temp_day"),
    _LEGACY_SLOT_3: ("temp_evening", "temp_day"),
    _LEGACY_SLOT_4: ("temp_night",),
}

_V1_SLOT_ALIASES: dict[str, str] = {
    "day": _LEGACY_SLOT_1,
    "giorno": _LEGACY_SLOT_1,
    "morning": _LEGACY_SLOT_1,
    "mattina": _LEGACY_SLOT_1,
    "afternoon": _LEGACY_SLOT_2,
    "pomeriggio": _LEGACY_SLOT_2,
    "evening": _LEGACY_SLOT_3,
    "sera": _LEGACY_SLOT_3,
    "night": _LEGACY_SLOT_4,
    "notte": _LEGACY_SLOT_4,
}

_LEGACY_P1 = "preset_1"
_LEGACY_P2 = "preset_2"
_LEGACY_P3 = "preset_3"
_LEGACY_P4 = "preset_4"

LEGACY_PRESET_ALIASES: dict[str, str] = {
    "day": _LEGACY_P1,
    "giorno": _LEGACY_P1,
    "morning": _LEGACY_P1,
    "mattina": _LEGACY_P1,
    "slot_1": _LEGACY_P1,
    "fascia 1": _LEGACY_P1,
    "afternoon": _LEGACY_P2,
    "pomeriggio": _LEGACY_P2,
    "slot_2": _LEGACY_P2,
    "fascia 2": _LEGACY_P2,
    "evening": _LEGACY_P3,
    "sera": _LEGACY_P3,
    "slot_3": _LEGACY_P3,
    "fascia 3": _LEGACY_P3,
    "night": _LEGACY_P4,
    "notte": _LEGACY_P4,
    "slot_4": _LEGACY_P4,
    "fascia 4": _LEGACY_P4,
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
    return _V1_SLOT_ALIASES.get(cleaned, cleaned)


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
    for slot in _LEGACY_SCHEDULE_SLOTS:
        legacy_enable_key = _LEGACY_SLOT_ENABLE_KEYS[slot]
        if legacy_enable_key in data:
            legacy_enabled = bool(data.pop(legacy_enable_key))
            data.setdefault(_SLOT_ENABLE_KEYS[slot], legacy_enabled)

        legacy_keys = _LEGACY_SLOT_TIME_KEYS[slot]
        if (resolved_time := _first_non_none(data, legacy_keys)) is not None:
            data.setdefault(_SLOT_TIME_KEYS[slot], resolved_time)
        for legacy_time_key in legacy_keys:
            data.pop(legacy_time_key, None)


def _migrate_zone_dict(zone_raw: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a single zone configuration dict from v1.x into canonical v2.0 keys."""
    zone = dict(zone_raw)
    for slot in _LEGACY_SCHEDULE_SLOTS:
        if (resolved_temp := _first_non_none(zone, _LEGACY_ZONE_TEMP_KEYS[slot])) is not None:
            zone.setdefault(_SLOT_TEMP_KEYS[slot], float(resolved_temp))

        legacy_enable_key = _LEGACY_SLOT_ENABLE_KEYS[slot]
        if legacy_enable_key in zone:
            legacy_enabled = bool(zone.pop(legacy_enable_key))
            zone.setdefault(_SLOT_ENABLE_KEYS[slot], legacy_enabled)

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


_HALF_HOUR_MINUTES = 30


@dataclass(frozen=True, slots=True)
class _V2ZoneMigrationContext:
    """Bundled conversion metadata for migrating v2.0 weekly matrices into v2.1 presets."""

    slot_times: Mapping[str, time]
    enabled_map: Mapping[str, bool]
    temps_map: Mapping[str, float]
    slot_temp_map: Mapping[tuple[str, float], str]
    valid_preset_ids: Sequence[str]


def _build_weekly_from_legacy_slots(
    slot_times: Mapping[str, time],
    slots_enabled: Mapping[str, bool],
) -> dict[str, list[str]]:
    """Build a 7x48 legacy slot matrix from v2.0 start times and enable flags."""
    candidates: list[tuple[int, str]] = [
        (t.hour * 2 + (1 if t.minute >= _HALF_HOUR_MINUTES else 0), slot)
        for slot in _LEGACY_SCHEDULE_SLOTS
        if slots_enabled.get(slot, True) and (t := slot_times.get(slot)) is not None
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


def _resolve_global_temp_away(
    data: Mapping[str, Any], raw_zones: Sequence[Mapping[str, Any]]
) -> float:
    """Resolve global temp_away from top-level config or first zone legacy value."""
    if (raw_val := data.get(CONF_TEMP_AWAY)) is not None:
        return round(float(raw_val), 1)
    for zone in raw_zones:
        if (z_away := zone.get(CONF_TEMP_AWAY)) is not None:
            return round(float(z_away), 1)
    return DEFAULT_TEMP_AWAY


def _strip_legacy_slot_keys(mapping: dict[str, Any], strip_temp_away: bool = False) -> None:
    """Remove obsolete v2.0 slot keys from a top-level or zone dict."""
    for slot in _LEGACY_SCHEDULE_SLOTS:
        mapping.pop(_SLOT_ENABLE_KEYS[slot], None)
        mapping.pop(_SLOT_NAME_KEYS[slot], None)
        mapping.pop(_SLOT_TIME_KEYS[slot], None)
        mapping.pop(_SLOT_TEMP_KEYS[slot], None)
    if strip_temp_away:
        mapping.pop(CONF_TEMP_AWAY, None)


def _extract_zone_slot_info(
    zone_raw: Mapping[str, Any],
    global_enabled: Mapping[str, bool],
) -> tuple[dict[str, bool], dict[str, float]]:
    """Extract per-zone enabled map and rounded slot temperatures from a v2.0 zone dict."""
    enabled_map = {
        slot: global_enabled[slot] and bool(zone_raw.get(_SLOT_ENABLE_KEYS[slot], True))
        for slot in _LEGACY_SCHEDULE_SLOTS
    }
    temps_map = {
        slot: round(
            float(
                zone_raw.get(_SLOT_TEMP_KEYS[slot])
                if zone_raw.get(_SLOT_TEMP_KEYS[slot]) is not None
                else _DEFAULT_SLOT_TEMPS[slot]
            ),
            1,
        )
        for slot in _LEGACY_SCHEDULE_SLOTS
    }
    return enabled_map, temps_map


def _resolve_cell_v2_to_v3(
    raw_cell: Any,
    ctx: _V2ZoneMigrationContext,
    fallback_preset: str,
) -> str:
    """Resolve one v2.0 weekly schedule cell into a v2.1 preset_id, away, or off."""
    cleaned = str(raw_cell).strip().lower() if isinstance(raw_cell, str) else ""
    if cleaned in (PRESET_AWAY, WEEKLY_PRESET_OFF):
        return cleaned
    if cleaned in _LEGACY_SCHEDULE_SLOTS and ctx.enabled_map.get(cleaned, True):
        return ctx.slot_temp_map.get(
            (cleaned, ctx.temps_map[cleaned]), fallback_preset
        )
    if cleaned in ctx.valid_preset_ids:
        return cleaned
    return WEEKLY_PRESET_OFF


def _collect_slot_temp_groups(
    slot: str,
    zone_infos: Sequence[tuple[str, dict[str, bool], dict[str, float]]],
) -> dict[float, str]:
    """Collect unique rounded temperatures -> first active zone name for one v2.0 slot."""
    temp_first_zone: dict[float, str] = {}
    for z_name, enabled_map, temps_map in zone_infos:
        if enabled_map[slot]:
            temp_first_zone.setdefault(temps_map[slot], z_name)
    return temp_first_zone


def _build_presets_from_v2_slots(
    slot_names: Mapping[str, str],
    zone_infos: Sequence[tuple[str, dict[str, bool], dict[str, float]]],
) -> tuple[list[dict[str, Any]], dict[tuple[str, float], str]]:
    """Convert v2.0 active slot temperatures across zones into 1..10 global presets."""
    presets: list[dict[str, Any]] = []
    slot_temp_map: dict[tuple[str, float], str] = {}

    for slot in _LEGACY_SCHEDULE_SLOTS:
        temp_first_zone = _collect_slot_temp_groups(slot, zone_infos)
        if not temp_first_zone:
            continue

        slot_presets: list[dict[str, Any]] = []
        multi_temps = len(temp_first_zone) > 1
        for temp_val, z_name in temp_first_zone.items():
            if len(presets) >= MAX_PRESETS:
                pool = slot_presets or presets
                nearest = min(
                    pool,
                    key=lambda p, target=temp_val: abs(float(p[CONF_PRESET_TEMP]) - target),
                )
                slot_temp_map[(slot, temp_val)] = str(nearest[CONF_PRESET_ID])
                continue
            pid = f"preset_{len(presets) + 1}"
            p_name = f"{slot_names[slot]} ({z_name})" if multi_temps else slot_names[slot]
            preset_entry = {
                CONF_PRESET_ID: pid,
                CONF_PRESET_NAME: p_name,
                CONF_PRESET_TEMP: temp_val,
            }
            presets.append(preset_entry)
            slot_presets.append(preset_entry)
            slot_temp_map[(slot, temp_val)] = pid

    if not presets:
        presets = build_default_presets(1)
    return normalize_presets(presets), slot_temp_map


def _remap_v2_weekly_matrix(
    raw_weekly: Any,
    ctx: _V2ZoneMigrationContext,
) -> dict[str, list[str]]:
    """Convert a v2.0 weekly schedule (or slot times) to v2.1 global preset_id cells."""
    source_matrix = (
        raw_weekly
        if isinstance(raw_weekly, Mapping) and raw_weekly
        else _build_weekly_from_legacy_slots(ctx.slot_times, ctx.enabled_map)
    )
    fallback_preset = (
        ctx.valid_preset_ids[0] if ctx.valid_preset_ids else WEEKLY_PRESET_OFF
    )
    mapped_days: dict[str, list[str]] = {}
    for day in WEEKDAYS:
        raw_day = source_matrix.get(day)
        cells = list(raw_day) if isinstance(raw_day, list) else []
        cells = (cells + [WEEKLY_PRESET_OFF] * WEEKLY_SLOTS_PER_DAY)[:WEEKLY_SLOTS_PER_DAY]
        mapped_days[day] = [
            _resolve_cell_v2_to_v3(raw_cell, ctx, fallback_preset)
            for raw_cell in cells
        ]
    return mapped_days


def _normalize_existing_v3_data(
    migrated: dict[str, Any], raw_zones: list[Mapping[str, Any]]
) -> dict[str, Any]:
    """Normalize an already-v3 configuration dict and strip any leftover slot keys."""
    presets = normalize_presets(migrated[CONF_PRESETS])
    valid_ids = [str(p[CONF_PRESET_ID]) for p in presets]
    fallback = valid_ids[0] if valid_ids else WEEKLY_PRESET_OFF
    cleaned_zones: list[dict[str, Any]] = []
    for zone_raw in raw_zones:
        zone = dict(zone_raw)
        zone[CONF_WEEKLY_SCHEDULE] = (
            normalize_weekly_schedule(
                zone.get(CONF_WEEKLY_SCHEDULE), valid_ids, fallback=fallback
            )
            or build_default_weekly_schedule(valid_ids)
        )
        _strip_legacy_slot_keys(zone, strip_temp_away=True)
        cleaned_zones.append(zone)
    migrated[CONF_PRESETS] = presets
    migrated[CONF_ZONES] = cleaned_zones
    _strip_legacy_slot_keys(migrated)
    return migrated


def migrate_v2_to_v3_data(raw_data: Mapping[str, Any]) -> dict[str, Any]:
    """Migrate a v2.0 configuration dictionary (4 per-zone slots) into v2.1 global presets."""
    migrated = dict(raw_data)
    raw_zones = [z for z in migrated.get(CONF_ZONES, []) if isinstance(z, Mapping)]
    migrated[CONF_TEMP_AWAY] = _resolve_global_temp_away(migrated, raw_zones)

    if isinstance(migrated.get(CONF_PRESETS), list) and migrated[CONF_PRESETS]:
        return _normalize_existing_v3_data(migrated, raw_zones)

    global_enabled = {
        slot: bool(migrated.get(_SLOT_ENABLE_KEYS[slot], True))
        for slot in _LEGACY_SCHEDULE_SLOTS
    }
    slot_names = {
        slot: str(migrated.get(_SLOT_NAME_KEYS[slot], "") or "").strip()
        or _DEFAULT_SLOT_NAMES[slot]
        for slot in _LEGACY_SCHEDULE_SLOTS
    }
    slot_times = {
        slot: parse_time(migrated.get(_SLOT_TIME_KEYS[slot]), _DEFAULT_SLOT_TIMES[slot])
        for slot in _LEGACY_SCHEDULE_SLOTS
    }

    zone_infos: list[tuple[str, dict[str, bool], dict[str, float]]] = []
    for z_raw in raw_zones:
        z_name = str(z_raw.get(CONF_ZONE_NAME) or z_raw.get(CONF_ZONE_ID) or "Zona")
        enabled_map, temps_map = _extract_zone_slot_info(z_raw, global_enabled)
        zone_infos.append((z_name, enabled_map, temps_map))

    presets, slot_temp_map = _build_presets_from_v2_slots(slot_names, zone_infos)
    valid_ids = [str(p[CONF_PRESET_ID]) for p in presets]

    migrated_zones: list[dict[str, Any]] = []
    for z_raw, (_, enabled_map, temps_map) in zip(raw_zones, zone_infos, strict=True):
        zone = dict(z_raw)
        ctx = _V2ZoneMigrationContext(
            slot_times=slot_times,
            enabled_map=enabled_map,
            temps_map=temps_map,
            slot_temp_map=slot_temp_map,
            valid_preset_ids=valid_ids,
        )
        zone[CONF_WEEKLY_SCHEDULE] = _remap_v2_weekly_matrix(
            zone.get(CONF_WEEKLY_SCHEDULE), ctx
        )
        _strip_legacy_slot_keys(zone, strip_temp_away=True)
        migrated_zones.append(zone)

    migrated[CONF_PRESETS] = presets
    migrated[CONF_ZONES] = migrated_zones
    _strip_legacy_slot_keys(migrated)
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
