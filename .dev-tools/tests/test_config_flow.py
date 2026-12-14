"""Tests for Smart Zone Heating ConfigFlow, 5-section thematic Gear Menu, and v1->v2 migration."""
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
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smart_zone_heating.config_flow import (
    CONF_EDIT_ANOTHER_ZONE,
    CONF_SELECTED_ZONE_ID,
)
from custom_components.smart_zone_heating.const import (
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
    CONF_SLOT_1_NAME,
    CONF_SLOT_1_START_TIME,
    CONF_SLOT_2_ENABLED,
    CONF_SLOT_2_NAME,
    CONF_SLOT_3_NAME,
    CONF_SLOT_4_NAME,
    CONF_SYSTEM_NAME,
    CONF_TEMP_AWAY,
    CONF_TEMP_SENSOR,
    CONF_TEMP_SLOT_1,
    CONF_TEMP_SLOT_2,
    CONF_TEMP_SLOT_3,
    CONF_TEMP_SLOT_4,
    CONF_USE_POWER_SENSOR,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    CONF_VALVE_ENTITY,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONE_COUNT,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONE_SCHEDULE_ENABLED,
    CONF_ZONES,
    DOMAIN,
    NOTIFY_LEVEL_INFO,
    SLOT_1,
    SLOT_2,
    SLOT_3,
    SLOT_4,
)


async def test_full_config_flow_wizard(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Test the streamlined multi-step ConfigFlow wizard (default slots, windows, notifications)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"

    # Step 1: User settings proceed directly to Step 2 Zone setup with default schedule slots
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Casa Test",
            CONF_ZONE_COUNT: 1,
            CONF_COLD_TOLERANCE: 0.4,
            CONF_HOT_TOLERANCE: 0.2,
            CONF_SCHEDULE_ENABLED: True,
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "zone"

    # Step 2: Zone 1 with 5 fixed presets and window group
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ZONE_NAME: "Piano 1",
            CONF_VALVE_ENTITY: VALVE_ZONE_1,
            CONF_TEMP_SENSOR: TEMP_ZONE_1,
            CONF_TEMP_SLOT_1: 20.5,
            CONF_TEMP_SLOT_2: 20.0,
            CONF_TEMP_SLOT_3: 21.5,
            CONF_TEMP_SLOT_4: 18.0,
            CONF_TEMP_AWAY: 16.0,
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
    assert result["data"][CONF_SLOT_1_NAME] == "Fascia 1"
    assert result["data"][CONF_SLOT_1_START_TIME] == "07:00:00"
    assert result["data"][CONF_SLOT_2_ENABLED] is True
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


async def test_options_flow_general_generator_and_empty_config_box(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify Device page has zero Configuration entities and Gear menu updates general & generator settings."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_opt_flow",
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

    # 1. System, Tolerances & Schedule Slots (Section 1) in 1 click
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
    assert result["step_id"] == "general_settings"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Casa Rinnovata",
            CONF_COLD_TOLERANCE: 0.6,
            CONF_HOT_TOLERANCE: 0.1,
            CONF_SLOT_1_NAME: "Giorno",
            CONF_SLOT_2_NAME: "",
            CONF_SLOT_3_NAME: "Sera",
            CONF_SLOT_4_NAME: "Notte",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert entry.title == "Casa Rinnovata"
    assert coordinator.system_name == "Casa Rinnovata"
    assert coordinator.cold_tolerance == 0.6
    assert coordinator.hot_tolerance == 0.1
    assert coordinator.get_slot_name(SLOT_1) == "Giorno"
    assert coordinator.get_slot_name(SLOT_2) == "Fascia 2"
    assert coordinator.get_slot_name(SLOT_3) == "Sera"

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


async def test_options_flow_slot_names_zone_hardware_and_notifications(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Test optional slot name validation in general_settings, zone updates, and notification settings."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_opt_zones_slots",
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

    # 1. Optional slot names in general_settings: duplicate name error -> valid save
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    assert result["step_id"] == "general_settings"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Riscaldamento Test",
            CONF_COLD_TOLERANCE: 0.3,
            CONF_HOT_TOLERANCE: 0.3,
            CONF_SLOT_1_NAME: "Mattina",
            CONF_SLOT_2_NAME: "Mattina",
            CONF_SLOT_3_NAME: "Sera",
            CONF_SLOT_4_NAME: "Notte",
        },
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"][CONF_SLOT_2_NAME] == "duplicate_slot_name"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Riscaldamento Test",
            CONF_COLD_TOLERANCE: 0.3,
            CONF_HOT_TOLERANCE: 0.3,
            CONF_SLOT_1_NAME: "Mattina",
            CONF_SLOT_2_NAME: "Pranzo",
            CONF_SLOT_3_NAME: "",
            CONF_SLOT_4_NAME: "Notte",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.get_slot_name(SLOT_1) == "Mattina"
    assert coordinator.get_slot_name(SLOT_2) == "Pranzo"
    assert coordinator.get_slot_name(SLOT_3) == "Fascia 3"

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
            CONF_TEMP_SLOT_1: 21.5,
            CONF_TEMP_SLOT_2: 20.5,
            CONF_TEMP_SLOT_3: 21.0,
            CONF_TEMP_SLOT_4: 18.5,
            CONF_TEMP_AWAY: 15.5,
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
            CONF_TEMP_SLOT_1: 19.5,
            CONF_TEMP_SLOT_2: 19.5,
            CONF_TEMP_SLOT_3: 20.5,
            CONF_TEMP_SLOT_4: 17.5,
            CONF_TEMP_AWAY: 15.0,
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
    assert z1.slot_temps[SLOT_1] == 21.5
    assert z1.is_slot_enabled(SLOT_3) is True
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


async def test_v11_config_entry_migration_and_entity_cleanup(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify v1.1.x entries (day/night + hysteresis + obsolete entities) migrate cleanly to v2."""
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

    assert entry.version == 2
    assert "hysteresis" not in entry.data
    assert "day_start_time" not in entry.data
    assert entry.data[CONF_COLD_TOLERANCE] == 0.4
    assert entry.data[CONF_HOT_TOLERANCE] == 0.4

    remaining = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    assert not any(e.domain in ("number", "select", "time") for e in remaining)
    assert not any(e.unique_id == f"{entry.entry_id}_exclusive_control" for e in remaining)

    coordinator = entry.runtime_data
    assert coordinator.cold_tolerance == 0.4
    assert coordinator.hot_tolerance == 0.4
    assert coordinator.lookahead_enabled is True
    assert coordinator.get_slot_start_time(SLOT_1).strftime("%H:%M") == "07:30"
    assert coordinator.get_slot_start_time(SLOT_4).strftime("%H:%M") == "22:30"
    assert coordinator.zones[ZONE_1_ID].slot_temps[SLOT_1] == 21.0
    assert coordinator.zones[ZONE_1_ID].slot_temps[SLOT_2] == 21.0
    assert coordinator.zones[ZONE_1_ID].slot_temps[SLOT_3] == 21.0
    assert coordinator.zones[ZONE_1_ID].slot_temps[SLOT_4] == 18.0
    assert coordinator.resolve_preset_key("Giorno") == SLOT_1
    assert coordinator.resolve_preset_key("Notte") == SLOT_4


async def test_v12_and_pre_v2_options_migration_preserves_custom_settings(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify v1.2 / pre-v2 entries with options migrate morning..night & smart_management_enabled."""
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

    assert entry.version == 2
    assert "smart_management_enabled" not in entry.data
    assert "smart_management_enabled" not in entry.options
    assert "morning_start_time" not in entry.options
    assert not any(
        e.unique_id == f"{entry.entry_id}_slot_morning_enabled"
        for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    )

    coordinator = entry.runtime_data
    assert coordinator.lookahead_enabled is False
    assert coordinator.is_slot_enabled(SLOT_1) is True
    assert coordinator.is_slot_enabled(SLOT_4) is False
    assert coordinator.get_slot_start_time(SLOT_1).strftime("%H:%M") == "06:30"
    assert coordinator.get_slot_start_time(SLOT_4).strftime("%H:%M") == "23:00"
    assert coordinator.zones[ZONE_1_ID].slot_temps[SLOT_1] == 20.5
    assert coordinator.zones[ZONE_1_ID].slot_temps[SLOT_4] == 17.0
    assert coordinator.resolve_preset_key("Mattina") == SLOT_1
    assert coordinator.resolve_preset_key("evening") == SLOT_3
