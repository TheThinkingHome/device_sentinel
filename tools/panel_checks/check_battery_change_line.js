// File: tools/panel_checks/check_battery_change_line.js, Version: 0.33.2 (2026-12-28)
// Panel checks: the old battery's curve kept on the charts, with a green
// line where the battery was changed or charged (rule BAT-17).
// Run with: LC_ALL=en_US.UTF-8 node check_battery_change_line.js [path/to/panel.js]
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

// Sixty days of the old battery falling to 12%, then ten of the new one.
const OLD = Array.from({ length: 60 }, (_, i) => 60 - 0.8 * i);
const NEW = Array.from({ length: 10 }, (_, i) => 97 - 0.3 * i);
const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const battery = (over) => ({
  daily: NEW, now: 94, threshold: 15, readable: true, weeks: [null, null, null, 97, 95], reading: "",
  fit: null, sentence: "", falling: false, left: null, left_soon: false, projection: null, days_setting: 90, ...over,
});
const withBattery = (over, dashboard = "advanced") => ({
  status: (st) => ({ ...st, dashboard }),
  device: (page) => ({ ...page, series_end: dayAgo(1), battery: battery(over) }),
});
const CHANGED = { history: [...OLD, ...NEW], changes: [{ day: dayAgo(10), done: "changed" }] };
const press = async (root, label) => { [...root.querySelectorAll("button")].find((b) => b.textContent === label).click(); await settle(); };
const line = (scope) => scope.querySelector("line.changeline");
// What pointing at it says (rule DASH-24).
const label = (scope) => (line(scope) ? tipOn(line(scope)) : []);
const words = (done) => `Battery ${done}, ${new Date(`${dayAgo(10)}T12:00:00`).toLocaleDateString([], { month: "short", day: "numeric" })}.${done === "charged" ? " The readings before this line are from before the charge."
  : " The readings before this line are the old battery's. The new battery's begin here."}`;
// Whether any smoothed line runs from one side of the change to the other.
const crosses = (scope, at) => [...scope.querySelectorAll("polyline")].some((l) => {
  const xs = l.getAttribute("points").trim().split(/\s+/).map((pt) => Number(pt.split(",")[0]));
  return Math.min(...xs) < at - 1 && Math.max(...xs) > at + 1;
});

(async () => {
  console.log("The device page's chart");
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, withBattery(CHANGED));
    await press(root, "90 Days");
    const pane = root.querySelector(".pane");
    check("a line where the battery was changed, with its day", label(pane)[0] === words("changed"), label(pane));
    check("and nothing about it is written on the chart", ![...pane.querySelectorAll(".chart svg text")].some((t) => /Battery changed/.test(t.textContent)));
    const mark = line(pane);
    check("green and thick", !!mark && mark.getAttribute("stroke").includes("success-color") && Number(mark.getAttribute("stroke-width")) === 4);
    check("no smoothed line runs from the old battery to the new", !!mark && !crosses(mark.closest("svg"), Number(mark.getAttribute("x1"))));
    const before = [...mark.closest("svg").querySelectorAll("polyline, line, circle, rect")].filter((n) => {
      const x = Number(n.getAttribute("cx") || n.getAttribute("x1") || n.getAttribute("x"));
      return x > 60 && x < Number(mark.getAttribute("x1")) - 30;
    });
    check("the old battery's days are drawn before it", before.length > 20, before.length);
  }
  console.log("The Future view");
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ ...CHANGED, falling: true, left: "about 9 months",
      projection: { curved: false, level: 94, near: 260, far: 290, centre: 270, near_path: [-0.3, 0], far_path: [-0.27, 0] } }));
    await press(root, "Future");
    const future = root.querySelector(".futurechart");
    check("the same line there", !!future && label(future)[0] === words("changed"), future && label(future));
    check("and no smoothed line across it", !!future && !crosses(future, Number(line(future).getAttribute("x1"))));
    check("every kept day of both batteries as a dot", future.querySelectorAll("circle:not(.todayhigh)").length === 70,
      future.querySelectorAll("circle:not(.todayhigh)").length);
  }
  console.log("Simple's chart");
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, withBattery(CHANGED, "simple"));
    check("the same line there", label(root.querySelector(".pane"))[0] === words("changed"), label(root.querySelector(".pane")));
  }
  console.log("A rechargeable, and a battery never changed");
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ ...CHANGED, changes: [{ day: dayAgo(10), done: "charged" }] }));
    await press(root, "90 Days");
    check("a charge is named as one", label(root.querySelector(".pane"))[0] === words("charged"), label(root.querySelector(".pane")));
    const plain = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ daily: OLD, now: 12, history: OLD, changes: [] }));
    await press(plain.root, "90 Days");
    check("no change, no line", !line(plain.root.querySelector(".pane")));
    const older = await open(`${PREFIX}/device/${DEVICE}`, withBattery({ daily: OLD, now: 12 }));
    await press(older.root, "90 Days");
    check("an older server's answer draws as before", !line(older.root.querySelector(".pane"))
      && older.root.querySelectorAll(".pane svg").length > 0);
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
