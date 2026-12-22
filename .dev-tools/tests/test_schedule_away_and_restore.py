"""Tests for global dynamic presets (1..10), temporary override, Away, INFO notifications, and RestoreEntity."""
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
    CONF_MANUAL_OVERRIDE_MINUTES,
    CONF_NOTIFY_ERROR_REPEAT_MINUTES,
    CONF_NOTIFY_LEVEL,
    CONF_NOTIFY_REPEAT_ENABLED,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_WARNING_REPEAT_MINUTES,
    CONF_PRESETS,
    CONF_WEEKLY_SCHEDULE,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONES,
    DOMAIN,
    NOTIFY_LEVEL_DEBUG,
    NOTIFY_LEVEL_ERROR,
    NOTIFY_LEVEL_INFO,
    NOTIFY_LEVEL_WARNING,
    PRESET_AWAY,
    WEEKDAYS,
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
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator_before = entry.runtime_data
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

    coordinator_after = entry.runtime_data
    assert coordinator_after is coordinator_before
    assert coordinator_after.global_away_mode is True
    assert coordinator_after.schedule_enabled is False


async def test_fixed_presets_and_temporary_target_temp_override(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify manual temperature adjustment switches preset to 'none' without altering global presets."""
    data = build_default_entry_data(
        **{
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Mattina", "temp": 20.5},
                {"preset_id": "preset_2", "name": "Pranzo", "temp": 19.0},
                {"preset_id": "preset_3", "name": "Sera", "temp": 21.0},
                {"preset_id": "preset_4", "name": "Notte", "temp": 18.0},
            ]
        }
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_climate_fixed_presets",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    ent_reg = er.async_get(hass)
    clim_eid = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    assert clim_eid is not None

    zone = coordinator.zones[ZONE_1_ID]

    # 1. Select global preset "Mattina" (preset_1) -> target_temp becomes 20.5°C
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_PRESET_MODE: "Mattina"},
        blocking=True,
    )
    assert zone.preset_mode == "preset_1"
    assert zone.target_temp == 20.5
    assert hass.states.get(clim_eid).attributes[ATTR_PRESET_MODE] == "Mattina"

    # 2. Manually adjust temperature to 22.5°C -> preset switches to PRESET_NONE ('none')
    # Global preset preset_1 MUST remain untouched at 20.5°C!
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_TEMPERATURE: 22.5},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert zone.preset_mode == PRESET_NONE
    assert zone.target_temp == 22.5
    assert coordinator.get_preset_temp("preset_1") == 20.5
    assert hass.states.get(clim_eid).attributes[ATTR_PRESET_MODE] == PRESET_NONE

    # 3. Switching back to "Mattina" restores fixed 20.5°C
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_PRESET_MODE,
        {ATTR_ENTITY_ID: clim_eid, ATTR_PRESET_MODE: "Mattina"},
        blocking=True,
    )
    assert zone.preset_mode == "preset_1"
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


async def test_global_presets_schedule_and_temp_override_reset(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test shared global presets across independent zone calendars and temporary override reset."""
    freezer.move_to(_local_dt(8, 0))
    day_z1 = [
        "preset_4" if i < 14 or i >= 44 else ("preset_3" if i >= 36 else "preset_1")
        for i in range(48)
    ]
    day_z2 = [
        "preset_4" if i < 14 or i >= 44 else ("preset_2" if 26 <= i < 36 else "preset_1")
        for i in range(48)
    ]
    data = build_default_entry_data(
        **{
            CONF_MANUAL_OVERRIDE_MINUTES: 0,
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Mattina", "temp": 20.5},
                {"preset_id": "preset_2", "name": "Eco", "temp": 19.0},
                {"preset_id": "preset_3", "name": "Sera", "temp": 21.0},
                {"preset_id": "preset_4", "name": "Notte", "temp": 18.0},
            ],
        }
    )
    data[CONF_ZONES][0][CONF_WEEKLY_SCHEDULE] = {d: list(day_z1) for d in WEEKDAYS}
    data[CONF_ZONES][1][CONF_WEEKLY_SCHEDULE] = {d: list(day_z2) for d in WEEKDAYS}
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_global_presets_sched",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    assert z1.preset_mode == "preset_1"
    assert z1.target_temp == 20.5

    # Verify all configured global presets are exposed in thermostat preset_modes
    ent_reg = er.async_get(hass)
    clim1 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    assert hass.states.get(clim1).attributes["preset_modes"] == [
        PRESET_NONE,
        "Mattina",
        "Eco",
        "Sera",
        "Notte",
        PRESET_AWAY,
    ]

    # Set temporary temperature on Zone 1 while in "Mattina"
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim1, ATTR_TEMPERATURE: 23.0},
        blocking=True,
    )
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 23.0

    # Advance to 14:00 (Zone 1 stays inside contiguous "Mattina" -> temporary override stays; Zone 2 enters "Eco" 19.0°C!)
    dt_1400 = _local_dt(14, 0)
    freezer.move_to(dt_1400)
    async_fire_time_changed(hass, dt_1400)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 23.0
    assert z2.preset_mode == "preset_2"
    assert z2.target_temp == 19.0

    # Advance to 18:30 (Zone 1 transitions to "Sera" 21.0°C resetting override; Zone 2 returns to "Mattina" 20.5°C)
    dt_1830 = _local_dt(18, 30)
    freezer.move_to(dt_1830)
    async_fire_time_changed(hass, dt_1830)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == "preset_3"
    assert z1.target_temp == 21.0
    assert hass.states.get(clim1).attributes[ATTR_PRESET_MODE] == "Sera"
    assert z2.preset_mode == "preset_1"
    assert z2.target_temp == 20.5

    # Advance to 22:30 (Both zones enter "Notte" 18.0°C)
    dt_2230 = _local_dt(22, 30)
    freezer.move_to(dt_2230)
    async_fire_time_changed(hass, dt_2230)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == "preset_4"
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
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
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
                "climate.riscaldamento_test_szh_thermostat_piano_1",
                HVACMode.HEAT,
                {
                    ATTR_PRESET_MODE: PRESET_NONE,
                    ATTR_TEMPERATURE: 22.5,
                },
            ),
            State(
                "climate.riscaldamento_test_szh_thermostat_piano_2",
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
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]

    assert z1.hvac_mode_enabled is True
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 22.5
    assert coordinator.get_preset_temp("preset_1") == 20.5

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
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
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

    # Finish cooldown so stove is idle (grace 20s -> arms 30m countdown -> advance 31m)
    future_cool = dt_util.utcnow() + timedelta(seconds=20)
    freezer.move_to(future_cool)
    async_fire_time_changed(hass, future_cool)
    mock_hardware.set_power(0.0)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    future_cool_end = dt_util.utcnow() + timedelta(minutes=31)
    freezer.move_to(future_cool_end)
    async_fire_time_changed(hass, future_cool_end)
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
    future_cool2_end = dt_util.utcnow() + timedelta(minutes=31)
    freezer.move_to(future_cool2_end)
    async_fire_time_changed(hass, future_cool2_end)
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
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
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
    first_err = next(n for n in mock_hardware.notifications if "🚨[SZH] -" in n["title"])
    assert first_err["data"]["channel"] == "SZH Error"
    assert first_err["data"]["importance"] == "high"
    assert first_err["data"]["priority"] == "high"
    assert first_err["data"]["ttl"] == 0
    assert first_err["data"]["push"] == {"interruption-level": "time-sensitive"}
    assert first_err["data"]["tag"] == "szh-error"
    assert first_err["data"]["group"] == "smart-zone-heating"

    # Advance 9 minutes -> not yet 10 min, no repeat!
    mock_hardware.clear_log()
    t9 = dt_util.utcnow() + timedelta(minutes=9)
    freezer.move_to(t9)
    async_fire_time_changed(hass, t9)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert not any("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications)

    # Advance 1 more minute (10 min elapsed) -> repeat ERROR fires with Info delivery settings!
    t10 = dt_util.utcnow() + timedelta(minutes=1)
    freezer.move_to(t10)
    async_fire_time_changed(hass, t10)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert sum("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications) == 1
    assert any("promemoria dispositivo ancora indisponibile" in n["message"] for n in mock_hardware.notifications)
    repeat_err = next(n for n in mock_hardware.notifications if "🚨[SZH] -" in n["title"])
    assert repeat_err["data"]["channel"] == "SZH Info"
    assert repeat_err["data"]["importance"] == "default"
    assert "priority" not in repeat_err["data"]
    assert "ttl" not in repeat_err["data"]
    assert repeat_err["data"]["push"] == {"interruption-level": "active"}
    assert repeat_err["data"]["tag"] == "szh-error-reminder"

    # Resolve sensor -> RECOVERY fires (Info channel settings) and future 15m advance sends NO repeat ERROR
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_1, 21.0)
    await hass.async_block_till_done()
    assert any("✅[SZH] -" in n["title"] for n in mock_hardware.notifications)
    rec = next(n for n in mock_hardware.notifications if "✅[SZH] -" in n["title"])
    assert rec["data"]["channel"] == "SZH Info"
    assert rec["data"]["importance"] == "default"
    assert rec["data"]["push"] == {"interruption-level": "active"}
    assert rec["data"]["tag"] == "szh-recovery"

    mock_hardware.clear_log()
    t25 = dt_util.utcnow() + timedelta(minutes=15)
    freezer.move_to(t25)
    async_fire_time_changed(hass, t25)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert not any("🚨[SZH] -" in n["title"] for n in mock_hardware.notifications)

    # 2. Manual ignition -> initial WARNING (default delivery), repeats at +30m, stops on resolve
    mock_hardware.clear_log()
    mock_hardware.set_power(150.0)
    await hass.async_block_till_done()
    assert sum("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications) == 1
    warn_first = next(n for n in mock_hardware.notifications if "⚠️[SZH] -" in n["title"])
    assert warn_first["data"]["channel"] == "SZH Warning"
    assert warn_first["data"]["importance"] == "default"
    assert "priority" not in warn_first["data"]
    assert "ttl" not in warn_first["data"]
    assert warn_first["data"]["push"] == {"interruption-level": "active"}
    assert warn_first["data"]["tag"] == "szh-manual-safety"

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
    warn_rep = next(n for n in mock_hardware.notifications if "⚠️[SZH] -" in n["title"])
    assert warn_rep["data"]["channel"] == "SZH Warning"
    assert warn_rep["data"]["importance"] == "default"
    assert warn_rep["data"]["tag"] == "szh-manual-safety"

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


async def test_mobile_app_notification_channels_ios_android_and_non_mobile(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify Android, Apple iOS, Info/Debug, and non-mobile notification payloads."""
    ios_entry = MockConfigEntry(
        domain="mobile_app",
        title="iPhone Marco",
        data={
            "device_name": "iPhone Marco",
            "manufacturer": "Apple",
            "os_name": "iOS",
        },
        entry_id="mobile_ios_1",
    )
    android_entry = MockConfigEntry(
        domain="mobile_app",
        title="Pixel 8",
        data={
            "device_name": "Pixel 8",
            "manufacturer": "Google",
            "os_name": "Android",
        },
        entry_id="mobile_android_1",
    )
    ios_entry.add_to_hass(hass)
    android_entry.add_to_hass(hass)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=build_default_entry_data(
            **{
                CONF_NOTIFY_SERVICE: "notify.mobile_app_pixel_8",
                CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_DEBUG,
            }
        ),
        entry_id="test_mobile_channels",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data

    # 1. Android device: Info -> default channel; Debug -> silent ('min'); Error -> high + ttl:0, no iOS 'push'
    mock_hardware.clear_log()
    await coordinator.async_record_action(
        entity_id=HEATER_SWITCH,
        action_desc="-> on, avvio test",
        level=NOTIFY_LEVEL_INFO,
    )
    await coordinator.async_record_action(
        entity_id=VALVE_ZONE_1,
        action_desc="ripristino stato -> off, controllo esclusivo",
        level=NOTIFY_LEVEL_DEBUG,
    )
    await coordinator.async_record_action(
        entity_id=TEMP_ZONE_1,
        action_desc="-> on, errore test sensore",
        level=NOTIFY_LEVEL_ERROR,
        tag="szh-error",
    )
    info_n, debug_n, err_n = mock_hardware.notifications
    assert info_n["data"]["channel"] == "SZH Info"
    assert info_n["data"]["importance"] == "default"
    assert "push" not in info_n["data"]

    assert debug_n["data"]["channel"] == "SZH Debug"
    assert debug_n["data"]["importance"] == "min"
    assert "push" not in debug_n["data"]

    assert err_n["data"]["channel"] == "SZH Error"
    assert err_n["data"]["importance"] == "high"
    assert err_n["data"]["priority"] == "high"
    assert err_n["data"]["ttl"] == 0
    assert "push" not in err_n["data"]

    # 2. iOS Apple device: pushes interruption-level (time-sensitive / active / passive), no Android keys
    coordinator.notify_service = "notify.mobile_app_iphone_marco"
    mock_hardware.clear_log()
    await coordinator.async_record_action(
        entity_id=TEMP_ZONE_1,
        action_desc="-> on, errore test ios",
        level=NOTIFY_LEVEL_ERROR,
        tag="szh-error",
    )
    await coordinator.async_record_action(
        entity_id=HEATER_SWITCH,
        action_desc="-> on, warning ios",
        level=NOTIFY_LEVEL_WARNING,
        tag="szh-manual-safety",
    )
    await coordinator.async_record_action(
        entity_id=HEATER_SWITCH,
        action_desc="-> on, info ios",
        level=NOTIFY_LEVEL_INFO,
    )
    await coordinator.async_record_action(
        entity_id=VALVE_ZONE_1,
        action_desc="-> off, debug ios",
        level=NOTIFY_LEVEL_DEBUG,
    )
    ios_err, ios_warn, ios_info, ios_dbg = mock_hardware.notifications
    assert ios_err["data"]["push"] == {"interruption-level": "time-sensitive"}
    assert "channel" not in ios_err["data"]
    assert ios_warn["data"]["push"] == {"interruption-level": "active"}
    assert ios_warn["data"]["tag"] == "szh-manual-safety"
    assert ios_info["data"]["push"] == {"interruption-level": "active"}
    assert ios_dbg["data"]["push"] == {"interruption-level": "passive"}
    assert "channel" not in ios_dbg["data"]

    # 3. persistent_notification and generic non-mobile notify.* receive NO Companion App 'data'
    coordinator.notify_service = "notify.persistent_notification"
    mock_hardware.clear_log()
    await coordinator.async_record_action(
        entity_id=HEATER_SWITCH,
        action_desc="-> on, test persistent",
        level=NOTIFY_LEVEL_INFO,
    )
    assert mock_hardware.notifications[0]["service"] == "persistent_notification.create"
    assert mock_hardware.notifications[0]["has_data"] is False

    coordinator.notify_service = "notify.telegram_home"
    mock_hardware.clear_log()
    await coordinator.async_record_action(
        entity_id=HEATER_SWITCH,
        action_desc="-> on, test telegram",
        level=NOTIFY_LEVEL_WARNING,
    )
    assert mock_hardware.notifications[0]["service"] == "notify.telegram_home"
    assert mock_hardware.notifications[0]["has_data"] is False


async def test_timed_manual_override_persists_across_schedule_changes_and_expires(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify default 180-min manual setpoint holds across schedule changes, updates diagnostic counter, and expires."""
    freezer.move_to(_local_dt(17, 0))
    day_pattern = [
        "preset_2" if i >= 36 else "preset_1"  # switches from Comfort (20.5) to Eco (19.0) at 18:00
        for i in range(48)
    ]
    data = build_default_entry_data(
        **{
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Comfort", "temp": 20.5},
                {"preset_id": "preset_2", "name": "Eco", "temp": 19.0},
            ]
        }
    )
    data[CONF_ZONES][0][CONF_WEEKLY_SCHEDULE] = {d: list(day_pattern) for d in WEEKDAYS}
    data[CONF_ZONES][1][CONF_WEEKLY_SCHEDULE] = {d: list(day_pattern) for d in WEEKDAYS}

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_timed_manual_override",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.manual_override_minutes == 180
    ent_reg = er.async_get(hass)
    clim1 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    counter1 = ent_reg.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_override_remaining"
    )
    assert clim1 is not None
    assert counter1 is not None
    assert int(hass.states.get(counter1).state) == 0

    # 1. At 17:00 user sets manual setpoint 22.0°C -> counter reads 180 min
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim1, ATTR_TEMPERATURE: 22.0},
        blocking=True,
    )
    await hass.async_block_till_done()

    z1 = coordinator.zones[ZONE_1_ID]
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 22.0
    assert int(hass.states.get(counter1).state) == 180
    assert hass.states.get(clim1).attributes["manual_override_remaining_minutes"] == 180

    # 2. At 18:15 (75 min later) schedule transitions Comfort -> Eco (19.0°C)
    # Timed override ("3 ore sempre") MUST stay active on Zone 1 while Zone 2 moves to Eco!
    dt_1815 = _local_dt(18, 15)
    freezer.move_to(dt_1815)
    async_fire_time_changed(hass, dt_1815)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 22.0
    assert z1.manual_override_remaining_minutes == 105
    assert int(hass.states.get(counter1).state) == 105
    assert coordinator.zones[ZONE_2_ID].preset_mode == "preset_2"
    assert coordinator.zones[ZONE_2_ID].target_temp == 19.0

    # 3. At 20:01 (181 min elapsed) -> override expires and restores active scheduled slot (Eco 19.0°C)
    dt_2001 = _local_dt(20, 1)
    freezer.move_to(dt_2001)
    async_fire_time_changed(hass, dt_2001)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == "preset_2"
    assert z1.target_temp == 19.0
    assert z1.manual_override_remaining_minutes == 0
    assert int(hass.states.get(counter1).state) == 0
    assert hass.states.get(clim1).attributes[ATTR_PRESET_MODE] == "Eco"


async def test_timed_manual_override_restore_across_restart(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify remaining manual override timestamp survives restart and expires cleanly on time."""
    freezer.move_to(_local_dt(19, 0))
    until_iso = (dt_util.utcnow() + timedelta(minutes=90)).isoformat()
    mock_restore_cache(
        hass,
        [
            State(
                "climate.riscaldamento_test_szh_thermostat_piano_1",
                HVACMode.HEAT,
                {
                    ATTR_PRESET_MODE: PRESET_NONE,
                    ATTR_TEMPERATURE: 21.5,
                    "manual_override_until": until_iso,
                    "manual_override_restore_preset": "Comfort",
                },
            )
        ],
    )
    data = build_default_entry_data()
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=data,
        entry_id="test_ovr_restart",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 21.5
    assert z1.manual_override_remaining_minutes == 90

    # Advance past restored deadline -> returns automatically to active schedule preset
    expired = dt_util.utcnow() + timedelta(minutes=91)
    freezer.move_to(expired)
    async_fire_time_changed(hass, expired)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode != PRESET_NONE
    assert z1.manual_override_remaining_minutes == 0
