"""Action dispatcher: runs configured Home Assistant actions for button events.

The dispatcher never talks to devices. Every configuration, whether built with
the predefined forms or the native action editor, is a standard Home Assistant
action sequence that is executed by Home Assistant's own script runner.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from copy import deepcopy
from typing import Any
from uuid import uuid4

from .const import ACTION_GESTURES, DOMAIN

_LOGGER = logging.getLogger(__name__)
MAX_ACTION_TASKS = 64

LIGHT_PREDEFINED = (
    "turn_on",
    "turn_off",
    "toggle",
    "set_brightness",
    "increase_brightness",
    "decrease_brightness",
    "set_color_temp",
    "color_wheel",
    "rgb_gradient",
    "temperature_gradient",
)
LIGHT_EFFECTS = ("color_wheel", "rgb_gradient", "temperature_gradient")
SWITCH_PREDEFINED = ("turn_on", "turn_off", "toggle")
PREDEFINED_KINDS = ("none", "light", "switch", "scene", "script")


def light_parameters(action: str) -> tuple[str, ...]:
    """Return the optional/required parameter names relevant for a light action."""
    return {
        "turn_on": ("transition",),
        "turn_off": ("transition",),
        "toggle": (),
        "set_brightness": ("brightness_pct", "transition"),
        "increase_brightness": ("brightness_step", "transition"),
        "decrease_brightness": ("brightness_step", "transition"),
        "set_color_temp": ("color_temp_kelvin", "transition"),
        "color_wheel": ("effect_brightness_step", "steps", "transition"),
        "rgb_gradient": (
            "effect_brightness_step", "steps", "start_color", "end_color", "transition"
        ),
        "temperature_gradient": (
            "effect_brightness_step", "steps", "start_kelvin", "end_kelvin", "transition"
        ),
    }[action]


def predefined_actions(
    kind: str, entity_id: str, action: str | None = None, params: dict | None = None
) -> list[dict[str, Any]]:
    """Compile a predefined selection into a Home Assistant action sequence."""
    params = params or {}
    target = {"entity_id": entity_id}
    if kind == "scene":
        return [{"action": "scene.turn_on", "target": target}]
    if kind == "script":
        return [{"action": "script.turn_on", "target": target}]
    if kind == "switch":
        if action not in SWITCH_PREDEFINED:
            raise ValueError(f"Unsupported switch action: {action}")
        return [{"action": f"switch.{action}", "target": target}]
    if kind != "light" or action not in LIGHT_PREDEFINED:
        raise ValueError(f"Unsupported predefined action: {kind}/{action}")
    if action in LIGHT_EFFECTS:
        effect_params = dict(params)
        effect_params["brightness_step"] = effect_params.pop("effect_brightness_step")
        return [
            {
                "action": f"{DOMAIN}.light_effect",
                "data": {
                    "entity_id": entity_id,
                    "source_id": "{{ button_press.device_id }}",
                    "button_id": "{{ button_press.button_id }}",
                    "hold_id": "{{ button_press.hold_id }}",
                    "repeat": "{{ button_press.repeat_count }}",
                    "effect_id": uuid4().hex,
                    "mode": {
                        "color_wheel": "wheel",
                        "rgb_gradient": "rgb",
                        "temperature_gradient": "temperature",
                    }[action],
                    **effect_params,
                },
            }
        ]
    data: dict[str, Any] = {}
    service = action
    if action in ("set_brightness", "increase_brightness", "decrease_brightness"):
        service = "turn_on"
        if action == "set_brightness":
            data["brightness_pct"] = params["brightness_pct"]
        else:
            step = abs(int(params["brightness_step"]))
            data["brightness_step_pct"] = step if action[0] == "i" else -step
    elif action == "set_color_temp":
        service = "turn_on"
        data["color_temp_kelvin"] = params["color_temp_kelvin"]
    if params.get("transition") is not None:
        data["transition"] = params["transition"]
    step_config: dict[str, Any] = {"action": f"light.{service}", "target": target}
    if data:
        step_config["data"] = data
    return [step_config]


def target_entities(actions: Iterable[Any]) -> list[str]:
    """Collect literal entity IDs of top-level actions (templates are skipped)."""
    found: list[str] = []
    for step in actions:
        if not isinstance(step, dict):
            continue
        for section in (step.get("target"), step.get("data")):
            value = section.get("entity_id") if isinstance(section, dict) else None
            for candidate in [value] if isinstance(value, str) else value or []:
                if (
                    isinstance(candidate, str)
                    and "{" not in candidate
                    and candidate not in ("all", "none")
                ):
                    found.extend(part.strip() for part in candidate.split(","))
    return found


def convert_light_bindings(
    light_bindings: Any, action_bindings: Any
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Turn legacy direct light bindings into action sequences.

    Existing action sequences win; invalid legacy entries are dropped.
    """
    result: dict[str, dict[str, list[dict[str, Any]]]] = {
        button: {gesture: list(steps) for gesture, steps in gestures.items()}
        for button, gestures in (
            action_bindings.items() if isinstance(action_bindings, dict) else ()
        )
        if isinstance(gestures, dict)
    }
    if not isinstance(light_bindings, dict):
        return result
    for button, gestures in light_bindings.items():
        if not isinstance(gestures, dict):
            continue
        for gesture, binding in gestures.items():
            if not isinstance(binding, dict) or gesture not in ACTION_GESTURES:
                continue
            light, action = binding.get("light"), binding.get("action")
            data = binding.get("light_data")
            if not isinstance(light, str) or not light.startswith("light."):
                continue
            if action in ("dim_up", "dim_down"):
                step = [
                    {
                        "action": "light.turn_on",
                        "target": {"entity_id": light},
                        "data": {
                            "brightness_step_pct": 10 if action == "dim_up" else -10
                        },
                    }
                ]
                targets = [gesture]
                if gesture == "long_press_start":
                    targets.append("long_press_repeat")
            elif action in ("toggle", "turn_on", "turn_off"):
                step = [{"action": f"light.{action}", "target": {"entity_id": light}}]
                if action != "turn_off" and isinstance(data, dict) and data:
                    step[0]["data"] = dict(data)
                targets = [gesture]
            else:
                continue
            for target in targets:
                result.setdefault(button, {}).setdefault(target, deepcopy(step))
    return result


def describe_actions(steps: Any) -> str:
    """Short one-line description of an action sequence for overviews."""
    if not isinstance(steps, list):
        return "?"
    parts = []
    for step in steps:
        if not isinstance(step, dict):
            parts.append("?")
            continue
        name = step.get("action") or step.get("service") or next(iter(step), "step")
        entities = target_entities([step])
        parts.append(f"{name} → {', '.join(entities)}" if entities else str(name))
    return "; ".join(parts) or "—"


def summarize_bindings(gestures: Any) -> str:
    """Markdown list of the gestures with actions, in a stable order."""
    if not isinstance(gestures, dict) or not gestures:
        return "—"
    return "\n".join(
        f"- **{gesture.replace('_', ' ')}**: {describe_actions(gestures[gesture])}"
        for gesture in ACTION_GESTURES
        if gesture in gestures
    )


class ActionDispatcher:
    """Run, track and cancel the action sequences of one config entry."""

    def __init__(self, hass, title: str) -> None:
        self.hass = hass
        self.title = title
        self.scripts: dict[tuple[str, str], Any] = {}
        self._targets: dict[tuple[str, str], list[str]] = {}
        self._tasks: set[asyncio.Task] = set()
        self._hold: dict[str, asyncio.Task] = {}
        self.records: dict[str, dict[str, str | None]] = {}

    async def async_prepare(self, bindings: Any, buttons: Iterable[str]) -> None:
        """Validate saved sequences and create script runners."""
        if not bindings:
            return
        import voluptuous as vol
        from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
        from homeassistant.helpers import config_validation as cv
        from homeassistant.helpers.script import Script, async_validate_actions_config

        if not isinstance(bindings, dict):
            raise ConfigEntryNotReady("Invalid action bindings")
        known = set(buttons)
        for button_id, gestures in bindings.items():
            if button_id not in known or not isinstance(gestures, dict):
                raise ConfigEntryNotReady(f"Invalid action bindings for {button_id}")
            for gesture, actions in gestures.items():
                if gesture not in ACTION_GESTURES:
                    raise ConfigEntryNotReady(f"Invalid action gesture {gesture}")
                try:
                    validated = await async_validate_actions_config(
                        self.hass, cv.SCRIPT_SCHEMA(deepcopy(actions))
                    )
                except (vol.Invalid, HomeAssistantError, ValueError) as err:
                    raise ConfigEntryNotReady(
                        f"Invalid actions for {button_id} / {gesture}: {err}"
                    ) from err
                if validated:
                    self.scripts[(button_id, gesture)] = Script(
                        self.hass,
                        validated,
                        f"{self.title} {button_id} {gesture}",
                        DOMAIN,
                        script_mode="parallel",
                        max_runs=MAX_ACTION_TASKS,
                        logger=_LOGGER,
                    )
                    self._targets[(button_id, gesture)] = target_entities(actions)

    def _record(self, button_id: str, action: str | None, result: str | None) -> None:
        self.records[button_id] = {"last_action": action, "last_action_result": result}

    def pending(self, button_id: str) -> asyncio.Task | None:
        """Return the unfinished hold sequence task of a button, if any."""
        task = self._hold.get(button_id)
        return task if task is not None and not task.done() else None

    def dispatch(self, button_id: str, event_type: str, data: dict) -> None:
        """Run the sequence bound to an event, never raising into the caller."""
        previous = self.pending(button_id)
        if event_type != "long_press_repeat" and previous is not None:
            previous.cancel()
        if event_type == "long_press_repeat" and previous is not None:
            return
        script = self.scripts.get((button_id, event_type))
        if script is None:
            return
        if len(self._tasks) >= MAX_ACTION_TASKS:
            _LOGGER.warning("Action task limit reached for %s", self.title)
            self._record(button_id, event_type, "skipped: task limit reached")
            return
        task = asyncio.create_task(
            self._execute(script, button_id, event_type, data),
            name=f"{DOMAIN}_{button_id}_{event_type}",
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        if event_type in ("long_press_start", "long_press_repeat"):
            self._hold[button_id] = task

    async def _execute(
        self, script: Any, button_id: str, event_type: str, data: dict
    ) -> None:
        self._record(button_id, event_type, "running")
        missing = [
            entity
            for entity in self._targets.get((button_id, event_type), [])
            if self.hass.states.get(entity) is None
        ]
        if missing:
            _LOGGER.warning(
                "Action for %s / %s skipped, missing entities: %s",
                button_id,
                event_type,
                ", ".join(missing),
            )
            self._record(button_id, event_type, f"error: missing entity {missing[0]}")
            return
        try:
            await script.async_run({"button_press": data})
        except asyncio.CancelledError:
            self._record(button_id, event_type, "cancelled")
            raise
        except Exception as err:
            _LOGGER.exception(
                "Action sequence failed for %s / %s", button_id, event_type
            )
            self._record(button_id, event_type, f"error: {type(err).__name__}")
        else:
            self._record(button_id, event_type, "ok")

    def stop(self) -> list[asyncio.Task]:
        """Cancel everything and return the tasks so callers can await them."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        self._tasks.clear()
        self._hold.clear()
        return tasks

    def diagnostics(self, button_id: str) -> dict[str, str | None]:
        return self.records.get(
            button_id, {"last_action": None, "last_action_result": None}
        )
