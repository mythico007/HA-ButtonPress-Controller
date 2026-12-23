"""Verify dashboard subscriptions, snapshots and entity permissions."""

import importlib.util
import sys
import types
import unittest
from unittest.mock import patch

from test_adapter import ROOT, load_adapter


def load_websocket(adapter):
    modules = {}
    for name in (
        "voluptuous",
        "homeassistant",
        "homeassistant.auth",
        "homeassistant.auth.permissions",
        "homeassistant.auth.permissions.const",
        "homeassistant.components",
        "homeassistant.components.websocket_api",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.dispatcher",
    ):
        modules[name] = types.ModuleType(name)
    modules["bpc_adapter_test"] = adapter
    modules["voluptuous"].Required = lambda name: name
    modules["homeassistant.auth.permissions.const"].POLICY_READ = "read"
    api = modules["homeassistant.components.websocket_api"]
    api.websocket_command = lambda schema: lambda func: func
    api.event_message = lambda ident, event: {"id": ident, "event": event}
    modules["homeassistant.components"].websocket_api = api
    modules["homeassistant.core"].callback = lambda func: func

    def connect(hass, signal, callback):
        hass.update = callback
        return lambda: setattr(hass, "update", None)

    modules["homeassistant.helpers.dispatcher"].async_dispatcher_connect = connect
    name = "bpc_adapter_test.websocket"
    spec = importlib.util.spec_from_file_location(name, ROOT / "websocket.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class WebsocketTests(unittest.TestCase):
    def test_subscribe_filters_entities_and_unsubscribes(self):
        adapter = load_adapter()
        module = load_websocket(adapter)
        controller = types.SimpleNamespace(
            diagnostics=lambda: {
                "device_id": "device",
                "name": "Room",
                "connected": False,
                "sequence_number": 99,
                "buttons": {
                    "event.visible": {"available": True},
                    "event.private": {"available": False},
                },
            }
        )
        hass = types.SimpleNamespace(
            data={"button_press_controller": {"entry": controller}}
        )
        permissions = types.SimpleNamespace(
            access_all_entities=lambda policy: False,
            check_entity=lambda entity, policy: entity == "event.visible",
        )
        messages = []
        results = []
        connection = types.SimpleNamespace(
            user=types.SimpleNamespace(is_admin=False, permissions=permissions),
            subscriptions={},
            send_message=messages.append,
            send_result=results.append,
        )
        module.subscribe(hass, connection, {"id": 7})
        self.assertEqual(results, [7])
        snapshot = messages[0]["event"][0]
        self.assertEqual(list(snapshot["buttons"]), ["event.visible"])
        self.assertTrue(snapshot["connected"])
        self.assertNotIn("sequence_number", snapshot)
        hass.update()
        self.assertEqual(len(messages), 2)
        connection.subscriptions.pop(7)()
        self.assertIsNone(hass.update)

    def test_trigger_buttons_are_restricted_to_administrators(self):
        adapter = load_adapter()
        module = load_websocket(adapter)
        hass = types.SimpleNamespace(
            data={
                "button_press_controller": {
                    "entry": types.SimpleNamespace(
                        diagnostics=lambda: {
                            "device_id": "device",
                            "name": "Room",
                            "connected": None,
                            "buttons": {
                                "button_1": {
                                    "available": True,
                                    "source_type": "trigger",
                                    "label": "Wall switch",
                                }
                            },
                        }
                    )
                }
            }
        )
        messages = []
        user = types.SimpleNamespace(
            is_admin=False,
            permissions=types.SimpleNamespace(
                access_all_entities=lambda policy: True,
                check_entity=lambda entity, policy: True,
            ),
        )
        connection = types.SimpleNamespace(
            user=user,
            subscriptions={},
            send_message=messages.append,
            send_result=lambda _: None,
        )
        module.subscribe(hass, connection, {"id": 8})
        self.assertEqual(messages[-1]["event"], [])
        user.is_admin = True
        hass.update()
        self.assertIsNone(messages[-1]["event"][0]["connected"])
        self.assertEqual(
            messages[-1]["event"][0]["buttons"]["button_1"]["label"], "Wall switch"
        )
