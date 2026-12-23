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
        "homeassistant.helpers.trigger",
    ):
        modules[name] = types.ModuleType(name)
    vol = modules["voluptuous"]
    vol.Invalid = type("Invalid", (Exception,), {})
    vol.Required = vol.Optional = lambda name, **kwargs: name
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
    for name in ("DeviceSelector", "SelectSelector", "TriggerSelector"):
        setattr(selectors, name, lambda *args, **kwargs: object())
    selectors.SelectSelectorConfig = lambda **kwargs: kwargs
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
        await flow.async_step_init({"timeout": 30, "button": "button_1"})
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
