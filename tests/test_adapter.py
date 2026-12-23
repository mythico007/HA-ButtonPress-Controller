"""Exercise the Home Assistant adapter using a small in-memory event bus."""

import asyncio
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "button_press_controller"
)
T0 = "2026-01-01T00:00:00+00:00"
T1 = "2026-01-01T00:00:01+00:00"
T2 = "2026-01-01T00:00:02+00:00"
T3 = "2026-01-01T00:00:03+00:00"


class Bus:
    def __init__(self):
        self.events = []
        self.listeners = {}

    def async_fire(self, event_type, data):
        self.events.append((event_type, data))

    def async_listen_once(self, name, listener):
        self.listeners[name] = listener
        return lambda: self.listeners.pop(name, None)


class FakeResourceManager:
    def __init__(self):
        self.registered = 0
        self.removed = 0

    async def async_register(self):
        self.registered += 1

    async def async_remove_if_unused(self):
        self.removed += 1


def load_adapter():
    modules = {}
    for name in (
        "homeassistant",
        "homeassistant.config_entries",
        "homeassistant.const",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.dispatcher",
        "homeassistant.helpers.event",
    ):
        modules[name] = types.ModuleType(name)
    modules["homeassistant.config_entries"].ConfigEntry = object
    modules["homeassistant.const"].EVENT_HOMEASSISTANT_STOP = "homeassistant_stop"
    modules["homeassistant.core"].HomeAssistant = object
    modules["homeassistant.core"].callback = lambda f: f
    modules["homeassistant.helpers.dispatcher"].async_dispatcher_send = (
        lambda hass, signal: hass.notifications.append(signal)
    )

    def track(hass, entity_ids, listener):
        hass.listener = listener
        return lambda: setattr(hass, "listener", None)

    modules["homeassistant.helpers.event"].async_track_state_change_event = track
    name = "bpc_adapter_test"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
    )
    adapter = importlib.util.module_from_spec(spec)
    modules[name] = adapter
    resource_module = types.ModuleType(f"{name}.lovelace_resource")
    resource_module.get_resource_manager = lambda hass: hass.resource_manager
    modules[resource_module.__name__] = resource_module
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(adapter)
    return adapter


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.adapter = load_adapter()
        self.bus = Bus()
        self.hass = types.SimpleNamespace(
            data={},
            bus=self.bus,
            resource_manager=FakeResourceManager(),
            notifications=[],
            states=types.SimpleNamespace(get=lambda _: types.SimpleNamespace(state=T0)),
        )
        self.entry = types.SimpleNamespace(
            entry_id="test",
            title="Test device",
            data={"device_id": "device", "buttons": ["event.one", "event.two"]},
            options={
                "buttons": {
                    "event.one": {"repeat_mode": "until_release", "interval": 10},
                    "event.two": {"repeat_mode": "until_release", "interval": 10},
                }
            },
            async_on_unload=lambda f: None,
            add_update_listener=lambda f: lambda: None,
        )
        await self.adapter.async_setup_entry(self.hass, self.entry)

    def change(self, entity, old, new, kind):
        state = lambda value: types.SimpleNamespace(
            state=value, attributes={"event_type": kind}
        )
        self.hass.listener(
            types.SimpleNamespace(
                data={
                    "entity_id": entity,
                    "old_state": state(old),
                    "new_state": state(new),
                }
            )
        )

    async def asyncTearDown(self):
        await self.adapter.async_unload_entry(self.hass, self.entry)

    async def test_event_bus_payload_and_reconnect(self):
        self.change("event.one", T0, T1, "multi_press_1")
        self.change("event.one", T1, "unavailable", "multi_press_1")
        self.change("event.one", "unavailable", T1, "multi_press_1")
        self.change("event.one", T1, T2, "multi_press_2")
        self.assertEqual(len(self.bus.events), 2)
        event_type, data = self.bus.events[1]
        self.assertEqual(event_type, "button_press_controller_event")
        self.assertEqual(data["event_type"], "double_press")
        self.assertEqual(data["sequence_number"], 2)
        self.assertEqual(data["device_id"], "device")
        self.assertEqual(data["button_id"], "event.one")
        self.assertEqual(data["repeat_count"], 0)
        self.assertIn("timestamp", data)
        controller = self.hass.data["button_press_controller"]["test"]
        self.assertEqual(controller.diagnostics()["name"], "Test device")
        self.assertTrue(self.hass.notifications)

    async def test_live_notifications_on_timeout(self):
        controller = self.hass.data["button_press_controller"]["test"]
        button = controller.buttons["event.one"]
        button.settings = self.adapter.Settings(
            mode="until_release", interval=0.01, timeout=0.04
        )
        self.change("event.one", T0, T1, "long_press")
        await asyncio.sleep(0.08)
        self.assertEqual(
            controller.diagnostics()["buttons"]["event.one"]["state"], "IDLE"
        )
        self.assertEqual(button.last_abort_reason, "timeout")
        self.assertGreater(len(self.hass.notifications), 2)

    async def test_disconnect_cancels_both_and_reload_does_not_replay(self):
        self.change("event.one", T0, T1, "long_press")
        self.change("event.two", T0, T1, "long_press")
        await asyncio.sleep(0.03)
        self.change("event.one", T1, "unavailable", None)
        count = len(self.bus.events)
        await asyncio.sleep(0.04)
        self.assertEqual(len(self.bus.events), count)
        controller = self.hass.data["button_press_controller"]["test"]
        self.assertEqual(
            controller.buttons["event.two"].last_abort_reason, "connection_lost"
        )
        await self.adapter.async_unload_entry(self.hass, self.entry)
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.assertEqual(len(self.bus.events), count)
        self.change("event.one", T0, T3, "multi_press_3")
        self.assertEqual(self.bus.events[-1][1]["event_type"], "triple_press")

    async def test_shutdown_and_unload_stop_tasks(self):
        self.change("event.one", T0, T1, "long_press")
        self.bus.listeners["homeassistant_stop"](None)
        count = len(self.bus.events)
        await asyncio.sleep(0.04)
        self.assertEqual(len(self.bus.events), count)

    async def test_resource_removed_only_on_entry_deletion(self):
        self.assertEqual(self.hass.resource_manager.registered, 1)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.assertEqual(self.hass.resource_manager.removed, 0)
        await self.adapter.async_remove_entry(self.hass, self.entry)
        self.assertEqual(self.hass.resource_manager.removed, 1)
        await self.adapter.async_setup_entry(self.hass, self.entry)
