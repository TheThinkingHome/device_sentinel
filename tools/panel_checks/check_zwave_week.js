// File: tools/panel_checks/check_zwave_week.js, Version: 0.33.17 (2027-01-01)
// Panel checks: a Z-Wave network's devices this week, its week beside the
// last, and the radio noise by day (rule STACK-34).
// Run with: LC_ALL=en_US.UTF-8 node check_zwave_week.js [path/to/panel.js]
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
payloads.network = { key: "zwave_js", name: "Z-Wave", kind: "zwave_js", status: { state: "ok", words: "Running", since: null }, watched: 2, with_problem: 0,
  counts: { frozen: 0, unavailable: 0, battery: 0, railed: 0 }, window_days: 30, hardware: [], outages: [], patterns: [], cards: [], notices: [], sensors: [],
  signal: { weak_week: 0, drops: 0, drop_devices: 0, railed: 0 }, pairing: null, wifi: null, devices: [], makeup: null, up: null, offenders: { repeat: [], drops: [] },
  wifi_changes: null, firmware: { updates: [], changed: [], mixed: [] } };
const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const at = (n, hour = 12) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };

const row = (name, more) => ({ device_id: DEVICE, name, dead: 0, missed: 0, no_reply: 0, dropped: 0, unread: 0, sent: 10, received: 10, slowest_ms: 40, now: false, ...more });
const DEVICES = [row("Plug", { dead: 2, missed: 3, slowest_ms: 2400 }), row("Gone", { now: true }), row("Lock", { missed: null, no_reply: 1, dropped: 2, unread: 4, slowest_ms: null }), row("Quiet"), row("Quieter")];
const WEEKS = { received: [1817, 1500], sent: [559, 560], no_reply: [1, 0], unread: [0, 0], dropped: [0, null], dead: [0, null], routes: [0, 2], controller: [0, null] };
const NOISE = { first: dayAgo(6), channels: [{ channel: 1, days: [[-84.7, -83], [-84.6, -81], null, [-84, -80], [-83.9, -80], [-84, -79], [-70.2, -60]] }, { channel: 2, days: [[-87, -85], [-86.9, -84], null, [-87, -84], [-87, -84], [-87, -84], null] }] };
const Z = { since: at(8), latest: [], devices: DEVICES, weeks: WEEKS, noise: NOISE };
const page = async (more) => (await open("/device-sentinel/network/zwave_js", { network: (reply) => ({ ...reply, zwave: { ...Z, ...more } }) })).root;
const cells = (root, kind) => [...root.querySelectorAll(`table.${kind} tbody tr`)].map((one) => [...one.cells].map((cell) => cell.textContent).join("|"));
const STRAY = /undefined|NaN|null|\[object|Infinity/;

(async () => {
  console.log("Its devices");
  let root = await page({});
  check("those with trouble, in order", cells(root, "zwaveweek").join("; ") === "Plug|2|3|0|0|2.4 s; Gone dead now|0|0|0|0|40 ms; Lock|0|Not timed|3|4|\u2013", cells(root, "zwaveweek"));
  check("it says what Z-Wave leaves out", text(root).includes("Z-Wave doesn't count a command as lost when the device wasn't there"));
  const button = [...root.querySelectorAll("button.chip")].find((one) => one.textContent === "Show All 5");
  button.click(); await settle();
  check("all of them on a press", cells(root, "zwaveweek").length === 5 && [...root.querySelectorAll("button.chip")].some((one) => one.textContent === "Show Only Those With Trouble"));
  check("no stray words", !STRAY.test(text(root)));
  root = await page({ devices: [row("Quiet"), row("Quieter")] });
  check("a week without trouble says so", text(root).includes("No trouble with any of your 2 devices.") && !root.querySelector("table.zwaveweek"));

  console.log("Its weeks");
  root = await page({});
  const rows = cells(root, "zwaveweeks");
  check("the counts that are not 0, and always the dead", rows.length === 5 && rows[0].startsWith("Times a device went dead") && rows[0].endsWith("|0|Not counted yet") && rows[1].endsWith("|0|2") && rows[3].endsWith("|1,817|1,500"), rows);
  root = await page({ weeks: { received: [1800, null], dead: [1, null] } });
  check("one week only", cells(root, "zwaveweeks").length === 2 && text(root).includes("The week before is added once") && root.querySelectorAll("table.zwaveweeks th").length === 2);
  root = await page({ weeks: null, devices: null, noise: null });
  check("and none", !root.querySelector("table.zwaveweeks, table.zwaveweek, .noisebyday") && !STRAY.test(text(root)));

  console.log("The noise");
  root = await page({});
  const chart = root.querySelector(".noisebyday svg");
  check("a line for each channel, broken where nothing was measured", chart.querySelectorAll(".noiseline").length === 4);
  check("the newest day is told at first", root.querySelector(".noiseday").textContent.endsWith(": channel 1 -70 dBm (loudest -60)."), root.querySelector(".noiseday").textContent);
  const columns = [...chart.querySelectorAll(".daycolumn")];
  const point = (i) => columns[i].dispatchEvent(new (root.host.ownerDocument.defaultView.Event)("mouseenter"));
  point(0);
  check("a day with both", columns.length === 7 && root.querySelector(".noiseday").textContent.endsWith("channel 1 -85 dBm (loudest -83), channel 2 -87 dBm (loudest -85)."));
  point(2);
  check("a day without", root.querySelector(".noiseday").textContent.endsWith(": not measured."));
  check("no stray numbers", !STRAY.test(chart.outerHTML));
  check("lines apart are both whole", ![...chart.querySelectorAll(".noiseline")].some((one) => one.hasAttribute("stroke-dasharray")));
  const level = (v) => Array.from({ length: 4 }, () => [v, v + 2]);
  root = await page({ noise: { first: dayAgo(3), channels: [{ channel: 0, days: level(-104) }, { channel: 1, days: level(-101) }, { channel: 2, days: level(-100.9) }] } });
  check("a line over another is dashed, so both show", [...root.querySelectorAll(".noiseline")].map((one) => (one.getAttribute("stroke-dasharray") ? "dashed" : "whole")).join("|") === "whole|whole|dashed");
  root = await page({ noise: { first: dayAgo(0), channels: [{ channel: 1, days: [[-84, -80]] }] } });
  check("one day is no chart yet", !root.querySelector(".noisebyday"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
