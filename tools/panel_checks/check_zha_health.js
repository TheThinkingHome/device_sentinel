// File: tools/panel_checks/check_zha_health.js, Version: 0.33.17 (2027-01-01)
// Panel checks: what happened on a ZHA network, why a device has no route,
// and the network's signal by day (rules STACK-27, STACK-33).
// Run with: LC_ALL=en_US.UTF-8 node check_zha_health.js [path/to/panel.js]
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
payloads.network = { key: "zha", name: "ZHA", kind: "zha", status: { state: "ok", words: "Running", since: null }, watched: 2, with_problem: 0,
  counts: { frozen: 0, unavailable: 0, battery: 0, railed: 0 }, window_days: 30, hardware: [], outages: [], patterns: [], cards: [], notices: [], sensors: [],
  signal: { weak_week: 0, drops: 0, drop_devices: 0, railed: 0 }, pairing: null, wifi: null, devices: [], makeup: null, up: null, offenders: { repeat: [], drops: [] },
  wifi_changes: null, firmware: { updates: [], changed: [], mixed: [] } };
const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const at = (n, hour = 12) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };

const HALL = { device_id: DEVICE, name: "Hall Light" };
const ZHA = { since: at(20), rejoins: [{ ...HALL, times: 4, before: 1, last: at(0, 3) }, { device_id: null, name: "a device no longer here", times: 1, before: 0, last: null }],
  offline: [{ ...HALL, name: "Plug", times: 2, before: 0, last: at(1) }],
  latest: [{ ...HALL, what: "rejoined", times: 4, at: at(0, 3), since: at(3) }, { ...HALL, name: "Plug", what: "went_offline", times: 1, at: at(1), since: at(1) },
    { device_id: null, name: "Old Plug", what: "device_removed", times: 1, at: at(2), since: at(2) }, { ...HALL, what: "device_added", times: 1, at: at(4), since: at(4) }, { ...HALL, what: "new_thing", times: 1, at: at(5), since: at(5) }] };
const DAYS = Array.from({ length: 12 }, (_, i) => (i === 5 ? null : [-70 - i, -78 - i, -62 - i, 30 + i]));
const SIGNAL = { first: dayAgo(12), days: DAYS, devices: 41 };
const ROUTES = { unit: "link quality", ask: false, asking: null, again: null, failed: null, read: at(0, 1), unanswered: 0, unplaced: null, placed: 22, devices: 52, direct: 2, routers: [{ ...HALL, devices: 20, path: [] }], weakest: [], changes: [] };
const page = async (more) => (await open("/device-sentinel/network/zha", { network: (reply) => ({ ...reply, ...more }) })).root;
const cells = (root, kind) => [...root.querySelectorAll(`table.${kind} tbody tr`)].map((row) => [...row.cells].map((cell) => cell.textContent).join("|"));
const heads = (root, kind) => [...root.querySelectorAll(`table.${kind} th`)].map((one) => one.textContent).join();
const sections = (root) => [...root.querySelectorAll(".pane h3.section, .pane .statusline strong")].map((one) => one.textContent);
const STRAY = /undefined|NaN|null|\[object|Infinity/;

(async () => {
  console.log("What happened");
  let root = await page({ zha: ZHA, signal_days: SIGNAL, routes: ROUTES });
  check("the sections, in order", sections(root).join("; ").startsWith("Its Devices; Network Health; Devices That Rejoined; Routers That Went Offline; Latest Events; Signal by Day; Routes; "), sections(root));
  check("how often each rejoined, this week and the one before", heads(root, "rejoins") === "DEVICE,LAST 7 DAYS,7 DAYS BEFORE,LAST TIME" && cells(root, "rejoins")[0].startsWith("Hall Light|4|1|") && cells(root, "rejoins")[1] === "A device no longer here|1|0|", cells(root, "rejoins"));
  check("it says some are not counted", text(root).includes("there can be more rejoins than are shown here"));
  check("the routers", cells(root, "offline")[0].startsWith("Plug|2|0|"), cells(root, "offline"));
  const said = cells(root, "latest").map((row) => row.split("|").slice(1).join("|"));
  check("each event in words", said[0].startsWith("Hall Light|Rejoined the network, 4 times since ") && said[1] === "Plug|Went offline" && said[2] === "Old Plug|Was removed" && said[3] === "Hall Light|Was paired" && said[4] === "Hall Light|new_thing", said);
  check("no stray words", !STRAY.test(text(root)));
  root = await page({ zha: { ...ZHA, rejoins: ZHA.rejoins.map((one) => ({ ...one, before: null })) } });
  check("no week before until it was counted", heads(root, "rejoins") === "DEVICE,LAST 7 DAYS,LAST TIME", heads(root, "rejoins"));
  root = await page({ zha: { since: at(1), rejoins: [], offline: [], latest: [] } });
  check("a quiet network says since when", text(root).includes("No device has rejoined and no router has gone offline since ") && !root.querySelector("table.latest") && !root.querySelector("table.rejoins"));
  root = await page({});
  check("none without it", !root.querySelector(".zhahealth, .signalbyday"));

  console.log("Devices with no route");
  const why = async (unplaced) => text(await page({ routes: { ...ROUTES, unplaced } }));
  check("a ConBee's battery devices", (await why({ heard: 16, battery: 16, silent: 14, deconz: true })).includes("30 devices have no known route. 16 were heard in the last day, all on batteries. They are working. A ConBee or RaspBee coordinator does not tell ZHA which battery devices connect straight to it, so these most likely do. 14 have been silent for more than a day."));
  check("another coordinator", (await why({ heard: 3, battery: 1, silent: 0, deconz: false })).includes("3 devices have no known route. 3 were heard in the last day, 1 of them on batteries. They are working, but no router named them when ZHA last asked."));
  check("one, silent", (await why({ heard: 0, battery: 0, silent: 1, deconz: true })).includes("1 device has no known route. 1 has been silent for more than a day."));
  check("nothing where all have one", !(await why(null)).includes("no known route"));

  console.log("Signal by day");
  root = await page({ signal_days: SIGNAL });
  const chart = root.querySelector("svg.signaldays");
  check("a day without enough devices is a gap", chart.querySelectorAll(".signalline").length === 2 && chart.querySelectorAll(".signalband").length === 2);
  check("the newest day is told at first", root.querySelector(".signalday").textContent.endsWith("the middle device was at -81 dBm, and half of the 41 devices were between -89 dBm and -73 dBm."), root.querySelector(".signalday").textContent);
  const columns = [...chart.querySelectorAll(".daycolumn")];
  columns[5].dispatchEvent(new (root.host.ownerDocument.defaultView.Event)("mouseenter"));
  check("and the gap says why", columns.length === 12 && root.querySelector(".signalday").textContent.endsWith("too few devices were heard."));
  columns[0].dispatchEvent(new (root.host.ownerDocument.defaultView.Event)("click"));
  check("a day picked", root.querySelector(".signalday").textContent.includes("-70 dBm, and half of the 30 devices"));
  check("no stray numbers", !STRAY.test(chart.outerHTML));
  root = await page({ signal_days: { ...SIGNAL, days: [[-70, -75, -65, 9], ...Array(10).fill(null), [-71, -75, -65, 9]] } });
  check("days alone are points", root.querySelectorAll("svg.signaldays circle").length === 3 && !root.querySelector(".signalline"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
