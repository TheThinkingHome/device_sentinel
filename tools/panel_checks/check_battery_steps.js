// File: tools/panel_checks/check_battery_steps.js, Version: 0.30.16 (2026-12-01)
// Panel checks: how a battery reports, on the device page and on Battery
// Trends.
// Run with: LC_ALL=en_US.UTF-8 node check_battery_steps.js [path/to/panel.js]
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
  // Other Cells opens shut on Battery Trends (rule BAT-18): opened here,
  // so its table can be read.
  const show = panel.shadowRoot && [...panel.shadowRoot.querySelectorAll(".otherbox button")].find((b) => b.textContent === "Show");
  if (show) { show.click(); await settle(); }
  await settle();
  return { window, panel, root: panel.shadowRoot };
}

const selected = (root) => {
  const tab = root.querySelector('.tab[aria-selected="true"]');
  return tab ? tab.textContent : null;
};
const clickTab = (root, name) => [...root.querySelectorAll(".tab")].find((b) => b.textContent === name).click();
const where = (window) => window.location.pathname + window.location.search;
const backLink = (root) => {
  const link = root.querySelector(".pane > p:first-child a");
  return link ? { text: link.textContent, href: link.getAttribute("href") } : null;
};

const text = (root) => root.querySelector(".pane").textContent;

const DEVICE = payloads._ids.bravo;
const rows = (root) => [...root.querySelectorAll("tr:not(.kvgroup)")].map((tr) => [...tr.children].map((c) => c.textContent));

(async () => {
  console.log("The device page");
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      device: (d) => ({ ...d, identity: { ...d.identity, battery_steps: "Coarse" } }),
    });
    // In plain words: "Coarse" reads as the steps it takes.
    const row = rows(root).find((cells) => cells[0] === "Battery reports in");
    check("has a Battery reports in row", !!row, rows(root).map((r) => r[0]));
    check("reading the step in plain words", row && row[1] === "steps of 5% or more", row);
    const order = rows(root).map((r) => r[0]);
    check("beneath Powered by", order.indexOf("Battery reports in") === order.indexOf("Powered by") + 1, order);
  }
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      device: (d) => ({ ...d, identity: { ...d.identity, battery_steps: "" } }),
    });
    check("a device with no battery has no such row", !rows(root).some((cells) => cells[0] === "Battery reports in"));
  }
  // A coarse cell is judged by the low threshold alone, never read as
  // steady (rule BAT-10).
  {
    const coarse = { daily: [50, 50, 40, 40, 30], now: 30, threshold: 15, ceiling: 45, readable: true, short: false,
      coarse: true, weeks: [50, 40, 30], reading: "", sentence: "", falling: false, left: null, forecasts: [] };
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, { device: (d) => ({ ...d, battery: coarse }) });
    const said = text(root);
    check("a coarse cell says Coarse", said.includes("Coarse: this battery reports its level in large steps"), said.slice(0, 400));
    check("and never Steady", !said.includes("Steady: no week has fallen"));
  }
  console.log("Battery Trends");
  // The total counted from the same cells as its parts (rule BAT-18).
  {
    const { root } = await open(`${PREFIX}/battery-trends`, {
      battery_trends: (b) => ({ ...b, cells: 1, others: [
        { device_id: DEVICE, name: "Old Cell", level: 90, rate: 0, days: 20, steps: "Smooth" },
        { device_id: "new-cell", name: "New Cell", level: 100, rate: 0, days: 3, steps: "" },
      ] }),
    });
    const said = text(root);
    check("the total adds up to its parts", said.includes("2 cells report a level. 0 crossed the threshold, 0 voltage falling, 0 accelerating, 0 charge falling at a steady pace, 2 not judged or steady."), said.slice(0, 600));
  }
  {
    const { root } = await open(`${PREFIX}/battery-trends`, {
      battery_trends: (b) => ({ ...b, others: [{ device_id: DEVICE, name: "Office Temp/Humid", level: 30, rate: -1.4, days: 14, steps: "Coarse" }] }),
    });
    const heads = [...root.querySelectorAll("th")].map((th) => th.textContent);
    check("the steady table has a STEPS column", heads.includes("STEPS"), heads);
    const row = rows(root).find((cells) => cells[0] === "Office Temp/Humid");
    // STEPS is followed by CELL and MODEL, A WEEK (rule BAT-16).
    const table = [...root.querySelectorAll("table")].find((t) => [...t.querySelectorAll("th")].some((th) => th.textContent === "STEPS"));
    const own = table ? [...table.querySelectorAll("th")].map((th) => th.textContent) : [];
    check("the coarse cell says so", row && row[own.indexOf("STEPS")] === "Coarse", row);
  }
  console.log(`${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
