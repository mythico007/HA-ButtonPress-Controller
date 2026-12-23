"""Connect Home Assistant button sources to independent state machines."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from functools import partial

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event

from .button_controller import Button, Settings
from .const import (
    CONF_BUTTONS,
    CONF_DEVICE_ID,
    CONF_INTERVAL,
    CONF_MAX_REPEATS,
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
    SOURCE_ENTITY,
    SOURCE_TRIGGER,
    TRIGGER_EVENTS,
)
from .lovelace_resource import get_resource_manager

SIGNAL_UPDATE = f"{DOMAIN}_update"
_LOGGER = logging.getLogger(__name__)


class Controller:
    """Manage a device's listeners and independent button tasks."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.sequence = 0
        self.buttons: dict[str, Button] = {}
        self._unsubscribers = []
        self.source = entry.data.get(CONF_SOURCE, SOURCE_ENTITY)
        self._active = False
        options = entry.options
        for entity_id in entry.data[CONF_BUTTONS]:
            config = options.get(CONF_BUTTONS, {}).get(entity_id, {})
            settings = Settings(
                mode=config.get(CONF_REPEAT_MODE, DEFAULT_MODE),
                interval=config.get(CONF_INTERVAL, DEFAULT_INTERVAL) / 1000,
                max_repeats=config.get(CONF_MAX_REPEATS, DEFAULT_MAX_REPEATS),
                timeout=options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
            )
            button = Button(entity_id, settings, self.emit, self.changed)
            if self.source == SOURCE_ENTITY:
                state = hass.states.get(entity_id)
                button.baseline(state.state if state else None)
            else:
                button.available = True
            self.buttons[entity_id] = button

    @callback
    def changed(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def emit(self, entity_id: str, event_type: str, count: int) -> None:
        self.sequence += 1
        self.hass.bus.async_fire(
            EVENT_TYPE,
            {
                "device_id": self.entry.data[CONF_DEVICE_ID],
                "button_id": entity_id,
                "event_type": event_type,
                "timestamp": datetime.now(UTC).isoformat(),
                "sequence_number": self.sequence,
                "repeat_count": count,
            },
        )

    @callback
    def state_changed(self, event) -> None:
        data = event.data
        button = self.buttons[data["entity_id"]]
        old, new = data.get("old_state"), data.get("new_state")
        if new is None or new.state in ("unknown", "unavailable"):
            for other in self.buttons.values():
                other.stop("connection_lost")
        button.process(
            old.state if old else None,
            new.state if new else None,
            new.attributes.get("event_type") if new else None,
            new.attributes.get("press_count") if new else None,
        )

    @callback
    def start(self) -> None:
        self._active = True
        if self.source == SOURCE_ENTITY:
            self._unsubscribers.append(
                async_track_state_change_event(
                    self.hass, list(self.buttons), self.state_changed
                )
            )
        self._unsubscribers.append(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._on_stop)
        )

    async def async_attach_triggers(self) -> None:
        """Validate and attach each configured Home Assistant trigger."""
        if self.source != SOURCE_TRIGGER:
            return
        from homeassistant.exceptions import ConfigEntryNotReady
        from homeassistant.helpers.trigger import (
            async_initialize_triggers,
            async_validate_trigger_config,
        )

        configured = self.entry.options.get(
            CONF_TRIGGERS, self.entry.data.get(CONF_TRIGGERS, {})
        )
        for button_id in self.buttons:
            definition = configured[button_id]
            for event_type in TRIGGER_EVENTS:
                configs = definition.get(event_type, [])
                for config in configs:
                    if config.get("enabled") is False:
                        continue
                    validated = await async_validate_trigger_config(self.hass, [config])
                    remove = await async_initialize_triggers(
                        self.hass,
                        validated,
                        partial(self.triggered, button_id, event_type),
                        DOMAIN,
                        f"{self.entry.title}: {button_id} {event_type}",
                        _LOGGER.log,
                    )
                    if remove is None:
                        raise ConfigEntryNotReady(
                            f"Could not attach {event_type} trigger for {button_id}"
                        )
                    self._unsubscribers.append(remove)

    @callback
    def triggered(self, button_id, event_type, variables, context=None) -> None:
        """Forward a configured trigger, suppressing state restoration."""
        if not self._active:
            return
        trigger = variables.get("trigger", {})
        if (
            trigger.get("platform") == "state"
            or "from_state" in trigger
            or "to_state" in trigger
        ):
            old, new = trigger.get("from_state"), trigger.get("to_state")
            if (
                old is None
                or new is None
                or old.state in ("unknown", "unavailable")
                or new.state in ("unknown", "unavailable")
                or (old.state == new.state and trigger.get("attribute") is None)
            ):
                self.buttons[button_id].ignored_events += 1
                self.changed()
                return
        self.buttons[button_id].process_trigger(event_type)

    @callback
    def _on_stop(self, _event) -> None:
        self.stop("shutdown")

    @callback
    def stop(self, reason: str) -> list[asyncio.Task]:
        self._active = False
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        return [
            task
            for button in self.buttons.values()
            if (task := button.stop(reason)) is not None
        ]

    def diagnostics(self) -> dict:
        definitions = self.entry.options.get(
            CONF_TRIGGERS, self.entry.data.get(CONF_TRIGGERS, {})
        )
        return {
            "device_id": self.entry.data[CONF_DEVICE_ID],
            "name": self.entry.title,
            "connected": (
                all(button.available for button in self.buttons.values())
                if self.source == SOURCE_ENTITY
                else None
            ),
            "sequence_number": self.sequence,
            "buttons": {
                key: {
                    **button.diagnostics(),
                    "source_type": self.source,
                    "source_entity": key if self.source == SOURCE_ENTITY else None,
                    "label": definitions.get(key, {}).get("button_name", key),
                }
                for key, button in self.buttons.items()
            },
        }


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the bundled dashboard resource and live diagnostics API."""
    from pathlib import Path

    from homeassistant.components.http import StaticPathConfig
    from homeassistant.components.websocket_api import async_register_command

    from .websocket import subscribe

    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                f"/{DOMAIN}/button-press-controller-card.js",
                str(
                    Path(__file__).parent
                    / "frontend"
                    / "button-press-controller-card.js"
                ),
                False,
            )
        ]
    )
    async_register_command(hass, subscribe)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller = Controller(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = controller
    controller.start()
    try:
        await controller.async_attach_triggers()
        await get_resource_manager(hass).async_register()
    except BaseException:
        tasks = controller.stop("setup_failed")
        hass.data[DOMAIN].pop(entry.entry_id)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        raise
    controller.changed()
    entry.async_on_unload(entry.add_update_listener(_async_update_options))
    return True


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller = hass.data[DOMAIN].pop(entry.entry_id)
    tasks = controller.stop("unloaded")
    controller.changed()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up integration-owned resources after the final entry is deleted."""
    await get_resource_manager(hass).async_remove_if_unused()
