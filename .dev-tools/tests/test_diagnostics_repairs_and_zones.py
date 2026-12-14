"""Tests for native diagnostics, Repairs issue registry, and dynamic zone Add/Remove."""
from __future__ import annotations

from datetime import timedelta

import pytest
from conftest import (
    TEMP_ZONE_1,
    VALVE_ZONE_1,
    ZONE_1_ID,
    ZONE_2_ID,
    MockHardwareTracker,
    build_default_entry_data,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, STATE_UNAVAILABLE
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.smart_zone_heating.const import (
    CONF_COOLDOWN_ZONE_ID,
    CONF_MANUAL_SAFETY_ZONE_ID,
    CONF_NOTIFY_SERVICE,
    CONF_TEMP_AWAY,
    CONF_TEMP_SENSOR,
    CONF_TEMP_SLOT_1,
    CONF_TEMP_SLOT_2,
    CONF_TEMP_SLOT_3,
    CONF_TEMP_SLOT_4,
    CONF_VALVE_ENTITY,
    CONF_WINDOW_DELAY_MINUTES,
    CONF_WINDOW_SENSORS,
    CONF_ZONE_COUNT,
    CONF_ZONE_NAME,
    DOMAIN,
)
from custom_components.smart_zone_heating.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.smart_zone_heating.flow_helpers import (
    CONF_REMOVE_ZONE_ID,
    CONF_SELECTED_ZONE_ID,
    ZONE_ACTION_ADD,
    ZONE_ACTION_REMOVE,
)
from custom_components.smart_zone_heating.repairs import ISSUE_UNAVAILABLE_PREFIX


async def test_diagnostics_redacts_notify_and_exports_zones(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify diagnostics exports system/zone runtime data and redacts notify_service."""
    data = build_default_entry_data(**{CONF_NOTIFY_SERVICE: "notify.mobile_app_secret"})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Diag",
        data=data,
        entry_id="test_diag_entry",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"][CONF_NOTIFY_SERVICE] == "**REDACTED**"
    assert diag["system"]["system_name"] == "Riscaldamento Test"
    assert ZONE_1_ID in diag["zones"]
    assert ZONE_2_ID in diag["zones"]
    assert len(diag["zones"][ZONE_1_ID]["weekly_schedule"]["mon"]) == 48


async def test_repairs_issue_created_on_unavailable_and_cleared_on_recovery(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verify Repairs issue appears after 5s unavailability debounce and clears upon recovery."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Repairs",
        data=build_default_entry_data(),
        entry_id="test_repairs_entry",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    coordinator._startup_grace_until = None

    # Drop TEMP_ZONE_1 for > 5 seconds past debounce
    mock_hardware.set_temp(TEMP_ZONE_1, STATE_UNAVAILABLE)
    await hass.async_block_till_done()

    later = dt_util.utcnow() + timedelta(seconds=6)
    freezer.move_to(later)
    async_fire_time_changed(hass, later)
    await hass.async_block_till_done()

    issue_reg = ir.async_get(hass)
    issue_id = f"{ISSUE_UNAVAILABLE_PREFIX}{entry.entry_id}"
    issue = issue_reg.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.severity == ir.IssueSeverity.ERROR
    assert TEMP_ZONE_1 in issue.translation_placeholders["entities"]

    # Recover TEMP_ZONE_1 -> issue is automatically deleted
    mock_hardware.set_temp(TEMP_ZONE_1, 20.0)
    await hass.async_block_till_done()
    assert issue_reg.async_get_issue(DOMAIN, issue_id) is None


async def test_options_flow_add_and_remove_zone_dynamically(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
) -> None:
    """Verify adding a new floor and removing an existing floor via Gear Menu Section 5."""
    mock_hardware.set_switch_state("input_boolean.valvola_mansarda", "off")
    mock_hardware.set_temp("sensor.temp_mansarda", 19.5)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Multi",
        data=build_default_entry_data(),
        entry_id="test_add_rem_zone",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # 1. Add a 3rd zone ("Mansarda") via zones_select -> zone_add
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "zones_select"}
    )
    assert result["step_id"] == "zones_select"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_ZONE_ID: ZONE_ACTION_ADD}
    )
    assert result["step_id"] == "zone_add"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ZONE_NAME: "Mansarda",
            CONF_VALVE_ENTITY: "input_boolean.valvola_mansarda",
            CONF_TEMP_SENSOR: "sensor.temp_mansarda",
            CONF_TEMP_SLOT_1: 20.0,
            CONF_TEMP_SLOT_2: 20.0,
            CONF_TEMP_SLOT_3: 21.0,
            CONF_TEMP_SLOT_4: 17.5,
            CONF_TEMP_AWAY: 15.0,
            CONF_WINDOW_SENSORS: [],
            CONF_WINDOW_DELAY_MINUTES: 25,
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert entry.data[CONF_ZONE_COUNT] == 3
    assert "zone_3_mansarda" in coordinator.zones
    ent_reg = er.async_get(hass)
    assert (
        ent_reg.async_get_entity_id(
            "climate", DOMAIN, f"{entry.entry_id}_zone_3_mansarda_climate"
        )
        is not None
    )

    # 2. Remove ZONE_1_ID (which was cooldown & manual_safety zone) -> cleans entities & rebinds safely
    assert entry.data[CONF_COOLDOWN_ZONE_ID] == ZONE_1_ID
    mock_hardware.set_switch_state(VALVE_ZONE_1, "off")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "zones_select"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SELECTED_ZONE_ID: ZONE_ACTION_REMOVE}
    )
    assert result["step_id"] == "zone_remove"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_REMOVE_ZONE_ID: ZONE_1_ID}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert ZONE_1_ID not in coordinator.zones
    assert entry.data[CONF_ZONE_COUNT] == 2
    assert entry.data[CONF_COOLDOWN_ZONE_ID] == ZONE_2_ID
    assert entry.data[CONF_MANUAL_SAFETY_ZONE_ID] == ZONE_2_ID
    assert (
        ent_reg.async_get_entity_id(
            "climate", DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_climate"
        )
        is None
    )
    assert (
        ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{ZONE_1_ID}_diag_temp"
        )
        is None
    )


async def test_setup_while_booting_then_reload_has_no_listener_error(
    hass: HomeAssistant,
    mock_hardware: MockHardwareTracker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify reloading an entry after EVENT_HOMEASSISTANT_STARTED logs zero unknown listener errors."""
    hass.set_state(CoreState.starting)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Riscaldamento Reload",
        data=build_default_entry_data(),
        entry_id="test_reload_listener",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert "Unable to remove unknown job listener" not in caplog.text
