// File: tools/panel_checks/check_battery_question.js, Version: 0.32.4 (2026-12-20)
// Panel checks: Device Sentinel's question about a battery's rise, at the
// top of Battery Trends and on the device page (rule BAT-06); the battery
// card's dated weeks and its rows on a phone, and "stable" where a level
// did not fall (rule BAT-18).
// Run with: LC_ALL=en_US.UTF-8 node check_battery_question.js [path/to/panel.js]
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

async function open(address, mode, extra) {
  const sent = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}${address}`, virtualConsole,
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
  panel.hass = {
    callWS: async (message) => {
      sent.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (extra && extra.__refuse && kind === "device_battery") throw new Error("Device Sentinel is not asking about this battery");
      if (kind === "device_battery") return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      const reply = JSON.parse(JSON.stringify(payloads[kind]));
      if (kind === "status") reply.dashboard = mode;
      return extra && extra[kind] ? extra[kind](reply) : reply;
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  await settle();
  // Open every box shut until opened, so the tables in them are read.
  for (const button of [...panel.shadowRoot.querySelectorAll(".otherbox button")].filter((b) => b.textContent === "Show")) {
    button.click();
    await settle();
  }
  for (const details of panel.shadowRoot.querySelectorAll("details")) details.open = true;
  await settle();
  return { window, panel, root: panel.shadowRoot, sent };
}


const DEVICE = Object.values(payloads._ids || {})[0];
const NOW = Date.now() / 1000;
const question = (over = {}) => ({ device_id: DEVICE, name: "mmWave J", from: 88, day: "2026-12-20", at: NOW - 3600,
  low: 99, now: 100, charged: false, days: 7, ...over });
const asking = (rows) => ({ battery_trends: (page) => ({ ...page, questions: rows }) });
const tabText = (root, start) => [...root.querySelectorAll(".tab")].map((t) => t.textContent).find((t) => t.startsWith(start));
const click = async (node) => { node.click(); await settle(); await settle(); };
const buttonIn = (node, words) => [...node.querySelectorAll("button")].find((b) => b.textContent === words);

(async () => {
  console.log("The question at the top of Battery Trends (rule BAT-06)");
  let page = await open("/battery-trends", "advanced", asking([question()]));
  let card = page.root.querySelector(".pane > article.rec.ask");
  check("the tab is named with the count", tabText(page.root, "Battery Trends") === "Battery Trends (1)", tabText(page.root, "Battery Trends"));
  check("the question is the first thing on the tab", page.root.querySelector(".pane").firstElementChild === card);
  check("it is titled as a question", card && card.querySelector("h3").textContent === "Was This Battery Changed?");
  const said = card ? card.textContent : "";
  check("it says the old level, the time, the level now and the lowest since",
    said.includes("mmWave J read 88% all last week.") && /Since \d{1,2}:\d{2}( [AP]M)? today it reads 100%, and its lowest reading since then is 99%\./.test(said), said);
  check("it names the device as a link to its page", card && card.querySelector("a") && card.querySelector("a").textContent === "mmWave J");
  check("it offers Yes and No", card && buttonIn(card, "Yes, I changed it") && buttonIn(card, "No"));
  check("it says what each answer does", said.includes("Yes restarts its battery history. No keeps the rise as the old battery's movement."), said);
  check("there is no tick to acknowledge it", card && !card.querySelector('input[type="checkbox"]'));
  check("it does not say how it decided", !said.includes("85%") && !said.includes("WE ARE ASKING"), said);
  await click(buttonIn(card, "Yes, I changed it"));
  let answer = page.sent.find((m) => m.type === "device_sentinel/device_battery");
  check("Yes sends yes for that device", answer && answer.action === "yes" && answer.device_id === DEVICE, answer);
  page.window.close();

  page = await open("/battery-trends", "advanced", asking([question()]));
  await click(buttonIn(page.root.querySelector("article.rec.ask"), "No"));
  answer = page.sent.find((m) => m.type === "device_sentinel/device_battery");
  check("No sends no", answer && answer.action === "no", answer);
  page.window.close();

  page = await open("/battery-trends", "advanced", { ...asking([question()]), __refuse: true });
  await click(buttonIn(page.root.querySelector("article.rec.ask"), "No"));
  const refused = page.root.querySelector("article.rec.ask .actnote.refused");
  check("a refused answer says why under the buttons", refused && refused.textContent.includes("not asking"), refused && refused.textContent);
  page.window.close();

  page = await open("/battery-trends", "simple", asking([question(), question({ device_id: "other", name: "Door", at: NOW - 30 * 3600, from: 40, now: 100, low: 100 })]));
  check("Simple asks too, every open question, and counts them", page.root.querySelectorAll("article.rec.ask").length === 2
    && tabText(page.root, "Battery Trends") === "Battery Trends (2)", tabText(page.root, "Battery Trends"));
  const older = [...page.root.querySelectorAll("article.rec.ask")][1].textContent;
  check("a rise yesterday says yesterday", /Since \d{1,2}:\d{2}( [AP]M)? yesterday/.test(older), older);
  page.window.close();

  page = await open("/battery-trends", "advanced", asking([question({ charged: true })]));
  card = page.root.querySelector("article.rec.ask");
  check("a rechargeable cell is asked if it was charged", card.querySelector("h3").textContent === "Was This Battery Charged?" && buttonIn(card, "Yes, I charged it"));
  page.window.close();

  page = await open("/battery-trends", "advanced", asking([question({ days: 2, from: 40 })]));
  check("a cell that collapsed is measured against its last two days", page.root.querySelector("article.rec.ask").textContent.includes("read 40% the two days before."));
  page.window.close();

  page = await open("/battery-trends", "advanced", asking([]));
  check("with nothing asked, no question and no count", !page.root.querySelector("article.rec.ask") && tabText(page.root, "Battery Trends") === "Battery Trends");
  page.window.close();
  page = await open("/battery-trends", "advanced");
  check("an older server's reply with no questions draws as before", tabText(page.root, "Battery Trends") === "Battery Trends" && !page.root.querySelector("article.rec.ask"));
  page.window.close();

  console.log("\nThe same question on the device page");
  const battery = (reply) => { reply.battery = { ...reply.battery, daily: Array(40).fill(0).map((_, i) => 12 - i * 0.1),
    now: 8, threshold: 10, readable: true, weeks: [10.29, 11.86, 11.57, 9.57, 7.86], words: "Below the threshold, falling and speeding up",
    left: "about 1 to 3 weeks", left_soon: true, reading: "accelerating" }; return reply; };
  const withQuestion = () => ({ device: (reply) => { battery(reply); reply.identity.battery_question = question(); return reply; } });
  for (const mode of ["advanced", "simple"]) {
    page = await open(`/device/${DEVICE}`, mode, withQuestion());
    const line = page.root.querySelector(".askline");
    check(`${mode}: a line at the top of the Battery card`, line && line.closest(".chart") && line.closest(".chart").textContent.includes("Battery"), line && line.outerHTML.slice(0, 200));
    check(`${mode}: it asks and says the levels`, line && line.querySelector(".q").textContent === "Was this battery changed?"
      && /It read 88% all last week and 100% since \d{1,2}:\d{2}( [AP]M)? today\./.test(line.textContent), line && line.textContent);
    await click(buttonIn(line, "Yes, I changed it"));
    answer = page.sent.find((m) => m.type === "device_sentinel/device_battery");
    check(`${mode}: Yes sends yes`, answer && answer.action === "yes", answer);
    page.window.close();
  }
  page = await open(`/device/${DEVICE}`, "advanced", { device: battery });
  check("a device with nothing asked has no line", page.root.querySelector(".figwide") && !page.root.querySelector(".askline"));
  page.window.close();

  console.log("\nThe battery card's weeks (rule BAT-18)");
  const weeks = { device: battery };
  page = await open(`/device/${DEVICE}`, "advanced", weeks);
  const heads = [...page.root.querySelectorAll(".figwide th")];
  const dates = heads.map((th) => (th.querySelector(".weekdates") || {}).textContent).filter(Boolean);
  check("each week has its dates under its name", dates.length === 5, dates);
  const yesterday = new Date(Date.now() - 86400000).getDate();
  check("this week ends yesterday", new RegExp(`[\\u2013]${yesterday}$|\\u2013\\w+ ${yesterday}$`).test(dates[4] || ""), [dates[4], yesterday]);
  check("seven days each, joined with a dash", dates.every((d) => /^[A-Z][a-z]{2} \d{1,2}\u2013([A-Z][a-z]{2} )?\d{1,2}$/.test(d)), dates);
  const changes = [...page.root.querySelectorAll(".figwide tbody td .small")].map((n) => n.textContent);
  check("a week above the one before reads stable, never up", changes.join("|") === "|stable|down 0.3|down 2.0|down 1.7" && !changes.some((c) => c.startsWith("up")), changes);
  const rows = [...page.root.querySelectorAll(".fignarrow table.figrows tbody tr")].map((tr) => tr.firstChild.firstChild.textContent);
  check("on a phone the weeks are rows, newest first", rows.join("|") === "This week|7 days ago|14 days ago|21 days ago|28 days ago", rows);
  const kv = page.root.querySelector(".fignarrow .figkv");
  check("READING and LEFT sit above the rows", kv && kv.textContent.includes("READING") && kv.textContent.includes("about 1 to 3 weeks"), kv && kv.textContent);
  const css = [...page.root.querySelectorAll("style")].map((s) => s.textContent).join("\n");
  check("a narrow screen puts the wide table away", /@media \(max-width: 640px\)\s*\{\s*\.figwide \{ display: none; \}\s*\.fignarrow \{ display: block; \}/.test(css));
  check("the rows are hidden on a wide screen", /\.fignarrow \{ display: none; \}/.test(css));
  page.window.close();

  console.log("\nStable, never up, on Battery Trends (rule BAT-18)");
  page = await open("/battery-trends", "advanced", { battery_trends: (reply) => {
    reply.models = [{ maker: "Acme", model: "Soil", cells: 2, rate: 0.5, typical: 60, lowest: 55, lowest_name: "Soil",
      lowest_id: DEVICE, learning: false, alone: false, types: [["AAA", 2]] }];
    reply.others = [
      { device_id: DEVICE, name: "Hall Lock", level: 40, state: "holding", words: "", ceiling: 60 },
      { device_id: "c2", name: "Soil", level: 30, state: "holding", words: "Coarse, not judged", ceiling: 60 },
      { device_id: "c3", name: "Leak", level: 25, state: "holding", words: "Learning", ceiling: 60 },
      { device_id: "c4", name: "Remote", level: 90, state: "not_judged", ceiling: 60 },
    ];
    return reply;
  } });
  const text = page.root.querySelector(".pane").textContent;
  check("no rate reads up", !/\bup \d/.test(text), text.match(/up \d[^ ]*/g));
  check("a model whose weeks rose reads stable", text.includes("stable"));
  check("a cell holding its charge reads Stable", text.includes("Stable"));
  check("a coarse cell reads Coarse, not judged", text.includes("Coarse, not judged"));
  check("a cell without four weeks reads Learning", text.includes("Learning"));
  page.window.close();

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
