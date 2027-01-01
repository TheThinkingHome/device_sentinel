// File: tools/panel_checks/check_network_spells.js, Version: 0.33.17 (2027-01-01)
// Panel checks: a network's bad spells, week and rejoins on its page
// (rule STACK-30).
// Run with: LC_ALL=en_US.UTF-8 node check_network_spells.js [path/to/panel.js]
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

const range = (from, to, make) => Array.from({ length: to - from }, (_, i) => make(from + i));
const iso = (n, hour) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };
const HALL = { device_id: DEVICE, name: "Hall Light" };
const spell = (n, more = {}) => ({ start: iso(n, 8), end: iso(n, 12), hours: 4, share: 0.22, failed: 1, offline: [], rejoined: [], rejoined_more: 0, ...more });
const DAY = (n) => ({ day: dayAgo(n), judged: 24, bad: n === 3 ? 4 : 0, rejoins: n === 3 ? 12 : 0, share: n === 5 ? null : n === 3 ? 0.12 : 0.02 });
const S = { judged: 200, needed: 24, middle: 0.03, limit: 0.09, from: iso(9, 0), latest: new Date().toISOString(), open: false, share_inside: 0.33,
  hours: range(0, 10, (i) => ({ day: dayAgo(9 - i), cells: range(0, 24, (h) => (i === 6 && h >= 8 && h < 12 ? 0.22 : i === 6 && h === 12 ? 0.05 : i === 9 && h > 12 ? null : 0.01)) })),
  days: range(0, 10, (i) => DAY(9 - i)),
  spells: [spell(3, { offline: [{ ...HALL, name: "Plug", times: 3 }, { ...HALL, name: "Lamp", times: 1 }], rejoined: [{ ...HALL, times: 43 }], rejoined_more: 2 }), ...range(4, 12, (n) => spell(n))],
  turning: [{ ...HALL, what: "rejoined", hours: 26, inside: 19, chance: 8.6 }, { ...HALL, name: "Plug", what: "went_offline", hours: 10, inside: 8, chance: 3.3 }],
  busiest: [[9, 12], [19, 24]],
  weeks: [{ answered: 9170, unanswered: 830, failed: 60, judged: 144, bad: 36, rejoined: 720, counted: 144, rejoin_hours: 72, days: 6, enough: true },
    { answered: 9000, unanswered: 1000, failed: 0, judged: 140, bad: 43, rejoined: null, counted: 140, rejoin_hours: 0, days: 6, enough: true }],
  rejoins: [{ ...HALL, times: 480, a_day: 80, before: 10, change: "more" }, { device_id: null, name: "a device no longer here", times: 1, a_day: 0.2, before: 9, change: "fewer" },
    { ...HALL, name: "Plug", times: 40, a_day: 6, before: 0, change: "new" }, { ...HALL, name: "Lamp", times: 4, a_day: 1, before: 1, change: null }] };
const DAYS = range(0, 10, (i) => ({ day: dayAgo(9 - i), heard: true, answered: 900, unanswered: 9, lost_from: 1, lost_to: 0, not_collected: 0, commands_failed: 0, no_ping: 0, sent_again: 0, air_busy: 0 }));
const page = (more, extra = {}) => open(`${PREFIX}/network/z2m`, { network: (one) => ({ ...one, key: "z2m", routes: null,
  health: { days: DAYS, hardest: [], hardest_days: 7, updates: [], log_level: null, radio: true, routes: true, since: at(9), spells: more === null ? null : { ...S, ...more }, ...extra } }) });
const words = (root) => root.querySelector(".pane").textContent;
const names = (root) => [...root.querySelectorAll("h3.section")].map((h) => h.textContent);
const cells = (root, name) => [...root.querySelectorAll(`table.${name} tbody tr`)].map((tr) => [...tr.children].map((td) => td.textContent).join("|"));

(async () => {
  {
    const { root, window } = await page({});
    const card = root.querySelector(".spellcard");
    check("one sentence first", /^Quiet since /.test(root.querySelector(".spelltitle").textContent) && card.textContent.includes("when 22% of the coordinator's messages got no answer. In a usual hour it is 3%."), card.textContent.slice(0, 300));
    const squares = [...card.querySelectorAll(".square")];
    check("a square for each hour of ten days", squares.length === 240, squares.length);
    check("an hour that cannot be told is empty", squares.filter((one) => one.classList.contains("none") || one.classList.contains("later")).length === 11);
    const bad = squares[6 * 24 + 8];
    bad.dispatchEvent(new window.Event("mouseenter"));
    check("pointed at, a square gives its hour and share", /22% got no answer\.$/.test(card.querySelector(".squaretold").textContent), card.querySelector(".squaretold").textContent);
    check("its colour is the worst of four", bad.style.background.includes("worst") && squares[6 * 24 + 12].style.background.includes("above") && squares[0].style.background.includes("usual"), bad.getAttribute("style"));
    check("the hours that are bad the most", card.textContent.includes("Most bad hours are from 9:00 AM to noon and 7:00 PM to midnight."), card.textContent.slice(-200));
    check("the sections in order", names(root).filter((n) => /Bad Spells|Turning|Last Week|Rejoined/.test(n)).join("|") === "Bad Spells (9)|What Keeps Turning Up|This Week and Last Week|Devices That Rejoined", names(root));
    const spells = [...root.querySelectorAll(".spell")];
    check("the newest six spells", spells.length === 6 && spells[0].textContent.includes("8:00 AM to noon"), spells[0].textContent);
    check("what else happened in one", spells[0].textContent.includes("Plug was unavailable 3 times and Lamp once. Hall Light rejoined 43 times and 2 more."), spells[0].textContent);
    check("one with nothing else says so", spells[1].textContent.includes("Nothing else was seen.") && spells[1].textContent.includes("1 failed command"));
    [...root.querySelectorAll("button")].find((b) => b.textContent === "Show All 9").click();
    check("all of them on asking", root.querySelectorAll(".spell").length === 9 && words(root).includes("Show the Newest 6"));
    check("what keeps turning up", cells(root, "turning").join("/") === "Hall Light rejoined|26|19|9/Plug was unavailable|10|8|3", cells(root, "turning"));
    check("this week beside the last, and what was not counted", cells(root, "weeks").join("/") === "Messages with no answer|8%|10%/Bad hours|25%, 36 of 144|31%, 43 of 140/Failed commands a day|10|0/Rejoins a day|240|Not counted yet", cells(root, "weeks"));
    check("the devices that rejoined, and the change", cells(root, "rejoins").join("/") === "Hall Light|80|10|More often/A device no longer here|under 1|9|Less often/Plug|6|0|New/Lamp|1|1|About the same", cells(root, "rejoins"));
    const numbers = root.querySelector("details.numbers");
    check("the numbers by day are shut until opened", numbers && !numbers.open && numbers.querySelectorAll("svg[role=img]").length === 2);
    check("no range buttons for ten days", !card.querySelector(".chips"));
    check("no stray words", !/undefined|NaN|null|\[object/.test(words(root)), words(root).match(/.{20}(undefined|NaN|null).{20}/));
  }
  {
    const { root } = await page({}, { updates: [{ day: dayAgo(3), at: iso(3, 9), said: "the Zigbee channel changed from 15 to 20", kind: "zigbee_channel", own: false }] });
    const marked = [...root.querySelectorAll(".square.changed")];
    check("a change is marked on its hour", marked.length === 1 && marked[0].getAttribute("title").includes("the Zigbee channel changed from 15 to 20.") && root.querySelector(".spellcard").textContent.includes("a change to this network"), marked.length);
  }
  {
    const { root } = await page({ open: true, spells: [spell(0)] });
    check("in trouble now", /^In trouble since /.test(root.querySelector(".spelltitle").textContent) && words(root).includes("have got no answer since then."));
  }
  {
    const { root } = await page({ limit: null, middle: null, judged: 9, spells: [], turning: [], busiest: [], rejoins: [] });
    check("learning says what it waits for", words(root).includes("Learning what is normal here") && words(root).includes("needs 24 hours of messages before it can call an hour bad. It has 9."));
    check("and calls nothing bad", !words(root).includes("Bad hours") && !names(root).some((n) => n.startsWith("Bad Spells")) && !/NaN|null|Infinity/.test(words(root)));
  }
  {
    const { root } = await page({ spells: [], limit: 0.05, latest: iso(1, 3) });
    check("no spell yet", words(root).includes("That is when Device Sentinel began to count.") && words(root).includes("Nothing has been counted since"));
  }
  {
    const { root } = await page({ limit: 0.05, middle: 0.005 });
    check("a quiet house's limit is not called three times", words(root).includes("An hour is bad when 5% or more of the messages got no answer. That is far above what is usual in this house."));
    check("under one percent is not 0%", words(root).includes("In a usual hour it is under 1%."));
  }
  {
    // Half of all hours are over the middle one: on a quiet network an
    // hour stays in the usual colour up to 1%, as its words round it.
    const day = [0, 0.004, 0.0051, 0.009, 0.0149, 0.0151, 0.04, 0.05, 0.25, null];
    const hours = [{ day: S.hours[0].day, cells: Array.from({ length: 24 }, (_, i) => day[i] ?? null) }];
    const { root } = await page({ limit: 0.05, middle: 0.005, hours });
    const shade = [...root.querySelectorAll(".square")].slice(0, 10).map((s) => (s.getAttribute("style").match(/usual|above|192|worst|transparent/) || [""])[0]);
    check("an hour that reads 1% or under is a usual one", shade.join() === "usual,usual,usual,usual,usual,above,above,192,worst,transparent", shade);
    check("and the key says so", words(root).includes("1% or less, a usual hour") && !words(root).includes("under 1% or less"));
    const { root: loud } = await page({ limit: 0.09, middle: 0.03, hours });
    check("on a busier one, up to its own middle hour", words(loud).includes("3% or less, a usual hour")
      && [...loud.querySelectorAll(".square")][5].getAttribute("style").includes("usual"));
  }
  {
    const long = range(0, 60, (i) => DAY(59 - i));
    const { root } = await page({ days: long });
    const card = root.querySelector(".spellcard");
    check("beyond two weeks a square is a day", card.querySelectorAll(".square").length === 60 && card.textContent.includes("Each Day"), card.querySelectorAll(".square").length);
    check("each says its bad hours and rejoins", [...card.querySelectorAll(".square")].some((one) => one.getAttribute("title").includes("12% got no answer. 4 of 24 hours were bad. Devices rejoined 12 times.")), card.querySelectorAll(".square")[56].getAttribute("title"));
    [...card.querySelectorAll("button.chip")].find((b) => b.textContent === "14 Days").click();
    check("14 Days goes back to hours", root.querySelectorAll(".spellcard .square").length === 240 && !/NaN|undefined/.test(words(root)), root.querySelectorAll(".spellcard .square").length);
  }
  {
    const { root } = await page({ weeks: [{ ...S.weeks[0], days: 2, enough: false }, { ...S.weeks[1], enough: false }] });
    check("rejoins that were counted are shown", words(root).includes("Rejoins a day"));
    check("a week too short is not compared", words(root).includes("The week before is shown once three days of it have been counted.") && !words(root).includes("7 DAYS BEFORE"));
  }
  {
    // Two rows with nothing counted: an hour to come is not one with too
    // few messages, nor is one from before the counting, nor the latest.
    const empty = () => range(0, 24, () => null), hour = 3600e3, now = Math.floor(Date.now() / hour) * hour;
    const { root } = await page({ hours: [{ day: dayAgo(1), cells: empty() }, { day: dayAgo(0), cells: empty() }, { day: dayAgo(-1), cells: empty() }],
      from: new Date(now - 3 * hour).toISOString(), latest: new Date(now - hour).toISOString() });
    const squares = [...root.querySelectorAll(".spellcard .square")], told = (end) => squares.filter((one) => one.getAttribute("title").endsWith(end));
    check("an hour to come says so and has no frame", told(": not yet.").length >= 24 && told(": not yet.").every((one) => one.classList.contains("later") && !one.classList.contains("none")), told(": not yet.").length);
    check("the hours not counted yet", told(": not counted yet.").length === 2, told(": not counted yet.").length);
    check("two hours had too few messages", told(": too few messages to tell.").length === 2, told(": too few messages to tell.").length);
    check("the rest came before the counting", told(": before Device Sentinel began to count.").length + told(": not yet.").length + 4 === 72);
  }
  {
    const { root } = await page(null);
    check("without them the charts are as before", !root.querySelector(".spellcard") && root.querySelector("div.healthcard") !== null);
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
