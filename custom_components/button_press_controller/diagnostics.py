"""Diagnostics for Button Press Controller."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict:
    """Return local state machine diagnostics."""
    return hass.data[DOMAIN][entry.entry_id].diagnostics()
