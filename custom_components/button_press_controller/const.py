"""Constants for Button Press Controller."""

DOMAIN = "button_press_controller"
CONFIG_VERSION = 3
EVENT_TYPE = f"{DOMAIN}_event"
CONF_BUTTONS = "buttons"
CONF_DEVICE_ID = "device_id"
CONF_TIMEOUT = "timeout"
CONF_REPEAT_MODE = "repeat_mode"
CONF_INTERVAL = "interval"
CONF_MAX_REPEATS = "max_repeats"
CONF_SOURCE = "source"
CONF_TRIGGERS = "triggers"
CONF_BUTTON_COUNT = "button_count"
CONF_BUTTON_NAME = "button_name"
CONF_NAME = "name"
CONF_LIGHT_BINDINGS = "light_bindings"
CONF_ACTION = "action"
CONF_GESTURE = "gesture"
CONF_ACTION_BINDINGS = "action_bindings"
CONF_ACTIONS = "actions"
_GESTURES = (
    "single_press",
    "double_press",
    "triple_press",
    "long_press_start",
    "long_press_end",
)
ACTION_GESTURES = (*_GESTURES[:4], "long_press_repeat", "long_press_end")
SOURCE_ENTITY = "entity"
SOURCE_TRIGGER = "trigger"
TRIGGER_EVENTS = (
    "single_press",
    "double_press",
    "triple_press",
    "long_press_start",
    "long_press_end",
)
CONF_OPERATING_MODE = "operating_mode"
CONF_PUBLISH_EVENTS = "publish_events"
CONF_SOURCE_PROTOCOL = "source_protocol"
MODE_MANAGED = "managed_actions"
MODE_EVENT_ONLY = "event_only"
OPERATING_MODES = (MODE_MANAGED, MODE_EVENT_ONLY)
DEFAULT_OPERATING_MODE = MODE_MANAGED
DEFAULT_PUBLISH_EVENTS = True
PROTOCOL_UNKNOWN = "unknown"
PROTOCOL_TRIGGER = "trigger"
DEFAULT_TIMEOUT = 60
DEFAULT_INTERVAL = 500
DEFAULT_MAX_REPEATS = 20
DEFAULT_MODE = "fixed"
MODES = ("fixed", "until_release", "until_release_limited")
EVENT_MAP = {
    "multi_press_1": "single_press",
    "multi_press_2": "double_press",
    "multi_press_3": "triple_press",
    "long_press": "long_press_start",
    "long_release": "long_press_end",
    "single_press": "single_press",
    "double_press": "double_press",
    "triple_press": "triple_press",
    "long_press_start": "long_press_start",
    "long_press_end": "long_press_end",
    # Zigbee2MQTT event entities and common ZHA command names
    "single": "single_press",
    "double": "double_press",
    "triple": "triple_press",
    "hold": "long_press_start",
    "release": "long_press_end",
}
SOURCE_ZHA = "zha_event"
SOURCE_ZWAVE = "zwave_js_event"
EVENT_BUS_SOURCES = (SOURCE_ZHA, SOURCE_ZWAVE)
