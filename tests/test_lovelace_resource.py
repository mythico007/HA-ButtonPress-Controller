"""Verify resource ownership and Lovelace lifecycle using in-memory fakes."""

import asyncio
import importlib.util
import sys
import types
import unittest
from unittest.mock import patch

from test_adapter import ROOT


class StorageCollection:
    def __init__(self, disk_items=None):
        self.loaded = False
        self.disk_items = list(disk_items or [])
        self.items = []
        self.counter = 0

    async def async_get_info(self):
        if not self.loaded:
            await asyncio.sleep(0)
            self.items = list(self.disk_items)
            self.loaded = True
        return {"resources": len(self.items)}

    def async_items(self):
        if not self.loaded:
            raise AssertionError("Resource list was read before loading")
        return self.items[:]

    async def async_create_item(self, data):
        if not self.loaded:
            raise AssertionError("Resource was created before loading")
        await asyncio.sleep(0)
        self.counter += 1
        item = {
            "id": f"generated-{self.counter}",
            "type": data["res_type"],
            "url": data["url"],
        }
        self.items.append(item)
        return item

    async def async_delete_item(self, item_id):
        if not self.loaded:
            raise AssertionError("Resource was deleted before loading")
        self.items = [item for item in self.items if item["id"] != item_id]


class Store:
    def __init__(self, hass, version, key):
        self.hass = hass
        self.key = key

    async def async_load(self):
        return self.hass.saved.get(self.key)

    async def async_save(self, data):
        if self.hass.fail_save:
            raise OSError("storage unavailable")
        self.hass.saved[self.key] = data

    async def async_remove(self):
        self.hass.saved.pop(self.key, None)


def load_manager():
    modules = {}
    for name in (
        "homeassistant",
        "homeassistant.components",
        "homeassistant.components.lovelace",
        "homeassistant.components.lovelace.const",
        "homeassistant.components.lovelace.resources",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.storage",
    ):
        modules[name] = types.ModuleType(name)
    modules["homeassistant.components.lovelace.const"].LOVELACE_DATA = "lovelace"
    modules[
        "homeassistant.components.lovelace.resources"
    ].ResourceStorageCollection = StorageCollection
    modules["homeassistant.core"].HomeAssistant = object
    modules["homeassistant.helpers.storage"].Store = Store
    name = "bpc_resource_test"
    package = types.ModuleType(name)
    package.__path__ = [str(ROOT)]
    modules[name] = package
    spec = importlib.util.spec_from_file_location(
        f"{name}.lovelace_resource", ROOT / "lovelace_resource.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class ResourceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.module = load_manager()
        self.resources = StorageCollection(
            [{"id": "other", "url": "/local/other.js", "type": "module"}]
        )
        self.entries = []
        self.hass = types.SimpleNamespace(
            data={"lovelace": types.SimpleNamespace(resources=self.resources)},
            saved={},
            fail_save=False,
            config_entries=types.SimpleNamespace(
                async_entries=lambda domain, include_ignore: self.entries[:]
            ),
        )
        self.manager = self.module.LovelaceResourceManager(self.hass)

    async def test_register_loads_existing_resources_and_is_idempotent(self):
        await asyncio.gather(
            self.manager.async_register(), self.manager.async_register()
        )
        self.assertEqual(len(self.resources.items), 2)
        self.assertEqual(self.resources.items[0]["id"], "other")
        self.assertEqual(self.resources.items[1]["url"], self.module.RESOURCE_URL)
        self.assertEqual(self.resources.items[1]["type"], "module")
        self.assertEqual(
            self.hass.saved["button_press_controller_lovelace_resource"]["resource_id"],
            "generated-1",
        )

    async def test_last_entry_removes_owned_resource_after_restart(self):
        await self.manager.async_register()
        self.entries.append("second")
        await self.manager.async_remove_if_unused()
        self.assertEqual(len(self.resources.items), 2)
        self.entries.clear()
        restored = StorageCollection(self.resources.items)
        self.hass.data["lovelace"].resources = restored
        manager = self.module.LovelaceResourceManager(self.hass)
        await manager.async_remove_if_unused()
        self.assertEqual([item["id"] for item in restored.items], ["other"])
        self.assertEqual(self.hass.saved, {})

    async def test_manual_resource_is_neither_duplicated_nor_deleted(self):
        manual = {
            "id": "manual",
            "url": self.module.RESOURCE_URL + "?v=1",
            "type": "module",
        }
        self.resources.disk_items.append(manual)
        await self.manager.async_register()
        self.assertEqual(len(self.resources.items), 2)
        await self.manager.async_remove_if_unused()
        self.assertIn(manual, self.resources.items)

    async def test_user_edited_resource_is_not_deleted(self):
        await self.manager.async_register()
        self.resources.items[1]["url"] = "/local/my-other-card.js"
        await self.manager.async_remove_if_unused()
        self.assertEqual(len(self.resources.items), 2)
        self.assertEqual(self.hass.saved, {})

    async def test_existing_resource_with_wrong_type_is_not_duplicated(self):
        manual = {"id": "manual", "url": self.module.RESOURCE_URL, "type": "js"}
        self.resources.disk_items.append(manual)
        with self.assertLogs(self.module.__name__, level="WARNING"):
            await self.manager.async_register()
        self.assertEqual(len(self.resources.items), 2)
        self.assertEqual(self.hass.saved, {})

    async def test_yaml_mode_is_left_untouched(self):
        yaml = types.SimpleNamespace(data=[{"url": "/local/example.js"}])
        self.hass.data["lovelace"].resources = yaml
        with self.assertLogs(self.module.__name__, level="WARNING"):
            await self.manager.async_register()
        self.assertEqual(yaml.data, [{"url": "/local/example.js"}])
        self.assertEqual(self.hass.saved, {})

    async def test_yaml_mode_retains_ownership_for_later_cleanup(self):
        await self.manager.async_register()
        self.hass.data["lovelace"].resources = types.SimpleNamespace(data=[])
        with self.assertLogs(self.module.__name__, level="WARNING"):
            await self.manager.async_remove_if_unused()
        self.assertTrue(self.hass.saved)
        self.hass.data["lovelace"].resources = self.resources
        await self.manager.async_remove_if_unused()
        self.assertEqual([item["id"] for item in self.resources.items], ["other"])

    async def test_failed_ownership_save_rolls_back_creation(self):
        self.hass.fail_save = True
        with self.assertRaises(OSError):
            await self.manager.async_register()
        self.assertEqual([item["id"] for item in self.resources.items], ["other"])

    async def test_different_origin_does_not_count_as_local_resource(self):
        self.resources.disk_items.append(
            {
                "id": "remote",
                "type": "module",
                "url": "https://example.com" + self.module.RESOURCE_URL,
            }
        )
        await self.manager.async_register()
        self.assertEqual(len(self.resources.items), 3)
