# Changelog

## Unreleased

### Added
- Configurable long-press repeat effects that adjust brightness while cycling RGB colors, transitioning between two RGB colors, or changing color temperature on compatible lights.

### Changed
- Select the light before the action for long-press repetition so only compatible light effects are offered.
- Prefill the color-temperature gradient with the selected light's reported Kelvin limits when available.
- Show editable numeric values alongside percentage sliders.

## 0.4.0

### Added
- Operating modes **Managed Actions** and **Event Only**, plus an option to disable event publication.
- `source_protocol` in the event payload and diagnostics.
- Predefined actions (light, switch, scene, script) in the options flow, with overwrite confirmation.
- Overview, copy and reset of a button's assignments.
- ZHA (`zha_event`) and Z-Wave JS Central Scene sources; Zigbee2MQTT event entity aliases and per-button sub-buttons that persist across restarts.
- Duplicate-event suppression and a lost-release watchdog for event-bus sources.
- Dashboard card shows the operating mode and the result of the last action.
- Diagnostics redact device and source entity IDs.

### Changed
- Actions run through a dedicated dispatcher; a long-press repeat waits for the previous action and the interval counts from its completion.
- Direct light control is replaced by action sequences. Existing settings are migrated automatically (config entry version 3).

### Testing
- Timing tests run on a virtual clock; new tests cover managed actions, sources, migration and reliability.
