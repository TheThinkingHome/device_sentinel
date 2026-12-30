// File: tools/panel_checks/check_internet.js, Version: 0.33.8 (2026-12-30)
// Panel checks: the Internet row on the Networks tab and its page (rule
// UP-22): what tells Device Sentinel, its outages, and what became
// unavailable in the last one, in Simple as in Advanced.
// Run with: LC_ALL=en_US.UTF-8 node check_internet.js [path/to/panel.js]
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

async function open(path, mode = "advanced", answers = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}${path}`, virtualConsole,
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
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: mode };
      if (kind === "networks") return JSON.parse(JSON.stringify(NETWORKS));
      if (kind === "network") {
        if (message.key !== "internet") { const err = new Error("This house has no such network"); err.code = "not_found"; throw err; }
        return JSON.parse(JSON.stringify(answers.page || PAGE));
      }
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  panel.hass = hass;
  await settle();
  return { window, panel, root: panel.shadowRoot, calls };
}

const COUNTS = { frozen: 0, unavailable: 0, never_reported: 0, battery: 0, signal: 0 };
const OUTAGE = { went_down: "2026-12-27T07:22:43+00:00", what: "Internet", duration: 3146, devices: null, worst: null, open: false, expected: false };
const NETWORKS = { rows: [
  { key: "mqtt", name: "MQTT Broker", kind: "mqtt", status: { state: "ok", words: "Running", since: null }, watched: 1,
    with_problem: 0, counts: COUNTS, last_outage: null, outages: 0, window_days: 30 },
  { key: "internet", name: "Internet", kind: "internet", status: { state: "ok", words: "Connected", since: null }, watched: 0,
    waiting_for: [], with_problem: 0, counts: COUNTS, last_outage: OUTAGE, outages: 1, window_days: 30 },
] };
const SOURCE = (over) => ({ source: "s", entity_id: "s", name: "S", says: "up", since: "2026-12-27T08:15:09+00:00", chosen: false, decides: false, ...over });
const OS = SOURCE({ source: "home_assistant_os", entity_id: null, name: "Home Assistant OS" });
const ROUTER = SOURCE({ source: "sensor.router", entity_id: "sensor.router", name: "Router Internet status" });
const PAGE = {
  key: "internet", name: "Internet", kind: "internet", status: { state: "ok", words: "Connected", since: null },
  watched: 0, waiting_for: [], with_problem: 0, counts: COUNTS, window_days: 30, hardware: [], outages: [OUTAGE], notices: [], sensors: [],
  signal: { weak_week: 0, drops: 0, drop_devices: 0, railed: 0, shown: true }, pairing: null, wifi: null, devices: [], makeup: null,
  up: { back_since: "2026-12-27T08:15:09+00:00" }, patterns: [], cards: [], offenders: { repeat: [], drops: [] }, wifi_changes: null,
  firmware: { updates: [], changed: [], mixed: [] }, noise: null, own_page: false, radio: null,
  internet: { chosen: 1, sources: [{ ...ROUTER, chosen: true, decides: true }, OS, SOURCE({ source: "b", entity_id: "b", name: "SLZB Internet", says: null })],
    last: { start: "2026-12-27T07:22:43+00:00", end: "2026-12-27T08:15:09+00:00", integrations: [
      { domain: "met", name: "Meteorologisk institutt", cloud: true, went: "2026-12-27T07:33:26+00:00", back: "2026-12-27T08:16:00+00:00", entities: 1, of: 1 },
      { domain: "tasmota", name: "Tasmota", cloud: false, went: "2026-12-27T07:41:00+00:00", back: null, entities: 2, of: 9 }] } },
};
const page = (internet, over = {}) => ({ ...PAGE, ...over, internet: { ...PAGE.internet, ...internet } });

const text = (root) => root.querySelector(".pane").textContent;
const titles = (root) => [...root.querySelectorAll(".pane h3.section")].map((h) => h.textContent);
const table = (root, name) => [...root.querySelectorAll(`table[data-shares="${name}"] tbody tr`)].map((tr) => [...tr.children].map((td) => td.textContent));
const button = (root, label) => [...root.querySelectorAll(".pane button")].find((b) => b.textContent.startsWith(label));
const noStrays = (root) => !/\b(null|undefined|NaN)\b|\[object/.test(text(root));

(async () => {
  console.log("The Networks tab");
  for (const mode of ["simple", "advanced"]) {
    const { root } = await open("/networks", mode);
    const cells = table(root, "networks")[1];
    check(`${mode}: a row with its state and no device count`, cells[0] === "Internet" && cells[1].includes("Connected") && cells[2] === "" && cells[3] === "", cells);
    check(`${mode}: no stray words`, noStrays(root), text(root));
  }

  console.log("The Internet page");
  for (const mode of ["simple", "advanced"]) {
    const { root } = await open("/network/internet", mode);
    check(`${mode}: its sections`, JSON.stringify(titles(root)) === JSON.stringify(["How Device Sentinel Knows",
      "What Became Unavailable in the Last Outage", "Outages in the Last 30 Days"]), titles(root));
    check(`${mode}: who decides`, text(root).includes("Router Internet status decides. Change it in Settings"), text(root));
    const rows = table(root, "internet");
    check(`${mode}: each source, what it says and which decides`, rows.length === 3 && rows[0][1] === "Up" && rows[0][3] === "Yes"
      && rows[1][3] === "" && rows[2][1] === "No reading" && rows[2][2] === "", rows);
    const went = table(root, "internet-went");
    check(`${mode}: what went in the last outage`, went.length === 2 && went[0][3] === "1 of 1" && went[0][4] === "The cloud"
      && went[1][2] === "Not yet" && went[1][4] === "Your home network", went);
    check(`${mode}: it does not blame the internet for each`, text(root).includes("The internet may not be the cause of each one."));
    check(`${mode}: its outages without a device count`, !text(root).includes("DEVICES DOWN") && !text(root).includes("WHAT WENT DOWN") && text(root).includes("Connected since its last outage ended") && text(root).includes("52m"), text(root));
    check(`${mode}: no device section and no signal`, !text(root).includes("Its Devices") && !text(root).includes("Signal Health")
      && !text(root).includes("No watched device"));
    check(`${mode}: no stray words`, noStrays(root), text(root));
  }

  console.log("Who decides, in words");
  const said = async (internet, over) => text((await open("/network/internet", "advanced", { page: page(internet, over) })).root);
  let words = await said({ chosen: 0, sources: [{ ...OS, decides: true }, ROUTER] });
  check("the system, with a sensor to choose", words.includes("Home Assistant OS decides, because you have not chosen a sensor. It can take several minutes to notice.")
    && words.includes("Your house has a sensor that may know sooner. Choose one in Settings"), words);
  words = await said({ chosen: 0, sources: [{ ...OS, decides: true }] });
  check("the system, with no sensor to choose", !words.includes("may know sooner") && words.includes("Change it in Settings"), words);
  words = await said({ chosen: 1, sources: [{ ...OS, decides: true }, { ...ROUTER, chosen: true, says: null }] });
  check("the system, while the chosen sensor has no reading", words.includes("None of the sensors you chose has a reading, so Home Assistant OS decides."), words);
  words = await said({ chosen: 2, sources: [{ ...ROUTER, chosen: true, decides: true }, SOURCE({ name: "Second line", chosen: true, decides: true })] });
  check("two chosen sensors", words.includes("Router Internet status and Second line decide together."), words);
  words = await said({ chosen: 2, any: true, sources: [{ ...ROUTER, chosen: true, decides: true }, SOURCE({ name: "Second line", chosen: true, decides: true })] });
  check("two chosen sensors, any one of them enough", words.includes("Router Internet status and Second line decide, and any one of them is enough."), words);
  words = await said({ chosen: 0, sources: [ROUTER], last: null }, { status: { state: "unknown", words: "No sensor chosen", since: null }, outages: [], up: {} });
  check("nothing decides", words.includes("Nothing tells Device Sentinel whether your internet is up. Your house has a sensor that may know sooner."), words);
  check("and no outage yet", words.includes("None in the last 30 days.") && !words.includes("Last Outage"), words);
  words = await said({ chosen: 0, sources: [ROUTER], last: null }, { outages: [], up: {}, watched_from: "2026-12-28T12:17:38+00:00" });
  check("watched for a day: none since then", /None since Dec 28, \d\d?:\d\d.*, when Device Sentinel began to watch it\./.test(words) && !words.includes("None in the last"), words);
  words = await said({ chosen: 0, sources: [{ ...OS, says: "down", been_up: false }] }, { status: { state: "unknown", words: "Not heard from yet", since: null } });
  check("a source that was never up is not used", words.includes("Down since Device Sentinel first asked, so it is not used"), words);
  words = await said({ last: { ...PAGE.internet.last, integrations: [] } });
  check("an outage that took nothing", words.includes("Nothing did in the outage of "), words);

  words = await said({}, { outages: [{ ...OUTAGE, expected: true }] });
  check("an expected outage is marked", words.includes("52m (expected)"), words);

  console.log("An outage under way");
  const { root } = await open("/network/internet", "simple", { page: page({ sources: [{ ...ROUTER, chosen: true, decides: true, says: "down" }] },
    { status: { state: "down", words: "Down", since: OUTAGE.went_down }, outages: [{ ...OUTAGE, duration: null, open: true }] }) });
  check("says it is still down", text(root).includes("still down") && table(root, "internet")[0][1] === "Down", text(root));

  console.log("Its setting");
  const opened = await open("/network/internet", "simple");
  button(opened.root, "Change it in Settings").click();
  await settle();
  check("opens Settings with Internet in sight", opened.window.location.pathname.endsWith("/settings") && opened.panel._settingsOpen.has("internet"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
