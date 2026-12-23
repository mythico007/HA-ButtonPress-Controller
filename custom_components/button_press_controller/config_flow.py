"""UI configuration for event entities and user-selected triggers."""

from __future__ import annotations

import logging
from copy import deepcopy
from html import escape
from typing import Any
from uuid import uuid4

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.script import async_validate_actions_config
from homeassistant.helpers.trigger import async_validate_trigger_config

from .const import (
    ACTION_GESTURES,
    CONF_ACTION,
    CONF_ACTION_BINDINGS,
    CONF_ACTIONS,
    CONF_BUTTON_COUNT,
    CONF_BUTTON_NAME,
    CONF_BUTTONS,
    CONF_DEVICE_ID,
    CONF_GESTURE,
    CONF_INTERVAL,
    CONF_LIGHT,
    CONF_LIGHT_BINDINGS,
    CONF_LIGHT_DATA,
    CONF_MAX_REPEATS,
    CONF_NAME,
    CONF_REPEAT_MODE,
    CONF_SOURCE,
    CONF_TIMEOUT,
    CONF_TRIGGERS,
    DEFAULT_INTERVAL,
    DEFAULT_MAX_REPEATS,
    DEFAULT_MODE,
    DEFAULT_TIMEOUT,
    DOMAIN,
    EVENT_TYPE,
    LIGHT_ACTIONS,
    LIGHT_GESTURES,
    MODES,
    SOURCE_ENTITY,
    SOURCE_TRIGGER,
    TRIGGER_EVENTS,
)

_LOGGER = logging.getLogger(__name__)

_DIGITS = (
    "abcdef",
    "bc",
    "abdeg",
    "abcdg",
    "bcfg",
    "acdfg",
    "acdefg",
    "abc",
    "abcdefg",
    "abcdfg",
)
_SEGMENTS = {
    "a": (2, 0, 10, 0),
    "b": (10, 0, 10, 7),
    "c": (10, 7, 10, 14),
    "d": (2, 14, 10, 14),
    "e": (2, 7, 2, 14),
    "f": (2, 0, 2, 7),
    "g": (2, 7, 10, 7),
}


def _button_diagram(count: int) -> str:
    """Draw symbolic numbered slots using SVG elements supported by HA forms."""
    count = min(count, 32)
    paths = []
    for index in range(count):
        x, y = (index % 4) * 55 + 1, (index // 4) * 38 + 1
        paths.append(
            f"M{x} {y}h48 M{x + 48} {y}v30 M{x + 48} {y + 30}h-48 M{x} {y + 30}v-30"
        )
        digits = str(index + 1)
        for place, digit in enumerate(digits):
            dx = x + (18 if len(digits) == 1 else 12 + place * 12)
            for segment in _DIGITS[int(digit)]:
                x1, y1, x2, y2 = _SEGMENTS[segment]
                paths.append(f"M{dx + x1} {y + 8 + y1}L{dx + x2} {y + 8 + y2}")
    height = ((count + 3) // 4) * 38
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="220" height="{height}">'
        f'<path stroke="#26a69a" d="{" ".join(paths)}"></path></svg>'
    )


def _entities(hass, device_id: str) -> list[str]:
    registry = er.async_get(hass)
    return sorted(
        entry.entity_id
        for entry in er.async_entries_for_device(registry, device_id)
        if entry.domain == "event" and not entry.disabled
    )


def _trigger_fields(existing: dict) -> dict:
    fields = {
        vol.Required(CONF_BUTTON_NAME, default=existing.get(CONF_BUTTON_NAME, "")): str
    }
    for event_type in TRIGGER_EVENTS:
        fields[vol.Optional(event_type, default=existing.get(event_type, []))] = (
            selector.TriggerSelector()
        )
    return fields


async def _validate_triggers(hass, values: dict) -> bool:
    if not values[CONF_BUTTON_NAME].strip():
        return False
    configured = [
        trigger
        for event_type in TRIGGER_EVENTS
        for trigger in values.get(event_type, [])
        if trigger.get("enabled") is not False
    ]
    if not configured:
        return False
    if any(
        trigger.get("platform", trigger.get("trigger")) == "event"
        and trigger.get("event_type") == EVENT_TYPE
        for trigger in configured
    ):
        _LOGGER.warning("Button triggers cannot listen to the controller's own event")
        return False
    try:
        await async_validate_trigger_config(hass, configured)
    except (vol.Invalid, HomeAssistantError) as err:
        _LOGGER.warning("Invalid button trigger configuration: %s", err)
        return False
    return True


class ButtonPressConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Choose a device and confirm the button entity mapping."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors = {}
        if user_input is not None:
            device_id = user_input.get(CONF_DEVICE_ID)
            device = dr.async_get(self.hass).async_get(device_id) if device_id else None
            source = user_input[CONF_SOURCE]
            virtual_name = user_input.get(CONF_NAME, "").strip()
            if device_id and device is None:
                errors["base"] = "invalid_device"
            elif device is None and (source != SOURCE_TRIGGER or not virtual_name):
                errors["base"] = "device_or_name_required"
            elif source == SOURCE_ENTITY and not _entities(self.hass, device_id):
                errors["base"] = "no_buttons"
            else:
                if device is None:
                    device_id = f"virtual_{uuid4().hex}"
                await self.async_set_unique_id(device_id)
                self._abort_if_unique_id_configured()
                self._device_id = device_id
                self._device_name = (
                    device.name_by_user or device.name or device_id
                    if device is not None
                    else virtual_name
                )
                if source == SOURCE_ENTITY:
                    return await self.async_step_buttons()
                return await self.async_step_trigger_count()
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_DEVICE_ID): selector.DeviceSelector(),
                    vol.Optional(CONF_NAME): str,
                    vol.Required(
                        CONF_SOURCE, default=SOURCE_ENTITY
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[SOURCE_ENTITY, SOURCE_TRIGGER],
                            translation_key="source",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            ),
        )

    async def async_step_buttons(self, user_input: dict[str, Any] | None = None):
        available = _entities(self.hass, self._device_id)
        errors = {}
        if user_input is not None:
            chosen = user_input[CONF_BUTTONS]
            if (
                not chosen
                or len(set(chosen)) != len(chosen)
                or not set(chosen) <= set(available)
            ):
                errors["base"] = "invalid_buttons"
            else:
                return self.async_create_entry(
                    title=self._device_name,
                    data={CONF_DEVICE_ID: self._device_id, CONF_BUTTONS: chosen},
                )
        return self.async_show_form(
            step_id="buttons",
            description_placeholders={"layout": _button_diagram(len(available))},
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_BUTTONS, default=available
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                {
                                    "value": entity_id,
                                    "label": f"{index:02} · {entity_id}",
                                }
                                for index, entity_id in enumerate(available, start=1)
                            ],
                            multiple=True,
                            mode=selector.SelectSelectorMode.LIST,
                        )
                    ),
                }
            ),
        )

    async def async_step_trigger_count(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            self._button_count = user_input[CONF_BUTTON_COUNT]
            self._button_index = 1
            self._trigger_buttons = {}
            return await self.async_step_trigger_button()
        return self.async_show_form(
            step_id="trigger_count",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_BUTTON_COUNT, default=1): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=32)
                    )
                }
            ),
        )

    async def async_step_trigger_button(self, user_input: dict[str, Any] | None = None):
        errors = {}
        if user_input is not None:
            if not await _validate_triggers(self.hass, user_input):
                errors["base"] = "invalid_triggers"
            else:
                self._trigger_buttons[f"button_{self._button_index}"] = user_input
                self._button_index += 1
                if self._button_index > self._button_count:
                    return self.async_create_entry(
                        title=self._device_name,
                        data={
                            CONF_DEVICE_ID: self._device_id,
                            CONF_SOURCE: SOURCE_TRIGGER,
                            CONF_BUTTONS: list(self._trigger_buttons),
                            CONF_TRIGGERS: self._trigger_buttons,
                        },
                    )
                return await self.async_step_trigger_button()
        return self.async_show_form(
            step_id="trigger_button",
            description_placeholders={"number": str(self._button_index)},
            data_schema=vol.Schema(
                _trigger_fields(
                    user_input or {CONF_BUTTON_NAME: f"Button {self._button_index}"}
                )
            ),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return ButtonPressOptionsFlow()


class ButtonPressOptionsFlow(config_entries.OptionsFlow):
    """Set a device timeout and edit one button at a time."""

    def _detection_snapshot(self):
        controller = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        if controller is None:
            return None, {}
        return controller, {
            button_id: button.last_event_time
            for button_id, button in controller.buttons.items()
        }

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        errors = {}
        selected_button = user_input.get("button") if user_input else None
        detected = False
        if user_input is None:
            self._detection_controller, self._baseline = self._detection_snapshot()
        if user_input is not None:
            if user_input.get("detect_button"):
                controller, current = self._detection_snapshot()
                baseline = getattr(self, "_baseline", {})
                changed = [
                    button_id
                    for button_id, stamp in current.items()
                    if stamp is not None and stamp != baseline.get(button_id)
                ]
                if controller is None or controller is not getattr(
                    self, "_detection_controller", None
                ):
                    errors["base"] = "button_detection_unavailable"
                elif not changed:
                    errors["base"] = "no_button_detected"
                elif len(changed) > 1:
                    errors["base"] = "multiple_buttons_detected"
                else:
                    selected_button = changed[0]
                    detected = True
                self._detection_controller, self._baseline = controller, current
            if (
                not errors
                and selected_button not in self.config_entry.data[CONF_BUTTONS]
            ):
                errors["base"] = "select_button"
            if not errors and not detected:
                self._timeout = user_input[CONF_TIMEOUT]
                self._button_id = selected_button
                return await self.async_step_button()
        definitions = self.config_entry.options.get(
            CONF_TRIGGERS, self.config_entry.data.get(CONF_TRIGGERS, {})
        )
        button_options = [
            {
                "value": button_id,
                "label": f"{index:02} · {definitions.get(button_id, {}).get(CONF_BUTTON_NAME, button_id)}",
            }
            for index, button_id in enumerate(
                self.config_entry.data[CONF_BUTTONS], start=1
            )
        ]
        button_field = (
            vol.Optional("button", default=selected_button)
            if selected_button in self.config_entry.data[CONF_BUTTONS]
            else vol.Optional("button")
        )
        return self.async_show_form(
            step_id="init",
            errors=errors,
            description_placeholders={"layout": _button_diagram(len(button_options))},
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_TIMEOUT,
                        default=(
                            user_input[CONF_TIMEOUT]
                            if user_input is not None
                            else self.config_entry.options.get(
                                CONF_TIMEOUT, DEFAULT_TIMEOUT
                            )
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=3600)),
                    button_field: selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=button_options,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Optional("detect_button", default=False): bool,
                }
            ),
        )

    async def async_step_button(self, user_input: dict[str, Any] | None = None):
        options = dict(self.config_entry.options)
        buttons = dict(options.get(CONF_BUTTONS, {}))
        existing = buttons.get(self._button_id, {})
        trigger_mode = self.config_entry.data.get(CONF_SOURCE) == SOURCE_TRIGGER
        triggers = dict(
            options.get(CONF_TRIGGERS, self.config_entry.data.get(CONF_TRIGGERS, {}))
        )
        errors = {}
        if user_input is not None and trigger_mode:
            if not await _validate_triggers(self.hass, user_input):
                errors["base"] = "invalid_triggers"
            else:
                triggers[self._button_id] = {
                    key: user_input[key]
                    for key in (CONF_BUTTON_NAME, *TRIGGER_EVENTS)
                    if key in user_input
                }
        if user_input is not None and not errors:
            buttons[self._button_id] = {
                key: user_input[key]
                for key in (CONF_REPEAT_MODE, CONF_INTERVAL, CONF_MAX_REPEATS)
            }
            options.update({CONF_TIMEOUT: self._timeout, CONF_BUTTONS: buttons})
            if trigger_mode:
                options[CONF_TRIGGERS] = triggers
            if user_input.get("configure_light", False) and user_input.get(
                "configure_actions", False
            ):
                errors["base"] = "choose_one_configuration"
            elif user_input.get("configure_light", False):
                self._pending_options = options
                return await self.async_step_light_gesture()
            elif user_input.get("configure_actions", False):
                self._pending_options = options
                return await self.async_step_actions_gesture()
            else:
                return self.async_create_entry(title="", data=options)
        fields = {
            vol.Required(
                CONF_REPEAT_MODE, default=existing.get(CONF_REPEAT_MODE, DEFAULT_MODE)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(MODES),
                    translation_key="repeat_mode",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_INTERVAL, default=existing.get(CONF_INTERVAL, DEFAULT_INTERVAL)
            ): vol.All(vol.Coerce(int), vol.Range(min=100, max=60000)),
            vol.Required(
                CONF_MAX_REPEATS,
                default=existing.get(CONF_MAX_REPEATS, DEFAULT_MAX_REPEATS),
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=1000)),
            vol.Optional("configure_light", default=False): bool,
            vol.Optional("configure_actions", default=False): bool,
        }
        if trigger_mode:
            fields.update(
                _trigger_fields(user_input or triggers.get(self._button_id, {}))
            )
        return self.async_show_form(
            step_id="button",
            description_placeholders={
                "button": f"{self.config_entry.data[CONF_BUTTONS].index(self._button_id) + 1:02} · {self._button_id}",
                "device_id": escape(self.config_entry.data[CONF_DEVICE_ID]).replace(
                    "`", "&#96;"
                ),
                "button_id": escape(self._button_id).replace("`", "&#96;"),
            },
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_light_gesture(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            self._gesture = user_input[CONF_GESTURE]
            return await self.async_step_light_action()
        return self.async_show_form(
            step_id="light_gesture",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_GESTURE): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(LIGHT_GESTURES),
                            translation_key="gesture",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_light_action(self, user_input: dict[str, Any] | None = None):
        bindings = dict(self._pending_options.get(CONF_LIGHT_BINDINGS, {}))
        button_bindings = dict(bindings.get(self._button_id, {}))
        existing = button_bindings.get(self._gesture, {})
        errors = {}
        if user_input is not None:
            action = user_input[CONF_ACTION]
            light = user_input.get(CONF_LIGHT)
            if action not in LIGHT_ACTIONS:
                errors["base"] = "invalid_light_action"
            elif user_input.get("configure_parameters") and action not in (
                "turn_on",
                "toggle",
            ):
                errors["base"] = "parameters_not_available"
            elif action != "none" and (
                not isinstance(light, str)
                or not light.startswith("light.")
                or self.hass.states.get(light) is None
            ):
                errors["base"] = "invalid_light"
            else:
                if action == "none":
                    button_bindings.pop(self._gesture, None)
                else:
                    binding = {
                        CONF_ACTION: action,
                        CONF_LIGHT: light,
                    }
                    if (
                        existing.get(CONF_ACTION) == action
                        and existing.get(CONF_LIGHT) == light
                        and CONF_LIGHT_DATA in existing
                    ):
                        binding[CONF_LIGHT_DATA] = existing[CONF_LIGHT_DATA]
                    button_bindings[self._gesture] = binding
                if button_bindings:
                    bindings[self._button_id] = button_bindings
                else:
                    bindings.pop(self._button_id, None)
                self._pending_options[CONF_LIGHT_BINDINGS] = bindings
                if user_input.get("configure_parameters") and action in (
                    "turn_on",
                    "toggle",
                ):
                    return await self.async_step_light_parameters()
                return self.async_create_entry(title="", data=self._pending_options)
        current = user_input if user_input is not None else existing
        light_field = (
            vol.Optional(CONF_LIGHT, default=current[CONF_LIGHT])
            if CONF_LIGHT in current
            else vol.Optional(CONF_LIGHT)
        )
        return self.async_show_form(
            step_id="light_action",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ACTION, default=current.get(CONF_ACTION, "none")
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(LIGHT_ACTIONS),
                            translation_key="light_action",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    light_field: selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="light")
                    ),
                    vol.Optional("configure_parameters", default=False): bool,
                }
            ),
        )

    async def async_step_light_parameters(
        self, user_input: dict[str, Any] | None = None
    ):
        binding = self._pending_options[CONF_LIGHT_BINDINGS][self._button_id][
            self._gesture
        ]
        existing = binding.get(CONF_LIGHT_DATA, {})
        errors = {}
        if user_input is not None:
            color_mode = user_input.get("color_mode", "none")
            if user_input.get("clear_parameters"):
                binding[CONF_LIGHT_DATA] = {}
                return self.async_create_entry(title="", data=self._pending_options)
            if color_mode not in ("none", "rgb_color", "color_temp_kelvin"):
                errors["base"] = "invalid_color_mode"
            elif color_mode != "none" and color_mode not in user_input:
                errors["base"] = "color_value_required"
            else:
                binding[CONF_LIGHT_DATA] = {
                    key: value
                    for key, value in user_input.items()
                    if key
                    not in (
                        "color_mode",
                        "clear_parameters",
                        "rgb_color",
                        "color_temp_kelvin",
                    )
                    or key == color_mode
                }
                return self.async_create_entry(title="", data=self._pending_options)
        current = user_input if user_input is not None else existing
        color_mode = current.get(
            "color_mode",
            "rgb_color"
            if "rgb_color" in current
            else "color_temp_kelvin"
            if "color_temp_kelvin" in current
            else "none",
        )
        fields = {
            vol.Required("color_mode", default=color_mode): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=["none", "rgb_color", "color_temp_kelvin"],
                    translation_key="color_mode",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )
        }
        for key, validator in (
            ("brightness_pct", vol.All(vol.Coerce(int), vol.Range(min=1, max=100))),
            ("rgb_color", selector.ColorRGBSelector()),
            (
                "color_temp_kelvin",
                vol.All(vol.Coerce(int), vol.Range(min=1000, max=100000)),
            ),
            ("transition", vol.All(vol.Coerce(float), vol.Range(min=0, max=3600))),
            ("effect", str),
        ):
            field = (
                vol.Optional(key, default=current[key])
                if key in current
                else vol.Optional(key)
            )
            fields[field] = validator
        fields[vol.Optional("clear_parameters", default=False)] = bool
        return self.async_show_form(
            step_id="light_parameters", errors=errors, data_schema=vol.Schema(fields)
        )

    async def async_step_actions_gesture(
        self, user_input: dict[str, Any] | None = None
    ):
        if user_input is not None:
            if user_input.get(CONF_GESTURE) in ACTION_GESTURES:
                self._gesture = user_input[CONF_GESTURE]
                return await self.async_step_actions()
            errors = {"base": "invalid_gesture"}
        else:
            errors = {}
        return self.async_show_form(
            step_id="actions_gesture",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_GESTURE): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(ACTION_GESTURES),
                            translation_key="gesture",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_actions(self, user_input: dict[str, Any] | None = None):
        bindings = dict(self._pending_options.get(CONF_ACTION_BINDINGS, {}))
        button_bindings = dict(bindings.get(self._button_id, {}))
        existing = button_bindings.get(self._gesture, [])
        errors = {}
        if user_input is not None:
            actions = user_input.get(CONF_ACTIONS, [])
            try:
                await async_validate_actions_config(
                    self.hass, cv.SCRIPT_SCHEMA(deepcopy(actions))
                )
            except (vol.Invalid, HomeAssistantError, ValueError) as err:
                _LOGGER.warning("Invalid action sequence: %s", err)
                errors["base"] = "invalid_actions"
            else:
                if actions:
                    button_bindings[self._gesture] = actions
                else:
                    button_bindings.pop(self._gesture, None)
                if button_bindings:
                    bindings[self._button_id] = button_bindings
                else:
                    bindings.pop(self._button_id, None)
                self._pending_options[CONF_ACTION_BINDINGS] = bindings
                return self.async_create_entry(title="", data=self._pending_options)
        return self.async_show_form(
            step_id="actions",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_ACTIONS,
                        default=(
                            user_input.get(CONF_ACTIONS, [])
                            if user_input is not None
                            else existing
                        ),
                    ): selector.ActionSelector()
                }
            ),
        )
