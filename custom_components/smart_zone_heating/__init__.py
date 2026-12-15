"""Smart Zone Heating custom integration."""
from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import event as ha_event

from .const import DOMAIN, INTEGRATION_VERSION
from .coordinator import SmartZoneConfigEntry, SmartZoneHeatingCoordinator
from .migration import cleanup_legacy_entities, migrate_v1_to_v2_data, migrate_v2_to_v3_data
from .repairs import sync_unavailable_repair_issue
from .websocket_api import async_register_websocket_commands

PLATFORMS: list[Platform] = [
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


_FRONTEND_STATIC_URL = "/smart_zone_heating_static"
_FRONTEND_CARD_FILENAME = "szh-schedule-card.js"
_PANEL_URL_PATH = "smart-zone-heating"
_STATIC_REGISTERED_KEY = f"{DOMAIN}_static_registered"


async def _async_ensure_frontend_registered(hass: HomeAssistant) -> None:
    """Register static JS bundle, Lovelace card resource, and sidebar panel idempotently."""
    async_register_websocket_commands(hass)
    if getattr(hass, "http", None) is None or "frontend" not in hass.config.components:
        return

    card_url = f"{_FRONTEND_STATIC_URL}/{_FRONTEND_CARD_FILENAME}?v={INTEGRATION_VERSION}"
    if not hass.data.get(_STATIC_REGISTERED_KEY):
        frontend_dir = Path(__file__).parent / "frontend"
        await hass.http.async_register_static_paths(
            [StaticPathConfig(_FRONTEND_STATIC_URL, str(frontend_dir), cache_headers=True)]
        )
        frontend.add_extra_js_url(hass, card_url)
        hass.data[_STATIC_REGISTERED_KEY] = True

    if _PANEL_URL_PATH not in hass.data.get("frontend_panels", {}):
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=_PANEL_URL_PATH,
            webcomponent_name="szh-schedule-panel",
            sidebar_title="Smart Zone Heating",
            sidebar_icon="mdi:calendar-clock",
            module_url=card_url,
            require_admin=False,
        )


def _register_one_time_listener(
    hass: HomeAssistant,
    entry: SmartZoneConfigEntry,
    event_type: str,
    callback: Callable[[Any], Awaitable[None] | None],
) -> None:
    """Register a one-time bus listener safely cleaned up on unload if still pending."""
    pending: list[Any] = []

    async def _on_event(event: Any) -> None:
        pending.clear()
        result = callback(event)
        if inspect.isawaitable(result):
            await result

    pending.append(hass.bus.async_listen_once(event_type, _on_event))

    def _cleanup() -> None:
        if pending:
            pending.pop()()

    entry.async_on_unload(_cleanup)


_V2_ENTRY_VERSION = 2
_CURRENT_ENTRY_VERSION = 3


async def async_migrate_entry(
    hass: HomeAssistant, entry: SmartZoneConfigEntry
) -> bool:
    """Migrate Smart Zone Heating v1.x/v2.0 entries to v2.1.0 schema and purge legacy entities."""
    if entry.version > _CURRENT_ENTRY_VERSION:
        return False
    if entry.version < _CURRENT_ENTRY_VERSION:
        from_version = entry.version
        merged = {**entry.data, **entry.options}
        data_v2 = (
            migrate_v1_to_v2_data(merged)
            if from_version < _V2_ENTRY_VERSION
            else dict(merged)
        )
        data_v3 = migrate_v2_to_v3_data(data_v2)
        migrated_options = dict(data_v3) if entry.options else {}
        hass.config_entries.async_update_entry(
            entry,
            data=data_v3,
            options=migrated_options,
            version=_CURRENT_ENTRY_VERSION,
        )
        if from_version < _V2_ENTRY_VERSION:
            cleanup_legacy_entities(hass, entry)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SmartZoneConfigEntry) -> bool:
    """Set up Smart Zone Heating from a config entry."""
    coordinator = SmartZoneHeatingCoordinator(hass, entry)
    entry.runtime_data = coordinator
    await _async_ensure_frontend_registered(hass)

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

        _register_one_time_listener(
            hass, entry, EVENT_HOMEASSISTANT_STARTED, _async_on_ha_started
        )

    def _on_ha_stop(_event: Any) -> None:
        coordinator.stop()

    _register_one_time_listener(hass, entry, EVENT_HOMEASSISTANT_STOP, _on_ha_stop)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: SmartZoneConfigEntry) -> None:
    """Handle options update from OptionsFlow, ignoring internal entity persistence updates."""
    coordinator: SmartZoneHeatingCoordinator | None = getattr(
        entry, "runtime_data", None
    )
    if coordinator and coordinator.consume_internal_update_flag():
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SmartZoneConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: SmartZoneHeatingCoordinator = entry.runtime_data
    coordinator.apply_exclusive_control_visibility(force_unhide=True)
    sync_unavailable_repair_issue(hass, entry.entry_id, coordinator.system_name, [])
    coordinator.stop()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        remaining = [
            e
            for e in hass.config_entries.async_loaded_entries(DOMAIN)
            if e.entry_id != entry.entry_id
        ]
        if not remaining and "frontend" in hass.config.components:
            frontend.async_remove_panel(hass, _PANEL_URL_PATH, warn_if_unknown=False)
    return unload_ok
