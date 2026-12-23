"""Deterministic timing tests using a virtual clock."""

import asyncio
import sys
import types
import typing
import unittest
from unittest.mock import patch

from test_adapter import T0, T1, T2, FakeResourceManager, load_adapter
from test_managed_actions import FakeScript, fake_modules
from test_sources import BusWithListen
from virtual_time import VirtualLoop


class FakeStore:
    saved: typing.ClassVar[dict] = {}

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return FakeStore.saved.get(self.key)

    def async_delay_save(self, data_func, delay):
        FakeStore.saved[self.key] = data_func()

    async def async_remove(self):
        FakeStore.saved.pop(self.key, None)


class VirtualTimeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = VirtualLoop

    async def asyncSetUp(self):
        FakeScript.log, FakeScript.behaviour = [], {}
        FakeStore.saved = {}
        self.adapter = load_adapter()
        self.bus = BusWithListen()
        self.hass = types.SimpleNamespace(
            data={},
            bus=self.bus,
            resource_manager=FakeResourceManager(),
            notifications=[],
            states=types.SimpleNamespace(get=lambda e: types.SimpleNamespace(state=T0)),
        )

    async def asyncTearDown(self):
        if "t" in self.hass.data.get("button_press_controller", {}):
            await self.adapter.async_unload_entry(self.hass, self.entry)

    async def setup(self, data, options=None, storage=False):
        self.entry = types.SimpleNamespace(
            entry_id="t",
            title="Remote",
            data={"device_id": "dev", **data},
            options=options or {},
            async_on_unload=lambda f: None,
            add_update_listener=lambda f: lambda: None,
        )
        modules = fake_modules()
        if storage:
            storage_module = types.ModuleType("homeassistant.helpers.storage")
            storage_module.Store = FakeStore
            modules["homeassistant.helpers.storage"] = storage_module
        with patch.dict(sys.modules, modules):
            await self.adapter.async_setup_entry(self.hass, self.entry)
        self.controller = self.hass.data["button_press_controller"]["t"]

    def events(self):
        return [(e[1]["button_id"], e[1]["event_type"]) for e in self.bus.events]

    def hold(self, key, value, device="dev"):
        self.bus.fire_to_listeners(
            "zwave_js_value_notification",
            {
                "command_class": 91,
                "property": "scene",
                "property_key": key,
                "value": value,
                "device_id": device,
            },
        )

    ZWAVE: typing.ClassVar[dict] = {
        "source": "zwave_js_event",
        "source_protocol": "zwave_js",
    }

    async def test_virtual_clock_does_not_wait_in_real_time(self):
        loop = asyncio.get_running_loop()
        before = loop.time()
        await asyncio.sleep(3600)
        self.assertEqual(loop.time() - before, 3600)

    async def test_fixed_count_stops_at_maximum_with_exact_interval(self):
        await self.setup(
            {**self.ZWAVE, "buttons": ["button_1"]},
            {
                "buttons": {
                    "button_1": {
                        "repeat_mode": "fixed",
                        "interval": 500,
                        "max_repeats": 3,
                    }
                }
            },
        )
        self.hold("001", "KeyHeldDown")
        await asyncio.sleep(10)
        kinds = [kind for _, kind in self.events()]
        self.assertEqual(kinds, ["long_press_start"] + ["long_press_repeat"] * 3)
        self.assertEqual(
            self.controller.buttons["button_1"].last_abort_reason, "max_repeats"
        )

    async def test_until_release_runs_until_timeout(self):
        await self.setup(
            {**self.ZWAVE, "buttons": ["button_1"]},
            {
                "timeout": 5,
                "buttons": {
                    "button_1": {"repeat_mode": "until_release", "interval": 500}
                },
            },
        )
        self.hold("001", "KeyHeldDown")
        await asyncio.sleep(10)
        repeats = [e for e in self.events() if e[1] == "long_press_repeat"]
        self.assertEqual(len(repeats), 9)
        self.assertEqual(
            self.controller.buttons["button_1"].last_abort_reason, "timeout"
        )
        self.assertNotIn("long_press_end", [kind for _, kind in self.events()])

    async def test_release_during_repetition_and_independent_buttons(self):
        await self.setup(
            {**self.ZWAVE, "buttons": ["button_1", "button_2"]},
            {
                "buttons": {
                    "button_1": {"repeat_mode": "until_release", "interval": 500},
                    "button_2": {"repeat_mode": "until_release", "interval": 1000},
                }
            },
        )
        self.hold("001", "KeyHeldDown")
        self.hold("002", "KeyHeldDown")
        await asyncio.sleep(2.25)
        self.hold("001", "KeyReleased")
        await asyncio.sleep(3)
        one = [kind for key, kind in self.events() if key == "button_1"]
        two = [kind for key, kind in self.events() if key == "button_2"]
        self.assertEqual(
            one, ["long_press_start"] + ["long_press_repeat"] * 4 + ["long_press_end"]
        )
        self.assertEqual(two[0], "long_press_start")
        self.assertEqual(len(two), 1 + 5)  # keeps repeating after button 1 is released

    async def test_repeat_interval_counts_from_action_completion(self):
        async def slow():
            await asyncio.sleep(0.8)

        FakeScript.behaviour["slow"] = slow
        await self.setup(
            {**self.ZWAVE, "buttons": ["button_1"]},
            {
                "timeout": 6,
                "buttons": {
                    "button_1": {"repeat_mode": "until_release", "interval": 500}
                },
                "action_bindings": {
                    "button_1": {"long_press_repeat": [{"action": "slow"}]}
                },
            },
        )
        self.hold("001", "KeyHeldDown")
        await asyncio.sleep(6.5)
        repeats = [item for item in FakeScript.log if item[1] == "long_press_repeat"]
        self.assertEqual([r[2] for r in repeats], [1, 2, 3, 4, 5])

    async def test_lost_release_ends_hold_when_reports_stop(self):
        await self.setup(
            {**self.ZWAVE, "buttons": ["button_1"]},
            {
                "timeout": 600,
                "buttons": {
                    "button_1": {"repeat_mode": "until_release", "interval": 500}
                },
            },
        )
        for _ in range(4):
            self.hold("001", "KeyHeldDown")
            await asyncio.sleep(0.2)
        button = self.controller.buttons["button_1"]
        await asyncio.sleep(0.7)
        self.assertEqual(button.state, "HOLDING")
        await asyncio.sleep(0.5)
        self.assertEqual(button.state, "IDLE")
        self.assertEqual(button.last_abort_reason, "release_missing")
        self.assertNotIn("long_press_end", [kind for _, kind in self.events()])
        await asyncio.sleep(5)
        self.assertEqual(self.controller._hold_watchdogs, {})

    async def test_single_hold_report_has_no_watchdog(self):
        await self.setup(
            {**self.ZWAVE, "buttons": ["button_1"]},
            {
                "timeout": 60,
                "buttons": {
                    "button_1": {"repeat_mode": "until_release", "interval": 500}
                },
            },
        )
        self.hold("001", "KeyHeldDown")
        await asyncio.sleep(30)
        self.assertEqual(self.controller.buttons["button_1"].state, "HOLDING")
        self.hold("001", "KeyReleased")
        self.assertEqual(self.events()[-1], ("button_1", "long_press_end"))

    async def test_duplicate_bus_events_within_window_are_ignored(self):
        await self.setup({**self.ZWAVE, "buttons": ["button_1"]})
        self.hold("001", "KeyPressed")
        self.hold("001", "KeyPressed")
        await asyncio.sleep(0.2)
        self.hold("001", "KeyPressed")
        self.assertEqual(len(self.events()), 2)
        self.assertEqual(self.controller.buttons["button_1"].ignored_events, 1)

    async def test_discovered_sub_buttons_survive_restart(self):
        def change(old, new, button):
            attributes = {"event_type": "single", "button": button}
            state = lambda v: types.SimpleNamespace(state=v, attributes=attributes)
            self.hass.listener(
                types.SimpleNamespace(
                    data={
                        "entity_id": "event.z2m",
                        "old_state": state(old),
                        "new_state": state(new),
                    }
                )
            )

        data = {"buttons": ["event.z2m"], "source_protocol": "mqtt"}
        await self.setup(data, storage=True)
        change(T0, T1, "up")
        await asyncio.sleep(2)
        self.assertEqual(
            FakeStore.saved["button_press_controller.t.buttons"],
            {"buttons": ["event.z2m#up"]},
        )
        await self.adapter.async_unload_entry(self.hass, self.entry)
        await self.setup(data, storage=True)
        self.assertIn("event.z2m#up", self.controller.buttons)
        change(T1, T2, "up")
        self.assertEqual(self.events()[-1], ("event.z2m#up", "single_press"))
