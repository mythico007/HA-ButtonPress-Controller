"""Event-bus sources (ZHA, Z-Wave JS), Zigbee2MQTT sub-buttons and migration."""

import asyncio
import types
import unittest

from test_adapter import T0, T1, T2, Bus, FakeResourceManager, load_adapter
from virtual_time import VirtualLoop


class BusWithListen(Bus):
    def __init__(self):
        super().__init__()
        self.handlers = []

    def async_listen(self, name, listener):
        self.handlers.append((name, listener))
        return lambda: self.handlers.remove((name, listener))

    def fire_to_listeners(self, name, data):
        for event_name, listener in list(self.handlers):
            if event_name == name:
                listener(types.SimpleNamespace(data=data))


class NormalizationTests(unittest.TestCase):
    def setUp(self):
        self.module = load_adapter().Controller.__init__.__globals__

    def test_zwave_central_scene(self):
        parse = self.module["zwave_notification"]
        base = {"command_class": 91, "property": "scene", "property_key": "002"}
        for value, gesture in (
            ("KeyPressed", "single_press"),
            ("KeyPressed2x", "double_press"),
            ("KeyPressed3x", "triple_press"),
            ("KeyHeldDown", "long_press_start"),
            ("KeyReleased", "long_press_end"),
        ):
            self.assertEqual(parse({**base, "value": value}), ("button_2", gesture))
        self.assertIsNone(parse({**base, "value": "Unknown"}))
        self.assertIsNone(parse({**base, "value": "KeyPressed", "command_class": 32}))
        self.assertIsNone(parse({**base, "value": "KeyPressed", "property_key": "x"}))

    def test_zha_commands(self):
        parse = self.module["zha_event"]
        self.assertEqual(
            parse({"command": "remote_button_short_press", "endpoint_id": 1}),
            ("button_1", "single_press"),
        )
        self.assertEqual(
            parse({"command": "2_double", "endpoint_id": 1}),
            ("button_2", "double_press"),
        )
        self.assertEqual(
            parse({"command": "button_3_hold", "endpoint_id": 1}),
            ("button_3", "long_press_start"),
        )
        self.assertEqual(
            parse({"command": "release", "endpoint_id": 2}),
            ("button_2", "long_press_end"),
        )
        self.assertIsNone(parse({"command": "move_to_level", "endpoint_id": 1}))
        self.assertIsNone(parse({"command": None}))


class SourceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = VirtualLoop

    async def asyncSetUp(self):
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

    async def setup(self, data, options=None):
        self.entry = types.SimpleNamespace(
            entry_id="t",
            title="Remote",
            data={"device_id": "dev", **data},
            options=options or {},
            async_on_unload=lambda f: None,
            add_update_listener=lambda f: lambda: None,
        )
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.controller = self.hass.data["button_press_controller"]["t"]

    def events(self):
        return [e[1] for e in self.bus.events]

    async def test_zwave_central_scene_hold_and_release(self):
        await self.setup(
            {
                "source": "zwave_js_event",
                "source_protocol": "zwave_js",
                "buttons": ["button_1", "button_2"],
            },
            {
                "buttons": {
                    "button_2": {"repeat_mode": "until_release", "interval": 100}
                }
            },
        )
        scene = {"command_class": 91, "property": "scene", "device_id": "dev"}
        send = lambda key, value, device="dev": self.bus.fire_to_listeners(
            "zwave_js_value_notification",
            {**scene, "property_key": key, "value": value, "device_id": device},
        )
        send("001", "KeyPressed")
        send("002", "KeyHeldDown", device="other")  # another device is ignored
        send("003", "KeyPressed")  # unconfigured button is ignored
        send("002", "KeyHeldDown")
        send("002", "KeyHeldDown")  # repeated hold report keeps the same hold
        await asyncio.sleep(0.25)
        send("002", "KeyReleased")
        kinds = [(e["button_id"], e["event_type"]) for e in self.events()]
        self.assertEqual(kinds[0], ("button_1", "single_press"))
        self.assertEqual(kinds.count(("button_2", "long_press_start")), 1)
        self.assertIn(("button_2", "long_press_repeat"), kinds)
        self.assertEqual(kinds[-1], ("button_2", "long_press_end"))
        self.assertEqual(self.events()[0]["source_protocol"], "zwave_js")
        self.assertIsNone(self.controller.diagnostics()["connected"])

    async def test_zha_event_and_unload_removes_listener(self):
        await self.setup(
            {"source": "zha_event", "source_protocol": "zha", "buttons": ["button_1"]}
        )
        self.bus.fire_to_listeners(
            "zha_event",
            {
                "device_id": "dev",
                "command": "remote_button_double_press",
                "endpoint_id": 1,
            },
        )
        self.assertEqual(self.events()[-1]["event_type"], "double_press")
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.assertEqual(self.bus.handlers, [])

    async def test_zigbee2mqtt_sub_buttons_are_created_lazily(self):
        await self.setup(
            {"buttons": ["event.z2m"], "source_protocol": "mqtt"},
            {"buttons": {"event.z2m#up": {"repeat_mode": "fixed", "interval": 500}}},
        )
        self.assertIn("event.z2m#up", self.controller.buttons)

        def change(old, new, event_type, button):
            attributes = {"event_type": event_type, "button": button}
            state = lambda value: types.SimpleNamespace(
                state=value, attributes=attributes
            )
            self.hass.listener(
                types.SimpleNamespace(
                    data={
                        "entity_id": "event.z2m",
                        "old_state": state(old),
                        "new_state": state(new),
                    }
                )
            )

        change(T0, T1, "single", "1")
        change(T1, T2, "double", "up")
        self.assertEqual(
            [(e["button_id"], e["event_type"]) for e in self.events()],
            [("event.z2m#1", "single_press"), ("event.z2m#up", "double_press")],
        )
        info = self.controller.diagnostics()["buttons"]
        self.assertEqual(info["event.z2m#1"]["source_entity"], "event.z2m")
        self.assertIn("event.z2m#1", self.controller.buttons)


class MigrationTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def migrate_setup(entry):
        updates = []

        def update(target, **kwargs):
            updates.append(kwargs)
            for key, value in kwargs.items():
                setattr(target, key, value)

        hass = types.SimpleNamespace(
            config_entries=types.SimpleNamespace(async_update_entry=update)
        )
        return hass

    async def test_v1_entry_gets_protocol_mode_defaults_and_converted_lights(self):
        adapter = load_adapter()
        entry = types.SimpleNamespace(
            version=1,
            data={"device_id": "d", "source": "trigger", "buttons": ["button_1"]},
            options={
                "timeout": 30,
                "action_bindings": {
                    "button_1": {"double_press": [{"action": "scene.turn_on"}]}
                },
                "light_bindings": {
                    "button_1": {
                        "single_press": {
                            "action": "turn_on",
                            "light": "light.room",
                            "light_data": {"brightness_pct": 40},
                        },
                        "double_press": {"action": "toggle", "light": "light.room"},
                        "long_press_start": {
                            "action": "dim_down",
                            "light": "light.room",
                        },
                        "long_press_end": {"action": "explode", "light": "light.room"},
                    }
                },
            },
        )
        hass = self.migrate_setup(entry)
        self.assertTrue(await adapter.async_migrate_entry(hass, entry))
        self.assertEqual(entry.version, 3)
        self.assertEqual(entry.data["source_protocol"], "trigger")
        self.assertNotIn("light_bindings", entry.options)
        self.assertEqual(entry.options["operating_mode"], "managed_actions")
        self.assertTrue(entry.options["publish_events"])
        self.assertEqual(entry.options["timeout"], 30)
        bindings = entry.options["action_bindings"]["button_1"]
        self.assertEqual(
            bindings["single_press"],
            [
                {
                    "action": "light.turn_on",
                    "target": {"entity_id": "light.room"},
                    "data": {"brightness_pct": 40},
                }
            ],
        )
        self.assertEqual(bindings["double_press"], [{"action": "scene.turn_on"}])
        dim = [
            {
                "action": "light.turn_on",
                "target": {"entity_id": "light.room"},
                "data": {"brightness_step_pct": -10},
            }
        ]
        self.assertEqual(bindings["long_press_start"], dim)
        self.assertEqual(bindings["long_press_repeat"], dim)
        self.assertNotIn("long_press_end", bindings)
        entry.version = 4
        self.assertFalse(await adapter.async_migrate_entry(hass, entry))
