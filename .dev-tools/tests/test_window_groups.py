"""Tests for per-floor dynamic window sensor groups and immediate/timed HVAC inhibition."""
from __future__ import annotations

from datetime import timedelta

from conftest import (
    HEATER_SWITCH,
    TEMP_ZONE_1,
    TEMP_ZONE_2,
    VALVE_ZONE_1,
    WINDOW_P1_1,
    WINDOW_P1_2,
    WINDOW_P2_1,
    ZONE_1_ID,
    ZONE_2_ID,
    MockHardwareTracker,
    build_default_entry_data,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    SERVICE_SET_HVAC_MODE,
    HVACMode,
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
    CONF_COOLDOWN_ENABLED,
    CONF_NOTIFY_LEVEL,
    CONF_NOTIFY_SERVICE,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_SENSORS,
    CONF_ZONES,
    DOMAIN,
    NOTIFY_LEVEL_INFO,
)


def _entry_data_with_windows(delay_minutes: int = 30) -> dict:
    """Build test configuration with window groups enabled on both floors."""
    data = build_default_entry_data(
        **{
            CONF_COOLDOWN_ENABLED: False,
            CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
            CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_INFO,
        }
    )
    data[CONF_ZONES][0][CONF_WINDOW_ENABLED] = True
    data[CONF_ZONES][0][CONF_WINDOW_SENSORS] = [WINDOW_P1_1, WINDOW_P1_2]
    data[CONF_ZONES][0][CONF_WINDOW_DELAY_MINUTES] = delay_minutes

    data[CONF_ZONES][1][CONF_WINDOW_ENABLED] = True
    data[CONF_ZONES][1][CONF_WINDOW_SENSORS] = [WINDOW_P2_1]
    data[CONF_ZONES][1][CONF_WINDOW_DELAY_MINUTES] = delay_minutes
    return data


async def test_window_open_while_zone_idle_inhibits_thermostat_immediately(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """When a zone is NOT heating, opening a window immediately switches its thermostat OFF and blocks heating."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=_entry_data_with_windows(),
        entry_id="test_window_idle",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z1.target_temp = 20.5
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    # Zone 1 is warm (21.0°C) -> HEAT mode but IDLE
    assert z1.hvac_mode_enabled is True
    assert z1.requesting_heat is False
    ent_reg = er.async_get(hass)
    clim1 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    win1_bs = ent_reg.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_window_group"
    )
    assert hass.states.get(win1_bs).state == STATE_OFF

    # Open window on Floor 1 while idle -> WARNING notification + thermostat switches OFF immediately
    mock_hardware.clear_log()
    mock_hardware.set_window(WINDOW_P1_1, True)
    await hass.async_block_till_done()

    assert hass.states.get(win1_bs).state == STATE_ON
    assert z1.hvac_mode_enabled is False
    assert z1.window_inhibited is True
    assert z1.window_paused_hvac is True
    assert coordinator.system_state == "Inattivo (Finestra: Piano 1)"
    assert hass.states.get(clim1).state == HVACMode.OFF
    assert any("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications)
    win_warn = next(n for n in mock_hardware.notifications if "⚠️[SZH] -" in n["title"])
    assert win_warn["data"]["channel"] == "SZH Warning"
    assert win_warn["data"]["importance"] == "default"
    assert win_warn["data"]["tag"] == f"szh-window-{ZONE_1_ID}"

    # Even if room temperature drops to 17.5°C, heating MUST NOT start while window is open
    mock_hardware.set_temp(TEMP_ZONE_1, 17.5)
    await hass.async_block_till_done()
    assert z1.requesting_heat is False
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF

    # Trying to force HEAT manually while window is open keeps it paused OFF
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: clim1, ATTR_HVAC_MODE: HVACMode.HEAT},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is False
    assert z1.window_paused_hvac is True

    # Close the window -> thermostat automatically restores to HEAT and starts heating!
    mock_hardware.clear_log()
    mock_hardware.set_window(WINDOW_P1_1, False)
    await hass.async_block_till_done()

    assert hass.states.get(win1_bs).state == STATE_OFF
    assert z1.window_inhibited is False
    assert z1.window_paused_hvac is False
    assert z1.hvac_mode_enabled is True
    assert z1.requesting_heat is True
    assert hass.states.get(clim1).state == HVACMode.HEAT
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert any("ℹ️[SZH] -" in n["title"] for n in mock_hardware.notifications)
    win_info = next(n for n in mock_hardware.notifications if "ℹ️[SZH] -" in n["title"])
    assert win_info["data"]["channel"] == "SZH Info"
    assert win_info["data"]["importance"] == "default"
    assert "tag" not in win_info["data"]


async def test_window_open_while_zone_heating_notifies_and_turns_off_after_delay(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """When a zone IS heating, opening a window sends WARNING and shuts down after configured delay (30 min)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=_entry_data_with_windows(delay_minutes=30),
        entry_id="test_window_heating",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    z1.target_temp = 20.5
    z2.target_temp = 20.0

    # Floor 1 actively heats (18.5°C), Floor 2 stays idle (21.5°C)
    mock_hardware.set_temp(TEMP_ZONE_1, 18.5)
    mock_hardware.set_temp(TEMP_ZONE_2, 21.5)
    await hass.async_block_till_done()
    assert z1.requesting_heat is True
    assert z2.requesting_heat is False
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # Open window on Floor 1 AND window on Floor 2 simultaneously:
    # - Floor 2 is idle -> immediately OFF
    # - Floor 1 is heating -> stays ON, sends WARNING, starts 30 min countdown
    mock_hardware.clear_log()
    mock_hardware.set_window(WINDOW_P1_1, True)
    mock_hardware.set_window(WINDOW_P2_1, True)
    await hass.async_block_till_done()

    assert z2.hvac_mode_enabled is False
    assert z2.window_paused_hvac is True
    assert z1.hvac_mode_enabled is True
    assert z1.requesting_heat is True
    assert z1.window_timer_until is not None
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
    assert any("spegnimento tra 30 min" in n["message"] for n in mock_hardware.notifications)

    # After 29 minutes, Floor 1 is STILL heating
    future_29 = dt_util.utcnow() + timedelta(minutes=29)
    freezer.move_to(future_29)
    async_fire_time_changed(hass, future_29)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # Past 30 minutes -> Floor 1 turns OFF, heater turns OFF, WARNING notification sent
    mock_hardware.clear_log()
    future_31 = dt_util.utcnow() + timedelta(minutes=2)
    freezer.move_to(future_31)
    async_fire_time_changed(hass, future_31)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.hvac_mode_enabled is False
    assert z1.window_inhibited is True
    assert z1.window_paused_hvac is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_1).state == STATE_OFF
    assert any("⚠️[SZH] -" in n["title"] for n in mock_hardware.notifications)
    win_warn = next(n for n in mock_hardware.notifications if "⚠️[SZH] -" in n["title"])
    assert win_warn["data"]["channel"] == "SZH Warning"
    assert win_warn["data"]["importance"] == "default"
    assert win_warn["data"]["tag"] == f"szh-window-{ZONE_1_ID}"
    assert any("spegnimento termostato Piano 1" in n["message"] for n in mock_hardware.notifications)

    # Close Floor 1 window -> Floor 1 resumes HEAT and starts heating again
    mock_hardware.set_window(WINDOW_P1_1, False)
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is True
    assert z1.requesting_heat is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON


async def test_multi_window_group_and_early_close_cancels_timer(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Closing 1 of 2 open windows keeps group open; closing all windows cancels countdown."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=_entry_data_with_windows(delay_minutes=30),
        entry_id="test_window_multi",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z1.target_temp = 20.5

    mock_hardware.set_temp(TEMP_ZONE_1, 18.5)
    await hass.async_block_till_done()
    assert z1.requesting_heat is True

    # Open both windows on Floor 1
    mock_hardware.set_window(WINDOW_P1_1, True)
    mock_hardware.set_window(WINDOW_P1_2, True)
    await hass.async_block_till_done()
    assert z1.window_timer_until is not None

    # Close only Window 1 after 10 min -> Window 2 still open, timer must stay active
    t10 = dt_util.utcnow() + timedelta(minutes=10)
    freezer.move_to(t10)
    mock_hardware.set_window(WINDOW_P1_1, False)
    await hass.async_block_till_done()
    assert z1.any_window_open is True
    assert z1.window_timer_until is not None

    # Close Window 2 at 20 min (before 30 min expiry) -> timer cancels, heating continues
    t20 = dt_util.utcnow() + timedelta(minutes=10)
    freezer.move_to(t20)
    mock_hardware.clear_log()
    mock_hardware.set_window(WINDOW_P1_2, False)
    await hass.async_block_till_done()
    assert z1.any_window_open is False
    assert z1.window_timer_until is None
    assert z1.hvac_mode_enabled is True
    assert any("annullato spegnimento programmato" in n["message"] for n in mock_hardware.notifications)

    # Advance past original 30 min mark -> stays heating uninterrupted!
    t40 = dt_util.utcnow() + timedelta(minutes=20)
    freezer.move_to(t40)
    async_fire_time_changed(hass, t40)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON


async def test_manual_hvac_off_while_window_open_does_not_auto_resume(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """If user explicitly turns thermostat OFF while paused by a window, closing the window leaves it OFF."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Test",
        data=_entry_data_with_windows(),
        entry_id="test_window_manual_off",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z1.target_temp = 20.5

    mock_hardware.set_window(WINDOW_P1_1, True)
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is False
    assert z1.window_paused_hvac is True

    ent_reg = er.async_get(hass)
    clim1 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: clim1, ATTR_HVAC_MODE: HVACMode.OFF},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert z1.window_paused_hvac is False

    mock_hardware.set_window(WINDOW_P1_1, False)
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is False
