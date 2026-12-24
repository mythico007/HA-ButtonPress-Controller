"""Verify repeatable light effects and their Home Assistant service."""

import asyncio
import importlib.util
import sys
import types
import unittest
from unittest.mock import patch

from test_adapter import ROOT

spec = importlib.util.spec_from_file_location("light_effect_test", ROOT / "light_effect.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class LightEffectTests(unittest.TestCase):
    def test_rgb_moves_from_current_to_first_then_second_color(self):
        attrs = {"supported_color_modes": ["rgb"], "brightness": 128, "rgb_color": [0, 0, 200]}
        config = {
            "mode": "rgb", "brightness_step": -10, "steps": 2,
            "start_color": [200, 0, 0], "end_color": [0, 200, 0],
        }
        progress = None
        results = []
        for repeat in range(1, 7):
            data, progress = module.next_light_step(attrs, config, progress, repeat)
            results.append(data)
        self.assertEqual(
            [item["rgb_color"] for item in results],
            [[100, 0, 100], [200, 0, 0], [100, 100, 0], [0, 200, 0], [0, 200, 0], [0, 200, 0]],
        )
        self.assertEqual([item["brightness"] for item in results], [102, 77, 52, 26, 1, 1])
        reset, _ = module.next_light_step(attrs, config, progress, 1)
        self.assertEqual(reset["rgb_color"], [100, 0, 100])
        self.assertEqual(reset["brightness"], 102)

    def test_wheel_wraps_and_brightness_clamps(self):
        attrs = {"supported_color_modes": ["hs"], "brightness": 250, "hs_color": [350, 60]}
        config = {"mode": "wheel", "brightness_step": 5, "steps": 36}
        data, progress = module.next_light_step(attrs, config, None, 1)
        self.assertEqual(data, {"brightness": 255, "hs_color": (0, 60)})
        data, _ = module.next_light_step(attrs, config, progress, 2)
        self.assertEqual(data, {"brightness": 255, "hs_color": (10, 60)})

    def test_dim_rgb_interpolation_never_rounds_to_black(self):
        attrs = {"supported_color_modes": ["rgb"], "brightness": 100, "rgb_color": [1, 0, 0]}
        config = {
            "mode": "rgb", "brightness_step": 5, "steps": 2,
            "start_color": [1, 0, 0], "end_color": [0, 1, 0],
        }
        data, _ = module.next_light_step(attrs, config, None, 1)
        self.assertTrue(any(data["rgb_color"]))

    def test_wheel_gradually_saturates_white(self):
        attrs = {"supported_color_modes": ["rgb"], "brightness": 100, "hs_color": [0, 0]}
        config = {"mode": "wheel", "brightness_step": 5, "steps": 4}
        progress = None
        result = []
        for repeat in range(1, 6):
            data, progress = module.next_light_step(attrs, config, progress, repeat)
            result.append(data["hs_color"])
        self.assertEqual(
            result, [(90, 25), (180, 50), (270, 75), (0, 100), (90, 100)]
        )

    def test_transition_requires_device_support(self):
        light_module = types.ModuleType("homeassistant.components.light")
        light_module.LightEntityFeature = types.SimpleNamespace(TRANSITION=32)
        attrs = {
            "supported_color_modes": ["hs"], "supported_features": 0,
            "brightness": 100, "hs_color": [0, 60],
        }
        config = {"mode": "wheel", "brightness_step": 5, "steps": 4, "transition": 2}
        with patch.dict(sys.modules, {"homeassistant.components.light": light_module}):
            with self.assertRaises(ValueError):
                module.next_light_step(attrs, config, None, 1)
            attrs["supported_features"] = 32
            data, _ = module.next_light_step(attrs, config, None, 1)
            self.assertEqual(data["transition"], 2)

    def test_kelvin_stays_in_device_range_and_stops_at_end(self):
        attrs = {
            "supported_color_modes": ["color_temp"], "brightness": 100,
            "color_temp_kelvin": 3000, "min_color_temp_kelvin": 2000,
            "max_color_temp_kelvin": 6500,
        }
        config = {
            "mode": "temperature", "brightness_step": 5, "steps": 2,
            "start_kelvin": 2000, "end_kelvin": 6000,
        }
        progress = None
        results = []
        for repeat in range(1, 7):
            data, progress = module.next_light_step(attrs, config, progress, repeat)
            results.append(data["color_temp_kelvin"])
        self.assertEqual(results, [2500, 2000, 4000, 6000, 6000, 6000])
        config["end_kelvin"] = 7000
        with self.assertRaises(ValueError):
            module.next_light_step(attrs, config, None, 1)

    def test_rejects_missing_state_unsupported_modes_and_invalid_configuration(self):
        attrs = {"supported_color_modes": ["brightness"], "brightness": 100}
        config = {"mode": "wheel", "brightness_step": 5, "steps": 10}
        with self.assertRaises(ValueError):
            module.next_light_step(attrs, config, None, 1)
        attrs.update(supported_color_modes=["hs"], hs_color=[0, 101])
        with self.assertRaises(ValueError):
            module.next_light_step(attrs, config, None, 1)
        attrs["hs_color"] = [20, 100]
        for invalid in (0, -101, 101):
            with self.subTest(step=invalid), self.assertRaises(ValueError):
                module.next_light_step(attrs, {**config, "brightness_step": invalid}, None, 1)
        attrs["brightness"] = None
        with self.assertRaises(ValueError):
            module.next_light_step(attrs, config, None, 1)
        attrs = {"supported_color_modes": ["rgb"], "brightness": 100, "rgb_color": [255, 0, 0]}
        config = {
            "mode": "rgb", "brightness_step": 5, "steps": 4,
            "start_color": [0, 0, 0], "end_color": [0, 0, 255],
        }
        with self.assertRaises(ValueError):
            module.next_light_step(attrs, config, None, 1)


class LightEffectServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_service_calls_light_and_commits_progress_only_after_success(self):
        vol = types.ModuleType("voluptuous")
        vol.Schema = lambda value: value
        vol.Required = vol.Optional = lambda name: name
        vol.All = lambda *args: args
        vol.Coerce = vol.Range = vol.In = vol.Length = lambda *args, **kwargs: None
        exceptions = types.ModuleType("homeassistant.exceptions")
        exceptions.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
        handlers = {}
        calls = []

        class Services:
            def async_register(self, domain, name, handler, **kwargs):
                handlers[(domain, name)] = handler

            async def async_call(self, domain, name, data, **kwargs):
                calls.append((domain, name, data, kwargs))
                if len(calls) == 1:
                    raise RuntimeError("device error")

        light = types.SimpleNamespace(
            state="on",
            attributes={"supported_color_modes": ["hs"], "brightness": 100, "hs_color": [0, 80]},
        )
        hass = types.SimpleNamespace(services=Services(), states=types.SimpleNamespace(get=lambda _: light))
        with patch.dict(sys.modules, {"voluptuous": vol, "homeassistant.exceptions": exceptions}):
            module.register_light_effect(hass)
        handler = handlers[("button_press_controller", "light_effect")]
        data = {
            "entity_id": "light.room", "source_id": "device", "button_id": "button",
            "effect_id": "effect", "hold_id": "hold", "repeat": 1, "mode": "wheel",
            "brightness_step": -10, "steps": 4,
        }
        with self.assertRaises(RuntimeError):
            await handler(types.SimpleNamespace(data=data))
        await handler(types.SimpleNamespace(data={**data, "repeat": 2}))
        self.assertEqual(calls[0][2], calls[1][2])
        self.assertEqual(calls[1][0:2], ("light", "turn_on"))
        self.assertTrue(calls[1][3]["blocking"])
        await handler(types.SimpleNamespace(data={**data, "hold_id": "new-hold", "repeat": 2}))
        self.assertEqual(calls[1][2], calls[2][2])
        light.state = "off"
        with self.assertRaises(exceptions.HomeAssistantError):
            await handler(types.SimpleNamespace(data={**data, "repeat": 3}))
        self.assertEqual(len(calls), 3)

    async def test_cancelled_service_does_not_advance_the_effect(self):
        vol = types.ModuleType("voluptuous")
        vol.Schema = lambda value: value
        vol.Required = vol.Optional = lambda name: name
        vol.All = lambda *args: args
        vol.Coerce = vol.Range = vol.In = vol.Length = lambda *args, **kwargs: None
        exceptions = types.ModuleType("homeassistant.exceptions")
        exceptions.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
        handlers, calls = {}, []
        started = asyncio.Event()

        class Services:
            def async_register(self, domain, name, handler, **kwargs):
                handlers[(domain, name)] = handler

            async def async_call(self, domain, name, data, **kwargs):
                calls.append(data)
                if len(calls) == 1:
                    started.set()
                    await asyncio.Event().wait()

        attrs = {"supported_color_modes": ["hs"], "brightness": 100, "hs_color": [0, 80]}
        light = types.SimpleNamespace(state="on", attributes=attrs)
        hass = types.SimpleNamespace(services=Services(), states=types.SimpleNamespace(get=lambda _: light))
        with patch.dict(sys.modules, {"voluptuous": vol, "homeassistant.exceptions": exceptions}):
            module.register_light_effect(hass)
        handler = handlers[("button_press_controller", "light_effect")]
        data = {
            "entity_id": "light.room", "source_id": "device", "button_id": "button",
            "effect_id": "effect", "hold_id": "hold", "repeat": 1, "mode": "wheel",
            "brightness_step": -10, "steps": 4,
        }
        task = asyncio.create_task(handler(types.SimpleNamespace(data=data)))
        await started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await handler(types.SimpleNamespace(data={**data, "repeat": 2}))
        self.assertEqual(calls[0], calls[1])
