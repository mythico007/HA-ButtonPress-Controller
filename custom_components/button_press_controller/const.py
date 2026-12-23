"""Constants for Button Press Controller."""

DOMAIN = "button_press_controller"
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
CONF_LIGHT = "light"
CONF_ACTION = "action"
CONF_GESTURE = "gesture"
CONF_ACTION_BINDINGS = "action_bindings"
CONF_ACTIONS = "actions"
CONF_LIGHT_DATA = "light_data"
LIGHT_GESTURES = (
    "single_press",
    "double_press",
    "triple_press",
    "long_press_start",
    "long_press_end",
)
ACTION_GESTURES = (*LIGHT_GESTURES[:4], "long_press_repeat", "long_press_end")
LIGHT_ACTIONS = ("none", "toggle", "turn_on", "turn_off", "dim_up", "dim_down")
SOURCE_ENTITY = "entity"
SOURCE_TRIGGER = "trigger"
TRIGGER_EVENTS = (
    "single_press",
    "double_press",
    "triple_press",
    "long_press_start",
    "long_press_end",
)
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
}
