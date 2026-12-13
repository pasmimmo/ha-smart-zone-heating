"""Tests for 4 custom-named slots, fixed presets, temporary override, INFO notifications, and RestoreEntity."""
from __future__ import annotations

from datetime import datetime, timedelta

from conftest import (
    HEATER_SWITCH,
    TEMP_ZONE_1,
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
    ATTR_HVAC_MODE,
    ATTR_PRESET_MODE,
    ATTR_TEMPERATURE,
    PRESET_NONE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_PRESET_MODE,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.components.climate import (
    DOMAIN as CLIMATE_DOMAIN,
)
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache,
)

from custom_components.smart_zone_heating.const import (
    CONF_COOLDOWN_ENABLED,
    CONF_EXCLUSIVE_CONTROL,
    CONF_NOTIFY_ERROR_REPEAT_MINUTES,
    CONF_NOTIFY_LEVEL,
    CONF_NOTIFY_REPEAT_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_WARNING_REPEAT_MINUTES,
    CONF_SLOT_1_NAME,
    CONF_SLOT_2_ENABLED,
    CONF_SLOT_2_NAME,
    CONF_SLOT_3_NAME,
    CONF_SLOT_4_NAME,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONES,
    DOMAIN,
    NOTIFY_LEVEL_ERROR,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_WARNING,
    PRESET_AWAY,
    SLOT_1,
    SLOT_3,
    SLOT_4,
)


def _local_dt(hour: int, minute: int = 0) -> datetime:
    """Return a UTC-aware datetime corresponding to local HA wall-clock hour/minute."""
    local = datetime(2026, 12, 11, hour, minute, tzinfo=dt_util.get_default_time_zone())
    return dt_util.as_utc(local)


async def test_controls_switches_update_without_reloading_integration(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify toggling daily Controls switches updates in memory without triggering ConfigEntry reload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(),
        entry_id="test_no_reload",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator_before = hass.data[DOMAIN][entry.entry_id]
    ent_reg = er.async_get(hass)
    away_eid = ent_reg.async_get_entity_id(
        SWITCH_DOMAIN, DOMAIN, f"{entry.entry_id}_global_away"
    )
    sched_eid = ent_reg.async_get_entity_id(
        SWITCH_DOMAIN, DOMAIN, f"{entry.entry_id}_schedule_enabled"
    )
    assert away_eid is not None
    assert sched_eid is not None

    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: away_eid},
        blocking=True,
    )
    await hass.services.async_call(
        SWITCH_DOMAIN,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: sched_eid},
        blocking=True,
    )
    await hass.async_block_till_done()

    coordinator_after = hass.data[DOMAIN][entry.entry_id]
    assert coordinator_after is coordinator_before
    assert coordinator_after.global_away_mode is True
    assert coordinator_after.schedule_enabled is False


async def test_fixed_presets_and_temporary_target_temp_override(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify manual temperature adjustment switches preset to 'none' without altering fixed presets."""
    data = build_default_entry_data(
        **{
            CONF_SLOT_1_NAME: "Mattina",
            CONF_SLOT_2_NAME: "Pranzo",
            CONF_SLOT_3_NAME: "Sera",
            CONF_SLOT_4_NAME: "Notte",
        }
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_climate_fixed_presets",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    ent_reg = er.async_get(hass)
    clim_eid = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    assert clim_eid is not None

    zone = coordinator.zones[ZONE_1_ID]

    # 1. Select fixed custom preset "Mattina" (slot_1) -> target_temp becomes 20.5°C
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_PRESET_MODE: "Mattina"},
        blocking=True,
    )
    assert zone.preset_mode == SLOT_1
    assert zone.target_temp == 20.5
    assert hass.states.get(clim_eid).attributes[ATTR_PRESET_MODE] == "Mattina"

    # 2. Manually adjust temperature to 22.5°C -> preset switches to PRESET_NONE ('none')
    # Fixed preset slot_1 MUST remain untouched at 20.5°C!
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_TEMPERATURE: 22.5},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert zone.preset_mode == PRESET_NONE
    assert zone.target_temp == 22.5
    assert zone.slot_temps[SLOT_1] == 20.5
    assert hass.states.get(clim_eid).attributes[ATTR_PRESET_MODE] == PRESET_NONE

    # 3. Switching back to "Mattina" restores fixed 20.5°C
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_PRESET_MODE: "Mattina"},
        blocking=True,
    )
    assert zone.preset_mode == SLOT_1
    assert zone.target_temp == 20.5

    # 4. Select AWAY -> target_temp becomes 16.0°C; manual override leaves temp_away at 16.0°C
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_PRESET_MODE: PRESET_AWAY},
        blocking=True,
    )
    assert zone.target_temp == 16.0
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_TEMPERATURE: 17.5},
        blocking=True,
    )
    assert zone.preset_mode == PRESET_NONE
    assert zone.target_temp == 17.5
    assert zone.temp_away == 16.0

    # 5. Turn thermostat OFF
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_HVAC_MODE: HVACMode.OFF},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert zone.hvac_mode_enabled is False


async def test_four_slot_schedule_partial_slots_and_temp_override_reset(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test 4 custom slots, partial disabling via config/options, and temporary override reset."""
    freezer.move_to(_local_dt(8, 0))
    data = build_default_entry_data(
        **{
            CONF_SLOT_1_NAME: "Mattina",
            CONF_SLOT_2_ENABLED: False,
            CONF_SLOT_2_NAME: "Pranzo",
            CONF_SLOT_3_NAME: "Sera",
            CONF_SLOT_4_NAME: "Notte",
        }
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_four_slots",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    assert z1.preset_mode == SLOT_1
    assert z1.target_temp == 20.5

    # Verify disabled slot "Pranzo" is NOT listed in thermostat preset_modes
    ent_reg = er.async_get(hass)
    clim1 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    assert hass.states.get(clim1).attributes["preset_modes"] == [
        PRESET_NONE,
        "Mattina",
        "Sera",
        "Notte",
        PRESET_AWAY,
    ]

    # Set temporary temperature on Zone 1 while in Slot 1
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim1, ATTR_TEMPERATURE: 23.0},
        blocking=True,
    )
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 23.0

    # Advance to 14:00 (Slot 2 is disabled -> stays on Slot 1 / temporary override!)
    dt_1400 = _local_dt(14, 0)
    freezer.move_to(dt_1400)
    async_fire_time_changed(hass, dt_1400)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 23.0
    assert z2.preset_mode == SLOT_1

    # Advance to 18:30 (Slot 3 "Sera" starts -> BOTH zones transition to Slot 3; z1 override resets!)
    dt_1830 = _local_dt(18, 30)
    freezer.move_to(dt_1830)
    async_fire_time_changed(hass, dt_1830)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == SLOT_3
    assert z1.target_temp == 21.0
    assert hass.states.get(clim1).attributes[ATTR_PRESET_MODE] == "Sera"
    assert z2.preset_mode == SLOT_3
    assert z2.target_temp == 20.5

    # Advance to 22:30 (Slot 4 "Notte" starts)
    dt_2230 = _local_dt(22, 30)
    freezer.move_to(dt_2230)
    async_fire_time_changed(hass, dt_2230)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == SLOT_4
    assert z1.target_temp == 18.0
    assert hass.states.get(clim1).attributes[ATTR_PRESET_MODE] == "Notte"


async def test_exclusive_control_and_unavailability_debounce(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test exclusive control switch restoration and 5-second unavailability debounce."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(**{CONF_EXCLUSIVE_CONTROL: True}),
        entry_id="test_excl_unavail",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator._startup_grace_until = None

    # 1. Exclusive control: manually turning ON Valve 1 while idle reverts it back to OFF
    mock_hardware.set_switch_state(VALVE_ZONE_1, STATE_ON)
    await hass.async_block_till_done()
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF

    # 2. Unavailability debounce: sensor goes unavailable -> not flagged before 5s
    mock_hardware.set_temp(TEMP_ZONE_1, "unavailable")
    await hass.async_block_till_done()
    assert coordinator.problem_detected is False

    # Advance 6 seconds -> confirmed unavailable
    future = dt_util.utcnow() + timedelta(seconds=6)
    freezer.move_to(future)
    async_fire_time_changed(hass, future)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert coordinator.problem_detected is True
    assert TEMP_ZONE_1 in coordinator.unavailable_entities

    # Restore sensor -> problem cleared immediately
    mock_hardware.set_temp(TEMP_ZONE_1, 20.5)
    await hass.async_block_till_done()
    assert coordinator.problem_detected is False


async def test_configuration_restored_after_restart(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify HVAC mode, temporary PRESET_NONE temperature, fixed preset, and window_paused_hvac survive restart."""
    mock_hardware.set_window(WINDOW_P2_1, True)
    mock_restore_cache(
        hass,
        [
            State(
                "climate.riscaldamento_test_szh_termostato_piano_1",
                HVACMode.HEAT,
                {
                    ATTR_PRESET_MODE: PRESET_NONE,
                    ATTR_TEMPERATURE: 22.5,
                },
            ),
            State(
                "climate.riscaldamento_test_szh_termostato_piano_2",
                HVACMode.OFF,
                {
                    ATTR_PRESET_MODE: PRESET_AWAY,
                    ATTR_TEMPERATURE: 16.0,
                    "window_paused_hvac": True,
                    "window_inhibited": True,
                },
            ),
        ],
    )

    data = build_default_entry_data()
    data[CONF_ZONES][1][CONF_WINDOW_ENABLED] = True
    data[CONF_ZONES][1][CONF_WINDOW_SENSORS] = [WINDOW_P2_1]

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_restart_restore",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]

    assert z1.hvac_mode_enabled is True
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 22.5
    assert z1.slot_temps[SLOT_1] == 20.5

    assert z2.hvac_mode_enabled is False
    assert z2.preset_mode == PRESET_AWAY
    assert z2.target_temp == 16.0
    assert z2.window_paused_hvac is True

    mock_hardware.set_window(WINDOW_P2_1, False)
    await hass.async_block_till_done()
    assert z2.hvac_mode_enabled is True
    assert z2.window_paused_hvac is False


async def test_notifications_error_recovery_warning_and_info_levels(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test ERROR, RECOVERY, WARNING, and new INFO notification filtering levels."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(
            **{
                CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
                CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_WARNING,
            }
        ),
        entry_id="test_notifications",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator._startup_grace_until = None
    mock_hardware.clear_log()

    # 1. With level=WARNING, starting heating does NOT fire INFO notifications
    coordinator.zones[ZONE_1_ID].target_temp = 20.5
    mock_hardware.set_temp(TEMP_ZONE_1, 19.0)
    await hass.async_block_till_done()
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert not any("[INFO]" in n["message"] for n in mock_hardware.notifications)

    # 2. Sensor unavailable -> ERROR notification
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_1, "unavailable")
    await hass.async_block_till_done()
    future = dt_util.utcnow() + timedelta(seconds=6)
    freezer.move_to(future)
    async_fire_time_changed(hass, future)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert any("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications)
    assert any(
        "[ERROR] Status:" in n["message"] and "[ERROR] Reason:" in n["message"]
        for n in mock_hardware.notifications
    )

    # 3. Sensor comes back online -> RECOVERY notification
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_1, 21.0)
    await hass.async_block_till_done()
    assert any("✅[SZH] -" in n["title"] for n in mock_hardware.notifications)
    assert any("[OK] Status:" in n["message"] for n in mock_hardware.notifications)

    # Finish cooldown so stove is idle
    future_cool = dt_util.utcnow() + timedelta(seconds=20)
    freezer.move_to(future_cool)
    async_fire_time_changed(hass, future_cool)
    mock_hardware.set_power(0.0)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert coordinator.in_cooldown is False

    # 4. Manual ignition while idle -> WARNING notification
    mock_hardware.clear_log()
    mock_hardware.set_power(140.0)
    await hass.async_block_till_done()
    assert any("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications)
    assert any("[WARN] Value: 140W >= 10W" in n["message"] for n in mock_hardware.notifications)

    mock_hardware.set_power(0.0)
    await hass.async_block_till_done()

    # INFO level: heater/valve ON/OFF emit [INFO], while DEBUG reverts are filtered!
    coordinator.notify_level = NOTIFY_LEVEL_INFO
    coordinator.exclusive_control = True
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_1, 19.0)
    await hass.async_block_till_done()

    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert any("[INFO] Status:" in n["message"] for n in mock_hardware.notifications)
    assert not any("[DEBUG]" in n["message"] for n in mock_hardware.notifications)

    # Exclusive control manual revert is DEBUG -> filtered out at INFO level
    mock_hardware.clear_log()
    mock_hardware.set_switch_state(VALVE_ZONE_2, STATE_ON)
    await hass.async_block_till_done()
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF
    assert not any("[DEBUG]" in n["message"] for n in mock_hardware.notifications)

    # 5. If level is set to ERROR, WARNING events are filtered out
    coordinator.notify_level = NOTIFY_LEVEL_ERROR
    mock_hardware.set_temp(TEMP_ZONE_1, 21.0)
    await hass.async_block_till_done()
    future_cool2 = dt_util.utcnow() + timedelta(seconds=20)
    freezer.move_to(future_cool2)
    async_fire_time_changed(hass, future_cool2)
    mock_hardware.set_power(0.0)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    mock_hardware.clear_log()
    mock_hardware.set_power(140.0)
    await hass.async_block_till_done()
    assert not any("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications)


async def test_repeat_notifications_for_unresolved_error_and_warning(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify unresolved Error (10m) and Warning (30m) alerts repeat periodically until resolved."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(
            **{
                CONF_COOLDOWN_ENABLED: False,
                CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
                CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_WARNING,
                CONF_NOTIFY_REPEAT_ENABLED: True,
                CONF_NOTIFY_ERROR_REPEAT_MINUTES: 10,
                CONF_NOTIFY_WARNING_REPEAT_MINUTES: 30,
            }
        ),
        entry_id="test_repeat_alerts",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator._startup_grace_until = None
    mock_hardware.clear_log()

    # 1. Sensor unavailable -> initial ERROR after 5s confirmation
    mock_hardware.set_temp(TEMP_ZONE_1, "unavailable")
    await hass.async_block_till_done()
    t0 = dt_util.utcnow() + timedelta(seconds=6)
    freezer.move_to(t0)
    async_fire_time_changed(hass, t0)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert sum("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications) == 1

    # Advance 9 minutes -> not yet 10 min, no repeat!
    mock_hardware.clear_log()
    t9 = dt_util.utcnow() + timedelta(minutes=9)
    freezer.move_to(t9)
    async_fire_time_changed(hass, t9)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert not any("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications)

    # Advance 1 more minute (10 min elapsed) -> repeat ERROR fires!
    t10 = dt_util.utcnow() + timedelta(minutes=1)
    freezer.move_to(t10)
    async_fire_time_changed(hass, t10)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert sum("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications) == 1
    assert any("promemoria dispositivo ancora indisponibile" in n["message"] for n in mock_hardware.notifications)

    # Resolve sensor -> RECOVERY fires and future 15m advance sends NO repeat ERROR
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_1, 21.0)
    await hass.async_block_till_done()
    assert any("✅[SZH] -" in n["title"] for n in mock_hardware.notifications)

    mock_hardware.clear_log()
    t25 = dt_util.utcnow() + timedelta(minutes=15)
    freezer.move_to(t25)
    async_fire_time_changed(hass, t25)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert not any("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications)

    # 2. Manual ignition -> initial WARNING, no repeat at +20m, repeats at +30m, stops on resolve
    mock_hardware.clear_log()
    mock_hardware.set_power(150.0)
    await hass.async_block_till_done()
    assert sum("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications) == 1

    mock_hardware.clear_log()
    t45 = dt_util.utcnow() + timedelta(minutes=20)
    freezer.move_to(t45)
    async_fire_time_changed(hass, t45)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert not any("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications)

    t55 = dt_util.utcnow() + timedelta(minutes=10)
    freezer.move_to(t55)
    async_fire_time_changed(hass, t55)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert sum("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications) == 1
    assert any("promemoria sicurezza" in n["message"] for n in mock_hardware.notifications)

    # Disabling notify_repeat_enabled stops further repeats even if still active
    coordinator.notify_repeat_enabled = False
    mock_hardware.clear_log()
    t90 = dt_util.utcnow() + timedelta(minutes=35)
    freezer.move_to(t90)
    async_fire_time_changed(hass, t90)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert not any("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications)

    mock_hardware.set_power(0.0)
    await hass.async_block_till_done()
