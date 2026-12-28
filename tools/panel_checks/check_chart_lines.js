// File: tools/panel_checks/check_chart_lines.js, Version: 0.33.2 (2026-12-28)
// Panel checks: each line on a device's charts says what it is beside the
// pointer, at a mouse's reach and a finger's (rule DASH-24).
// Run with: LC_ALL=en_US.UTF-8 node check_chart_lines.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");
const { tipOn, tipAt } = require("./pointing");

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

const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const at = (n, hour = 12) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };

const DAYS = 40;
const flat = (v) => Array.from({ length: DAYS }, () => v);
const OUTAGE = { start: at(20, 3), minutes: 30, what: "Bridge: Zigbee2MQTT", worst: 75, devices: 78, maintenance: false };
const page = (over = {}) => ({
  status: (st) => ({ ...st, dashboard: "advanced" }),
  device: (p) => ({ ...p, series_end: dayAgo(1), outages: [OUTAGE], updates: [],
    battery: { daily: Array.from({ length: DAYS }, (_, i) => 90 - 2 * i), now: 12, threshold: 20, readable: true, weeks: [], reading: "", fit: null,
      sentence: "", falling: false, left: null, left_soon: false, projection: null, days_setting: 90 },
    signal: { ...p.signal, scale: "lqi", p5: flat(60).map((v, i) => (i < 5 ? 40 : v)), p50: flat(100), railed_days: flat(0), judged: flat({ normal: 80, line: 50, bad: false, low: 60 }), now: 100 },
    rhythm: { ...p.rhythm, daily: flat(3600), windows: flat(7200), trimmed: flat(7200), lognormal: flat(9000), rule: flat("14-Day Trimmed Maximum"), deciding: flat(null), aside: flat([]), scale: 10800 },
    response: null, ...over }),
});
const chart = (root, title) => [...root.querySelectorAll(".chart")].find((c) => c.querySelector(".statusline strong") && c.querySelector(".statusline strong").textContent === title);
const STRAY = /undefined|NaN|null|\[object|Infinity|Invalid/;

(async () => {
  const { root, window } = await open(`${PREFIX}/device/${DEVICE}`, page());
  [...root.querySelectorAll("button")].find((b) => b.textContent.startsWith("All")).click(); await settle();
  const battery = chart(root, "Battery").querySelector("svg");
  const signal = chart(root, "Signal").querySelector("svg");
  const rhythm = chart(root, "Rhythm").querySelector("svg");

  console.log("What each line says");
  const low = battery.querySelector("line.thresholdline");
  const said = tipAt(battery, 600, Number(low.getAttribute("y1")) + 3);
  check("the low battery threshold", said[0] === "Low battery threshold, 20%. Device Sentinel reports this battery as low when it drops to this line.", said);
  const band = signal.querySelector("rect.outageband");
  const out = tipAt(signal, Number(band.getAttribute("x")) + 1, 25);
  check("an outage", out[0].includes("Bridge: Zigbee2MQTT was down for 30m. 75 of 78 devices went down. This device reports through it."), out);
  const every = (svg) => {
    const found = new Set();
    for (let y = 18; y <= 192; y += 2) for (const words of tipAt(svg, 560, y)) found.add(words.replace(/[\d.,:]+/g, "#"));
    return [...found];
  };
  const inSignal = every(signal);
  check("the signal chart's four lines", ["Daily median", "Low end", "Normal low", "Bad-day threshold"].every((name) => inSignal.some((words) => words.startsWith(name))), inSignal);
  const inRhythm = every(rhythm);
  check("the rhythm chart's three", ["Longest gap", "Trimmed Maximum wait", "Log-Normal Percentile wait"].every((name) => inRhythm.some((words) => words.startsWith(name))), inRhythm);

  console.log("Pointing anywhere");
  let stray = null;
  let most = 0;
  for (const svg of [battery, signal, rhythm]) {
    for (let x = 30; x <= 1100; x += 9) for (let y = 6; y <= 214; y += 8) {
      const words = tipAt(svg, x, y);
      most = Math.max(most, words.length);
      if (words.some((one) => STRAY.test(one))) stray = words;
    }
  }
  check("no box says anything stray", stray === null, stray);
  check("never more than four at once", most <= 4, most);

  console.log("A mouse, a finger, and leaving");
  const x = Number(band.getAttribute("x")) + Number(band.getAttribute("width")) / 2;
  check("ten pixels off is too far for a mouse", tipAt(signal, x + 11, 25).length === 0, tipAt(signal, x + 11, 25));
  window.matchMedia = () => ({ matches: true, addEventListener() {}, addListener() {} });
  check("and near enough for a finger", tipAt(signal, x + 11, 25, "click").length === 1);
  signal.closest(".charthost").dispatchEvent(new window.Event("mouseleave"));
  check("leaving closes the box", signal.closest(".charthost").querySelector(".linetip").hidden && !signal.querySelector(".lit"));
  check("the day's values are told as before", (() => {
    signal.querySelectorAll("rect[fill=transparent]")[5].dispatchEvent(new window.Event("mouseenter"));
    return root.querySelector(".readout").textContent.includes("signal median 100");
  })(), root.querySelector(".readout").textContent);

  console.log("A device judged by its connection has no wait to show");
  const voice = await open(`${PREFIX}/device/${DEVICE}`, page({ status: { ...payloads.device.status, connection: "connected", window: null } }));
  const card = chart(voice.root, "Rhythm");
  check("its gaps are shown and not judged", card.textContent.includes("This device is never called frozen, so its gaps are shown and not judged.")
    && !card.textContent.includes("longer than its window") && !card.textContent.includes("too few days"), card.textContent);
  check("and no wait is drawn or told", !every(card.querySelector("svg")).some((words) => /wait/.test(words)));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
