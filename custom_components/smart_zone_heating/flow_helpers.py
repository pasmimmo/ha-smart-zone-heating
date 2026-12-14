"""Shared schema builders, selectors, and validation helpers for ConfigFlow and OptionsFlow."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.util import slugify

from .const import (
    CONF_COLD_TOLERANCE,
    CONF_COOLDOWN_ENABLED,
    CONF_COOLDOWN_MINUTES,
    CONF_COOLDOWN_ZONE_ID,
    CONF_EXCLUSIVE_CONTROL,
    CONF_HEATER_ENTITY,
    CONF_HOT_TOLERANCE,
    CONF_MANUAL_SAFETY_ENABLED,
    CONF_MANUAL_SAFETY_ZONE_ID,
    CONF_NOTIFY_ERROR_REPEAT_MINUTES,
    CONF_NOTIFY_LEVEL,
    CONF_NOTIFY_REPEAT_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_WARNING_REPEAT_MINUTES,
    CONF_POWER_GRACE_SECONDS,
    CONF_POWER_SENSOR,
    CONF_POWER_THRESHOLD_WATT,
    CONF_SCHEDULE_ENABLED,
    CONF_SYSTEM_NAME,
    CONF_TARGET_TEMP,
    CONF_TEMP_AWAY,
    CONF_TEMP_SENSOR,
    CONF_USE_POWER_SENSOR,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_VALVE_ENTITY,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONE_SCHEDULE_ENABLED,
    DEFAULT_COLD_TOLERANCE,
    DEFAULT_COOLDOWN_MINUTES,
    DEFAULT_HOT_TOLERANCE,
    DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES,
    DEFAULT_NOTIFY_LEVEL,
    DEFAULT_NOTIFY_REPEAT_ENABLED,
    DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES,
    DEFAULT_POWER_GRACE_SECONDS,
    DEFAULT_POWER_THRESHOLD_WATT,
    DEFAULT_SLOT_NAMES,
    DEFAULT_SLOT_TEMPS,
    DEFAULT_SLOT_TIMES,
    DEFAULT_TEMP_AWAY,
    DEFAULT_WINDOW_DELAY_MINUTES,
    DOMAIN,
    NOTIFY_LEVELS,
    SCHEDULE_SLOTS,
    SLOT_1,
    SLOT_ENABLE_KEYS,
    SLOT_LEGACY_TIME_KEYS,
    SLOT_NAME_KEYS,
    SLOT_TEMP_KEYS,
    SLOT_TIME_KEYS,
)
from .models import read_slot_enabled_from_cfg, read_slot_temp_from_cfg

CONF_SELECTED_ZONE_ID = "selected_zone_id"
CONF_EDIT_ANOTHER_ZONE = "edit_another_zone"
RESERVED_PRESET_NAMES = {"none", "nessuno", "away", "fuori casa"}

_DOCS_BASE = "https://github.com/pasmimmo/ha-smart-zone-heating/blob/main/docs"
DOC_SECTION_ANCHORS: dict[str, tuple[str, str]] = {
    "user": (
        "wizard-passo-1-configurazione-termostati-e-zone",
        "wizard-step-1-thermostats-and-zones-setup",
    ),
    "schedule_hours": (
        "wizard-passo-1b-fasce-orarie-personalizzabili",
        "wizard-step-1b-customizable-schedule-slots",
    ),
    "zone": (
        "wizard-passo-2-termostato-e-finestre-di-zona",
        "wizard-step-2-zone-thermostat-and-windows",
    ),
    "wizard_generator": (
        "wizard-passo-3-generatore-smaltimento-e-ciclo-vita",
        "wizard-step-3-heat-generator-dissipation-and-lifecycle",
    ),
    "wizard_notifications": (
        "wizard-passo-4-notifiche-opzionali",
        "wizard-step-4-optional-notifications",
    ),
    "options_init": (
        "-6-configurazione-impianto-menu-ingranaggio-configura--6-sezioni",
        "-6-system-configuration-gear-menu-configure--6-sections",
    ),
    "general_settings": (
        "1-generale-tolleranze-e-controllo-esclusivo",
        "1-general-tolerances-and-exclusive-control",
    ),
    "generator_cooldown": (
        "2-generatore-di-calore-e-smaltimento-residuo",
        "2-heat-generator-and-residual-heat-dissipation",
    ),
    "power_and_safety": (
        "3-sensore-watt-ciclo-vita-e-accensione-manuale",
        "3-watt-sensor-lifecycle-and-manual-ignition-safety",
    ),
    "schedule_slots": (
        "4-fasce-orarie-abilitazione-nomi-e-orari",
        "4-schedule-slots-enable-custom-names-and-start-times",
    ),
    "zone_config": (
        "5-zone-e-piani-sensori-preset-fissi-e-finestre",
        "5-zones-and-floors-sensors-fixed-presets-and-windows",
    ),
    "notifications": (
        "6-notifiche-e-livello-avvisi",
        "6-notifications-and-alert-level",
    ),
}


def build_doc_url(hass: HomeAssistant | None, section_key: str) -> str:
    """Build localized documentation URL targeting a specific section anchor."""
    anchors = DOC_SECTION_ANCHORS.get(section_key, DOC_SECTION_ANCHORS["options_init"])
    lang = str(getattr(getattr(hass, "config", None), "language", "it") or "it")
    if lang.lower().startswith("it"):
        return f"{_DOCS_BASE}/IT.md#{anchors[0]}"
    return f"{_DOCS_BASE}/EN.md#{anchors[1]}"


def build_zone_select_options(
    zones: list[dict[str, Any]],
) -> list[selector.SelectOptionDict]:
    """Build dropdown options for zone selection."""
    return [
        selector.SelectOptionDict(value=z[CONF_ZONE_ID], label=z[CONF_ZONE_NAME])
        for z in zones
    ]


ZONE_ACTION_ADD = "__add_zone__"
ZONE_ACTION_REMOVE = "__remove_zone__"
CONF_REMOVE_ZONE_ID = "remove_zone_id"


def build_zone_manage_options(
    hass: HomeAssistant, zones: list[dict[str, Any]]
) -> list[selector.SelectOptionDict]:
    """Build dropdown options for Zone Section 5 including Add/Remove actions."""
    options = build_zone_select_options(zones)
    is_it = str(getattr(hass.config, "language", "it") or "it").lower().startswith("it")
    add_label = (
        "➕ Aggiungi nuovo piano / zona" if is_it else "➕ Add new floor / zone"
    )
    options.append(selector.SelectOptionDict(value=ZONE_ACTION_ADD, label=add_label))
    if len(zones) > 1:
        rem_label = (
            "🗑️ Rimuovi un piano / zona" if is_it else "🗑️ Remove a floor / zone"
        )
        options.append(
            selector.SelectOptionDict(value=ZONE_ACTION_REMOVE, label=rem_label)
        )
    return options


def build_unique_zone_id(
    existing_zones: list[Mapping[str, Any]], zone_name: str
) -> str:
    """Generate a unique slugified zone_id avoiding collisions with existing zones."""
    existing_ids = {str(z.get(CONF_ZONE_ID, "")) for z in existing_zones}
    idx = len(existing_zones) + 1
    slug = slugify(zone_name) or "zone"
    candidate = f"zone_{idx}_{slug}"
    while candidate in existing_ids:
        idx += 1
        candidate = f"zone_{idx}_{slug}"
    return candidate


def remove_zone_entities(
    hass: HomeAssistant, entry_id: str, zone_id: str
) -> None:
    """Remove Entity Registry entries belonging to a deleted zone."""
    ent_reg = er.async_get(hass)
    targets = (
        ("climate", f"{entry_id}_{zone_id}_climate"),
        ("sensor", f"{entry_id}_{zone_id}_diag_temp"),
        ("sensor", f"{entry_id}_{zone_id}_diag_valve"),
        ("binary_sensor", f"{entry_id}_{zone_id}_window_group"),
    )
    for domain, unique_id in targets:
        if entity_id := ent_reg.async_get_entity_id(domain, DOMAIN, unique_id):
            ent_reg.async_remove(entity_id)


def temp_selector() -> selector.NumberSelector:
    """Return standard temperature box selector."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=5.0,
            max=30.0,
            step=0.5,
            unit_of_measurement="°C",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def tolerance_selector() -> selector.NumberSelector:
    """Return cold/hot tolerance box selector in °C."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0.0,
            max=2.0,
            step=0.1,
            unit_of_measurement="°C",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def window_delay_selector() -> selector.NumberSelector:
    """Return window shutdown delay selector in minutes."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=1,
            max=180,
            step=5,
            unit_of_measurement="min",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def get_excluded_szh_temp_sensors(hass: HomeAssistant) -> list[str]:
    """Return SZH's own diagnostic temperature sensors so they cannot be picked as inputs."""
    ent_reg = er.async_get(hass)
    return [
        reg_entry.entity_id
        for reg_entry in ent_reg.entities.values()
        if reg_entry.platform == DOMAIN and reg_entry.domain == "sensor"
    ]


def build_notify_service_options(
    hass: HomeAssistant, current_service: str | None
) -> list[selector.SelectOptionDict]:
    """Build dropdown options for notification service selection."""
    candidates: set[str] = set()
    if current_service and current_service != "none":
        candidates.add(current_service)
    for svc_name in hass.services.async_services().get("notify", {}):
        candidates.add(f"notify.{svc_name}")

    options = [selector.SelectOptionDict(value="none", label="Off / None")]
    options.extend(
        selector.SelectOptionDict(value=svc, label=svc)
        for svc in sorted(candidates)
    )
    return options


def resolve_slot_time_default(data: Mapping[str, Any], slot: str) -> str:
    """Resolve slot start time string with fallback for legacy config keys."""
    raw = data.get(SLOT_TIME_KEYS[slot])
    if raw is None:
        for legacy_key in SLOT_LEGACY_TIME_KEYS[slot]:
            if (legacy_val := data.get(legacy_key)) is not None:
                raw = legacy_val
                break
    return str(raw or DEFAULT_SLOT_TIMES[slot])


def resolve_slot_name_default(data: Mapping[str, Any], slot: str) -> str:
    """Resolve custom slot name with default fallback."""
    raw = str(data.get(SLOT_NAME_KEYS[slot], "") or "").strip()
    return raw or DEFAULT_SLOT_NAMES[slot]


def build_slot_placeholders(data: Mapping[str, Any]) -> dict[str, str]:
    """Build description placeholders summarizing custom slot names, times, and status."""
    placeholders: dict[str, str] = {}
    for idx, slot in enumerate(SCHEDULE_SLOTS, start=1):
        name = resolve_slot_name_default(data, slot)
        enabled = read_slot_enabled_from_cfg(data, slot)
        time_str = resolve_slot_time_default(data, slot)[:5]
        state_lbl = "ON" if enabled else "OFF"
        placeholders[f"slot_{idx}_info"] = f"{name} ({time_str}, {state_lbl})"
    return placeholders


def validate_schedule_slots(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Ensure custom slot names are non-empty, unique, and not reserved preset names."""
    errors: dict[str, str] = {}
    seen: set[str] = set()
    for slot in SCHEDULE_SLOTS:
        name_key = SLOT_NAME_KEYS[slot]
        name = str(user_input.get(name_key, "") or "").strip()
        if not name:
            errors[name_key] = "empty_slot_name"
            continue
        lowered = name.lower()
        if lowered in RESERVED_PRESET_NAMES:
            errors[name_key] = "reserved_slot_name"
            continue
        if lowered in seen:
            errors[name_key] = "duplicate_slot_name"
            continue
        seen.add(lowered)
    return errors


def validate_power_and_safety(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Validate Watt monitoring form (power_sensor required when use_power_sensor is active)."""
    if user_input.get(CONF_USE_POWER_SENSOR) and not user_input.get(CONF_POWER_SENSOR):
        return {CONF_POWER_SENSOR: "power_sensor_required"}
    return {}


def apply_schedule_slots_input(
    target: dict[str, Any],
    user_input: Mapping[str, Any],
    include_master_toggle: bool = False,
) -> None:
    """Apply validated schedule slot fields onto a target configuration dict."""
    if include_master_toggle:
        target[CONF_SCHEDULE_ENABLED] = bool(
            user_input.get(CONF_SCHEDULE_ENABLED, True)
        )
    for slot in SCHEDULE_SLOTS:
        target[SLOT_ENABLE_KEYS[slot]] = bool(
            user_input.get(SLOT_ENABLE_KEYS[slot], True)
        )
        target[SLOT_NAME_KEYS[slot]] = str(
            user_input.get(SLOT_NAME_KEYS[slot], DEFAULT_SLOT_NAMES[slot])
        ).strip()
        target[SLOT_TIME_KEYS[slot]] = user_input.get(
            SLOT_TIME_KEYS[slot], DEFAULT_SLOT_TIMES[slot]
        )


def build_zone_dict_from_setup(
    zone_id: str, user_input: Mapping[str, Any]
) -> dict[str, Any]:
    """Build normalized zone configuration dict from Wizard Step 2 input."""
    temp_slot_1 = float(
        user_input.get(SLOT_TEMP_KEYS[SLOT_1], DEFAULT_SLOT_TEMPS[SLOT_1])
    )
    window_sensors = [
        str(s) for s in (user_input.get(CONF_WINDOW_SENSORS) or []) if s
    ]
    window_delay = int(
        user_input.get(CONF_WINDOW_DELAY_MINUTES, DEFAULT_WINDOW_DELAY_MINUTES)
    )
    zone_dict: dict[str, Any] = {
        CONF_ZONE_ID: zone_id,
        CONF_ZONE_NAME: str(user_input[CONF_ZONE_NAME]).strip(),
        CONF_VALVE_ENTITY: user_input[CONF_VALVE_ENTITY],
        CONF_TEMP_SENSOR: user_input[CONF_TEMP_SENSOR],
        CONF_TEMP_AWAY: float(user_input.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY)),
        CONF_ZONE_SCHEDULE_ENABLED: True,
        CONF_WINDOW_ENABLED: bool(window_sensors),
        CONF_WINDOW_SENSORS: window_sensors,
        CONF_WINDOW_DELAY_MINUTES: window_delay,
        CONF_TARGET_TEMP: temp_slot_1,
    }
    for slot in SCHEDULE_SLOTS:
        zone_dict[SLOT_TEMP_KEYS[slot]] = float(
            user_input.get(SLOT_TEMP_KEYS[slot], DEFAULT_SLOT_TEMPS[slot])
        )
        zone_dict[SLOT_ENABLE_KEYS[slot]] = True
    return zone_dict


def build_general_settings_schema(data: Mapping[str, Any]) -> vol.Schema:
    """Build OptionsFlow schema for General Settings, Cold/Hot Tolerances, and Exclusive Control."""
    tol_sel = tolerance_selector()
    return vol.Schema(
        {
            vol.Required(
                CONF_SYSTEM_NAME,
                default=str(data.get(CONF_SYSTEM_NAME, "Riscaldamento Casa")),
            ): selector.TextSelector(),
            vol.Required(
                CONF_COLD_TOLERANCE,
                default=float(data.get(CONF_COLD_TOLERANCE, DEFAULT_COLD_TOLERANCE)),
            ): tol_sel,
            vol.Required(
                CONF_HOT_TOLERANCE,
                default=float(data.get(CONF_HOT_TOLERANCE, DEFAULT_HOT_TOLERANCE)),
            ): tol_sel,
            vol.Required(
                CONF_EXCLUSIVE_CONTROL,
                default=bool(data.get(CONF_EXCLUSIVE_CONTROL, False)),
            ): selector.BooleanSelector(),
        }
    )


def build_generator_cooldown_schema(
    zones: list[dict[str, Any]], data: Mapping[str, Any]
) -> vol.Schema:
    """Build OptionsFlow schema for Heat Generator switch and Residual Heat Dissipation."""
    zone_options = build_zone_select_options(zones)
    default_zone_id = zones[0][CONF_ZONE_ID] if zones else ""
    heater_default = data.get(CONF_HEATER_ENTITY)
    heater_key = (
        vol.Required(CONF_HEATER_ENTITY, default=heater_default)
        if heater_default
        else vol.Required(CONF_HEATER_ENTITY)
    )
    return vol.Schema(
        {
            heater_key: selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["switch", "input_boolean"])
            ),
            vol.Required(
                CONF_COOLDOWN_ENABLED,
                default=bool(data.get(CONF_COOLDOWN_ENABLED, True)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_COOLDOWN_ZONE_ID,
                default=data.get(CONF_COOLDOWN_ZONE_ID, default_zone_id),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=zone_options,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_COOLDOWN_MINUTES,
                default=int(data.get(CONF_COOLDOWN_MINUTES, DEFAULT_COOLDOWN_MINUTES)),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=240,
                    step=5,
                    unit_of_measurement="min",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
    )


def build_power_and_safety_schema(
    zones: list[dict[str, Any]], data: Mapping[str, Any]
) -> vol.Schema:
    """Build OptionsFlow schema for Watt Power Monitoring and Manual Ignition Safety."""
    zone_options = build_zone_select_options(zones)
    default_manual_zone = (
        data.get(CONF_MANUAL_SAFETY_ZONE_ID)
        or data.get(CONF_COOLDOWN_ZONE_ID)
        or (zones[0][CONF_ZONE_ID] if zones else "")
    )
    current_power_sensor = data.get(CONF_POWER_SENSOR) or None
    power_key = (
        vol.Optional(
            CONF_POWER_SENSOR,
            description={"suggested_value": current_power_sensor},
        )
        if current_power_sensor
        else vol.Optional(CONF_POWER_SENSOR)
    )
    default_use_power = bool(
        data.get(CONF_USE_POWER_SENSOR, bool(current_power_sensor))
    )
    return vol.Schema(
        {
            vol.Required(
                CONF_USE_POWER_SENSOR,
                default=default_use_power,
            ): selector.BooleanSelector(),
            power_key: selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["sensor", "input_number"])
            ),
            vol.Required(
                CONF_POWER_THRESHOLD_WATT,
                default=float(
                    data.get(CONF_POWER_THRESHOLD_WATT, DEFAULT_POWER_THRESHOLD_WATT)
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1.0,
                    max=1000.0,
                    step=1.0,
                    unit_of_measurement="W",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_POWER_GRACE_SECONDS,
                default=int(
                    data.get(CONF_POWER_GRACE_SECONDS, DEFAULT_POWER_GRACE_SECONDS)
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0,
                    max=600,
                    step=5,
                    unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_MANUAL_SAFETY_ENABLED,
                default=bool(data.get(CONF_MANUAL_SAFETY_ENABLED, True)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_MANUAL_SAFETY_ZONE_ID,
                default=default_manual_zone,
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=zone_options,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


def _repeat_minutes_selector() -> selector.NumberSelector:
    """Return repeat notification interval selector in minutes (0 disables repetition)."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=240,
            step=1,
            unit_of_measurement="min",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def build_notifications_schema(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> vol.Schema:
    """Build schema for notification service, minimum level, and repeat intervals."""
    current_service = data.get(CONF_NOTIFY_SERVICE) or "none"
    current_level = data.get(CONF_NOTIFY_LEVEL, DEFAULT_NOTIFY_LEVEL)
    if current_level not in NOTIFY_LEVELS:
        current_level = DEFAULT_NOTIFY_LEVEL
    repeat_sel = _repeat_minutes_selector()
    return vol.Schema(
        {
            vol.Required(
                CONF_NOTIFY_SERVICE,
                default=current_service,
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=build_notify_service_options(hass, current_service),
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_NOTIFY_LEVEL,
                default=current_level,
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=NOTIFY_LEVELS,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="notify_level",
                )
            ),
            vol.Required(
                CONF_NOTIFY_REPEAT_ENABLED,
                default=bool(
                    data.get(CONF_NOTIFY_REPEAT_ENABLED, DEFAULT_NOTIFY_REPEAT_ENABLED)
                ),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_NOTIFY_ERROR_REPEAT_MINUTES,
                default=int(
                    data.get(
                        CONF_NOTIFY_ERROR_REPEAT_MINUTES,
                        DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES,
                    )
                ),
            ): repeat_sel,
            vol.Required(
                CONF_NOTIFY_WARNING_REPEAT_MINUTES,
                default=int(
                    data.get(
                        CONF_NOTIFY_WARNING_REPEAT_MINUTES,
                        DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES,
                    )
                ),
            ): repeat_sel,
        }
    )


def apply_zone_config_input(
    zone_data: Mapping[str, Any], user_input: Mapping[str, Any]
) -> dict[str, Any]:
    """Build updated zone configuration dict from OptionsFlow zone_config input."""
    updated = dict(zone_data)
    if raw_name := str(user_input.get(CONF_ZONE_NAME, "")).strip():
        updated[CONF_ZONE_NAME] = raw_name
    if raw_valve := user_input.get(CONF_VALVE_ENTITY):
        updated[CONF_VALVE_ENTITY] = str(raw_valve)
    if raw_sensor := user_input.get(CONF_TEMP_SENSOR):
        updated[CONF_TEMP_SENSOR] = str(raw_sensor)

    updated[CONF_ZONE_SCHEDULE_ENABLED] = bool(
        user_input.get(CONF_ZONE_SCHEDULE_ENABLED, True)
    )
    for slot in SCHEDULE_SLOTS:
        enable_key = SLOT_ENABLE_KEYS[slot]
        temp_key = SLOT_TEMP_KEYS[slot]
        updated[enable_key] = bool(user_input.get(enable_key, True))
        updated[temp_key] = float(user_input.get(temp_key, DEFAULT_SLOT_TEMPS[slot]))

    updated[CONF_TEMP_AWAY] = float(
        user_input.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY)
    )
    updated[CONF_WINDOW_ENABLED] = bool(user_input.get(CONF_WINDOW_ENABLED, False))
    updated[CONF_WINDOW_SENSORS] = [
        str(s) for s in (user_input.get(CONF_WINDOW_SENSORS) or []) if s
    ]
    updated[CONF_WINDOW_DELAY_MINUTES] = int(
        user_input.get(CONF_WINDOW_DELAY_MINUTES, DEFAULT_WINDOW_DELAY_MINUTES)
    )
    return updated


def apply_notifications_input(
    target: dict[str, Any], user_input: Mapping[str, Any]
) -> None:
    """Apply notification service, level, and repeat settings onto a target config dict."""
    raw_svc = user_input.get(CONF_NOTIFY_SERVICE)
    target[CONF_NOTIFY_SERVICE] = (
        None if not raw_svc or raw_svc == "none" else str(raw_svc)
    )
    target[CONF_NOTIFY_LEVEL] = str(
        user_input.get(CONF_NOTIFY_LEVEL, DEFAULT_NOTIFY_LEVEL)
    )
    target[CONF_NOTIFY_REPEAT_ENABLED] = bool(
        user_input.get(CONF_NOTIFY_REPEAT_ENABLED, DEFAULT_NOTIFY_REPEAT_ENABLED)
    )
    target[CONF_NOTIFY_ERROR_REPEAT_MINUTES] = max(
        0,
        int(
            user_input.get(
                CONF_NOTIFY_ERROR_REPEAT_MINUTES,
                DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES,
            )
        ),
    )
    target[CONF_NOTIFY_WARNING_REPEAT_MINUTES] = max(
        0,
        int(
            user_input.get(
                CONF_NOTIFY_WARNING_REPEAT_MINUTES,
                DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES,
            )
        ),
    )


def build_schedule_slots_schema(
    data: Mapping[str, Any], include_master_toggle: bool = False
) -> vol.Schema:
    """Build schema for the 4 customizable schedule slots (toggle, custom name, start time)."""
    fields: dict[Any, Any] = {}
    if include_master_toggle:
        fields[
            vol.Required(
                CONF_SCHEDULE_ENABLED,
                default=bool(data.get(CONF_SCHEDULE_ENABLED, True)),
            )
        ] = selector.BooleanSelector()

    for slot in SCHEDULE_SLOTS:
        fields[
            vol.Required(
                SLOT_ENABLE_KEYS[slot], default=read_slot_enabled_from_cfg(data, slot)
            )
        ] = selector.BooleanSelector()
        fields[
            vol.Required(
                SLOT_NAME_KEYS[slot], default=resolve_slot_name_default(data, slot)
            )
        ] = selector.TextSelector()
        fields[
            vol.Required(
                SLOT_TIME_KEYS[slot], default=resolve_slot_time_default(data, slot)
            )
        ] = selector.TimeSelector()
    return vol.Schema(fields)


def build_zone_setup_schema(
    zone_num: int, zone_count: int
) -> vol.Schema:
    """Build ConfigFlow Step 2 schema for a zone/floor."""
    default_name = f"Piano {zone_num}" if zone_count <= 3 else f"Zona {zone_num}"
    temp_sel = temp_selector()
    schema_fields: dict[Any, Any] = {
        vol.Required(CONF_ZONE_NAME, default=default_name): selector.TextSelector(),
        vol.Required(CONF_VALVE_ENTITY): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["switch", "input_boolean"])
        ),
        vol.Required(CONF_TEMP_SENSOR): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["sensor", "input_number"])
        ),
    }
    for slot in SCHEDULE_SLOTS:
        schema_fields[
            vol.Required(SLOT_TEMP_KEYS[slot], default=DEFAULT_SLOT_TEMPS[slot])
        ] = temp_sel
    schema_fields.update(
        {
            vol.Required(CONF_TEMP_AWAY, default=DEFAULT_TEMP_AWAY): temp_sel,
            vol.Optional(CONF_WINDOW_SENSORS, default=[]): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor", multiple=True)
            ),
            vol.Required(
                CONF_WINDOW_DELAY_MINUTES, default=DEFAULT_WINDOW_DELAY_MINUTES
            ): window_delay_selector(),
        }
    )
    return vol.Schema(schema_fields)


def build_zone_config_schema(
    hass: HomeAssistant, zone_data: Mapping[str, Any], allow_another_zone: bool
) -> vol.Schema:
    """Build OptionsFlow schema for editing zone hardware, schedule toggles, presets, and windows."""
    temp_sel = temp_selector()
    window_sensors = list(zone_data.get(CONF_WINDOW_SENSORS) or [])
    excluded_sensors = get_excluded_szh_temp_sensors(hass)

    fields: dict[Any, Any] = {
        vol.Required(
            CONF_ZONE_NAME,
            default=str(zone_data.get(CONF_ZONE_NAME, "Zona")),
        ): selector.TextSelector(),
        vol.Required(
            CONF_VALVE_ENTITY,
            default=str(zone_data.get(CONF_VALVE_ENTITY, "")),
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["switch", "input_boolean"])
        ),
        vol.Required(
            CONF_TEMP_SENSOR,
            default=str(zone_data.get(CONF_TEMP_SENSOR, "")),
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(
                domain=["sensor", "input_number"],
                exclude_entities=excluded_sensors,
            )
        ),
        vol.Required(
            CONF_ZONE_SCHEDULE_ENABLED,
            default=bool(zone_data.get(CONF_ZONE_SCHEDULE_ENABLED, True)),
        ): selector.BooleanSelector(),
    }
    for slot in SCHEDULE_SLOTS:
        fields[
            vol.Required(
                SLOT_ENABLE_KEYS[slot],
                default=read_slot_enabled_from_cfg(zone_data, slot),
            )
        ] = selector.BooleanSelector()

    for slot in SCHEDULE_SLOTS:
        fields[
            vol.Required(
                SLOT_TEMP_KEYS[slot],
                default=read_slot_temp_from_cfg(zone_data, slot),
            )
        ] = temp_sel

    fields.update(
        {
            vol.Required(
                CONF_TEMP_AWAY,
                default=float(zone_data.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY)),
            ): temp_sel,
            vol.Required(
                CONF_WINDOW_ENABLED,
                default=bool(zone_data.get(CONF_WINDOW_ENABLED, bool(window_sensors))),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_WINDOW_SENSORS,
                default=window_sensors,
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="binary_sensor", multiple=True)
            ),
            vol.Required(
                CONF_WINDOW_DELAY_MINUTES,
                default=int(
                    zone_data.get(
                        CONF_WINDOW_DELAY_MINUTES, DEFAULT_WINDOW_DELAY_MINUTES
                    )
                ),
            ): window_delay_selector(),
        }
    )
    if allow_another_zone:
        fields[vol.Required(CONF_EDIT_ANOTHER_ZONE, default=False)] = (
            selector.BooleanSelector()
        )
    return vol.Schema(fields)


def build_wizard_heater_schema(data: Mapping[str, Any]) -> vol.Schema:
    """Build Wizard Step 3 schema for Heater, Exclusive Control, and Cooldown toggle."""
    heater_default = data.get(CONF_HEATER_ENTITY)
    heater_key = (
        vol.Required(CONF_HEATER_ENTITY, default=heater_default)
        if heater_default
        else vol.Required(CONF_HEATER_ENTITY)
    )
    return vol.Schema(
        {
            heater_key: selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["switch", "input_boolean"])
            ),
            vol.Required(
                CONF_EXCLUSIVE_CONTROL,
                default=bool(data.get(CONF_EXCLUSIVE_CONTROL, False)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_COOLDOWN_ENABLED,
                default=bool(data.get(CONF_COOLDOWN_ENABLED, True)),
            ): selector.BooleanSelector(),
        }
    )


def build_wizard_cooldown_schema(
    zones: list[dict[str, Any]], data: Mapping[str, Any], default_use_power: bool
) -> vol.Schema:
    """Build Wizard Step 3b schema for Cooldown zone, Power lifecycle toggle, and fallback timer."""
    zone_options = build_zone_select_options(zones)
    default_zone_id = zones[0][CONF_ZONE_ID] if zones else ""
    return vol.Schema(
        {
            vol.Required(
                CONF_COOLDOWN_ZONE_ID,
                default=data.get(CONF_COOLDOWN_ZONE_ID, default_zone_id),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=zone_options,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_USE_POWER_SENSOR,
                default=default_use_power,
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_COOLDOWN_MINUTES,
                default=int(data.get(CONF_COOLDOWN_MINUTES, DEFAULT_COOLDOWN_MINUTES)),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=240,
                    step=5,
                    unit_of_measurement="min",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
    )


def build_wizard_power_schema(data: Mapping[str, Any]) -> vol.Schema:
    """Build Wizard Step 3c schema for Generator Lifecycle Estimation (Watt sensor)."""
    current_power_sensor = data.get(CONF_POWER_SENSOR)
    power_key = (
        vol.Required(CONF_POWER_SENSOR, default=current_power_sensor)
        if current_power_sensor
        else vol.Required(CONF_POWER_SENSOR)
    )
    return vol.Schema(
        {
            power_key: selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["sensor", "input_number"])
            ),
            vol.Required(
                CONF_POWER_THRESHOLD_WATT,
                default=float(
                    data.get(CONF_POWER_THRESHOLD_WATT, DEFAULT_POWER_THRESHOLD_WATT)
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1.0,
                    max=1000.0,
                    step=1.0,
                    unit_of_measurement="W",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_POWER_GRACE_SECONDS,
                default=int(
                    data.get(CONF_POWER_GRACE_SECONDS, DEFAULT_POWER_GRACE_SECONDS)
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0,
                    max=600,
                    step=5,
                    unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
    )


def build_wizard_manual_safety_schema(data: Mapping[str, Any]) -> vol.Schema:
    """Build Wizard Step 3d schema for Manual Ignition Detection."""
    return vol.Schema(
        {
            vol.Required(
                CONF_MANUAL_SAFETY_ENABLED,
                default=bool(data.get(CONF_MANUAL_SAFETY_ENABLED, True)),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_USE_SEPARATE_MANUAL_ZONE,
                default=bool(data.get(CONF_USE_SEPARATE_MANUAL_ZONE, False)),
            ): selector.BooleanSelector(),
        }
    )


def build_wizard_manual_zone_schema(
    zones: list[dict[str, Any]], data: Mapping[str, Any]
) -> vol.Schema:
    """Build Wizard Step 3e schema for dedicated Manual Ignition Safety zone selection."""
    zone_options = build_zone_select_options(zones)
    default_zone_id = (
        data.get(CONF_MANUAL_SAFETY_ZONE_ID)
        or data.get(CONF_COOLDOWN_ZONE_ID)
        or (zones[0][CONF_ZONE_ID] if zones else "")
    )
    return vol.Schema(
        {
            vol.Required(
                CONF_MANUAL_SAFETY_ZONE_ID, default=default_zone_id
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=zone_options,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )
