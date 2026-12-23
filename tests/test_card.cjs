const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function setup() {
  const registry = new Map();
  class Element {
    constructor() { this.isConnected = true; this.events = []; }
    attachShadow() {
      this.shadowRoot = {
        innerHTML: "", activeElement: null,
        querySelectorAll: () => [], getElementById: () => ({ addEventListener() {} }),
      };
    }
    dispatchEvent(event) { this.events.push(event); }
  }
  const context = {
    HTMLElement: Element,
    customElements: {
      define: (name, value) => registry.set(name, value),
      get: (name) => registry.get(name),
    },
    document: { createElement: (name) => new (registry.get(name))() },
    window: {},
    crypto: require("node:crypto").webcrypto,
    CustomEvent: class { constructor(type, options) { this.type = type; Object.assign(this, options); } },
    Intl, Date, setTimeout,
  };
  const file = path.join(__dirname, "..", "custom_components", "button_press_controller",
    "frontend", "button-press-controller-card.js");
  vm.runInNewContext(fs.readFileSync(file, "utf8"), context);
  return registry.get("button-press-controller-card");
}

test("card displays live snapshots safely and exposes unavailable state", async () => {
  const Card = setup();
  const card = new Card();
  let update;
  let unsubscribed = 0;
  card.setConfig({});
  card.hass = {
    language: "de",
    states: { "event.a": { attributes: { friendly_name: "<script>alert(1)</script>" } } },
    connection: {
      subscribeMessage: async (callback) => {
        update = callback;
        return () => { unsubscribed++; };
      },
    },
  };
  update([{
    device_id: "one", name: "Wohnzimmer", connected: true,
    buttons: { "event.a": { available: true, state: "HOLDING", last_event: "long_press_start", repeat_count: 2 } },
  }]);
  await Promise.resolve();
  assert.match(card.shadowRoot.innerHTML, /Wohnzimmer/);
  assert.match(card.shadowRoot.innerHTML, /Gedrückt/);
  assert.match(card.shadowRoot.innerHTML, /&lt;script&gt;/);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /<script>/);
  update([{ device_id: "one", name: "Wohnzimmer", connected: false,
    buttons: { "event.a": { available: false, state: "IDLE", repeat_count: 0 } } }]);
  assert.match(card.shadowRoot.innerHTML, /Nicht verfügbar/);
  card.isConnected = false;
  card.disconnectedCallback();
  assert.equal(unsubscribed, 1);
});

test("late subscription is cleaned up when card was removed", async () => {
  const Card = setup();
  const card = new Card();
  let resolve;
  let unsubscribed = 0;
  card.setConfig({});
  card.hass = {
    language: "en", states: {},
    connection: { subscribeMessage: () => new Promise((done) => { resolve = done; }) },
  };
  card.isConnected = false;
  card.disconnectedCallback();
  resolve(() => { unsubscribed++; });
  await Promise.resolve();
  assert.equal(unsubscribed, 1);
});

test("trigger-based buttons show their configured names and unknown connectivity", () => {
  const Card = setup();
  const card = new Card();
  card.setConfig({});
  card.hass = {
    language: "de", states: {},
    connection: {
      subscribeMessage: async (callback) => {
        callback([{ device_id: "one", name: "Remote", connected: null,
          buttons: { button_1: { source_type: "trigger", label: "Wippe links",
            available: true, state: "IDLE", repeat_count: 0 } } }]);
        return () => {};
      },
    },
  };
  assert.match(card.shadowRoot.innerHTML, /Verbindung unbekannt/);
  assert.match(card.shadowRoot.innerHTML, /Wippe links/);
  assert.match(card.shadowRoot.innerHTML, / disabled/);
});

test("card and editor select the configured language with English fallback", () => {
  const Card = setup();
  for (const component of [new Card(), Card.getConfigElement()]) {
    for (const [language, expected] of [
      ["de", "Licht einrichten"], ["de-CH", "Licht einrichten"],
      ["DE_de", "Licht einrichten"], ["en-GB", "Set up a light"],
      ["fr", "Set up a light"], [undefined, "Set up a light"],
    ]) {
      component._hass = { language };
      assert.equal(component._t.setupLight, expected);
    }
  }
});

test("card formats event dates for regional language identifiers", () => {
  const Card = setup();
  const card = new Card();
  card.setConfig({});
  card._devices = [{ device_id: "one", name: "Remote", connected: true,
    buttons: { button_1: { source_type: "trigger", available: true, state: "IDLE",
      last_event: "single_press", last_event_time: "2026-01-01T10:00:00Z" } } }];
  card._hass = { language: "de_DE", states: {} };
  card._render();
  assert.match(card.shadowRoot.innerHTML, /Einfach gedrückt/);
});

test("card editor preserves an open device selector until focus leaves", async () => {
  const Card = setup();
  const editor = Card.getConfigElement();
  const handlers = {};
  editor.shadowRoot.getElementById = (id) => ({
    addEventListener: (type, handler) => { handlers[`${id}:${type}`] = handler; },
  });
  editor._hass = { language: "de" };
  editor._devices = [{ device_id: "one", name: "Erster" }, { device_id: "two", name: "Zweiter" }];
  editor.setConfig({});
  const original = editor.shadowRoot.innerHTML;
  editor.shadowRoot.activeElement = { id: "device" };
  editor._devices = [...editor._devices, { device_id: "three", name: "Dritter" }];
  editor._render();
  assert.equal(editor.shadowRoot.innerHTML, original);
  handlers["device:change"]({ target: { value: "two" } });
  assert.equal(editor._config.device_id, "two");
  assert.equal(editor.events.at(-1).detail.config.device_id, "two");
  editor.shadowRoot.activeElement = null;
  handlers["device:blur"]();
  await new Promise((resolve) => setTimeout(resolve, 10));
  assert.match(editor.shadowRoot.innerHTML, /Dritter/);
  assert.match(editor.shadowRoot.innerHTML, /value="two" selected/);
});

function wizardCard() {
  const Card = setup();
  const card = new Card();
  card._devices = [{ device_id: "one", name: "Remote", buttons: {
    button_1: { label: "Left", source_type: "trigger", last_event_time: null },
    button_2: { label: "Right", source_type: "trigger", last_event_time: null },
  } }];
  card._hass = {
    language: "en", states: { "light.living": { attributes: { friendly_name: "Living room" } } },
  };
  card._wizard = {
    step: 2, deviceId: "one", buttonId: "button_1", lightId: "light.living",
    action: "toggle", gesture: "single_press", result: null, saving: false,
  };
  card._renderWizard = () => {};
  return card;
}

test("open light wizard refreshes when Home Assistant language changes", () => {
  const card = wizardCard();
  card._config = {};
  card._wizardLanguage = "en";
  let renders = 0;
  card._renderWizard = () => { renders++; };
  card._hass.language = "de";
  card._render();
  assert.equal(renders, 1);
});

test("wizard saves one editable event-based automation and prevents concurrent submissions", async () => {
  const card = wizardCard();
  const requests = [];
  let resolve;
  card._hass.callApi = (...args) => {
    requests.push(args);
    return new Promise((done) => { resolve = done; });
  };
  const saving = card._saveAutomation();
  await card._saveAutomation();
  assert.equal(requests.length, 1);
  const [method, url, raw] = requests[0];
  const config = JSON.parse(JSON.stringify(raw));
  assert.equal(method, "POST");
  assert.match(url, /^config\/automation\/config\/bpc_[0-9a-f]{32}$/);
  assert.deepEqual(config.triggers, [{
    trigger: "event", event_type: "button_press_controller_event",
    event_data: { device_id: "one", button_id: "button_1", event_type: "single_press" },
  }]);
  assert.deepEqual(config.actions, [{ action: "light.toggle", target: { entity_id: "light.living" } }]);
  assert.equal(config.mode, "single");
  assert.equal(card._wizard.saving, true);
  resolve({ result: "ok" });
  await saving;
  assert.equal(card._wizard.result, "saved");
  assert.equal(card._wizard.active, false);
  await card._saveAutomation();
  assert.equal(requests.length, 1);
});

test("dimming on hold reacts to start and repeats, while other gestures trigger once", async () => {
  for (const [gesture, events, amount] of [
    ["long_press_start", ["long_press_start", "long_press_repeat"], -10],
    ["double_press", ["double_press"], 10],
  ]) {
    const card = wizardCard();
    card._wizard.gesture = gesture;
    card._wizard.action = amount < 0 ? "dim_down" : "dim_up";
    let config;
    card._hass.callApi = async (_method, _url, data) => { config = data; };
    await card._saveAutomation();
    assert.deepEqual(Array.from(config.triggers, (trigger) => trigger.event_data.event_type), events);
    assert.equal(config.actions[0].action, "light.turn_on");
    assert.equal(config.actions[0].data.brightness_step_pct, amount);
  }
});

test("wizard learns new button events but ignores existing snapshots", () => {
  const card = wizardCard();
  card._wizard.step = 0;
  const previous = card._devices;
  card._onDevices(previous, previous);
  assert.equal(card._wizard.buttonId, "button_1");
  const updated = [{ ...previous[0], buttons: { ...previous[0].buttons,
    button_2: { ...previous[0].buttons.button_2, last_event_time: "2026-01-01T10:00:00Z" },
  } }];
  card._onDevices(updated, previous);
  assert.equal(card._wizard.buttonId, "button_2");
});

test("wizard highlights the learned numbered button in the symbolic overview", () => {
  const card = wizardCard();
  const render = Object.getPrototypeOf(card)._renderWizard.bind(card);
  const dialog = { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
  card.shadowRoot.getElementById = () => dialog;
  card._wizard.step = 0;
  card._devices[0].buttons.button_2.number = 4;
  card._renderWizard = render;
  const previous = card._devices;
  const updated = [{ ...previous[0], buttons: { ...previous[0].buttons,
    button_2: { ...previous[0].buttons.button_2, last_event_time: "2026-01-01T10:00:00Z" },
  } }];
  card._devices = updated;
  card._onDevices(updated, previous);
  assert.match(dialog.innerHTML, /data-button="button_2" aria-pressed="true"><b>04<\/b>/);
  assert.match(dialog.innerHTML, /value="button_2" selected>04 · Right/);
});

test("failed or invalid saves are visible and never automatically retried", async () => {
  const card = wizardCard();
  let calls = 0;
  card._hass.callApi = async () => { calls++; throw new Error("offline"); };
  await card._saveAutomation();
  assert.equal(card._wizard.result, "error");
  assert.equal(card._wizard.error, "offline");
  await card._saveAutomation();
  assert.equal(calls, 1);

  const invalid = wizardCard();
  invalid._hass.states = {};
  invalid._hass.callApi = () => { throw new Error("must not save"); };
  await invalid._saveAutomation();
  assert.equal(invalid._wizard.result, null);
  assert.match(invalid._wizard.error, /no longer available/);
});

test("saved automation is only marked enabled when Home Assistant reports its ID on", async () => {
  const card = wizardCard();
  card._hass.callApi = async (_method, url) => {
    const id = url.split("/").at(-1);
    card._hass.states["automation.test"] = { state: "on", attributes: { id } };
  };
  await card._saveAutomation();
  assert.equal(card._wizard.active, true);
  card._hass.states["automation.test"].state = "off";
  assert.equal(card._automationActive(card._wizard.id), false);
});

test("card shows operating mode, last action result and non-entity sources", async () => {
  const Card = setup();
  const card = new Card();
  let update;
  card.setConfig({});
  card.hass = {
    language: "en",
    states: { "event.a": { attributes: { friendly_name: "Entity" } } },
    connection: { subscribeMessage: async (callback) => { update = callback; return () => {}; } },
  };
  update([{
    device_id: "one", name: "Remote", connected: null, operating_mode: "event_only",
    buttons: {
      "event.a#up": { source_type: "entity", source_entity: "event.a", available: true, state: "IDLE",
        last_action_result: "error: RuntimeError" },
      button_1: { source_type: "zwave_js_event", label: "Scene 1", available: true, state: "IDLE",
        last_action_result: "ok" },
    },
  }]);
  await Promise.resolve();
  const html = card.shadowRoot.innerHTML;
  assert.match(html, /Event Only/);
  assert.match(html, /Action failed/);
  assert.match(html, /Action completed/);
  assert.match(html, /data-entity="event\.a"/);
  assert.equal((html.match(/data-entity=/g) || []).length, 1);
});
