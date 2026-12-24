"""Connect Home Assistant button sources to independent state machines."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event

from .actions import ActionDispatcher, convert_light_bindings
from .adapters import zha_event, zwave_notification
from .button_controller import Button, Settings
from .const import (
    CONF_ACTION_BINDINGS,
    CONF_BUTTONS,
    CONF_DEVICE_ID,
    CONF_INTERVAL,
    CONF_LIGHT_BINDINGS,
    CONF_MAX_REPEATS,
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
    MODE_MANAGED,
    OPERATING_MODES,
    PROTOCOL_TRIGGER,
    PROTOCOL_UNKNOWN,
    SOURCE_ENTITY,
    SOURCE_TRIGGER,
    SOURCE_ZHA,
    TRIGGER_EVENTS,
)
from .light_effect import register_light_effect
from .lovelace_resource import get_resource_manager

SIGNAL_UPDATE = f"{DOMAIN}_update"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)
_MAX_ACTION_TASKS = 64
_DUPLICATE_WINDOW = 0.05
_MIN_HOLD_SILENCE = 1.0


class Controller:
    """Manage a device's listeners and independent button tasks."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.sequence = 0
        self._hold_ids: dict[str, str] = {}
        self.buttons: dict[str, Button] = {}
        self._unsubscribers = []
        self.source = entry.data.get(CONF_SOURCE, SOURCE_ENTITY)
        self._active = False
        options = entry.options

        self.dispatcher = ActionDispatcher(hass, entry.title)
        self._store = None
        self._last_bus: dict[str, tuple[str, float]] = {}
        self._hold_last: dict[str, float] = {}
        self._hold_interval: dict[str, float] = {}
        self._hold_watchdogs: dict[str, asyncio.TimerHandle] = {}
        self.operating_mode = options.get(CONF_OPERATING_MODE, DEFAULT_OPERATING_MODE)
        if self.operating_mode not in OPERATING_MODES:
            _LOGGER.error("Invalid operating mode in %s", entry.title)
            self.operating_mode = DEFAULT_OPERATING_MODE
        self.publish_events = bool(
            options.get(CONF_PUBLISH_EVENTS, DEFAULT_PUBLISH_EVENTS)
        )
        self.source_protocol = entry.data.get(
            CONF_SOURCE_PROTOCOL,
            PROTOCOL_TRIGGER
            if entry.data.get(CONF_SOURCE) == SOURCE_TRIGGER
            else PROTOCOL_UNKNOWN,
        )
        for entity_id in entry.data[CONF_BUTTONS]:
            self._add_button(entity_id)
        for key in self._saved_button_ids():
            base = key.split("#", 1)[0]
            if "#" in key and base in self.buttons and key not in self.buttons:
                self._add_button(key)

    def _saved_button_ids(self) -> set[str]:
        options = self.entry.options
        found: set[str] = set(options.get(CONF_BUTTONS, {}))
        bindings = options.get(CONF_ACTION_BINDINGS, {})
        if isinstance(bindings, dict):
            found.update(key for key in bindings if isinstance(key, str))
        return found

    def _add_button(self, key: str) -> Button:
        """Create a button state machine; ``entity#sub`` keys share one entity."""
        options = self.entry.options
        config = options.get(CONF_BUTTONS, {}).get(key, {})
        settings = Settings(
            mode=config.get(CONF_REPEAT_MODE, DEFAULT_MODE),
            interval=config.get(CONF_INTERVAL, DEFAULT_INTERVAL) / 1000,
            max_repeats=config.get(CONF_MAX_REPEATS, DEFAULT_MAX_REPEATS),
            timeout=options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
        )
        button = Button(key, settings, self.emit, self.changed, self.pending_tasks)
        if self.source == SOURCE_ENTITY:
            state = self.hass.states.get(key.split("#", 1)[0])
            button.baseline(state.state if state else None)
        else:
            button.available = True
        self.buttons[key] = button
        return button

    @callback
    def changed(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def emit(self, entity_id: str, event_type: str, count: int) -> None:
        self.sequence += 1
        event_data = {
            "device_id": self.entry.data[CONF_DEVICE_ID],
            "button_id": entity_id,
            "event_type": event_type,
            "timestamp": datetime.now(UTC).isoformat(),
            "source_protocol": self.source_protocol,
            "sequence_number": self.sequence,
            "repeat_count": count,
        }
        if self.publish_events:
            self.hass.bus.async_fire(EVENT_TYPE, event_data)
        if self.operating_mode == MODE_MANAGED and self._active:
            if event_type == "long_press_start":
                self._hold_ids[entity_id] = uuid4().hex
            action_data = dict(event_data)
            if event_type == "long_press_repeat":
                action_data["hold_id"] = self._hold_ids.get(entity_id)
            self.dispatcher.dispatch(entity_id, event_type, action_data)

    def pending_tasks(self, button_id: str) -> list[asyncio.Task]:
        """Unfinished action tasks of a button, used to pace long-press repeats."""
        tasks = []
        task = self.dispatcher.pending(button_id)
        if task is not None:
            tasks.append(task)

        return tasks

    async def async_prepare_actions(self) -> None:
        """Validate saved sequences and prepare Home Assistant script runners."""
        await self.dispatcher.async_prepare(
            self.entry.options.get(CONF_ACTION_BINDINGS, {}), self.buttons
        )

    @property
    def _scripts(self) -> dict:
        return self.dispatcher.scripts

    @callback
    def state_changed(self, event) -> None:
        data = event.data
        entity_id = data["entity_id"]
        old, new = data.get("old_state"), data.get("new_state")
        # Zigbee2MQTT event entities report the physical button as an attribute.
        sub = new.attributes.get("button") if new else None
        key = f"{entity_id}#{sub}" if sub not in (None, "") else entity_id
        button = self.buttons.get(key)
        if button is None:
            button = self._add_button(key)
            if self._store is not None:
                self._store.async_delay_save(self._discovered, 1)
            if old is not None:
                button.baseline(old.state)
        if new is None or new.state in ("unknown", "unavailable"):
            for other in self.buttons.values():
                other.stop("connection_lost")
                if other.entity_id.split("#", 1)[0] == entity_id:
                    other.available = False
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
                    self.hass, list(self.entry.data[CONF_BUTTONS]), self.state_changed
                )
            )
        elif self.source in EVENT_BUS_SOURCES:
            self._unsubscribers.append(
                self.hass.bus.async_listen(
                    "zha_event"
                    if self.source == SOURCE_ZHA
                    else "zwave_js_value_notification",
                    self._bus_event,
                )
            )
        self._unsubscribers.append(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._on_stop)
        )

    @callback
    def _bus_event(self, event) -> None:
        """Handle zha_event / zwave_js_value_notification for this device."""
        data = event.data
        if not self._active or data.get("device_id") != self.entry.data[CONF_DEVICE_ID]:
            return
        parse = zha_event if self.source == SOURCE_ZHA else zwave_notification
        result = parse(data)
        if result is None:
            _LOGGER.debug("Ignoring unsupported %s event: %s", self.source, data)
            return
        key, gesture = result
        button = self.buttons.get(key)
        if button is None:
            _LOGGER.debug("Ignoring event for unconfigured button %s", key)
            return
        loop = asyncio.get_running_loop()
        now = loop.time()
        last = self._last_bus.get(key)
        self._last_bus[key] = (gesture, now)
        if (
            last is not None
            and last[0] == gesture
            and now - last[1] < _DUPLICATE_WINDOW
        ):
            button.ignored_events += 1
            button.changed()
            return
        if gesture == "long_press_start" and button.state == "HOLDING":
            self._hold_report(key, now)  # devices repeat "held" reports
            return
        if gesture != "long_press_start":
            self._clear_hold(key)
        button.process_trigger(gesture)
        if gesture == "long_press_start":
            self._hold_last[key] = now

    def _hold_report(self, key: str, now: float) -> None:
        """Track repeated hold reports so a lost release does not run to the timeout.

        After two reports the observed interval is known; if reports stop for
        three intervals (at least one second) the hold ends without inventing a
        release event.
        """
        last = self._hold_last.get(key)
        self._hold_last[key] = now
        if last is None:
            return
        self._hold_interval[key] = max(self._hold_interval.get(key, 0.0), now - last)
        handle = self._hold_watchdogs.pop(key, None)
        if handle is not None:
            handle.cancel()
        delay = max(3 * self._hold_interval[key], _MIN_HOLD_SILENCE)
        self._hold_watchdogs[key] = asyncio.get_running_loop().call_later(
            delay, self._hold_lost, key
        )

    def _hold_lost(self, key: str) -> None:
        self._hold_watchdogs.pop(key, None)
        button = self.buttons.get(key)
        if button is not None and button.state == "HOLDING":
            button.stop("release_missing")
            button.changed()
        self._clear_hold(key)

    def _clear_hold(self, key: str) -> None:
        handle = self._hold_watchdogs.pop(key, None)
        if handle is not None:
            handle.cancel()
        self._hold_last.pop(key, None)
        self._hold_interval.pop(key, None)

    async def async_load_discovered(self) -> None:
        """Restore sub-buttons (``entity#button``) seen in earlier runs."""
        try:
            from homeassistant.helpers.storage import Store
        except ImportError:
            return
        self._store = Store(self.hass, 1, f"{DOMAIN}.{self.entry.entry_id}.buttons")
        try:
            stored = await self._store.async_load()
        except Exception:
            _LOGGER.exception("Could not load discovered buttons")
            return
        for key in stored.get("buttons", []) if isinstance(stored, dict) else []:
            base = key.split("#", 1)[0] if isinstance(key, str) else ""
            if (
                "#" in key
                and base in self.entry.data[CONF_BUTTONS]
                and key not in self.buttons
            ):
                self._add_button(key)

    def _discovered(self) -> dict:
        return {"buttons": sorted(key for key in self.buttons if "#" in key)}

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
        tasks = [
            task
            for button in self.buttons.values()
            if (task := button.stop(reason)) is not None
        ]
        tasks.extend(self.dispatcher.stop())
        for handle in self._hold_watchdogs.values():
            handle.cancel()
        self._hold_watchdogs.clear()
        self._hold_last.clear()
        self._hold_interval.clear()

        return tasks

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
            "source_protocol": self.source_protocol,
            "operating_mode": self.operating_mode,
            "publish_events": self.publish_events,
            "buttons": {
                key: {
                    **button.diagnostics(),
                    **self.dispatcher.diagnostics(key),
                    "number": index,
                    "source_type": self.source,
                    "source_entity": key.split("#", 1)[0]
                    if self.source == SOURCE_ENTITY
                    else None,
                    "label": definitions.get(key, {}).get("button_name", key),
                }
                for index, (key, button) in enumerate(self.buttons.items(), start=1)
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
    register_light_effect(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller = Controller(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = controller
    await controller.async_load_discovered()
    controller.start()
    try:
        await controller.async_prepare_actions()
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


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Upgrade entries: add the source protocol and explicit mode options."""
    if entry.version > CONFIG_VERSION:
        return False
    if entry.version < 2:
        data = dict(entry.data)
        if CONF_SOURCE_PROTOCOL not in data:
            protocol = PROTOCOL_UNKNOWN
            if data.get(CONF_SOURCE) == SOURCE_TRIGGER:
                protocol = PROTOCOL_TRIGGER
            else:
                try:
                    from homeassistant.helpers import entity_registry as er

                    registry = er.async_get(hass)
                    platforms = {
                        found.platform
                        for button in data.get(CONF_BUTTONS, [])
                        if (found := registry.async_get(button)) is not None
                    }
                    if len(platforms) == 1:
                        protocol = platforms.pop()
                except Exception:
                    _LOGGER.debug("Could not determine source protocol", exc_info=True)
            data[CONF_SOURCE_PROTOCOL] = protocol
        options = {
            CONF_OPERATING_MODE: DEFAULT_OPERATING_MODE,
            CONF_PUBLISH_EVENTS: DEFAULT_PUBLISH_EVENTS,
            **entry.options,
        }
        hass.config_entries.async_update_entry(
            entry, data=data, options=options, version=2
        )
    if entry.version < 3:
        options = {
            key: value
            for key, value in entry.options.items()
            if key != CONF_LIGHT_BINDINGS
        }
        options[CONF_ACTION_BINDINGS] = convert_light_bindings(
            entry.options.get(CONF_LIGHT_BINDINGS),
            entry.options.get(CONF_ACTION_BINDINGS),
        )
        hass.config_entries.async_update_entry(entry, options=options, version=3)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller = hass.data[DOMAIN].pop(entry.entry_id)
    tasks = controller.stop("unloaded")
    controller.changed()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up integration-owned resources after the final entry is deleted."""
    try:
        from homeassistant.helpers.storage import Store
    except ImportError:
        pass
    else:
        await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.buttons").async_remove()
    await get_resource_manager(hass).async_remove_if_unused()
