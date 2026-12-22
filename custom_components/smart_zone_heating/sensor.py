"""Diagnostic and live monitored-entity sensors for Smart Zone Heating."""
from __future__ import annotations

from typing import Any, ClassVar

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    EntityCategory,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, GeneratorPhase
from .coordinator import SmartZoneConfigEntry, SmartZoneHeatingCoordinator
from .entity import SmartZoneBaseEntity, SmartZoneEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmartZoneConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up diagnostic status, cooldown, and selected hardware/sensor mirror entities."""
    coordinator = entry.runtime_data
    ent_reg = er.async_get(hass)

    entities: list[SensorEntity] = [
        SystemStateSensor(coordinator),
        HeaterDiagnosticSensor(coordinator),
    ]

    if coordinator.cooldown_enabled:
        entities.append(CooldownRemainingSensor(coordinator))
    elif old_cd := ent_reg.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_cooldown_remaining"
    ):
        ent_reg.async_remove(old_cd)

    if coordinator.use_power_sensor and coordinator.power_sensor:
        entities.append(GeneratorPowerDiagnosticSensor(coordinator))
    elif old_pwr := ent_reg.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_diag_generator_power"
    ):
        ent_reg.async_remove(old_pwr)

    for zone_id in coordinator.zones:
        entities.append(ZoneTempDiagnosticSensor(coordinator, zone_id))
        entities.append(ZoneValveDiagnosticSensor(coordinator, zone_id))
        if coordinator.manual_override_minutes > 0:
            entities.append(ZoneOverrideRemainingSensor(coordinator, zone_id))
        elif old_ovr := ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{zone_id}_override_remaining"
        ):
            ent_reg.async_remove(old_ovr)

    async_add_entities(entities)


class _BaseDiagnosticSensor(SmartZoneBaseEntity, SensorEntity):
    """Base diagnostic sensor listening to coordinator updates."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC


class SystemStateSensor(_BaseDiagnosticSensor):
    """Sensor showing the current operating state of the heating system (1st in Diagnostics)."""

    _attr_translation_key = "system_state"
    _attr_icon = "mdi:fire-circle"

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_system_state"

    @property
    def native_value(self) -> str:
        return self.coordinator.system_state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "heater_entity": self.coordinator.heater_entity,
            "power_sensor": self.coordinator.power_sensor,
            "current_power_watt": self.coordinator.current_power_watt,
            "generator_phase": self.coordinator.generator_phase.value,
            "generator_phase_label": self.coordinator.generator_phase_label,
            "active_zones": [
                z.name for z in self.coordinator.zones.values() if z.requesting_heat
            ],
            "forced_open_valves": {
                z.name: z.forced_open_reason
                for z in self.coordinator.zones.values()
                if z.forced_open_reason
            },
            "window_inhibited_zones": [
                z.name for z in self.coordinator.zones.values() if z.window_inhibited
            ],
        }


class CooldownRemainingSensor(_BaseDiagnosticSensor):
    """Sensor showing remaining minutes of heat dissipation after heater turns off."""

    _attr_translation_key = "cooldown_remaining"
    _attr_icon = "mdi:timer-outline"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_cooldown_remaining"

    @property
    def native_value(self) -> int:
        return self.coordinator.cooldown_remaining_minutes

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "in_cooldown": self.coordinator.in_cooldown,
            "waiting_for_below_threshold": (
                self.coordinator.in_cooldown and self.coordinator.cooldown_until is None
            ),
            "cooldown_until": (
                self.coordinator.cooldown_until.isoformat()
                if self.coordinator.cooldown_until is not None
                else None
            ),
            "configured_minutes": self.coordinator.cooldown_minutes,
        }


class HeaterDiagnosticSensor(_BaseDiagnosticSensor, RestoreEntity):
    """Diagnostic sensor showing live state and estimated lifecycle of the Heat Generator."""

    _attr_translation_key = "heater_state"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = [
        phase.value for phase in GeneratorPhase
    ] + ["on", "unavailable"]

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_diag_heater_state"

    async def async_added_to_hass(self) -> None:
        """Restore active cooldown state across Home Assistant reloads/restarts."""
        await super().async_added_to_hass()
        if (
            self.coordinator.in_cooldown
            or not self.coordinator.cooldown_enabled
            or self.coordinator.is_heater_on
        ):
            return
        last_state = await self.async_get_last_state()
        if last_state is not None:
            self._restore_cooldown_from_state(last_state.attributes)

    def _restore_cooldown_from_state(self, attrs: dict[str, Any]) -> None:
        """Parse persisted cooldown timestamps and re-arm active dissipation."""
        if not bool(attrs.get("in_cooldown", False)):
            return
        started_raw = attrs.get("cooldown_started_at")
        started_at = dt_util.parse_datetime(str(started_raw)) if started_raw else None
        if started_at is None:
            return
        until_raw = attrs.get("cooldown_until")
        until_at = dt_util.parse_datetime(str(until_raw)) if until_raw else None
        self.coordinator.lifecycle.restore_cooldown_state(
            dt_util.as_utc(started_at),
            dt_util.as_utc(until_at) if until_at is not None else None,
            attrs.get("cooldown_zone_id"),
        )

    @property
    def icon(self) -> str:
        st = self.coordinator.hass.states.get(self.coordinator.heater_entity)
        if st and st.state == STATE_ON:
            return "mdi:fire"
        if self.coordinator.in_cooldown or self.coordinator.manual_safety_active:
            return "mdi:fire-alert"
        return "mdi:fire-off"

    @property
    def native_value(self) -> str:
        st = self.coordinator.hass.states.get(self.coordinator.heater_entity)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return "unavailable"
        if self.coordinator.use_power_sensor and self.coordinator.power_sensor:
            return self.coordinator.generator_phase.value
        return "on" if st.state == STATE_ON else "off"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        st = self.coordinator.hass.states.get(self.coordinator.heater_entity)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            switch_state = "unavailable"
        elif st.state == STATE_ON:
            switch_state = "on"
        else:
            switch_state = "off"
        return {
            "source_entity": self.coordinator.heater_entity,
            "switch_state": switch_state,
            "generator_phase": self.coordinator.generator_phase.value,
            "ciclo_vita_stimato": self.coordinator.generator_phase_label,
            "in_cooldown": self.coordinator.in_cooldown,
            "cooldown_started_at": (
                self.coordinator.cooldown_started_at.isoformat()
                if self.coordinator.cooldown_started_at is not None
                else None
            ),
            "cooldown_until": (
                self.coordinator.cooldown_until.isoformat()
                if self.coordinator.cooldown_until is not None
                else None
            ),
            "cooldown_zone_id": self.coordinator.cooldown_zone_id,
        }


class GeneratorPowerDiagnosticSensor(_BaseDiagnosticSensor):
    """Diagnostic sensor showing live power consumption (Watt) from the selected power sensor."""

    _attr_translation_key = "generator_power"
    _attr_icon = "mdi:flash"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT

    def __init__(self, coordinator: SmartZoneHeatingCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_diag_generator_power"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.current_power_watt

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "source_entity": self.coordinator.power_sensor,
            "threshold_watt": self.coordinator.power_threshold_watt,
            "generator_phase": self.coordinator.generator_phase.value,
        }


class ZoneTempDiagnosticSensor(SmartZoneEntity, _BaseDiagnosticSensor):
    """Diagnostic sensor showing live temperature of the currently selected zone sensor."""

    _attr_translation_key = "zone_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_icon = "mdi:thermometer"

    def __init__(self, coordinator: SmartZoneHeatingCoordinator, zone_id: str) -> None:
        super().__init__(coordinator, zone_id)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{zone_id}_diag_temp"
        self._attr_translation_placeholders = {"zone_name": self.zone.name}

    @property
    def native_value(self) -> float | None:
        return self.zone.current_temp

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "source_entity": self.zone.temp_sensor,
            "target_temp": self.zone.target_temp,
            "requesting_heat": self.zone.requesting_heat,
        }


class ZoneValveDiagnosticSensor(SmartZoneEntity, _BaseDiagnosticSensor):
    """Diagnostic sensor showing live state of the selected zone valve switch."""

    _attr_translation_key = "zone_valve"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = ["on", "off", "unavailable"]

    def __init__(self, coordinator: SmartZoneHeatingCoordinator, zone_id: str) -> None:
        super().__init__(coordinator, zone_id)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{zone_id}_diag_valve"
        self._attr_translation_placeholders = {"zone_name": self.zone.name}

    @property
    def icon(self) -> str:
        st = self.coordinator.hass.states.get(self.zone.valve_entity)
        if st and st.state == STATE_ON:
            return "mdi:valve-open"
        return "mdi:valve-closed"

    @property
    def native_value(self) -> str:
        st = self.coordinator.hass.states.get(self.zone.valve_entity)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return "unavailable"
        return "on" if st.state == STATE_ON else "off"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "source_entity": self.zone.valve_entity,
            "requesting_heat": self.zone.requesting_heat,
            "forced_open_reason": self.zone.forced_open_reason,
        }


class ZoneOverrideRemainingSensor(SmartZoneEntity, _BaseDiagnosticSensor):
    """Diagnostic counter showing remaining minutes for a timed temporary setpoint."""

    _attr_translation_key = "zone_override_remaining"
    _attr_icon = "mdi:timer-edit-outline"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: SmartZoneHeatingCoordinator, zone_id: str) -> None:
        super().__init__(coordinator, zone_id)
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_{zone_id}_override_remaining"
        )
        self._attr_translation_placeholders = {"zone_name": self.zone.name}

    @property
    def native_value(self) -> int:
        return self.zone.manual_override_remaining_minutes

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        active = self.zone.manual_override_remaining_minutes > 0
        return {
            "active": active,
            "until": (
                self.zone.manual_override_until.isoformat()
                if self.zone.manual_override_until is not None
                else None
            ),
            "target_temp": self.zone.target_temp if active else None,
            "configured_minutes": self.coordinator.manual_override_minutes,
        }
