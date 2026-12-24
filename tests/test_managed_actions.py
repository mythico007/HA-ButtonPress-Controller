"""Managed Actions, Event Only mode and action execution semantics."""

import asyncio
import sys
import types
import typing
import unittest
from unittest.mock import patch

from test_adapter import T0, T1, T2, Bus, FakeResourceManager, load_adapter
from virtual_time import VirtualLoop


class FakeScript:
    """Stand-in for homeassistant.helpers.script.Script."""

    log: typing.ClassVar[list] = []
    behaviour: typing.ClassVar[dict] = {}

    def __init__(self, hass, sequence, name, domain, **kwargs):
        self.sequence = sequence

    async def async_run(self, variables):
        kind = self.sequence[0]["action"]
        event = variables["button_press"]
        FakeScript.log.append((kind, event["event_type"], event["repeat_count"]))
        await FakeScript.behaviour.get(kind, lambda: asyncio.sleep(0))()


def fake_modules():
    names = (
        "homeassistant",
        "homeassistant.helpers",
        "homeassistant.exceptions",
        "homeassistant.helpers.config_validation",
        "homeassistant.helpers.script",
        "voluptuous",
    )
    modules = {name: types.ModuleType(name) for name in names}
    modules["homeassistant.exceptions"].ConfigEntryNotReady = type(
        "ConfigEntryNotReady", (Exception,), {}
    )
    modules["homeassistant.exceptions"].HomeAssistantError = type(
        "HomeAssistantError", (Exception,), {}
    )
    modules["voluptuous"].Invalid = type("Invalid", (Exception,), {})
    cv = modules["homeassistant.helpers.config_validation"]
    cv.SCRIPT_SCHEMA = lambda value: value
    modules["homeassistant.helpers"].config_validation = cv

    async def validate(hass, actions):
        return actions

    script = modules["homeassistant.helpers.script"]
    script.Script = FakeScript
    script.async_validate_actions_config = validate
    return modules


class ManagedActionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = VirtualLoop

    async def asyncSetUp(self):
        FakeScript.log, FakeScript.behaviour = [], {}
        self.adapter = load_adapter()
        self.bus = Bus()
        self.missing = {"light.gone"}
        self.hass = types.SimpleNamespace(
            data={},
            bus=self.bus,
            resource_manager=FakeResourceManager(),
            notifications=[],
            states=types.SimpleNamespace(
                get=lambda entity: (
                    None if entity in self.missing else types.SimpleNamespace(state=T0)
                )
            ),
        )
        self.entry = types.SimpleNamespace(
            entry_id="test",
            title="Test device",
            data={
                "device_id": "device",
                "buttons": ["event.one", "event.two"],
                "source_protocol": "zha",
            },
            options={},
            async_on_unload=lambda f: None,
            add_update_listener=lambda f: lambda: None,
        )

    async def asyncTearDown(self):
        if "test" in self.hass.data.get("button_press_controller", {}):
            await self.adapter.async_unload_entry(self.hass, self.entry)

    async def setup(self, **options):
        self.entry.options = options
        with patch.dict(sys.modules, fake_modules()):
            await self.adapter.async_setup_entry(self.hass, self.entry)
        self.controller = self.hass.data["button_press_controller"]["test"]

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

    @staticmethod
    def bind(**gestures):
        return {
            "event.one": {
                g: [{"action": a} for a in acts] for g, acts in gestures.items()
            }
        }

    async def settle(self):
        for _ in range(5):
            await asyncio.sleep(0)

    async def test_managed_action_runs_and_event_carries_protocol(self):
        await self.setup(action_bindings=self.bind(single_press=["light.turn_on"]))
        self.change("event.one", T0, T1, "multi_press_1")
        await self.settle()
        self.assertEqual(FakeScript.log, [("light.turn_on", "single_press", 0)])
        self.assertEqual(self.bus.events[-1][1]["source_protocol"], "zha")
        info = self.controller.diagnostics()["buttons"]["event.one"]
        self.assertEqual(info["last_action"], "single_press")
        self.assertEqual(info["last_action_result"], "ok")

    async def test_event_only_publishes_but_never_runs_actions(self):
        await self.setup(
            operating_mode="event_only",
            action_bindings=self.bind(single_press=["light.turn_on"]),
        )
        self.change("event.one", T0, T1, "multi_press_1")
        await self.settle()
        self.assertEqual(self.bus.events[-1][1]["event_type"], "single_press")
        self.assertEqual(FakeScript.log, [])

    async def test_publication_can_be_disabled_while_actions_still_run(self):
        await self.setup(
            publish_events=False,
            action_bindings=self.bind(single_press=["light.turn_on"]),
        )
        self.change("event.one", T0, T1, "multi_press_1")
        await self.settle()
        self.assertEqual(self.bus.events, [])
        self.assertEqual(len(FakeScript.log), 1)
        self.assertEqual(self.controller.sequence, 1)

    async def test_failed_action_is_recorded_and_does_not_block_other_buttons(self):
        async def fail():
            raise RuntimeError("boom")

        FakeScript.behaviour["bad"] = fail
        await self.setup(
            action_bindings={
                "event.one": {"single_press": [{"action": "bad"}]},
                "event.two": {"single_press": [{"action": "good"}]},
            }
        )
        with self.assertLogs(level="ERROR"):
            self.change("event.one", T0, T1, "multi_press_1")
            self.change("event.two", T0, T1, "multi_press_1")
            await self.settle()
        buttons = self.controller.diagnostics()["buttons"]
        self.assertEqual(
            buttons["event.one"]["last_action_result"], "error: RuntimeError"
        )
        self.assertEqual(buttons["event.two"]["last_action_result"], "ok")

    async def test_missing_target_entity_skips_action(self):
        self.entry.options = {}
        await self.setup(
            action_bindings={
                "event.one": {
                    "single_press": [
                        {
                            "action": "light.turn_on",
                            "target": {"entity_id": "light.gone"},
                        }
                    ]
                }
            }
        )
        with self.assertLogs(level="WARNING"):
            self.change("event.one", T0, T1, "multi_press_1")
            await self.settle()
        self.assertEqual(FakeScript.log, [])
        result = self.controller.diagnostics()["buttons"]["event.one"][
            "last_action_result"
        ]
        self.assertEqual(result, "error: missing entity light.gone")

    async def test_repeat_interval_is_measured_after_action_completion(self):
        async def slow():
            await asyncio.sleep(0.08)

        FakeScript.behaviour["slow"] = slow
        await self.setup(
            buttons={"event.one": {"repeat_mode": "until_release", "interval": 20}},
            action_bindings=self.bind(long_press_repeat=["slow"]),
        )
        self.controller.buttons["event.one"].settings = self.adapter.Settings(
            mode="until_release", interval=0.02, timeout=5
        )
        self.change("event.one", T0, T1, "long_press")
        await asyncio.sleep(0.5)
        self.change("event.one", T1, T2, "long_release")
        repeats = [item for item in FakeScript.log if item[1] == "long_press_repeat"]
        # Without waiting for completion ~25 repeats would be emitted in 0.5 s.
        self.assertLessEqual(len(repeats), 5)
        self.assertGreaterEqual(len(repeats), 2)
        self.assertEqual([r[2] for r in repeats], list(range(1, len(repeats) + 1)))

    async def test_unload_cancels_running_action_without_orphans(self):
        started = asyncio.Event()

        async def hang():
            started.set()
            await asyncio.Event().wait()

        FakeScript.behaviour["hang"] = hang
        await self.setup(action_bindings=self.bind(single_press=["hang"]))
        self.change("event.one", T0, T1, "multi_press_1")
        await started.wait()
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.assertEqual(self.controller.dispatcher._tasks, set())
        self.assertEqual(
            self.controller.dispatcher.records["event.one"]["last_action_result"],
            "cancelled",
        )

    async def test_light_effect_repeats_and_stops_on_release(self):
        helpers = fake_modules()
        vol = helpers["voluptuous"]
        vol.Schema = lambda value: value
        vol.Required = vol.Optional = lambda name: name
        vol.All = lambda *args: args
        vol.Coerce = vol.Range = vol.In = vol.Length = lambda *args, **kwargs: None
        registered, calls = {}, []

        class Services:
            def async_register(self, domain, name, handler, **kwargs):
                registered[(domain, name)] = handler

            async def async_call(self, domain, name, data, **kwargs):
                calls.append((domain, name, data))

        class EffectScript:
            def __init__(self, hass, sequence, *args, **kwargs):
                self.sequence = sequence

            async def async_run(self, variables):
                event = variables["button_press"]
                data = self.sequence[0]["data"].copy()
                for key, event_key in (
                    ("source_id", "device_id"), ("button_id", "button_id"),
                    ("hold_id", "hold_id"), ("repeat", "repeat_count"),
                ):
                    data[key] = event[event_key]
                await registered[("button_press_controller", "light_effect")](
                    types.SimpleNamespace(data=data)
                )

        light = types.SimpleNamespace(
            state="on",
            attributes={"supported_color_modes": ["hs"], "brightness": 100, "hs_color": [0, 100]},
        )
        self.hass.services = Services()
        self.hass.states.get = lambda entity: (
            light if entity == "light.room" else types.SimpleNamespace(state=T0)
        )
        helpers["homeassistant.helpers.script"].Script = EffectScript
        effect = self.adapter.ActionDispatcher.dispatch.__globals__["predefined_actions"](
            "light", "light.room", "color_wheel",
            {"effect_brightness_step": -10, "steps": 4},
        )
        self.entry.options = {
            "action_bindings": {"event.one": {"long_press_repeat": effect}},
        }
        with patch.dict(sys.modules, helpers):
            self.adapter.register_light_effect(self.hass)
            await self.adapter.async_setup_entry(self.hass, self.entry)
        self.controller = self.hass.data["button_press_controller"]["test"]
        self.controller.buttons["event.one"].settings = self.adapter.Settings(
            mode="until_release", interval=0.1, timeout=5
        )
        self.change("event.one", T0, T1, "long_press")
        await asyncio.sleep(0.35)
        self.change("event.one", T1, T2, "long_release")
        await self.settle()
        count = len(calls)
        await asyncio.sleep(0.3)
        self.assertGreaterEqual(count, 2)
        self.assertEqual(len(calls), count)
        self.assertEqual(calls[0][:2], ("light", "turn_on"))
        self.assertEqual(calls[0][2]["hs_color"], (90, 100))
        self.assertGreater(calls[0][2]["brightness"], calls[1][2]["brightness"])


class PredefinedActionTests(unittest.TestCase):
    def test_compile_light_switch_scene_script(self):
        compile_ = load_adapter().ActionDispatcher.dispatch.__globals__[
            "predefined_actions"
        ]
        self.assertEqual(
            compile_(
                "light",
                "light.a",
                "set_brightness",
                {"brightness_pct": 50, "transition": 2},
            ),
            [
                {
                    "action": "light.turn_on",
                    "target": {"entity_id": "light.a"},
                    "data": {"brightness_pct": 50, "transition": 2},
                }
            ],
        )
        self.assertEqual(
            compile_("light", "light.a", "decrease_brightness", {"brightness_step": 5})[
                0
            ]["data"],
            {"brightness_step_pct": -5},
        )
        self.assertEqual(
            compile_("light", "light.a", "set_color_temp", {"color_temp_kelvin": 3000})[
                0
            ]["data"],
            {"color_temp_kelvin": 3000},
        )
        self.assertEqual(
            compile_("light", "light.a", "toggle")[0]["action"], "light.toggle"
        )
        self.assertEqual(
            compile_("switch", "switch.a", "turn_off")[0]["action"], "switch.turn_off"
        )
        self.assertEqual(compile_("scene", "scene.a")[0]["action"], "scene.turn_on")
        self.assertEqual(compile_("script", "script.a")[0]["action"], "script.turn_on")
        with self.assertRaises(ValueError):
            compile_("light", "light.a", "explode")
