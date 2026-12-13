"""Smart Zone Heating custom integration."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import event as ha_event

from .const import DOMAIN
from .coordinator import SmartZoneHeatingCoordinator

PLATFORMS: list[Platform] = [
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

_LEGACY_SWITCH_SUFFIXES = (
    "_exclusive_control",
    "_slot_morning_enabled",
    "_slot_afternoon_enabled",
    "_slot_evening_enabled",
    "_slot_night_enabled",
)


async def _async_cleanup_legacy_entities(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Remove obsolete Config/Time/Switch entities moved into the Gear Menu."""
    ent_reg = er.async_get(hass)
    legacy_switch_uids = {f"{entry.entry_id}{s}" for s in _LEGACY_SWITCH_SUFFIXES}
    for reg_entry in list(er.async_entries_for_config_entry(ent_reg, entry.entry_id)):
        if reg_entry.domain in ("number", "select", "time") or (
            reg_entry.domain == "switch" and reg_entry.unique_id in legacy_switch_uids
        ):
            ent_reg.async_remove(reg_entry.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Smart Zone Heating from a config entry."""
    await _async_cleanup_legacy_entities(hass, entry)
    coordinator = SmartZoneHeatingCoordinator(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.async_start()

    async def _async_delayed_eval(_now: datetime) -> None:
        await coordinator.async_evaluate()

    entry.async_on_unload(
        ha_event.async_call_later(hass, 2.0, _async_delayed_eval)
    )

    if not hass.is_running:

        async def _async_on_ha_started(_event: Any) -> None:
            coordinator.start_post_boot_grace(30)
            await coordinator.async_evaluate()

        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _async_on_ha_started)
        )

    async def _async_on_ha_stop(_event: Any) -> None:
        await coordinator.async_stop()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_on_ha_stop)
    )

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update from OptionsFlow, ignoring internal entity persistence updates."""
    coordinator: SmartZoneHeatingCoordinator | None = hass.data.get(DOMAIN, {}).get(
        entry.entry_id
    )
    if coordinator and coordinator.consume_internal_update_flag():
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: SmartZoneHeatingCoordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator.apply_exclusive_control_visibility(force_unhide=True)
    await coordinator.async_stop()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
