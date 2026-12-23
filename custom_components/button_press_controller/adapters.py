"""Normalize protocol-specific button events without touching Home Assistant."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .const import EVENT_MAP

ZWAVE_CENTRAL_SCENE = 91
ZWAVE_VALUES = {
    "KeyPressed": "single_press",
    "KeyPressed2x": "double_press",
    "KeyPressed3x": "triple_press",
    "KeyHeldDown": "long_press_start",
    "KeyReleased": "long_press_end",
}

# Command names used by the ZHA quirks library for button devices.
ZHA_COMMANDS = {
    **EVENT_MAP,
    "button_single": "single_press",
    "button_double": "double_press",
    "button_hold": "long_press_start",
    "short_press": "single_press",
    "remote_button_short_press": "single_press",
    "remote_button_double_press": "double_press",
    "remote_button_triple_press": "triple_press",
    "remote_button_long_press": "long_press_start",
    "remote_button_long_release": "long_press_end",
    "hold_release": "long_press_end",
}
_PREFIXED = re.compile(r"^(?:button_)?(\d+)_(.+)$")


def zwave_notification(data: Mapping[str, Any]) -> tuple[str, str] | None:
    """Map a Central Scene value notification to (button key, gesture)."""
    if (
        data.get("command_class") != ZWAVE_CENTRAL_SCENE
        or data.get("property") != "scene"
    ):
        return None
    gesture = ZWAVE_VALUES.get(data.get("value"))
    try:
        number = int(data.get("property_key"))
    except (TypeError, ValueError):
        return None
    return (f"button_{number}", gesture) if gesture and number > 0 else None


def zha_event(data: Mapping[str, Any]) -> tuple[str, str] | None:
    """Map a zha_event to (button key, gesture); unknown commands return None.

    A command such as ``2_single`` or ``button_2_hold`` selects button 2; other
    commands use the endpoint ID as the button number.
    """
    command = data.get("command")
    if not isinstance(command, str):
        return None
    number = data.get("endpoint_id")
    match = _PREFIXED.match(command)
    if match and match.group(2) in ZHA_COMMANDS:
        number, command = int(match.group(1)), match.group(2)
    gesture = ZHA_COMMANDS.get(command)
    if gesture is None or not isinstance(number, int) or number < 1:
        return None
    return f"button_{number}", gesture
