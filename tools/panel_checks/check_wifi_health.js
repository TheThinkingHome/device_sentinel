// File: tools/panel_checks/check_wifi_health.js, Version: 0.33.18 (2027-01-01)
// Panel checks: Network Health on the Wi-Fi page (rule STACK-36).
// Run with: LC_ALL=en_US.UTF-8 node check_wifi_health.js [path/to/panel.js]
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
payloads.network = { key: "wifi", name: "Wi-Fi", kind: "wifi", status: { state: "ok", words: "Running", since: null }, watched: 2, with_problem: 0,
  counts: { frozen: 0, unavailable: 0, battery: 0, railed: 0 }, window_days: 30, hardware: [], outages: [], patterns: [], cards: [], notices: [], sensors: [],
  signal: { weak_week: 0, drops: 0, drop_devices: 0, railed: 0 }, pairing: null, wifi: null, devices: [], makeup: null, up: null, offenders: { repeat: [], drops: [] },
  wifi_changes: null, firmware: { updates: [], changed: [], mixed: [] } };
const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const at = (n, hour = 0) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };

const LAMP = { device_id: DEVICE, name: "Lamp" };
const PLUG = { device_id: DEVICE, name: "Plug" };
const WEEK = { drops: 6, dropped: 5, away: 7200, outages: 1, moves: null, moves_least: false, signal: -61.4, enough: true };
const now = new Date().getHours();
const squares = Array.from({ length: 7 }, (_, i) => ({ day: dayAgo(6 - i), cells: Array.from({ length: 24 }, (_, h) => (i === 6 && h > now ? null : 0)) }));
squares[2].cells[7] = 12;
squares[2].cells[8] = 1;
squares[3].cells[4] = null;
const key = (n, hour) => `${dayAgo(n)} ${String(hour).padStart(2, "0")}`;
const WIFI = { since: at(40), devices: 22, squares, names: { [key(4, 7)]: { names: ["Lamp", "Plug"], more: 10 }, [key(4, 8)]: { names: ["Lamp"], more: 0 } }, down: [key(1, 2)],
  days: Array.from({ length: 41 }, (_, i) => ({ day: dayAgo(40 - i), devices: i === 36 ? 12 : 0 })), recent: [], away: 0,
  lost: [{ at: at(4, 7), devices: [LAMP, PLUG], more: 10, count: 12, point: "Kitchen", on_point: 11, shortest: 600, longest: 3600, now: 0 },
    { at: at(5, 7), devices: [LAMP, PLUG, LAMP], more: 0, count: 3, point: null, on_point: 0, shortest: 600, longest: 610, now: 3 }],
  drops: { rows: [{ ...LAMP, times: 3, before: 1, away: 600, longest: 300, last: at(0), now: false, signal: [-80, -60] }, { ...PLUG, times: 1, before: 0, away: 60, longest: 60, last: at(1), now: true, signal: null }], more: 2 },
  weeks: [WEEK, { ...WEEK, drops: 2, dropped: 1, away: 0, outages: 0, signal: null }],
  signals: [{ ...LAMP, now: -72.4, before: -60 }, { ...PLUG, now: -60, before: -71 }, { ...PLUG, now: -50, before: null }, { ...PLUG, now: -50, before: -51 }], points: null };
const POINTS = { points: [{ name: "Kitchen", devices: 12, left: 30 }, { name: "Garage", devices: 1, left: 0 }], emptied: [{ at: at(1), point: "Kitchen", devices: 9, of: 10 }],
  movers: [{ ...LAMP, times: 199, least: true, before: null, before_least: true, between: ["Garage", "Kitchen"], last: at(0) }, { ...PLUG, times: 4, least: false, before: 3, before_least: true, between: null, last: at(1) }], more: 1, unnamed: 3 };
const page = async (more) => (await open("/device-sentinel/network/wifi", { network: (reply) => ({ ...reply, ...more }) })).root;
const cells = (root, kind) => [...root.querySelectorAll(`table.${kind} tbody tr`)].map((row) => [...row.cells].map((cell) => cell.textContent).join("|"));
const heads = (root, kind) => [...root.querySelectorAll(`table.${kind} th`)].map((one) => one.textContent).join();
const sections = (root) => [...root.querySelectorAll(".pane h3.section, .pane .statusline strong")].map((one) => one.textContent);
const STRAY = /undefined|NaN|null|\[object|Infinity/;
const title = (root) => root.querySelector(".wifihealth .spelltitle").textContent;

(async () => {
  console.log("Who dropped off");
  let root = await page({ wifi_health: WIFI });
  check("the sections, in order", sections(root).join("; ").startsWith("Its Devices; Network Health; Dropped Off Together; Devices That Dropped Off; This Week and Last Week; Weakest Signals; "), sections(root));
  check("the week in a sentence", title(root) === "5 devices dropped off 6 times in the last 7 days", title(root));
  const grids = root.querySelectorAll(".wifihealth .squares");
  const hours = [...grids[0].querySelectorAll(".square")];
  check("the hours, then the days", grids.length === 2 && !grids[0].classList.contains("daily") && grids[1].classList.contains("daily") && hours.length === 168 && grids[1].querySelectorAll(".square").length === 41);
  check("an hour names them", hours[55].title.endsWith("7:00 AM: 12 devices dropped off: Lamp, Plug, and 10 more.") || hours[55].title.endsWith("7:00 AM: 12 devices dropped off: Lamp, Plug and 10 more."), hours[55].title);
  check("one device", hours[56].title.endsWith("1 device dropped off: Lamp."), hours[56].title);
  check("a quiet hour", hours[0].title.endsWith("no device dropped off."), hours[0].title);
  check("an hour without Home Assistant", hours[76].title.endsWith("Home Assistant was not running.") && hours[76].classList.contains("none"), hours[76].title);
  check("an hour Wi-Fi was down", hours[122].title.endsWith("Wi-Fi was down. No other device dropped off.") && hours[122].getAttribute("style") === hours[55].getAttribute("style"), hours[122].title);
  check("and it is in the key", text(root).includes("10 or more, or Wi-Fi was down"));
  const days = [...grids[1].querySelectorAll(".square")];
  check("a day", days[36].title.endsWith("12 devices dropped off.") && days[39].title.endsWith("Wi-Fi was down. No other device dropped off."), [days[36].title, days[39].title]);
  const together = cells(root, "together");
  check("the ones that went together", together[0].endsWith("|10m to 1h|12 devices, 11 of them on Kitchen: Lamp, Plug, and 10 more") && together[1].endsWith("|Away now|3 devices: Lamp, Plug, Lamp"), together);
  const dropped = cells(root, "dropped");
  check("each device", heads(root, "dropped") === "DEVICE,LAST 7 DAYS,7 DAYS BEFORE,TIME AWAY,SIGNAL AS IT DROPPED,LAST TIME" && dropped[0].startsWith("Lamp|3|1|10m|-80 dBm, usually -60 dBm|") && dropped[1].includes("||Away now, since ") && text(root).includes("And 2 more devices."), dropped);
  check("the weeks", cells(root, "weeks").join("; ") === "Devices that dropped off|5|1; Times a device dropped off|6|2; Time away, all devices together|2h|None; Wi-Fi outages|1|0; Signal of the middle device|-61 dBm|Not counted yet", cells(root, "weeks"));
  check("the weakest signals", cells(root, "signals").join("; ") === "Lamp|-72 dBm|-60 dBm|Weaker; Plug|-60 dBm|-71 dBm|Stronger; Plug|-50 dBm||; Plug|-50 dBm|-51 dBm|About the same", cells(root, "signals"));
  check("no stray words", !STRAY.test(text(root)));
  root = await page({ wifi_health: { ...WIFI, recent: [LAMP] } });
  check("trouble now comes first", title(root) === "1 device dropped off in the last hour", title(root));
  root = await page({ wifi_health: { ...WIFI, down: [], lost: [], names: {}, days: WIFI.days.slice(-6), drops: { rows: [], more: 0 }, signals: [], weeks: [{ ...WEEK, drops: 0, dropped: 0, away: 0, outages: 0, signal: null }, { ...WEEK, enough: false }] } });
  check("a quiet, new house", title(root) === "No device dropped off in the last 7 days" && root.querySelectorAll(".wifihealth .squares").length === 1 && !root.querySelector("table.together, table.dropped, table.signals") && heads(root, "weeks") === ",LAST 7 DAYS" && !text(root).includes("or Wi-Fi was down"));
  for (const [n, words] of [[1, "1 device dropped off once in the last 7 days"], [2, "1 device dropped off twice in the last 7 days"]]) {
    root = await page({ wifi_health: { ...WIFI, weeks: [{ ...WEEK, drops: n, dropped: 1 }, WEEK] } });
    check(words, title(root) === words, title(root));
  }
  root = await page({ wifi_health: { ...WIFI, weeks: [{ ...WEEK, drops: 4, dropped: 4 }, WEEK] } });
  check("once each", title(root) === "4 devices each dropped off once in the last 7 days", title(root));
  root = await page({});
  check("none without it", !root.querySelector(".wifihealth"));

  console.log("Access points");
  const moved = { wifi_health: { ...WIFI, points: POINTS, weeks: [{ ...WEEK, moves: 203, moves_least: true }, WEEK] }, offenders: { repeat: [], drops: [{ ...LAMP, drops: 3 }] },
    wifi_changes: [{ ...LAMP, addresses: 0, moves: 9, last: at(1) }, { ...PLUG, addresses: 2, moves: 9, last: at(1) }] };
  root = await page(moved);
  check("the sections", sections(root).join("; ").includes("This Week and Last Week; Access Points; Access Points That Lost Most of Their Devices; Devices That Changed Access Point; Weakest Signals"), sections(root));
  check("each access point", cells(root, "points").join("; ") === "Kitchen|12|30; Garage|1|0" && text(root).includes("It does not say so for 3 devices."), cells(root, "points"));
  check("one that lost its devices", cells(root, "emptied")[0].endsWith("|Kitchen|9 of 10"));
  const movers = cells(root, "movers");
  check("the ones that move", movers[0].startsWith("Lamp|At least 199|Not kept|Garage and Kitchen|") && movers[1].startsWith("Plug|4|At least 3|Several|") && text(root).includes("1 other device changed less often."), movers);
  check("and the week's moves", cells(root, "weeks").includes("Moves between access points|At least 203|Not kept"), cells(root, "weeks"));
  check("nothing is told twice", !text(root).includes("ACCESS POINT MOVES") && !text(root).includes("Most short drop-outs") && !text(root).includes("Devices on Each Access Point"));
  const { wifi_health, ...rest } = moved;
  root = await page(rest);
  check("and nothing is lost without it", text(root).includes("ACCESS POINT MOVES") && text(root).includes("Most short drop-outs"));

  console.log("Signal by day");
  root = await page({ signal_days: { first: dayAgo(4), days: [[-60, -70, -50, 9], [-61, -70, -50, 9], [-61, -70, -50, 9], [-61, -70, -50, 9]], devices: 9 } });
  check("in words for Wi-Fi", text(root).includes("points to the router, an access point or new interference, and not to one device.") && !text(root).includes("coordinator"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
