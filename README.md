# Button Press Controller

An experimental Home Assistant custom integration for buttons and switches already connected to Home Assistant. It processes `event` entities or manually mapped Home Assistant triggers, whether the source uses Matter, Zigbee, Z-Wave, Homematic, or another protocol. The device's integration must expose suitable events, states, or device triggers. Button Press Controller does not pair devices. It emits events for automations and can optionally control lights directly through Home Assistant light services.

## Installation and setup

Home Assistant 2025.5 or later and an existing event source are required. Matter is not required. This is the target API version; the integration has **not yet been validated on a real Home Assistant installation**.

Copy `custom_components/button_press_controller` to `config/custom_components/button_press_controller` and restart Home Assistant. Alternatively, once published, add `https://github.com/mythico007/HA-ButtonPress-Controller` to HACS as a custom repository in the **Integration** category and install it. Under **Settings → Devices & services → Add integration**, select **Button Press Controller** and an existing device. One integration entry is allowed per registered device. For triggers without an associated registered device, leave the device field empty and enter a name instead.

Choose the event source:

- **Event entities:** Confirm the device's existing `event` entities. Automatic mapping understands `multi_press_1/2/3`, `single_press`, `double_press`, `triple_press`, `long_press` and `long_release`, as well as the Home Assistant events `long_press_start`, `long_press_end`, and `multi_press` with `press_count` 2 or 3. Other event types require trigger mapping.
- **Home Assistant triggers:** Create up to 32 buttons and map at least one trigger to an event for each button using the standard trigger editor. Multiple triggers per event are supported. For example, Zigbee or Z-Wave device triggers, Homematic events, and state changes of a `binary_sensor` entity can be used if the corresponding integration provides them. On/off states are not interpreted automatically; configure the desired mapping explicitly.

For long presses, map separate start and end triggers when the device reports both. If the end event is missing, the safety timeout stops repetitions; a release event is not invented. Triggers and button names can be changed later in the options. To change the number of buttons, record the settings and recreate the entry. Existing Matter entries remain usable.

Under **Configure**, select the device-wide safety timeout and one button, then set its repeat mode, interval, and maximum count. To identify a button instead of selecting it by name, open the dialog, press exactly one configured physical button, enable **Detect the pressed button**, and continue. The detected button appears in the list; confirm it to proceed. Pressing the button can run existing automations. Reopen the dialog for each additional button. To change the selection of button entities, remove and re-add the integration entry. There is no fixed button limit for event entities; trigger mode supports up to 32 buttons per entry.

The numbered diagrams are symbolic: they show controller order, not the physical positions on the device. Configuration forms show up to the first 32 slots; the selector still includes all buttons. During initial event-entity selection, numbers are provisional and can change when entities are omitted. After setup, the same assigned numbers appear in the configuration dialog and the dashboard card.

### Direct light control

Open the integration's **Configure** dialog, select or identify a button, and enable **Add or edit direct light control** on the button settings page. Choose a gesture, then a light and an action: toggle, turn on/off, or dim up/down by 10%. For **Turn on** and **Toggle**, optionally enable the parameter page to set brightness, RGB color or color temperature, transition, and effect. The light must support the requested settings; color temperature and available effects depend on the light. The parameters are used when turning on; toggle behavior depends on the light's current state. Clear all parameters in that dialog to remove saved values, then re-enter any values to keep. To remove a binding, select the same gesture and choose **None**. Configure each gesture separately; bindings for other buttons and gestures are retained.

Dimming on long-press start repeats using the button's repeat settings. The light must support dimming, and the source must report the chosen gesture. If the source does not report release, repetitions continue until the configured limit or safety timeout. Direct control is stored in the integration options and removed with the integration entry; it does not create an automation. Button events are still emitted.

Light actions for the same light run sequentially; repeated dimming steps are skipped while that light is busy. The queue is bounded and overflow or service failures are logged. Pending actions are cancelled on integration unload. Avoid mapping a light's own state changes to a button that controls the same light, as that can create a loop. Entity IDs in bindings may need updating if lights are renamed.

**Disable existing automations for the same gesture and light before enabling direct control**, including automations previously created by the card wizard. Existing automations are not modified or removed automatically.

### Action sequences

For the full range of Home Assistant actions, select **Add or edit an action sequence** instead of direct light control. Choose a gesture and use the standard action editor to add one or more actions, conditions, delays, or other supported steps. This also supports additional light parameters and other devices. Clear the action list to remove the sequence. Configure single, double and triple presses and long-press start, repeat and release separately. Button repeat settings control when repeat events are emitted.

Sequences are stored with the integration entry, run as Home Assistant scripts, and are removed with the entry; they are not separately editable automations. Different presses can run in parallel, up to 64 action tasks per entry; excess runs are logged and skipped. Long-press repetitions are skipped while the previous start or repeat sequence is still running. Releasing the button or pressing it again requests cancellation of the running hold sequence; the new sequence can begin before cancellation finishes. The repeat timeout or connection loss stops further repeat events but does not cancel an already running sequence. Unloading the integration cancels running sequences. The `button_press` template variable contains the event data described below; the original device trigger variables are not passed through. Existing direct light bindings and automations continue to run independently, so avoid configuring duplicate actions.

For arbitrary Home Assistant automations, the button settings page also links to the native automation editor. To use the selected button, choose an event trigger with type `button_press_controller_event` and the displayed `device_id`, `button_id`, and desired `event_type` as event data. The native editor supports its usual triggers, conditions, and actions and saves through Home Assistant's authenticated HTTP interface; administrator permissions and UI-managed automation configuration are required. Save button settings before opening the editor, since leaving the dialog can discard unsaved changes.

### Migrating from the previous name

The former `matter_button_controller` domain is not migrated automatically. If the previous version is installed, first record its device and button settings, remove the old integration, and set up Button Press Controller again. Then remove the old integration folder and restart Home Assistant.

Update existing automations to use the event type `button_press_controller_event` instead of `matter_button_controller_event`. For existing dashboards, replace the old resource with `/button_press_controller/button-press-controller-card.js` and change the card type from `custom:matter-button-controller-card` to `custom:button-press-controller-card`.

### Language

The integration's configuration dialogs and the dashboard card follow the language selected in Home Assistant. English and German translations are provided; English is the fallback when a translation is unavailable. Additional languages require translations for both the integration dialogs and the card.

## Lovelace card

The integration includes a responsive live overview showing connection status, independent button states, the last event, and the repeat counter. The card is a display: clicking an event-entity tile opens its details and does not trigger a button press. Trigger-based buttons do not necessarily have an associated entity, so their tiles are not clickable. For privacy, trigger-based buttons are visible only to administrators.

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

The event bus type is `button_press_controller_event`. Its data contains `device_id` (Home Assistant device registry ID, or a generated `virtual_…` ID for sources without a device), `button_id` (source entity ID, or `button_1`, `button_2`, etc. for trigger mappings), `event_type`, `timestamp` (UTC), `sequence_number` (per integration entry, restarting at 1 on each load), and `repeat_count`. For trigger-based buttons, the combination of `device_id` and `button_id` is unique. The virtual device ID is available in integration diagnostics and changes if the entry is recreated. Possible events are `single_press`, `double_press`, `triple_press`, `long_press_start`, `long_press_repeat`, and `long_press_end`.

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
- Download diagnostics under **Devices & services → Button Press Controller → Download diagnostics** to inspect states, last events, repeat counts, stop reasons, and availability. Diagnostics include device and entity IDs.

## Tests

`python -m unittest discover -s tests -v` checks the stateful core logic and Home Assistant adapters using test doubles; `node --test tests/test_card.cjs` checks the card. Tests in a real Home Assistant installation and with the intended devices are required before production use.

## Preparing for publication

The repository structure, `hacs.json`, brand icon, and local GitHub Actions workflow are prepared. Before publication, create the repository and its description on GitHub, run HACS and Hassfest checks on GitHub, and test with Home Assistant. Nothing has been published.

## License

Copyright 2026 Mythico007. This project is licensed under the [Apache License 2.0](LICENSE). The original blueprint and its separate MIT license notice are listed in `THIRD_PARTY_NOTICES.md`.
