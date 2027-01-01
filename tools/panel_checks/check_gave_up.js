// File: tools/panel_checks/check_gave_up.js, Version: 0.33.17 (2027-01-01)
// Panel checks: the messages a Zigbee2MQTT's coordinator gave up on, and
// the device they go with (rule STACK-35).
// Run with: LC_ALL=en_US.UTF-8 node check_gave_up.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PREFIX = "/device-sentinel";

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) {
    passed += 1;
    console.log(`  ok    ${label}`);
  } else {
    failed += 1;
    console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
  }
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));

async function open(address, extra) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${address}`, virtualConsole,
  });
  const { window } = dom;
  window.customElements.define("ha-menu-button", class extends window.HTMLElement {});
  window.eval(fs.readFileSync(PANEL, "utf8"));
  const panel = window.document.createElement("device-sentinel-panel");
  const route = () => ({ prefix: PREFIX, path: window.location.pathname.slice(PREFIX.length) });
  // Home Assistant's router: a new route on every change of address.
  window.addEventListener("location-changed", () => {
    if (window.location.pathname.startsWith(PREFIX)) panel.route = route();
  });
  window.addEventListener("popstate", () => { panel.route = route(); });
  window.document.body.append(panel);
  panel.route = route();
  panel.hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      const reply = JSON.parse(JSON.stringify(payloads[kind]));
      return extra && extra[kind] ? extra[kind](reply) : reply;
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  await settle();
  return { window, panel, root: panel.shadowRoot };
}

const text = (root) => root.querySelector(".pane").textContent;
const DEVICE = payloads._ids.bravo;
payloads.network = { key: "z2m", name: "Zigbee2MQTT", kind: "z2m", status: { state: "ok", words: "Running", since: null }, watched: 2, with_problem: 0,
  counts: { frozen: 0, unavailable: 0, battery: 0, railed: 0 }, window_days: 30, hardware: [], outages: [], patterns: [], cards: [], notices: [], sensors: [],
  signal: { weak_week: 0, drops: 0, drop_devices: 0, railed: 0 }, pairing: null, wifi: null, devices: [], makeup: null, up: null, offenders: { repeat: [], drops: [] },
  wifi_changes: null, firmware: { updates: [], changed: [], mixed: [] } };
const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const at = (n, hour = 12) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };

const HEALTH = { since: at(8), log_level: null, radio: false, routes: false, days: [], hardest: [], hardest_days: 7, updates: [], spells: null, events: null };
const F = { a_day: [412, 96], latest: [[at(0, 9), 46], [at(0, 10), 6], [at(0, 11), 1004]], device: null, hours: 168, hours_needed: 60, enough: true };
const said = async (failed) => { const { root } = await open("/device-sentinel/network/z2m", { network: (reply) => ({ ...reply, health: { ...HEALTH, failed } }) }); return [text(root), root]; };
const STRAY = /undefined|NaN|null|\[object|Infinity/;

(async () => {
  let [words, root] = await said({ ...F, device: { device_id: DEVICE, name: "Gate Sensor", alike: 0.88, busy: 43, quiet: 6 } });
  check("how many, this week and the one before", words.includes("About 412 a day in the last 7 days, and about 96 a day in the 7 before."));
  check("the newest hours, each with its number", /The last hours: 46 at (09:00|9:00 AM), 6 at (10:00|10:00 AM), 1,004 at (11:00|11:00 AM)\./.test(words));
  check("the device they go with", words.includes("They go with one device: Gate Sensor. In the hours it sent the most, 43 an hour failed. In the hours it sent the least, 6."));
  check("it is a link to its page", [...root.querySelectorAll(".pane a, .pane button")].some((one) => one.textContent === "Gate Sensor"));
  check("and no proof", words.includes("This doesn't prove that it is the cause.") && !STRAY.test(words));
  [words] = await said({ ...F, device: { device_id: DEVICE, name: "Gate Sensor", alike: 0.88, busy: 43, quiet: 0 } });
  check("none in its quiet hours", words.includes("In the hours it sent the least, none."));
  [words] = await said({ ...F, a_day: [412, null], hours: 20, enough: true });
  check("how long it needs", words.includes("About 412 a day in the last 7 days. ") === false && words.includes("About 412 a day in the last 7 days.") && words.includes("needs 60 hours of both. It has 20."));
  [words] = await said(F);
  check("no one device", words.includes("They don't go with any one device."));
  [words] = await said({ ...F, a_day: [0, 12], enough: false });
  check("none this week", words.includes("None in the last 7 days, and about 12 a day in the 7 before.") && !words.includes("The last hours") && !words.includes("any one device"));
  [words] = await said({ ...F, a_day: [3, 0], enough: false });
  check("too few to say", words.includes("About 3 a day in the last 7 days, and none a day") === true && !words.includes("any one device"));
  [words] = await said(null);
  check("no section where it is not counted", !words.includes("Gave Up"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
