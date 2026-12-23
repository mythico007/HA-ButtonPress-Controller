"""Manage the integration-owned Lovelace resource."""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlsplit

from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

RESOURCE_URL = f"/{DOMAIN}/button-press-controller-card.js"
RESOURCE_MANAGER_KEY = f"{DOMAIN}_lovelace_resource_manager"
_LOGGER = logging.getLogger(__name__)


def _is_card_resource(item: dict) -> bool:
    """Match only the local card, optionally with a cache-busting query."""
    url = item.get("url")
    if not isinstance(url, str):
        return False
    parts = urlsplit(url)
    return not parts.scheme and not parts.netloc and parts.path == RESOURCE_URL


class LovelaceResourceManager:
    """Create one resource and retain ownership across restarts."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.store = Store(hass, 1, f"{DOMAIN}_lovelace_resource")
        self.lock = asyncio.Lock()

    async def _collection(self):
        lovelace = self.hass.data.get(LOVELACE_DATA)
        if lovelace is None:
            _LOGGER.warning(
                "Lovelace is not available; manage the card resource %s manually",
                RESOURCE_URL,
            )
            return None
        resources = lovelace.resources
        if not isinstance(resources, ResourceStorageCollection):
            _LOGGER.warning(
                "Lovelace resources are YAML-managed; add or remove %s manually",
                RESOURCE_URL,
            )
            return None
        # Older HA releases do not load this collection before create/delete.
        await resources.async_get_info()
        return resources

    async def async_register(self) -> None:
        """Register unless a matching resource already exists."""
        async with self.lock:
            resources = await self._collection()
            if resources is None:
                return
            matches = [
                item for item in resources.async_items() if _is_card_resource(item)
            ]
            if matches:
                if not any(item.get("type") == "module" for item in matches):
                    _LOGGER.warning(
                        "Existing Lovelace resource %s is not a JavaScript module; "
                        "update its type manually",
                        RESOURCE_URL,
                    )
                return
            item = await resources.async_create_item(
                {"res_type": "module", "url": RESOURCE_URL}
            )
            try:
                await self.store.async_save({"resource_id": item["id"]})
            except BaseException:
                await resources.async_delete_item(item["id"])
                raise

    async def async_remove_if_unused(self) -> None:
        """Remove only our resource after the last config entry is removed."""
        async with self.lock:
            if self.hass.config_entries.async_entries(DOMAIN, include_ignore=False):
                return
            owned = await self.store.async_load()
            if not owned or not owned.get("resource_id"):
                return
            resources = await self._collection()
            if resources is None:
                return
            resource_id = owned["resource_id"]
            for item in resources.async_items():
                if (
                    item.get("id") == resource_id
                    and item.get("type") == "module"
                    and _is_card_resource(item)
                ):
                    await resources.async_delete_item(resource_id)
                    break
            await self.store.async_remove()


def get_resource_manager(hass: HomeAssistant) -> LovelaceResourceManager:
    """Share one manager across entries and removal callbacks."""
    if RESOURCE_MANAGER_KEY not in hass.data:
        hass.data[RESOURCE_MANAGER_KEY] = LovelaceResourceManager(hass)
    return hass.data[RESOURCE_MANAGER_KEY]
