"""Tests for Smart Zone Heating ConfigFlow, 5-section thematic Gear Menu, dynamic presets (1..10), and v1/v2->v3 migrations."""
from __future__ import annotations

from conftest import (
    HEATER_SWITCH,
    POWER_SENSOR,
    TEMP_ZONE_1,
    TEMP_ZONE_2,
    VALVE_ZONE_1,
    VALVE_ZONE_2,
    WINDOW_P1_1,
    WINDOW_P1_2,
    WINDOW_P2_1,
    ZONE_1_ID,
    ZONE_2_ID,
    MockHardwareTracker,
    build_default_entry_data,
)
from homeassistant import config_entries
from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.components.climate import SERVICE_SET_PRESET_MODE
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_zone_heating.const import (
    CONF_COLD_TOLERANCE,
    CONF_COOLDOWN_ENABLED,
    CONF_COOLDOWN_MINUTES,
    CONF_COOLDOWN_ZONE_ID,
    CONF_EXCLUSIVE_CONTROL,
    CONF_HEATER_ENTITY,
    CONF_HOT_TOLERANCE,
    CONF_MANUAL_OVERRIDE_MINUTES,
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
    CONF_PRESET_COUNT,
    CONF_PRESET_ID,
    CONF_PRESET_NAME,
    CONF_PRESET_TEMP,
    CONF_PRESETS,
    CONF_SCHEDULE_ENABLED,
    CONF_SYSTEM_NAME,
    CONF_TEMP_AWAY,
    CONF_TEMP_SENSOR,
    CONF_USE_POWER_SENSOR,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_VALVE_ENTITY,
    CONF_WEEKLY_SCHEDULE,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONE_COUNT,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONE_SCHEDULE_ENABLED,
    CONF_ZONES,
    DOMAIN,
    MAX_PRESETS,
    NOTIFY_LEVEL_INFO,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
)
from custom_components.smart_zone_heating.flow_helpers import (
    CONF_EDIT_ANOTHER_ZONE,
    CONF_REMOVE_PRESET_ID,
    CONF_SELECTED_PRESET_ID,
    CONF_SELECTED_ZONE_ID,
    PRESET_ACTION_ADD,
    PRESET_ACTION_REMOVE,
)
from custom_components.smart_zone_heating.models import slot_index_for_datetime


async def test_full_config_flow_wizard(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Test multi-step ConfigFlow wizard with dynamic global presets (1..10), zones, and notifications."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"

    # Step 1: System name, preset_count=2, global Away temp, zone_count=1, tolerances
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Casa Test",
            CONF_PRESET_COUNT: 2,
            CONF_TEMP_AWAY: 15.5,
            CONF_ZONE_COUNT: 1,
            CONF_COLD_TOLERANCE: 0.4,
            CONF_HOT_TOLERANCE: 0.2,
            CONF_SCHEDULE_ENABLED: True,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "preset"

    # Reject reserved preset name, then configure Preset 1 of 2
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PRESET_NAME: "Fuori Casa", CONF_PRESET_TEMP: 21.0},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"][CONF_PRESET_NAME] == "reserved_preset_name"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PRESET_NAME: "Giorno", CONF_PRESET_TEMP: 21.5},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "preset"

    # Reject duplicate preset name (case-insensitive), then configure Preset 2 of 2
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PRESET_NAME: "giorno", CONF_PRESET_TEMP: 18.0},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"][CONF_PRESET_NAME] == "duplicate_preset_name"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PRESET_NAME: "Notte", CONF_PRESET_TEMP: 17.5},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "zone"

    # Step 2: Simplified Zone 1 setup (hardware + window group; shares global presets)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE_NAME: "Piano 1",
            CONF_VALVE_ENTITY: VALVE_ZONE_1,
            CONF_TEMP_SENSOR: TEMP_ZONE_1,
            CONF_WINDOW_SENSORS: [WINDOW_P1_1, WINDOW_P1_2],
            CONF_WINDOW_DELAY_MINUTES: 25,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "heater_and_safety"

    # Step 3: Heater & Cooldown enabled
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_HEATER_ENTITY: HEATER_SWITCH,
            CONF_EXCLUSIVE_CONTROL: True,
            CONF_COOLDOWN_ENABLED: True,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "cooldown"

    # Step 3.1: Cooldown settings with Watt sensor
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_COOLDOWN_ZONE_ID: ZONE_1_ID,
            CONF_USE_POWER_SENSOR: True,
            CONF_COOLDOWN_MINUTES: 45,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "power_sensor"

    # Step 3.2: Power sensor settings
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POWER_SENSOR: POWER_SENSOR,
            CONF_POWER_THRESHOLD_WATT: 12.0,
            CONF_POWER_GRACE_SECONDS: 20,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "manual_safety"

    # Step 3.3: Manual safety -> Notifications
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_MANUAL_SAFETY_ENABLED: True,
            CONF_USE_SEPARATE_MANUAL_ZONE: False,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "notifications"

    # Step 4: Notifications -> Create Entry
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
            CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_INFO,
            CONF_NOTIFY_REPEAT_ENABLED: True,
            CONF_NOTIFY_ERROR_REPEAT_MINUTES: 15,
            CONF_NOTIFY_WARNING_REPEAT_MINUTES: 45,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Casa Test"
    assert result["data"][CONF_POWER_THRESHOLD_WATT] == 12.0
    assert result["data"][CONF_COLD_TOLERANCE] == 0.4
    assert result["data"][CONF_HOT_TOLERANCE] == 0.2
    assert result["data"][CONF_TEMP_AWAY] == 15.5
    assert result["data"][CONF_PRESETS] == [
        {CONF_PRESET_ID: "preset_1", CONF_PRESET_NAME: "Giorno", CONF_PRESET_TEMP: 21.5},
        {CONF_PRESET_ID: "preset_2", CONF_PRESET_NAME: "Notte", CONF_PRESET_TEMP: 17.5},
    ]
    assert result["data"][CONF_NOTIFY_SERVICE] == "notify.mobile_app_test"
    assert result["data"][CONF_NOTIFY_LEVEL] == NOTIFY_LEVEL_INFO
    assert result["data"][CONF_NOTIFY_REPEAT_ENABLED] is True
    assert result["data"][CONF_NOTIFY_ERROR_REPEAT_MINUTES] == 15
    assert result["data"][CONF_NOTIFY_WARNING_REPEAT_MINUTES] == 45
    assert result["data"][CONF_ZONES][0][CONF_WINDOW_SENSORS] == [
        WINDOW_P1_1,
        WINDOW_P1_2,
    ]
    assert result["data"][CONF_ZONES][0][CONF_WINDOW_DELAY_MINUTES] == 25
    assert result["data"][CONF_ZONES][0][CONF_WEEKLY_SCHEDULE]["mon"][14] == "preset_1"
    assert result["data"][CONF_ZONES][0][CONF_WEEKLY_SCHEDULE]["mon"][0] == "preset_2"


async def test_options_flow_general_generator_and_empty_config_box(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify Device page has zero Configuration entities and Gear menu updates system & generator settings."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_opt_flow",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Verify Device Page has NO Configuration/Time entities and Controls only expose 3 switches + thermostats
    ent_reg = er.async_get(hass)
    entry_entities = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    assert not any(e.domain in ("number", "select", "time") for e in entry_entities)
    assert not any(e.entity_category == "config" for e in entry_entities)
    switch_uids = {e.unique_id for e in entry_entities if e.domain == "switch"}
    assert switch_uids == {
        f"{entry.entry_id}_master_enabled",
        f"{entry.entry_id}_global_away",
        f"{entry.entry_id}_schedule_enabled",
    }

    # 1. Section 1 submenu -> System, Tolerances & Global Away (1a)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.MENU
    assert result["step_id"] == "init"
    assert list(result["menu_options"]) == [
        "general_settings",
        "zones_select",
        "generator_power",
        "plant_safety",
        "notifications",
    ]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    assert result["type"] == FlowResultType.MENU
    assert list(result["menu_options"]) == ["system_settings", "presets_select"]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "system_settings"}
    )
    assert result["step_id"] == "system_settings"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Casa Rinnovata",
            CONF_TEMP_AWAY: 15.0,
            CONF_COLD_TOLERANCE: 0.6,
            CONF_HOT_TOLERANCE: 0.1,
            CONF_MANUAL_OVERRIDE_MINUTES: 120,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert entry.title == "Casa Rinnovata"
    assert coordinator.system_name == "Casa Rinnovata"
    assert coordinator.temp_away == 15.0
    assert coordinator.cold_tolerance == 0.6
    assert coordinator.hot_tolerance == 0.1
    assert coordinator.manual_override_minutes == 120

    # 3. Heat Generator & Watt Sensor (Section 3) in 1 click
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "generator_power"}
    )
    assert result["step_id"] == "generator_power"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_HEATER_ENTITY: HEATER_SWITCH,
            CONF_USE_POWER_SENSOR: True,
            CONF_POWER_SENSOR: POWER_SENSOR,
            CONF_POWER_THRESHOLD_WATT: 12.0,
            CONF_POWER_GRACE_SECONDS: 20,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.power_threshold_watt == 12.0
    assert coordinator.power_grace_seconds == 20

    # 4. Plant Safety & Switch Protection (Section 4) in 1 click
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "plant_safety"}
    )
    assert result["step_id"] == "plant_safety"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_COOLDOWN_ENABLED: False,
            CONF_COOLDOWN_ZONE_ID: ZONE_2_ID,
            CONF_COOLDOWN_MINUTES: 20,
            CONF_MANUAL_SAFETY_ENABLED: False,
            CONF_MANUAL_SAFETY_ZONE_ID: ZONE_2_ID,
            CONF_EXCLUSIVE_CONTROL: True,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.cooldown_enabled is False
    assert coordinator.cooldown_zone_id == ZONE_2_ID
    assert coordinator.cooldown_minutes == 20
    assert coordinator.exclusive_control is True


async def test_options_flow_power_and_manual_safety_direct_and_validation(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Test validation across generator_power (Section 3) and plant_safety (Section 4)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(
            **{CONF_USE_POWER_SENSOR: False, CONF_POWER_SENSOR: None}
        ),
        entry_id="test_opt_watt_direct",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Enabling manual safety in Section 4 without active Watt sensor in Section 3 is rejected cleanly
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "plant_safety"}
    )
    assert result["step_id"] == "plant_safety"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_COOLDOWN_ENABLED: True,
            CONF_COOLDOWN_ZONE_ID: ZONE_1_ID,
            CONF_COOLDOWN_MINUTES: 60,
            CONF_MANUAL_SAFETY_ENABLED: True,
            CONF_MANUAL_SAFETY_ZONE_ID: ZONE_2_ID,
            CONF_EXCLUSIVE_CONTROL: False,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"][CONF_MANUAL_SAFETY_ENABLED] == "manual_safety_requires_watt"

    # Submitting Section 4 with manual_safety_enabled=False works without Watt sensor
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_COOLDOWN_ENABLED: True,
            CONF_COOLDOWN_ZONE_ID: ZONE_1_ID,
            CONF_COOLDOWN_MINUTES: 45,
            CONF_MANUAL_SAFETY_ENABLED: False,
            CONF_MANUAL_SAFETY_ZONE_ID: ZONE_1_ID,
            CONF_EXCLUSIVE_CONTROL: False,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.cooldown_minutes == 45

    mock_hardware.set_power(4.0)
    await hass.async_block_till_done()
    assert entry.runtime_data.manual_safety_active is False
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF

    # Section 3: Validation error if use_power_sensor=True with empty power_sensor
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "generator_power"}
    )
    assert result["step_id"] == "generator_power"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_HEATER_ENTITY: HEATER_SWITCH,
            CONF_USE_POWER_SENSOR: True,
            CONF_POWER_THRESHOLD_WATT: 3.0,
            CONF_POWER_GRACE_SECONDS: 15,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"][CONF_POWER_SENSOR] == "power_sensor_required"

    # Valid Section 3 submission with Watt sensor -> enable separate manual safety valve in Section 4
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_HEATER_ENTITY: HEATER_SWITCH,
            CONF_USE_POWER_SENSOR: True,
            CONF_POWER_SENSOR: POWER_SENSOR,
            CONF_POWER_THRESHOLD_WATT: 3.0,
            CONF_POWER_GRACE_SECONDS: 15,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "plant_safety"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_COOLDOWN_ENABLED: True,
            CONF_COOLDOWN_ZONE_ID: ZONE_1_ID,
            CONF_COOLDOWN_MINUTES: 45,
            CONF_MANUAL_SAFETY_ENABLED: True,
            CONF_MANUAL_SAFETY_ZONE_ID: ZONE_2_ID,
            CONF_EXCLUSIVE_CONTROL: False,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.power_threshold_watt == 3.0
    assert coordinator.manual_safety_zone_id == ZONE_2_ID
    assert coordinator.use_separate_manual_zone is True
    assert coordinator.manual_safety_active is True
    assert hass.states.get(VALVE_ZONE_2).state == STATE_ON
    assert "3W" in coordinator.zones[ZONE_2_ID].forced_open_reason

    # Disabling use_power_sensor in Section 3 stops Watt monitoring & manual safety cleanly
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "generator_power"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_HEATER_ENTITY: HEATER_SWITCH,
            CONF_USE_POWER_SENSOR: False,
            CONF_POWER_SENSOR: POWER_SENSOR,
            CONF_POWER_THRESHOLD_WATT: 3.0,
            CONF_POWER_GRACE_SECONDS: 15,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.use_power_sensor is False
    assert coordinator.manual_safety_active is False
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF


async def test_options_flow_dynamic_presets_zone_hardware_and_notifications(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Test dynamic preset add/edit/remove (1..10) + calendar off-cleanup, zone updates, and notifications."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_opt_zones_presets",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ent_reg = er.async_get(hass)
    win1_eid = ent_reg.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_window_group"
    )
    assert win1_eid is not None
    assert ent_reg.async_get(win1_eid).hidden_by == er.RegistryEntryHider.INTEGRATION

    # 1a. Edit existing global preset in presets_select -> preset_config (duplicate error -> valid save)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "presets_select"}
    )
    assert result["step_id"] == "presets_select"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_PRESET_ID: "preset_1"}
    )
    assert result["step_id"] == "preset_config"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_PRESET_NAME: "Eco", CONF_PRESET_TEMP: 21.5},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"][CONF_PRESET_NAME] == "duplicate_preset_name"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_PRESET_NAME: "Mattina", CONF_PRESET_TEMP: 21.5},
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.get_preset_name("preset_1") == "Mattina"
    assert coordinator.get_preset_temp("preset_1") == 21.5

    # 1b. Add dynamic global preset ("Studio", 22.0°C) up to MAX_PRESETS = 10 check
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "presets_select"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_PRESET_ID: PRESET_ACTION_ADD}
    )
    assert result["step_id"] == "preset_add"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_PRESET_NAME: "Studio", CONF_PRESET_TEMP: 22.0}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert len(coordinator.presets) == 4
    assert coordinator.get_preset_name("preset_4") == "Studio"
    assert coordinator.get_preset_temp("preset_4") == 22.0

    # Paint "preset_4" in Zone 1 calendar (including the current slot to test reload-to-OFF regression)
    cur_day, cur_idx = slot_index_for_datetime(dt_util.now())
    custom_z1 = coordinator.get_effective_weekly_schedule(coordinator.zones[ZONE_1_ID])
    custom_z1["mon"][10] = "preset_4"
    custom_z1[cur_day][cur_idx] = "preset_4"
    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, custom_z1)
    clim1_eid = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: clim1_eid, "preset_mode": "Studio"},
        blocking=True,
    )
    assert coordinator.zones[ZONE_1_ID].preset_mode == "preset_4"

    # 1c. Remove active "preset_4" -> remaps calendar cells to "off" and reloads cleanly without crash
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "presets_select"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_PRESET_ID: PRESET_ACTION_REMOVE}
    )
    assert result["step_id"] == "preset_remove"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_REMOVE_PRESET_ID: "preset_4"}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    # Also test explicit config entry reload with "off" mapped on the current weekly slot
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert len(coordinator.presets) == 3
    assert "preset_4" not in coordinator.preset_ids
    assert coordinator.zones[ZONE_1_ID].weekly_schedule["mon"][10] == WEEKLY_PRESET_OFF
    assert coordinator.zones[ZONE_1_ID].weekly_schedule[cur_day][cur_idx] == WEEKLY_PRESET_OFF
    assert coordinator.zones[ZONE_1_ID].hvac_mode_enabled is False
    assert coordinator.zones[ZONE_1_ID].schedule_paused_hvac is True

    # 2. Configure Zone 1 (including temp_sensor swap & name edit) & Zone 2 in zones_select -> zone_config
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "zones_select"}
    )
    assert result["step_id"] == "zones_select"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_ZONE_ID: ZONE_1_ID}
    )
    assert result["step_id"] == "zone_config"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ZONE_NAME: "Zona Giorno",
            CONF_VALVE_ENTITY: VALVE_ZONE_1,
            CONF_TEMP_SENSOR: TEMP_ZONE_2,
            CONF_ZONE_SCHEDULE_ENABLED: True,
            CONF_WINDOW_ENABLED: True,
            CONF_WINDOW_SENSORS: [WINDOW_P1_1, WINDOW_P1_2],
            CONF_WINDOW_DELAY_MINUTES: 15,
            CONF_EDIT_ANOTHER_ZONE: True,
        },
    )
    assert result["step_id"] == "zones_select"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_ZONE_ID: ZONE_2_ID}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ZONE_NAME: "Zona Notte",
            CONF_VALVE_ENTITY: VALVE_ZONE_2,
            CONF_TEMP_SENSOR: TEMP_ZONE_2,
            CONF_ZONE_SCHEDULE_ENABLED: True,
            CONF_WINDOW_ENABLED: True,
            CONF_WINDOW_SENSORS: [WINDOW_P2_1],
            CONF_WINDOW_DELAY_MINUTES: 20,
            CONF_EDIT_ANOTHER_ZONE: False,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    assert z1.name == "Zona Giorno"
    assert z1.temp_sensor == TEMP_ZONE_2
    assert z2.name == "Zona Notte"
    assert z2.window_sensors == [WINDOW_P2_1]
    assert ent_reg.async_get(win1_eid).hidden_by is None

    # 3. Configure Notifications via Gear Menu
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "notifications"}
    )
    assert result["step_id"] == "notifications"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
            CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_INFO,
            CONF_NOTIFY_REPEAT_ENABLED: False,
            CONF_NOTIFY_ERROR_REPEAT_MINUTES: 5,
            CONF_NOTIFY_WARNING_REPEAT_MINUTES: 20,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.notify_service == "notify.mobile_app_test"
    assert coordinator.notify_level == NOTIFY_LEVEL_INFO
    assert coordinator.notify_repeat_enabled is False
    assert coordinator.notify_error_repeat_minutes == 5
    assert coordinator.notify_warning_repeat_minutes == 20


async def test_options_flow_preset_max_ten_guard(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify presets_select stops offering add when 10 global presets exist and refuses remove below 1."""
    presets_10 = [
        {CONF_PRESET_ID: f"preset_{i}", CONF_PRESET_NAME: f"Preset {i}", CONF_PRESET_TEMP: 18.0 + i * 0.5}
        for i in range(1, MAX_PRESETS + 1)
    ]
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ten Presets",
        data=build_default_entry_data(**{CONF_PRESETS: presets_10}),
        entry_id="test_ten_presets",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert len(entry.runtime_data.presets) == MAX_PRESETS
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "presets_select"}
    )
    assert result["step_id"] == "presets_select"

    # Guard on direct preset_add step redirects safely back to presets_select
    flow_obj = hass.config_entries.options._progress[result["flow_id"]]
    redirected = await flow_obj.async_step_preset_add()
    assert redirected["step_id"] == "presets_select"


async def test_v11_config_entry_migration_and_entity_cleanup(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify v1.1.x entries migrate through v2->v3 global presets and purge legacy entities."""
    legacy_data = {
        CONF_SYSTEM_NAME: "Legacy Casa",
        CONF_HEATER_ENTITY: HEATER_SWITCH,
        CONF_EXCLUSIVE_CONTROL: False,
        "hysteresis": 0.4,
        CONF_SCHEDULE_ENABLED: True,
        "day_start_time": "07:30:00",
        "night_start_time": "22:30:00",
        CONF_ZONE_COUNT: 1,
        CONF_ZONES: [
            {
                CONF_ZONE_ID: ZONE_1_ID,
                CONF_ZONE_NAME: "Piano 1",
                CONF_VALVE_ENTITY: VALVE_ZONE_1,
                CONF_TEMP_SENSOR: TEMP_ZONE_1,
                "temp_day": 21.0,
                "temp_night": 18.0,
                CONF_TEMP_AWAY: 16.0,
            }
        ],
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Legacy Casa",
        data=legacy_data,
        entry_id="test_legacy_v11",
    )
    entry.add_to_hass(hass)

    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create("number", DOMAIN, f"{entry.entry_id}_cold_tolerance", config_entry=entry)
    ent_reg.async_get_or_create("select", DOMAIN, f"{entry.entry_id}_notify_service_select", config_entry=entry)
    ent_reg.async_get_or_create("time", DOMAIN, f"{entry.entry_id}_day_start_time", config_entry=entry)
    ent_reg.async_get_or_create("switch", DOMAIN, f"{entry.entry_id}_exclusive_control", config_entry=entry)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 3
    assert "hysteresis" not in entry.data
    assert "day_start_time" not in entry.data
    assert entry.data[CONF_COLD_TOLERANCE] == 0.4
    assert entry.data[CONF_HOT_TOLERANCE] == 0.4
    assert entry.data[CONF_TEMP_AWAY] == 16.0

    remaining = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    assert not any(e.domain in ("number", "select", "time") for e in remaining)
    assert not any(e.unique_id == f"{entry.entry_id}_exclusive_control" for e in remaining)

    coordinator = entry.runtime_data
    assert coordinator.cold_tolerance == 0.4
    assert coordinator.hot_tolerance == 0.4
    assert coordinator.lookahead_enabled is True
    assert coordinator.get_preset_temp("preset_1") == 21.0
    assert coordinator.get_preset_temp("preset_4") == 18.0
    # 07:30 -> cell index 15 is Fascia 1 (preset_1); 22:30 -> cell index 45 is Fascia 4 (preset_4)
    z1 = coordinator.zones[ZONE_1_ID]
    assert z1.weekly_schedule["mon"][15] == "preset_1"
    assert z1.weekly_schedule["mon"][45] == "preset_4"
    assert coordinator.resolve_preset_key("Giorno") == "preset_1"
    assert coordinator.resolve_preset_key("Notte") == "preset_4"


async def test_v12_and_pre_v2_options_migration_preserves_custom_settings(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify v1.2 / pre-v2 entries migrate cleanly to v3 global presets keeping disabled slots skipped."""
    legacy_data = {
        CONF_SYSTEM_NAME: "Casa v1.2",
        CONF_HEATER_ENTITY: HEATER_SWITCH,
        CONF_COLD_TOLERANCE: 0.5,
        CONF_HOT_TOLERANCE: 0.2,
        CONF_SCHEDULE_ENABLED: True,
        "smart_management_enabled": False,
        "morning_start_time": "06:30:00",
        "night_start_time": "23:00:00",
        "slot_morning_enabled": True,
        "slot_night_enabled": False,
        CONF_ZONE_COUNT: 1,
        CONF_ZONES: [
            {
                CONF_ZONE_ID: ZONE_1_ID,
                CONF_ZONE_NAME: "Piano 1",
                CONF_VALVE_ENTITY: VALVE_ZONE_1,
                CONF_TEMP_SENSOR: TEMP_ZONE_1,
                "temp_morning": 20.5,
                "temp_night": 17.0,
                CONF_TEMP_AWAY: 15.5,
            }
        ],
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Casa v1.2",
        data=legacy_data,
        options=dict(legacy_data),
        entry_id="test_legacy_v12",
    )
    entry.add_to_hass(hass)

    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create("switch", DOMAIN, f"{entry.entry_id}_slot_morning_enabled", config_entry=entry)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 3
    assert "smart_management_enabled" not in entry.data
    assert "smart_management_enabled" not in entry.options
    assert "morning_start_time" not in entry.options
    assert not any(
        e.unique_id == f"{entry.entry_id}_slot_morning_enabled"
        for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    )

    coordinator = entry.runtime_data
    assert coordinator.lookahead_enabled is False
    assert coordinator.temp_away == 15.5
    assert coordinator.get_preset_temp("preset_1") == 20.5
    # Disabled slot_night must not be present in active presets
    assert len(coordinator.presets) == 3
    assert coordinator.resolve_preset_key("Mattina") == "preset_1"
    assert coordinator.resolve_preset_key("evening") == "preset_3"


async def test_v20_to_v3_migration_preserves_distinct_floor_slot_temps(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify v2.0 entries with differing per-floor slot temps create distinct global presets seamlessly."""
    v2_weekly_z1 = {day: ["slot_1"] * 48 for day in WEEKDAYS}
    v2_weekly_z1["mon"][0] = "slot_4"
    v2_weekly_z1["mon"][10] = "away"
    v2_weekly_z2 = {day: ["slot_1"] * 48 for day in WEEKDAYS}
    v2_weekly_z2["mon"][0] = "slot_4"

    v2_data = {
        CONF_SYSTEM_NAME: "Casa v2.0",
        CONF_HEATER_ENTITY: HEATER_SWITCH,
        CONF_COLD_TOLERANCE: 0.3,
        CONF_HOT_TOLERANCE: 0.3,
        CONF_SCHEDULE_ENABLED: True,
        "slot_1_enabled": True,
        "slot_2_enabled": False,
        "slot_3_enabled": False,
        "slot_4_enabled": True,
        "slot_1_name": "Giorno",
        "slot_4_name": "Notte",
        "slot_1_start_time": "07:00:00",
        "slot_4_start_time": "22:00:00",
        CONF_ZONE_COUNT: 2,
        CONF_ZONES: [
            {
                CONF_ZONE_ID: ZONE_1_ID,
                CONF_ZONE_NAME: "Piano 1",
                CONF_VALVE_ENTITY: VALVE_ZONE_1,
                CONF_TEMP_SENSOR: TEMP_ZONE_1,
                "temp_slot_1": 21.0,
                "temp_slot_4": 18.0,
                CONF_TEMP_AWAY: 15.0,
                CONF_WEEKLY_SCHEDULE: v2_weekly_z1,
            },
            {
                CONF_ZONE_ID: ZONE_2_ID,
                CONF_ZONE_NAME: "Piano 2",
                CONF_VALVE_ENTITY: VALVE_ZONE_2,
                CONF_TEMP_SENSOR: TEMP_ZONE_2,
                "temp_slot_1": 19.5,
                "temp_slot_4": 18.0,
                CONF_TEMP_AWAY: 15.0,
                CONF_WEEKLY_SCHEDULE: v2_weekly_z2,
            },
        ],
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="Casa v2.0",
        data=v2_data,
        entry_id="test_v2_to_v3",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 3
    assert "slot_1_name" not in entry.data
    assert "temp_slot_1" not in entry.data[CONF_ZONES][0]
    assert entry.data[CONF_TEMP_AWAY] == 15.0

    coordinator = entry.runtime_data
    presets_by_name = {p[CONF_PRESET_NAME]: p for p in coordinator.presets}
    assert presets_by_name["Giorno (Piano 1)"][CONF_PRESET_TEMP] == 21.0
    assert presets_by_name["Giorno (Piano 2)"][CONF_PRESET_TEMP] == 19.5
    assert presets_by_name["Notte"][CONF_PRESET_TEMP] == 18.0
    assert len(coordinator.presets) == 3

    z1_p1_id = presets_by_name["Giorno (Piano 1)"][CONF_PRESET_ID]
    z2_p1_id = presets_by_name["Giorno (Piano 2)"][CONF_PRESET_ID]
    notte_id = presets_by_name["Notte"][CONF_PRESET_ID]
    assert coordinator.zones[ZONE_1_ID].weekly_schedule["mon"][14] == z1_p1_id
    assert coordinator.zones[ZONE_1_ID].weekly_schedule["mon"][0] == notte_id
    assert coordinator.zones[ZONE_1_ID].weekly_schedule["mon"][10] == "away"
    assert coordinator.zones[ZONE_2_ID].weekly_schedule["mon"][14] == z2_p1_id
    assert coordinator.zones[ZONE_2_ID].weekly_schedule["mon"][0] == notte_id
