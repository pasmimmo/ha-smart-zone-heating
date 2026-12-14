"""Home Assistant Repairs issue management for Smart Zone Heating."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

ISSUE_UNAVAILABLE_PREFIX = "unavailable_entities_"


def sync_unavailable_repair_issue(
    hass: HomeAssistant,
    entry_id: str,
    system_name: str,
    unavailable_labels: list[str],
) -> None:
    """Create, update, or clear a Repairs issue when critical hardware is unavailable."""
    issue_id = f"{ISSUE_UNAVAILABLE_PREFIX}{entry_id}"
    if unavailable_labels:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            config_entry_id=entry_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="unavailable_entities",
            translation_placeholders={
                "system_name": system_name,
                "entities": ", ".join(unavailable_labels),
            },
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
