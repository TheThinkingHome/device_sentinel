// File: tools/panel_checks/check_recommendations.js, Version: 0.33.13 (2026-12-31)
// Panel checks: the Recommendations tab. Its opening line counts the
// rows and lines not ticked, as the tab and the button do, says they
// help Device Sentinel run better and that none is required, singles
// out no card, and reads "Nothing new to recommend." with the acknowledged cards counted at zero
// (rule REC-01). It also checks the Slow Reporting Devices card (rule
// REC-06), the switched-off cards' Turn on chips (rule REC-05), a tick
// on each row and each written line (rule REC-07), the counts on the
// tab, the top-band button and each card's title (rule REC-08), and a
// card and the page staying put after a tick or an answer (rule REC-11).
// Run with: LC_ALL=en_US.UTF-8 node check_recommendations.js [path/to/panel.js]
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
        // page.rhythm, under the same names as the figures: the
        // real page carries them, and they must blank neither chart.
        const { gaps, set_aside, ...figures } = JSON.parse(JSON.stringify(BOTH));
        page.rhythm = { ...page.rhythm, gaps, set_aside, rules: figures,
          trimmed: Array(87).fill(null), lognormal: Array(87).fill(null), daily: Array(87).fill(3600) };
        page.status.rule = "40-Day Log-Normal Percentile";
        page.status.window = 2 * HOUR;
        tweak(page);
        return page;
      }
      if (kind === "device_choices") return { areas: [{ id: "porch", name: "Porch" }, { id: "hall", name: "Hall" }], labels: [] };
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

(async () => {
  console.log("\nThe Recommendations tab's opening line");
  const { root } = await open({ path: `${PREFIX}/recommendations` });
  const first = root.querySelector("p");
  const count = (payloads.recommendations.lines || []).length + (payloads.recommendations.devices || []).length;
  const word = count === 1 ? "recommendation" : "recommendations";
  check("It says they help it run better and none is required",
    !!first && first.textContent === `${count} ${word} to help Device Sentinel run better. None of them is required.`, first && first.textContent);
  check("Nothing says one matters more than another", !/most important/.test(root.textContent));

  // Slow Reporting Devices (rule REC-06): each device with a Mute
  // freeze chip that calls the same mute the device page does, and the
  // list refreshed afterwards.
  console.log("\nThe Slow Reporting Devices card");
  const SLOW = {
    kind: "slow", title: "Slow Reporting Devices",
    body: "These devices go quiet for long periods. They are often devices that sleep until a person triggers or interacts with them. Because these devices do not report on a rhythm, Device Sentinel has trouble accurately reporting a frozen verdict. Often a freeze verdict for this device is noise and the best practice is to mute it. Device Sentinel will still report when it becomes unavailable or its battery runs low.",
    devices: [{ device_id: ROWS[0].device_id, name: "Guest Lamp", area: "Guest Bedroom" }, { device_id: ROWS[1].device_id, name: "Porch Button", area: null }],
  };
  let muted = [];
  let served = 0;
  const slow = await open({ path: `${PREFIX}/recommendations?open=slow`, answers: {
    recommendations: () => {
      served += 1;
      const base = JSON.parse(JSON.stringify(payloads.recommendations));
      const card = JSON.parse(JSON.stringify(SLOW));
      card.devices = card.devices.filter((row) => !muted.includes(row.device_id));
      base.devices = (base.devices || []).concat(card.devices.length ? [card] : []);
      return base;
    },
    device_mute: (message) => { muted.push(message.device_id); return {}; },
  } });
  const card = [...slow.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "slow");
  check("The card is drawn with James's title", !!card && card.querySelector("h3").textContent === "Slow Reporting Devices (2)",
    card && card.querySelector("h3").textContent);
  check("Its body is James's text, word for word", !!card && card.querySelector("p").textContent === SLOW.body);
  check("It opens on its list when the address asks for it", !!card && card.querySelector("details").hasAttribute("open"));
  const rows = card ? [...card.querySelectorAll("tbody tr")] : [];
  // An area nobody set reads "Not Set", which sets it there (rule DASH-04).
  check("Each device has a row with its area or Not Set, a link", rows.length === 2
    && rows[0].children[1].textContent === "Guest Bedroom" && rows[1].children[1].textContent === "Not Set"
    && Boolean(rows[1].children[1].querySelector("button.linkbtn")), rows.map((r) => r.textContent));
  const chip = rows[0] && rows[0].querySelector("button.chip");
  check("Each row offers Mute freeze", !!chip && chip.textContent === "Mute freeze", chip && chip.textContent);
  chip.click();
  await settle(); await settle(); await settle();
  const muteCall = slow.calls.find((c) => c.type === "device_sentinel/device_mute");
  check("The chip mutes freeze for that device, and nothing else",
    !!muteCall && muteCall.device_id === ROWS[0].device_id && muteCall.kind === "freeze" && muteCall.on === true, muteCall);
  check("The brief will say it came from the Recommendations tab", !!muteCall && muteCall.source === "recommendations", muteCall);
  const after = [...slow.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "slow");
  check("The list is fetched again and the muted device leaves the card",
    served >= 2 && !!after && after.querySelectorAll("tbody tr").length === 1
    && after.querySelector("tbody tr").textContent.includes("Porch Button"), after && after.textContent);
  const count2 = (payloads.recommendations.lines || []).length + (payloads.recommendations.devices || []).length + 1;
  check("The opening line counts the new card", slow.root.querySelector("p").textContent.startsWith(`${count2} recommendations`),
    slow.root.querySelector("p").textContent);

  // Devices That Have Never Reported (rule REC-15): Exclude on
  // each row, said to come from the Recommendations tab.
  console.log("\nThe Devices That Have Never Reported card (0.30.13)");
  const NEVER = { kind: "never_reported", title: "Devices That Have Never Reported",
    body: "These devices have not sent a single report in 14 days or more.",
    devices: [{ device_id: ROWS[0].device_id, name: "Old Remote", area: "Hall" }] };
  const never = await open({ path: `${PREFIX}/recommendations?open=never_reported`, answers: {
    recommendations: () => {
      const base = JSON.parse(JSON.stringify(payloads.recommendations));
      base.devices = (base.devices || []).concat([JSON.parse(JSON.stringify(NEVER))]);
      return base;
    },
    device_exclude: () => ({}),
  } });
  const neverCard = [...never.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "never_reported");
  const neverChip = neverCard && [...neverCard.querySelectorAll("tbody button.chip")].find((b) => b.textContent === "Exclude");
  check("Each row offers Exclude", Boolean(neverChip));
  if (neverChip) { neverChip.click(); await settle(); await settle(); await settle(); }
  const excludeCall = never.calls.find((c) => c.type === "device_sentinel/device_exclude");
  check("Exclude excludes that device, from the Recommendations tab",
    !!excludeCall && excludeCall.device_id === ROWS[0].device_id && excludeCall.on === true && excludeCall.source === "recommendations", excludeCall);

  // Acknowledgment and the count (rules REC-07, REC-08).
  console.log("\nTicks, the count and the Active Recommendations button");
  let ticks = { line: false, [ROWS[0].device_id]: false };
  const OFF = {
    kind: "battery_off", title: "Battery Sensor Switched Off", simple: true, active: 1,
    body: "2 devices have a battery sensor that is switched off.",
    devices: [
      { device_id: ROWS[0].device_id, name: "Hall Motion", area: "Hall", acknowledged: false },
      { device_id: ROWS[1].device_id, name: "Shed Leak", area: null, acknowledged: true, by_user: true },
    ],
  };
  const LINE = { key: "no_target", text: "Notifications Recipient Not Set: no target is set.", simple: true, acknowledged: false };
  const recs = () => {
    const card = JSON.parse(JSON.stringify(OFF));
    card.devices[0].acknowledged = ticks[ROWS[0].device_id];
    return { lines: [{ ...LINE, acknowledged: ticks.line }], devices: [card], closing: "", power: {}, types: { choices: [], other: "Other" } };
  };
  const acks = await open({ path: `${PREFIX}/recommendations`, answers: {
    recommendations: recs,
    recommendation_ack: (message) => {
      if (message.line) ticks.line = message.on; else ticks[message.device_id] = message.on;
      return {};
    },
  } });
  const tabLabel = () => [...acks.root.querySelectorAll(".tab")].map((t) => t.textContent).find((t) => t.startsWith("Recommendations"));
  const band = () => acks.root.querySelector("button.active-recs");
  check("The tab counts what is not acknowledged: one device and one line", tabLabel() === "Recommendations (2)", tabLabel());
  check("The top band carries Active Recommendations (2), shown", !!band() && !band().hidden && band().textContent === "Active Recommendations (2)",
    band() && band().textContent);
  const titleOf = (kind) => {
    const art = [...acks.root.querySelectorAll("article.rec")].find((a) => (kind ? a.dataset.kind === kind : !a.dataset.kind));
    return art && art.querySelector("h3") ? art.querySelector("h3").textContent : null;
  };
  check("A card's title counts its rows not ticked", titleOf("battery_off") === "Battery Sensor Switched Off (1)", titleOf("battery_off"));
  check("A written line's title carries no number", titleOf(null) === "Notifications Recipient Not Set", titleOf(null));
  check("No Enable button is left in the top band", !/Enable (Signals|Last Seen|Battery)/.test(acks.root.querySelector(".actions").textContent));
  const offCard = [...acks.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "battery_off");
  const offRows = offCard ? [...offCard.querySelectorAll("tbody tr")] : [];
  check("A sensor its person switched off is shown ticked and faded", offRows[1] && offRows[1].classList.contains("acked")
    && offRows[1].querySelector('input[type="checkbox"]').checked);
  const turnOn = offRows[0] && offRows[0].querySelector("button.chip");
  // Named for what it reports (rule REC-05).
  check("Each row offers Turn on its battery percentage sensor", !!turnOn && turnOn.textContent === "Turn on its battery percentage sensor", turnOn && turnOn.textContent);
  turnOn.click();
  await settle(); await settle();
  const turnCall = acks.calls.find((c) => c.type === "device_sentinel/device_turn_on");
  check("Turn on asks for this device's battery sensor alone", !!turnCall && turnCall.kind === "battery" && turnCall.device_id === ROWS[0].device_id, turnCall);
  const box = [...acks.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "battery_off")
    .querySelector("tbody tr").querySelector('input[type="checkbox"]');
  box.checked = true;
  box.dispatchEvent(new acks.window.Event("change"));
  await settle(); await settle();
  const ackCall = acks.calls.find((c) => c.type === "device_sentinel/recommendation_ack");
  check("A tick names the card and the device", !!ackCall && ackCall.kind === "battery_off" && ackCall.device_id === ROWS[0].device_id && ackCall.on === true, ackCall);
  check("The tab then counts one", tabLabel() === "Recommendations (1)", tabLabel());
  // Every row ticked closes the card: it leaves Open (rule REC-08), and
  // All shows it as before.
  // It stays where it is while the person works, and leaves Open once
  // the chip is pressed again (rule REC-11).
  const recChip = (start) => [...acks.root.querySelectorAll(".pane .chips button.chip")].find((c) => c.textContent.startsWith(start));
  check("With every row ticked the card stays in place while the person works", titleOf("battery_off") === "Battery Sensor Switched Off", titleOf("battery_off"));
  recChip("Open").click();
  await settle();
  check("Pressing Open again leaves it out", titleOf("battery_off") === null, titleOf("battery_off"));
  recChip("All").click();
  await settle();
  check("With every row ticked the card's title has no number", titleOf("battery_off") === "Battery Sensor Switched Off", titleOf("battery_off"));
  const lineBox = acks.root.querySelector("article.rec:not([data-kind]) input[type=checkbox]");
  lineBox.checked = true;
  lineBox.dispatchEvent(new acks.window.Event("change"));
  await settle(); await settle();
  const lineCall = acks.calls.filter((c) => c.type === "device_sentinel/recommendation_ack").pop();
  check("A written line is ticked by its key", !!lineCall && lineCall.line === "no_target" && lineCall.on === true, lineCall);
  check("With everything ticked the tab reads plain", tabLabel() === "Recommendations", tabLabel());
  check("And the button hides", !!band() && band().hidden);
  const undo = [...acks.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "battery_off")
    .querySelector("tbody tr").querySelector('input[type="checkbox"]');
  undo.checked = false;
  undo.dispatchEvent(new acks.window.Event("change"));
  await settle(); await settle();
  check("A tick can be taken back, and counts again", tabLabel() === "Recommendations (1)", tabLabel());
  check("And the card's title counts it again", titleOf("battery_off") === "Battery Sensor Switched Off (1)", titleOf("battery_off"));

  console.log("\nBattery Voltage Switched Off (0.27.3)");
  // Shown in Simple too (rule REC-09, SIMPLE_CARDS).
  const VOLT = { kind: "voltage_off", title: "Battery Voltage Switched Off", simple: true, active: 1,
    body: "1 device has a battery voltage sensor that is switched off.",
    devices: [{ device_id: ROWS[0].device_id, name: "Hall Motion", area: "Hall", acknowledged: false }] };
  const volt = await open({ path: `${PREFIX}/recommendations`, answers: {
    recommendations: () => ({ lines: [], devices: [JSON.parse(JSON.stringify(VOLT))], closing: "", power: {}, types: { choices: [], other: "Other" } }),
  } });
  const voltCard = [...volt.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "voltage_off");
  const voltChip = voltCard && voltCard.querySelector("tbody tr button.chip");
  check("Its row offers Turn on its battery voltage sensor", !!voltChip && voltChip.textContent === "Turn on its battery voltage sensor", voltChip && voltChip.textContent);
  if (voltChip) voltChip.click();
  await settle(); await settle();
  const voltCall = volt.calls.find((c) => c.type === "device_sentinel/device_turn_on");
  check("It asks for this device's voltage sensor alone", !!voltCall && voltCall.kind === "voltage" && voltCall.device_id === ROWS[0].device_id, voltCall);
  // Where it was pressed, so the log says so (rule BRIEF-07).
  check("It says it was pressed on the Recommendations tab", !!voltCall && voltCall.source === "recommendations", voltCall);
  check("Its row can be ticked", !!(voltCard && voltCard.querySelector('tbody tr input[type="checkbox"]')));

  console.log("\nA line answered in Zigbee2MQTT");
  const inZ2m = await open({ path: `${PREFIX}/recommendations`, answers: {
    recommendations: () => ({ lines: [
      { key: "z2m_log_level:z2m", text: "Zigbee2MQTT's Log Level Is Too Low for Network Health: it is set to \"warning\".", network: "z2m", acknowledged: false, simple: true, rank: 1 },
      { key: "internet_source", text: "Internet Outages Can't Be Detected: nothing says so.", acknowledged: false, simple: true, rank: 0 },
    ], devices: [], closing: "", power: {}, types: { choices: [], other: "Other" } }),
  } });
  const [netCard, z2mCard] = [...inZ2m.root.querySelectorAll("article.rec")];
  check("opens that network's page", z2mCard.querySelector("a").textContent === "Open Zigbee2MQTT's page"
    && z2mCard.querySelector("a").getAttribute("href").endsWith("/network/z2m?from=recommendations"), z2mCard.innerHTML.slice(0, 400));
  check("and any other, Device Sentinel's settings", netCard.querySelector("a").textContent === "Open Device Sentinel settings");

  console.log("\nA card stays open after an answer");
  ticks = { line: false, [ROWS[0].device_id]: false };
  const SLOW_CARD = { kind: "slow", title: "Slow Reporting Devices", simple: true, active: 1, body: "One device.",
    devices: [{ device_id: ROWS[2].device_id, name: "Garage Door", area: "Garage", acknowledged: false }] };
  const stay = await open({ path: `${PREFIX}/recommendations?open=battery_off`, answers: {
    recommendations: () => { const r = recs(); r.devices.push(JSON.parse(JSON.stringify(SLOW_CARD))); return r; },
    recommendation_ack: (message) => { if (message.line) ticks.line = message.on; else ticks[message.device_id] = message.on; return {}; },
  } });
  const cardOf = (kind) => [...stay.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === kind);
  const isOpen = (kind) => cardOf(kind).querySelector("details").hasAttribute("open");
  // The page's scroll, kept by the host here; a redraw that moved it
  // is what the browser does when the tab is rebuilt.
  let top = 0;
  Object.defineProperty(stay.panel, "scrollTop", { configurable: true, get: () => top, set: (v) => { top = v; } });
  const pane = stay.root.querySelector(".pane");
  const replace = pane.replaceChildren.bind(pane);
  pane.replaceChildren = (...nodes) => { top = 0; replace(...nodes); };
  let scrolled = 0;
  stay.window.Element.prototype.scrollIntoView = function () { scrolled += 1; };
  await stay.panel._refresh(); await settle();
  check("The address opens its card", isOpen("battery_off") && !isOpen("slow"));
  const scrolledFirst = scrolled;
  top = 640;
  const tick = cardOf("battery_off").querySelector("tbody tr input[type=checkbox]");
  tick.checked = true;
  tick.dispatchEvent(new stay.window.Event("change"));
  await settle(); await settle();
  check("A tick leaves the card open", isOpen("battery_off"));
  check("And the page where it was", top === 640, top);
  check("The address's card is scrolled to once, not at each answer", scrolled === scrolledFirst, [scrolledFirst, scrolled]);
  cardOf("battery_off").querySelector("button.chip").click();
  await settle(); await settle();
  check("An action leaves the card open", isOpen("battery_off"));
  const slowDetails = cardOf("slow").querySelector("details");
  slowDetails.open = true;
  slowDetails.dispatchEvent(new stay.window.Event("toggle"));
  cardOf("slow").querySelector("button.chip").click();
  await settle(); await settle();
  check("A card the person opened stays open after its own action", isOpen("slow") && isOpen("battery_off"));
  const offDetails = cardOf("battery_off").querySelector("details");
  offDetails.open = false;
  offDetails.dispatchEvent(new stay.window.Event("toggle"));
  const again = cardOf("battery_off").querySelector("tbody tr input[type=checkbox]");
  again.checked = false;
  again.dispatchEvent(new stay.window.Event("change"));
  await settle(); await settle();
  check("A card the person closed stays closed", !isOpen("battery_off") && isOpen("slow"));
  check("Nothing is kept in the browser", stay.window.localStorage.length === 0 && stay.window.sessionStorage.length === 0);

  console.log("\nThe Daily Brief tab's line");
  ticks = { line: false, [ROWS[0].device_id]: false };
  const brief = await open({ path: PREFIX, answers: { recommendations: recs } });
  const recLine = brief.root.querySelector("p.recline");
  check("It opens with the count and a link to the tab", !!recLine && recLine.textContent === "2 active recommendations on the Recommendations tab."
    && !!recLine.querySelector("a"), recLine && recLine.textContent);
  ticks = { line: true, [ROWS[0].device_id]: true };
  const quiet = await open({ path: PREFIX, answers: { recommendations: recs } });
  check("With nothing active it says nothing", quiet.root.querySelector("p.recline") === null);

  // The opening line, the tab and the button agree (rule REC-08): they
  // count cards, so the line and one card of five devices read two.
  console.log("\nThe opening line counts what the tab counts (REC-01)");
  const FIVE = {
    kind: "battery_off", title: "Battery Sensor Switched Off", simple: true, active: 5,
    body: "5 devices have a battery sensor that is switched off.",
    devices: [0, 1, 2, 3, 4].map((i) => ({ device_id: `five${i}`, name: `Device ${i}`, area: null, acknowledged: false })),
  };
  let fiveTicked = 0;
  const fiveRecs = () => {
    const card = JSON.parse(JSON.stringify(FIVE));
    card.devices.forEach((d, i) => { d.acknowledged = i < fiveTicked; });
    return { lines: [{ ...LINE, acknowledged: fiveTicked > 0 }], devices: [card], closing: "", power: {}, types: { choices: [], other: "Other" } };
  };
  const agree = async (ticked, words, tabWords, bandWords) => {
    fiveTicked = ticked;
    const v = await open({ path: `${PREFIX}/recommendations`, answers: { recommendations: fiveRecs } });
    const opening = v.root.querySelector(".pane p").textContent;
    const tabNow = [...v.root.querySelectorAll(".tab")].map((t) => t.textContent).find((t) => t.startsWith("Recommendations"));
    const bandNow = v.root.querySelector("button.active-recs");
    check(`${ticked} of 5 rows and the line ticked: opening, tab and button agree`,
      opening === words && tabNow === tabWords && (bandWords === null ? bandNow.hidden : !bandNow.hidden && bandNow.textContent === bandWords),
      [opening, tabNow, bandNow && bandNow.textContent]);
    return v;
  };
  await agree(0, "2 recommendations to help Device Sentinel run better. None of them is required.", "Recommendations (2)", "Active Recommendations (2)");
  await agree(4, "1 recommendation to help Device Sentinel run better. None of them is required.", "Recommendations (1)", "Active Recommendations (1)");
  const done = await agree(5, "Nothing new to recommend.", "Recommendations", null);
  [...done.root.querySelectorAll(".pane .chips button.chip")].find((c) => c.textContent.startsWith("Closed")).click();
  await settle();
  check("Every row ticked: the card is under Closed, to untick", !!done.root.querySelector('article.rec[data-kind="battery_off"]'));

  // Every card is answered in its own rows (rule REC-04): the area, the
  // name and the model's type, each saved from the Recommendations tab.
  console.log("\nArea, name and model type, set in the list");
  const AREA = { kind: "area", title: "No Area Assigned", body: "1 device has no area.",
    devices: [{ device_id: ROWS[0].device_id, name: "Porch Light", area: null, acknowledged: false }] };
  const NAMES = { kind: "names", title: "Devices Sharing A Name", body: "2 devices share a name with another.",
    devices: [{ device_id: ROWS[0].device_id, name: "Lamp", area: "Hall", acknowledged: false },
      { device_id: ROWS[1].device_id, name: "Lamp", area: "Porch", acknowledged: false }] };
  const MIXED = { kind: "mixed_types", title: "Model With More Than One Type", body: "1 model has devices of more than one type.",
    devices: [{ device_id: ROWS[2].device_id, name: "Plug Desk", area: "Hall", model: "IKEA Tretakt", type: "Switch", acknowledged: false }] };
  const threeRecs = () => ({ lines: [], devices: [AREA, NAMES, MIXED], closing: "", power: {},
    types: { choices: ["Switch", "Plug"], other: "Other" } });
  const three = await open({ path: `${PREFIX}/recommendations?open=area`, answers: {
    recommendations: threeRecs,
    device_rename: (m) => {
      if (!m.confirm && m.name === "Lamp") { const e = new Error("Another device is already named Lamp (in the Porch)."); e.code = "name_in_use"; throw e; }
      return {};
    },
  } });
  const threeCard = (kind) => [...three.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === kind);
  for (const kind of ["area", "names", "mixed_types"]) {
    const d = threeCard(kind) && threeCard(kind).querySelector("details");
    if (d && !d.open) { d.open = true; }
  }
  await settle();
  const areaRow = threeCard("area").querySelector("tbody tr");
  const areaSelect = areaRow && areaRow.querySelector('select[aria-label="Which area"]');
  check("No Area Assigned: each row has the area chooser, from Home Assistant's areas",
    Boolean(areaSelect) && [...areaSelect.options].map((o) => o.textContent).join("|") === "Choose…|Porch|Hall",
    areaRow && areaRow.innerHTML.slice(0, 400));
  check("No Area Assigned: its AREA column reads Not Set, with nothing more to press there",
    areaRow && areaRow.children[2].textContent === "Not Set" && !areaRow.children[2].querySelector("button"));
  areaSelect.value = "porch"; areaSelect.dispatchEvent(new three.window.Event("change"));
  [...areaRow.querySelectorAll("button")].find((b) => b.textContent === "Save").click();
  await settle(); await settle();
  const areaCall = three.calls.find((c) => c.type === "device_sentinel/device_area");
  check("Save moves the device to the area, from the Recommendations tab",
    areaCall && areaCall.device_id === ROWS[0].device_id && areaCall.area_id === "porch" && areaCall.source === "recommendations", areaCall);
  const afterArea = three.calls.slice(three.calls.indexOf(areaCall)).map((c) => c.type);
  check("and the dashboard reads everything again, so the other tabs show it (rule DASH-11)",
    afterArea.includes("device_sentinel/devices") && afterArea.includes("device_sentinel/problem_list"), afterArea);

  const nameRow = threeCard("names").querySelector("tbody tr");
  const nameBox = nameRow && nameRow.querySelector("input.actinput");
  check("Devices Sharing A Name: each row has a name box with the name", Boolean(nameBox) && nameBox.value === "Lamp");
  [...nameRow.querySelectorAll("button")].find((b) => b.textContent === "Save").click();
  await settle(); await settle();
  check("A name another device shows is held, with Save anyway",
    /Another device is already named Lamp/.test(nameRow.textContent) && [...nameRow.querySelectorAll("button")].some((b) => b.textContent === "Save anyway"),
    nameRow.textContent);
  nameBox.value = "Lamp Hall";
  [...nameRow.querySelectorAll("button")].find((b) => b.textContent === "Save").click();
  await settle(); await settle();
  const renamed = three.calls.filter((c) => c.type === "device_sentinel/device_rename").pop();
  check("Save renames the device, from the Recommendations tab",
    renamed && renamed.name === "Lamp Hall" && renamed.confirm === false && renamed.source === "recommendations", renamed);

  const mixedRow = threeCard("mixed_types").querySelector("tbody tr");
  const mixedSelect = mixedRow && mixedRow.querySelector('select[aria-label="What this device is"]');
  check("Model With More Than One Type: the model and its type now, then the type picker",
    /IKEA Tretakt: Switch/.test(mixedRow.textContent) && Boolean(mixedSelect), mixedRow && mixedRow.textContent);
  mixedSelect.value = "Plug"; mixedSelect.dispatchEvent(new three.window.Event("change"));
  [...mixedRow.querySelectorAll("button")].find((b) => b.textContent === "Save").click();
  await settle(); await settle();
  const typed = three.calls.find((c) => c.type === "device_sentinel/device_type");
  check("Save sets the type, for the whole model, from the Recommendations tab",
    typed && typed.device_id === ROWS[2].device_id && typed.choice === "Plug" && typed.source === "recommendations", typed);

  // A move that would leave the device reading as another of its name is
  // held for a yes, as on its page (rule DASH-10).
  console.log("\nNo Area Assigned: a move that would share a name");
  const clash = await open({ path: `${PREFIX}/recommendations?open=area`, answers: {
    recommendations: threeRecs,
    device_area: (m) => {
      if (!m.confirm) { const e = new Error("Another device is already named Porch Light (in the Porch)."); e.code = "name_in_use"; throw e; }
      return {};
    },
  } });
  const clashCard = [...clash.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "area");
  const clashDetails = clashCard && clashCard.querySelector("details");
  if (clashDetails && !clashDetails.open) clashDetails.open = true;
  await settle();
  const clashRow = clashCard.querySelector("tbody tr");
  const clashSelect = clashRow.querySelector('select[aria-label="Which area"]');
  clashSelect.value = "porch"; clashSelect.dispatchEvent(new clash.window.Event("change"));
  [...clashRow.querySelectorAll("button")].find((b) => b.textContent === "Save").click();
  await settle(); await settle();
  const anyway = [...clashCard.querySelectorAll("button")].find((b) => b.textContent === "Save anyway");
  check("A move that would share a name is held, with Save anyway",
    /Another device is already named Porch Light \(in the Porch\)/.test(clashCard.textContent) && Boolean(anyway),
    clashCard.textContent.slice(0, 300));
  if (anyway) { anyway.click(); await settle(); await settle(); }
  const yes = clash.calls.filter((c) => c.type === "device_sentinel/device_area").pop();
  check("Save anyway sends the same move with a yes",
    yes && yes.area_id === "porch" && yes.confirm === true && yes.source === "recommendations", yes);

  console.log("\nA battery device Zigbee2MQTT treats as mains-powered (rule REC-17)");
  const mains = await open({ path: `${PREFIX}/recommendations?open=called_mains`, answers: { recommendations: () => ({ ...threeRecs(), devices: [{
    kind: "called_mains", title: "Battery Devices Zigbee2MQTT Treats as Mains-Powered", body: "Press Reconfigure.", simple: true, rank: 1, active: 1, card_acknowledged: false,
    devices: [{ device_id: "tilt", name: "Tilt Shed", area: "Shed", own_name: "Tilt Shed", acknowledged: false, detail: "12 short drop-outs in 7 days." }] }] }) } });
  const mainsCard = [...mains.root.querySelectorAll("article.rec")].find((a) => a.dataset.kind === "called_mains");
  check("Its row says how often it dropped out, with a tick and nothing to press", mainsCard && mainsCard.textContent.includes("12 short drop-outs in 7 days.")
    && mainsCard.querySelectorAll("tbody button.chip").length === 0 && mainsCard.querySelectorAll(".ack input").length >= 1, mainsCard && mainsCard.textContent);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
