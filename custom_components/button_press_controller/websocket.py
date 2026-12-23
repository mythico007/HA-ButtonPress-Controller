"""Live snapshots for the dashboard card."""

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import SIGNAL_UPDATE
from .const import DOMAIN


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def subscribe(hass, connection, msg):
    """Subscribe an authenticated frontend to the current controllers."""

    @callback
    def update():
        controllers = hass.data.get(DOMAIN, {})
        user = connection.user
        read_all = user.is_admin or user.permissions.access_all_entities(POLICY_READ)
        snapshots = []
        for controller in controllers.values():
            data = controller.diagnostics()
            buttons = {
                entity_id: button
                for entity_id, button in data["buttons"].items()
                if (
                    user.is_admin
                    if button.get("source_type", "entity") != "entity"
                    else read_all
                    or user.permissions.check_entity(
                        button.get("source_entity") or entity_id, POLICY_READ
                    )
                )
            }
            if buttons:
                snapshots.append(
                    {
                        "device_id": data["device_id"],
                        "name": data["name"],
                        "operating_mode": data.get("operating_mode"),
                        "source_protocol": data.get("source_protocol"),
                        "connected": (
                            None
                            if data.get("connected") is None
                            else all(button["available"] for button in buttons.values())
                        ),
                        "buttons": buttons,
                    }
                )
        connection.send_message(websocket_api.event_message(msg["id"], snapshots))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATE, update
    )
    connection.send_result(msg["id"])
    update()
