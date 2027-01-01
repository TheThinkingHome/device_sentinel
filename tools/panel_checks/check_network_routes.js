// File: tools/panel_checks/check_network_routes.js, Version: 0.33.14 (2026-12-31)
// Panel checks: the route from each device to its coordinator: the
// button that reads Zigbee2MQTT's map, routers that changed, the weakest
// routes, the routers (rule STACK-27), and Its Way Home (rule DEV-21).
// Run with: LC_ALL=en_US.UTF-8 node check_network_routes.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");
const { tipOn } = require("./pointing");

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

const hop = (name, strength, word, more = {}) => ({ device_id: more.home ? null : `id-${name}`, name, strength, word, home: false, ...more });
const HOME = (strength, word) => hop("the coordinator", strength, word, { home: true });
const ROUTES = { unit: "link quality", ask: true, asking: null, again: null, failed: null, read: at(0, 1), unanswered: 1,
  placed: 5, devices: 6, direct: 2,
  routers: [{ device_id: "id-Plug Hall", name: "Plug Hall", devices: 3, path: [HOME(120, "medium")] }],
  weakest: [{ device_id: DEVICE, name: "Leak Sensor", weak_hop: 0, path: [hop("Plug Hall", 31, "weak"), HOME(220, "strong")] }],
  changes: [{ device_id: DEVICE, name: "Leak Sensor", at: at(1), after: at(3), day: dayAgo(1), from: { device_id: "id-Plug Hall", name: "Plug Hall" }, to: { device_id: null, name: "the coordinator" } }] };
const SIMPLE = { status: (st) => ({ ...st, dashboard: "simple" }) };
const routed = (more = {}, answer) => ({ ...SIMPLE, network: (page) => ({ ...page, key: "z2m", name: "Zigbee2MQTT", health: null, routes: more === null ? null : { ...ROUTES, ...more } }), ...(answer || {}) });
const network = (more, answer) => open(`${PREFIX}/network/z2m`, routed(more, answer));
const button = (root) => root.querySelector(".mapbutton");
payloads.network_map = ROUTES;

(async () => {
  {
    const { root } = await network(null);
    check("nothing shows where Measure Network Health is off", !button(root) && !text(root).includes("Weakest Routes"));
  }
  {
    const { root } = await network();
    const words = text(root);
    check("the button, and what it costs", button(root).textContent === "Read the Network Map" && !button(root).disabled && words.includes("keeps your network busy for a few minutes"));
    check("nothing refused shows before a press", root.querySelector(".actrow .refused").hidden);
    check("when it was read, and the router that did not answer", /The map was read .*\. 1 router did not answer, so the devices that connect through it keep their last known route\./.test(words));
    check("how many routes are known", words.includes("knows the route of 5 of its 6 devices. 2 connect straight to the coordinator, and 3 through 1 router."));
    check("the router that changed, from and to", /Leak Sensor.*Plug Hall.*the coordinator/.test(root.querySelector("table.changes tbody").textContent));
    const weak = root.querySelector("table.weakest tbody tr");
    check("the weakest hop, and the whole route", weak.cells[1].textContent === "weak, 31 between it and Plug Hall" && weak.cells[2].textContent === "weak, 31 \u2192 Plug Hall \u2192 strong, 220 \u2192 the coordinator", [...weak.cells].map((c) => c.textContent));
    check("each router on the way opens its page", weak.cells[2].querySelector("a[href*='/device/']") !== null);
    check("each cell names its column, for a phone", weak.cells[1].dataset.head === "Weakest hop: " && weak.cells[2].dataset.head === "Route: " && !weak.cells[0].dataset.head);
    check("the routers only in Advanced", !root.querySelector("table.routers"));
    check("no stray words", !/undefined|NaN|null/.test(words));
  }
  {
    const { root } = await network({}, { status: (st) => ({ ...st, dashboard: "advanced" }) });
    const row = root.querySelector("table.routers tbody tr");
    check("in Advanced, each router with its devices and its own route", row && [...row.cells].map((c) => c.textContent).join("|") === "Plug Hall|3|medium, 120 \u2192 the coordinator", row && [...row.cells].map((c) => c.textContent));
  }
  {
    let asked = 0;
    const { root } = await network({ read: null, placed: 0, changes: [], weakest: [], routers: [] }, { network_map: (reply) => { asked += 1; return { ...reply, asking: new Date().toISOString(), read: null, placed: 0 }; } });
    check("before the first map, only the button", button(root) && !text(root).includes("The map was read") && !text(root).includes("knows the route of"));
    check("nothing is asked until it is pressed", asked === 0);
    button(root).click();
    await settle();
    check("a press asks once", asked === 1, asked);
    check("and the page says it is reading", button(root).textContent === "Reading the Network Map" && button(root).disabled && text(root).includes("shows here by itself"));
  }
  {
    const { root } = await network({}, { network_map: () => { throw new Error("Zigbee2MQTT is not connected."); } });
    button(root).click();
    await settle();
    const said = root.querySelector(".actrow .refused");
    check("a refusal is told beside the button, which can be pressed again", !said.hidden && said.textContent === "Zigbee2MQTT is not connected." && !button(root).disabled);
  }
  {
    const { root } = await network({ again: new Date(Date.now() + 600000).toISOString() });
    check("just read: the button waits, and says until when", button(root).disabled && /You can read it again at/.test(text(root)));
  }
  {
    const { root } = await network({ again: new Date(Date.now() - 1000).toISOString() });
    check("the wait over, it can be pressed", !button(root).disabled);
  }
  {
    const { root } = await network({ failed: "Zigbee2MQTT did not send its map within an hour." });
    check("a map that never came says so, with the last routes kept", text(root).includes("did not send its map within an hour") && root.querySelector("table.weakest"));
  }
  {
    const { root } = await network({ ask: false, unanswered: 0, unit: "dBm", weakest: [{ device_id: DEVICE, name: "Lock", weak_hop: 0, path: [HOME(-91, "weak")] }] });
    check("a network that needs no map has no button", !button(root) && text(root).includes("Last read"));
    check("Z-Wave strengths in dBm, with their own words", text(root).includes("Below -83 dBm is weak") && root.querySelector("table.weakest").textContent.includes("weak, -91 dBm"));
  }

  // A device's page.
  const FACTS = { type: null, now: [], drops: 0, stopped: 0, rejoined: 0 };
  const ROUTE = { network: "z2m", network_name: "Zigbee2MQTT", unit: "link quality", ask: true, map_read: at(0, 1), at: at(0, 1),
    days: 7, self: { name: "Leak Sensor", ...FACTS, type: "Leak Sensor" },
    path: [hop("Plug Hall", 31, "weak", { ...FACTS, type: "Plug" }), HOME(220, "strong")], changes: [], through: [] };
  const flat = (v) => Array.from({ length: 10 }, () => v);
  const device = (route, mode = "simple") => open(`${PREFIX}/device/${DEVICE}`, { status: (st) => ({ ...st, dashboard: mode }), device: (page) => ({ ...page, series_end: dayAgo(1), route: route === null ? null : { ...ROUTE, ...route },
    signal: { ...page.signal, scale: "lqi", p5: flat(80), p50: flat(100), railed_days: flat(0), judged: [], now: 100 },
    rhythm: { ...page.rhythm, daily: flat(3600), windows: flat(7200), trimmed: flat(7200), lognormal: [], rule: [], deciding: [], aside: [] } }) });
  {
    const { root } = await device(null);
    check("no Its Way Home where nothing is known of the network", !text(root).includes("Its Way Home"));
  }
  {
    const { root } = await device({});
    check("no line on its charts where its router never changed", !root.querySelector("line.moveline") && !text(root).includes("its router changed"));
    check("Its Way Home, the device first", text(root).includes("Its Way Home") && [...root.querySelectorAll("ol.way > li")].map((li) => li.textContent).join("|")
      === "Leak SensorLeak SensorNo drop-outs|Weak, 31|PlugPlug HallNo drop-outs|Strong, 220|Zigbee CoordinatorZigbee2MQTT", [...root.querySelectorAll("ol.way > li")].map((li) => li.textContent));
    check("in Simple as well as Advanced", text(root).includes("Its Way Home"));
    const advanced = await device({}, "advanced");
    const hop = (one) => (one.root.querySelector(".lasthop") || { textContent: "" }).textContent;
    check("whose signal its link quality is, through a router", hop(advanced).endsWith("it is the signal of Plug Hall and not its own."), hop(advanced));
    check("straight to the coordinator, its own", hop(await device({ path: [HOME(220, "strong")] }, "advanced")).endsWith("so this is its own signal."));
    check("where its way is not known, both", hop(await device(null, "advanced")).endsWith("that is the router's signal and not its own."));
    check("and a link to the page that reads a new map", root.querySelector("a[href*='/network/z2m']") !== null);
  }
  {
    const { root } = await device({ changes: [{ at: at(4), after: at(6), day: dayAgo(4), from: { device_id: "id-A", name: "Plug A" }, to: { device_id: null, name: "the coordinator" } }],
      through: [{ device_id: "id-B", name: "Door", strength: 88, word: "weak" }] }, "advanced");
    check("its router's change", /changed once/.test(text(root)) && /from Plug A to the coordinator/.test(text(root)));
    check("and the device that connects through it", /1 device connects through it: Door \(weak, 88\)/.test(text(root)), text(root).slice(text(root).indexOf("Its Way Home"), text(root).indexOf("Its Way Home") + 400));
    const lines = [...root.querySelectorAll("line.moveline")];
    check("the change is a line on its signal and its rhythm", lines.length === 2 && text(root).includes("its router changed"), lines.length);
    check("on the day it was seen", lines.every((l) => Number(l.getAttribute("x1")) > 44 && Number(l.getAttribute("x1")) < 1090));
    check("pointed at, it says which router and when", tipOn(lines[0], 40)[0].startsWith("Its router changed from Plug A to the coordinator."), tipOn(lines[0], 40));
  }
  {
    const { root } = await device({ map_read: null, at: null, path: [] });
    check("before the first map, where to read it", text(root).includes("Its Way Home") && !/undefined|NaN/.test(text(root)), text(root).slice(text(root).indexOf("Its Way Home"), text(root).indexOf("Its Way Home") + 300));
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
