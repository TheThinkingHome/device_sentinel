// File: tools/panel_checks/check_response_card.js, Version: 0.33.15 (2027-01-01)
// Panel checks: the Response card, a device's and a network's, and a
// network's Worst Offenders (rules SIG-30, SIG-31).
// Run with: LC_ALL=en_US.UTF-8 node check_response_card.js [path/to/panel.js]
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

// Ten days: missed and slow, a day with no command, and today.
const MISSED = [0, 0, 2, 9, 5, 0, 0, 7, 3, 1];
const SLOWED = [0, 1, 2, 1, 4, 0, 0, 0, 3, 0];
const SENT = [51, 63, 56, 65, 55, 0, 49, 70, 50, 9];
const sum = (list) => list.reduce((a, b) => a + b, 0);
const last7 = (list) => sum(list.slice(-7));
const WEEK = { commands: last7(SENT), slow: last7(SLOWED), missed: last7(MISSED) };
const CARD = {
  usual_ms: 220, learning: false, learned: 20, learn_needed: 20, slow_line_ms: 1220, window: WEEK, window_days: 7,
  before: { commands: 170, slow: 3, missed: 2 }, before_days: 3, first: dayAgo(9), commands: SENT, slowed: SLOWED, missed: MISSED,
  usual: SENT.map((n) => (n ? 219 : null)),
  others: { network: "Zigbee2MQTT", devices: 11, window: { commands: 1000, slow: 20, missed: 30 }, window_days: 7, before: { commands: 0, slow: 0, missed: 0 },
    before_days: 0, commands: SENT.map(() => 100), failed: SENT.map((_n, i) => i), expected: SENT.map((n, i) => (n ? (n * i) / 100 : null)) },
  entities: [{ name: "Shower Lights", entity_id: "switch.a", commands: 150, slow: 8, missed: 22 }, { name: "Sink Lights", entity_id: "switch.b", commands: 148, slow: 0, missed: 3 }],
  entities_from: null,
  last: [{ at: at(1, 22), name: "Shower Lights", service: "turn_off", outcome: "missed", ms: null },
    { at: at(1, 14), name: "Shower Lights", service: "toggle", outcome: "slow", ms: 5869 },
    { at: at(2, 9), name: "Sink Lights", service: "turn_on", outcome: "sent_again", ms: null }],
};
const UPDATES = [{ own: false, name: "SLZB-06M", from: "zigbee 1", to: "zigbee 2", day: dayAgo(6), at: at(6, 6) }];
const page = (response, dashboard = "advanced", over = {}) => ({
  status: (st) => ({ ...st, dashboard }),
  device: (p) => ({ ...p, series_end: dayAgo(1), updates: UPDATES, response,
    rhythm: { ...p.rhythm, daily: Array(40).fill(3600), windows: Array(40).fill(7200), trimmed: Array(40).fill(7200), lognormal: [], rule: [], deciding: [], aside: [] }, ...over }),
});
const card = (root) => root.querySelector(".responsecard");
const cells = (root) => [...card(root).querySelectorAll(".figwide table.figures th")].map((th, i) => [th.textContent, card(root).querySelectorAll(".figwide table.figures td")[i].textContent]);
const columns = (root) => [...card(root).querySelectorAll("rect.daycolumn")];
// The days with a record: on a device's page in Advanced the chart has the
// other charts' days, and these are its last ones.
const timed = (root) => columns(root).slice(-SENT.length);
const chips = (root) => [...card(root).querySelectorAll(".chips button")];
const point = (root, i) => timed(root)[i].dispatchEvent(new (root.host.ownerDocument.defaultView.Event)("mouseenter"));
const day = (root) => card(root).querySelector(".responseday").textContent;
const show = async (response, dashboard, over) => (await open(`${PREFIX}/device/${DEVICE}`, page(response, dashboard, over))).root;
const STRAY = /undefined|NaN|null|\[object|Infinity/;

(async () => {
  console.log("No answer, but already as asked");
  {
    const NEEDLESS = [0, 2, 0, 1, 0, 3, 0, 0, 0, 0];
    const root = await show({ ...CARD, needless: NEEDLESS });
    const bars = [...card(root).querySelectorAll(".needlessbar")];
    check("a blue bar on each of those days", bars.length === 3 && bars.every((one) => one.getAttribute("fill") === "#5b8fd6"), bars.length);
    const top = (one) => Number(one.getAttribute("d").split(",")[1].split(" ")[0]);
    check("it stands on the others", top(bars[1]) < 190 && top(bars[2]) === 190, bars.map(top));
    check("the legend and the meaning name it", text(root).includes("no answer, but already as asked") && text(root).includes("These are not counted as missed."));
    point(root, 1);
    check("the day tells it", day(root).includes("none missed, 1 slow. 2 more got no answer, but it was already as asked."), day(root));
    point(root, 5);
    check("a day with nothing else", day(root).endsWith(": no commands timed. 3 more got no answer, but it was already as asked."), day(root));
    check("the week's figures leave it out", Object.fromEntries(cells(root))["MISSED, LAST 7 DAYS"] === "25 of 298");
  }
  console.log("A device's card");
  {
    const root = await show(CARD);
    const figures = Object.fromEntries(cells(root));
    check("missed and slow of those sent lead", figures["MISSED, LAST 7 DAYS"] === "25 of 298" && figures["SLOW, LAST 7 DAYS"] === "8 of 298", figures);
    check("how often it fails, and how often the others do", figures["THIS DEVICE FAILS"] === "1 command in 9" && figures["OTHER ZIGBEE2MQTT DEVICES"] === "1 command in 20", figures);
    check("its usual speed", figures["USUAL SPEED"] === "220 ms");
    check("the week in a sentence", text(root).includes("About 1 command in 9 was missed or slow in the last 7 days. For your other Zigbee2MQTT devices it was 1 in 20. Most were for Shower Lights."), card(root).textContent.slice(0, 400));
    check("at first, the newest day with a command", day(root).startsWith("Today so far: 9 commands sent, 1 missed, none slow."), day(root));
    // Forty days of the other charts and today: thirty-one before the first timed.
    check("a column for each day of the other charts, today the last", columns(root).length === 41, columns(root).length);
    check("the days before it was timed are shaded and say so", card(root).querySelectorAll("rect.untimed").length === 1 && [...card(root).querySelectorAll("svg text")].some((t) => t.textContent === "not measured yet"));
    columns(root)[4].dispatchEvent(new (root.host.ownerDocument.defaultView.Event)("mouseenter"));
    check("  and so does one of them", day(root).endsWith(": Device Sentinel had not begun to time this device's commands."), day(root));
    const middle0 = (r) => Number(r.getAttribute("x")) + Number(r.getAttribute("width")) / 2;
    const rhythm = [...root.querySelectorAll(".chart")].find((c) => c.textContent.startsWith("Rhythm"));
    const dots = [...rhythm.querySelectorAll("svg circle")].map((c) => Number(c.getAttribute("cx"))).filter((v) => v > 0);
    check("each day stands under the same day of the Rhythm chart", dots.length === 40 && dots.every((v, i) => Math.abs(v - middle0(columns(root)[i])) < 0.1), [dots.slice(0, 3), columns(root).slice(0, 3).map(middle0)]);
    check("its dates are the other charts'", [...card(root).querySelectorAll("svg text.axis")].filter((t) => t.getAttribute("y") === "210").map((t) => t.textContent).join() === [...rhythm.querySelectorAll("svg text.axis")].filter((t) => t.getAttribute("y") === "210").map((t) => t.textContent).join());
    check("no chips of its own: the page's set it", chips(root).length === 0);
    check("a red bar where some were missed, an amber one where some were slow", card(root).querySelectorAll(".missedbar").length === MISSED.filter(Boolean).length
      && card(root).querySelectorAll(".slowbar").length === SLOWED.filter(Boolean).length);
    check("the count is inside the bar", [...card(root).querySelectorAll(".barcount")].some((t) => t.textContent === "9"));
    check("no blue where there were none", !card(root).querySelector(".needlessbar") && !text(root).includes("already as asked"));
    check("the others' average on each day with a command", card(root).querySelectorAll(".averageline").length === SENT.filter(Boolean).length);
    point(root, 3);
    check("pointing at a day tells that day", /^\w+ \d+: 65 commands sent, 9 missed, 1 slow\. Usual speed 219 ms\. Your other Zigbee2MQTT devices would have had 2\.$/.test(day(root)), day(root));
    check("and picks the same day in the other charts", !root.querySelector(".readout").textContent.startsWith("Point at"), root.querySelector(".readout").textContent);
    point(root, 5);
    check("a day without a command says so", day(root).endsWith(": no commands sent."), day(root));
    const line = card(root).querySelector("line.updateline");
    check("an update's line explains itself", tipOn(line, 40)[0].includes("SLZB-06M's firmware changed from zigbee 1 to zigbee 2. This device reports through it."), tipOn(line, 40));
    const average = card(root).querySelectorAll("line.averageline")[6];
    const middle = (Number(average.getAttribute("x1")) + Number(average.getAttribute("x2"))) / 2;
    const said = tipAt(average.closest("svg"), middle, Number(average.getAttribute("y1")));
    check("the average's line explains itself", said[0] === "Average of your other Zigbee2MQTT devices. They missed or were slow on 7 of 100 commands that day. At that rate, about 5 of this device's 70 would have been.", said);
    check("what missed and slow mean", text(root).includes("Missed: the device did not carry out the command, or had not by the time it was sent again."));
    check("nothing stray", !STRAY.test(card(root).textContent));
  }
  console.log("Which one, and the latest");
  {
    const root = await show(CARD);
    const rows = [...card(root).querySelectorAll(".whichrow")].map((r) => r.textContent);
    check("each with its own count", rows.join("|") === "Shower Lights30 of 150, about 1 in 5|Sink Lights3 of 148, about 1 in 49", rows);
    const latest = [...card(root).querySelectorAll("table.latest tbody tr")].map((tr) => [...tr.children].slice(1).map((td) => td.textContent).join(" / "));
    check("the latest, newest first", latest.join("|") === "missed / Shower Lights / turn off|slow, 5.9 s / Shower Lights / toggle|missed, then sent again / Sink Lights / turn on", latest);
    check("no date they are counted since once they cover the week", !text(root).includes("Counted since"));
    const early = await show({ ...CARD, entities_from: dayAgo(1), entities: CARD.entities.map((one) => ({ ...one, commands: 20, missed: 1, slow: 0 })) });
    check("until then, since when", /Counted since \w+ \d+\./.test(text(early)));
    const single = await show({ ...CARD, entities: CARD.entities.slice(0, 1), last: CARD.last.slice(0, 1) });
    check("one light: no list of which, no column for it", !single.querySelector(".whichrow") && ![...single.querySelectorAll("table.latest th")].some((th) => th.textContent === "WHICH ONE"));
    const gone = await show({ ...CARD, last: [{ ...CARD.last[0], name: null }] });
    check("an entity that is gone leaves its name empty", !STRAY.test(card(gone).textContent));
    const simple = await show(CARD, "simple");
    check("Simple has the card without those two", !!card(simple) && !simple.querySelector(".whichtwo") && columns(simple).length === 10);
    check("  and names the update's line in its legend", card(simple).querySelector(".legend").textContent.includes("its coordinator, hub or Zigbee2MQTT was updated"));
  }
  console.log("Few commands, none, and learning");
  {
    const few = await show({ ...CARD, window: { commands: 12, slow: 1, missed: 2 }, others: null });
    check("few: how many, not a share", Object.fromEntries(cells(few))["THIS DEVICE FAILS"] === "3 of 12" && text(few).includes("3 of 12 commands were missed or slow in the last 7 days."), cells(few));
    check("no others: no column, no average", !cells(few).some(([h]) => h.startsWith("OTHER")) && !few.querySelector(".averageline"));
    const good = await show({ ...CARD, window: { commands: 40, slow: 0, missed: 0 }, missed: MISSED.map(() => 0), slowed: MISSED.map(() => 0) });
    check("none missed or slow", text(good).includes("No command was missed or slow in the last 7 days.") && Object.fromEntries(cells(good))["THIS DEVICE FAILS"] === "none of 40");
    const quiet = await show({ ...CARD, window: { commands: 0, slow: 0, missed: 0 }, commands: SENT.map(() => 0), missed: MISSED.map(() => 0), slowed: MISSED.map(() => 0), others: null, entities: [], last: [] });
    check("no command at all", text(quiet).includes("Home Assistant sent it no commands in the last 7 days.") && !STRAY.test(card(quiet).textContent), card(quiet).textContent);
    const fresh = await show({ ...CARD, first: null, commands: [], slowed: [], missed: [], usual: [], window: { commands: 0, slow: 0, missed: 0 }, others: null, entities: [], last: [], usual_ms: null, slow_line_ms: null, learning: true, learned: 0 });
    check("nothing recorded: no chart, and the page stands", !!card(fresh) && !card(fresh).querySelector("svg") && text(fresh).includes("Powered by"));
    const learning = await show({ ...CARD, learning: true, learned: 4, usual_ms: null, slow_line_ms: null });
    check("learning says so", text(learning).includes("Learning: 4 of 20 commands") && text(learning).includes("Slow commands are counted once Device Sentinel has learned how fast this device usually is."));
    const one = await show({ ...CARD, first: dayAgo(0), commands: [1], slowed: [0], missed: [1], usual: [null], window: { commands: 1, slow: 0, missed: 1 }, others: null });
    check("one command on one day", text(one).includes("1 of 1 command was missed or slow in the last 7 days.") && columns(one).length === 41 && card(one).querySelectorAll('.missedbar').length === 1 && !STRAY.test(card(one).textContent), card(one).textContent.slice(0, 300));
    const many = await show({ ...CARD, commands: Array(31).fill(4000), missed: Array(31).fill(1500), slowed: Array(31).fill(900), usual: Array(31).fill(200), first: dayAgo(30), others: null });
    const x = [...card(many).querySelectorAll("svg text.axis")].filter((t) => t.getAttribute("y") === "210").map((t) => Number(t.getAttribute("x")));
    check("a month of thousands: dates apart, bars inside", x.every((v, i) => i === 0 || Math.abs(v - x[i - 1]) >= 70) && [...card(many).querySelectorAll(".slowbar")].length === 31, x);
  }
  console.log("A range, and a measured device's own days");
  {
    const root = await show({ ...CARD, commands: Array(25).fill(10), missed: Array(25).fill(1), slowed: Array(25).fill(0), usual: Array(25).fill(200), first: dayAgo(24), others: null });
    [...root.querySelectorAll("button")].find((b) => b.textContent === "14 Days").click(); await settle();
    check("14 Days is fourteen and today", columns(root).length === 15, columns(root).length);
    check("  with no day before it was timed", !card(root).querySelector("rect.untimed"));
    const simple = await show({ ...CARD, commands: Array(25).fill(10), missed: Array(25).fill(1), slowed: Array(25).fill(0), usual: Array(25).fill(200), first: dayAgo(24), others: null }, "simple");
    check("Simple has the chips on the card", chips(simple).map((b) => b.textContent).join("|") === "All (24 days)|360 Days|180 Days|90 Days|30 Days|14 Days", chips(simple).map((b) => b.textContent));
    check("  those past what is recorded are off", chips(simple).filter((b) => b.getAttribute("aria-disabled") === "true").length === 4);
    chips(simple)[4].click(); await settle();
    check("  and pressing one does nothing", columns(simple).length === 25);
    chips(simple)[5].click(); await settle();
    check("  14 Days shows fourteen and today", columns(simple).length === 15 && chips(simple)[5].getAttribute("aria-pressed") === "true");
  }
  console.log("A network's page");
  {
    const worst = [{ device_id: DEVICE, name: "Bath Switch", commands: 422, slow: 11, missed: 25, before: { commands: 300, slow: 5, missed: 9 }, before_days: 7, at: at(1, 22), day: dayAgo(1) },
      { device_id: "x", name: "Hall Switch", commands: 19, slow: 2, missed: 1, before: { commands: 0, slow: 0, missed: 0 }, before_days: 0, at: null, day: dayAgo(2) }];
    const PAGE = { key: "z2m", name: "Zigbee2MQTT", kind: "z2m", status: { state: "ok", words: "Running", since: null }, watched: 2, with_problem: 0,
      counts: { frozen: 0, unavailable: 0, battery: 0, railed: 0 }, window_days: 30, hardware: [], outages: [], patterns: [], cards: [], notices: [], sensors: [],
      signal: { weak_week: 0, drops: 0, drop_devices: 0, railed: 0 }, pairing: null, wifi: null, devices: [], makeup: null, up: null, offenders: { repeat: [], drops: [] },
      wifi_changes: null, firmware: { updates: [], changed: [], mixed: [] } };
    payloads.network = PAGE;
    const net = (response) => ({ status: (st) => ({ ...st, dashboard: "advanced" }), network: (p) => ({ ...p, response }) });
    const N = { measured: 13, window: { commands: 1318, slow: 33, missed: 59 }, window_days: 7, before: { commands: 1228, slow: 15, missed: 64 }, before_days: 7,
      first: dayAgo(9), commands: SENT, slowed: SLOWED, missed: MISSED, worst: [{ ...worst[0], missed: 70 }, worst[1]], worst_min: 3, updates: UPDATES };
    const key = "z2m";
    const { root } = await open(`${PREFIX}/network/${key}`, net(N));
    const figures = Object.fromEntries(cells(root));
    check("missed, slow, how often, the days before and how many are measured", figures["MISSED, LAST 7 DAYS"] === "59 of 1,318" && figures["THIS NETWORK FAILS"] === "1 command in 14"
      && figures["7 DAYS BEFORE"] === "1 command in 16" && figures["DEVICES MEASURED"] === "13", figures);
    // On a phone each figure has a row, so none runs off the edge.
    const stacked = [...card(root).querySelectorAll(".fignarrow table.figrows tr")].map((row) => [...row.cells].map((cell) => cell.textContent).join("|"));
    check("the same figures one under another on a phone", stacked.length === Object.keys(figures).length && stacked.every((row) => { const [name, words] = row.split("|"); return figures[name] === words; }) && stacked.includes("DEVICES MEASURED|13"), stacked);
    check("a few devices had most of them", text(root).includes("1 of its 13 measured devices had 81 of the 92."), card(root).textContent.slice(0, 300));
    point(root, 3);
    check("a day gives the share that failed", day(root).endsWith("65 commands sent, 9 missed, 1 slow. 15% failed."), day(root));
    check("no average line", !root.querySelector(".averageline"));
    check("its update line speaks of the network", tipOn(card(root).querySelector("line.updateline"), 40)[0].endsWith("If this network got better or worse from here, the change may be the reason."));
    const rows = [...root.querySelectorAll("table.worst tbody tr")].map((tr) => [...tr.children].slice(0, 6).map((td) => td.textContent).join(" / "));
    check("the worst offenders", rows[0] === "Bath Switch / 70 / 11 / 422 / 1 in 5 / 1 in 21" && rows[1] === "Hall Switch / 1 / 2 / 19 / 3 of 19 / \u2013", rows);
    check("each opens its page", root.querySelector("table.worst a, table.worst button") !== null);
    const help = root.querySelector("details.responsehelp");
    check("the help says what it shows, why and how, shut at first", !help.hasAttribute("open") && ["What this chart shows.", "Why it matters.", "How to use it."].every((w) => help.textContent.includes(w))
      && help.textContent.includes("such as a coordinator or Zigbee2MQTT update, or a new Zigbee channel."));
    check("the network has the chips too", chips(root).length === 6 && chips(root)[0].textContent === "All (9 days)");
    const blue = (await open(`${PREFIX}/network/z2m`, net({ measured: 1, window: WEEK, window_days: 7, before: WEEK, before_days: 7, first: dayAgo(9), commands: SENT, slowed: SLOWED, missed: MISSED, needless: [0, 2, 0, 1, 0, 3, 0, 0, 0, 0], worst: [], worst_min: 3, updates: [] }))).root;
    point(blue, 1);
    check("and on a network's page", blue.querySelectorAll(".needlessbar").length === 3 && day(blue).includes("2 more got no answer, but the device was already as asked."), day(blue));
    check("no change to compare: no table", !root.querySelector("table.around"));
    const moved = { own: false, kind: "zigbee_channel", name: "Zigbee channel", from: "11", to: "20", said: "the Zigbee channel changed from 11 to 20", day: dayAgo(4), at: at(4, 9) };
    const side = (days, commands, failed) => ({ days, commands, failed });
    const around = [{ day: dayAgo(4), changes: [moved], before: side(1, 55, 9), after: side(3, 170, 14), result: "too_few" },
      { day: dayAgo(6), changes: [UPDATES[0]], before: side(14, 1900, 118), after: side(12, 1500, 20), result: "fewer" },
      { day: dayAgo(8), changes: [UPDATES[0]], before: side(14, 1900, 20), after: side(0, 0, 0), result: "more" }];
    check("nothing else happened: no list and no blue line", !root.querySelector("details.aroundevents") && !card(root).querySelector(".outageband") && !card(root).querySelector(".legend").textContent.includes("outage"));
    const outages = [{ start: at(3, 6), minutes: 45, what: "Bridge: Zigbee2MQTT", worst: 68, devices: 70 }, { start: at(40, 6), minutes: 45, what: "Zigbee2MQTT", worst: null, devices: null }];
    const events = [{ kind: "wifi_own", said: "your Wi-Fi moved from channel 5 to 4", day: dayAgo(2), at: at(2, 8) }, { kind: "restarted", said: "Zigbee2MQTT restarted", day: dayAgo(3), at: at(3, 8) }];
    const changed = (await open(`${PREFIX}/network/${key}`, net({ ...N, updates: [...UPDATES, moved], around, outages, events }))).root;
    const band = [...card(changed).querySelectorAll(".outageband")];
    check("an outage of the network is a blue line, one from before the chart is not", band.length === 1 && tipAt(band[0].closest("svg"), Number(band[0].getAttribute("x")), 40)[0].includes("Zigbee2MQTT was down for 45m. 68 of 70 devices went down."), band.length);
    check("  and is in the legend", card(changed).querySelector(".legend").textContent.includes("an outage of this network"));
    check("  drawn plainly enough to be seen, where a long one lets the bars show through", band[0].classList.contains("thin") === (Number(band[0].getAttribute("width")) < 6)
      && Number(band[0].getAttribute("width")) >= 3 && Number(band[0].getAttribute("fill-opacity")) === (band[0].classList.contains("thin") ? 0.85 : 0.3));
    const wide = (table) => [...table.querySelectorAll("colgroup col")].map((c) => parseFloat(c.style.width));
    check("a date takes little of the table", wide(changed.querySelector("table.around"))[0] < 12 && wide(changed.querySelector("details.aroundevents table"))[0] < 18, wide(changed.querySelector("table.around")));
    const both = { ...around[1], messages: { before: side(14, 250000, 25000), after: side(12, 210000, 1300), result: "fewer" } };
    const beside = (await open(`${PREFIX}/network/${key}`, net({ ...N, around: [both, around[2]] }))).root.querySelectorAll("table.around tbody tr");
    check("the coordinator's messages under the commands of the same change", beside.length === 3
      && [...beside[1].children].map((td) => td.textContent).join(" / ") === " / Messages that got no answer, sensors included / Fewer failures / 1 in 10, 14 days / 1 in 162, 12 days", [...beside[1].children].map((td) => td.textContent));
    const others = changed.querySelector("details.aroundevents");
    check("what else happened, shut at first", others && !others.hasAttribute("open") && others.textContent.includes("(2)")
      && [...others.querySelectorAll("tbody tr")].map((tr) => tr.children[1].textContent).join("|") === "Your Wi-Fi moved from channel 5 to 4|Zigbee2MQTT restarted", others && others.textContent);
    const told = [...changed.querySelector("table.around").querySelectorAll("tbody tr")].map((tr) => [...tr.children].slice(1).map((td) => td.textContent).join(" / "));
    check("before and after each change", told.join("|") === "The Zigbee channel changed from 11 to 20 / Too few days to compare / 1 in 6, 1 day / 1 in 12, 3 days"
      + "|SLZB-06M changed from zigbee 1 to zigbee 2 / Fewer failures / 1 in 16, 14 days / 1 in 75, 12 days|SLZB-06M changed from zigbee 1 to zigbee 2 / More failures / 1 in 95, 14 days / none sent", told);
    const lines = [...card(changed).querySelectorAll("line.updateline")];
    check("a channel change has its own line and words", lines.length === 2 && tipOn(lines[1], 40)[0].includes(": the Zigbee channel changed from 11 to 20. If this network"), lines.map((l) => tipOn(l, 40)));
    check("  and the legend covers both", card(changed).querySelector(".legend").textContent.includes("a change to this network"));
    for (const [other, words] of [["zha", "such as a coordinator update or a new Zigbee channel"], ["zwave_js", "A purple line is an update to your Z-Wave controller."], ["wifi", "Check the signal there."]]) {
      payloads.network = { ...PAGE, key: other, name: other };
      const there = (await open(`${PREFIX}/network/${other}`, net(N))).root.querySelector("details.responsehelp").textContent;
      check(`${other}: the help is for that network`, there.includes(words) && !there.includes("Zigbee2MQTT") && (other === "zha" || !there.includes("Zigbee")), there);
    }
    payloads.network = PAGE;
    const calm = await open(`${PREFIX}/network/${key}`, net({ ...N, worst: [], before_days: 0 }));
    check("none: says none", text(calm.root).includes("Worst Offenders") && text(calm.root).includes("None.") && !cells(calm.root).some(([h]) => h.endsWith("BEFORE")));
    const without = await open(`${PREFIX}/network/${key}`, net(null));
    check("a network with nothing measured has no card", !card(without.root) && !text(without.root).includes("Worst Offenders"));
    payloads.network = { ...PAGE, changes: events };
    const listed = await open(`${PREFIX}/network/${key}`, net(null));
    check("  but lists what changed around it", text(listed.root).includes("What Changed Around This Network (2)") && text(listed.root).includes("Your Wi-Fi moved from channel 5 to 4"));
    payloads.network = PAGE;
    const older = await open(`${PREFIX}/network/${key}`, net(undefined));
    check("nor an older server's answer", !card(older.root));
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
