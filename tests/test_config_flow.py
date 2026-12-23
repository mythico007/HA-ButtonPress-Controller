"""Exercise source selection and trigger configuration without Home Assistant."""

import importlib.util
import sys
import types
import unittest
from unittest.mock import patch

from test_adapter import ROOT, load_adapter


def load_flow():
    adapter = load_adapter()
    modules = {}
    for name in (
        "voluptuous",
        "homeassistant",
        "homeassistant.config_entries",
        "homeassistant.exceptions",
        "homeassistant.helpers",
        "homeassistant.helpers.device_registry",
        "homeassistant.helpers.entity_registry",
        "homeassistant.helpers.selector",
        "homeassistant.helpers.config_validation",
        "homeassistant.helpers.script",
        "homeassistant.helpers.trigger",
    ):
        modules[name] = types.ModuleType(name)
    vol = modules["voluptuous"]
    vol.Invalid = type("Invalid", (Exception,), {})

    class Marker(str):
        def __new__(cls, name, **kwargs):
            marker = super().__new__(cls, name)
            marker.metadata = kwargs
            return marker

    vol.Required = vol.Optional = Marker
    vol.Schema = lambda value: value
    vol.All = lambda *values: values
    vol.Coerce = vol.Range = lambda *args, **kwargs: None
    modules["homeassistant.exceptions"].HomeAssistantError = type(
        "HomeAssistantError", (Exception,), {}
    )

    class Flow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

        async def async_set_unique_id(self, value):
            self.unique_id = value

        def _abort_if_unique_id_configured(self):
            pass

        def async_show_form(self, **kwargs):
            return {"type": "form", **kwargs}

        def async_create_entry(self, **kwargs):
            return {"type": "create_entry", **kwargs}

    entries = modules["homeassistant.config_entries"]
    entries.ConfigFlow = entries.OptionsFlow = Flow
    modules["homeassistant"].config_entries = entries
    helpers = modules["homeassistant.helpers"]
    device = modules["homeassistant.helpers.device_registry"]
    entity = modules["homeassistant.helpers.entity_registry"]
    selectors = modules["homeassistant.helpers.selector"]
    device.async_get = lambda hass: types.SimpleNamespace(
        async_get=lambda ident: (
            types.SimpleNamespace(name_by_user=None, name="Remote")
            if ident == "device"
            else None
        )
    )
    entity.async_get = lambda hass: None
    entity.async_entries_for_device = lambda registry, ident: [
        types.SimpleNamespace(
            domain="event", platform="zha", disabled=False, entity_id="event.zigbee"
        )
    ]
    for name in (
        "ActionSelector",
        "ColorRGBSelector",
        "DeviceSelector",
        "EntitySelector",
        "SelectSelector",
        "TriggerSelector",
    ):
        setattr(selectors, name, lambda *args, **kwargs: object())
    selectors.SelectSelectorConfig = lambda **kwargs: kwargs
    selectors.EntitySelectorConfig = lambda **kwargs: kwargs
    selectors.SelectSelectorMode = types.SimpleNamespace(
        DROPDOWN="dropdown", LIST="list"
    )
    helpers.device_registry = device
    helpers.entity_registry = entity
    helpers.selector = selectors

    async def validate(hass, triggers):
        if any(trigger.get("bad") for trigger in triggers):
            raise vol.Invalid("invalid")
        return triggers

    modules["homeassistant.helpers.trigger"].async_validate_trigger_config = validate
    modules["homeassistant.helpers.config_validation"].SCRIPT_SCHEMA = lambda x: x

    async def validate_actions(hass, actions):
        if not isinstance(actions, list) or any(
            action.get("bad") for action in actions
        ):
            raise vol.Invalid("invalid")
        return actions

    modules[
        "homeassistant.helpers.script"
    ].async_validate_actions_config = validate_actions
    modules["bpc_adapter_test"] = adapter
    name = "bpc_adapter_test.config_flow"
    spec = importlib.util.spec_from_file_location(name, ROOT / "config_flow.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


class FlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_trigger_setup_multiple_buttons_and_validation(self):
        module = load_flow()
        flow = module.ButtonPressConfigFlow()
        flow.hass = object()
        result = await flow.async_step_user(
            {"device_id": "device", "source": "trigger"}
        )
        self.assertEqual(result["step_id"], "trigger_count")
        await flow.async_step_trigger_count({"button_count": 2})
        result = await flow.async_step_trigger_button(
            {"button_name": "Left", "single_press": []}
        )
        self.assertEqual(result["errors"]["base"], "invalid_triggers")
        result = await flow.async_step_trigger_button(
            {"button_name": "Left", "single_press": [{"platform": "event"}]}
        )
        self.assertEqual(result["step_id"], "trigger_button")
        result = await flow.async_step_trigger_button(
            {"button_name": "Right", "long_press_start": [{"platform": "device"}]}
        )
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["buttons"], ["button_1", "button_2"])
        self.assertEqual(result["data"]["triggers"]["button_2"]["button_name"], "Right")

    async def test_virtual_trigger_source_without_registered_device(self):
        module = load_flow()
        flow = module.ButtonPressConfigFlow()
        flow.hass = object()
        result = await flow.async_step_user({"source": "trigger", "name": "Virtual"})
        self.assertEqual(result["step_id"], "trigger_count")
        await flow.async_step_trigger_count({"button_count": 1})
        result = await flow.async_step_trigger_button(
            {"button_name": "A", "single_press": [{"platform": "state"}]}
        )
        self.assertTrue(result["data"]["device_id"].startswith("virtual_"))
        self.assertEqual(result["title"], "Virtual")
        result = await flow.async_step_user({"source": "entity"})
        self.assertEqual(result["errors"]["base"], "device_or_name_required")

    async def test_non_matter_event_entity_and_invalid_trigger(self):
        module = load_flow()
        flow = module.ButtonPressConfigFlow()
        flow.hass = object()
        result = await flow.async_step_user({"device_id": "device", "source": "entity"})
        self.assertEqual(result["step_id"], "buttons")
        result = await flow.async_step_buttons({"buttons": ["event.zigbee"]})
        self.assertEqual(result["data"]["buttons"], ["event.zigbee"])
        self.assertFalse(
            await module._validate_triggers(
                flow.hass, {"button_name": "A", "single_press": [{"bad": True}]}
            )
        )
        self.assertFalse(
            await module._validate_triggers(
                flow.hass,
                {
                    "button_name": "A",
                    "single_press": [
                        {
                            "platform": "event",
                            "event_type": "button_press_controller_event",
                        }
                    ],
                },
            )
        )

    async def test_options_preserve_other_buttons(self):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        flow.hass = object()
        flow.config_entry = types.SimpleNamespace(
            data={
                "source": "trigger",
                "device_id": "device",
                "buttons": ["button_1", "button_2"],
                "triggers": {
                    "button_1": {
                        "button_name": "A",
                        "single_press": [{"platform": "event"}],
                    },
                    "button_2": {
                        "button_name": "B",
                        "single_press": [{"platform": "device"}],
                    },
                },
            },
            options={},
        )
        form = await flow.async_step_init({"timeout": 30, "button": "button_1"})
        self.assertEqual(form["description_placeholders"]["device_id"], "device")
        self.assertEqual(form["description_placeholders"]["button_id"], "button_1")
        result = await flow.async_step_button(
            {
                "repeat_mode": "fixed",
                "interval": 500,
                "max_repeats": 3,
                "button_name": "New",
                "single_press": [{"platform": "state"}],
            }
        )
        self.assertEqual(result["data"]["triggers"]["button_1"]["button_name"], "New")
        self.assertEqual(result["data"]["triggers"]["button_2"]["button_name"], "B")

    async def test_options_detect_one_new_button_press(self):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        buttons = {
            "event.one": types.SimpleNamespace(last_event_time=None),
            "event.two": types.SimpleNamespace(last_event_time="earlier"),
        }
        controller = types.SimpleNamespace(buttons=buttons)
        flow.hass = types.SimpleNamespace(data={module.DOMAIN: {"entry": controller}})
        flow.config_entry = types.SimpleNamespace(
            entry_id="entry",
            data={"device_id": "device", "buttons": list(buttons)},
            options={},
        )
        form = await flow.async_step_init()
        self.assertIn("<svg ", form["description_placeholders"]["layout"])
        result = await flow.async_step_init({"timeout": 30, "detect_button": True})
        self.assertEqual(result["errors"]["base"], "no_button_detected")
        buttons["event.two"].last_event_time = "later"
        result = await flow.async_step_init({"timeout": 30, "detect_button": True})
        self.assertEqual(result["step_id"], "init")
        fields = {str(key): key for key in result["data_schema"]}
        self.assertEqual(fields["button"].metadata["default"], "event.two")
        self.assertEqual(fields["timeout"].metadata["default"], 30)
        self.assertFalse(fields["detect_button"].metadata["default"])
        result = await flow.async_step_init({"timeout": 30, "button": "event.one"})
        self.assertEqual(result["step_id"], "button")
        self.assertEqual(result["description_placeholders"]["button"], "01 · event.one")

    async def test_detection_rejects_multiple_presses_and_controller_reload(self):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        buttons = {
            "event.one": types.SimpleNamespace(last_event_time=None),
            "event.two": types.SimpleNamespace(last_event_time=None),
        }
        controller = types.SimpleNamespace(buttons=buttons)
        flow.hass = types.SimpleNamespace(data={module.DOMAIN: {"entry": controller}})
        flow.config_entry = types.SimpleNamespace(
            entry_id="entry",
            data={"device_id": "device", "buttons": list(buttons)},
            options={},
        )
        await flow.async_step_init()
        buttons["event.one"].last_event_time = "first"
        buttons["event.two"].last_event_time = "second"
        result = await flow.async_step_init({"timeout": 30, "detect_button": True})
        self.assertEqual(result["errors"]["base"], "multiple_buttons_detected")
        flow.hass.data[module.DOMAIN]["entry"] = types.SimpleNamespace(buttons=buttons)
        result = await flow.async_step_init({"timeout": 30, "detect_button": True})
        self.assertEqual(result["errors"]["base"], "button_detection_unavailable")
        buttons["event.one"].last_event_time = "third"
        result = await flow.async_step_init({"timeout": 30, "detect_button": True})
        self.assertEqual(result["step_id"], "init")
        fields = {str(key): key for key in result["data_schema"]}
        self.assertEqual(fields["button"].metadata["default"], "event.one")
        result = await flow.async_step_init({"timeout": 30, "button": "event.one"})
        self.assertEqual(result["step_id"], "button")
        self.assertEqual(result["description_placeholders"]["button"], "01 · event.one")

    async def test_configure_and_remove_direct_light_without_losing_other_bindings(
        self,
    ):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        flow.hass = types.SimpleNamespace(
            states=types.SimpleNamespace(
                get=lambda entity_id: object() if entity_id == "light.test" else None
            )
        )
        flow.config_entry = types.SimpleNamespace(
            data={"device_id": "device", "buttons": ["event.one", "event.two"]},
            options={
                "light_bindings": {
                    "event.two": {
                        "single_press": {"action": "turn_on", "light": "light.other"}
                    }
                }
            },
        )
        await flow.async_step_init({"timeout": 30, "button": "event.one"})
        result = await flow.async_step_button(
            {
                "repeat_mode": "fixed",
                "interval": 500,
                "max_repeats": 3,
                "configure_light": True,
            }
        )
        self.assertEqual(result["step_id"], "light_gesture")
        result = await flow.async_step_light_gesture({"gesture": "long_press_start"})
        self.assertEqual(result["step_id"], "light_action")
        result = await flow.async_step_light_action({"action": "dim_up"})
        self.assertEqual(result["errors"]["base"], "invalid_light")
        result = await flow.async_step_light_action(
            {"action": "dim_up", "light": "light.test"}
        )
        options = result["data"]
        self.assertEqual(
            options["light_bindings"]["event.one"]["long_press_start"],
            {"action": "dim_up", "light": "light.test"},
        )
        self.assertIn("event.two", options["light_bindings"])
        flow.config_entry.options = options
        await flow.async_step_init({"timeout": 30, "button": "event.one"})
        await flow.async_step_button(
            {
                "repeat_mode": "fixed",
                "interval": 500,
                "max_repeats": 3,
                "configure_light": True,
            }
        )
        await flow.async_step_light_gesture({"gesture": "long_press_start"})
        result = await flow.async_step_light_action({"action": "none"})
        self.assertNotIn("event.one", result["data"]["light_bindings"])
        self.assertIn("event.two", result["data"]["light_bindings"])

    async def test_light_parameters_and_actions_are_independently_configurable(self):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        flow.hass = types.SimpleNamespace(
            states=types.SimpleNamespace(get=lambda entity_id: object())
        )
        flow.config_entry = types.SimpleNamespace(
            data={"device_id": "device", "buttons": ["event.one"]}, options={}
        )
        await flow.async_step_init({"timeout": 30, "button": "event.one"})
        settings = {"repeat_mode": "fixed", "interval": 500, "max_repeats": 3}
        await flow.async_step_button({**settings, "configure_light": True})
        await flow.async_step_light_gesture({"gesture": "single_press"})
        result = await flow.async_step_light_action(
            {"action": "turn_on", "light": "light.test", "configure_parameters": True}
        )
        self.assertEqual(result["step_id"], "light_parameters")
        result = await flow.async_step_light_parameters(
            {"color_mode": "rgb_color", "brightness_pct": 45, "rgb_color": [1, 2, 3]}
        )
        self.assertEqual(
            result["data"]["light_bindings"]["event.one"]["single_press"]["light_data"],
            {"brightness_pct": 45, "rgb_color": [1, 2, 3]},
        )
        flow.config_entry.options = result["data"]
        await flow.async_step_init({"timeout": 30, "button": "event.one"})
        await flow.async_step_button({**settings, "configure_actions": True})
        await flow.async_step_actions_gesture({"gesture": "long_press_repeat"})
        result = await flow.async_step_actions({"actions": [{"bad": True}]})
        self.assertEqual(result["errors"]["base"], "invalid_actions")
        actions = [{"action": "scene.turn_on", "target": {"entity_id": "scene.room"}}]
        result = await flow.async_step_actions({"actions": actions})
        self.assertEqual(
            result["data"]["action_bindings"]["event.one"]["long_press_repeat"], actions
        )
        self.assertIn("single_press", result["data"]["light_bindings"]["event.one"])
        flow.config_entry.options = result["data"]
        await flow.async_step_init({"timeout": 30, "button": "event.one"})
        await flow.async_step_button({**settings, "configure_actions": True})
        await flow.async_step_actions_gesture({"gesture": "long_press_repeat"})
        result = await flow.async_step_actions({"actions": []})
        self.assertEqual(result["data"]["action_bindings"], {})
        self.assertIn("event.one", result["data"]["light_bindings"])

    async def test_light_parameter_color_switch_and_reset(self):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        flow._button_id = "event.one"
        flow._gesture = "single_press"
        flow._pending_options = {
            "light_bindings": {
                "event.one": {
                    "single_press": {
                        "action": "turn_on",
                        "light": "light.test",
                        "light_data": {"rgb_color": [10, 20, 30], "brightness_pct": 25},
                    }
                }
            }
        }
        result = await flow.async_step_light_parameters(
            {"color_mode": "color_temp_kelvin"}
        )
        self.assertEqual(result["errors"]["base"], "color_value_required")
        result = await flow.async_step_light_parameters(
            {
                "color_mode": "color_temp_kelvin",
                "rgb_color": [10, 20, 30],
                "color_temp_kelvin": 3000,
                "brightness_pct": 25,
            }
        )
        self.assertEqual(
            result["data"]["light_bindings"]["event.one"]["single_press"]["light_data"],
            {"color_temp_kelvin": 3000, "brightness_pct": 25},
        )
        result = await flow.async_step_light_parameters({"clear_parameters": True})
        self.assertEqual(
            result["data"]["light_bindings"]["event.one"]["single_press"]["light_data"],
            {},
        )
