// File: tools/panel_checks/check_network_health.js, Version: 0.33.11 (2026-12-30)
// Panel checks: Network Health and Most Messages Lost on a network's page
// (rule STACK-28).
// Run with: LC_ALL=en_US.UTF-8 node check_network_health.js [path/to/panel.js]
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

// Ten days, the sixth with nothing heard, and today.
const DAYS = Array.from({ length: 10 }, (_, i) => ({
  day: dayAgo(9 - i), heard: i !== 5, answered: i === 5 ? 0 : 900 + i, unanswered: i === 5 ? 0 : i * 10,
  lost_from: i === 5 ? 0 : i, lost_to: i === 8 ? 2 : 0, not_collected: i === 5 ? 0 : 3 * i, commands_failed: i === 8 ? 2 : 0, no_ping: 0, sent_again: 0, air_busy: 0,
}));
// The same days with the coordinator's messages sent again, and the air
// busy a few times a day.
const RADIO = DAYS.map((d, i) => ({ ...d, sent_again: d.heard ? 200 + i * 20 : 0, air_busy: d.heard ? 4 : 0 }));
const health = (more = {}) => ({ days: DAYS, hardest: [
  { device_id: DEVICE, name: "Leak Sensor", lost_from: 1240, lost_to: 12, not_collected: 7, no_ping: 0, commands_failed: 0 },
  { device_id: "gone", name: "Plug", lost_from: 3, lost_to: 0, not_collected: 0, no_ping: 0, commands_failed: 0 }],
  hardest_days: 7, updates: [], log_level: null, radio: true, routes: true, since: at(9), ...more });
const withHealth = (value) => ({ network: (page) => ({ ...page, key: "z2m", health: value, routes: null }) });
const page = (value) => open(`${PREFIX}/network/z2m`, withHealth(value));
const card = (root) => root.querySelector(".healthcard");

(async () => {
  {
    const { root } = await page(null);
    check("nothing shows where Network Health is not ticked", !card(root) && !text(root).includes("Most Messages Lost"));
  }
  {
    const { root, window } = await page(health());
    const box = card(root);
    check("the card shows", Boolean(box) && box.textContent.includes("Network Health"));
    
    check("today in a sentence", /Today so far: 9% of the coordinator's messages got no answer\. 9 messages from a device were lost on the way\. 27 messages were never collected\./.test(box.textContent), box.querySelector(".healthday").textContent);
    const charts = [...box.querySelectorAll("svg[role=img]")];
    check("two charts", charts.length === 2, charts.length);
    check("a bar for each day with a share, none for a day at 0 or not heard", charts[0].querySelectorAll(".unansweredbar").length === 8, charts[0].querySelectorAll(".unansweredbar").length);
    check("the scale in percent", [...charts[0].querySelectorAll("text.axis")].some((t) => /^\d+%$/.test(t.textContent)));
    check("messages lost each way and messages not collected stacked", charts[1].querySelectorAll(".frombar").length === 8 && charts[1].querySelectorAll(".tobar").length === 1 && charts[1].querySelectorAll(".heldbar").length === 8);
    const pick = (i) => charts[1].querySelectorAll(".daycolumn")[i].dispatchEvent(new window.Event("mouseenter"));
    pick(5);
    check("a day with nothing heard says so", box.querySelector(".healthday").textContent.endsWith("nothing was heard from Zigbee2MQTT."), box.querySelector(".healthday").textContent);
    pick(1);
    check("one of each in the singular", /1 message from a device was lost on the way\. 3 messages were never collected\./.test(box.querySelector(".healthday").textContent), box.querySelector(".healthday").textContent);
    pick(8);
    check("both ways in one sentence", box.querySelector(".healthday").textContent.includes("8 messages from a device and 2 to a device were lost on the way."), box.querySelector(".healthday").textContent);
    pick(0);
    check("a day with no message lost says so", /0% of the coordinator's messages got no answer\. No message was lost on the way\.$/.test(box.querySelector(".healthday").textContent), box.querySelector(".healthday").textContent);
    check("both charts light the day pointed at", new Set(charts.map((c) => c.querySelector(".dayband").getAttribute("x"))).size === 1 && charts.every((c) => c.querySelector(".dayband").getAttribute("opacity") === "1"));
    check("when counting began, while it is under two weeks", box.textContent.includes("Counted since"));
    const table = root.querySelector("table.hardest");
    check("Most Messages Lost, its two devices", text(root).includes("Most Messages Lost (2)") && table.querySelectorAll("tbody tr").length === 2);
    check("only the columns with a number", [...table.querySelectorAll("th")].map((c) => c.textContent).join("|") === "DEVICE|LOST FROM IT|LOST TO IT|NOT COLLECTED", [...table.querySelectorAll("th")].map((c) => c.textContent));
    check("thousands with a comma", table.textContent.includes("1,240"));
    check("a device's name opens its page", table.querySelector("a[href*='/device/']") !== null);
    check("no stray words", !/undefined|NaN|null/.test(text(root)));
  }
  {
    const { root } = await page(health({ updates: [{ day: dayAgo(2), at: at(2), old: "2.10", new: "2.11", what: "zigbee2mqtt", name: "Zigbee2MQTT", from: "2.10", to: "2.11" }] }));
    check("an update of the coordinator or Zigbee2MQTT is marked on both charts", card(root).textContent.includes("its coordinator or Zigbee2MQTT was updated"));
  }
  {
    const { root } = await page(health({ radio: false, log_level: "warning", log_words: "It leaves out the messages that got no answer." }));
    const note = root.querySelector(".lognote");
    check("a log level that hides it is named, with where to change it", note && note.textContent
      === 'Zigbee2MQTT\'s log level is "warning"It leaves out the messages that got no answer. Set it to "info", its default, in Zigbee2MQTT: Settings, Advanced, Log level.', note && note.textContent);
    check("ahead of the numbers and of the commands", note && note.compareDocumentPosition(card(root)) === 4
      && [...root.querySelectorAll(".pane .chart")][0] === note);
    check("and not said twice", text(root).split("log level is").length === 2);
    check("and no other reason is given beside it", !card(root).textContent.includes("Silicon Labs"));
  }
  {
    const { root } = await page(health({ radio: false }));
    check("a coordinator that says nothing gives the reason", card(root).textContent.includes("A Silicon Labs coordinator says it once an hour, and others do not."));
    check("and only the second chart", card(root).querySelectorAll("svg[role=img]").length === 1);
  }
  {
    const { root } = await page(health({ days: [], hardest: [], radio: false, routes: false }));
    check("before the first count, when the numbers come", card(root).textContent.includes("within an hour of ticking Network Health") && !text(root).includes("Most Messages Lost"));
  }
  {
    const { root } = await page(health({ days: DAYS.slice(-1) }));
    check("a single day draws", card(root).querySelectorAll("svg[role=img]").length === 2 && !/NaN|undefined/.test(card(root).innerHTML));
  }
  {
    const { root, window } = await page(health({ days: RADIO }));
    const box = card(root);
    const [, again] = box.querySelectorAll("svg[role=img]");
    check("messages sent again have a chart, for every 100", box.querySelectorAll("svg[role=img]").length === 3 && again.querySelectorAll(".againbar").length === 9
      && box.textContent.includes("Messages Sent Again, for Every 100"), box.querySelectorAll("svg[role=img]").length);
    check("and are in the day's sentence with how often the air was busy", /It sent a message again 380 times, 38 for every 100\. The air was busy 4 times\./.test(box.querySelector(".healthday").textContent), box.querySelector(".healthday").textContent);
    check("the air has no chart where it was busy a few times a day", !box.textContent.includes("Times the Air Was Busy"));
    again.querySelectorAll(".daycolumn")[5].dispatchEvent(new window.Event("mouseenter"));
    check("a day with nothing heard says only that", /: nothing was heard from Zigbee2MQTT\.$/.test(box.querySelector(".healthday").textContent));
  }
  {
    const { root } = await page(health({ days: RADIO.map((d, i) => (i === 3 ? { ...d, air_busy: 60 } : d)) }));
    check("a day the air was busy for 1 in 100 gives it a chart", card(root).textContent.includes("Times the Air Was Busy, for Every 100 Messages") && card(root).querySelectorAll("svg[role=img]").length === 4);
  }
  {
    const { root } = await page(health({ days: RADIO, updates: [{ day: dayAgo(2), at: at(2), kind: "router_added", said: "a router joined: Plug Den", name: "Plug Den", from: null, to: null }] }));
    check("a change that is no update is called a change", card(root).textContent.includes("a change to this network") && !card(root).textContent.includes("was updated"));
  }
  {
    // Commands were timed for 20 days and the log counted for 10 of them.
    const zeros = Array(20).fill(0);
    const response = { measured: 1, window: { commands: 9, missed: 0, slow: 0 }, window_days: 7, before: { commands: 0, missed: 0, slow: 0 }, before_days: 0,
      first: dayAgo(19), commands: Array(20).fill(5), slowed: zeros, missed: zeros, worst: [], worst_min: 3, updates: [], around: [], events: [], outages: [] };
    const { panel, root, window } = await open(`${PREFIX}/network/z2m`, { network: (one) => ({ ...one, key: "z2m", health: health({ days: RADIO }), routes: null, response }) });
    const columns = (box) => [...box.querySelector("svg[role=img]").querySelectorAll(".daycolumn")].map((c) => Math.round(Number(c.getAttribute("x"))));
    const above = root.querySelector(".responsecard");
    check("its days stand under the same days of the Response chart", columns(card(root)).length === 20 && String(columns(card(root))) === String(columns(above).sort((a, b) => a - b)), [columns(card(root)), columns(above)]);
    check("the days before it counted are shaded and say so", card(root).querySelector(".untimed") !== null && card(root).textContent.includes("not counted yet"));
    card(root).querySelectorAll(".daycolumn")[2].dispatchEvent(new window.Event("mouseenter"));
    check("and when pointed at", card(root).querySelector(".healthday").textContent.endsWith("Network Health had not begun to count."), card(root).querySelector(".healthday").textContent);
    panel._range = 14;
    panel._paintPane();
    await settle();
    check("the range pressed above is the one shown here", columns(card(root)).length === 15, columns(card(root)).length);
    check("one set of range buttons for both", root.querySelectorAll(".chips[aria-label='Time range for the graph']").length === 1);
  }
  {
    const LONG = Array.from({ length: 40 }, (_, i) => ({ ...RADIO[1], day: dayAgo(39 - i) }));
    const { root } = await page(health({ days: LONG }));
    check("with no Response chart, more than two weeks have the range buttons here", card(root).querySelector(".chips") !== null && card(root).querySelector(".daycolumn") !== null);
  }
  {
    const { panel, root } = await page(health());
    Object.defineProperty(panel, "clientWidth", { value: 390, configurable: true });
    panel._paintPane();
    await settle();
    const svg = card(root).querySelector("svg[role=img]");
    check("drawn narrower on a phone, so its words can be read", svg.getAttribute("viewBox") === "0 0 340 220", svg.getAttribute("viewBox"));
    const words = [...svg.querySelectorAll("text.axis")].filter((t) => t.getAttribute("y") === "210").map((t) => Number(t.getAttribute("x"))).sort((a, b) => a - b);
    check("with its days clear of each other", words.every((x, i) => !i || x - words[i - 1] >= 36), words);
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
