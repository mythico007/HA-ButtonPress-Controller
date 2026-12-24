# Button Press Controller

An experimental Home Assistant custom integration for buttons and switches already connected to Home Assistant. It processes `event` entities or manually mapped Home Assistant triggers, whether the source uses Matter, Zigbee, Z-Wave, Homematic, or another protocol. The device's integration must expose suitable events, states, or device triggers. Button Press Controller does not pair devices. It emits events for automations and can optionally run Home Assistant actions (lights, switches, scenes, scripts, or any action sequence) for each button event.

## Installation and setup

Home Assistant 2025.5 or later and an existing event source are required. Matter is not required. This is the target API version; the integration has **not yet been validated on a real Home Assistant installation**.

Copy `custom_components/button_press_controller` to `config/custom_components/button_press_controller` and restart Home Assistant. Alternatively, add `https://github.com/mythico007/HA-ButtonPress-Controller` to HACS as a custom repository in the **Integration** category and install it. Under **Settings → Devices & services → Add integration**, select **Button Press Controller** and an existing device. One integration entry is allowed per registered device. For triggers without an associated registered device, leave the device field empty and enter a name instead.

Choose the event source:

- **Event entities:** Confirm the device's existing `event` entities. Automatic mapping understands `multi_press_1/2/3`, `single_press`, `double_press`, `triple_press`, `long_press` and `long_release`, as well as the Home Assistant events `long_press_start`, `long_press_end`, and `multi_press` with `press_count` 2 or 3. Other event types require trigger mapping.
- **Home Assistant triggers:** Create up to 32 buttons and map at least one trigger to an event for each button using the standard trigger editor. Multiple triggers per event are supported. For example, Zigbee or Z-Wave device triggers, Homematic events, and state changes of a `binary_sensor` entity can be used if the corresponding integration provides them. On/off states are not interpreted automatically; configure the desired mapping explicitly.

- **ZHA events:** Select a ZHA device and the number of buttons. The integration listens to its `zha_event` events and maps the commands `single`, `double`, `triple`, `hold`, `release`, `button_single/double/hold`, and `remote_button_short_press/double_press/triple_press/long_press/long_release` to gestures. A prefix such as `2_single` or `button_2_hold` selects button 2; otherwise the endpoint ID is the button number. Commands of other devices are ignored (visible at debug log level); use trigger mapping for them. The mapping is based on the zha-device-handlers command names and has **not** been verified with real devices.
- **Z-Wave JS (Central Scene):** Select a Z-Wave JS device and the number of buttons. `zwave_js_value_notification` events of the Central Scene command class map `KeyPressed`, `KeyPressed2x`, `KeyPressed3x`, `KeyHeldDown` (long-press start; repeated reports keep the running hold) and `KeyReleased` (long-press end). Scene 001, 002, … become button 1, 2, ….
- **Zigbee2MQTT:** Use its Home Assistant **event entities** (source *Event entities*). The event types `single`, `double`, `triple`, `hold` and `release` are understood. If the entity reports the physical button in the `button` attribute (for example `1_single`), each reported button becomes its own independent button `event.entity#1`; these buttons appear in the configuration after their first press or once settings exist for them. The source integration is reported as `mqtt`.

For long presses, map separate start and end triggers when the device reports both. If the end event is missing, the safety timeout stops repetitions; a release event is not invented. Triggers and button names can be changed later in the options. To change the number of buttons, record the settings and recreate the entry. Existing Matter entries remain usable. Entries from earlier versions are upgraded automatically (source protocol and mode defaults are added).

Under **Configure**, select the device-wide safety timeout and one button, then set its repeat mode, interval, and maximum count. To identify a button instead of selecting it by name, open the dialog, press exactly one configured physical button, enable **Detect the pressed button**, and continue. The detected button appears in the list; confirm it to proceed. Pressing the button can run existing automations. Reopen the dialog for each additional button. To change the selection of button entities, remove and re-add the integration entry. There is no fixed button limit for event entities; trigger mode supports up to 32 buttons per entry.

The numbered diagrams are symbolic: they show controller order, not the physical positions on the device. Configuration forms show up to the first 32 slots; the selector still includes all buttons. During initial event-entity selection, numbers are provisional and can change when entities are omitted. After setup, the same assigned numbers appear in the configuration dialog and the dashboard card.

### Action sequences

For the full range of Home Assistant actions, select **Add or edit an action sequence**. Choose a gesture and use the standard action editor to add one or more actions, conditions, delays, or other supported steps. This also supports additional light parameters and other devices. Clear the action list to remove the sequence. Configure single, double and triple presses and long-press start, repeat and release separately. Button repeat settings control when repeat events are emitted.

Sequences are stored with the integration entry, run as Home Assistant scripts, and are removed with the entry; they are not separately editable automations. Different presses can run in parallel, up to 64 action tasks per entry; excess runs are logged and skipped. A long-press repetition waits until the previous start or repeat sequence has finished (the repeat interval counts from completion). Releasing the button or pressing it again requests cancellation of the running hold sequence; the new sequence can begin before cancellation finishes. The repeat timeout or connection loss stops further repeat events but does not cancel an already running sequence. Unloading the integration cancels running sequences. The `button_press` template variable contains the event data described below; the original device trigger variables are not passed through. Existing automations continue to run independently, so avoid configuring duplicate actions.

For arbitrary Home Assistant automations, the button settings page also links to the native automation editor. To use the selected button, choose an event trigger with type `button_press_controller_event` and the displayed `device_id`, `button_id`, and desired `event_type` as event data. The native editor supports its usual triggers, conditions, and actions and saves through Home Assistant's authenticated HTTP interface; administrator permissions and UI-managed automation configuration are required. Save button settings before opening the editor, since leaving the dialog can discard unsaved changes.

### Managing a button's assignments

Enable **Show, copy or reset this button's assignments** on the button settings page to see every action assigned to the button, copy all assignments from another button (replacing the current ones), or reset them. Saving a predefined action for a gesture that already has actions requires confirming **Overwrite**; the current assignments are shown in the dialog.

### Operating modes and event publication

During setup (and later under **Configure**) choose the operating mode:

- **Managed Actions** (default): the actions configured for each button event run automatically; no separate automation is needed.
- **Event Only**: no configured action (predefined or action sequence) runs. Normalized events are only published on the event bus.

**Publish events on the event bus** is enabled by default and independent of the mode (Event Only requires it). **If you configure a Managed Action and an external automation for the same event, the action can run twice.**

### Predefined actions

On the button settings page, enable **Add or edit a predefined action**, choose a gesture (including long-press repeat) and a kind: light, switch, scene, or script. Lights support turn on/off, toggle, set brightness, increase/decrease brightness by a step, and set color temperature, each with an optional transition. Only the parameters relevant for the chosen action are shown. The selection is saved as a standard Home Assistant action sequence (for example `light.turn_on` with `brightness_step_pct`) and replaces the sequence stored for that gesture; it can be refined with the action sequence editor. Scripts are the preferred way to run several actions in order.

Limitations of native option flows: forms cannot change fields dynamically, so each predefined action takes a short series of steps, and nested action lists are only available through Home Assistant's action editor (**Add or edit an action sequence**), not within the predefined forms.

#### Dimming and changing color while holding

Select **Long-press repeat**, **Light**, and one of **Dim and cycle colors**, **Dim and transition between RGB colors**, or **Dim and transition between color temperatures**. Select the light, a signed brightness step (negative dims, positive brightens), and the number of color steps per segment. For a gradient, select two RGB colors or two supported Kelvin temperatures. The optional transition is sent to the light on each step. Set the button's repeat interval and limit separately.

The effect starts from the light's current state on the first executed repetition. A gradient moves to the first configured color, then to the second, and remains there; each segment takes the configured number of repetitions. If the light already has the first color, it moves directly toward the second. The color wheel advances one full rotation in the configured number of steps and wraps around. Brightness changes on every repetition, bounded to the light's nonzero Home Assistant brightness range (1–255), without switching the light off.

The light must be on, available, dimmable, and expose its current brightness and color. The wheel requires a current hue and saturation; when starting from white, saturation increases gradually over one rotation. RGB effects require color support and a current RGB value; black is not a valid RGB endpoint because it emits no light. Kelvin effects require color-temperature support, a current Kelvin value, and supported minimum and maximum temperatures. A nonzero transition also requires transition support. Unsupported or missing states are logged and the action is skipped. Kelvin is not treated as RGB. Values are tracked for the duration of a hold so lights with delayed state reports can progress; external changes are picked up on the next hold. A release prevents further repetitions and requests cancellation of an ongoing action, but cannot undo a command or hardware transition already sent to a light. These effects use the integration's `button_press_controller.light_effect` action in a regular action sequence and require the button-event context; configure them through the predefined action form rather than calling that action independently.

### Action execution

Actions run through Home Assistant's script runner, in the configured order; a failing step stops that sequence, is logged, and does not affect other buttons. Static target entities that do not exist cause the run to be skipped and logged. While a long-press repeat action is still running, the next repetition waits: the repeat interval is measured after completion of the previous action. The latest action and its result (`ok`, `error: …`, `cancelled`, `skipped: …`) are part of the diagnostics. Releasing the button, the safety timeout, unload and shutdown cancel active repetitions.

### Reliability

- Duplicate ZHA/Z-Wave JS events for the same button and gesture within 50 ms are ignored and counted in the diagnostics.
- If a device repeats its hold reports (Z-Wave `KeyHeldDown`) and then stops sending them without a release, the hold ends after three report intervals (at least one second) with the stop reason `release_missing`. No release event is invented. Devices that send a single hold report rely on the safety timeout.
- Sub-buttons discovered from Zigbee2MQTT event entities are stored and restored after a restart.

### Upgrading from earlier versions

Entries are migrated automatically. The former direct light control settings are converted into action sequences (for example `light.turn_on` with `brightness_step_pct` for dimming, also used for the long-press repeat). Existing action sequences are never overwritten by the conversion, and invalid legacy entries are dropped. Because direct light control no longer exists as a separate feature, its serialized per-light queue is replaced by the action runner described above.

### Migrating from the previous name

The former `matter_button_controller` domain is not migrated automatically. If the previous version is installed, first record its device and button settings, remove the old integration, and set up Button Press Controller again. Then remove the old integration folder and restart Home Assistant.

Update existing automations to use the event type `button_press_controller_event` instead of `matter_button_controller_event`. For existing dashboards, replace the old resource with `/button_press_controller/button-press-controller-card.js` and change the card type from `custom:matter-button-controller-card` to `custom:button-press-controller-card`.

### Language

The integration's configuration dialogs and the dashboard card follow the language selected in Home Assistant. English and German translations are provided; English is the fallback when a translation is unavailable. Additional languages require translations for both the integration dialogs and the card.

## Lovelace card

The integration includes a responsive live overview showing connection status, the operating mode, independent button states, the last event, the result of the last action, and the repeat counter. The card is a display: clicking an event-entity tile opens its details and does not trigger a button press. Trigger-based buttons do not necessarily have an associated entity, so their tiles are not clickable. For privacy, trigger-based buttons are visible only to administrators.

When Lovelace resources are managed through the UI, the integration registers the card automatically. After setup, reload the browser and add **Button Press Controller** in the dashboard editor. If several devices are configured, select the desired device in the card editor; a single device is selected automatically.

Existing resource entries are left unchanged. If an existing entry for `/button_press_controller/button-press-controller-card.js` is not a **JavaScript module**, correct its type manually. YAML-managed Lovelace resources are not changed automatically; add the resource to your configuration:

```yaml
lovelace:
  mode: yaml
  resources:
    - url: /button_press_controller/button-press-controller-card.js
      type: module
```

To uninstall, first remove all Button Press Controller entries under **Devices & services**, then delete the integration files or HACS package. Removing the last entry deletes the automatically created resource; manually created or subsequently modified resources are retained. In YAML mode, remove the resource entry yourself. If the integration files are deleted first and Home Assistant is restarted, the integration can no longer clean up its resource.

The integration serves the resource; no extra file needs to be copied into `www`. HACS manages the **integration**, not a separate dashboard repository. Alternatively, configure the card in YAML:

```yaml
type: custom:button-press-controller-card
title: Living room
device_id: DEVICE_REGISTRY_ID
```

`title` and `device_id` are optional; specify the device ID when several controllers are configured. The card uses an authenticated Home Assistant WebSocket connection. After a reload, it shows the integration's current state; it does not store history.

### Set up a light with the wizard

Once at least one event source is configured, administrators can select **Set up a light** on the card. Press a button to identify it in the symbolic overview, or select its numbered tile or list entry. Choose a light, an action and a gesture, then confirm the automation. Actions include toggle, turn on/off, and stepwise dimming up/down. Long press is selected by default for dimming: the first dimming step happens at the start of the hold, with further steps following the button's repeat settings. The light must support dimming.

The wizard only recognizes buttons already configured in the integration. The source must actually report the chosen gesture; in trigger mode it must first be mapped to a trigger. Pressing a button for detection can activate existing automations. If no release is reported, repetitions continue until the configured limit or safety timeout.

After confirmation, Home Assistant saves a separate automation editable under **Settings → Automations & scenes**. It remains when the integration is removed and must be deleted manually if no longer needed. The standard Home Assistant interface may reformat the automation file and add IDs to existing entries that lack them. Administrator permissions and UI-managed automation configuration are required (normally `automation: !include automations.yaml`). After saving, the dialog reports whether activation has been confirmed. If it has not, check the automation and the inclusion of `automations.yaml` in Home Assistant. If a connection error occurs, check whether the automation was already saved before trying again, to avoid duplicates. If buttons or virtual devices are recreated, their IDs may need to be updated in existing automations.

## Events and automation

The event bus type is `button_press_controller_event`. Its data contains `device_id` (Home Assistant device registry ID, or a generated `virtual_…` ID for sources without a device), `button_id` (source entity ID, or `button_1`, `button_2`, etc. for trigger mappings), `event_type`, `timestamp` (UTC), `source_protocol` (the integration providing the event entities, such as `matter`, `zha`, `zwave_js`, or `mqtt` for Zigbee2MQTT; `trigger` for trigger mappings; `unknown` for entries created before this field existed), `sequence_number` (per integration entry, restarting at 1 on each load), and `repeat_count`. For trigger-based buttons, the combination of `device_id` and `button_id` is unique. The virtual device ID is available in integration diagnostics and changes if the entry is recreated. Possible events are `single_press`, `double_press`, `triple_press`, `long_press_start`, `long_press_repeat`, and `long_press_end`.

Example of a regular automation; replace the IDs and action:

```yaml
alias: Light controlled by a Matter button
triggers:
  - trigger: event
    event_type: button_press_controller_event
    event_data:
      device_id: "DEVICE_REGISTRY_ID"
      button_id: event.living_room_button_1
      event_type: single_press
actions:
  - action: light.toggle
    target:
      entity_id: light.living_room
```

Alternatively, choose an event trigger with this event type and matching event data in the automation UI. When migrating, transfer the original blueprint's actions into such automations: `multi_press_1/2/3` correspond to `single/double/triple_press`, and the initial, repeated, and release actions correspond to `long_press_start/repeat/end`. Disable the old blueprint for the same actions during migration to avoid duplicate execution.

## Behavior and limitations

- Each button operates independently. The first repetition occurs after the configured interval. In `fixed` and `until_release_limited` modes, repetitions also stop at the maximum count; `until_release` ignores that limit. All modes are bounded by the device-wide timeout. An actual release during an active hold emits `long_press_end`; a timeout or connection loss does **not** create an artificial release.
- **Event entities:** An interruption of a selected entity stops all active holds on the device. At startup and when transitioning from `unknown`/`unavailable`, the existing state is used only as a baseline. Consequently, the first event after `unknown` may be discarded for an entity that has never fired: an actual event and a restored state cannot be reliably distinguished. Identical or older event timestamps and attribute-only changes are ignored. After a restart or reload, the current entity state becomes the baseline; without timestamp history, delayed older events cannot always be recognized.
- **Triggers:** The integration cannot reliably determine connection status for arbitrary device triggers, so the card shows “Connection unknown”. A connection loss does not immediately stop active holds; the safety timeout stops them at the latest. State triggers from or to `unknown`/`unavailable`, and attribute-only changes without an explicitly selected attribute, are ignored. Other triggers are processed according to their Home Assistant configuration; protocol-independent duplicate detection and recovery of lost events are not possible.
- The event sequence number is not persistent. The integration does not monitor the physical button position and cannot reconstruct missing device events.
- Download diagnostics under **Devices & services → Button Press Controller → Download diagnostics** to inspect states, last events, repeat counts, stop reasons, and availability. Diagnostics contain the mode, source protocol, button states, last events, last action and result, with device IDs and source entity IDs redacted.

## Tests

`python -m unittest discover -s tests -v` checks the stateful core logic and Home Assistant adapters using test doubles; `node --test tests/test_card.cjs` checks the card. Tests in a real Home Assistant installation and with the intended devices are required before production use.

## Preparing for publication

This project remains experimental and is not published in the HACS default store. For future inclusion, follow the [HACS requirements](https://hacs.xyz/docs/publish/include/): ensure the HACS and Hassfest GitHub Actions pass without ignored checks, create a full GitHub release, and submit the integration to `hacs/default` for review. A release and inclusion in the default store are not required for installation as a custom repository.

The bundled brand icon is supported by Home Assistant 2026.3 and later; older versions may display a placeholder. Testing on a real Home Assistant installation and with intended devices remains necessary before production use.

## License

Copyright 2026 Mythico007. This project is licensed under the [Apache License 2.0](LICENSE). The original blueprint and its separate MIT license notice are listed in `THIRD_PARTY_NOTICES.md`.
