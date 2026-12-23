"""Diagnostics for Button Press Controller."""

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN

TO_REDACT = {"device_id", "source_entity"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict:
    """Return state machine diagnostics without device or source entity IDs."""
    controller = hass.data[DOMAIN][entry.entry_id]
    return {
        "entry": {
            "source": controller.source,
            "source_protocol": controller.source_protocol,
            "operating_mode": controller.operating_mode,
            "publish_events": controller.publish_events,
            "button_count": len(controller.buttons),
        },
        "controller": async_redact_data(controller.diagnostics(), TO_REDACT),
    }
