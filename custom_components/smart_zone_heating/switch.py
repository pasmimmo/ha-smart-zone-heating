"""Master, Away, and Schedule switches for Smart Zone Heating (in Controls box)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import SmartZoneConfigEntry, SmartZoneHeatingCoordinator
from .entity import SmartZoneBaseEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: SmartZoneConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up master, away, and schedule switches in the Controls section."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            MasterHeatingSwitch(coordinator),
            GlobalAwaySwitch(coordinator),
            ScheduleEnabledSwitch(coordinator),
        ]
    )


class MasterHeatingSwitch(SmartZoneBaseEntity, SwitchEntity):
    """Master switch to enable/disable all zone thermostats (HEAT / OFF)."""

    _attr_translation_key = "master_heating"
    _attr_icon = "mdi:radiator"

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_master_enabled"

    @property
    def is_on(self) -> bool:
        return self.coordinator.master_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_master_enabled(
            True, entity_id=self.entity_id, context=self._context
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_master_enabled(
            False, entity_id=self.entity_id, context=self._context
        )


class GlobalAwaySwitch(SmartZoneBaseEntity, SwitchEntity, RestoreEntity):
    """Switch to set all zones to Fuori Casa (Away) mode at once."""

    _attr_translation_key = "global_away"
    _attr_icon = "mdi:home-export-outline"

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_global_away"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state == "on":
            self.coordinator.global_away_mode = True

    @property
    def is_on(self) -> bool:
        return self.coordinator.global_away_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_global_away(
            True, entity_id=self.entity_id, context=self._context
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_global_away(
            False, entity_id=self.entity_id, context=self._context
        )


class ScheduleEnabledSwitch(SmartZoneBaseEntity, SwitchEntity):
    """Switch in Controls box to enable/disable the automatic weekly preset schedule."""

    _attr_translation_key = "schedule_enabled"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_schedule_enabled"

    @property
    def is_on(self) -> bool:
        return self.coordinator.schedule_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_schedule_enabled(
            True, entity_id=self.entity_id, context=self._context
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_schedule_enabled(
            False, entity_id=self.entity_id, context=self._context
        )
