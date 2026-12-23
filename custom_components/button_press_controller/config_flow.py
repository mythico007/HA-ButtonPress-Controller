"""UI configuration for event entities and user-selected triggers."""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.trigger import async_validate_trigger_config

from .const import (
    CONF_BUTTON_COUNT,
    CONF_BUTTON_NAME,
    CONF_BUTTONS,
    CONF_DEVICE_ID,
    CONF_INTERVAL,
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
    MODES,
    SOURCE_ENTITY,
    SOURCE_TRIGGER,
    TRIGGER_EVENTS,
)

_LOGGER = logging.getLogger(__name__)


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
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_BUTTONS, default=available
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=available,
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

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            self._timeout = user_input[CONF_TIMEOUT]
            self._button_id = user_input["button"]
            return await self.async_step_button()
        definitions = self.config_entry.options.get(
            CONF_TRIGGERS, self.config_entry.data.get(CONF_TRIGGERS, {})
        )
        button_options = [
            {
                "value": button_id,
                "label": definitions.get(button_id, {}).get(
                    CONF_BUTTON_NAME, button_id
                ),
            }
            for button_id in self.config_entry.data[CONF_BUTTONS]
        ]
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_TIMEOUT,
                        default=self.config_entry.options.get(
                            CONF_TIMEOUT, DEFAULT_TIMEOUT
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=3600)),
                    vol.Required("button"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=button_options,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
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
            options.update({CONF_TIMEOUT: self._timeout, CONF_BUTTONS: buttons})
            if trigger_mode:
                options[CONF_TRIGGERS] = triggers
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
        }
        if trigger_mode:
            fields.update(
                _trigger_fields(user_input or triggers.get(self._button_id, {}))
            )
        return self.async_show_form(
            step_id="button",
            description_placeholders={"button": self._button_id},
            data_schema=vol.Schema(fields),
            errors=errors,
        )
