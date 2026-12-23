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
        self.assertEqual(controller.diagnostics()["buttons"]["event.one"]["number"], 1)
        self.assertEqual(controller.diagnostics()["buttons"]["event.two"]["number"], 2)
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

    async def test_direct_light_action_preserves_event_bus(self):
        calls = []

        async def service(domain, action, data, **kwargs):
            calls.append((domain, action, data, kwargs))

        self.hass.services = types.SimpleNamespace(async_call=service)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["light_bindings"] = {
            "event.one": {"single_press": {"action": "toggle", "light": "light.room"}}
        }
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.change("event.one", T0, T1, "multi_press_1")
        await asyncio.sleep(0)
        self.assertEqual(self.bus.events[-1][1]["event_type"], "single_press")
        self.assertEqual(
            calls,
            [("light", "toggle", {"entity_id": "light.room"}, {"blocking": True})],
        )

    async def test_direct_light_passes_selected_turn_on_parameters(self):
        calls = []

        async def service(domain, action, data, **kwargs):
            calls.append((domain, action, data))

        self.hass.services = types.SimpleNamespace(async_call=service)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["light_bindings"] = {
            "event.one": {
                "single_press": {
                    "action": "turn_on",
                    "light": "light.room",
                    "light_data": {
                        "brightness_pct": 45,
                        "rgb_color": [1, 2, 3],
                        "transition": 2,
                    },
                }
            }
        }
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.change("event.one", T0, T1, "multi_press_1")
        await asyncio.sleep(0)
        self.assertEqual(
            calls,
            [
                (
                    "light",
                    "turn_on",
                    {
                        "entity_id": "light.room",
                        "brightness_pct": 45,
                        "rgb_color": [1, 2, 3],
                        "transition": 2,
                    },
                )
            ],
        )

    async def test_action_sequences_run_and_release_cancels_hold(self):
        calls = []
        started = asyncio.Event()
        cancelled = asyncio.Event()

        class FakeScript:
            def __init__(self, hass, sequence, name, domain, **kwargs):
                self.sequence = sequence

            async def async_run(self, variables):
                kind = self.sequence[0]["action"]
                calls.append((kind, variables["button_press"]["event_type"]))
                if kind == "hold":
                    started.set()
                    try:
                        await asyncio.Event().wait()
                    except asyncio.CancelledError:
                        cancelled.set()
                        raise

        async def validate(hass, actions):
            return actions

        modules = {
            name: types.ModuleType(name)
            for name in (
                "homeassistant",
                "homeassistant.helpers",
                "homeassistant.exceptions",
                "homeassistant.helpers.config_validation",
                "homeassistant.helpers.script",
                "voluptuous",
            )
        }
        modules["homeassistant.exceptions"].ConfigEntryNotReady = type(
            "ConfigEntryNotReady", (Exception,), {}
        )
        modules["homeassistant.exceptions"].HomeAssistantError = type(
            "HomeAssistantError", (Exception,), {}
        )
        modules["voluptuous"].Invalid = type("Invalid", (Exception,), {})
        modules["homeassistant.helpers.config_validation"].SCRIPT_SCHEMA = lambda x: x
        modules["homeassistant.helpers"].config_validation = modules[
            "homeassistant.helpers.config_validation"
        ]
        modules["homeassistant.helpers.script"].Script = FakeScript
        modules["homeassistant.helpers.script"].async_validate_actions_config = validate
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["action_bindings"] = {
            "event.one": {
                "long_press_start": [{"action": "hold"}],
                "long_press_repeat": [{"action": "repeat"}],
                "long_press_end": [{"action": "release"}],
            }
        }
        with patch.dict(sys.modules, modules):
            await self.adapter.async_setup_entry(self.hass, self.entry)
        self.change("event.one", T0, T1, "long_press")
        await started.wait()
        await asyncio.sleep(0.03)
        self.assertEqual(calls, [("hold", "long_press_start")])
        self.change("event.one", T1, T2, "long_release")
        await cancelled.wait()
        await asyncio.sleep(0)
        self.assertEqual(calls[-1], ("release", "long_press_end"))
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options.pop("action_bindings")
        await self.adapter.async_setup_entry(self.hass, self.entry)

    async def test_repeat_sequence_runs_and_unload_cancels_it(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()

        class FakeScript:
            async def async_run(self, variables):
                self.event = variables["button_press"]
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()

        script = FakeScript()
        controller = self.hass.data["button_press_controller"]["test"]
        controller._scripts[("event.one", "long_press_repeat")] = script
        self.change("event.one", T0, T1, "long_press")
        await asyncio.wait_for(started.wait(), 1)
        self.assertEqual(script.event["event_type"], "long_press_repeat")
        self.assertEqual(script.event["repeat_count"], 1)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.assertTrue(cancelled.is_set())
        await self.adapter.async_setup_entry(self.hass, self.entry)

    async def test_direct_dimming_stops_after_release(self):
        calls = []

        async def service(domain, action, data, **kwargs):
            calls.append((domain, action, data))

        self.hass.services = types.SimpleNamespace(async_call=service)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["light_bindings"] = {
            "event.one": {
                "long_press_start": {"action": "dim_down", "light": "light.room"}
            }
        }
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.change("event.one", T0, T1, "long_press")
        await asyncio.sleep(0.035)
        self.change("event.one", T1, T2, "long_release")
        await asyncio.sleep(0)
        count = len(calls)
        await asyncio.sleep(0.03)
        self.assertGreaterEqual(count, 2)
        self.assertEqual(len(calls), count)
        self.assertTrue(
            all(
                call
                == (
                    "light",
                    "turn_on",
                    {"entity_id": "light.room", "brightness_step_pct": -10},
                )
                for call in calls
            )
        )

    async def test_unload_cancels_pending_direct_actions(self):
        started = asyncio.Event()
        calls = []

        async def service(domain, action, data, **kwargs):
            calls.append(action)
            started.set()
            await asyncio.Event().wait()

        self.hass.services = types.SimpleNamespace(async_call=service)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["light_bindings"] = {
            "event.one": {
                "single_press": {"action": "turn_on", "light": "light.room"},
                "double_press": {"action": "turn_off", "light": "light.room"},
            }
        }
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.change("event.one", T0, T1, "multi_press_1")
        await started.wait()
        self.change("event.one", T1, T2, "multi_press_2")
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.assertEqual(calls, ["turn_on"])
        await self.adapter.async_setup_entry(self.hass, self.entry)

    async def test_slow_dimming_does_not_queue_repeats_after_release(self):
        started = asyncio.Event()
        finish = asyncio.Event()
        calls = []

        async def service(domain, action, data, **kwargs):
            calls.append(action)
            started.set()
            await finish.wait()

        self.hass.services = types.SimpleNamespace(async_call=service)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["light_bindings"] = {
            "event.one": {
                "long_press_start": {"action": "dim_up", "light": "light.room"}
            }
        }
        await self.adapter.async_setup_entry(self.hass, self.entry)
        self.change("event.one", T0, T1, "long_press")
        await started.wait()
        await asyncio.sleep(0.035)
        self.change("event.one", T1, T2, "long_release")
        finish.set()
        await asyncio.sleep(0.03)
        self.assertEqual(calls, ["turn_on"])

    async def test_light_service_error_is_logged_and_next_action_runs(self):
        calls = []

        async def service(domain, action, data, **kwargs):
            calls.append(action)
            if len(calls) == 1:
                raise RuntimeError("service failed")

        self.hass.services = types.SimpleNamespace(async_call=service)
        await self.adapter.async_unload_entry(self.hass, self.entry)
        self.entry.options["light_bindings"] = {
            "event.one": {
                "single_press": {"action": "turn_on", "light": "light.room"},
                "double_press": {"action": "turn_off", "light": "light.room"},
            }
        }
        await self.adapter.async_setup_entry(self.hass, self.entry)
        with self.assertLogs("bpc_adapter_test", level="ERROR") as logged:
            self.change("event.one", T0, T1, "multi_press_1")
            self.change("event.one", T1, T2, "multi_press_2")
            await asyncio.sleep(0)
        self.assertEqual(calls, ["turn_on", "turn_off"])
        self.assertIn("service failed", "\n".join(logged.output))
