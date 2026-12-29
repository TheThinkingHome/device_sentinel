// File: tools/panel_checks/check_signal_chart.js, Version: 0.33.7 (2026-12-29)
// Panel checks: the Signal chart on a device's page. Its card names
// RSSI as RSSI, its legend explains the rings drawn on days with
// railed readings, and the line where its recording began says so.
// Run with: LC_ALL=en_US.UTF-8 node check_signal_chart.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");
const { tipOn } = require("./pointing");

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
  const hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      const reply = JSON.parse(JSON.stringify(payloads[kind]));
      return extra && extra[kind] ? extra[kind](reply) : reply;
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  panel.hass = hass;
  await settle();
  return { window, panel, root: panel.shadowRoot, hass };
}
const DEVICE = payloads._ids ? payloads._ids.alpha : null;
const DAYS = 20;
const withSignal = (scale, railedOn, reports = 2 * DAYS) => ({
  device: (page) => {
    // Its reports go back further than its signal: the signal chart
    // starts where recording began.
    page.rhythm.daily = Array.from({ length: reports }, () => 3600);
    page.signal = Object.assign({}, page.signal, {
      scale, now: -60, readings_a_day: 30,
      p50: Array.from({ length: DAYS }, () => -60),
      p5: Array.from({ length: DAYS }, () => -70),
      railed_days: Array.from({ length: DAYS }, (_, i) => (railedOn.includes(i) ? 3 : 0)),
      judged: Array.from({ length: DAYS }, () => ({ normal: -62, line: -80, bad: false, low: -70 })),
    });
    return page;
  },
});

(async () => {
  console.log("The Signal chart on a device's page (0.27.3)");
  let { root } = await open(`${PREFIX}/device/${DEVICE}`, withSignal("rssi", [4, 9, 15]));
  const signalCard = (r) => [...r.querySelectorAll(".chart")].find((c) => c.querySelector(".statusline strong") && c.querySelector(".statusline strong").textContent === "Signal");
  let card = signalCard(root);
  check("An RSSI device's card says RSSI", !!card && card.querySelector(".statusline .small").textContent === "RSSI", card && card.querySelector(".statusline .small").textContent);
  const rings = card ? card.querySelectorAll('circle[fill="none"]').length : 0;
  const legend = card && card.querySelector(".legend");
  check("Three railed days draw three rings", rings === 3, rings);
  check("The legend explains the rings", !!legend && /readings stuck at the end of the scale that day/.test(legend.textContent), legend && legend.textContent);
  // Where its recording began: a line that says so (rule DASH-24).
  const began = card && card.querySelector("line.beganline");
  check("Recording began is a line", !!began, card && card.querySelectorAll("line").length);
  const told = began ? tipOn(began, 30) : [];
  check("It says when, and what that means", /^Signal recording began, \w+ \d+\. Device Sentinel has no signal readings from before this day\.$/.test(told[0] || ""), told);
  check("Nothing is written over the chart", ![...card.querySelectorAll("svg text")].some((t) => /recording/.test(t.textContent)));
  const ring = card && card.querySelector('circle[fill="none"]');
  check("A ring says what it is", !!ring && tipOn(ring).some((words) => /^Stuck readings, /.test(words)), ring && tipOn(ring));
  ({ root } = await open(`${PREFIX}/device/${DEVICE}`, withSignal("lqi", [])));
  card = signalCard(root);
  check("A link quality device's card still says link quality", !!card && card.querySelector(".statusline .small").textContent === "link quality");
  check("No rings, no legend entry for them", !!card && !/railed readings/.test(card.querySelector(".legend").textContent));
  // Link quality runs from 0 to 255, and so does its scale.
  const strong = (scale, high, low) => ({ device: (page) => {
    const base = withSignal(scale, []).device(page);
    base.signal.p50 = Array.from({ length: DAYS }, (_, i) => (i % 2 ? high : high - 9));
    base.signal.p5 = Array.from({ length: DAYS }, () => low);
    return base;
  } });
  const ends = (one) => [...one.querySelectorAll("svg text.axis")].filter((t) => /^-?\d+$/.test(t.textContent)).map((t) => Number(t.textContent));
  ({ root } = await open(`${PREFIX}/device/${DEVICE}`, strong("lqi", 255, 3)));
  check("A link quality scale stops at 0 and 255", Math.max(...ends(signalCard(root))) === 255 && Math.min(...ends(signalCard(root))) === 0, ends(signalCard(root)));
  ({ root } = await open(`${PREFIX}/device/${DEVICE}`, strong("rssi", -40, -90)));
  check("An RSSI scale is its own", Math.max(...ends(signalCard(root))) > -40 && Math.min(...ends(signalCard(root))) < -90, ends(signalCard(root)));
  // The day its comparison started again (rule SIG-21): a
  // dashed line on the chart, and a sentence saying why.
  console.log("\nA signal comparison started again (0.30.13)");
  // Five days before the page's last day, which the fixture fixes.
  const lastDay = new Date(`${payloads.device.series_end}T12:00:00`);
  const startDay = new Date(lastDay.getFullYear(), lastDay.getMonth(), lastDay.getDate() - 5, 12);
  const startIso = `${startDay.getFullYear()}-${String(startDay.getMonth() + 1).padStart(2, "0")}-${String(startDay.getDate()).padStart(2, "0")}`;
  const restartedPage = (restarted) => ({ device: (page) => {
    const base = withSignal("lqi", []).device(page);
    base.signal.restarted = restarted;
    return base;
  } });
  ({ root } = await open(`${PREFIX}/device/${DEVICE}`, restartedPage({ since: startIso, reason: "channel", before: 11, after: 20 })));
  card = signalCard(root);
  check("A dashed line marks the day", !!card && !!card.querySelector("line.restartline"));
  check("and the card says when and why", !!card && /Signal compared from \w+ \d+, when its Zigbee network moved to channel 20\./.test(card.textContent), card && card.textContent.slice(0, 400));
  ({ root } = await open(`${PREFIX}/device/${DEVICE}`, restartedPage({ since: startIso, reason: "repair" })));
  card = signalCard(root);
  check("A re-pair says it was re-paired", !!card && /Signal compared from \w+ \d+, when it was re-paired\./.test(card.textContent));
  check("The figures name the bad-day baseline NORMAL LOW", !!card && [...card.querySelectorAll("th")].some((th) => th.textContent === "NORMAL LOW")
    && ![...card.querySelectorAll("th")].some((th) => th.textContent === "ITS NORMAL"));
  ({ root } = await open(`${PREFIX}/device/${DEVICE}`, restartedPage(null)));
  card = signalCard(root);
  check("No start, no line and no sentence", !!card && !card.querySelector("line.restartline") && !/Signal compared from/.test(card.textContent));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
