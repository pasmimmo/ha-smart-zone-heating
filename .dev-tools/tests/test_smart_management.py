"""Tests for opinionated Smart Management (Smart Piggyback & 30-min Pre-Setback Cutoff)."""
from __future__ import annotations

from datetime import datetime

from conftest import (
    HEATER_SWITCH,
    TEMP_ZONE_1,
    TEMP_ZONE_2,
    VALVE_ZONE_1,
    VALVE_ZONE_2,
    WINDOW_P2_1,
    ZONE_1_ID,
    ZONE_2_ID,
    MockHardwareTracker,
    build_default_entry_data,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.climate import (
    ATTR_TEMPERATURE,
    SERVICE_SET_TEMPERATURE,
)
from homeassistant.components.climate import (
    DOMAIN as CLIMATE_DOMAIN,
)
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.smart_zone_heating.const import (
    CONF_COLD_TOLERANCE,
    CONF_COOLDOWN_ENABLED,
    CONF_EXCLUSIVE_CONTROL,
    CONF_HOT_TOLERANCE,
    CONF_SCHEDULE_ENABLED,
    CONF_SLOT_1_NAME,
    CONF_SLOT_2_NAME,
    CONF_SLOT_3_NAME,
    CONF_SLOT_4_NAME,
    CONF_SMART_MANAGEMENT_ENABLED,
    CONF_SYSTEM_NAME,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONES,
    DOMAIN,
    SLOT_1,
    SLOT_4,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
)
from custom_components.smart_zone_heating.models import should_trigger_smart_piggyback


def _monday_dt(hour: int, minute: int = 0) -> datetime:
    """Return a UTC-aware datetime for Monday 2026-12-14 at the given local HH:MM."""
    local = datetime(
        2026,
        12,
        14,
        hour,
        minute,
        tzinfo=dt_util.get_default_time_zone(),
    )
    return dt_util.as_utc(local)


async def test_smart_piggyback_midpoint_handover_and_float_precision(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify Piggyback midpoint formula (target - cold/2), idle guard, and seamless handover."""
    freezer.move_to(_monday_dt(10, 0))
    # Verify IEEE-754 boundary rounding safety: 20.2 - (0.2 / 2) = 20.1 exact
    assert should_trigger_smart_piggyback(20.1, 20.2, 0.2, 0.2) is True
    assert should_trigger_smart_piggyback(20.11, 20.2, 0.2, 0.2) is False
    assert should_trigger_smart_piggyback(20.0, 20.0, 0.3, 0.3) is False

    data = build_default_entry_data(**{CONF_SCHEDULE_ENABLED: False})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Smart",
        data=data,
        entry_id="test_smart_piggyback",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    z1.target_temp = 20.0
    z2.target_temp = 20.0
    assert coordinator.smart_management_enabled is True

    # 1. Generator OFF, Floor 2 at 19.8°C (0.1°C above base 19.7°C) -> Floor 2 waits
    mock_hardware.set_temp(TEMP_ZONE_1, 20.1)
    mock_hardware.set_temp(TEMP_ZONE_2, 19.8)
    await hass.async_block_till_done()
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF
    assert z2.piggyback_active is False

    # 2. Floor 1 drops to 19.7°C while Floor 2 is at 19.9°C (> 19.85°C) -> Floor 2 stays OFF
    mock_hardware.set_temp(TEMP_ZONE_2, 19.9)
    mock_hardware.set_temp(TEMP_ZONE_1, 19.7)
    await hass.async_block_till_done()
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # 3. Floor 2 drifts to 19.8°C (<= 19.85°C midpoint) while Floor 1 heats -> Piggyback opens Floor 2
    mock_hardware.set_temp(TEMP_ZONE_2, 19.8)
    await hass.async_block_till_done()
    assert z2.requesting_heat is True
    assert z2.piggyback_active is True
    assert hass.states.get(VALVE_ZONE_2).state == STATE_ON

    # 4. Floor 1 finishes at 20.3°C while Floor 2 is at 20.0°C -> seamless handover until 20.3°C
    mock_hardware.set_temp(TEMP_ZONE_2, 20.0)
    mock_hardware.set_temp(TEMP_ZONE_1, 20.3)
    mock_hardware.set_power(110.0)
    await hass.async_block_till_done()
    assert z1.requesting_heat is False
    assert z2.requesting_heat is True
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_2).state == STATE_ON
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # 5. Floor 2 completes at 20.3°C -> Heater turns OFF and enters Cooldown; Piggyback won't start during cooldown
    mock_hardware.set_temp(TEMP_ZONE_2, 20.3)
    mock_hardware.set_power(80.0)
    await hass.async_block_till_done()
    assert coordinator.in_cooldown is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF

    mock_hardware.set_temp(TEMP_ZONE_2, 19.8)
    await hass.async_block_till_done()
    assert z2.requesting_heat is False
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF


async def test_smart_piggyback_blocked_by_open_window(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify open window on Floor 2 prevents Smart Piggyback while Floor 1 heats."""
    freezer.move_to(_monday_dt(10, 0))
    data = build_default_entry_data(**{CONF_SCHEDULE_ENABLED: False})
    data[CONF_ZONES][1][CONF_WINDOW_ENABLED] = True
    data[CONF_ZONES][1][CONF_WINDOW_SENSORS] = [WINDOW_P2_1]

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Smart Window",
        data=data,
        entry_id="test_smart_window",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator.zones[ZONE_1_ID].target_temp = 20.0
    coordinator.zones[ZONE_2_ID].target_temp = 20.0

    mock_hardware.set_window(WINDOW_P2_1, True)
    mock_hardware.set_temp(TEMP_ZONE_1, 19.7)
    mock_hardware.set_temp(TEMP_ZONE_2, 19.8)
    await hass.async_block_till_done()

    assert coordinator.zones[ZONE_1_ID].requesting_heat is True
    assert coordinator.zones[ZONE_2_ID].requesting_heat is False
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF


async def test_smart_pre_setback_cutoff_blocks_cold_start_and_allows_manual_override(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify Pre-Setback Cutoff blocks cold starts & Piggyback <= 30 min before Off/colder slot."""
    freezer.move_to(_monday_dt(6, 25))
    data = build_default_entry_data(**{CONF_COOLDOWN_ENABLED: False})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Cutoff",
        data=data,
        entry_id="test_smart_cutoff",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]

    # Floor 1 wakes up early on Monday (all day SLOT_1 20.5°C)
    week_z1 = {day: [SLOT_1] * 48 for day in WEEKDAYS}
    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, week_z1)

    # Floor 2 schedule on Monday: 06:00..07:00 = SLOT_1 (20.0°C), 07:00+ = OFF
    week_z2 = {day: [SLOT_1] * 48 for day in WEEKDAYS}
    for idx in range(14, 48):
        week_z2["mon"][idx] = WEEKLY_PRESET_OFF
    await coordinator.async_set_zone_weekly_schedule(ZONE_2_ID, week_z2)

    # At 06:35 (25 min before 07:00 OFF): Floor 2 drops to 19.6°C (below cold trigger) AND Floor 1 heats
    # Both cold start and Piggyback MUST stay inhibited on Floor 2!
    dt_0635 = _monday_dt(6, 35)
    freezer.move_to(dt_0635)
    async_fire_time_changed(hass, dt_0635)
    mock_hardware.set_temp(TEMP_ZONE_1, 19.0)
    mock_hardware.set_temp(TEMP_ZONE_2, 19.6)
    await hass.async_block_till_done()

    assert z1.requesting_heat is True
    assert z2.pre_setback_inhibited is True
    assert z2.requesting_heat is False
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF

    # Temporary manual override (PRESET_NONE) explicitly bypasses Pre-Setback Cutoff
    ent_reg = er.async_get(hass)
    clim2 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_2_ID}_climate"
    )
    assert clim2 is not None
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim2, ATTR_TEMPERATURE: 21.0},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert z2.pre_setback_inhibited is False
    assert z2.requesting_heat is True
    assert hass.states.get(VALVE_ZONE_2).state == STATE_ON

    # Also verify fallback 4-slot schedule detects colder SLOT_4 (22:00 -> 18.0°C) at 21:40
    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, None)
    z1.requesting_heat = False
    mock_hardware.set_temp(TEMP_ZONE_1, 21.2)
    await hass.async_block_till_done()
    dt_2140 = _monday_dt(21, 40)
    freezer.move_to(dt_2140)
    async_fire_time_changed(hass, dt_2140)
    await coordinator.async_evaluate()
    assert z1.slot_temps[SLOT_4] == 18.0

    mock_hardware.set_temp(TEMP_ZONE_1, 19.5)
    await hass.async_block_till_done()
    assert z1.pre_setback_inhibited is True
    assert z1.requesting_heat is False


async def test_smart_management_toggle_off_in_options_flow_disables_rules(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify disabling Smart Management via Gear Menu Section 1 restores strict hysteresis."""
    freezer.move_to(_monday_dt(10, 0))
    data = build_default_entry_data(**{CONF_SCHEDULE_ENABLED: False})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Toggle Smart",
        data=data,
        entry_id="test_smart_toggle",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator.zones[ZONE_1_ID].target_temp = 20.0
    coordinator.zones[ZONE_2_ID].target_temp = 20.0

    mock_hardware.set_temp(TEMP_ZONE_1, 19.7)
    mock_hardware.set_temp(TEMP_ZONE_2, 19.8)
    await hass.async_block_till_done()
    assert coordinator.zones[ZONE_2_ID].piggyback_active is True

    # Reset Floor 2 and turn OFF Smart Management via OptionsFlow general_settings
    mock_hardware.set_temp(TEMP_ZONE_2, 20.5)
    await hass.async_block_till_done()
    assert coordinator.zones[ZONE_2_ID].requesting_heat is False

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Riscaldamento Toggle Smart",
            CONF_COLD_TOLERANCE: 0.3,
            CONF_HOT_TOLERANCE: 0.3,
            CONF_SMART_MANAGEMENT_ENABLED: False,
            CONF_EXCLUSIVE_CONTROL: False,
            CONF_SLOT_1_NAME: "Fascia 1",
            CONF_SLOT_2_NAME: "Fascia 2",
            CONF_SLOT_3_NAME: "Fascia 3",
            CONF_SLOT_4_NAME: "Fascia 4",
        },
    )
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator.zones[ZONE_1_ID].target_temp = 20.0
    coordinator.zones[ZONE_2_ID].target_temp = 20.0
    assert coordinator.smart_management_enabled is False

    mock_hardware.set_temp(TEMP_ZONE_1, 19.7)
    mock_hardware.set_temp(TEMP_ZONE_2, 19.8)
    await hass.async_block_till_done()
    assert coordinator.zones[ZONE_2_ID].requesting_heat is False
    assert coordinator.zones[ZONE_2_ID].piggyback_active is False
