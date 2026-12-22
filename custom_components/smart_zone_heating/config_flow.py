"""Config flow and Options flow for Smart Zone Heating integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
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
    CONF_PRESET_COUNT,
    CONF_PRESET_ID,
    CONF_PRESET_NAME,
    CONF_PRESET_TEMP,
    CONF_PRESETS,
    CONF_SCHEDULE_ENABLED,
    CONF_SYSTEM_NAME,
    CONF_TEMP_AWAY,
    CONF_USE_POWER_SENSOR,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_ZONE_COUNT,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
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
    DEFAULT_PRESET_COUNT,
    DEFAULT_TEMP_AWAY,
    DOMAIN,
    MAX_PRESETS,
    MIN_PRESETS,
)
from .coordinator import SmartZoneHeatingCoordinator
from .flow_helpers import (
    CONF_EDIT_ANOTHER_ZONE,
    CONF_REMOVE_PRESET_ID,
    CONF_REMOVE_ZONE_ID,
    CONF_SELECTED_PRESET_ID,
    CONF_SELECTED_ZONE_ID,
    PRESET_ACTION_ADD,
    PRESET_ACTION_REMOVE,
    ZONE_ACTION_ADD,
    ZONE_ACTION_REMOVE,
    apply_notifications_input,
    apply_preset_remove,
    apply_zone_config_input,
    build_doc_url,
    build_generator_power_schema,
    build_notifications_schema,
    build_plant_safety_schema,
    build_preset_form_schema,
    build_preset_manage_options,
    build_preset_select_options,
    build_preset_summary,
    build_system_settings_schema,
    build_unique_zone_id,
    build_wizard_cooldown_schema,
    build_wizard_heater_schema,
    build_wizard_manual_safety_schema,
    build_wizard_manual_zone_schema,
    build_wizard_power_schema,
    build_zone_config_schema,
    build_zone_dict_from_setup,
    build_zone_manage_options,
    build_zone_select_options,
    build_zone_setup_schema,
    remove_zone_entities,
    temp_selector,
    tolerance_selector,
    validate_generator_power,
    validate_plant_safety,
    validate_preset_input,
)
from .models import (
    build_default_presets,
    build_unique_preset_id,
    default_preset_spec_for_index,
)

__all__ = [
    "CONF_EDIT_ANOTHER_ZONE",
    "CONF_SELECTED_PRESET_ID",
    "CONF_SELECTED_ZONE_ID",
    "SmartZoneHeatingConfigFlow",
    "SmartZoneHeatingOptionsFlow",
]

_STEP_PRESETS_SELECT = "presets_select"
_PLACEHOLDER_PRESETS_SUMMARY = "presets_summary"
_KEY_PRESET_COUNT = "preset_count"


class SmartZoneHeatingConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle initial setup wizard for Smart Zone Heating."""

    VERSION = 3

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._data: dict[str, Any] = {}
        self._preset_count: int = DEFAULT_PRESET_COUNT
        self._presets: list[dict[str, Any]] = []
        self._current_preset_idx: int = 0
        self._zone_count: int = 2
        self._zones: list[dict[str, Any]] = []
        self._current_zone_idx: int = 0

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: System name, preset count, Away temp, zone count, tolerances, and schedule."""
        if user_input is not None:
            self._data[CONF_SYSTEM_NAME] = str(user_input[CONF_SYSTEM_NAME]).strip()
            self._preset_count = max(
                MIN_PRESETS,
                min(
                    MAX_PRESETS,
                    int(user_input.get(CONF_PRESET_COUNT, DEFAULT_PRESET_COUNT)),
                ),
            )
            self._data[CONF_TEMP_AWAY] = round(
                float(user_input.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY)), 1
            )
            self._zone_count = int(user_input[CONF_ZONE_COUNT])
            self._data[CONF_ZONE_COUNT] = self._zone_count
            self._data[CONF_COLD_TOLERANCE] = float(
                user_input.get(CONF_COLD_TOLERANCE, DEFAULT_COLD_TOLERANCE)
            )
            self._data[CONF_HOT_TOLERANCE] = float(
                user_input.get(CONF_HOT_TOLERANCE, DEFAULT_HOT_TOLERANCE)
            )
            self._data[CONF_LOOKAHEAD_ENABLED] = DEFAULT_LOOKAHEAD_ENABLED
            self._data[CONF_MANUAL_OVERRIDE_MINUTES] = DEFAULT_MANUAL_OVERRIDE_MINUTES
            self._data[CONF_SCHEDULE_ENABLED] = bool(
                user_input.get(CONF_SCHEDULE_ENABLED, True)
            )
            self._presets = []
            self._current_preset_idx = 0
            self._zones = []
            self._current_zone_idx = 0
            return await self.async_step_preset()

        tol_sel = tolerance_selector()
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SYSTEM_NAME, default="Riscaldamento Casa"
                ): selector.TextSelector(),
                vol.Required(
                    CONF_PRESET_COUNT, default=DEFAULT_PRESET_COUNT
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=MIN_PRESETS,
                        max=MAX_PRESETS,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(CONF_TEMP_AWAY, default=DEFAULT_TEMP_AWAY): temp_selector(),
                vol.Required(CONF_ZONE_COUNT, default=2): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=10, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_COLD_TOLERANCE, default=DEFAULT_COLD_TOLERANCE
                ): tol_sel,
                vol.Required(
                    CONF_HOT_TOLERANCE, default=DEFAULT_HOT_TOLERANCE
                ): tol_sel,
                vol.Required(
                    CONF_SCHEDULE_ENABLED, default=True
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            description_placeholders={"doc_url": build_doc_url(self.hass, "user")},
        )

    async def async_step_preset(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1b (repeated 1..preset_count): Configure a global preset name and temperature."""
        preset_num = self._current_preset_idx + 1
        spec = default_preset_spec_for_index(preset_num)
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = validate_preset_input(user_input, self._presets)
            if not errors:
                self._presets.append(
                    {
                        CONF_PRESET_ID: f"preset_{preset_num}",
                        CONF_PRESET_NAME: str(user_input[CONF_PRESET_NAME]).strip(),
                        CONF_PRESET_TEMP: round(float(user_input[CONF_PRESET_TEMP]), 1),
                    }
                )
                self._current_preset_idx += 1
                if self._current_preset_idx < self._preset_count:
                    return await self.async_step_preset()
                self._data[CONF_PRESETS] = list(self._presets)
                return await self.async_step_zone()

        name_default = (
            str(user_input.get(CONF_PRESET_NAME, spec[CONF_PRESET_NAME]))
            if user_input is not None
            else str(spec[CONF_PRESET_NAME])
        )
        temp_default = (
            float(user_input.get(CONF_PRESET_TEMP, spec[CONF_PRESET_TEMP]))
            if user_input is not None
            else float(spec[CONF_PRESET_TEMP])
        )
        return self.async_show_form(
            step_id="preset",
            data_schema=build_preset_form_schema(name_default, temp_default),
            description_placeholders={
                "preset_num": str(preset_num),
                "preset_total": str(self._preset_count),
                "doc_url": build_doc_url(self.hass, "preset"),
            },
            errors=errors,
        )

    async def async_step_zone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2 (repeated for each zone/floor): Valve, sensor, and window group."""
        zone_num = self._current_zone_idx + 1

        if user_input is not None:
            zone_name = str(user_input[CONF_ZONE_NAME]).strip()
            zone_id = f"zone_{zone_num}_{slugify(zone_name)}"
            self._zones.append(
                build_zone_dict_from_setup(zone_id, user_input, self._presets)
            )
            self._current_zone_idx += 1

            if self._current_zone_idx < self._zone_count:
                return await self.async_step_zone()

            self._data[CONF_ZONES] = self._zones
            self._data[CONF_MASTER_ENABLED] = True
            return await self.async_step_heater_and_safety()

        return self.async_show_form(
            step_id="zone",
            data_schema=build_zone_setup_schema(zone_num, self._zone_count),
            description_placeholders={
                "zone_num": str(zone_num),
                "zone_total": str(self._zone_count),
                _PLACEHOLDER_PRESETS_SUMMARY: build_preset_summary(self._presets),
                "doc_url": build_doc_url(self.hass, "zone"),
            },
        )

    async def async_step_heater_and_safety(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: Main Heater switch, Exclusive Control, and Cooldown enable toggle."""
        default_zone_id = self._zones[0][CONF_ZONE_ID] if self._zones else ""

        if user_input is not None:
            self._data[CONF_HEATER_ENTITY] = user_input[CONF_HEATER_ENTITY]
            self._data[CONF_EXCLUSIVE_CONTROL] = bool(
                user_input.get(CONF_EXCLUSIVE_CONTROL, False)
            )
            cooldown_enabled = bool(user_input.get(CONF_COOLDOWN_ENABLED, True))
            self._data[CONF_COOLDOWN_ENABLED] = cooldown_enabled

            self._data.setdefault(CONF_COOLDOWN_ZONE_ID, default_zone_id)
            self._data.setdefault(CONF_COOLDOWN_MINUTES, DEFAULT_COOLDOWN_MINUTES)
            self._data.setdefault(CONF_USE_POWER_SENSOR, False)
            self._data.setdefault(CONF_POWER_SENSOR, None)
            self._data.setdefault(
                CONF_POWER_THRESHOLD_WATT, DEFAULT_POWER_THRESHOLD_WATT
            )
            self._data.setdefault(CONF_POWER_GRACE_SECONDS, DEFAULT_POWER_GRACE_SECONDS)
            self._data.setdefault(CONF_MANUAL_SAFETY_ENABLED, False)
            self._data.setdefault(CONF_USE_SEPARATE_MANUAL_ZONE, False)
            self._data.setdefault(CONF_MANUAL_SAFETY_ZONE_ID, default_zone_id)
            self._data.setdefault(CONF_NOTIFY_SERVICE, None)
            self._data.setdefault(CONF_NOTIFY_LEVEL, DEFAULT_NOTIFY_LEVEL)
            self._data.setdefault(
                CONF_NOTIFY_REPEAT_ENABLED, DEFAULT_NOTIFY_REPEAT_ENABLED
            )
            self._data.setdefault(
                CONF_NOTIFY_ERROR_REPEAT_MINUTES, DEFAULT_NOTIFY_ERROR_REPEAT_MINUTES
            )
            self._data.setdefault(
                CONF_NOTIFY_WARNING_REPEAT_MINUTES,
                DEFAULT_NOTIFY_WARNING_REPEAT_MINUTES,
            )

            if cooldown_enabled:
                return await self.async_step_cooldown()

            self._data[CONF_USE_POWER_SENSOR] = False
            self._data[CONF_POWER_SENSOR] = None
            self._data[CONF_MANUAL_SAFETY_ENABLED] = False
            return await self.async_step_notifications()

        return self.async_show_form(
            step_id="heater_and_safety",
            data_schema=build_wizard_heater_schema(self._data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "wizard_generator")
            },
        )

    async def async_step_cooldown(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3.1: Cooldown valve, Generator Lifecycle Estimation (Watt) toggle, and fallback timer."""
        default_zone_id = self._zones[0][CONF_ZONE_ID] if self._zones else ""

        if user_input is not None:
            cooldown_zone_id = user_input.get(CONF_COOLDOWN_ZONE_ID, default_zone_id)
            self._data[CONF_COOLDOWN_ZONE_ID] = cooldown_zone_id
            self._data[CONF_MANUAL_SAFETY_ZONE_ID] = cooldown_zone_id
            use_power = bool(user_input.get(CONF_USE_POWER_SENSOR, True))
            self._data[CONF_USE_POWER_SENSOR] = use_power
            self._data[CONF_COOLDOWN_MINUTES] = int(
                user_input.get(CONF_COOLDOWN_MINUTES, DEFAULT_COOLDOWN_MINUTES)
            )

            if use_power:
                return await self.async_step_power_sensor()

            self._data[CONF_POWER_SENSOR] = None
            self._data[CONF_MANUAL_SAFETY_ENABLED] = False
            return await self.async_step_notifications()

        return self.async_show_form(
            step_id="cooldown",
            data_schema=build_wizard_cooldown_schema(self._zones, self._data, True),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "wizard_generator")
            },
        )

    async def async_step_power_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3.2: Generator Lifecycle Estimation (Watt sensor, threshold, and grace seconds)."""
        if user_input is not None:
            self._data[CONF_POWER_SENSOR] = user_input.get(CONF_POWER_SENSOR) or None
            self._data[CONF_POWER_THRESHOLD_WATT] = float(
                user_input.get(CONF_POWER_THRESHOLD_WATT, DEFAULT_POWER_THRESHOLD_WATT)
            )
            self._data[CONF_POWER_GRACE_SECONDS] = int(
                user_input.get(CONF_POWER_GRACE_SECONDS, DEFAULT_POWER_GRACE_SECONDS)
            )
            return await self.async_step_manual_safety()

        return self.async_show_form(
            step_id="power_sensor",
            data_schema=build_wizard_power_schema(self._data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "wizard_generator")
            },
        )

    async def async_step_manual_safety(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3.3: Manual ignition detection."""
        if user_input is not None:
            manual_enabled = bool(user_input.get(CONF_MANUAL_SAFETY_ENABLED, True))
            use_separate = bool(user_input.get(CONF_USE_SEPARATE_MANUAL_ZONE, False))
            self._data[CONF_MANUAL_SAFETY_ENABLED] = manual_enabled
            self._data[CONF_USE_SEPARATE_MANUAL_ZONE] = use_separate

            if manual_enabled and use_separate:
                return await self.async_step_manual_zone()

            return await self.async_step_notifications()

        return self.async_show_form(
            step_id="manual_safety",
            data_schema=build_wizard_manual_safety_schema(self._data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "wizard_generator")
            },
        )

    async def async_step_manual_zone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3.4: Select separate zone valve for manual ignition safety."""
        if user_input is not None:
            self._data[CONF_MANUAL_SAFETY_ZONE_ID] = user_input[
                CONF_MANUAL_SAFETY_ZONE_ID
            ]
            return await self.async_step_notifications()

        return self.async_show_form(
            step_id="manual_zone",
            data_schema=build_wizard_manual_zone_schema(self._zones, self._data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "wizard_generator")
            },
        )

    async def async_step_notifications(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 4 (optional): Notification service, minimum level, and repeat intervals."""
        if user_input is not None:
            apply_notifications_input(self._data, user_input)
            return self.async_create_entry(
                title=self._data[CONF_SYSTEM_NAME],
                data=self._data,
            )

        return self.async_show_form(
            step_id="notifications",
            data_schema=build_notifications_schema(self.hass, self._data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "wizard_notifications")
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return SmartZoneHeatingOptionsFlow()


class SmartZoneHeatingOptionsFlow(config_entries.OptionsFlow):
    """Unified 5-section Settings menu opened via the gear icon (Configura)."""

    def __init__(self) -> None:
        """Initialize options flow."""
        self._pending_options: dict[str, Any] | None = None
        self._selected_zone_id: str | None = None
        self._selected_preset_id: str | None = None

    @property
    def _pending(self) -> dict[str, Any]:
        """Return lazy-initialized pending options backed by self.config_entry."""
        if self._pending_options is None:
            self._pending_options = dict(self.config_entry.options)
        return self._pending_options

    def _current_data(self) -> dict[str, Any]:
        """Merge entry data, existing options, and pending step options."""
        return {
            **self.config_entry.data,
            **self.config_entry.options,
            **self._pending,
        }

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Main Gear Menu with direct 1-click access to all 5 thematic configuration sections."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "general_settings",
                "zones_select",
                "generator_power",
                "plant_safety",
                "notifications",
            ],
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "options_init")
            },
        )

    async def async_step_general_settings(
        self, _user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 1 Submenu: System tolerances/Away vs global dynamic presets (1..10)."""
        return self.async_show_menu(
            step_id="general_settings",
            menu_options=["system_settings", _STEP_PRESETS_SELECT],
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "general_settings")
            },
        )

    async def async_step_system_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 1a: System name, Away temp, tolerances, and Gestione Anticipata."""
        data = self._current_data()
        if user_input is not None:
            system_name = str(user_input.get(CONF_SYSTEM_NAME, "")).strip()
            self._pending[CONF_SYSTEM_NAME] = system_name or str(
                data.get(CONF_SYSTEM_NAME, "Riscaldamento Casa")
            )
            self._pending[CONF_TEMP_AWAY] = round(
                float(user_input.get(CONF_TEMP_AWAY, DEFAULT_TEMP_AWAY)), 1
            )
            self._pending[CONF_COLD_TOLERANCE] = float(
                user_input.get(CONF_COLD_TOLERANCE, DEFAULT_COLD_TOLERANCE)
            )
            self._pending[CONF_HOT_TOLERANCE] = float(
                user_input.get(CONF_HOT_TOLERANCE, DEFAULT_HOT_TOLERANCE)
            )
            self._pending[CONF_LOOKAHEAD_ENABLED] = bool(
                user_input.get(CONF_LOOKAHEAD_ENABLED, DEFAULT_LOOKAHEAD_ENABLED)
            )
            self._pending[CONF_MANUAL_OVERRIDE_MINUTES] = max(
                0,
                int(
                    user_input.get(
                        CONF_MANUAL_OVERRIDE_MINUTES, DEFAULT_MANUAL_OVERRIDE_MINUTES
                    )
                ),
            )
            return self._save_options()

        return self.async_show_form(
            step_id="system_settings",
            data_schema=build_system_settings_schema(data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "system_settings")
            },
        )

    async def async_step_presets_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 1b: Select a global preset to edit, add a new one (<= 10), or remove one."""
        data = self._current_data()
        presets: list[dict[str, Any]] = [
            dict(p) for p in (data.get(CONF_PRESETS) or build_default_presets())
        ]

        if user_input is not None:
            selected = str(user_input[CONF_SELECTED_PRESET_ID])
            if selected == PRESET_ACTION_ADD:
                return await self.async_step_preset_add()
            if selected == PRESET_ACTION_REMOVE:
                return await self.async_step_preset_remove()
            self._selected_preset_id = selected
            return await self.async_step_preset_config()

        preset_options = build_preset_manage_options(self.hass, presets)
        default_sel = self._selected_preset_id or presets[0][CONF_PRESET_ID]
        if default_sel not in {opt["value"] for opt in preset_options}:
            default_sel = presets[0][CONF_PRESET_ID]
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SELECTED_PRESET_ID, default=default_sel
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=preset_options,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id=_STEP_PRESETS_SELECT,
            data_schema=schema,
            description_placeholders={
                _KEY_PRESET_COUNT: str(len(presets)),
                _PLACEHOLDER_PRESETS_SUMMARY: build_preset_summary(presets),
                "doc_url": build_doc_url(self.hass, _STEP_PRESETS_SELECT),
            },
        )

    async def async_step_preset_config(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 1b.1: Edit name and fixed target temperature of a global preset."""
        data = self._current_data()
        presets: list[dict[str, Any]] = [
            dict(p) for p in (data.get(CONF_PRESETS) or build_default_presets())
        ]
        target_id = self._selected_preset_id or presets[0][CONF_PRESET_ID]
        preset_idx = next(
            (i for i, p in enumerate(presets) if p[CONF_PRESET_ID] == target_id), 0
        )
        preset_data = presets[preset_idx]
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = validate_preset_input(
                user_input, presets, exclude_preset_id=preset_data[CONF_PRESET_ID]
            )
            if not errors:
                presets[preset_idx] = {
                    CONF_PRESET_ID: preset_data[CONF_PRESET_ID],
                    CONF_PRESET_NAME: str(user_input[CONF_PRESET_NAME]).strip(),
                    CONF_PRESET_TEMP: round(float(user_input[CONF_PRESET_TEMP]), 1),
                }
                self._pending[CONF_PRESETS] = presets
                return self._save_options()

        name_default = (
            str(user_input.get(CONF_PRESET_NAME, preset_data[CONF_PRESET_NAME]))
            if user_input is not None
            else str(preset_data[CONF_PRESET_NAME])
        )
        temp_default = (
            float(user_input.get(CONF_PRESET_TEMP, preset_data[CONF_PRESET_TEMP]))
            if user_input is not None
            else float(preset_data[CONF_PRESET_TEMP])
        )
        return self.async_show_form(
            step_id="preset_config",
            data_schema=build_preset_form_schema(name_default, temp_default),
            description_placeholders={
                "preset_name": str(preset_data[CONF_PRESET_NAME]),
                "doc_url": build_doc_url(self.hass, _STEP_PRESETS_SELECT),
            },
            errors=errors,
        )

    async def async_step_preset_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 1b.2: Create a new global preset dynamically (max 10)."""
        data = self._current_data()
        presets: list[dict[str, Any]] = [
            dict(p) for p in (data.get(CONF_PRESETS) or build_default_presets())
        ]
        if len(presets) >= MAX_PRESETS:
            return await self.async_step_presets_select()

        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_preset_input(user_input, presets)
            if not errors:
                new_id = build_unique_preset_id(
                    [str(p[CONF_PRESET_ID]) for p in presets]
                )
                presets.append(
                    {
                        CONF_PRESET_ID: new_id,
                        CONF_PRESET_NAME: str(user_input[CONF_PRESET_NAME]).strip(),
                        CONF_PRESET_TEMP: round(float(user_input[CONF_PRESET_TEMP]), 1),
                    }
                )
                self._pending[CONF_PRESETS] = presets
                self._selected_preset_id = new_id
                return self._save_options()

        spec = default_preset_spec_for_index(len(presets) + 1)
        existing_names = {str(p[CONF_PRESET_NAME]).strip().lower() for p in presets}
        default_name = str(spec[CONF_PRESET_NAME])
        if default_name.lower() in existing_names:
            default_name = f"Preset {len(presets) + 1}"
        name_default = (
            str(user_input.get(CONF_PRESET_NAME, default_name))
            if user_input is not None
            else default_name
        )
        temp_default = (
            float(user_input.get(CONF_PRESET_TEMP, spec[CONF_PRESET_TEMP]))
            if user_input is not None
            else float(spec[CONF_PRESET_TEMP])
        )
        return self.async_show_form(
            step_id="preset_add",
            data_schema=build_preset_form_schema(name_default, temp_default),
            description_placeholders={
                _KEY_PRESET_COUNT: str(len(presets)),
                "doc_url": build_doc_url(self.hass, _STEP_PRESETS_SELECT),
            },
            errors=errors,
        )

    async def async_step_preset_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 1b.3: Remove a global preset (min 1) and set its calendar cells to off."""
        data = self._current_data()
        presets: list[dict[str, Any]] = [
            dict(p) for p in (data.get(CONF_PRESETS) or build_default_presets())
        ]
        if len(presets) <= MIN_PRESETS:
            return await self.async_step_presets_select()

        if user_input is not None:
            remove_id = str(user_input[CONF_REMOVE_PRESET_ID])
            updated_data = dict(data)
            apply_preset_remove(updated_data, remove_id)
            self._pending[CONF_PRESETS] = updated_data[CONF_PRESETS]
            self._pending[CONF_ZONES] = updated_data[CONF_ZONES]
            self._selected_preset_id = updated_data[CONF_PRESETS][0][CONF_PRESET_ID]
            return self._save_options()

        preset_options = build_preset_select_options(presets)
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_REMOVE_PRESET_ID, default=presets[-1][CONF_PRESET_ID]
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=preset_options,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="preset_remove",
            data_schema=schema,
            description_placeholders={
                "doc_url": build_doc_url(self.hass, _STEP_PRESETS_SELECT)
            },
        )

    async def async_step_generator_power(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 3: Heat Generator switch, Watt Power Sensor, Threshold, and Grace delay."""
        data = self._current_data()
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = validate_generator_power(user_input)
            if not errors:
                self._pending[CONF_HEATER_ENTITY] = user_input[CONF_HEATER_ENTITY]
                self._pending[CONF_USE_POWER_SENSOR] = bool(
                    user_input.get(CONF_USE_POWER_SENSOR, False)
                )
                self._pending[CONF_POWER_SENSOR] = (
                    user_input.get(CONF_POWER_SENSOR) or None
                )
                self._pending[CONF_POWER_THRESHOLD_WATT] = float(
                    user_input.get(
                        CONF_POWER_THRESHOLD_WATT, DEFAULT_POWER_THRESHOLD_WATT
                    )
                )
                self._pending[CONF_POWER_GRACE_SECONDS] = int(
                    user_input.get(
                        CONF_POWER_GRACE_SECONDS, DEFAULT_POWER_GRACE_SECONDS
                    )
                )
                return self._save_options()

        return self.async_show_form(
            step_id="generator_power",
            data_schema=build_generator_power_schema({**data, **(user_input or {})}),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "generator_power")
            },
            errors=errors,
        )

    async def async_step_plant_safety(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 4: Hydraulic Cooldown, Manual Ignition Safety, and Exclusive Control."""
        data = self._current_data()
        zones = data.get(CONF_ZONES, [])
        default_zone_id = zones[0][CONF_ZONE_ID] if zones else ""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = validate_plant_safety(user_input, data)
            if not errors:
                cooldown_zone_id = user_input.get(
                    CONF_COOLDOWN_ZONE_ID, default_zone_id
                )
                manual_zone_id = user_input.get(
                    CONF_MANUAL_SAFETY_ZONE_ID, cooldown_zone_id
                )
                self._pending[CONF_COOLDOWN_ENABLED] = bool(
                    user_input.get(CONF_COOLDOWN_ENABLED, True)
                )
                self._pending[CONF_COOLDOWN_ZONE_ID] = cooldown_zone_id
                self._pending[CONF_COOLDOWN_MINUTES] = int(
                    user_input.get(CONF_COOLDOWN_MINUTES, DEFAULT_COOLDOWN_MINUTES)
                )
                self._pending[CONF_MANUAL_SAFETY_ENABLED] = bool(
                    user_input.get(CONF_MANUAL_SAFETY_ENABLED, False)
                )
                self._pending[CONF_MANUAL_SAFETY_ZONE_ID] = manual_zone_id
                self._pending[CONF_USE_SEPARATE_MANUAL_ZONE] = bool(
                    manual_zone_id != cooldown_zone_id
                )
                self._pending[CONF_EXCLUSIVE_CONTROL] = bool(
                    user_input.get(CONF_EXCLUSIVE_CONTROL, False)
                )
                return self._save_options()

        return self.async_show_form(
            step_id="plant_safety",
            data_schema=build_plant_safety_schema(
                zones, {**data, **(user_input or {})}
            ),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "plant_safety")
            },
            errors=errors,
        )

    async def async_step_zones_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 4: Select a zone/floor to configure, or add/remove a floor."""
        data = self._current_data()
        zones = data.get(CONF_ZONES, [])

        if user_input is not None:
            selected = user_input[CONF_SELECTED_ZONE_ID]
            if selected == ZONE_ACTION_ADD:
                return await self.async_step_zone_add()
            if selected == ZONE_ACTION_REMOVE:
                return await self.async_step_zone_remove()
            self._selected_zone_id = selected
            return await self.async_step_zone_config()

        zone_options = build_zone_manage_options(self.hass, zones)
        default_zone = self._selected_zone_id or (
            zones[0][CONF_ZONE_ID] if zones else ZONE_ACTION_ADD
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SELECTED_ZONE_ID, default=default_zone
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=zone_options,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="zones_select",
            data_schema=schema,
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "zone_config")
            },
        )

    async def async_step_zone_add(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 2.2: Add a new heating zone/floor dynamically."""
        data = self._current_data()
        zones: list[dict[str, Any]] = [dict(z) for z in data.get(CONF_ZONES, [])]
        presets: list[dict[str, Any]] = [
            dict(p) for p in (data.get(CONF_PRESETS) or build_default_presets())
        ]
        next_idx = len(zones) + 1

        if user_input is not None:
            zone_id = build_unique_zone_id(zones, str(user_input[CONF_ZONE_NAME]))
            zones.append(build_zone_dict_from_setup(zone_id, user_input, presets))
            self._pending[CONF_ZONES] = zones
            self._pending[CONF_ZONE_COUNT] = len(zones)
            self._selected_zone_id = zone_id
            return self._save_options()

        return self.async_show_form(
            step_id="zone_add",
            data_schema=build_zone_setup_schema(next_idx, next_idx),
            description_placeholders={
                _PLACEHOLDER_PRESETS_SUMMARY: build_preset_summary(presets),
                "doc_url": build_doc_url(self.hass, "zone_config"),
            },
        )

    async def async_step_zone_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 5.3: Remove an existing heating zone/floor (keeping at least 1)."""
        data = self._current_data()
        zones: list[dict[str, Any]] = [dict(z) for z in data.get(CONF_ZONES, [])]
        if len(zones) <= 1:
            return await self.async_step_zones_select()

        if user_input is not None:
            remove_id = user_input[CONF_REMOVE_ZONE_ID]
            remaining = [z for z in zones if z[CONF_ZONE_ID] != remove_id]
            if remaining:
                fallback_id = remaining[0][CONF_ZONE_ID]
                if data.get(CONF_COOLDOWN_ZONE_ID) == remove_id:
                    self._pending[CONF_COOLDOWN_ZONE_ID] = fallback_id
                if data.get(CONF_MANUAL_SAFETY_ZONE_ID) == remove_id:
                    self._pending[CONF_MANUAL_SAFETY_ZONE_ID] = fallback_id
                self._pending[CONF_ZONES] = remaining
                self._pending[CONF_ZONE_COUNT] = len(remaining)
                self._selected_zone_id = fallback_id
                remove_zone_entities(self.hass, self.config_entry.entry_id, remove_id)
            return self._save_options()

        zone_options = build_zone_select_options(zones)
        default_remove = zones[-1][CONF_ZONE_ID]
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_REMOVE_ZONE_ID, default=default_remove
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=zone_options,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="zone_remove",
            data_schema=schema,
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "zone_config")
            },
        )

    async def async_step_zone_config(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 2.1: Edit per-floor name, valve, temp sensor, schedule toggle, and windows."""
        data = self._current_data()
        zones: list[dict[str, Any]] = [dict(z) for z in data.get(CONF_ZONES, [])]
        presets: list[dict[str, Any]] = [
            dict(p) for p in (data.get(CONF_PRESETS) or build_default_presets())
        ]
        target_id = self._selected_zone_id or (zones[0][CONF_ZONE_ID] if zones else "")
        zone_idx = next(
            (i for i, z in enumerate(zones) if z[CONF_ZONE_ID] == target_id), 0
        )
        zone_data = zones[zone_idx] if zones else {}

        if user_input is not None:
            zones[zone_idx] = apply_zone_config_input(zone_data, user_input)
            self._pending[CONF_ZONES] = zones
            if len(zones) > 1 and user_input.get(CONF_EDIT_ANOTHER_ZONE, False):
                self._persist_step_options()
                return await self.async_step_zones_select()
            return self._save_options()

        return self.async_show_form(
            step_id="zone_config",
            data_schema=build_zone_config_schema(
                self.hass, zone_data, allow_another_zone=len(zones) > 1
            ),
            description_placeholders={
                "zone_name": str(zone_data.get(CONF_ZONE_NAME, target_id)),
                _PLACEHOLDER_PRESETS_SUMMARY: build_preset_summary(presets),
                "doc_url": build_doc_url(self.hass, "zone_config"),
            },
        )

    async def async_step_notifications(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Section 5: Configure notify.* service, alert level, and repeat intervals."""
        data = self._current_data()
        if user_input is not None:
            apply_notifications_input(self._pending, user_input)
            return self._save_options()

        return self.async_show_form(
            step_id="notifications",
            data_schema=build_notifications_schema(self.hass, data),
            description_placeholders={
                "doc_url": build_doc_url(self.hass, "notifications")
            },
        )

    def _persist_step_options(self) -> None:
        """Persist pending options into entry.data/entry.options and apply them in-place."""
        entry = self.config_entry
        merged_data = {**entry.data, **self._pending}
        new_options = dict(self._pending)
        new_title = str(merged_data.get(CONF_SYSTEM_NAME, entry.title))
        coordinator: SmartZoneHeatingCoordinator | None = getattr(
            entry, "runtime_data", None
        )
        if coordinator is not None:
            coordinator.apply_options_in_place(merged_data)
            coordinator._ignore_update_listener_count += 1
        changed = self.hass.config_entries.async_update_entry(
            entry, title=new_title, data=merged_data, options=new_options
        )
        if (
            not changed
            and coordinator is not None
            and coordinator._ignore_update_listener_count > 0
        ):
            coordinator._ignore_update_listener_count -= 1

    def _save_options(self) -> ConfigFlowResult:
        """Persist updated options into entry.data and entry.options triggering a single reload."""
        self._persist_step_options()
        self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        return self.async_create_entry(title="", data=self._pending)
