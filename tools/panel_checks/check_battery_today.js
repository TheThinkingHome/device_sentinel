// File: tools/panel_checks/check_battery_today.js, Version: 0.32.2 (2026-12-18)
// Panel checks: today's high, low and reading now beside a battery's
// level, and today's high as the last point of its charts (rule BAT-17).
// Run with: LC_ALL=en_US.UTF-8 node check_battery_today.js [path/to/panel.js]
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
    config: extra && extra.__config ? extra.__config : undefined,
  };
  await settle();
  // Other Cells opens shut on Battery Trends (rule BAT-18): opened here,
  // so its table can be read.
  const show = panel.shadowRoot && [...panel.shadowRoot.querySelectorAll(".otherbox button")].find((b) => b.textContent === "Show");
  if (show) { show.click(); await settle(); }
  await settle();
  return { window, panel, root: panel.shadowRoot };
}

const text = (root) => root.querySelector(".pane").textContent;
const DEVICE = payloads._ids ? payloads._ids.bravo : null;
const button = (root, name) => [...root.querySelectorAll("button")].find((b) => b.textContent.trim() === name);

// Door 2nd Bedroom's last 30 days, its reading now 0% and today 0 to 6.5%.
const DOOR = [10.5, 10, 11, 2.5, 13, 14, 13.5, 14, 13, 12, 11, 9.5, 10, 9.5, 13, 13.5, 14, 10, 11, 10, 9, 9, 12, 12, 14, 11, 0, 10, 8, 7.5, 8, 7];
const battery = (today) => ({
  daily: DOOR, now: 0, threshold: 10, ceiling: 30, readable: true, coarse: false,
  weeks: [10, 12.9, 11.4, 11, 7.4], reading: "accelerating", words: "Below the threshold, falling and speeding up",
  sentence: "Battery charge is below the 10% threshold and falling.", falling: true, stopped: false,
  left: "about 1 to 3 weeks", left_soon: true, target: 0, days_setting: 30,
  projection: { curved: false, level: 0, start: 6.72, from_ago: 1, target: 0, near: 8.2, far: 21.4, centre: 21.4,
    near_path: [-0.72778, 0], far_path: [-0.29979, 0] },
  today,
});
const withBattery = (b) => ({ device: (page) => {
  page.battery = b; page.series_end = "2026-12-17"; page.history_days = 30; return page;
} });
const TODAY = { high: 6.5, low: 0 };

(async () => {
  console.log("The device page, today 0 to 6.5%");
  const a = await open(`${PREFIX}/device/${DEVICE}`, withBattery(battery(TODAY)));
  check("the card says the reading now and today's range", text(a.root).includes("0% now, today 0 to 6.5%"), text(a.root).match(/.{0,10}now.{0,30}/));
  const levelCell = a.root.querySelector("table.figures tbody td");
  check("LEVEL says today's range under the reading", levelCell.textContent === "0%today 0 to 6.5%", levelCell.textContent);
  const label = a.root.querySelector("text.todaylabel");
  check("the history chart says today's three values", label && label.textContent === "today: high 6.5%, low 0%, now 0%", label && label.textContent);
  const high = a.root.querySelector("circle.todayhigh");
  const line = a.root.querySelector("line.todayline");
  check("today's high is the daily line's last point, at the right edge", !!high && !!line
    && Number(high.getAttribute("cx")) === 1090 && line.getAttribute("x2") === high.getAttribute("cx"), high && high.getAttribute("cx"));
  check("the last date under the chart is today", [...a.root.querySelectorAll("text.axis")].some((t) => t.textContent === "Dec 18"));
  check("the help line says what each point is",
    text(a.root).includes("Each point is the day's highest reading. Today's point is its highest so far."));

  console.log("The Future chart");
  button(a.root, "Future").click();
  await settle();
  const fLabel = a.root.querySelector(".futurechart text.todaylabel");
  check("today's three values in words", fLabel && fLabel.textContent === "today: high 6.5%, low 0%, now 0%", fLabel && fLabel.textContent);
  const fHigh = a.root.querySelector(".futurechart circle.todayhigh");
  const kept = a.root.querySelector(".futurechart circle:not(.todayhigh)");
  check("today's high drawn as every kept day is", !!fHigh && fHigh.getAttribute("r") === kept.getAttribute("r")
    && fHigh.getAttribute("fill") === kept.getAttribute("fill") && fHigh.getAttribute("fill-opacity") === kept.getAttribute("fill-opacity"));
  check("no dot for the reading now", !a.root.querySelector(".futurechart circle[stroke='#fff']"));
  check("the help line under it", text(a.root).includes("Each point is the day's highest reading. Today's point is its highest so far."));

  console.log("Not heard yet today");
  const b = await open(`${PREFIX}/device/${DEVICE}`, withBattery(battery(null)));
  check("the card says the reading now alone", text(b.root).includes("0% now") && !text(b.root).includes("today 0"));
  check("no point at today", !b.root.querySelector("circle.todayhigh") && !b.root.querySelector("text.todaylabel"));
  check("the last date is yesterday", [...b.root.querySelectorAll("text.axis")].some((t) => t.textContent === "Dec 17"));
  check("the help line without today", text(b.root).includes("Each point is the day's highest reading.")
    && !text(b.root).includes("Today's point"));

  console.log("Held at one level all day");
  const c = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ ...battery({ high: 7, low: 7 }), now: 7 }));
  check("no range said when the low and high are the same", text(c.root).includes("7% now") && !text(c.root).includes("today 7 to"));
  check("the chart still says the day", c.root.querySelector("text.todaylabel").textContent === "today: high 7%, low 7%, now 7%");

  console.log("Today's high above every kept day, as a new battery put in today");
  const d = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ ...battery({ high: 100, low: 4 }), now: 100, falling: false,
    projection: null, left: null, left_soon: false, words: "Level", sentence: "" }));
  const dHigh = d.root.querySelector("circle.todayhigh");
  const tops = [...d.root.querySelectorAll("text.axis")].map((t) => t.textContent).filter((w) => /^[0-9]+%$/.test(w));
  check("the scale holds today's high", tops.includes("100%") && Number(dHigh.getAttribute("cy")) >= 19.9, [tops, dHigh.getAttribute("cy")]);

  console.log("The threshold near the top of the chart");
  const e = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ ...battery({ high: 10, low: 9 }), now: 9,
    daily: DOOR.map((v) => Math.max(2, Math.min(10, v))) }));
  const eLabel = e.root.querySelector("text.todaylabel");
  const eThreshold = [...e.root.querySelectorAll("text.axis")].find((t) => t.textContent.startsWith("your threshold"));
  check("today's words clear the threshold's", !eThreshold
    || Math.abs(Number(eLabel.getAttribute("y")) - Number(eThreshold.getAttribute("y"))) >= 14,
    [eLabel.getAttribute("y"), eThreshold && eThreshold.getAttribute("y")]);

  console.log("Battery Trends");
  const row = { device_id: "w", name: "Door Swing", type: null, level: 0, steps: "Smooth", days: 60, month_drop: 4,
    cell: null, lithium: null, model_pace: null, state: "low", words: "Below the threshold, falling and speeding up",
    swing: false, left: "empty in about 1 to 3 weeks", today: TODAY };
  const t = await open(`${PREFIX}/battery-trends`, { battery_trends: (page) => {
    page.problems = [row];
    page.others = [{ ...row, device_id: "s", name: "Leak Sink", level: 57, state: "steady", words: "Level", today: { high: 58, low: 57 } },
      { ...row, device_id: "q", name: "Door Quiet", level: 80, state: "steady", words: "Level", today: { high: 80, low: 80 } }];
    page.models = [{ maker: "Third Reality", model: "Door sensor", cells: 2, rate: -1, typical: 40, lowest: 0, lowest_today: TODAY,
      lowest_name: "Door Swing", lowest_id: "w", learning: false, alone: false, types: [["", 2]] }];
    return page;
  } });
  const cells = (name) => {
    const tr = [...t.root.querySelectorAll("tr")].find((r) => r.children[0] && r.children[0].textContent === name);
    return tr ? [...tr.children].map((td) => td.textContent) : [];
  };
  check("Batteries With Problems says today's range under the level", cells("Door Swing").includes("0%today 0 to 6.5%"), cells("Door Swing"));
  check("Other Devices too", cells("Leak Sink").includes("57%today 57 to 58%"), cells("Leak Sink"));
  check("and nothing when the day held one level", cells("Door Quiet").includes("80%"), cells("Door Quiet"));
  const model = [...t.root.querySelectorAll("tr")].find((r) => r.textContent.startsWith("Third Reality Door sensor"));
  check("By Model says the lowest device's range", !!model && model.textContent.includes("0%today 0 to 6.5%"), model && model.textContent);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
