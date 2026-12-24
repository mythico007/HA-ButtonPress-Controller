"""Calculate repeatable light adjustments from a light's current state."""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from typing import Any


@dataclass
class LightProgress:
    """Track one button's current hold without persisting it across holds."""

    repeat: int
    brightness: float
    color: tuple[float, ...]
    phase: int = 0
    phase_start: tuple[float, ...] = ()
    phase_step: int = 0
    saturation_step: float = 0


def supports_transition(attributes: dict) -> bool:
    """Check the capability advertised by Home Assistant's light entity."""
    from homeassistant.components.light import LightEntityFeature

    features = attributes.get("supported_features")
    return (
        isinstance(features, int)
        and not isinstance(features, bool)
        and bool(features & LightEntityFeature.TRANSITION)
    )


def _vector(value: Any, length: int, low: float, high: float) -> tuple[float, ...]:
    if not isinstance(value, (tuple, list)) or len(value) != length:
        raise ValueError("Current or configured light color is missing or invalid")
    if any(
        isinstance(v, bool)
        or not isinstance(v, (int, float))
        or not low <= v <= high
        for v in value
    ):
        raise ValueError("Current or configured light color is out of range")
    return tuple(float(v) for v in value)


def next_light_step(
    attributes: dict,
    config: dict,
    previous: LightProgress | None,
    repeat: int,
) -> tuple[dict, LightProgress]:
    """Calculate one brightness and color update, rejecting unsupported lights."""
    mode = config["mode"]
    modes = attributes.get("supported_color_modes") or []
    color_modes = {"hs", "xy", "rgb", "rgbw", "rgbww"}
    if mode in ("wheel", "rgb"):
        if not color_modes.intersection(modes):
            raise ValueError("Light does not support color")
    elif mode == "temperature":
        if "color_temp" not in modes:
            raise ValueError("Light does not support color temperature")
    else:
        raise ValueError("Unknown color mode")
    brightness = attributes.get("brightness")
    if (
        isinstance(brightness, bool)
        or not isinstance(brightness, (int, float))
        or not 1 <= brightness <= 255
    ):
        raise ValueError("Light has no valid current brightness")
    brightness_step = config["brightness_step"]
    if (
        isinstance(brightness_step, bool)
        or not isinstance(brightness_step, int)
        or not -100 <= brightness_step <= 100
        or not brightness_step
    ):
        raise ValueError("Brightness step must be between -100 and 100 and not zero")
    steps = config["steps"]
    if isinstance(steps, bool) or not isinstance(steps, int) or not 1 <= steps <= 100:
        raise ValueError("Color steps must be between 1 and 100")

    start = end = ()
    if mode == "rgb":
        start = _vector(config["start_color"], 3, 0, 255)
        end = _vector(config["end_color"], 3, 0, 255)
        if not any(start) or not any(end):
            raise ValueError("RGB gradient colors cannot be black")
    elif mode == "temperature":
        minimum = attributes.get("min_color_temp_kelvin")
        maximum = attributes.get("max_color_temp_kelvin")
        if (
            isinstance(minimum, bool)
            or isinstance(maximum, bool)
            or not isinstance(minimum, (int, float))
            or not isinstance(maximum, (int, float))
            or minimum <= 0
            or minimum > maximum
        ):
            raise ValueError("Light does not expose valid color-temperature limits")
        start = _vector([config["start_kelvin"]], 1, minimum, maximum)
        end = _vector([config["end_kelvin"]], 1, minimum, maximum)
    if start and start == end:
        raise ValueError("Start and end color must differ")

    if previous is None or repeat <= previous.repeat:
        if mode == "wheel":
            hs = _vector(attributes.get("hs_color"), 2, 0, 360)
            if hs[1] > 100:
                raise ValueError("Current saturation is out of range")
            color = hs
        elif mode == "rgb":
            color = _vector(attributes.get("rgb_color"), 3, 0, 255)
            if not any(color):
                raise ValueError("Light has no visible current RGB color")
        else:
            color = _vector([attributes.get("color_temp_kelvin")], 1, minimum, maximum)
        previous = LightProgress(
            repeat - 1,
            float(brightness),
            color,
            phase_start=color,
            saturation_step=100.0 / steps if mode == "wheel" and color[1] == 0 else 0,
        )

    next_brightness = min(
        255.0, max(1.0, previous.brightness + brightness_step * 255 / 100)
    )
    data: dict[str, Any] = {"brightness": round(next_brightness)}
    if mode == "wheel":
        hue = (previous.color[0] + 360.0 / steps) % 360
        color = (hue, min(100.0, previous.color[1] + previous.saturation_step))
        data["hs_color"] = color
        progress = LightProgress(
            repeat, next_brightness, color, saturation_step=previous.saturation_step
        )
    else:
        phase = previous.phase
        phase_start = previous.phase_start
        phase_step = previous.phase_step
        if phase == 0 and phase_start == start:
            phase, phase_start, phase_step = 1, start, 0
        target = start if phase == 0 else end
        phase_step = min(steps, phase_step + 1)
        fraction = phase_step / steps
        color = tuple(a + (b - a) * fraction for a, b in zip(phase_start, target))
        if phase_step == steps and phase == 0:
            phase, phase_start, phase_step = 1, start, 0
        if mode == "rgb":
            rgb = [round(channel) for channel in color]
            if not any(rgb):
                rgb[max(range(3), key=color.__getitem__)] = 1
            data["rgb_color"] = rgb
        else:
            data["color_temp_kelvin"] = round(color[0])
        progress = LightProgress(
            repeat, next_brightness, color, phase, phase_start, phase_step
        )
    if "transition" in config:
        transition = config["transition"]
        if (
            isinstance(transition, bool)
            or not isinstance(transition, (int, float))
            or not math.isfinite(transition)
            or not 0 <= transition <= 3600
        ):
            raise ValueError("Invalid transition")
        if transition > 0:
            if not supports_transition(attributes):
                raise ValueError("Light does not support transitions")
            data["transition"] = transition
    return data, progress


def register_light_effect(hass) -> None:
    """Register the script action used by the predefined repeat effect."""
    import voluptuous as vol
    from homeassistant.exceptions import HomeAssistantError

    progress: dict[tuple[str, str, str], tuple[str, LightProgress]] = {}
    locks: dict[tuple[str, str, str], asyncio.Lock] = {}
    schema = vol.Schema(
        {
            vol.Required("entity_id"): str,
            vol.Required("source_id"): str,
            vol.Required("button_id"): str,
            vol.Required("hold_id"): vol.All(str, vol.Length(min=1)),
            vol.Required("effect_id"): str,
            vol.Required("repeat"): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Required("mode"): vol.In(("wheel", "rgb", "temperature")),
            vol.Required("brightness_step"): vol.All(
                vol.Coerce(int), vol.Range(min=-100, max=100)
            ),
            vol.Required("steps"): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
            vol.Optional("start_color"): list,
            vol.Optional("end_color"): list,
            vol.Optional("start_kelvin"): vol.Coerce(int),
            vol.Optional("end_kelvin"): vol.Coerce(int),
            vol.Optional("transition"): vol.All(
                vol.Coerce(float), vol.Range(min=0, max=3600)
            ),
        }
    )

    async def handle(call) -> None:
        config = call.data
        entity_id = config["entity_id"]
        if not entity_id.startswith("light."):
            raise HomeAssistantError("The target must be a light")
        key = (config["source_id"], config["button_id"], config["effect_id"])
        async with locks.setdefault(key, asyncio.Lock()):
            state = hass.states.get(entity_id)
            if state is None or state.state != "on":
                raise HomeAssistantError(f"{entity_id} must be on and available")
            try:
                previous = progress.get(key)
                data, current = next_light_step(
                    state.attributes,
                    config,
                    previous[1]
                    if previous and previous[0] == config["hold_id"]
                    else None,
                    config["repeat"],
                )
            except (KeyError, TypeError, ValueError) as err:
                raise HomeAssistantError(
                    f"Invalid light effect for {entity_id}: {err}"
                ) from err
            await hass.services.async_call(
                "light", "turn_on", {"entity_id": entity_id, **data}, blocking=True
            )
            progress[key] = (config["hold_id"], current)

    hass.services.async_register(
        "button_press_controller", "light_effect", handle, schema=schema
    )
