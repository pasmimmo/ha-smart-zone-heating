"""Tests for 7x48 per-zone weekly schedule model, transitions, and WebSocket API."""
from __future__ import annotations

from datetime import datetime

from conftest import (
    ZONE_1_ID,
    ZONE_2_ID,
    MockHardwareTracker,
    build_default_entry_data,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ATTR_TEMPERATURE,
    PRESET_NONE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.components.climate import (
    DOMAIN as CLIMATE_DOMAIN,
)
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.smart_zone_heating.const import (
    CONF_WEEKLY_SCHEDULE,
    CONF_ZONES,
    DOMAIN,
    PRESET_AWAY,
    SLOT_1,
    SLOT_3,
    SLOT_4,
    WEEKDAYS,
    WEEKLY_PRESET_OFF,
    WEEKLY_SLOTS_PER_DAY,
)
from custom_components.smart_zone_heating.models import slot_index_for_datetime


def _monday_dt(hour: int, minute: int = 0, day_offset: int = 0) -> datetime:
    """Return a UTC-aware datetime starting from Monday 2026-12-14."""
    local = datetime(
        2026,
        12,
        14 + day_offset,
        hour,
        minute,
        tzinfo=dt_util.get_default_time_zone(),
    )
    return dt_util.as_utc(local)


async def test_weekly_schedule_off_away_transitions_and_override_continuity(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify 30-min weekly grid supports 'off'/'away'/slots per floor and preserves PRESET_NONE inside contiguous blocks."""
    freezer.move_to(_monday_dt(8, 0))
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Settimanale",
        data=build_default_entry_data(),
        entry_id="test_weekly_sched",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    z1 = coordinator.zones[ZONE_1_ID]
    z2 = coordinator.zones[ZONE_2_ID]
    assert z1.weekly_schedule is None

    # Effective weekly matrix is synthesized cleanly from base 4 slots
    effective = coordinator.get_effective_weekly_schedule(z1)
    assert len(effective["mon"]) == WEEKLY_SLOTS_PER_DAY
    assert effective["mon"][0] == SLOT_4  # 00:00 -> slot_4 (22:00)
    assert effective["mon"][14] == SLOT_1  # 07:00 -> slot_1

    # Customize Zone 1 Monday:
    # 08:30 (idx 17..18) = OFF
    # 09:30 (idx 19)     = AWAY
    # 10:00..11:00 (20..21) = SLOT_3
    custom = {day: list(effective[day]) for day in WEEKDAYS}
    custom["mon"][17] = WEEKLY_PRESET_OFF
    custom["mon"][18] = WEEKLY_PRESET_OFF
    custom["mon"][19] = PRESET_AWAY
    custom["mon"][20] = SLOT_3
    custom["mon"][21] = SLOT_3

    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, custom)
    await hass.async_block_till_done()
    assert z1.weekly_schedule is not None
    assert z2.weekly_schedule is None
    assert z1.preset_mode == SLOT_1

    # 08:35 -> enters scheduled OFF block on Zone 1; Zone 2 stays HEAT
    dt_0835 = _monday_dt(8, 35)
    freezer.move_to(dt_0835)
    async_fire_time_changed(hass, dt_0835)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.hvac_mode_enabled is False
    assert z1.schedule_paused_hvac is True
    assert z2.hvac_mode_enabled is True

    # 09:35 -> transitions from scheduled OFF to scheduled AWAY (auto-resumes HEAT at 16.0°C)
    dt_0935 = _monday_dt(9, 35)
    freezer.move_to(dt_0935)
    async_fire_time_changed(hass, dt_0935)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.hvac_mode_enabled is True
    assert z1.schedule_paused_hvac is False
    assert z1.preset_mode == PRESET_AWAY
    assert z1.target_temp == 16.0

    # 10:05 -> transitions OUT of scheduled AWAY into SLOT_3 (21.0°C)
    dt_1005 = _monday_dt(10, 5)
    freezer.move_to(dt_1005)
    async_fire_time_changed(hass, dt_1005)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == SLOT_3
    assert z1.target_temp == 21.0

    # User sets temporary 22.5°C (PRESET_NONE) at 10:15 -> stays intact across 10:35 inside same SLOT_3 block!
    ent_reg = er.async_get(hass)
    clim1 = ent_reg.async_get_entity_id(
        CLIMATE_DOMAIN, DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
    )
    assert clim1 is not None
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: clim1, ATTR_TEMPERATURE: 22.5},
        blocking=True,
    )
    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 22.5

    dt_1035 = _monday_dt(10, 35)
    freezer.move_to(dt_1035)
    async_fire_time_changed(hass, dt_1035)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()

    assert z1.preset_mode == PRESET_NONE
    assert z1.target_temp == 22.5

    # Manual OFF on thermostat clears schedule_paused_hvac so next heating slot does NOT override manual OFF
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: clim1, ATTR_HVAC_MODE: HVACMode.OFF},
        blocking=True,
    )
    assert z1.hvac_mode_enabled is False
    assert z1.schedule_paused_hvac is False

    dt_1105 = _monday_dt(11, 5)
    freezer.move_to(dt_1105)
    async_fire_time_changed(hass, dt_1105)
    await coordinator.async_evaluate()
    await hass.async_block_till_done()
    assert z1.hvac_mode_enabled is False

    # Reset back to 4 base slots clears weekly_schedule
    await coordinator.async_set_zone_weekly_schedule(ZONE_1_ID, None)
    assert z1.weekly_schedule is None


async def test_websocket_weekly_schedule_api(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    hass_ws_client: object,
) -> None:
    """Verify WebSocket get_schedule, set_schedule (single/all zones), and set_schedule_enabled work live."""
    expected_day, expected_idx = slot_index_for_datetime(dt_util.now())
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento WS",
        data=build_default_entry_data(),
        entry_id="test_ws_entry",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator_before = entry.runtime_data
    client = await hass_ws_client(hass)

    await client.send_json({"id": 1, "type": f"{DOMAIN}/get_schedule"})
    resp = await client.receive_json()
    assert resp["success"] is True
    entries = resp["result"]["entries"]
    assert len(entries) == 1
    payload = entries[0]
    assert payload["entry_id"] == entry.entry_id
    assert payload["current_weekday"] == expected_day
    assert payload["current_slot_index"] == expected_idx
    assert payload["master_enabled"] is True
    assert isinstance(payload["heater_on"], bool)
    assert payload["entity_ids"]["master_switch"] is not None
    assert payload["tracked_entity_ids"]
    assert len(payload["zones"]) == 2
    assert payload["zones"][0]["climate_entity_id"] is not None
    assert isinstance(payload["zones"][0]["valve_on"], bool)
    assert payload["zones"][0]["window_timer_minutes_left"] == 0
    assert payload["zones"][0]["has_custom_weekly"] is False

    # Paint a custom week on the CURRENT day/slot and apply to all zones
    new_week = payload["zones"][0]["weekly_schedule"]
    new_week[expected_day][expected_idx] = SLOT_3
    await client.send_json(
        {
            "id": 2,
            "type": f"{DOMAIN}/set_schedule",
            "entry_id": entry.entry_id,
            "zone_id": ZONE_1_ID,
            "weekly_schedule": new_week,
            "apply_to_all": True,
        }
    )
    save_resp = await client.receive_json()
    assert save_resp["success"] is True
    assert all(z["has_custom_weekly"] for z in save_resp["result"]["zones"])
    assert coordinator_before.zones[ZONE_1_ID].preset_mode == SLOT_3
    assert coordinator_before.zones[ZONE_2_ID].preset_mode == SLOT_3
    assert entry.runtime_data is coordinator_before
    assert CONF_WEEKLY_SCHEDULE in entry.data[CONF_ZONES][0]

    # Toggle per-zone and global schedule via WebSocket
    await client.send_json(
        {
            "id": 3,
            "type": f"{DOMAIN}/set_schedule_enabled",
            "entry_id": entry.entry_id,
            "zone_id": ZONE_2_ID,
            "enabled": False,
        }
    )
    tog_resp = await client.receive_json()
    assert tog_resp["success"] is True
    assert coordinator_before.zones[ZONE_2_ID].zone_schedule_enabled is False

    # Reject invalid payload (wrong slot length)
    bad_week = {day: [SLOT_1] * 10 for day in WEEKDAYS}
    await client.send_json(
        {
            "id": 4,
            "type": f"{DOMAIN}/set_schedule",
            "entry_id": entry.entry_id,
            "zone_id": ZONE_1_ID,
            "weekly_schedule": bad_week,
        }
    )
    err_resp = await client.receive_json()
    assert err_resp["success"] is False
