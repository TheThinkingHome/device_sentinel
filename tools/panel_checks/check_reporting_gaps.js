// File: tools/panel_checks/check_reporting_gaps.js, Version: 0.30.15 (2026-11-30)
// Panel checks: the Reporting Gaps section of an integration that reports
// on a schedule (rule UP-20), and the words on how Tado's devices are
// judged above their list (rule STACK-20).
// Run with: LC_ALL=en_US.UTF-8 node check_reporting_gaps.js [path/to/panel.js]
// The harness behaves like Home Assistant's router: whenever the
// address changes, by a link, a pushState or the back button, it hands
// the panel its new route, which is how the panel learns where it is.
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

const bars = (steps, regular, counts) => steps.map(([step, label]) => ({ step, label, days: counts[step] || 0 }));
const STEPS = [[5, "5 min"], [10, "10 min"], [15, "15 min"], [20, "20 min"], [25, "25 min"], [30, "30 min"],
  [35, "35 min"], [40, "40 min"], [45, "45 min"], [50, "50 min"], [55, "55 min"], [60, "1 h"], [75, "1 h 15"], [90, "1 h 30"]];
const TADO_GAPS = {
  intro: ["These charts are for Tado's integration, not its devices.", "Each bar is a gap between updates."],
  charts: [
    { title: "Last 180 Days", detail: "47 days recorded · regular at 10 days", need: 10, regular: 30,
      bars: bars(STEPS, 30, { 5: 47, 10: 22, 20: 12, 30: 31, 90: 2 }) },
    { title: "Last 14 Days", detail: "14 days recorded · regular at 3 days", need: 3, regular: 20,
      bars: bars(STEPS, 20, { 5: 14, 10: 9, 20: 3, 30: 2, 90: 1 }) },
  ],
  floor: 30,
  floor_words: "Tado's known gap",
  lines: ["Tado's gap measured 30 minutes from the last 180 days and 20 minutes from the last 14 days.",
    "Tado is listed as Stopped Updating after 60 minutes with no update from any Tado device."],
};

(async () => {
  console.log("Tado's page");
  const tado = await open(`${PREFIX}/integration/tado`, {
    integration: (p) => ({ ...p, domain: "tado", name: "Tado", gaps: TADO_GAPS,
      devices_words: "Each Tado device is judged by its own Connection State sensor." }),
  });
  // What the page shows, without the style sheet's own comments.
  const textOf = (root) => [...root.children].filter((n) => n.tagName !== "STYLE").map((n) => n.textContent).join(" ");
  const text = textOf(tado.root);
  const headings = [...tado.root.querySelectorAll("h3.section")].map((h) => h.textContent);
  check("a Reporting Gaps heading, after the outages and before the devices",
    headings.findIndex((h) => h.startsWith("Outages")) < headings.indexOf("Reporting Gaps")
    && headings.indexOf("Reporting Gaps") < headings.findIndex((h) => h.startsWith("Devices")), headings);
  const boxes = [...tado.root.querySelectorAll(".rulebox")];
  check("two charts", boxes.length === 2, boxes.length);
  check("each titled with its days recorded",
    boxes[0].textContent.includes("Last 180 Days · 47 days recorded · regular at 10 days")
    && boxes[1].textContent.includes("Last 14 Days · 14 days recorded · regular at 3 days"), boxes.map((b) => b.textContent.slice(0, 60)));
  const blue = boxes.map((box) => [...box.querySelectorAll(".gaps > div:not(.needline)")]
    .map((bar, i) => (bar.classList.contains("grey") ? null : STEPS[i][1])).filter(Boolean));
  check("each chart's longest regular gap is the one blue bar", JSON.stringify(blue) === JSON.stringify([["30 min"], ["20 min"]]), blue);
  const outlined = boxes.map((box) => [...box.querySelectorAll(".gaps > div.floor")].length);
  check("Tado's known gap outlined on both", JSON.stringify(outlined) === "[1,1]", outlined);
  const line = boxes[0].querySelector(".needline");
  check("a dashed line at the days needed", line && /bottom:\s*\d/.test(line.getAttribute("style")), line && line.getAttribute("style"));
  const empty = boxes[0].querySelectorAll(".gaps > div:not(.needline)")[2];
  check("a gap never seen draws no bar", /height:\s*0%/.test(empty.getAttribute("style")), empty.getAttribute("style"));
  check("the result lines under the charts", text.includes("the larger") || text.includes("Tado's gap measured 30 minutes"), null);
  check("the legend names the known gap", text.includes("Outlined: Tado's known gap."), null);
  check("the words on how its devices are judged, above their list",
    text.indexOf("Each Tado device is judged by its own Connection State sensor.") > text.indexOf("Reporting Gaps"), null);
  check("never the words behind it", !/behind it/i.test(text), null);

  console.log("An integration that does not report on a schedule");
  const other = await open(`${PREFIX}/integration/zha`, {
    integration: (p) => ({ ...p, domain: "zha", name: "ZHA", gaps: null, devices_words: null }),
  });
  const otherText = [...other.root.children].filter((n) => n.tagName !== "STYLE").map((n) => n.textContent).join(" ");
  check("no Reporting Gaps", !otherText.includes("Reporting Gaps") && !other.root.querySelector(".gaplabels"),
    [otherText.includes("Reporting Gaps"), Boolean(other.root.querySelector(".gaplabels")), otherText.slice(0, 300)]);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
