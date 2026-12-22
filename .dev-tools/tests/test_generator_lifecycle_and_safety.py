"""Tests for Generator Lifecycle Estimation (Watt & Timer fallback) and Manual Ignition Safety."""
from __future__ import annotations

from datetime import timedelta

from conftest import (
    HEATER_SWITCH,
    TEMP_ZONE_1,
    VALVE_ZONE_1,
    VALVE_ZONE_2,
    ZONE_2_ID,
    MockHardwareTracker,
    build_default_entry_data,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache,
)

from custom_components.smart_zone_heating.const import (
    CONF_MANUAL_SAFETY_ZONE_ID,
    CONF_USE_SEPARATE_MANUAL_ZONE,
    DOMAIN,
    GeneratorPhase,
)


async def test_generator_lifecycle_watt_cooldown_and_completion(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test full lifecycle: Heating (Running) -> Cooldown (Watt >= threshold) -> Off (Watt < threshold)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_lifecycle_watt",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator.zones["zone_1_piano_1"].target_temp = 20.5
    assert coordinator.generator_phase == GeneratorPhase.OFF

    # 1. Start heating: temp drops to 19.5°C, stove power rises to 120W
    mock_hardware.set_temp(TEMP_ZONE_1, 19.5)
    mock_hardware.set_power(120.0)
    await hass.async_block_till_done()

    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON
    assert coordinator.generator_phase == GeneratorPhase.RUNNING

    # 2. Target reached (21.0°C): Heater turns OFF, but stove still draws 85W (>= 10W)
    # Cooldown valve (Zone 1) MUST stay OPEN to dissipate residual heat
    mock_hardware.set_temp(TEMP_ZONE_1, 21.0)
    mock_hardware.set_power(85.0)
    await hass.async_block_till_done()

    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert coordinator.in_cooldown is True
    assert coordinator.generator_phase == GeneratorPhase.STOPPING_COOLDOWN
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON

    # 3. Advance time past initial grace period (20 seconds), stove still at 60W -> stays in cooldown
    future = dt_util.utcnow() + timedelta(seconds=20)
    freezer.move_to(future)
    async_fire_time_changed(hass, future)
    mock_hardware.set_power(60.0)
    await hass.async_block_till_done()

    assert coordinator.in_cooldown is True
    assert coordinator.generator_phase == GeneratorPhase.STOPPING_COOLDOWN
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON

    # 4. Stove drops below threshold (3W < 10W) -> shutdown countdown (30 min in test config) starts
    mock_hardware.set_power(3.0)
    await hass.async_block_till_done()

    assert coordinator.in_cooldown is True
    assert coordinator.cooldown_until is not None
    assert coordinator.cooldown_remaining_minutes == 30
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON

    # 5. Simulate a post-purge fan spike (55W >= 10W) 20 min later -> timer resets, stays in cooldown (NO manual_override!)
    spike_at = dt_util.utcnow() + timedelta(minutes=20)
    freezer.move_to(spike_at)
    async_fire_time_changed(hass, spike_at)
    mock_hardware.set_power(55.0)
    await hass.async_block_till_done()

    assert coordinator.in_cooldown is True
    assert coordinator.cooldown_until is None
    assert coordinator.manual_safety_active is False
    assert coordinator.generator_phase == GeneratorPhase.STOPPING_COOLDOWN
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON

    # 6. Spike finishes (3W < 10W): countdown restarts fresh for 30 min, then closes Valve 1 cleanly at expiry
    drop_again = dt_util.utcnow() + timedelta(minutes=4)
    freezer.move_to(drop_again)
    async_fire_time_changed(hass, drop_again)
    mock_hardware.set_power(3.0)
    await hass.async_block_till_done()
    assert coordinator.cooldown_until is not None

    end_time = dt_util.utcnow() + timedelta(minutes=31)
    freezer.move_to(end_time)
    async_fire_time_changed(hass, end_time)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert coordinator.in_cooldown is False
    assert coordinator.generator_phase == GeneratorPhase.OFF
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF


async def test_cooldown_falls_back_to_timer_when_power_sensor_unavailable(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test fallback to timer when the Watt sensor goes unavailable during cooldown."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_lifecycle_fallback",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator.zones["zone_1_piano_1"].target_temp = 20.5

    # Heat then stop heating to enter cooldown
    mock_hardware.set_temp(TEMP_ZONE_1, 19.5)
    mock_hardware.set_power(100.0)
    await hass.async_block_till_done()

    mock_hardware.set_temp(TEMP_ZONE_1, 21.0)
    await hass.async_block_till_done()
    assert coordinator.in_cooldown is True

    # Power sensor goes offline during cooldown -> fallback timer keeps Valve 1 open
    mock_hardware.set_power(STATE_UNAVAILABLE)
    future_grace = dt_util.utcnow() + timedelta(seconds=20)
    freezer.move_to(future_grace)
    async_fire_time_changed(hass, future_grace)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert coordinator.in_cooldown is True
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON

    # Advance past the 30-minute fallback timer -> cooldown finishes and Valve 1 closes
    future_end = dt_util.utcnow() + timedelta(minutes=31)
    freezer.move_to(future_end)
    async_fire_time_changed(hass, future_end)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert coordinator.in_cooldown is False
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF


async def test_manual_ignition_detection_and_dedicated_valve(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Test manual ignition detection when thermostats are idle but Watt >= threshold."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(
            **{
                CONF_USE_SEPARATE_MANUAL_ZONE: True,
                CONF_MANUAL_SAFETY_ZONE_ID: ZONE_2_ID,
            }
        ),
        entry_id="test_manual_ignition",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data

    # All zones are warm (21.0°C >= 20.5°C), heater switch is OFF
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF

    # Someone turns on the stove manually from the physical panel -> power jumps to 140W
    mock_hardware.set_power(140.0)
    await hass.async_block_till_done()

    assert coordinator.manual_safety_active is True
    assert coordinator.generator_phase == GeneratorPhase.MANUAL_OVERRIDE
    # Dedicated manual safety valve (Zone 2) opens automatically
    assert hass.states.get(VALVE_ZONE_2).state == STATE_ON
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF

    # Manual fire turns off -> power drops to 0W -> Zone 2 valve closes
    mock_hardware.set_power(0.0)
    await hass.async_block_till_done()

    assert coordinator.manual_safety_active is False
    assert coordinator.generator_phase == GeneratorPhase.OFF
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF


async def test_manual_ignition_seamless_transition_when_thermostat_requests_heat(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Scenario 8c: Stove is manually ignited (MANUAL_OVERRIDE), then Floor 1 requests heat -> transitions to RUNNING."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_manual_to_auto",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator.zones["zone_1_piano_1"].target_temp = 20.5

    # 1. Stove turned on manually at 150W while thermostats are idle
    mock_hardware.set_power(150.0)
    await hass.async_block_till_done()
    assert coordinator.manual_safety_active is True
    assert coordinator.generator_phase == GeneratorPhase.MANUAL_OVERRIDE
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF

    # 2. Floor 1 temperature drops to 19.5°C -> Thermostat requests heat
    # System seamlessly transitions from MANUAL_OVERRIDE to RUNNING
    mock_hardware.set_temp(TEMP_ZONE_1, 19.5)
    await hass.async_block_till_done()

    assert coordinator.manual_safety_active is False
    assert coordinator.generator_phase == GeneratorPhase.RUNNING
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON


async def test_cooldown_restored_across_reload_without_false_manual_override(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Reloading HA while stove is still cooling down (>= threshold W) must resume cooldown, not MANUAL_OVERRIDE."""
    now_utc = dt_util.utcnow()
    entry_id = "test_cooldown_restore"
    mock_hardware.set_power(71.5)
    mock_restore_cache(
        hass,
        [
            State(
                "sensor.riscaldamento_test_szh_heat_generator",
                GeneratorPhase.STOPPING_COOLDOWN.value,
                {
                    "in_cooldown": True,
                    "cooldown_started_at": (now_utc - timedelta(minutes=10)).isoformat(),
                    "cooldown_until": None,
                    "cooldown_zone_id": "zone_1_piano_1",
                },
            )
        ],
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id=entry_id,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.in_cooldown is True
    assert coordinator.manual_safety_active is False
    assert coordinator.generator_phase == GeneratorPhase.STOPPING_COOLDOWN
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON


async def test_transient_temp_sensor_glitch_under_5s_does_not_bounce_heater(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Sub-5s unavailable glitch on temp sensor keeps heating active; >= 5s stops heat cleanly."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_temp_glitch",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator._startup_grace_until = None
    coordinator.zones["zone_1_piano_1"].target_temp = 20.5

    mock_hardware.set_temp(TEMP_ZONE_1, 19.5)
    mock_hardware.set_power(100.0)
    await hass.async_block_till_done()
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # Brief 2s dropout -> heater MUST NOT bounce OFF
    mock_hardware.set_temp(TEMP_ZONE_1, STATE_UNAVAILABLE)
    t_2s = dt_util.utcnow() + timedelta(seconds=2)
    freezer.move_to(t_2s)
    async_fire_time_changed(hass, t_2s)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert coordinator.zones["zone_1_piano_1"].requesting_heat is True

    # Recover before 5s -> heating continues seamlessly
    mock_hardware.set_temp(TEMP_ZONE_1, 19.6)
    await hass.async_block_till_done()
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # Prolonged outage (> 5s) -> safely turns off heating and flags unavailability
    mock_hardware.set_temp(TEMP_ZONE_1, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    t_6s = dt_util.utcnow() + timedelta(seconds=6)
    freezer.move_to(t_6s)
    async_fire_time_changed(hass, t_6s)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert coordinator.zones["zone_1_piano_1"].requesting_heat is False
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
