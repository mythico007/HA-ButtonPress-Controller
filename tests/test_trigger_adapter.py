"""Verify trigger lifecycle and isolation with a fake HA trigger platform."""

import asyncio
import sys
import types
import unittest
from unittest.mock import patch

from test_adapter import T0, Bus, FakeResourceManager, load_adapter


class TriggerAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.adapter = load_adapter()
        self.callbacks = {}
        self.removed = []
        self.fail_on = None
        self.trigger_module = types.ModuleType("homeassistant.helpers.trigger")
        self.exceptions = types.ModuleType("homeassistant.exceptions")

        class NotReady(Exception):
            pass

        self.exceptions.ConfigEntryNotReady = NotReady

        async def validate(hass, configs):
            return configs

        async def attach(hass, configs, action, domain, name, log_cb):
            ident = configs[0]["id"]
            if ident == self.fail_on:
                return None
            self.callbacks[ident] = action
            return lambda: self.removed.append(ident)

        self.trigger_module.async_validate_trigger_config = validate
        self.trigger_module.async_initialize_triggers = attach
        self.patcher = patch.dict(
            sys.modules,
            {
                "homeassistant.helpers.trigger": self.trigger_module,
                "homeassistant.exceptions": self.exceptions,
            },
        )
        self.patcher.start()
        self.hass = types.SimpleNamespace(
            data={},
            bus=Bus(),
            resource_manager=FakeResourceManager(),
            notifications=[],
            states=types.SimpleNamespace(get=lambda _: types.SimpleNamespace(state=T0)),
        )
        self.entry = types.SimpleNamespace(
            entry_id="test",
            title="Remote",
            data={
                "device_id": "device",
                "source": "trigger",
                "buttons": ["button_1", "button_2"],
                "triggers": {
                    "button_1": {
                        "button_name": "Left",
                        "long_press_start": [{"id": "start_1"}],
                        "long_press_end": [{"id": "end_1"}],
                        "single_press": [{"id": "single"}],
                    },
                    "button_2": {
                        "button_name": "Right",
                        "long_press_start": [{"id": "start_2"}],
                    },
                },
            },
            options={
                "buttons": {
                    "button_1": {"repeat_mode": "until_release", "interval": 10},
                    "button_2": {"repeat_mode": "until_release", "interval": 10},
                }
            },
            async_on_unload=lambda f: None,
            add_update_listener=lambda f: lambda: None,
        )

    async def asyncTearDown(self):
        if "test" in self.hass.data.get("button_press_controller", {}):
            await self.adapter.async_unload_entry(self.hass, self.entry)
        self.patcher.stop()

    def fire(self, name, trigger=None):
        self.callbacks[name]({"trigger": trigger or {"platform": "event"}}, None)

    async def test_independent_holds_release_and_unload(self):
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.fire("start_1")
        self.fire("start_2")
        controller = self.hass.data["button_press_controller"]["test"]

        async def both_repeated():
            while min(b.repeat_count for b in controller.buttons.values()) < 1:
                await asyncio.sleep(0.01)

        await asyncio.wait_for(both_repeated(), 0.8)
        self.fire("end_1")
        self.assertEqual(controller.buttons["button_1"].state, "IDLE")
        self.assertEqual(controller.buttons["button_2"].state, "HOLDING")
        self.assertIsNone(controller.diagnostics()["connected"])
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.assertCountEqual(self.removed, ["start_1", "end_1", "single", "start_2"])
        before = len(self.hass.bus.events)
        self.fire("single")
        await asyncio.sleep(0.03)
        self.assertEqual(len(self.hass.bus.events), before)

    async def test_state_restore_and_attribute_only_update_are_ignored(self):
        await self.adapter.async_setup_entry(self.hass, self.entry)
        state = lambda value: types.SimpleNamespace(state=value)
        self.fire(
            "single",
            {
                "platform": "state",
                "from_state": state("unavailable"),
                "to_state": state("on"),
            },
        )
        self.fire(
            "single",
            {"platform": "state", "from_state": state("on"), "to_state": state("on")},
        )
        self.assertEqual(self.hass.bus.events, [])
        self.fire(
            "single",
            {"platform": "state", "from_state": state("off"), "to_state": state("on")},
        )
        self.assertEqual(self.hass.bus.events[-1][1]["event_type"], "single_press")

    async def test_failed_attachment_rolls_back_previous_listeners(self):
        self.fail_on = "end_1"
        with self.assertRaises(self.exceptions.ConfigEntryNotReady):
            await self.adapter.async_setup_entry(self.hass, self.entry)
        self.assertCountEqual(self.removed, ["single", "start_1"])
        self.assertEqual(self.hass.data["button_press_controller"], {})
