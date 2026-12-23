const BPC_TYPE = "button_press_controller/subscribe";

const words = {
  de: {
    defaultTitle: "Button Press Controller", subtitle: "TASTER · LIVE-ÜBERSICHT",
    online: "Verbunden", offline: "Nicht verfügbar", unknown: "Verbindung unbekannt", buttons: "Tasten",
    active: "Aktiv", waiting: "Verbindung zur Integration wird hergestellt …",
    empty: "Noch kein Controller eingerichtet.", choose: "Gerät in den Karteneinstellungen auswählen.",
    missing: "Das ausgewählte Gerät ist nicht verfügbar.", noEvent: "Noch kein Ereignis",
    idle: "Bereit", holding: "Gedrückt", error: "Fehler", unavailable: "Nicht verfügbar",
    repeats: "Wiederholungen", title: "Titel", device: "Gerät", automatic: "Automatisch (ein Gerät)",
    connectionError: "Live-Verbindung fehlgeschlagen", moreInfo: "Details anzeigen",
    setupLight: "Licht einrichten", wizardTitle: "Licht mit Taste steuern",
    stepButton: "1. Taste auswählen", stepLight: "2. Licht und Aktion auswählen", stepReview: "3. Automation prüfen",
    learn: "Taste jetzt drücken oder aus der Liste auswählen. Die Quelle muss bereits in der Integration eingerichtet sein.",
    mapInfo: "Symbolische Übersicht: Die Zahlen entsprechen der Controller-Reihenfolge, nicht der physischen Anordnung. Zum Zuordnen eine Taste betätigen.",
    button: "Taste", selectDevice: "Gerät auswählen oder Taste drücken", selectButton: "Taste auswählen", selectLight: "Licht auswählen",
    light: "Licht", action: "Aktion", gesture: "Tastendruck",
    toggle: "Umschalten", turnOn: "Einschalten", turnOff: "Ausschalten",
    dimUp: "Heller dimmen (+10 %)", dimDown: "Dunkler dimmen (−10 %)",
    hold: "Lang drücken", dimInfo: "Beim langen Drücken wird wiederholt gedimmt. Das Licht muss dimmbar sein; ohne Loslassen endet die Wiederholung erst durch das konfigurierte Limit oder den Sicherheits-Timeout.",
    sourceInfo: "Die gewählte Geste muss von der Tasterquelle gemeldet beziehungsweise als Trigger zugeordnet werden.",
    reviewInfo: "Home Assistant speichert eine separat bearbeitbare Automation. Vorhandene Automationen werden nicht gezielt überschrieben; Home Assistant kann die Automationsdatei neu formatieren und fehlende IDs ergänzen. Die Automation wird erst nach Bestätigung angelegt.",
    yamlInfo: "Voraussetzung ist die von Home Assistant über die Oberfläche verwaltete Automationskonfiguration (üblicherweise automation: !include automations.yaml).",
    next: "Weiter", back: "Zurück", cancel: "Abbrechen", create: "Automation erstellen", close: "Schließen",
    saving: "Automation wird gespeichert …", saved: "Automation gespeichert.",
    activeAutomation: "Home Assistant meldet die Automation als eingeschaltet.", pendingAutomation: "Die Aktivierung ist noch nicht bestätigt. Bitte in Home Assistant prüfen, ob die Automation geladen und eingeschaltet ist.",
    openAutomation: "Automation öffnen", saveError: "Speichern fehlgeschlagen oder nicht bestätigt",
    uncertain: "Prüfe vor einem erneuten Versuch in Home Assistant, ob die Automation bereits gespeichert wurde; sonst kann ein Duplikat entstehen.",
    invalidSelection: "Die ausgewählte Taste oder das Licht ist nicht mehr verfügbar.",
    events: {
      single_press: "Einfach gedrückt", double_press: "Doppelt gedrückt",
      triple_press: "Dreifach gedrückt", long_press_start: "Lang gedrückt",
      long_press_end: "Losgelassen", long_press_repeat: "Wiederholung",
    },
    modes: { managed_actions: "Verwaltete Aktionen", event_only: "Nur Ereignisse" },
    results: { ok: "Aktion ausgeführt", cancelled: "Aktion abgebrochen", error: "Aktion fehlgeschlagen", skipped: "Aktion übersprungen", running: "Aktion läuft" },
  },
  en: {
    defaultTitle: "Button Press Controller", subtitle: "BUTTONS · LIVE OVERVIEW",
    online: "Connected", offline: "Unavailable", unknown: "Connection unknown", buttons: "Buttons",
    active: "Active", waiting: "Connecting to the integration …",
    empty: "No controllers configured yet.", choose: "Select a device in the card settings.",
    missing: "The selected device is unavailable.", noEvent: "No events yet",
    idle: "Ready", holding: "Holding", error: "Error", unavailable: "Unavailable",
    repeats: "repeats", title: "Title", device: "Device", automatic: "Automatic (one device)",
    connectionError: "Live connection failed", moreInfo: "Show details",
    setupLight: "Set up a light", wizardTitle: "Control a light with a button",
    stepButton: "1. Select a button", stepLight: "2. Select a light and action", stepReview: "3. Review automation",
    learn: "Press a button now or select one from the list. Its source must already be configured in the integration.",
    mapInfo: "Symbolic overview: numbers follow controller order, not physical positions. Press a button to identify it.",
    button: "Button", selectDevice: "Select a device or press a button", selectButton: "Select a button", selectLight: "Select a light",
    light: "Light", action: "Action", gesture: "Button gesture",
    toggle: "Toggle", turnOn: "Turn on", turnOff: "Turn off",
    dimUp: "Dim up (+10%)", dimDown: "Dim down (−10%)",
    hold: "Long press", dimInfo: "A long press dims repeatedly. The light must support dimming; without a release, repeats stop only at the configured limit or safety timeout.",
    sourceInfo: "The selected gesture must be reported by the button source or configured as a trigger.",
    reviewInfo: "Home Assistant saves a separately editable automation. Existing automations are not deliberately overwritten; Home Assistant may reformat the automation file and add missing IDs. The automation is created only after confirmation.",
    yamlInfo: "Home Assistant's UI-managed automation configuration is required (normally automation: !include automations.yaml).",
    next: "Next", back: "Back", cancel: "Cancel", create: "Create automation", close: "Close",
    saving: "Saving automation …", saved: "Automation saved.",
    activeAutomation: "Home Assistant reports the automation as enabled.", pendingAutomation: "Activation has not yet been confirmed. Check in Home Assistant that the automation is loaded and enabled.",
    openAutomation: "Open automation", saveError: "Saving failed or could not be confirmed",
    uncertain: "Before trying again, check in Home Assistant whether the automation was already saved; otherwise a duplicate may be created.",
    invalidSelection: "The selected button or light is no longer available.",
    events: {
      single_press: "Single press", double_press: "Double press",
      triple_press: "Triple press", long_press_start: "Long press",
      long_press_end: "Released", long_press_repeat: "Repeat",
    },
    modes: { managed_actions: "Managed Actions", event_only: "Event Only" },
    results: { ok: "Action completed", cancelled: "Action cancelled", error: "Action failed", skipped: "Action skipped", running: "Action running" },
  },
};

const escapeText = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[char]);

function lightAutomation(wizard, device, buttonName, lightName) {
  const dim = wizard.action === "dim_up" || wizard.action === "dim_down";
  const events = [wizard.gesture];
  if (dim && wizard.gesture === "long_press_start") events.push("long_press_repeat");
  const actions = {
    toggle: "light.toggle", turn_on: "light.turn_on", turn_off: "light.turn_off",
    dim_up: "light.turn_on", dim_down: "light.turn_on",
  };
  const action = { action: actions[wizard.action], target: { entity_id: wizard.lightId } };
  if (dim) action.data = { brightness_step_pct: wizard.action === "dim_up" ? 10 : -10 };
  return {
    alias: `Button Press Controller: ${device.name} – ${buttonName} – ${lightName}`,
    triggers: events.map((event) => ({
      trigger: "event", event_type: "button_press_controller_event",
      event_data: { device_id: wizard.deviceId, button_id: wizard.buttonId, event_type: event },
    })),
    actions: [action],
    mode: "single",
  };
}

class ButtonPressSubscription extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._devices = null;
    this._generation = 0;
  }

  connectedCallback() {
    this._subscribe();
  }

  disconnectedCallback() {
    this._generation++;
    this._unsubscribe?.();
    this._unsubscribe = null;
    this._subscribing = false;
    this._devices = null;
  }

  set hass(hass) {
    const changed = this._hass?.connection !== hass.connection;
    this._hass = hass;
    if (changed) {
      this._generation++;
      this._unsubscribe?.();
      this._unsubscribe = null;
      this._subscribing = false;
      this._devices = null;
      this._error = null;
    }
    this._subscribe();
    this._render();
  }

  get _t() {
    const locale = (this._hass?.language || "en").toLowerCase().replace(/_/g, "-");
    const language = locale.split("-")[0];
    const base = Object.hasOwn(words, language) ? words[language] : {};
    const regional = Object.hasOwn(words, locale) ? words[locale] : {};
    return {
      ...words.en, ...base, ...regional,
      events: { ...words.en.events, ...base.events, ...regional.events },
    };
  }

  _subscribe() {
    if (!this.isConnected || !this._hass || this._unsubscribe || this._subscribing) return;
    const generation = this._generation;
    this._subscribing = true;
    this._hass.connection.subscribeMessage((devices) => {
      if (generation !== this._generation) return;
      const previous = this._devices;
      this._devices = devices;
      this._error = null;
      this._onDevices?.(devices, previous);
      this._render();
    }, { type: BPC_TYPE }).then((unsubscribe) => {
      if (generation !== this._generation || !this.isConnected) {
        unsubscribe();
        return;
      }
      this._unsubscribe = unsubscribe;
      this._subscribing = false;
    }).catch((error) => {
      if (generation !== this._generation) return;
      this._subscribing = false;
      this._error = error?.message || String(error);
      this._render();
    });
  }
}

class ButtonPressControllerCard extends ButtonPressSubscription {
  static getStubConfig() { return {}; }
  static getConfigElement() { return document.createElement("button-press-controller-card-editor"); }
  getCardSize() { return 5; }
  getGridOptions() { return { columns: 6, min_columns: 3, rows: "auto" }; }

  setConfig(config) {
    if (config.device_id != null && typeof config.device_id !== "string") {
      throw new Error("device_id must be a string");
    }
    this._config = { ...config };
    this._render();
  }

  _render() {
    if (!this._config || !this._hass) return;
    if (this._wizard) {
      if (this._wizardLanguage !== this._hass.language) {
        this._renderWizard();
      }
      if (this._wizard.result === "saved" && !this._wizard.active && this._automationActive(this._wizard.id)) {
        this._wizard.active = true;
        this._renderWizard();
      }
      return;
    }
    const t = this._t;
    const selected = this._config.device_id;
    const device = this._devices?.find((item) => item.device_id === selected) ||
      (!selected && this._devices?.length === 1 ? this._devices[0] : null);
    let message = "";
    if (this._error) message = `${t.connectionError}: ${this._error}`;
    else if (!this._devices) message = t.waiting;
    else if (!this._devices.length) message = t.empty;
    else if (!device) message = selected ? t.missing : t.choose;
    const buttons = device ? Object.entries(device.buttons) : [];
    const active = buttons.filter(([, value]) => value.state === "HOLDING").length;
    const title = this._config.title || device?.name || t.defaultTitle;
    const tiles = buttons.map(([id, button], index) => {
      const sourceId = button.source_type && button.source_type !== "entity" ? null : (button.source_entity ?? id);
      const source = sourceId ? this._hass.states[sourceId] : null;
      const name = source?.attributes?.friendly_name || button.label || id;
      const state = !button.available ? t.unavailable :
        button.state === "HOLDING" ? t.holding : button.state === "ERROR" ? t.error : t.idle;
      const kind = !button.available ? "offline" : button.state === "HOLDING" ? "holding" :
        button.state === "ERROR" ? "error" : "idle";
      const event = t.events[button.last_event] || t.noEvent;
      const resultKey = String(button.last_action_result || "").split(":")[0];
      const result = t.results[resultKey] || "";
      const date = button.last_event_time ? new Date(button.last_event_time) : null;
      const when = date && !Number.isNaN(date.valueOf())
        ? new Intl.DateTimeFormat((this._hass.language || "en").replace(/_/g, "-"), { dateStyle: "short", timeStyle: "short" }).format(date)
        : "—";
      return `<button class="tile ${kind}" ${sourceId ? `data-entity="${escapeText(sourceId)}"` : "disabled"} aria-label="${escapeText(name)}${sourceId ? `: ${escapeText(t.moreInfo)}` : ""}">
        <span class="tile-top"><span class="number">${String(button.number ?? index + 1).padStart(2, "0")}</span><span class="state"><i></i>${escapeText(state)}</span></span>
        <span class="tile-name">${escapeText(name)}</span>
        <span class="tile-event">${escapeText(event)}</span>
        ${result ? `<span class="tile-event">${escapeText(result)}</span>` : ""}
        <span class="tile-bottom"><span>${escapeText(when)}</span><span>${Number(button.repeat_count) || 0} ${escapeText(t.repeats)}</span></span>
      </button>`;
    }).join("");
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;color:var(--primary-text-color);font-family:var(--ha-font-family-body,inherit)}
      ha-card{overflow:hidden;background:var(--ha-card-background,var(--card-background-color,#fff))}
      .hero{position:relative;padding:24px 24px 22px;background:linear-gradient(125deg,#152b45,#204e66 62%,#217866);color:#fff;overflow:hidden}
      .hero:after{content:"";position:absolute;width:190px;height:190px;right:-42px;top:-85px;border:1px solid #ffffff24;border-radius:50%;box-shadow:0 0 0 26px #ffffff09,0 0 0 52px #ffffff07;pointer-events:none}
      .eyebrow{font-size:10px;font-weight:750;letter-spacing:.18em;color:#a6e9d8;margin-bottom:8px}
      h2{font-size:21px;line-height:1.2;margin:0 0 13px;font-weight:700;letter-spacing:-.02em;overflow-wrap:anywhere}
      .status{font-size:12px;font-weight:600;display:inline-flex;align-items:center;gap:7px;color:#dcf7ed}
      .status i,.state i{width:7px;height:7px;border-radius:50%;background:#76e3b8;display:inline-block}
      .status.offline i{background:#ffbc83}.status.offline{color:#ffe0c4}
      .summary{display:flex;gap:28px;padding:17px 24px;border-bottom:1px solid var(--divider-color,#e4e9ec)}
      .metric{display:flex;align-items:baseline;gap:7px}.metric b{font-size:19px;letter-spacing:-.03em}.metric span{color:var(--secondary-text-color);font-size:12px}
      .grid{padding:18px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
      .tile{text-align:left;min-width:0;cursor:pointer;font:inherit;color:var(--primary-text-color);padding:14px;border:1px solid var(--divider-color,#e4e9ec);border-radius:14px;background:var(--secondary-background-color,#f6f8f9);transition:transform .15s,border-color .15s}
      .tile:hover{transform:translateY(-2px);border-color:var(--primary-color,#168c7a)}.tile:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
      .tile:disabled{cursor:default}.tile:disabled:hover{transform:none;border-color:var(--divider-color,#e4e9ec)}.tile.holding:disabled:hover{border-color:#29b78d}
      .tile.holding{border-color:#29b78d;box-shadow:inset 0 0 0 1px #29b78d}.tile-top,.tile-bottom{display:flex;justify-content:space-between;align-items:center;gap:6px}
      .number{font-size:11px;font-weight:800;letter-spacing:.09em;color:var(--secondary-text-color)}
      .state{display:flex;align-items:center;gap:5px;font-size:10px;font-weight:700;color:var(--secondary-text-color)}.state i{width:6px;height:6px;background:#a5b3b7}.holding .state i{background:#19ac80}.error .state i,.offline .state i{background:#e5a159}
      .tile-name,.tile-event,.tile-bottom{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tile-name{font-weight:700;font-size:14px;margin:17px 0 5px}.tile-event{font-size:12px;color:var(--secondary-text-color)}
      .tile-bottom{display:flex;font-size:10px;color:var(--secondary-text-color);margin-top:17px}.tile-bottom span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .message{padding:24px;color:var(--secondary-text-color);font-size:14px;line-height:1.5}
      .setup{margin:0 18px 18px;padding:10px 14px;border:0;border-radius:8px;cursor:pointer;background:var(--primary-color,#168c7a);color:var(--text-primary-color,#fff);font:inherit;font-weight:600}
      dialog{box-sizing:border-box;width:min(520px,calc(100vw - 32px));max-height:calc(100vh - 32px);overflow:auto;border:0;border-radius:16px;padding:24px;color:var(--primary-text-color);background:var(--card-background-color,#fff);box-shadow:0 14px 50px #0005;font:inherit}
      dialog::backdrop{background:#0009}dialog h3{margin:0 0 8px}dialog p{line-height:1.5;font-size:14px;color:var(--secondary-text-color)}
      dialog label{display:block;font-size:13px;font-weight:600;margin:16px 0 6px}dialog select{width:100%;box-sizing:border-box;padding:10px;border:1px solid var(--divider-color,#aaa);border-radius:8px;color:var(--primary-text-color);background:var(--card-background-color,#fff);font:inherit}
      .button-map{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px;max-height:180px;overflow:auto}.map-button{display:flex;flex-direction:column;align-items:center;gap:4px;min-width:0;padding:9px 4px;border:1px solid var(--divider-color,#aaa);border-radius:9px;background:var(--secondary-background-color,#eee);color:var(--primary-text-color);font:inherit;cursor:pointer}.map-button[aria-pressed="true"]{border:2px solid var(--primary-color,#168c7a);background:var(--card-background-color,#fff)}.map-button b{font-size:15px}.map-button span{width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:10px}
      .wizard-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;margin-top:22px}.wizard-actions button,.wizard-actions a{padding:10px 14px;border:0;border-radius:8px;cursor:pointer;font:inherit;text-decoration:none;background:var(--secondary-background-color,#eee);color:var(--primary-text-color)}
      .wizard-actions .primary{background:var(--primary-color,#168c7a);color:var(--text-primary-color,#fff)}.wizard-actions button:disabled{opacity:.5;cursor:default}.wizard-error{color:var(--error-color,#b00020)}
      @container (max-width: 290px){.grid{grid-template-columns:1fr}}
      :host{container-type:inline-size}
    </style><ha-card>
      <div class="hero"><div class="eyebrow">${escapeText(t.subtitle)}</div><h2>${escapeText(title)}</h2>
        ${device ? `<span class="status ${device.connected === true ? "" : "offline"}"><i></i>${escapeText(device.connected === null ? t.unknown : device.connected ? t.online : t.offline)}</span>` : ""}</div>
      ${message ? `<div class="message">${escapeText(message)}</div>` : `<div class="summary"><div class="metric"><b>${buttons.length}</b><span>${escapeText(t.buttons)}</span></div><div class="metric"><b>${active}</b><span>${escapeText(t.active)}</span></div>${t.modes[device?.operating_mode] ? `<div class="metric"><span>${escapeText(t.modes[device.operating_mode])}</span></div>` : ""}</div><div class="grid">${tiles}</div>`}
      ${this._hass.user?.is_admin && this._devices?.length ? `<button class="setup" id="setup-light">${escapeText(t.setupLight)}</button>` : ""}
    </ha-card><dialog id="light-wizard" aria-labelledby="wizard-title"></dialog>`;
    this.shadowRoot.getElementById("setup-light")?.addEventListener("click", () => this._openWizard(device));
    this.shadowRoot.querySelectorAll("[data-entity]").forEach((el) => {
      el.addEventListener("click", () => this.dispatchEvent(new CustomEvent("hass-more-info", {
        detail: { entityId: el.dataset.entity }, bubbles: true, composed: true,
      })));
    });
  }

  _buttonName(device, id) {
    const button = device.buttons[id];
    return this._hass.states[id]?.attributes?.friendly_name || button?.label || id;
  }

  _automationActive(id) {
    return Object.entries(this._hass.states).some(([entityId, state]) =>
      entityId.startsWith("automation.") && state.attributes?.id === id && state.state === "on");
  }

  _openWizard(device) {
    this._wizard = {
      step: 0, deviceId: device?.device_id || "", buttonId: "", lightId: "",
      action: "toggle", gesture: "single_press", result: null, saving: false,
    };
    const dialog = this.shadowRoot.getElementById("light-wizard");
    dialog.addEventListener("cancel", (event) => {
      if (this._wizard?.saving) event.preventDefault();
    });
    dialog.addEventListener("close", () => {
      this._wizard = null;
      this._render();
    }, { once: true });
    this._renderWizard();
    dialog.showModal();
  }

  _onDevices(devices, previous) {
    if (!this._wizard || this._wizard.step !== 0 || !previous) return;
    for (const device of devices) {
      const old = previous.find((item) => item.device_id === device.device_id);
      if (!old) continue;
      for (const [id, button] of Object.entries(device.buttons)) {
        if (button.last_event_time && button.last_event_time !== old.buttons[id]?.last_event_time) {
          this._wizard.deviceId = device.device_id;
          this._wizard.buttonId = id;
          this._renderWizard();
          return;
        }
      }
    }
  }

  _renderWizard() {
    const w = this._wizard;
    const dialog = this.shadowRoot.getElementById("light-wizard");
    if (!w || !dialog) return;
    this._wizardLanguage = this._hass.language;
    const focusedId = this.shadowRoot.activeElement?.id;
    const t = this._t;
    const device = this._devices?.find((item) => item.device_id === w.deviceId);
    const light = this._hass.states[w.lightId];
    const actionNames = {
      toggle: t.toggle, turn_on: t.turnOn, turn_off: t.turnOff, dim_up: t.dimUp, dim_down: t.dimDown,
    };
    const gestureNames = {
      single_press: t.events.single_press, double_press: t.events.double_press,
      triple_press: t.events.triple_press, long_press_start: t.hold,
    };
    const option = (value, label, selected) =>
      `<option value="${escapeText(value)}"${selected ? " selected" : ""}>${escapeText(label)}</option>`;
    let body;
    if (w.result) {
      body = w.result === "saved"
        ? `<p>${escapeText(t.saved)} ${escapeText(w.active ? t.activeAutomation : t.pendingAutomation)}</p>`
        : `<p class="wizard-error">${escapeText(t.saveError)}: ${escapeText(w.error)}</p><p>${escapeText(t.uncertain)}</p>`;
      body += `<div class="wizard-actions"><a href="/config/automation/edit/${encodeURIComponent(w.id)}" target="_blank" rel="noopener">${escapeText(t.openAutomation)}</a><button id="wizard-close" class="primary">${escapeText(t.close)}</button></div>`;
    } else if (w.step === 0) {
      const buttons = Object.entries(device?.buttons || {});
      const map = buttons.map(([id, button], index) =>
        `<button type="button" id="wizard-map-${index}" class="map-button" data-button="${escapeText(id)}" aria-pressed="${id === w.buttonId}"><b>${escapeText(String(button.number ?? index + 1).padStart(2, "0"))}</b><span>${escapeText(this._buttonName(device, id))}</span></button>`
      ).join("");
      body = `<h3>${escapeText(t.stepButton)}</h3><p>${escapeText(t.learn)}</p>
        <label for="wizard-device">${escapeText(t.device)}</label><select id="wizard-device">
        ${option("", t.selectDevice, !w.deviceId)}${(this._devices || []).map((item) => option(item.device_id, item.name, item.device_id === w.deviceId)).join("")}</select>
        ${device ? `<p>${escapeText(t.mapInfo)}</p><div class="button-map" role="group" aria-label="${escapeText(t.button)}">${map}</div>` : ""}
        <label for="wizard-button">${escapeText(t.button)}</label><select id="wizard-button">
        ${option("", t.selectButton, !w.buttonId)}${buttons.map(([id, button], index) => option(id, `${String(button.number ?? index + 1).padStart(2, "0")} · ${this._buttonName(device, id)}`, id === w.buttonId)).join("")}</select>
        <div class="wizard-actions"><button id="wizard-cancel">${escapeText(t.cancel)}</button><button id="wizard-next" class="primary" ${!device?.buttons[w.buttonId] ? "disabled" : ""}>${escapeText(t.next)}</button></div>`;
    } else if (w.step === 1) {
      const lights = Object.entries(this._hass.states).filter(([id]) => id.startsWith("light."))
        .sort(([a, x], [b, y]) => (x.attributes?.friendly_name || a).localeCompare(y.attributes?.friendly_name || b));
      body = `<h3>${escapeText(t.stepLight)}</h3><label for="wizard-light">${escapeText(t.light)}</label><select id="wizard-light">
        ${option("", t.selectLight, !w.lightId)}${lights.map(([id, state]) => option(id, state.attributes?.friendly_name || id, id === w.lightId)).join("")}</select>
        <label for="wizard-action">${escapeText(t.action)}</label><select id="wizard-action">${Object.entries(actionNames).map(([id, name]) => option(id, name, id === w.action)).join("")}</select>
        <label for="wizard-gesture">${escapeText(t.gesture)}</label><select id="wizard-gesture">${Object.entries(gestureNames).map(([id, name]) => option(id, name, id === w.gesture)).join("")}</select>
        <p>${escapeText(t.sourceInfo)}</p>${w.action.startsWith("dim_") ? `<p>${escapeText(t.dimInfo)}</p>` : ""}
        <div class="wizard-actions"><button id="wizard-cancel">${escapeText(t.cancel)}</button><button id="wizard-back">${escapeText(t.back)}</button><button id="wizard-next" class="primary" ${!light ? "disabled" : ""}>${escapeText(t.next)}</button></div>`;
    } else {
      const lightName = light?.attributes?.friendly_name || w.lightId;
      body = `<h3>${escapeText(t.stepReview)}</h3>
        <p>${escapeText(t.device)}: ${escapeText(device?.name || w.deviceId)}<br>${escapeText(t.button)}: ${escapeText(device ? this._buttonName(device, w.buttonId) : w.buttonId)}<br>
        ${escapeText(t.light)}: ${escapeText(lightName)}<br>${escapeText(t.action)}: ${escapeText(actionNames[w.action])}<br>${escapeText(t.gesture)}: ${escapeText(gestureNames[w.gesture])}</p>
        ${w.action.startsWith("dim_") ? `<p>${escapeText(t.dimInfo)}</p>` : ""}
        <p>${escapeText(t.reviewInfo)}</p><p>${escapeText(t.yamlInfo)}</p>${w.error ? `<p class="wizard-error">${escapeText(w.error)}</p>` : ""}
        <div class="wizard-actions"><button id="wizard-cancel" ${w.saving ? "disabled" : ""}>${escapeText(t.cancel)}</button><button id="wizard-back" ${w.saving ? "disabled" : ""}>${escapeText(t.back)}</button><button id="wizard-create" class="primary" ${w.saving ? "disabled" : ""}>${escapeText(w.saving ? t.saving : t.create)}</button></div>`;
    }
    dialog.innerHTML = `<h2 id="wizard-title">${escapeText(t.wizardTitle)}</h2>${body}`;
    const on = (id, event, handler) => dialog.querySelector(`#${id}`)?.addEventListener(event, handler);
    on("wizard-device", "change", (e) => { w.deviceId = e.target.value; w.buttonId = ""; this._renderWizard(); });
    on("wizard-button", "change", (e) => { w.buttonId = e.target.value; this._renderWizard(); });
    dialog.querySelectorAll("[data-button]").forEach((el) => el.addEventListener("click", () => {
      w.buttonId = el.dataset.button;
      this._renderWizard();
    }));
    on("wizard-light", "change", (e) => { w.lightId = e.target.value; this._renderWizard(); });
    on("wizard-action", "change", (e) => {
      w.action = e.target.value;
      w.gesture = w.action.startsWith("dim_") ? "long_press_start" : "single_press";
      this._renderWizard();
    });
    on("wizard-gesture", "change", (e) => { w.gesture = e.target.value; });
    on("wizard-next", "click", () => { w.step++; this._renderWizard(); });
    on("wizard-back", "click", () => { w.step--; w.error = null; this._renderWizard(); });
    on("wizard-cancel", "click", () => dialog.close());
    on("wizard-close", "click", () => dialog.close());
    on("wizard-create", "click", () => this._saveAutomation());
    if (focusedId) dialog.querySelector(`#${focusedId}`)?.focus();
  }

  async _saveAutomation() {
    const w = this._wizard;
    if (!w || w.saving || w.result) return;
    const device = this._devices?.find((item) => item.device_id === w.deviceId);
    const light = this._hass.states[w.lightId];
    if (!device?.buttons[w.buttonId] || !w.lightId.startsWith("light.") || !light) {
      w.error = this._t.invalidSelection;
      this._renderWizard();
      return;
    }
    const random = new Uint32Array(4);
    try {
      globalThis.crypto.getRandomValues(random);
    } catch (error) {
      w.error = error?.message || String(error);
      this._renderWizard();
      return;
    }
    w.id = `bpc_${Array.from(random, (part) => part.toString(16).padStart(8, "0")).join("")}`;
    const config = lightAutomation(w, device, this._buttonName(device, w.buttonId),
      light.attributes?.friendly_name || w.lightId);
    w.saving = true;
    w.error = null;
    this._renderWizard();
    try {
      await this._hass.callApi("POST", `config/automation/config/${w.id}`, config);
      w.result = "saved";
      w.active = this._automationActive(w.id);
    } catch (error) {
      w.result = "error";
      w.error = error?.message || String(error);
    } finally {
      w.saving = false;
      if (this._wizard === w) this._renderWizard();
    }
  }
}

class ButtonPressControllerCardEditor extends ButtonPressSubscription {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  _render() {
    if (!this._config || !this._hass) return;
    if (["title", "device"].includes(this.shadowRoot.activeElement?.id)) return;
    const t = this._t;
    const options = (this._devices || []).map((device) =>
      `<option value="${escapeText(device.device_id)}" ${device.device_id === this._config.device_id ? "selected" : ""}>${escapeText(device.name)}</option>`
    ).join("");
    this.shadowRoot.innerHTML = `<style>
      label{display:block;color:var(--secondary-text-color);font-size:13px;margin:16px 0 6px}
      input,select{box-sizing:border-box;width:100%;padding:12px;border:1px solid var(--divider-color,#aaa);border-radius:6px;color:var(--primary-text-color);background:var(--card-background-color);font:inherit}
      .error{color:var(--error-color);font-size:13px}
    </style>
      <label for="title">${escapeText(t.title)}</label><input id="title" value="${escapeText(this._config.title || "")}">
      <label for="device">${escapeText(t.device)}</label><select id="device"><option value="">${escapeText(t.automatic)}</option>${options}</select>
      ${this._error ? `<p class="error">${escapeText(t.connectionError)}: ${escapeText(this._error)}</p>` : ""}`;
    const update = (key, value) => {
      const config = { ...this._config };
      if (value) config[key] = value; else delete config[key];
      this._config = config;
      this.dispatchEvent(new CustomEvent("config-changed", {
        detail: { config }, bubbles: true, composed: true,
      }));
    };
    this.shadowRoot.getElementById("title").addEventListener("change", (event) => update("title", event.target.value));
    this.shadowRoot.getElementById("device").addEventListener("change", (event) => update("device_id", event.target.value));
    for (const id of ["title", "device"]) {
      this.shadowRoot.getElementById(id).addEventListener("blur", () => {
        setTimeout(() => {
          if (this.isConnected) this._render();
        }, 0);
      });
    }
  }
}

if (!customElements.get("button-press-controller-card-editor")) {
  customElements.define("button-press-controller-card-editor", ButtonPressControllerCardEditor);
}
if (!customElements.get("button-press-controller-card")) {
  customElements.define("button-press-controller-card", ButtonPressControllerCard);
}
window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "button-press-controller-card")) {
  window.customCards.push({
    type: "button-press-controller-card",
    name: "Button Press Controller",
    description: "Live overview of your button controller.",
    preview: true,
  });
}
