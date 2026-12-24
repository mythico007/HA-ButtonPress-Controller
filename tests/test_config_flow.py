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
    selectors.SelectSelector = lambda config: types.SimpleNamespace(config=config)
    selectors.NumberSelector = lambda config: types.SimpleNamespace(config=config)
    selectors.SelectSelectorConfig = lambda **kwargs: kwargs
    selectors.NumberSelectorConfig = lambda **kwargs: kwargs
    selectors.EntitySelectorConfig = lambda **kwargs: kwargs
    selectors.SelectSelectorMode = types.SimpleNamespace(
        DROPDOWN="dropdown", LIST="list"
    )
    selectors.NumberSelectorMode = types.SimpleNamespace(SLIDER="slider")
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
        self.assertEqual(result["step_id"], "mode")
        result = await flow.async_step_mode({})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["buttons"], ["button_1", "button_2"])
        self.assertEqual(result["data"]["source_protocol"], "trigger")
        self.assertEqual(
            result["options"],
            {"operating_mode": "managed_actions", "publish_events": True},
        )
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
        result = await flow.async_step_mode({})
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
        self.assertEqual(result["step_id"], "mode")
        result = await flow.async_step_mode(
            {"operating_mode": "event_only", "publish_events": False}
        )
        self.assertEqual(result["errors"]["base"], "nothing_enabled")
        result = await flow.async_step_mode(
            {"operating_mode": "event_only", "publish_events": True}
        )
        self.assertEqual(result["options"]["operating_mode"], "event_only")
        self.assertEqual(result["data"]["source_protocol"], "zha")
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

    def predefined_flow(self, existing=None, options=None):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        known = {"light.room", "switch.fan", "scene.movie", "script.night"}
        flow.hass = types.SimpleNamespace(
            states=types.SimpleNamespace(get=lambda e: object() if e in known else None)
        )
        flow._button_id = "event.one"
        flow._pending_options = {"action_bindings": existing or {}, **(options or {})}
        return flow

    async def test_predefined_light_brightness_flow_shows_relevant_parameters(self):
        flow = self.predefined_flow()
        result = await flow.async_step_predefined(
            {"gesture": "long_press_repeat", "kind": "light"}
        )
        self.assertEqual(result["step_id"], "predefined_target")
        result = await flow.async_step_predefined_target(
            {"entity_id": "switch.fan", "action": "increase_brightness"}
        )
        self.assertEqual(result["errors"]["base"], "invalid_entity")
        result = await flow.async_step_predefined_target(
            {"entity_id": "light.room"}
        )
        self.assertEqual(result["step_id"], "predefined_light_action")
        result = await flow.async_step_predefined_light_action(
            {"action": "increase_brightness"}
        )
        self.assertEqual(result["step_id"], "predefined_params")
        self.assertEqual(set(result["data_schema"]), {"brightness_step", "transition"})
        result = await flow.async_step_predefined_params({"brightness_step": 5})
        self.assertEqual(
            result["data"]["action_bindings"]["event.one"]["long_press_repeat"],
            [
                {
                    "action": "light.turn_on",
                    "target": {"entity_id": "light.room"},
                    "data": {"brightness_step_pct": 5},
                }
            ],
        )

    async def test_percentage_fields_use_slider_with_numeric_input(self):
        flow = self.predefined_flow()
        flow._entity_id = "light.room"
        for action, field, minimum in (
            ("set_brightness", "brightness_pct", 1),
            ("increase_brightness", "brightness_step", 1),
            ("decrease_brightness", "brightness_step", 1),
            ("temperature_gradient", "effect_brightness_step", -100),
        ):
            with self.subTest(action=action):
                flow._action = action
                result = await flow.async_step_predefined_params()
                selector = result["data_schema"][field][1]
                self.assertEqual(
                    selector.config,
                    {
                        "min": minimum,
                        "max": 100,
                        "step": 1,
                        "unit_of_measurement": "%",
                        "mode": "slider",
                    },
                )

    async def test_kelvin_defaults_use_selected_light_limits(self):
        flow = self.predefined_flow()
        light = types.SimpleNamespace(
            attributes={
                "supported_color_modes": ["color_temp"],
                "min_color_temp_kelvin": 2702,
                "max_color_temp_kelvin": 6535,
            }
        )
        flow.hass.states.get = lambda entity: light if entity == "light.room" else None
        await flow.async_step_predefined({"gesture": "long_press_repeat", "kind": "light"})
        await flow.async_step_predefined_target({"entity_id": "light.room"})
        result = await flow.async_step_predefined_light_action(
            {"action": "temperature_gradient"}
        )
        fields = {str(key): key for key in result["data_schema"]}
        self.assertEqual(fields["start_kelvin"].metadata["default"], 2702)
        self.assertEqual(fields["end_kelvin"].metadata["default"], 6535)

        params = {
            "effect_brightness_step": 0,
            "steps": 17,
            "start_kelvin": 3000,
            "end_kelvin": 6100,
            "transition": 0,
        }
        result = await flow.async_step_predefined_params(params)
        self.assertEqual(result["errors"]["base"], "invalid_effect_parameters")
        fields = {str(key): key for key in result["data_schema"]}
        for key, value in params.items():
            self.assertEqual(fields[key].metadata["default"], value)

        params["effect_brightness_step"] = -7
        result = await flow.async_step_predefined_params(params)
        saved = result["data"]["action_bindings"]["event.one"]["long_press_repeat"][0]
        self.assertEqual(saved["data"]["start_kelvin"], 3000)
        self.assertEqual(saved["data"]["end_kelvin"], 6100)
        self.assertEqual(saved["data"]["brightness_step"], -7)

    async def test_kelvin_defaults_ignore_missing_or_invalid_limits(self):
        flow = self.predefined_flow()
        flow._entity_id = "light.room"
        flow._action = "temperature_gradient"
        cases = (
            ({"min_color_temp_kelvin": 2702.0, "max_color_temp_kelvin": 6535.0},
             {"start_kelvin": 2702, "end_kelvin": 6535}),
            ({}, {}),
            ({"min_color_temp_kelvin": 2702}, {"start_kelvin": 2702}),
            ({"max_color_temp_kelvin": 6535}, {"end_kelvin": 6535}),
            ({"min_color_temp_kelvin": True, "max_color_temp_kelvin": "6500"}, {}),
            ({"min_color_temp_kelvin": 2700.5, "max_color_temp_kelvin": None}, {}),
            ({"min_color_temp_kelvin": float("nan"), "max_color_temp_kelvin": float("inf")}, {}),
            ({"min_color_temp_kelvin": 999, "max_color_temp_kelvin": 100001}, {}),
            ({"min_color_temp_kelvin": 6500, "max_color_temp_kelvin": 2700}, {}),
            ({"min_color_temp_kelvin": 3000, "max_color_temp_kelvin": 3000}, {}),
        )
        for attrs, expected in cases:
            with self.subTest(attrs=attrs):
                flow.hass.states.get = lambda entity: types.SimpleNamespace(attributes=attrs)
                result = await flow.async_step_predefined_params()
                fields = {str(key): key for key in result["data_schema"]}
                actual = {
                    key: fields[key].metadata["default"]
                    for key in ("start_kelvin", "end_kelvin")
                    if "default" in fields[key].metadata
                }
                self.assertEqual(actual, expected)
                if len(expected) == 2:
                    self.assertEqual(result["errors"], {})
                else:
                    self.assertEqual(result["errors"]["base"], "invalid_temperature_limits")
        flow.hass.states.get = lambda entity: None
        result = await flow.async_step_predefined_params()
        fields = {str(key): key for key in result["data_schema"]}
        self.assertNotIn("default", fields["start_kelvin"].metadata)
        self.assertNotIn("default", fields["end_kelvin"].metadata)
        self.assertEqual(result["errors"]["base"], "invalid_temperature_limits")
        flow.hass.states.get = lambda entity: types.SimpleNamespace(attributes=None)
        result = await flow.async_step_predefined_params()
        fields = {str(key): key for key in result["data_schema"]}
        self.assertNotIn("default", fields["start_kelvin"].metadata)
        self.assertNotIn("default", fields["end_kelvin"].metadata)

    async def test_predefined_requires_confirmation_before_overwriting(self):
        flow = self.predefined_flow({"event.one": {"double_press": [{"x": 1}]}})
        result = await flow.async_step_predefined(
            {"gesture": "double_press", "kind": "scene"}
        )
        self.assertEqual(result["errors"]["base"], "confirm_overwrite")
        self.assertIn("double press", result["description_placeholders"]["summary"])
        result = await flow.async_step_predefined(
            {"gesture": "double_press", "kind": "scene", "confirm_overwrite": True}
        )
        self.assertEqual(result["step_id"], "predefined_target")

    async def test_repeat_light_effect_configuration_and_capabilities(self):
        flow = self.predefined_flow()
        light = types.SimpleNamespace(
            state="on",
            attributes={
                "supported_color_modes": ["rgb", "color_temp"],
                "min_color_temp_kelvin": 2000,
                "max_color_temp_kelvin": 6500,
            },
        )
        flow.hass.states.get = lambda entity: light if entity == "light.room" else None
        await flow.async_step_predefined({"gesture": "single_press", "kind": "light"})
        result = await flow.async_step_predefined_target(
            {"entity_id": "light.room", "action": "color_wheel"}
        )
        self.assertEqual(result["errors"]["base"], "effect_repeat_only")
        await flow.async_step_predefined({"gesture": "long_press_repeat", "kind": "light"})
        result = await flow.async_step_predefined_target({"entity_id": "light.room"})
        self.assertEqual(result["step_id"], "predefined_light_action")
        result = await flow.async_step_predefined_light_action(
            {"action": "rgb_gradient"}
        )
        self.assertEqual(result["step_id"], "predefined_params")
        result = await flow.async_step_predefined_params(
            {"effect_brightness_step": 0, "steps": 4, "start_color": [255, 0, 0], "end_color": [0, 0, 255]}
        )
        self.assertEqual(result["errors"]["base"], "invalid_effect_parameters")
        result = await flow.async_step_predefined_params(
            {"effect_brightness_step": -5, "steps": 4, "start_color": [0, 0, 0], "end_color": [0, 0, 255]}
        )
        self.assertEqual(result["errors"]["base"], "invalid_effect_parameters")
        result = await flow.async_step_predefined_params(
            {"effect_brightness_step": -5, "steps": 4, "start_color": [255, 0, 0], "end_color": [0, 0, 255]}
        )
        saved = result["data"]["action_bindings"]["event.one"]["long_press_repeat"][0]
        self.assertEqual(saved["action"], "button_press_controller.light_effect")
        self.assertEqual(saved["data"]["mode"], "rgb")
        self.assertEqual(saved["data"]["brightness_step"], -5)
        self.assertEqual(saved["data"]["repeat"], "{{ button_press.repeat_count }}")
        await flow.async_step_predefined_target({"entity_id": "light.room"})
        light.attributes["supported_color_modes"] = ["color_temp"]
        result = await flow.async_step_predefined_light_action(
            {"action": "rgb_gradient"}
        )
        self.assertEqual(result["errors"]["base"], "unsupported_light_effect")
        result = await flow.async_step_predefined_light_action(
            {"action": "temperature_gradient"}
        )
        self.assertEqual(result["step_id"], "predefined_params")
        light.attributes["supported_color_modes"] = ["rgb"]
        result = await flow.async_step_predefined_params(
            {"effect_brightness_step": 5, "steps": 4, "start_kelvin": 2500, "end_kelvin": 6000}
        )
        self.assertEqual(result["errors"]["base"], "unsupported_light_effect")
        light.attributes["supported_color_modes"] = ["color_temp"]
        result = await flow.async_step_predefined_params(
            {"effect_brightness_step": 5, "steps": 4, "start_kelvin": 1900, "end_kelvin": 6000}
        )
        self.assertEqual(result["errors"]["base"], "invalid_effect_parameters")

    async def test_repeat_light_actions_filter_on_reported_color_modes(self):
        basic = {
            "turn_on", "turn_off", "toggle", "set_brightness",
            "increase_brightness", "decrease_brightness", "set_color_temp",
        }
        cases = (
            (["rgb"], {"color_wheel", "rgb_gradient"}),
            (["hs"], {"color_wheel", "rgb_gradient"}),
            (["xy"], {"color_wheel", "rgb_gradient"}),
            (["rgbw"], {"color_wheel", "rgb_gradient"}),
            (["rgbww"], {"color_wheel", "rgb_gradient"}),
            (["color_temp"], {"temperature_gradient"}),
            (["rgb", "color_temp"], {"color_wheel", "rgb_gradient", "temperature_gradient"}),
            (["brightness"], set()),
            ([], set()),
        )
        for modes, effects in cases:
            with self.subTest(modes=modes):
                flow = self.predefined_flow()
                light = types.SimpleNamespace(attributes={"supported_color_modes": modes})
                flow.hass.states.get = lambda entity: light if entity == "light.room" else None
                result = await flow.async_step_predefined(
                    {"gesture": "long_press_repeat", "kind": "light"}
                )
                self.assertEqual(set(result["data_schema"]), {"entity_id"})
                result = await flow.async_step_predefined_target({"entity_id": "light.room"})
                self.assertEqual(result["step_id"], "predefined_light_action")
                self.assertEqual(
                    set(result["data_schema"]["action"].config["options"]), basic | effects
                )

        flow = self.predefined_flow()
        light = types.SimpleNamespace(state="unavailable", attributes={})
        flow.hass.states.get = lambda entity: light if entity == "light.room" else None
        await flow.async_step_predefined({"gesture": "long_press_repeat", "kind": "light"})
        result = await flow.async_step_predefined_target({"entity_id": "light.room"})
        self.assertEqual(set(result["data_schema"]["action"].config["options"]), basic)
        flow.hass.states.get = lambda entity: None
        result = await flow.async_step_predefined_light_action({"action": "toggle"})
        self.assertEqual(result["errors"]["base"], "invalid_entity")

    async def test_repeat_light_action_validates_and_saves_simple_action(self):
        flow = self.predefined_flow()
        await flow.async_step_predefined({"gesture": "long_press_repeat", "kind": "light"})
        await flow.async_step_predefined_target({"entity_id": "light.room"})
        result = await flow.async_step_predefined_light_action({"action": "unknown"})
        self.assertEqual(result["errors"]["base"], "invalid_light_action")
        result = await flow.async_step_predefined_light_action({"action": "toggle"})
        self.assertEqual(
            result["data"]["action_bindings"]["event.one"]["long_press_repeat"],
            [{"action": "light.toggle", "target": {"entity_id": "light.room"}}],
        )

    async def test_other_gestures_do_not_offer_repeat_effects(self):
        for gesture in ("single_press", "double_press", "triple_press", "long_press_start", "long_press_end"):
            with self.subTest(gesture=gesture):
                flow = self.predefined_flow()
                result = await flow.async_step_predefined({"gesture": gesture, "kind": "light"})
                self.assertEqual(result["step_id"], "predefined_target")
                options = result["data_schema"]["action"].config["options"]
                self.assertNotIn("color_wheel", options)
                self.assertNotIn("rgb_gradient", options)
                self.assertNotIn("temperature_gradient", options)

    async def test_assignments_can_be_copied_and_reset(self):
        flow = self.predefined_flow(
            {
                "event.two": {
                    "single_press": [
                        {
                            "action": "light.toggle",
                            "target": {"entity_id": "light.room"},
                        }
                    ]
                }
            }
        )
        flow.config_entry = types.SimpleNamespace(
            data={"device_id": "device", "buttons": ["event.one", "event.two"]}
        )
        form = await flow.async_step_assignments()
        self.assertEqual(form["description_placeholders"]["summary"], "—")
        result = await flow.async_step_assignments(
            {"operation": "copy_from", "source_button": "event.one"}
        )
        self.assertEqual(result["errors"]["base"], "nothing_to_copy")
        result = await flow.async_step_assignments(
            {"operation": "copy_from", "source_button": "event.two"}
        )
        copied = result["data"]["action_bindings"]["event.one"]["single_press"]
        self.assertEqual(copied[0]["action"], "light.toggle")
        flow._pending_options = result["data"]
        form = await flow.async_step_assignments()
        self.assertIn(
            "light.toggle → light.room", form["description_placeholders"]["summary"]
        )
        result = await flow.async_step_assignments({"operation": "reset"})
        self.assertNotIn("event.one", result["data"]["action_bindings"])
        self.assertIn("event.two", result["data"]["action_bindings"])

    async def test_predefined_scene_script_switch_and_removal(self):
        flow = self.predefined_flow({"event.one": {"double_press": [{"x": 1}]}})
        confirm = {}
        for kind, entity, service in (
            ("scene", "scene.movie", "scene.turn_on"),
            ("script", "script.night", "script.turn_on"),
        ):
            await flow.async_step_predefined(
                {"gesture": "single_press", "kind": kind, **confirm}
            )
            result = await flow.async_step_predefined_target({"entity_id": entity})
            self.assertEqual(
                result["data"]["action_bindings"]["event.one"]["single_press"][0][
                    "action"
                ],
                service,
            )
            confirm = {"confirm_overwrite": True}
        await flow.async_step_predefined(
            {"gesture": "single_press", "kind": "switch", "confirm_overwrite": True}
        )
        result = await flow.async_step_predefined_target(
            {"entity_id": "switch.fan", "action": "toggle"}
        )
        bindings = result["data"]["action_bindings"]["event.one"]
        self.assertEqual(bindings["single_press"][0]["action"], "switch.toggle")
        self.assertIn("double_press", bindings)
        result = await flow.async_step_predefined(
            {"gesture": "single_press", "kind": "none"}
        )
        self.assertNotIn("single_press", result["data"]["action_bindings"]["event.one"])

    async def test_options_store_operating_mode_and_reject_inconsistent_choice(self):
        module = load_flow()
        flow = module.ButtonPressOptionsFlow()
        flow.hass = object()
        flow.config_entry = types.SimpleNamespace(
            data={"device_id": "device", "buttons": ["event.one"]}, options={}
        )
        result = await flow.async_step_init(
            {
                "timeout": 30,
                "button": "event.one",
                "operating_mode": "event_only",
                "publish_events": False,
            }
        )
        self.assertEqual(result["errors"]["base"], "nothing_enabled")
        result = await flow.async_step_init(
            {
                "timeout": 30,
                "button": "event.one",
                "operating_mode": "event_only",
                "publish_events": True,
            }
        )
        self.assertEqual(result["step_id"], "button")
        result = await flow.async_step_button(
            {"repeat_mode": "fixed", "interval": 500, "max_repeats": 3}
        )
        self.assertEqual(result["data"]["operating_mode"], "event_only")
        self.assertTrue(result["data"]["publish_events"])

    async def test_zwave_and_zha_sources_use_button_count_and_check_device(self):
        module = load_flow()
        flow = module.ButtonPressConfigFlow()
        flow.hass = object()
        result = await flow.async_step_user(
            {"device_id": "device", "source": "zwave_js_event"}
        )
        self.assertEqual(result["step_id"], "button_count")
        result = await flow.async_step_button_count({"button_count": 3})
        self.assertEqual(result["step_id"], "mode")
        result = await flow.async_step_mode({})
        self.assertEqual(
            result["data"]["buttons"], ["button_1", "button_2", "button_3"]
        )
        self.assertEqual(result["data"]["source_protocol"], "zwave_js")
        zigbee = types.SimpleNamespace(identifiers={("zha", "00:11")})
        self.assertTrue(module._provides(zigbee, "zha_event"))
        self.assertFalse(module._provides(zigbee, "zwave_js_event"))
        self.assertFalse(module._provides(None, "zha_event"))
