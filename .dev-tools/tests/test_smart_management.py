"""Tests for 1-hour Gestione Anticipata (Lookahead Management) in Gear Menu Section 1."""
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
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.smart_zone_heating.const import (
    CONF_COLD_TOLERANCE,
    CONF_COOLDOWN_ENABLED,
    CONF_HOT_TOLERANCE,
    CONF_LOOKAHEAD_ENABLED,
    CONF_NOTIFY_LEVEL,
    CONF_NOTIFY_SERVICE,
    CONF_PRESETS,
    CONF_SYSTEM_NAME,
    CONF_TEMP_AWAY,
    DOMAIN,
    NOTIFY_LEVEL_INFO,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
)
from custom_components.smart_zone_heating.models import (
    resolve_lookahead_next_hour,
    should_skip_by_lookahead,
    should_start_heating,
)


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


async def test_lookahead_skips_cold_drop_with_info_alert_no_spam(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify 1h (2-cell) Lookahead skips 16.4 > (16.0 - 0.5) with one INFO alert and fires at 15.4."""
    freezer.move_to(_monday_dt(13, 15))
    # IEEE-754 boundary check on should_start_heating
    assert should_start_heating(16.4, 17.0, 0.5, 0.5) is True
    assert should_start_heating(16.4, 16.0, 0.5, 0.5) is False
    assert should_start_heating(15.5, 16.0, 0.5, 0.5) is True
    assert should_start_heating(20.1, 20.3, 0.2, 0.2) is True

    data = build_default_entry_data(
        **{
            CONF_COLD_TOLERANCE: 0.5,
            CONF_HOT_TOLERANCE: 0.5,
            CONF_COOLDOWN_ENABLED: False,
            CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
            CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_INFO,
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Comfort", "temp": 17.0},
                {"preset_id": "preset_2", "name": "Notte", "temp": 16.0},
            ],
        }
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Anticipato",
        data=data,
        entry_id="test_lookahead_skip",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    assert coordinator.lookahead_enabled is True

    # Weekly schedule for Floor 2 on Monday:
    # 13:00..14:00 (idx 26..27) = preset_1 (17.0°C)
    # 14:00+      (idx 28..47) = preset_2 (16.0°C) -> 45 min ahead from 13:15 (+2 cells)!
    week_z2 = {day: ["preset_1"] * 48 for day in WEEKDAYS}
    for idx in range(28, 48):
        week_z2["mon"][idx] = "preset_2"
    await coordinator.async_set_zone_weekly_schedule(ZONE_2_ID, week_z2)

    # Pure helper inspection at 13:15 sees preset_2 (16.0°C) in +2 cells (45 min ahead)
    z2.current_temp = 16.4
    future = resolve_lookahead_next_hour(
        z2,
        dt_util.now(),
        coordinator.preset_temps,
        coordinator.temp_away,
    )
    assert future == (False, 16.0)
    assert should_skip_by_lookahead(z2, future, 0.5, 0.5) == (True, 16.0, False)

    # 1. Floor 1 warm (OFF), Floor 2 drops to 16.4°C -> skipped + ONE INFO notification
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_1, 22.0)
    mock_hardware.set_temp(TEMP_ZONE_2, 16.4)
    await hass.async_block_till_done()

    assert z1.requesting_heat is False
    assert z2.requesting_heat is False
    assert z2.lookahead_inhibited is True
    assert z2.lookahead_skip_reason == "prossima ora target 16"
    assert hass.states.get(HEATER_SWITCH).state == STATE_OFF
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF

    skip_notifs = [
        n
        for n in mock_hardware.notifications
        if "accensione skippata" in n["title"] or "accensione skippata" in n["message"]
    ]
    assert len(skip_notifs) == 1
    assert "16" in skip_notifs[0]["message"]
    assert "16.4" in skip_notifs[0]["message"]

    # 2. Re-evaluating while still skipped must NOT emit duplicate notifications
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    skip_notifs_after = [
        n
        for n in mock_hardware.notifications
        if "accensione skippata" in n["title"] or "accensione skippata" in n["message"]
    ]
    assert len(skip_notifs_after) == 1

    # 3. Dropping to 15.4°C (<= 16.0 - 0.5 = 15.5) starts heating normally
    mock_hardware.set_temp(TEMP_ZONE_2, 15.4)
    await hass.async_block_till_done()
    assert z2.lookahead_inhibited is False
    assert z2.requesting_heat is True
    assert hass.states.get(VALVE_ZONE_2).state == STATE_ON
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON

    # 4. Also verify Off within 60 min (+2 cells) skips & manual PRESET_NONE overrides
    mock_hardware.set_temp(TEMP_ZONE_2, 18.0)
    await hass.async_block_till_done()
    assert z2.requesting_heat is False

    week_z2_off = {day: list(week_z2[day]) for day in WEEKDAYS}
    for idx in range(28, 48):
        week_z2_off["mon"][idx] = WEEKLY_PRESET_OFF
    await coordinator.async_set_zone_weekly_schedule(ZONE_2_ID, week_z2_off)
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_2, 16.4)
    await hass.async_block_till_done()
    assert z2.lookahead_inhibited is True
    assert z2.lookahead_skip_reason == "prossima ora Spento"
    assert z2.requesting_heat is False
    assert any("Spento" in n["message"] for n in mock_hardware.notifications)

    ent_reg = er.async_get(hass)
    clim2 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_2_ID}_climate"
    )
    assert clim2 is not None
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim2, ATTR_TEMPERATURE: 18.0},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert z2.lookahead_inhibited is False
    assert z2.requesting_heat is True

    # 5. Also check default weekly schedule (45 min before 22:00 preset_2 = 16.0°C)
    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, None)
    z1.requesting_heat = False
    mock_hardware.set_temp(TEMP_ZONE_1, 18.0)
    dt_2115 = _monday_dt(21, 15)
    freezer.move_to(dt_2115)
    async_fire_time_changed(hass, dt_2115)
    await coordinator.async_evaluate()

    # Keep Floor 2 OFF at 19.0 so stove is idle
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim2, ATTR_TEMPERATURE: 10.0},
        blocking=True,
    )
    mock_hardware.set_temp(TEMP_ZONE_1, 16.4)
    await hass.async_block_till_done()
    assert z1.lookahead_inhibited is True
    assert z1.requesting_heat is False


async def test_lookahead_ignored_when_stove_already_on_for_another_floor(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify Gestione Anticipata is skipped when another floor already keeps the generator ON."""
    freezer.move_to(_monday_dt(13, 15))
    data = build_default_entry_data(
        **{
            CONF_COLD_TOLERANCE: 0.5,
            CONF_HOT_TOLERANCE: 0.5,
            CONF_COOLDOWN_ENABLED: False,
            CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
            CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_INFO,
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Comfort", "temp": 17.0},
                {"preset_id": "preset_2", "name": "Notte", "temp": 16.0},
            ],
        }
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Stufa Accesa",
        data=data,
        entry_id="test_lookahead_stove_on",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]

    # Floor 1 drops to 16.0°C at 14:00 (+2 cells); Floor 2 stays at 17.0°C all day
    week_z1 = {day: ["preset_1"] * 48 for day in WEEKDAYS}
    for idx in range(28, 48):
        week_z1["mon"][idx] = "preset_2"
    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, week_z1)
    await coordinator.async_set_zone_weekly_schedule(
        ZONE_2_ID, {day: ["preset_1"] * 48 for day in WEEKDAYS}
    )

    # First check order-independence: Zone 1 (iterated FIRST!) is at 16.4 while Zone 2 heats cleanly at 16.0
    mock_hardware.clear_log()
    mock_hardware.set_temp(TEMP_ZONE_2, 16.0)
    mock_hardware.set_temp(TEMP_ZONE_1, 16.4)
    await hass.async_block_till_done()

    assert z2.requesting_heat is True
    assert z1.requesting_heat is True
    assert z1.lookahead_inhibited is False
    assert hass.states.get(VALVE_ZONE_1).state == STATE_ON
    assert not any("accensione skippata" in n["message"] for n in mock_hardware.notifications)

    # When Floor 2 reaches target + hot_tol (17.5°C) and shuts off, Zone 1 keeps running cleanly!
    mock_hardware.set_temp(TEMP_ZONE_2, 17.6)
    await hass.async_block_till_done()
    assert z2.requesting_heat is False
    assert z1.requesting_heat is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON


async def test_lookahead_preserves_window_rules_unchanged(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify open window inhibits idle floor immediately without spurious lookahead alerts."""
    freezer.move_to(_monday_dt(13, 15))
    data = build_default_entry_data(
        **{
            CONF_COLD_TOLERANCE: 0.5,
            CONF_HOT_TOLERANCE: 0.5,
            CONF_COOLDOWN_ENABLED: False,
            CONF_NOTIFY_SERVICE: "notify.mobile_app_test",
            CONF_NOTIFY_LEVEL: NOTIFY_LEVEL_INFO,
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Comfort", "temp": 17.0},
                {"preset_id": "preset_2", "name": "Notte", "temp": 16.0},
            ],
        }
    )
    data["zones"][1]["window_enabled"] = True
    data["zones"][1]["window_sensors"] = [WINDOW_P2_1]

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Finestre",
        data=data,
        entry_id="test_lookahead_win",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z2 = coordinator.zones[ZONE_2_ID]
    week_z2 = {day: ["preset_1"] * 48 for day in WEEKDAYS}
    for idx in range(28, 48):
        week_z2["mon"][idx] = "preset_2"
    await coordinator.async_set_zone_weekly_schedule(ZONE_2_ID, week_z2)

    mock_hardware.clear_log()
    mock_hardware.set_window(WINDOW_P2_1, True)
    mock_hardware.set_temp(TEMP_ZONE_1, 22.0)
    mock_hardware.set_temp(TEMP_ZONE_2, 16.4)
    await hass.async_block_till_done()

    assert z2.window_inhibited is True
    assert z2.hvac_mode_enabled is False
    assert z2.lookahead_inhibited is False
    assert hass.states.get(VALVE_ZONE_2).state == STATE_OFF
    assert not any("accensione skippata" in n["message"] for n in mock_hardware.notifications)


async def test_lookahead_options_flow_section_1_toggle(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify toggling Gestione Anticipata OFF via Gear Menu Section 1 disables next-hour skip."""
    freezer.move_to(_monday_dt(13, 15))
    data = build_default_entry_data(
        **{
            CONF_COLD_TOLERANCE: 0.5,
            CONF_HOT_TOLERANCE: 0.5,
            CONF_COOLDOWN_ENABLED: False,
            CONF_PRESETS: [
                {"preset_id": "preset_1", "name": "Comfort", "temp": 17.0},
                {"preset_id": "preset_2", "name": "Notte", "temp": 16.0},
            ],
        }
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Toggle",
        data=data,
        entry_id="test_lookahead_toggle",
        version=3,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z2 = coordinator.zones[ZONE_2_ID]
    assert coordinator.lookahead_enabled is True
    week_z2 = {day: ["preset_1"] * 48 for day in WEEKDAYS}
    for idx in range(28, 48):
        week_z2["mon"][idx] = "preset_2"
    await coordinator.async_set_zone_weekly_schedule(ZONE_2_ID, week_z2)

    # First confirm Lookahead inhibits Zone 2 at 16.4°C while enabled
    mock_hardware.set_temp(TEMP_ZONE_1, 22.0)
    mock_hardware.set_temp(TEMP_ZONE_2, 16.4)
    await hass.async_block_till_done()
    assert z2.lookahead_inhibited is True
    assert z2.requesting_heat is False

    # Open Gear Menu Section 1 (general_settings -> system_settings) and disable Lookahead Management
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.MENU
    assert len(result["menu_options"]) == 5

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    assert result["type"] == FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "system_settings"}
    )
    assert result["step_id"] == "system_settings"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SYSTEM_NAME: "Riscaldamento Toggle",
            CONF_TEMP_AWAY: 16.0,
            CONF_COLD_TOLERANCE: 0.5,
            CONF_HOT_TOLERANCE: 0.5,
            CONF_LOOKAHEAD_ENABLED: False,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.lookahead_enabled is False

    z2 = coordinator.zones[ZONE_2_ID]
    mock_hardware.set_temp(TEMP_ZONE_1, 22.0)
    mock_hardware.set_temp(TEMP_ZONE_2, 16.4)
    await hass.async_block_till_done()
    assert z2.lookahead_inhibited is False
    assert z2.requesting_heat is True
    assert hass.states.get(HEATER_SWITCH).state == STATE_ON
