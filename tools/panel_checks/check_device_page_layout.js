// File: tools/panel_checks/check_device_page_layout.js, Version: 0.33.0 (2026-12-27)
// Panel checks: the device page's top half and the Recommendations tab's
// device cards. The Identity section's order and groups (rule DASH-08),
// live values, sensor links, both rule charts, Previous and Next,
// setting a device right from a card, the Firmware row (rule DEV-15)
// and the section headings in Title Case (rule GEN-06).
// Run with: LC_ALL=en_US.UTF-8 node check_device_page_layout.js [path/to/panel.js]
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
const ROWS = payloads.devices.rows;
const DEVICE = ROWS[1].device_id;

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
  labels: [{ id: "garage", name: "Garage", meaning: "mutes freeze" }, { id: "quiet", name: "Quiet", meaning: "mutes battery and signal" }] };


const HOUR = 3600;
const steady = (n, h = 1) => Array.from({ length: n }, (_, i) => (h + (i % 3) * 0.1) * HOUR);
const BOTH = {
  gaps: steady(13).concat([6 * HOUR]), set_aside: [13], scale: null,
  trimmed: 1.2 * HOUR, trimmed_days: 14, lognormal: 1.25 * HOUR, lognormal_days: 40,
  lognormal_gaps: steady(38).concat([6 * HOUR, 5.5 * HOUR]), lognormal_set_aside: [38, 39], in_use: "lognormal",
};
const READINGS = [
  { kind: "battery", entity_id: "sensor.bravo_battery" },
  { kind: "signal", entity_id: "sensor.bravo_linkquality" },
  { kind: "last_seen", entity_id: "sensor.bravo_last_seen" },
];
const NOW = new Date();
const STATES = {
  "sensor.bravo_battery": { state: "19.5", attributes: { unit_of_measurement: "%" }, last_changed: new Date(NOW - 3.2 * 3600e3).toISOString() },
  "sensor.bravo_linkquality": { state: "116", attributes: { unit_of_measurement: "lqi" }, last_changed: new Date(NOW - 4 * 60e3).toISOString() },
  "sensor.bravo_last_seen": { state: new Date(NOW - 4 * 60e3).toISOString(), attributes: {}, last_changed: new Date(NOW - 4 * 60e3).toISOString() },
};

async function open({ tweak = () => {}, states = STATES, path = `${PREFIX}/device/${DEVICE}`, answers = {} } = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${path}`, virtualConsole,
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
  const events = [];
  panel.addEventListener("hass-more-info", (ev) => events.push(ev.detail));
  const hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (answers[kind]) return answers[kind](message);
      if (kind === "device") {
        const page = JSON.parse(JSON.stringify(payloads.device));
        page.identity.device_id = message.device_id;
        page.identity.name = (ROWS.find((r) => r.device_id === message.device_id) || {}).name || "Device";
        page.identity.clock = "last_seen";
        page.identity.actions = { area_id: null, name_by_user: null, integration_name: null, labels: [], last_seen_off: false,
          mutes: { everything: { on: false }, freeze: { on: false }, battery: { on: false }, signal: { on: false } } };
        page.readings = JSON.parse(JSON.stringify(READINGS));
        // The History chart's own series sit beside the rule figures in
        // page.rhythm, under the same names as the figures: the real
        // page carries them, and they must blank neither chart.
        const { gaps, set_aside, ...figures } = JSON.parse(JSON.stringify(BOTH));
        page.rhythm = { ...page.rhythm, gaps, set_aside, rules: figures,
          trimmed: Array(87).fill(null), lognormal: Array(87).fill(null), daily: Array(87).fill(3600) };
        page.status.rule = "40-Day Log-Normal Percentile";
        page.status.window = 2 * HOUR;
        tweak(page);
        return page;
      }
      if (kind === "device_choices") return { areas: [], labels: [] };
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: JSON.parse(JSON.stringify(states)),
    themes: { darkMode: false },
  };
  panel.hass = hass;
  await settle();
  await settle();
  await settle();
  return { window, panel, root: panel.shadowRoot, calls, events, hass };
}

const labelsOf = (root) => [...root.querySelectorAll("table.kv tr")].map((tr) =>
  tr.classList.contains("kvgroup") ? `[${tr.textContent}]` : tr.firstChild.textContent);
const rowCell = (root, label) => {
  const row = [...root.querySelectorAll("table.kv tr:not(.kvgroup)")].find((tr) => tr.firstChild.textContent === label);
  return row ? row.lastChild : null;
};

(async () => {
  console.log("\nThe device page's Identity section (0.24.9)");
  let { window, root, events, hass, panel } = await open();
  const order = labelsOf(root);
  // Type follows Name (rule DASH-08).
  // A row with nothing to show is left out: this test device
  // reports no manufacturer, model, hardware version or address.
  // The person's note closes the first group (rule DEV-19).
  const want = ["Name", "Type", "Device ID", "Area", "Labels", "Integration", "Notes",
    "[Power]", "Battery level", "Battery sensor", "Powered by", "[Signal]", "Signal", "Signal sensor",
    // Reporting, and the Wait rule under Its Rhythm; Muted
    // and Excluded, with its button, last under Actions (rule DASH-08).
    "[Reporting]", "Last seen", "Last seen sensor", "First seen", "Events seen", "[Actions]", "Muted",
    "Excluded"];
  const shown = order.filter((l) => l !== "Connects" && l !== "Battery steps");
  check("Rows in the approved order, in four groups", JSON.stringify(shown) === JSON.stringify(want), shown);
  ({ root } = await open({ tweak: (p) => {
    Object.assign(p.identity, { manufacturer: "Acme", model: "Door sensor", model_id: "DS-1", hw_version: "2",
      addresses: [{ label: "MAC Address", value: "aa:bb" }, { label: "Zigbee Address", value: "0x00158d0001" }] });
  } }));
  const full = labelsOf(root).filter((l) => l !== "Connects" && l !== "Battery steps");
  const wantFull = ["Name", "Type", "Device ID", "Area", "Labels", "Manufacturer", "Model", "Model ID", "Hardware version", "Integration",
    "MAC Address", "Zigbee Address", ...want.slice(6)];
  check("With data, every row in the approved order", JSON.stringify(full) === JSON.stringify(wantFull), full);
  // The Radio Channel row follows the addresses, before the note (rule SIG-19).
  ({ root } = await open({ tweak: (p) => {
    Object.assign(p.identity, { addresses: [{ label: "MAC Address", value: "aa:bb" }],
      radio: { kind: "zigbee", channel: 11, words: "Zigbee channel 11, from Zigbee2MQTT", warn: null } });
  } }));
  const radioRows = labelsOf(root).filter((l) => l !== "Connects" && l !== "Battery steps");
  check("Radio Channel after the addresses, before Notes",
    radioRows.indexOf("Radio Channel") === radioRows.indexOf("MAC Address") + 1
    && radioRows.indexOf("Notes") === radioRows.indexOf("Radio Channel") + 1, radioRows);
  ({ root, window, events, hass, panel } = await open());
  check("No Live readings section, and no Heartbeat row", !/Live readings/.test(root.textContent) && !order.includes("Heartbeat"));
  check("Battery level: the value, then when it changed", /^19\.5% changed 3h ago/.test(rowCell(root, "Battery level").textContent),
    rowCell(root, "Battery level").textContent);
  check("Signal: the value with its unit, lqi as link quality", /^116 link quality changed 4m ago/.test(rowCell(root, "Signal").textContent), rowCell(root, "Signal").textContent);
  check("Last seen: a time of day", /\d{1,2}:\d\d/.test(rowCell(root, "Last seen").textContent), rowCell(root, "Last seen").textContent);
  // Four minutes ago is still today, except in the first minutes after midnight.
  if (new Date(NOW - 4 * 60e3).getDate() === new Date(NOW).getDate()) check("Last seen today: the time alone", !/[A-Z][a-z]{2} \d{1,2},/.test(rowCell(root, "Last seen").textContent), rowCell(root, "Last seen").textContent);
  {
    const weeks = new Date(NOW - 59 * 86400e3).toISOString();
    const { root: old } = await open({ states: { ...STATES, "sensor.bravo_last_seen": { state: weeks, attributes: {}, last_changed: weeks } } });
    check("Last seen weeks ago carries its day (rule DASH-08)", /^[A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d\d/.test(rowCell(old, "Last seen").textContent),
      rowCell(old, "Last seen").textContent);
  }
  const link = rowCell(root, "Battery sensor").querySelector("a.entitylink");
  link.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  check("A sensor link opens its own Home Assistant dialog", events.length === 1 && events[0].entityId === "sensor.bravo_battery", events);
  check("The Last seen sensor says it tells the device is alive", /used to tell it's alive$/.test(rowCell(root, "Last seen sensor").textContent),
    rowCell(root, "Last seen sensor").textContent);
  const waitSpan = [...root.querySelectorAll(".actcol > span")].find((s) => s.textContent.startsWith("Wait rule:"));
  const wait = waitSpan ? waitSpan.parentNode : null;
  check("The Trimmed Maximum button sits beside the Wait rule, under Its Rhythm",
    !!wait && [...wait.querySelectorAll("button")].some((b) => b.textContent === "Use the 14-Day Trimmed Maximum")
    && wait.previousSibling && wait.previousSibling.textContent === "Its Rhythm", wait && wait.textContent);
  hass.states["sensor.bravo_battery"] = { ...hass.states["sensor.bravo_battery"], state: "19", last_changed: new Date().toISOString() };
  panel.hass = { ...hass };
  await settle();
  check("A new reading repaints its row", /^19% changed/.test(rowCell(root, "Battery level").textContent), rowCell(root, "Battery level").textContent);

  ({ root } = await open({ tweak: (p) => { p.readings = []; p.identity.clock = "entities"; } }));
  check("No sensors: no battery or signal rows, and no empty Signal group",
    ["Battery level", "Battery sensor", "Signal", "Signal sensor"].every((l) => rowCell(root, l) === null)
    && !labelsOf(root).includes("[Signal]") && labelsOf(root).includes("[Power]"), labelsOf(root));
  check("No Last seen sensor: says how it is known to be alive",
    rowCell(root, "Last seen sensor").textContent === "noneits entities' updates tell it's alive", rowCell(root, "Last seen sensor").textContent);
  ({ root } = await open({ tweak: (p) => { p.readings = []; p.identity.clock = "zha"; } }));
  check("A ZHA device: ZHA's own Last Seen tells it is alive",
    rowCell(root, "Last seen sensor").textContent === "ZHA's ownwhen ZHA last heard it, used to tell it's alive", rowCell(root, "Last seen sensor").textContent);

  console.log("\nIts rhythm: both rules");
  ({ root } = await open());
  const titles = [...root.querySelectorAll(".ruletitle")].map((t) => t.textContent);
  check("Both charts, titled with their days, the one in use tagged",
    JSON.stringify(titles) === JSON.stringify(["14-Day Trimmed Maximum", "40-Day Log-Normal Percentilein use"]), titles);
  const charts = [...root.querySelectorAll(".rulechart")];
  check("Fourteen and forty bars", charts.length === 2 && [...charts[0].children].filter((d) => !d.classList.contains("ruleline")).length === 14
    && [...charts[1].children].filter((d) => !d.classList.contains("ruleline")).length === 40);
  check("The set-aside days: hatched, then grey", charts[0].querySelectorAll(".aside").length === 1 && charts[1].querySelectorAll(".grey").length === 2);
  check("The bars are drawn, not blank", [...root.querySelectorAll(".rulechart > div:not(.ruleline)")].some((d) => parseFloat(d.style.height) > 5));
  check("Each chart's red line carries its figure", [...root.querySelectorAll(".ruleline span")].map((s) => s.textContent).join("|") === "1h|1h",
    [...root.querySelectorAll(".ruleline span")].map((s) => s.textContent));
  check("The paragraph on why there are two", /uses whichever of the two is shorter/.test(root.textContent));
  // The sentence names the charts by their own days: "42-day rule" stood
  // under a chart headed "31-Day" (rule DASH-08).
  check("which names each chart by its own days", /The 14-day rule adjusts to a change within days, and the 40-day rule within weeks\./.test(root.textContent)
    && /can leave the 40-day rule out of date/.test(root.textContent) && !/42-day rule/.test(root.textContent));

  ({ root } = await open({ tweak: (p) => { Object.assign(p.rhythm.rules, { lognormal: null, lognormal_days: null, lognormal_gaps: [], lognormal_set_aside: [], in_use: "trimmed", trimmed_days: 9 }); p.rhythm.gaps = p.rhythm.gaps.slice(-9); p.rhythm.set_aside = []; } }));
  check("A young device: one chart with its own days, no paragraph",
    [...root.querySelectorAll(".ruletitle")].map((t) => t.textContent).join("|") === "9-Day Trimmed Maximumin use" && !/whichever of the two/.test(root.textContent),
    [...root.querySelectorAll(".ruletitle")].map((t) => t.textContent));

  console.log("\nPrevious and Next");
  ({ window, root } = await open({ path: `${PREFIX}/devices` }));
  const second = [...root.querySelectorAll("a")].find((a) => a.textContent === ROWS[1].name);
  second.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle();
  const nav = root.querySelector(".prevnext");
  const [prev, next] = nav ? [...nav.querySelectorAll("a")] : [];
  check("From the Devices tab: Previous and Next name their neighbours",
    prev && next && prev.getAttribute("title") === ROWS[0].name && next.getAttribute("title") === ROWS[2].name,
    nav ? nav.innerHTML : null);
  next.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle();
  check("Next opens the next device, keeping where it came from",
    window.location.pathname.endsWith(ROWS[2].device_id) && /from=devices/.test(window.location.search), window.location.href);
  ({ root } = await open({ path: `${PREFIX}/device/${ROWS[0].device_id}` }));
  const first = root.querySelector(".prevnext");
  check("At the first device, Previous is greyed", first && first.firstChild.tagName === "SPAN" && first.firstChild.textContent === "\u2039 Previous",
    first ? first.innerHTML : null);

  console.log("\nRecommendations: the device cards");
  const RECS = { lines: [], closing: "Closing.", devices: [
    { kind: "power", title: "Power Not Set", body: "1 device has no battery.", brief: "", devices: [{ device_id: ROWS[1].device_id, name: ROWS[1].name, area: null }] },
    { kind: "last_seen", title: "Last Seen Sensor Switched Off", body: "1 device.", brief: "", devices: [{ device_id: ROWS[2].device_id, name: ROWS[2].name, area: "Kitchen" }] },
    { kind: "area", title: "No Area Assigned", body: "2 devices.", brief: "", devices: [ROWS[0], ROWS[3]].map((r) => ({ device_id: r.device_id, name: r.name, area: null })) },
  ], power: { choices: ["AA", "AAA", "Mains Powered", "USB Powered", "PoE Powered", "Other"], battery_choices: ["AA", "AAA"],
    wired: ["Mains Powered", "USB Powered", "PoE Powered"], other: "Other", quantity: [1, 8] } };
  let calls;
  ({ window, root, calls } = await open({ path: `${PREFIX}/recommendations?open=area`, answers: { recommendations: () => JSON.parse(JSON.stringify(RECS)) } }));
  const arts = [...root.querySelectorAll("article.rec")];
  check("One card per kind, each with its list", arts.map((a) => a.querySelector("h3").textContent).join("|") === "Power Not Set (1)|Last Seen Sensor Switched Off (1)|No Area Assigned (2)",
    arts.map((a) => a.querySelector("h3").textContent));
  check("The brief's link opens its card", arts[2].querySelector("details").hasAttribute("open") && !arts[0].querySelector("details").hasAttribute("open"));
  const sel = arts[0].querySelector('select[aria-label="What powers this device"]');
  sel.value = "AAA"; sel.dispatchEvent(new window.Event("change"));
  const qty = arts[0].querySelector('select[aria-label="How many"]'); qty.value = "2";
  [...arts[0].querySelectorAll("button")].find((b) => b.textContent === "Save").click();
  await settle();
  const sent = calls.find((c) => c.type === "device_sentinel/device_power");
  check("Power is set from the list", sent && sent.device_id === ROWS[1].device_id && sent.choice === "AAA" && sent.quantity === 2, sent);
  // Where it was pressed, so the log says so (rules BRIEF-07, DEV-07).
  check("Power set from the list says so", sent && sent.source === "recommendations", sent);
  ({ root, calls } = await open({ path: `${PREFIX}/recommendations`, answers: { recommendations: () => JSON.parse(JSON.stringify(RECS)) } }));
  [...root.querySelectorAll("article.rec")[1].querySelectorAll("button")].find((b) => b.textContent === 'Turn on its "Last seen"').click();
  await settle();
  check("Last Seen is switched on from the list, and says so", calls.some((c) => c.type === "device_sentinel/device_turn_on" && c.kind === "last_seen"
    && c.device_id === ROWS[2].device_id && c.source === "recommendations"), calls.filter((c) => c.type === "device_sentinel/device_turn_on"));
  ({ window, root } = await open({ path: `${PREFIX}/recommendations`, answers: { recommendations: () => JSON.parse(JSON.stringify(RECS)) } }));
  const areaCard = root.querySelectorAll("article.rec")[2];
  const cardLink = [...areaCard.querySelectorAll("a")].find((a) => a.textContent === ROWS[0].name);
  cardLink.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle();
  const nv = root.querySelector(".prevnext");
  const nexts = nv ? [...nv.querySelectorAll("a")] : [];
  check("From a card, Next walks that card's list", nexts.length === 1 && nexts[0].getAttribute("title") === ROWS[3].name, nv ? nv.innerHTML : null);

  console.log("\nPrevious and Next from an integration's page");
  const INTEG = { ...JSON.parse(JSON.stringify(payloads.integration)), domain: "alarmdotcom", name: "Alarm.com",
    devices: [ROWS[3], ROWS[1]].map((r) => ({ device_id: r.device_id, name: r.name, watched: true, muted: "", set_aside: "", problem: "", acknowledged: false })) };
  ({ window, root } = await open({ path: `${PREFIX}/integration/alarmdotcom`, answers: { integration: () => JSON.parse(JSON.stringify(INTEG)) } }));
  const integLink = [...root.querySelectorAll("a")].find((a) => a.textContent === ROWS[3].name);
  integLink.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle(); await settle();
  let iv = root.querySelector(".prevnext");
  let ilinks = iv ? [...iv.querySelectorAll("a")] : [];
  check("From an integration's page, Next is that page's next device",
    ilinks.length === 1 && ilinks[0].textContent === "Next \u203a" && ilinks[0].getAttribute("title") === ROWS[1].name, iv ? iv.innerHTML : null);
  ilinks[0].dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle(); await settle();
  iv = root.querySelector(".prevnext");
  ilinks = iv ? [...iv.querySelectorAll("a")] : [];
  check("At that page's last device, Next stops instead of leaving the integration",
    ilinks.length === 1 && ilinks[0].textContent === "\u2039 Previous" && ilinks[0].getAttribute("title") === ROWS[3].name, iv ? iv.innerHTML : null);
  ({ root } = await open({ path: `${PREFIX}/device/${ROWS[1].device_id}?from=${encodeURIComponent("/integration/alarmdotcom")}` }));
  iv = root.querySelector(".prevnext");
  check("Reloaded with that page's list gone, it steps nowhere", iv && iv.querySelectorAll("a").length === 0, iv ? iv.innerHTML : null);

  console.log("\nPrevious and Next from every page that lists devices (rule DASH-07)");
  for (const [slug, base] of [["daily-brief", "/device-sentinel"], ["battery-trends", null], ["signal-trends", null]]) {
    const at = base || `${PREFIX}/${slug}`;
    // A whole house's tabs, so each lists several devices.
    const fleet = JSON.parse(fs.readFileSync(__dirname + "/payloads_fleet.json", "utf8"));
    const fromFleet = Object.fromEntries(["brief", "battery_trends", "signal_trends", "classification", "devices", "problem_list", "status"]
      .filter((k) => k in fleet).map((k) => [k, () => JSON.parse(JSON.stringify(fleet[k]))]));
    // The brief's day with three devices' acts on it.
    fromFleet.brief = () => ({ ...JSON.parse(JSON.stringify(fleet.brief)), events: fleet.devices.rows.slice(0, 3).map((r, i) => ({
      when: `2026-09-25T2${i}:00:00+00:00`, who: r.name, device_id: r.device_id, what: "battery muted, from its device page" })) });
    ({ window, root, panel } = await open({ path: at, states: STATES, answers: fromFleet }));
    const pane = root.querySelector(".pane");
    const devLinks = pane ? [...pane.querySelectorAll("a[href]")].filter((a) => a.getAttribute("href").startsWith(`${PREFIX}/device/`)) : [];
    if (devLinks.length < 1) { check(`${slug}: lists a device to test`, false, devLinks.length); continue; }
    // The list the first link was pressed in: its table, list or card,
    // else the whole page (rule DASH-07).
    const section = devLinks[0].closest("tbody, ul, ol, .kv, article") || pane;
    const inSection = devLinks.filter((a) => section.contains(a));
    const shown = [...new Set(inSection.map((a) => decodeURIComponent(a.getAttribute("href").slice(`${PREFIX}/device/`.length).split("?")[0])))];
    devLinks[0].dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
    await settle(); await settle();
    const key = new URLSearchParams(window.location.search).get("from");
    check(`${slug}: Next walks the devices that page showed, in its order`,
      JSON.stringify((panel._lists || {})[key]) === JSON.stringify(shown), [(panel._lists || {})[key], shown]);
    const nv = root.querySelector(".prevnext");
    const nextLink = nv ? [...nv.querySelectorAll("a")].find((a) => a.textContent.startsWith("Next")) : null;
    const want = shown[shown.indexOf(decodeURIComponent(window.location.pathname.slice(`${PREFIX}/device/`.length))) + 1];
    check(`${slug}: Next names the page's next device`, !want || (nextLink && nextLink.getAttribute("href").includes(encodeURIComponent(want))),
      [nextLink && nextLink.getAttribute("href"), want]);
  }

  console.log("\nThe Daily Brief: Next stays in the table it was pressed in");
  {
    const fleet = JSON.parse(fs.readFileSync(__dirname + "/payloads_fleet.json", "utf8"));
    const rows3 = fleet.devices.rows.slice(0, 4);
    const brief = { ...JSON.parse(JSON.stringify(fleet.brief)),
      now: rows3.slice(0, 2).map((r, i) => ({ uid: `u${i}`, device_id: r.device_id, name: r.name, problem: "Frozen", since: null, seconds: 0, acknowledged: false })),
      events: rows3.slice(2, 4).map((r, i) => ({ when: `2026-09-25T2${i}:00:00+00:00`, who: r.name, device_id: r.device_id, what: "battery muted" })) };
    ({ window, root, panel } = await open({ path: "/device-sentinel", answers: { brief: () => brief, devices: () => JSON.parse(JSON.stringify(fleet.devices)) } }));
    const evLink = [...root.querySelectorAll(".pane a")].find((a) => a.textContent === rows3[2].name);
    if (evLink) evLink.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
    await settle(); await settle();
    const key = new URLSearchParams(window.location.search).get("from");
    check("opened from the events table, its list is that table's", JSON.stringify((panel._lists || {})[key]) === JSON.stringify([rows3[2].device_id, rows3[3].device_id]),
      [(panel._lists || {})[key], Boolean(evLink)]);
  }

  console.log("\nThe Devices tab's Excluded chip keeps its own list");
  {
    const DEV = JSON.parse(JSON.stringify(payloads.devices));
    DEV.excluded = [{ device_id: "ex-1", name: "Excluded One", integration: "test", integration_name: "Test", area: null, how: "device", page: true },
      { device_id: "ex-2", name: "Excluded Two", integration: "test", integration_name: "Test", area: null, how: "device", page: true }];
    ({ window, root, panel } = await open({ path: `${PREFIX}/devices`, answers: { devices: () => JSON.parse(JSON.stringify(DEV)) } }));
    [...root.querySelectorAll(".pane .chips .chip")].find((b) => b.textContent.startsWith("Excluded")).click();
    await settle();
    const exLink = [...root.querySelectorAll(".pane a")].find((a) => a.textContent === "Excluded One");
    check("the Excluded chip lists them", Boolean(exLink), root.querySelector(".pane") && root.querySelector(".pane").textContent.slice(0, 200));
    if (exLink) {
      exLink.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
      await settle(); await settle();
      const xv = root.querySelector(".prevnext");
      const xNext = xv ? [...xv.querySelectorAll("a")].find((a) => a.textContent.startsWith("Next")) : null;
      check("Next steps to the next excluded device", xNext && xNext.getAttribute("href").includes("ex-2"), xv ? xv.innerHTML : null);
    }
  }

  console.log("\nA set-aside device a page shows is stepped to, not over");
  const CLASS = JSON.parse(JSON.stringify(payloads.classification));
  CLASS.rows = [
    { ...CLASS.rows[0], device_id: ROWS[0].device_id, name: ROWS[0].name, watched: true },
    { ...CLASS.rows[0], device_id: "aside-1", name: "Aside Lamp", watched: false, set_aside: "no entities", page: true },
    { ...CLASS.rows[0], device_id: ROWS[1].device_id, name: ROWS[1].name, watched: true },
  ];
  const INTEG2 = { ...JSON.parse(JSON.stringify(payloads.integration)), domain: "test", name: "Test",
    devices: [ROWS[0], { device_id: "aside-1", name: "Aside Lamp" }, ROWS[1]].map((r) => ({ device_id: r.device_id, name: r.name, watched: true, muted: "", set_aside: "", problem: "", acknowledged: false })) };
  ({ window, root, panel } = await open({ path: `${PREFIX}/integration/test`, answers: { classification: () => JSON.parse(JSON.stringify(CLASS)), integration: () => JSON.parse(JSON.stringify(INTEG2)) } }));
  const firstRow = [...root.querySelectorAll(".pane a")].find((a) => a.textContent === ROWS[0].name);
  firstRow.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle(); await settle();
  const sv = root.querySelector(".prevnext");
  const sNext = sv ? [...sv.querySelectorAll("a")].find((a) => a.textContent.startsWith("Next")) : null;
  check("Next goes to the set-aside device the page showed next", sNext && sNext.getAttribute("href").includes("aside-1"), sv ? sv.innerHTML : null);

  console.log("\nAn integration's page: a set-aside device with no page here");
  const INTEG3 = JSON.parse(JSON.stringify(INTEG2));
  INTEG3.devices[1] = { ...INTEG3.devices[1], watched: false, set_aside: "service", page: false };
  ({ window, root, panel } = await open({ path: `${PREFIX}/integration/test`, answers: { classification: () => JSON.parse(JSON.stringify(CLASS)), integration: () => JSON.parse(JSON.stringify(INTEG3)) } }));
  const deadLink = [...root.querySelectorAll(".pane a")].find((a) => a.textContent === "Aside Lamp");
  check("its name opens Home Assistant's own device page", deadLink && deadLink.getAttribute("href") === "/config/devices/device/aside-1", deadLink && deadLink.getAttribute("href"));
  [...root.querySelectorAll(".pane a")].find((a) => a.textContent === ROWS[0].name)
    .dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle(); await settle();
  const dv = root.querySelector(".prevnext");
  const dNext = dv ? [...dv.querySelectorAll("a")].find((a) => a.textContent.startsWith("Next")) : null;
  check("and Next passes it by", dNext && dNext.getAttribute("href").includes(ROWS[1].device_id), dv ? dv.innerHTML : null);

  console.log("\nThe Set aside chip keeps its own list (0.28.8)");
  const CLASS2 = JSON.parse(JSON.stringify(CLASS));
  // Each once watched, so each has a page here (rule DASH-12).
  CLASS2.rows.push({ ...CLASS.rows[0], device_id: "aside-2", name: "Aside Plug", watched: false, set_aside: "service", page: true });
  ({ window, root, panel } = await open({ path: `${PREFIX}/devices`, answers: { classification: () => JSON.parse(JSON.stringify(CLASS2)) } }));
  [...root.querySelectorAll(".pane .chips .chip")].find((b) => b.textContent.startsWith("Set aside")).click();
  await settle();
  const asideLink = [...root.querySelectorAll(".pane tbody a")].find((a) => a.textContent === "Aside Lamp");
  asideLink.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await settle(); await settle();
  const av = root.querySelector(".prevnext");
  const aNext = av ? [...av.querySelectorAll("a")].find((a) => a.textContent.startsWith("Next")) : null;
  check("Next steps to the next set-aside device", aNext && aNext.getAttribute("href").includes("aside-2"), av ? av.innerHTML : null);

  console.log("\nBefore Latest (0.24.9)");
  let r2 = await open({ path: `${PREFIX}/devices` });
  r2.panel._lists = { devices: ["gone-1", ROWS[1].device_id, "gone-2"] };
  r2.window.history.pushState({}, "", `${PREFIX}/device/${ROWS[1].device_id}?from=devices`);
  r2.window.dispatchEvent(new r2.window.Event("location-changed"));
  await settle(); await settle();
  const nav2 = r2.root.querySelector(".prevnext");
  check("A device removed since the list was drawn is stepped over",
    nav2 && [...nav2.querySelectorAll("a")].length === 0 && nav2.textContent === "\u2039 Previous \u00b7 Next \u203a",
    nav2 ? nav2.innerHTML : null);
  ({ root } = await open({ states: { ...STATES, "sensor.bravo_battery": { state: "19.5", attributes: { unit_of_measurement: "%" }, last_changed: "not a date" } } }));
  const level = rowCell(root, "Battery level").textContent;
  check("A time that cannot be read prints no NaN", !/NaN/.test(level) && level.startsWith("19.5%"), level);

  // A cell on Zigbee's raw 0 to 200 scale reads half its state, so a
  // state of "182" with a % unit is 91%, never "182%" (rule BAT-02).
  const rawStates = { ...STATES, "sensor.bravo_battery": { state: "182", attributes: { unit_of_measurement: "%" }, last_changed: new Date().toISOString() } };
  ({ root } = await open({ states: rawStates, tweak: (p) => { p.readings[0].raw_scale = true; } }));
  const raw = rowCell(root, "Battery level").textContent;
  check("A raw-scale battery reads as its percentage alone", raw.startsWith("91% "), raw);
  ({ root } = await open({ states: { ...rawStates, "sensor.bravo_battery": { ...rawStates["sensor.bravo_battery"], state: "181" } },
    tweak: (p) => { p.readings[0].raw_scale = true; } }));
  const odd = rowCell(root, "Battery level").textContent;
  check("An odd raw reading keeps its half point", odd.startsWith("90.5% "), odd);
  ({ root } = await open({ states: rawStates }));
  const plain = rowCell(root, "Battery level").textContent;
  check("A battery not marked raw reads as before", plain.startsWith("182%"), plain);

  // The firmware (rule DEV-15). Advanced shows the version beside
  // Hardware version, and the version opens its history
  // (check_firmware_lines.js).
  console.log("\nThe Firmware row (rule DEV-15)");
  const FIRMWARE = { current: "9.8.7-rc42", history: [
    { version: "1.2.3-old55", since: "2025-10-09T08:53:20+00:00" },
    { version: "9.8.7-rc42", since: "2025-10-20T22:40:00+00:00" }] };
  ({ root } = await open({ tweak: (p) => { Object.assign(p.identity, { hw_version: "2", firmware: FIRMWARE }); } }));
  const fwOrder = labelsOf(root);
  check("Advanced: a Firmware row just after Hardware version",
    fwOrder.indexOf("Firmware") === fwOrder.indexOf("Hardware version") + 1, fwOrder);
  const fw = rowCell(root, "Firmware");
  check("The version now, a link to its history, with when it was first seen", !!fw && !!fw.querySelector("button.linkbtn")
    && fw.querySelector("button.linkbtn").textContent === "9.8.7-rc42" && /^9\.8\.7-rc42, first seen .*\d{1,2}:\d\d/.test(fw.textContent)
    && !fw.textContent.includes("1.2.3-old55"), fw && fw.textContent);
  ({ root } = await open({ tweak: (p) => { p.identity.firmware = { current: "2.0", history: [] }; } }));
  check("A version with no history yet: the version alone", !!rowCell(root, "Firmware")
    && rowCell(root, "Firmware").textContent === "2.0" && !rowCell(root, "Firmware").querySelector("button"),
    rowCell(root, "Firmware") && rowCell(root, "Firmware").innerHTML);
  ({ root } = await open({ tweak: (p) => { p.identity.firmware = { current: "1.00.69",
    history: [{ version: "1.00.69", since: "2025-09-25T15:39:00+00:00" }] }; } }));
  const one = rowCell(root, "Firmware");
  check("One version: one line with when it was first seen, and nothing to open", !!one && /^1\.00\.69, first seen .*\d{1,2}:\d\d/.test(one.textContent)
    && !one.querySelector("button") && one.textContent.split("1.00.69").length === 2, one && one.textContent);
  ({ root } = await open({ tweak: (p) => { p.identity.firmware = { current: "1.00.70",
    history: [{ version: "1.00.69", since: "2025-09-25T15:39:00+00:00" }] }; } }));
  check("One version in the history that is not the current one: its history opens", !!rowCell(root, "Firmware")
    && !!rowCell(root, "Firmware").querySelector("button.linkbtn") && rowCell(root, "Firmware").textContent === "1.00.70",
    rowCell(root, "Firmware") && rowCell(root, "Firmware").textContent);
  ({ root } = await open({ tweak: (p) => { p.identity.firmware = null; } }));
  check("No firmware known and nothing updated: no row", rowCell(root, "Firmware") === null, labelsOf(root));
  ({ root } = await open({ tweak: (p) => { p.identity.firmware = null;
    p.updates = [{ name: "Zigbee2MQTT", own: false, from: "2.14.0", to: "2.14.4", at: "2025-10-20T22:40:00+00:00", day: "2025-10-20" }]; } }));
  const none = rowCell(root, "Firmware");
  check("No firmware known, its coordinator updated: the row opens those updates", !!none && none.textContent === "Not known"
    && !!none.querySelector("button.linkbtn"), none && none.innerHTML);
  none.querySelector("button.linkbtn").click();
  const box = root.querySelector("dialog.history");
  check("The history says the device gives no version, and lists the update", !!box && box.textContent.includes("does not give its own version")
    && box.querySelectorAll("tbody tr").length === 1 && box.textContent.includes("2.14.4"), box && box.textContent);

  // Headings in Title Case, book-title style (rule GEN-06).
  console.log("\nSection headings (rule GEN-06)");
  ({ root } = await open());
  const heads = [...root.querySelectorAll("h3.section")].map((h) => h.textContent);
  check("Its Rhythm and Gaps, Last 14 Days, in Title Case", heads.includes("Its Rhythm") && heads.includes("Gaps, Last 14 Days")
    && !heads.includes("Its rhythm") && !heads.includes("Gaps, last 14 days"), heads);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
