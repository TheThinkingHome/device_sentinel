// File: tools/panel_checks/check_simple_dashboard.js, Version: 0.32.0 (2026-12-18)
// Panel checks: Simple and Advanced (rules DASH-03, DASH-04, BAT-17, MUTE-09).
// The setting opens the dashboard; the switch holds while the page is
// open, through a hidden tab, and saves the setting for an admin, with
// nothing kept in the browser; Simple's tabs, its device page, Exclude
// this device included
// and its battery chart; a label mute's line, and no Mute by label.
// Run with: LC_ALL=en_US.UTF-8 node check_simple_dashboard.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PREFIX = "/device-sentinel";

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) { passed += 1; console.log(`  ok    ${label}`); return; }
  failed += 1;
  console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));
const DEVICE = payloads._ids ? payloads._ids.alpha : "alpha";

const ACTIONS = {
  area_id: "bedroom", name_by_user: "Button Randy Night Table", integration_name: "0x00158d0001",
  labels: [{ id: "quiet", name: "Quiet", meaning: "mutes battery and signal" }, { id: "bedside", name: "Bedside", meaning: "" }],
  last_seen_off: true,
  mutes: {
    everything: { on: false, source: null, here: false },
    freeze: { on: false, source: null, here: false },
    battery: { on: true, source: "label: Quiet", here: false, labels: ["quiet"] },
    signal: { on: true, source: "label: Quiet", here: false, labels: ["quiet"] },
  },
};
const CHOICES = { areas: [{ id: "bedroom", name: "Master Bedroom" }, { id: "laundry", name: "Laundry" }],
  labels: [{ id: "garage", name: "Garage", meaning: "mutes freeze", devices: 3 }, { id: "quiet", name: "Quiet", meaning: "mutes battery and signal", devices: 1 }] };

async function open(answers, tweak = () => {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}${answers.__path || `/device/${DEVICE}`}`, virtualConsole,
  });
  const { window } = dom;
  window.customElements.define("ha-menu-button", class extends window.HTMLElement {});
  window.eval(fs.readFileSync(PANEL, "utf8"));
  const panel = window.document.createElement("device-sentinel-panel");
  const route = () => ({ prefix: PREFIX, path: window.location.pathname.slice(PREFIX.length) });
  window.addEventListener("location-changed", () => {
    if (window.location.pathname.startsWith(PREFIX)) panel.route = route();
  });
  window.document.body.append(panel);
  panel.route = route();
  const calls = [];
  const hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (answers[kind]) return answers[kind](message);
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: answers.__mode || "advanced" };
      if (kind === "device") {
        const page = JSON.parse(JSON.stringify(payloads.device));
        page.identity.device_id = DEVICE;
        page.identity.name = "Button Randy Night Table";
        page.identity.area = "Master Bedroom";
        page.identity.muted = "battery (label: Quiet); signal (label: Quiet)";
        page.identity.actions = JSON.parse(JSON.stringify(ACTIONS));
        page.status.rule = "14-Day Trimmed Maximum";
        page.status.window = 43200;
        tweak(page);
        return page;
      }
      if (kind === "device_choices") return CHOICES;
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    user: { is_admin: answers.__admin !== false },
  };
  panel.hass = hass;
  await settle();
  return { window, panel, root: panel.shadowRoot, calls };
}

const rowCell = (root, label) => {
  const row = [...root.querySelectorAll("table.kv tr:not(.kvgroup)")].find((tr) => tr.firstChild && tr.firstChild.textContent === label);
  return row ? row.lastChild : null;
};
// The wait rule sits under Its Rhythm, as its own line
// with the Trimmed Maximum button beside it (rule DASH-08).
const waitLine = (root) => {
  const span = [...root.querySelectorAll(".actcol > span")].find((s) => s.textContent.startsWith("Wait rule:"));
  return span ? span.parentNode : null;
};
const buttonIn = (node, text) => node && [...node.querySelectorAll("button")].find((b) => b.textContent === text);
const click = async (node) => { node.click(); await settle(); };

const tabs = (root) => [...root.querySelectorAll(".tab")].map((t) => t.textContent.replace(/ \(\d+\)$/, ""));
const modeButton = (root, label) => [...root.querySelectorAll(".modes button")].find((b) => b.textContent === label);
const anyButton = (root, label) => [...root.querySelectorAll("button")].find((b) => b.textContent === label);
const text = (root) => root.querySelector(".pane").textContent;
const DOOR = Array(60).fill(0).map((_, i) => 40 - 0.4 * i);
const withBattery = (p) => {
  p.battery = { daily: DOOR, now: 16.4, threshold: 15, readable: true, weeks: [20, 19, 18, 17, 16.5],
    reading: "falling", fit: null, sentence: "Falling about 2.8 points a week.", falling: true,
    left: "about 4 to 6 weeks", left_soon: true, days_setting: 30,
    projection: { curved: false, level: 16.4, near: 33, far: 41, centre: 37, near_path: [-0.5, 0], far_path: [-0.4, 0] } };
};

const labelsOf = (root) => [...root.querySelectorAll("table.kv tr")].map((tr) =>
  tr.classList.contains("kvgroup") ? `[${tr.textContent}]` : tr.firstChild.textContent);
const buttons = (cell) => (cell ? [...cell.querySelectorAll("button")].map((b) => b.textContent) : []);

(async () => {
  console.log("The setting opens the dashboard");
  let { root, panel, window, calls } = await open({ __mode: "simple", __path: "" });
  check("Simple: Signal Trends is off the tab row, Integrations and Networks on it, and no Classification or Problem List tab",
    !tabs(root).includes("Signal Trends") && !tabs(root).includes("Classification") && !tabs(root).includes("Problem List")
    && tabs(root).includes("Integrations") && tabs(root).includes("Networks") && tabs(root).length === 6, tabs(root));
  check("the switch shows Simple pressed", modeButton(root, "Simple").getAttribute("aria-pressed") === "true");
  await click(modeButton(root, "Advanced"));
  check("the switch moves the page to Advanced", tabs(root).length === 7, tabs(root));
  check("and shows Advanced pressed", modeButton(root, "Advanced").getAttribute("aria-pressed") === "true");
  let saved = calls.filter((m) => m.type === "device_sentinel/dashboard_mode");
  check("the press saves Advanced as the setting, for the next visit", saved.length === 1 && saved[0].mode === "advanced", saved);
  // A tab hidden for five minutes: Home Assistant takes the dashboard
  // out of the page and puts the same one back when it is shown (rule DASH-03).
  panel.remove();
  window.document.body.append(panel);
  await panel._refresh();
  await settle();
  check("a hidden tab shown again keeps the switch", tabs(root).length === 7
    && modeButton(root, "Advanced").getAttribute("aria-pressed") === "true", tabs(root));
  check("nothing is kept in the browser", window.localStorage.length === 0 && window.sessionStorage.length === 0);
  // Leaving for another page of Home Assistant: the dashboard opened
  // again is a new one, which starts from the setting.
  ({ root } = await open({ __mode: "simple", __path: "" }));
  check("a dashboard opened again starts from the setting", tabs(root).length === 6, tabs(root));
  // Someone who is not an admin: the switch works for the visit and
  // saves nothing (rule DASH-03).
  ({ root, calls } = await open({ __mode: "simple", __path: "", __admin: false }));
  await click(modeButton(root, "Advanced"));
  check("for someone who is not an admin, the switch moves the page", tabs(root).length === 7, tabs(root));
  check("and saves nothing", !calls.some((m) => m.type === "device_sentinel/dashboard_mode"), calls.map((m) => m.type));
  ({ root } = await open({ __mode: "simple", __path: "/signal-trends" }));
  check("a hidden tab still opens from a link, and shows while open", tabs(root).includes("Signal Trends"), tabs(root));
  ({ root } = await open({ __mode: "advanced", __path: "" }));
  check("Advanced: all seven tabs", tabs(root).length === 7, tabs(root));

  console.log("Simple's device page");
  ({ root } = await open({ __mode: "simple" }, (p) => { withBattery(p); p.status.category = "reporting"; }));
  // "Not Set" is the link that sets it; a value that is set is grey,
  // with nothing to press (rules DASH-04, DEV-07, DEV-10).
  check("an empty type reads Not Set, a link", rowCell(root, "Type").textContent === "Not Set"
    && buttons(rowCell(root, "Type")).join() === "Not Set", rowCell(root, "Type").innerHTML);
  check("an area that is set is grey, with nothing to press", rowCell(root, "Area").textContent === "Master Bedroom"
    && !buttons(rowCell(root, "Area")).length && Boolean(rowCell(root, "Area").querySelector("span.muted")), rowCell(root, "Area").innerHTML);
  check("an unanswered Power reads Not Set, a link", rowCell(root, "Powered by").textContent === "Not Set"
    && buttons(rowCell(root, "Powered by")).join() === "Not Set", rowCell(root, "Powered by").textContent);
  await click(buttonIn(rowCell(root, "Type"), "Not Set"));
  check("pressing Not Set opens the type choices in place, with Save and Cancel",
    Boolean(rowCell(root, "Type").querySelector('select[aria-label="What this device is"]'))
    && buttons(rowCell(root, "Type")).join() === "Save,Cancel", buttons(rowCell(root, "Type")));
  await click(buttonIn(rowCell(root, "Type"), "Cancel"));
  check("Cancel puts Not Set back", buttons(rowCell(root, "Type")).join() === "Not Set", buttons(rowCell(root, "Type")));
  // Labels are Advanced's: Simple has no Labels row, and a label's
  // mute is one line that points there (rules DASH-04, MUTE-09).
  check("no Labels row", !rowCell(root, "Labels"));
  const labelLines = [...rowCell(root, "Muted").querySelectorAll(".actnote")].map((n) => n.textContent);
  check("a label's mute is one line pointing to Advanced",
    labelLines.includes("Battery is muted by the label Quiet. Switch to Advanced to change it.")
    && labelLines.includes("Signal is muted by the label Quiet. Switch to Advanced to change it."), labelLines);
  check("and lights no button", ![...rowCell(root, "Muted").querySelectorAll("button.chip")].some((b) => b.classList.contains("on")));
  check("Exclude this device shows in Simple too", Boolean(rowCell(root, "Excluded")) && anyButton(root, "Exclude this device"),
    labelsOf(root));
  check("every device mute button stays", ["Mute freeze", "Mute unavailable", "Mute everything"].every((w) => buttons(rowCell(root, "Muted")).includes(w)),
    buttons(rowCell(root, "Muted")));
  check("no Mute by label", !anyButton(root, "Mute by label"));
  await click(buttonIn(rowCell(root, "Muted"), "Advanced"));
  check("Advanced, in the line, switches the view to Advanced, where the Labels row is",
    modeButton(root, "Advanced").getAttribute("aria-pressed") === "true" && Boolean(rowCell(root, "Labels")));
  ({ root } = await open({ __mode: "simple" }, (p) => { withBattery(p); p.status.category = "reporting"; }));
  check("no rhythm or wait rule for a device that is reporting", !text(root).includes("Its Rhythm") && !waitLine(root));
  // A device its hub judges shows no gaps, as in Advanced (rule STACK-10).
  ({ root } = await open({ __mode: "simple" }, (p) => {
    p.status.category = "never_reported";
    p.status.judged_by = { how: "hub", hub_id: "hub1", hub_name: "Garage Smart Bridge", hub_page: false };
  }));
  check("a device judged by its hub shows no Gaps in Simple", !text(root).includes("Gaps, Last 14 Days"));
  ({ root } = await open({ __mode: "simple" }, (p) => { withBattery(p); p.battery.now = 15.5; p.status.category = "reporting"; }));
  check("a level reads as reported, 15.5% (0.27.1)", text(root).includes("15.5% now") && !text(root).includes("16% now"));
  check("no history ranges and no signal chart", !anyButton(root, "30 Days") && !text(root).includes("Signal median") && !root.querySelector("[aria-label=\"Time range for the graphs\"]"), text(root).match(/Signal.{0,40}/g));
  check("the battery chart with its expected fall", !!root.querySelector(".futurechart polygon"));
  check("in words", text(root).includes("Expected empty in about 4 to 6 weeks."));
  check("and only once", text(root).split("about 4 to 6 weeks").length === 2, text(root).match(/.{0,30}about 4 to 6 weeks.{0,10}/g));
  // A falling cell whose time left is not soon: the sentence carries it,
  // said once (rule BAT-12).
  ({ root } = await open({ __mode: "simple" }, (p) => {
    withBattery(p); p.status.category = "reporting";
    Object.assign(p.battery, { now: 40, sentence: "Battery charge is falling, about 1.6 points a week. Expected empty in about 8 to 11 weeks.", left: "about 8 to 11 weeks", left_soon: false, target: 0 });
  }));
  check("a time left that is not soon is said in the sentence, once", text(root).includes("about 1.6 points a week. Expected empty in about 8 to 11 weeks.")
    && text(root).split("about 8 to 11 weeks").length === 2,
    text(root).match(/Falling.{0,80}/));
  ({ root } = await open({ __mode: "simple" }, (p) => {
    withBattery(p); p.status.category = "reporting";
    Object.assign(p.battery, { now: 40, sentence: "Battery charge is falling, about 1.6 points a week. Expected to reach 20% in about 8 to 11 weeks.", left: "about 8 to 11 weeks", left_soon: false, target: 20 });
  }));
  check("or the day it reaches your threshold", text(root).includes("Expected to reach 20% in about 8 to 11 weeks.")
    && !text(root).includes("It reaches your 20%"),
    text(root).match(/Falling.{0,80}/));
  ({ root } = await open({ __mode: "simple" }, (p) => { withBattery(p); p.battery.now = 15.5; p.status.category = "reporting"; }));
  check("Last seen sensor shows while it is switched off", !!rowCell(root, "Last seen sensor"));
  ({ root } = await open({ __mode: "simple" }, (p) => { p.identity.actions.last_seen_off = false; p.status.category = "frozen"; }));
  check("and not once it is on", !rowCell(root, "Last seen sensor"));
  check("a frozen device shows its rhythm and wait rule", text(root).includes("Its Rhythm") && !!waitLine(root));
  ({ root } = await open({ __mode: "simple" }, (p) => { p.identity.node_status = "alive"; }));
  check("a live Z-Wave node's status row is hidden", !rowCell(root, "Z-Wave status"));
  ({ root } = await open({ __mode: "simple" }, (p) => { p.identity.node_status = "dead"; }));
  check("a dead one's shows", !!rowCell(root, "Z-Wave status"));
  ({ root } = await open({ __mode: "simple" }, (p) => {
    p.status.category = "reporting";
    p.readings = [{ kind: "signal", entity_id: "sensor.porch_linkquality", value: 120 }];
    p.signal.railed_days = [0, 0, 0];
  }));
  check("a signal that is not the trouble is hidden", !labelsOf(root).includes("[Signal]"), labelsOf(root));
  ({ root } = await open({ __mode: "simple" }, (p) => {
    p.status.category = "reporting";
    p.readings = [{ kind: "signal", entity_id: "sensor.porch_linkquality", value: 0 }];
    p.signal.railed_days = [0, 0, 3];
  }));
  check("the signal shows when it is the trouble", labelsOf(root).includes("[Signal]") && !!rowCell(root, "Signal sensor"), labelsOf(root));
  ({ root } = await open({ __mode: "simple" }, (p) => { p.identity.actions.excluded = { here: true, integration: false }; }));
  check("an exclusion already made still shows its way back", !!anyButton(root, "Cancel the exclusion"));

  // Label mutes are made in settings only (rule MUTE-09).
  console.log("No Mute by label, in Advanced");
  calls = [];
  ({ root, calls } = await open({ __mode: "advanced" }));
  check("the Muted row offers no Mute by label", !buttonIn(rowCell(root, "Muted"), "Mute by label") && !anyButton(root, "Mute by label"));

  // Simple asks for nothing more than it must (rule DASH-04). No
  // Rename, no Use the 14-Day Trimmed Maximum, and no
  // turn-on buttons; those sensors are turned on from the
  // Recommendations cards. The Mute buttons stay.
  console.log("Simple's device page asks for nothing extra (rule DASH-04)");
  ({ root } = await open({ __mode: "simple" }, (p) => { p.status.category = "reporting"; }));
  const nameMarks = (r) => [...rowCell(r, "Name").querySelectorAll("button")].map((b) => b.getAttribute("aria-label") || b.textContent);
  check("Simple: the Name row has no Rename mark", !nameMarks(root).length && rowCell(root, "Name").textContent === "Button Randy Night Table", nameMarks(root));
  check("Simple: a switched-off Last Seen says so, with no button", /switched off/.test(rowCell(root, "Last seen sensor").textContent)
    && !buttons(rowCell(root, "Last seen sensor")).length, buttons(rowCell(root, "Last seen sensor")));
  ({ root } = await open({ __mode: "simple" }, (p) => { p.status.category = "reporting"; p.identity.node_status = "off"; }));
  check("Simple: a switched-off Z-Wave status says so, with no button", /switched off/.test(rowCell(root, "Z-Wave status").textContent)
    && !buttons(rowCell(root, "Z-Wave status")).length, buttons(rowCell(root, "Z-Wave status")));
  ({ root } = await open({ __mode: "simple" }, (p) => { p.status.category = "reporting"; p.identity.actions.battery_off = true; }));
  check("Simple: a switched-off Battery sensor says so, with no button", /switched off/.test(rowCell(root, "Battery sensor").textContent)
    && !buttons(rowCell(root, "Battery sensor")).length, buttons(rowCell(root, "Battery sensor")));
  ({ root } = await open({ __mode: "simple" }, (p) => {
    p.status.category = "reporting"; p.identity.actions.signal_off = true; p.signal.railed_days = [0, 0, 3];
  }));
  check("Simple: a switched-off Signal sensor says so, with no button", !!rowCell(root, "Signal sensor")
    && /switched off/.test(rowCell(root, "Signal sensor").textContent) && !buttons(rowCell(root, "Signal sensor")).length,
    rowCell(root, "Signal sensor") && buttons(rowCell(root, "Signal sensor")));
  const frozenLognormal = (p) => {
    p.status.category = "frozen"; p.status.rule = "Log-Normal Percentile";
    p.rhythm.rules = { ...(p.rhythm.rules || {}), in_use: "lognormal" };
  };
  ({ root } = await open({ __mode: "simple" }, frozenLognormal));
  check("Simple: a frozen device's Wait rule offers no Use the 14-Day Trimmed Maximum",
    !!waitLine(root) && !anyButton(root, "Use the 14-Day Trimmed Maximum") && !text(root).includes("press Use the 14-Day"),
    waitLine(root) && waitLine(root).textContent);
  check("Simple: the Mute buttons stay", ["Mute freeze", "Mute everything"].every((w) => buttons(rowCell(root, "Muted")).includes(w)),
    buttons(rowCell(root, "Muted")));
  // Identity in Simple: the Device ID stays, the Model ID and the
  // radio addresses are Advanced's (rule DASH-04).
  const ids = (p) => Object.assign(p.identity, { model_id: "DS-1",
    addresses: [{ label: "Zigbee Address", value: "0x00158d0001" }, { label: "Z-Wave Node", value: "12" }] });
  ({ root } = await open({ __mode: "simple" }, ids));
  check("Simple: Device ID shown, no Model ID or address rows",
    !!rowCell(root, "Device ID") && !rowCell(root, "Model ID") && !rowCell(root, "Zigbee Address") && !rowCell(root, "Z-Wave Node"));
  check("Simple: no Battery reports in row", !rowCell(root, "Battery reports in") && !rowCell(root, "Battery steps"));
  check("Simple: no developer's note at the foot of the page", !text(root).includes("where a battery or signal question ends"));
  ({ root } = await open({ __mode: "advanced" }, ids));
  check("Advanced: Device ID, Model ID and the address rows",
    ["Device ID", "Model ID", "Zigbee Address", "Z-Wave Node"].every((l) => !!rowCell(root, l)));
  check("Advanced: no developer's note at the foot of the page", !text(root).includes("where a battery or signal question ends"));
  // Advanced keeps every one of them.
  ({ root } = await open({ __mode: "advanced" }, (p) => { p.status.category = "reporting"; p.identity.node_status = "off"; p.identity.actions.battery_off = true; }));
  check("Advanced keeps Rename and the turn-on buttons", nameMarks(root).includes("Rename")
    && buttons(rowCell(root, "Last seen sensor")).includes('Turn on its "Last seen"')
    && buttons(rowCell(root, "Z-Wave status")).includes("Turn it on") && buttons(rowCell(root, "Battery sensor")).includes("Turn it on"));
  ({ root } = await open({ __mode: "advanced" }, frozenLognormal));
  check("Advanced keeps Use the 14-Day Trimmed Maximum", !!anyButton(root, "Use the 14-Day Trimmed Maximum"));

  // Firmware in Advanced only (rule DEV-15).
  const withFirmware = (p) => { p.identity.hw_version = "2"; p.identity.firmware = { current: "9.8.7", history: [{ version: "9.8.7", since: "2025-10-20T22:40:00+00:00" }] }; };
  ({ root } = await open({ __mode: "simple" }, withFirmware));
  check("Simple: no Firmware row", !rowCell(root, "Firmware") && !text(root).includes("9.8.7"), labelsOf(root));
  ({ root } = await open({ __mode: "advanced" }, withFirmware));
  check("Advanced: the Firmware row", !!rowCell(root, "Firmware"), labelsOf(root));

  console.log("Simple's integration page");
  ({ root } = await open({ __mode: "simple", __path: "/integration/test", integration: () => JSON.parse(JSON.stringify(payloads.integration)) }));
  // Simple excludes whole integrations, on the Integrations tab and on
  // each integration's page (rule MUTE-03).
  // The Integrations tab's five buttons, in Simple too (rules MUTE-03, DASH-04).
  const five = ["Exclude", "Mute everything", "Mute freeze", "Mute battery", "Mute signal"];
  check("Exclude and the four mutes, in Simple too", five.every((w) => !!anyButton(root, w)), text(root).slice(0, 120));
  ({ root } = await open({ __mode: "advanced", __path: "/integration/test", integration: () => JSON.parse(JSON.stringify(payloads.integration)) }));
  check("and in Advanced", five.every((w) => !!anyButton(root, w)));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
