// File: tools/panel_checks/check_network_events.js, Version: 0.33.10 (2026-12-30)
// Panel checks: what Zigbee2MQTT saw happen on a network, on its page
// (rule STACK-31), and what it counted of one device (rule DEV-24).
// Run with: LC_ALL=en_US.UTF-8 node check_network_events.js [path/to/panel.js]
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

const HALL = { device_id: DEVICE, name: "Hall Light" };
const range = (n, make) => Array.from({ length: n }, (_, i) => make(i));
const WEEK = { failed: 28, rejoined: 14, offline: 2, coordinator: 1, counted: 168, rejoin_hours: 168, enough: true };
const E = (more = {}) => ({
  squares: range(3, (i) => ({ day: dayAgo(2 - i), cells: range(24, (h) => (i === 2 && h > 12 ? null : i === 1 && h === 8 ? [2, 1, 1, 1] : i === 1 && h === 9 ? [0, 2, 0, 0] : i === 1 && h === 10 ? [0, 0, 40, 0] : [0, 0, 0, 0])) })),
  days: range(3, (i) => ({ day: dayAgo(2 - i), wrong: [0, 0, 0, 0] })), coordinator: "ZStack3x0", availability: true,
  weeks: [WEEK, { ...WEEK, failed: 70, rejoined: 0, offline: 0, coordinator: 0 }],
  rejoins: [{ ...HALL, times: 14, a_day: 2, before: 0.4, change: null }],
  offline: [{ ...HALL, name: "Plug", times: 2, before: 1, last: at(1) }],
  talkers: [{ ...HALL, a_day: 1200, share: 0.4 }, { ...HALL, name: "Door", a_day: 3, share: 0.004 }],
  latest: [{ at: at(0, 3), what: "commands_failed", ...HALL, why: "not acknowledged" }, { at: at(0, 3), what: "commands_failed", ...HALL, why: "not acknowledged" },
    { at: at(1, 5), what: "coordinator_lost", device_id: null, name: "the coordinator", why: "was lost" },
    { at: at(1, 4), what: "commands_refused", device_id: null, name: "not a device", why: "no such device" },
    { at: at(1, 3), what: "something_new", ...HALL, why: "did a new thing" }, ...range(9, (i) => ({ at: at(2, i), what: "went_offline", ...HALL, name: `Plug ${i}`, why: "went offline" }))],
  events: 14, reasons: [{ why: "not acknowledged", times: 30, devices: 4, last: at(0, 3) }, { why: "not collected", times: 1, devices: 1, last: at(1) }, { why: "from elsewhere", times: 1, devices: 1, last: at(1) }],
  roles: [{ role: "routers", devices: 4, failed: 2, rejoined: 0, a_day: 900 }, { role: "others", devices: 10, failed: 26, rejoined: 14, a_day: 2100 }],
  figures: { enough: true, rows: { messages: [3000, null], memory: [162, 150], lost: [1, 0], full: [0, 0], refused: [40, null] } }, ...more });
const HEALTH = (events, more = {}) => ({ since: iso(3), log_level: null, radio: false, routes: false, days: [], hardest: [], hardest_days: 7, updates: [], spells: null, events, ...more });
function iso(n) { const d = new Date(); d.setDate(d.getDate() - n); return d.toISOString(); }
const page = async (health) => open("/device-sentinel/network/z2m", { network: (reply) => ({ ...reply, health }) });
const heads = (root) => [...root.querySelectorAll(".pane h3.section, .pane .statusline strong, .pane summary")].map((n) => n.textContent).filter((words) => words !== "Its Devices");
const cells = (root, kind) => [...root.querySelectorAll(`table.${kind} tbody tr`)].map((row) => [...row.cells].map((cell) => cell.textContent).join("|"));

(async () => {
  let { root, window } = await page(HEALTH(E()));
  check("the squares are first, and the old card's words are gone", heads(root).slice(0, 9).join("; ") === ["Network Health", "This Week and Last Week", "Devices That Rejoined", "Routers That Went Offline",
    "Why Commands Failed", "Routers and Other Devices", "Busiest Devices", "Latest Events", "Zigbee2MQTT and Its Coordinator"].join("; "), heads(root));
  check("a title that says the week", root.querySelector(".spelltitle").textContent === "28 failed commands, 14 rejoins, 2 routers that went offline and 1 fault of the coordinator in the last 7 days", root.querySelector(".spelltitle").textContent);
  const squares = [...root.querySelectorAll(".squares .square")];
  check("an hour each, three days of them", squares.length === 72, squares.length);
  const eight = squares[24 + 8];
  check("an hour's square says what went wrong", eight.title.endsWith("2 failed commands, 1 rejoin, 1 router that went offline and 1 fault of the coordinator."), eight.title);
  check("a quiet hour, and one not counted", squares[0].title.endsWith("nothing went wrong.") && squares[71].title.endsWith("nothing was counted.") && squares[71].classList.contains("none"), [squares[0].title, squares[71].title]);
  check("the more, the stronger", new Set([squares[0], squares[24 + 9], eight, squares[24 + 10]].map((s) => s.style.background || s.getAttribute("style"))).size === 4);
  eight.dispatchEvent(new window.Event("click"));
  check("pressed, it says so under them", root.querySelector(".squaretold").textContent === eight.title);
  check("the weeks", cells(root, "weeks").join("; ") === "Failed commands a day|4|10; Rejoins a day|2|0; Times a router went offline|2|0; Faults of the coordinator|1|0", cells(root, "weeks"));
  check("the routers", cells(root, "offline")[0].startsWith("Plug|2|1|"), cells(root, "offline"));
  check("why commands failed, one not known too", cells(root, "reasons")[0].startsWith("Not acknowledged") && cells(root, "reasons")[0].includes("|30|4|") && cells(root, "reasons")[1].includes("sleeping device") && cells(root, "reasons")[2].includes("another reason"), cells(root, "reasons"));
  check("routers beside other devices", cells(root, "roles").join("; ") === "Routers|4|900|2|0; Other devices|10|2,100|26|14", cells(root, "roles"));
  check("the busiest devices", cells(root, "talkers").join("; ") === "Hall Light|1,200|40%; Door|3|under 1%", cells(root, "talkers"));
  const latest = cells(root, "latest").map((row) => row.split("|").slice(1).join("|"));
  check("ten events, the same thing twice told once", latest.length === 10 && latest[0] === "Hall Light|A command failed: not acknowledged, 2 times" && latest[1] === "The coordinator|Was lost, and Zigbee2MQTT stopped"
    && latest[2] === "Not a device|Zigbee2MQTT did not send a command: no such device" && latest[3] === "Hall Light|did a new thing", latest);
  const more = [...root.querySelectorAll("button.chip")].find((b) => b.textContent === "Show All 13");
  check("and the rest when asked for", Boolean(more));
  more.dispatchEvent(new window.Event("click"));
  await settle();
  check("all of them", cells(root, "latest").length === 13, cells(root, "latest").length);
  const own = cells(root, "ownfigures");
  check("only the figures with something in them, and what was not counted yet", own.length === 4 && own[0].endsWith("|3,000|Not counted yet") && own.some((row) => row.endsWith("|162 MB|150 MB")) && own.some((row) => row.endsWith("|40|Not counted yet")), own);

  ({ root } = await page(HEALTH(E({ availability: false, offline: [], squares: E().squares, weeks: [{ ...WEEK, failed: 0, rejoined: null, offline: null, coordinator: null, rejoin_hours: 0 }, { ...WEEK, enough: false }] }))));
  check("with Availability off it says why no router is told", root.querySelector(".pane").textContent.includes("only while its Availability is on"));
  check("a week with nothing wrong", root.querySelector(".spelltitle").textContent === "Nothing went wrong in the last 7 days", root.querySelector(".spelltitle").textContent);
  check("and one that rejoins were not counted in", cells(root, "weeks")[1] === "Rejoins a day|Not counted yet", cells(root, "weeks"));

  ({ root } = await page(HEALTH(E({ squares: null }))));
  check("a Silicon Labs coordinator that has said nothing yet keeps its card", heads(root)[0] === "Network Health" && !root.querySelector(".squares") && text(root).includes("Nothing is counted yet"), heads(root));
  ({ root } = await page(HEALTH(null)));
  check("nothing counted at all", heads(root)[0] === "Network Health" && !root.querySelector("table.latest"), heads(root));
  ({ root } = await page(HEALTH(E({ rejoins: [], offline: [], talkers: [], latest: [], reasons: [], roles: [], figures: { enough: false, rows: {} } }))));
  check("no heading over nothing", heads(root).slice(0, 2).join("; ") === "Network Health; This Week and Last Week" && !heads(root).includes("Latest Events") && !heads(root).includes("Busiest Devices"), heads(root));
  const long = E({ days: range(40, (i) => ({ day: dayAgo(39 - i), wrong: i === 3 ? null : i === 5 ? [12, 0, 0, 0] : [0, 0, 0, 0] })) });
  ({ root } = await page(HEALTH(long)));
  const daily = [...root.querySelectorAll(".squares.daily .square")];
  check("beyond fifteen days a day each", daily.length === 40 && daily[3].classList.contains("none") && daily[5].title.endsWith("12 failed commands."), daily.length);

  const device = async (n) => (await open(`/device-sentinel/device/${DEVICE}`, { device: (reply) => ({ ...reply, on_network: n }) })).root;
  let one = await device({ network_name: "Zigbee2MQTT", days: [7, 7], a_day: [389, null], enough: true, rows: { rejoined: [86, null], reads: [18, 59] } });
  check("a device's own figures", cells(one, "onnetwork").join("; ") === "Messages from it a day|389|Not counted yet; Times it rejoined|86|Not counted yet; Other messages it did not answer|18|59", cells(one, "onnetwork"));
  one = await device({ network_name: "Zigbee2MQTT", days: [2, 1], a_day: [0, null], enough: false, rows: { failed: [3, 0] } });
  check("one week only", cells(one, "onnetwork").join() === "Commands that failed|3", cells(one, "onnetwork"));
  one = await device(null);
  check("and none", !one.querySelector("table.onnetwork"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
