// File: tools/panel_checks/check_firmware_lines.js, Version: 0.33.2 (2026-12-28)
// Panel checks: a purple line on each graph where the device, its
// coordinator, hub or Zigbee2MQTT was updated, and the firmware history (rule DEV-15).
// Run with: LC_ALL=en_US.UTF-8 node check_firmware_lines.js [path/to/panel.js]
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

// Sixty days of the old battery falling to 12%, then ten of the new one.
const DAYS = 60;
const dayAgo = (n) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const at = (n, hour = 12) => { const d = new Date(); d.setHours(hour, 0, 0, 0); d.setDate(d.getDate() - n); return d.toISOString(); };
const up = (n, own, name, from, to, hour) => ({ own, name, from, to, day: dayAgo(n), at: at(n, hour) });
const FIRMWARE = { current: "1.2", history: [{ version: "1.0", since: at(55) }, { version: "1.1", since: at(40) }, { version: "1.2", since: at(12) }] };
const OWN = [up(40, true, null, "1.0", "1.1"), up(12, true, null, "1.1", "1.2")];
const NET = [up(25, false, "SLZB-06M", "zigbee 20250220", "zigbee 20261208")];
const flat = (v) => Array.from({ length: DAYS }, () => v);
const page = (updates, over = {}, dashboard = "advanced") => ({
  status: (st) => ({ ...st, dashboard }),
  device: (p) => ({ ...p, series_end: dayAgo(1), updates,
    identity: { ...p.identity, firmware: FIRMWARE },
    battery: { daily: Array.from({ length: DAYS }, (_, i) => 90 - i), now: 30, threshold: 15, readable: true, weeks: [], reading: "", fit: null,
      sentence: "", falling: true, left: "about 5 weeks", left_soon: false, days_setting: 90,
      projection: { curved: false, level: 30, near: 30, far: 40, centre: 35, near_path: [-1, 0], far_path: [-0.8, 0] } },
    signal: { ...p.signal, scale: "lqi", p5: flat(80), p50: flat(100), railed_days: flat(0), judged: [], now: 100 },
    rhythm: { ...p.rhythm, daily: flat(3600), windows: flat(7200), trimmed: flat(7200), lognormal: [], rule: [], deciding: [], aside: [] },
    ...over }),
});
const press = async (root, label) => { [...root.querySelectorAll("button")].find((b) => b.textContent.startsWith(label)).click(); await settle(); };
const lines = (scope) => [...scope.querySelectorAll("line.updateline")];
const charts = (root) => [...root.querySelectorAll(".chart svg")];
const show = async (updates, over, dashboard) => {
  const { root, panel, window } = await open(`${PREFIX}/device/${DEVICE}`, page(updates, over, dashboard));
  if (dashboard !== "simple") await press(root, "All");
  return { root, panel, window };
};

(async () => {
  console.log("The lines");
  {
    const { root } = await show([...OWN.slice(0, 1), ...NET, ...OWN.slice(1)]);
    const all = charts(root);
    check("three graphs, each with a line for each update", all.length === 3 && all.every((c) => lines(c).length === 3), all.map((c) => lines(c).length));
    const [first, net, last] = lines(all[0]);
    check("purple, and not the battery change's green", lines(all[0]).every((l) => l.getAttribute("stroke").includes("purple")));
    check("solid for the device's own", !first.getAttribute("stroke-dasharray") && !last.getAttribute("stroke-dasharray"));
    check("dashed for what it reports through", !!net.getAttribute("stroke-dasharray"));
    check("in the order of their days", Number(first.getAttribute("x1")) < Number(net.getAttribute("x1")) && Number(net.getAttribute("x1")) < Number(last.getAttribute("x1")));
    const told = lines(all[0]).map((l) => tipOn(l, 60)[0]);
    check("each says what changed, from and to what", told[0].includes("this device's firmware changed from 1.0 to 1.1.")
      && told[1].includes("SLZB-06M's firmware changed from zigbee 20250220 to zigbee 20261208.") && told[2].includes("changed from 1.1 to 1.2."), told);
    check("and why it is there", told[1].endsWith("This device reports through it. If this device got better or worse from here, the update may be the reason.")
      && !told[0].includes("reports through"), told);
    check("the same on each graph", all.every((c) => tipOn(lines(c)[1], 60).join() === told[1]), all.map((c) => tipOn(lines(c)[1], 60)));
    check("the line told is drawn thicker", net.classList.contains("lit") && !first.classList.contains("lit"));
    check("none is named on the chart", !root.querySelector("text.updatelabel, text.changelabel"));
    check("the legend names both kinds", text(root).includes("this device's firmware was updated") && text(root).includes("its coordinator, hub or Zigbee2MQTT was updated"));
    check("away from every line, nothing is told", tipAt(all[0], Number(net.getAttribute("x1")) + 30, 19).length === 0, tipAt(all[0], Number(net.getAttribute("x1")) + 30, 19));
    // The day's values under the pointer.
    const x = Number(net.getAttribute("x1"));
    const hit = [...all[0].querySelectorAll("rect[fill=transparent]")].find((r) => Number(r.getAttribute("x")) <= x && x < Number(r.getAttribute("x")) + Number(r.getAttribute("width")));
    hit.dispatchEvent(new (root.host.ownerDocument.defaultView.Event)("mouseenter"));
    check("the day's values say it too", root.querySelector(".readout").textContent.includes("SLZB-06M updated from zigbee 20250220"), root.querySelector(".readout").textContent);
    await press(root, "Show as table");
    check("and the table has a column for it", [...root.querySelectorAll("table.days th")].map((h) => h.textContent).includes("UPDATES")
      && root.querySelector("table.days").textContent.includes("firmware updated from 1.1 to 1.2"));
    await press(root, "14 Days");
    check("a shorter range keeps only its own", charts(root).every((c) => lines(c).length === 1), charts(root).map((c) => lines(c).length));
  }
  console.log("Two on one day, crowded days, and none");
  {
    const { root } = await show([up(12, false, "SLZB-06M", "a", "core v2", 9), up(12, true, null, "1.1", "1.2", 11)]);
    check("one line for one day, solid where one is the device's own", charts(root).every((c) => lines(c).length === 1
      && !lines(c)[0].getAttribute("stroke-dasharray")));
    const both = tipOn(lines(charts(root)[0])[0], 60)[0];
    check("and it tells both", both.includes("SLZB-06M's firmware changed from a to core v2.") && both.includes("this device's firmware changed from 1.1 to 1.2."), both);
    const many = Array.from({ length: 9 }, (_, i) => up(28 - 3 * i, false, "SLZB-06", `${i}`, `core v3.4.${i}`));
    const busy = await show(many);
    const c = charts(busy.root)[0];
    check("every update has its line", lines(c).length === 9, lines(c).length);
    const all = lines(c).map((l) => tipOn(l, 60).join(" "));
    check("and every line tells its own", all.every((words, i) => words.includes(`to core v3.4.${i}.`)), all);
    const none = await show([]);
    check("no update: no line, no legend, no column", !lines(none.root).length && !text(none.root).includes("was updated"));
    await press(none.root, "Show as table");
    check("  and no empty column", ![...none.root.querySelectorAll("table.days th")].some((h) => h.textContent === "UPDATES"));
    const old = await show(undefined);
    check("an older server's answer draws as before", !lines(old.root).length && charts(old.root).length === 3);
  }
  console.log("Beside a battery change, and in the Future view");
  {
    const battery = { changes: [{ day: dayAgo(12), done: "changed" }] };
    const { root } = await show(OWN, {});
    await press(root, "Future");
    const future = root.querySelector(".futurechart");
    check("the Future view has them", !!future && lines(future).length === 2, future && lines(future).length);
    const both = await open(`${PREFIX}/device/${DEVICE}`, { ...page(OWN), device: (p) => { const q = page(OWN).device(p); Object.assign(q.battery, battery, { history: q.battery.daily }); return q; } });
    await press(both.root, "All");
    const c = charts(both.root)[0];
    const near = tipOn(c.querySelector("line.changeline"), 60);
    check("a battery change and an update side by side are both told", lines(c).length === 2 && near.length >= 1
      && near.some((words) => words.startsWith("Battery changed")), near);
  }
  console.log("Simple");
  {
    const { root } = await show(OWN, {}, "simple");
    check("Simple has no firmware lines", !lines(root).length && !text(root).includes("Firmware"));
  }
  console.log("The firmware history");
  {
    const { root, panel, window } = await show([...OWN.slice(0, 1), ...NET, ...OWN.slice(1)]);
    const link = [...root.querySelectorAll("button.linkbtn")].find((b) => b.textContent === "1.2");
    check("the version is a link", !!link);
    link.click(); await settle();
    const dialog = root.querySelector("dialog.history");
    const rows = [...dialog.querySelectorAll("tbody tr")].map((tr) => [...tr.children].slice(1).map((td) => td.textContent).join(" / "));
    check("it opens the history, newest first", rows.join("|") === "This device / 1.2 / 1.1|SLZB-06M / zigbee 20261208 / zigbee 20250220|This device / 1.1 / 1.0|This device / 1.0 / ", rows);
    check("the first version says when it was first seen", dialog.querySelector("tbody tr:last-child td").textContent.startsWith("First seen "));
    panel._paintDevicePage(); await settle();
    check("a refresh of the page leaves it open", !!root.querySelector("dialog.history"));
    link.click(); await settle();
    check("one at a time", root.querySelectorAll("dialog.history").length === 1);
    [...root.querySelectorAll("dialog.history button")].find((b) => b.textContent === "Close").click(); await settle();
    check("Close closes it", !root.querySelector("dialog.history"));
    link.click(); await settle();
    window.history.pushState(null, "", `${PREFIX}/devices`); window.dispatchEvent(new window.CustomEvent("location-changed")); await settle();
    check("leaving the page closes it", !root.querySelector("dialog.history"));
    const bare = await open(`${PREFIX}/device/${DEVICE}`, { ...page([]), device: (p) => { const q = page([]).device(p); q.identity.firmware = { current: "2.0", history: [] }; return q; } });
    check("nothing recorded: the version alone, no link", ![...bare.root.querySelectorAll("button.linkbtn")].some((b) => b.textContent === "2.0")
      && text(bare.root).includes("2.0"));
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
