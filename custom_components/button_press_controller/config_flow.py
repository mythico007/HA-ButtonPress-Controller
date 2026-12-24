"""UI configuration for event entities and user-selected triggers."""

from __future__ import annotations

import logging
import math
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

from .actions import (
    LIGHT_EFFECTS,
    LIGHT_PREDEFINED,
    PREDEFINED_KINDS,
    SWITCH_PREDEFINED,
    light_parameters,
    predefined_actions,
    summarize_bindings,
)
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
    CONF_MAX_REPEATS,
    CONF_NAME,
    CONF_OPERATING_MODE,
    CONF_PUBLISH_EVENTS,
    CONF_REPEAT_MODE,
    CONF_SOURCE,
    CONF_SOURCE_PROTOCOL,
    CONF_TIMEOUT,
    CONF_TRIGGERS,
    CONFIG_VERSION,
    DEFAULT_INTERVAL,
    DEFAULT_MAX_REPEATS,
    DEFAULT_MODE,
    DEFAULT_OPERATING_MODE,
    DEFAULT_PUBLISH_EVENTS,
    DEFAULT_TIMEOUT,
    DOMAIN,
    EVENT_BUS_SOURCES,
    EVENT_TYPE,
    MODE_EVENT_ONLY,
    MODES,
    OPERATING_MODES,
    PROTOCOL_TRIGGER,
    PROTOCOL_UNKNOWN,
    SOURCE_ENTITY,
    SOURCE_TRIGGER,
    SOURCE_ZHA,
    SOURCE_ZWAVE,
    TRIGGER_EVENTS,
)
from .light_effect import supports_transition

_LOGGER = logging.getLogger(__name__)


def _supports_light_effect(state, action: str) -> bool:
    modes = set(getattr(state, "attributes", {}).get("supported_color_modes") or [])
    if action == "temperature_gradient":
        return "color_temp" in modes
    return bool(modes.intersection({"hs", "xy", "rgb", "rgbw", "rgbww"}))


def _valid_effect_params(state, action: str, params: dict) -> bool:
    step = params.get("effect_brightness_step")
    steps = params.get("steps")
    if (
        isinstance(step, bool)
        or not isinstance(step, int)
        or not -100 <= step <= 100
        or step == 0
        or isinstance(steps, bool)
        or not isinstance(steps, int)
        or not 1 <= steps <= 100
    ):
        return False
    transition = params.get("transition", 0)
    if (
        isinstance(transition, bool)
        or not isinstance(transition, (int, float))
        or not math.isfinite(transition)
        or not 0 <= transition <= 3600
    ):
        return False
    if transition > 0 and not supports_transition(getattr(state, "attributes", {})):
        return False
    if action == "rgb_gradient":
        colors = (params.get("start_color"), params.get("end_color"))
        return all(
            isinstance(color, (list, tuple))
            and len(color) == 3
            and all(
                isinstance(value, int)
                and not isinstance(value, bool)
                and 0 <= value <= 255
                for value in color
            )
            and any(color)
            for color in colors
        ) and tuple(colors[0]) != tuple(colors[1])
    if action == "temperature_gradient":
        attrs = getattr(state, "attributes", {})
        low = attrs.get("min_color_temp_kelvin")
        high = attrs.get("max_color_temp_kelvin")
        start, end = params.get("start_kelvin"), params.get("end_kelvin")
        return (
            all(
                isinstance(value, (int, float)) and not isinstance(value, bool)
                for value in (low, high)
            )
            and isinstance(start, int)
            and not isinstance(start, bool)
            and isinstance(end, int)
            and not isinstance(end, bool)
            and low <= start <= high
            and low <= end <= high
            and start != end
        )
    return True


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


_SOURCE_DOMAINS = {SOURCE_ZHA: "zha", SOURCE_ZWAVE: "zwave_js"}


def _provides(device, source: str) -> bool:
    """True if a registered device belongs to the integration of the source."""
    if device is None:
        return False
    identifiers = getattr(device, "identifiers", None)
    if identifiers is None:
        return True
    return any(item[0] == _SOURCE_DOMAINS[source] for item in identifiers)


def _protocol(hass, device_id: str, chosen: list[str]) -> str:
    """Name the integration that provides the chosen event entities."""
    registry = er.async_get(hass)
    platforms = {
        entry.platform
        for entry in er.async_entries_for_device(registry, device_id)
        if entry.entity_id in chosen
    }
    return platforms.pop() if len(platforms) == 1 else PROTOCOL_UNKNOWN


def _mode_fields(current: dict) -> dict:
    return {
        vol.Required(
            CONF_OPERATING_MODE,
            default=current.get(CONF_OPERATING_MODE, DEFAULT_OPERATING_MODE),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=list(OPERATING_MODES),
                translation_key="operating_mode",
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(
            CONF_PUBLISH_EVENTS,
            default=current.get(CONF_PUBLISH_EVENTS, DEFAULT_PUBLISH_EVENTS),
        ): bool,
    }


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

    VERSION = CONFIG_VERSION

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
            elif source in EVENT_BUS_SOURCES and not _provides(device, source):
                errors["base"] = "wrong_device_source"
            elif source == SOURCE_ENTITY and not _entities(self.hass, device_id):
                errors["base"] = "no_buttons"
            else:
                if device is None:
                    device_id = f"virtual_{uuid4().hex}"
                await self.async_set_unique_id(device_id)
                self._abort_if_unique_id_configured()
                self._device_id = device_id
                self._source = source
                self._device_name = (
                    device.name_by_user or device.name or device_id
                    if device is not None
                    else virtual_name
                )
                if source == SOURCE_ENTITY:
                    return await self.async_step_buttons()
                if source in EVENT_BUS_SOURCES:
                    return await self.async_step_button_count()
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
                            options=[
                                SOURCE_ENTITY,
                                SOURCE_TRIGGER,
                                SOURCE_ZHA,
                                SOURCE_ZWAVE,
                            ],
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
                self._entry_data = {
                    CONF_DEVICE_ID: self._device_id,
                    CONF_BUTTONS: chosen,
                    CONF_SOURCE_PROTOCOL: _protocol(self.hass, self._device_id, chosen),
                }
                return await self.async_step_mode()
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

    async def async_step_button_count(self, user_input: dict[str, Any] | None = None):
        """Number the buttons of a ZHA or Z-Wave JS device (button_1 … button_n)."""
        if user_input is not None:
            count = user_input[CONF_BUTTON_COUNT]
            self._entry_data = {
                CONF_DEVICE_ID: self._device_id,
                CONF_SOURCE: self._source,
                CONF_SOURCE_PROTOCOL: _SOURCE_DOMAINS[self._source],
                CONF_BUTTONS: [f"button_{n}" for n in range(1, count + 1)],
            }
            return await self.async_step_mode()
        return self.async_show_form(
            step_id="button_count",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_BUTTON_COUNT, default=1): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=32)
                    )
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
                    self._entry_data = {
                        CONF_DEVICE_ID: self._device_id,
                        CONF_SOURCE: SOURCE_TRIGGER,
                        CONF_SOURCE_PROTOCOL: PROTOCOL_TRIGGER,
                        CONF_BUTTONS: list(self._trigger_buttons),
                        CONF_TRIGGERS: self._trigger_buttons,
                    }
                    return await self.async_step_mode()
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

    async def async_step_mode(self, user_input: dict[str, Any] | None = None):
        """Choose Managed Actions or Event Only before the entry is created."""
        errors = {}
        if user_input is not None:
            mode = user_input.get(CONF_OPERATING_MODE, DEFAULT_OPERATING_MODE)
            publish = user_input.get(CONF_PUBLISH_EVENTS, DEFAULT_PUBLISH_EVENTS)
            if mode not in OPERATING_MODES:
                errors["base"] = "invalid_mode"
            elif mode == MODE_EVENT_ONLY and not publish:
                errors["base"] = "nothing_enabled"
            else:
                return self.async_create_entry(
                    title=self._device_name,
                    data=self._entry_data,
                    options={
                        CONF_OPERATING_MODE: mode,
                        CONF_PUBLISH_EVENTS: bool(publish),
                    },
                )
        return self.async_show_form(
            step_id="mode",
            errors=errors,
            data_schema=vol.Schema(_mode_fields(user_input or {})),
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return ButtonPressOptionsFlow()


class ButtonPressOptionsFlow(config_entries.OptionsFlow):
    """Set a device timeout and edit one button at a time."""

    def _button_ids(self) -> list[str]:
        """Configured buttons plus sub-buttons the controller discovered at runtime."""
        ids = list(self.config_entry.data[CONF_BUTTONS])
        controller = (
            getattr(self.hass, "data", {})
            .get(DOMAIN, {})
            .get(getattr(self.config_entry, "entry_id", None))
        )
        if controller is not None:
            ids += [key for key in controller.buttons if key not in ids]
        return ids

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
            if not errors and selected_button not in self._button_ids():
                errors["base"] = "select_button"
            if not errors and not detected:
                mode = user_input.get(
                    CONF_OPERATING_MODE,
                    self.config_entry.options.get(
                        CONF_OPERATING_MODE, DEFAULT_OPERATING_MODE
                    ),
                )
                publish = user_input.get(
                    CONF_PUBLISH_EVENTS,
                    self.config_entry.options.get(
                        CONF_PUBLISH_EVENTS, DEFAULT_PUBLISH_EVENTS
                    ),
                )
                if mode not in OPERATING_MODES:
                    errors["base"] = "invalid_mode"
                elif mode == MODE_EVENT_ONLY and not publish:
                    errors["base"] = "nothing_enabled"
            if not errors and not detected:
                self._timeout = user_input[CONF_TIMEOUT]
                self._mode = mode
                self._publish = bool(publish)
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
            for index, button_id in enumerate(self._button_ids(), start=1)
        ]
        button_field = (
            vol.Optional("button", default=selected_button)
            if selected_button in self._button_ids()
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
                    **_mode_fields(
                        user_input
                        if user_input is not None
                        else self.config_entry.options
                    ),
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
            options.update(
                {
                    CONF_TIMEOUT: self._timeout,
                    CONF_BUTTONS: buttons,
                    CONF_OPERATING_MODE: getattr(
                        self,
                        "_mode",
                        options.get(CONF_OPERATING_MODE, DEFAULT_OPERATING_MODE),
                    ),
                    CONF_PUBLISH_EVENTS: getattr(
                        self,
                        "_publish",
                        options.get(CONF_PUBLISH_EVENTS, DEFAULT_PUBLISH_EVENTS),
                    ),
                }
            )
            if trigger_mode:
                options[CONF_TRIGGERS] = triggers
            chosen = [
                key
                for key in (
                    "configure_actions",
                    "configure_predefined",
                    "manage_assignments",
                )
                if user_input.get(key, False)
            ]
            if len(chosen) > 1:
                errors["base"] = "choose_one_configuration"
            elif chosen == ["manage_assignments"]:
                self._pending_options = options
                return await self.async_step_assignments()
            elif chosen == ["configure_actions"]:
                self._pending_options = options
                return await self.async_step_actions_gesture()
            elif chosen == ["configure_predefined"]:
                self._pending_options = options
                return await self.async_step_predefined()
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
            vol.Optional("configure_actions", default=False): bool,
            vol.Optional("configure_predefined", default=False): bool,
            vol.Optional("manage_assignments", default=False): bool,
        }
        if trigger_mode:
            fields.update(
                _trigger_fields(user_input or triggers.get(self._button_id, {}))
            )
        return self.async_show_form(
            step_id="button",
            description_placeholders={
                "button": f"{self._button_ids().index(self._button_id) + 1:02} · {self._button_id}",
                "device_id": escape(self.config_entry.data[CONF_DEVICE_ID]).replace(
                    "`", "&#96;"
                ),
                "button_id": escape(self._button_id).replace("`", "&#96;"),
            },
            data_schema=vol.Schema(fields),
            errors=errors,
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

    async def async_step_assignments(self, user_input: dict[str, Any] | None = None):
        """Show a button's assignments; reset them or copy from another button."""
        bindings = dict(self._pending_options.get(CONF_ACTION_BINDINGS, {}))
        others = [key for key in self._button_ids() if key != self._button_id]
        errors = {}
        if user_input is not None:
            operation = user_input.get("operation", "none")
            source = user_input.get("source_button")
            if operation == "reset":
                bindings.pop(self._button_id, None)
            elif operation == "copy_from":
                if source not in others or not bindings.get(source):
                    errors["base"] = "nothing_to_copy"
                else:
                    bindings[self._button_id] = deepcopy(bindings[source])
            elif operation != "none":
                errors["base"] = "invalid_operation"
            if not errors:
                self._pending_options[CONF_ACTION_BINDINGS] = bindings
                return self.async_create_entry(title="", data=self._pending_options)
        return self.async_show_form(
            step_id="assignments",
            errors=errors,
            description_placeholders={
                "summary": summarize_bindings(bindings.get(self._button_id))
            },
            data_schema=vol.Schema(
                {
                    vol.Required("operation", default="none"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=["none", "reset", "copy_from"],
                            translation_key="assignment_operation",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Optional("source_button"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=others, mode=selector.SelectSelectorMode.DROPDOWN
                        )
                    ),
                }
            ),
        )

    def _store_actions(self, actions: list[dict[str, Any]]) -> dict[str, Any]:
        """Save (or clear) the action list of the selected gesture and button."""
        bindings = dict(self._pending_options.get(CONF_ACTION_BINDINGS, {}))
        button_bindings = dict(bindings.get(self._button_id, {}))
        if actions:
            button_bindings[self._gesture] = actions
        else:
            button_bindings.pop(self._gesture, None)
        if button_bindings:
            bindings[self._button_id] = button_bindings
        else:
            bindings.pop(self._button_id, None)
        self._pending_options[CONF_ACTION_BINDINGS] = bindings
        return self._pending_options

    async def async_step_predefined(self, user_input: dict[str, Any] | None = None):
        """Choose the gesture and the kind of predefined action."""
        errors = {}
        current = self._pending_options.get(CONF_ACTION_BINDINGS, {}).get(
            self._button_id, {}
        )
        chosen = user_input or {}
        if user_input is not None:
            gesture, kind = user_input.get(CONF_GESTURE), user_input.get("kind")
            if gesture not in ACTION_GESTURES:
                errors["base"] = "invalid_gesture"
            elif kind not in PREDEFINED_KINDS:
                errors["base"] = "invalid_action_kind"
            elif (
                kind != "none"
                and gesture in current
                and not user_input.get("confirm_overwrite")
            ):
                errors["base"] = "confirm_overwrite"
            else:
                self._gesture, self._kind = gesture, kind
                if kind == "none":
                    return self.async_create_entry(
                        title="", data=self._store_actions([])
                    )
                return await self.async_step_predefined_target()
        return self.async_show_form(
            step_id="predefined",
            errors=errors,
            description_placeholders={"summary": summarize_bindings(current)},
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_GESTURE, default=chosen.get(CONF_GESTURE, "single_press")
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(ACTION_GESTURES),
                            translation_key="gesture",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required(
                        "kind", default=chosen.get("kind", "none")
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=list(PREDEFINED_KINDS),
                            translation_key="predefined_kind",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Optional("confirm_overwrite", default=False): bool,
                }
            ),
        )

    async def async_step_predefined_target(
        self, user_input: dict[str, Any] | None = None
    ):
        """Choose the target entity and, for lights and switches, the action."""
        kind = self._kind
        errors = {}
        if user_input is not None:
            entity_id = user_input.get("entity_id")
            action = user_input.get(CONF_ACTION)
            valid_actions = {"light": LIGHT_PREDEFINED, "switch": SWITCH_PREDEFINED}
            if (
                not isinstance(entity_id, str)
                or not entity_id.startswith(f"{kind}.")
                or self.hass.states.get(entity_id) is None
            ):
                errors["base"] = "invalid_entity"
            elif kind == "light" and self._gesture == "long_press_repeat":
                self._entity_id = entity_id
                return await self.async_step_predefined_light_action()
            elif kind in valid_actions and action not in valid_actions[kind]:
                errors["base"] = "invalid_light_action"
            elif action in LIGHT_EFFECTS and self._gesture != "long_press_repeat":
                errors["base"] = "effect_repeat_only"
            else:
                self._entity_id, self._action = entity_id, action
                if kind == "light" and light_parameters(action):
                    return await self.async_step_predefined_params()
                return self.async_create_entry(
                    title="",
                    data=self._store_actions(
                        predefined_actions(kind, entity_id, action)
                    ),
                )
        fields: dict[Any, Any] = {
            vol.Required("entity_id"): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=kind)
            )
        }
        if kind in ("light", "switch") and not (
            kind == "light" and self._gesture == "long_press_repeat"
        ):
            actions = SWITCH_PREDEFINED
            if kind == "light":
                actions = tuple(
                    item for item in LIGHT_PREDEFINED if item not in LIGHT_EFFECTS
                )
            fields[vol.Required(CONF_ACTION)] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(actions),
                    translation_key="predefined_action",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )
        return self.async_show_form(
            step_id="predefined_target",
            errors=errors,
            data_schema=vol.Schema(fields),
        )

    async def async_step_predefined_light_action(
        self, user_input: dict[str, Any] | None = None
    ):
        """Offer repeat actions supported by the previously selected light."""
        state = self.hass.states.get(self._entity_id)
        actions = [
            action
            for action in LIGHT_PREDEFINED
            if action not in LIGHT_EFFECTS or _supports_light_effect(state, action)
        ]
        errors = {}
        if user_input is not None:
            action = user_input.get(CONF_ACTION)
            if state is None:
                errors["base"] = "invalid_entity"
            elif action not in LIGHT_PREDEFINED:
                errors["base"] = "invalid_light_action"
            elif action not in actions:
                errors["base"] = "unsupported_light_effect"
            else:
                self._action = action
                if light_parameters(action):
                    return await self.async_step_predefined_params()
                return self.async_create_entry(
                    title="",
                    data=self._store_actions(
                        predefined_actions("light", self._entity_id, action)
                    ),
                )
        return self.async_show_form(
            step_id="predefined_light_action",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ACTION): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=actions,
                            translation_key="predefined_action",
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_predefined_params(
        self, user_input: dict[str, Any] | None = None
    ):
        """Show only the parameters that are relevant for the chosen light action."""
        relevant = light_parameters(self._action)

        def percent_selector(minimum: int):
            return vol.All(
                vol.Coerce(int),
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=minimum,
                        max=100,
                        step=1,
                        unit_of_measurement="%",
                        mode=selector.NumberSelectorMode.SLIDER,
                    )
                ),
                vol.Coerce(int),
            )

        validators = {
            "brightness_pct": percent_selector(1),
            "brightness_step": percent_selector(1),
            "effect_brightness_step": percent_selector(-100),
            "color_temp_kelvin": vol.All(
                vol.Coerce(int), vol.Range(min=1000, max=100000)
            ),
            "transition": vol.All(vol.Coerce(float), vol.Range(min=0, max=3600)),
            "steps": vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
            "start_color": selector.ColorRGBSelector(),
            "end_color": selector.ColorRGBSelector(),
            "start_kelvin": vol.All(vol.Coerce(int), vol.Range(min=1000, max=100000)),
            "end_kelvin": vol.All(vol.Coerce(int), vol.Range(min=1000, max=100000)),
        }
        required = {
            "brightness_pct",
            "brightness_step",
            "color_temp_kelvin",
            "steps",
            "effect_brightness_step",
            "start_color",
            "end_color",
            "start_kelvin",
            "end_kelvin",
        }
        errors = {}
        if user_input is not None:
            params = {key: user_input[key] for key in relevant if key in user_input}
            state = self.hass.states.get(self._entity_id)
            if any(key in required and key not in params for key in relevant):
                errors["base"] = "parameter_required"
            elif self._action in LIGHT_EFFECTS and state is None:
                errors["base"] = "invalid_entity"
            elif self._action in LIGHT_EFFECTS and not _supports_light_effect(
                state, self._action
            ):
                errors["base"] = "unsupported_light_effect"
            elif self._action in LIGHT_EFFECTS and not _valid_effect_params(
                state, self._action, params
            ):
                errors["base"] = "invalid_effect_parameters"
            else:
                return self.async_create_entry(
                    title="",
                    data=self._store_actions(
                        predefined_actions(
                            "light", self._entity_id, self._action, params
                        )
                    ),
                )
        defaults = {
            "brightness_step": 5,
            "effect_brightness_step": -5,
            "brightness_pct": 100,
            "steps": 10,
        }
        if self._action == "temperature_gradient":
            state = self.hass.states.get(self._entity_id)
            attrs = getattr(state, "attributes", None) or {}
            limits = {
                "start_kelvin": attrs.get("min_color_temp_kelvin"),
                "end_kelvin": attrs.get("max_color_temp_kelvin"),
            }
            valid_limits = {
                key: int(value)
                for key, value in limits.items()
                if isinstance(value, (int, float))
                and not isinstance(value, bool)
                and 1000 <= value <= 100000
                and value == int(value)
            }
            if len(valid_limits) < 2 or (
                valid_limits["start_kelvin"] < valid_limits["end_kelvin"]
            ):
                defaults.update(valid_limits)
            if (
                len(valid_limits) != 2
                or valid_limits["start_kelvin"] >= valid_limits["end_kelvin"]
            ) and not errors:
                errors["base"] = "invalid_temperature_limits"
        if user_input is not None:
            defaults.update(
                {key: user_input[key] for key in relevant if key in user_input}
            )
        fields = {}
        for key in relevant:
            marker = vol.Required if key in required else vol.Optional
            if key in defaults:
                fields[marker(key, default=defaults[key])] = validators[key]
            else:
                fields[marker(key)] = validators[key]
        return self.async_show_form(
            step_id="predefined_params",
            errors=errors,
            data_schema=vol.Schema(fields),
        )
