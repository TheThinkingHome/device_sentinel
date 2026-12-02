// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_tab_row.js, Version: 0.30.17 (2026-12-02)
//
// The tab row on a narrow or zoomed screen: it scrolls sideways, and the
// tab that opens is brought into its view, whichever end of the row it
// sits at. A refresh of the same tab leaves a row the person scrolled
// alone, a row too wide to need scrolling never moves, and a row not yet
// laid out is tried again at the next paint.
// The page has no layout here, so each tab is given a place: the row is
// ROW pixels wide and each tab 140 pixels wide, 150 apart.
// Run with: LC_ALL=en_US.UTF-8 node check_tab_row.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PREFIX = "/device-sentinel";

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) { passed += 1; console.log(`  ok    ${label}`); return; }
  failed += 1;
  console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));

function giveLayout(window, size) {
  const scrolled = new WeakMap();
  Object.defineProperty(window.Element.prototype, "scrollLeft", {
    configurable: true,
    get() { return scrolled.get(this) || 0; },
    set(value) { scrolled.set(this, Math.max(0, value)); },
  });
  const zero = { left: 0, right: 0, top: 0, bottom: 0, width: 0, height: 0, x: 0, y: 0 };
  window.Element.prototype.getBoundingClientRect = function rect() {
    const width = size.row;
    if (this.classList.contains("tabs")) return { ...zero, right: width, width, height: 40, bottom: 40 };
    if (this.classList.contains("tab") && this.parentElement) {
      const left = [...this.parentElement.children].indexOf(this) * 150 - this.parentElement.scrollLeft;
      return { ...zero, left, x: left, right: left + 140, width: width ? 140 : 0, height: 40, bottom: 40 };
    }
    return zero;
  };
}

async function open(path, size) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}${path}`, virtualConsole,
  });
  const { window } = dom;
  giveLayout(window, size);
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
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: "advanced" };
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) return {};
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    themes: { darkMode: false },
  };
  await settle(); await settle(); await settle();
  const root = panel.shadowRoot;
  const row = root.querySelector(".tabs");
  const openTab = () => row.querySelector('[aria-selected="true"]');
  const inView = () => {
    const tab = openTab().getBoundingClientRect();
    return tab.left >= 0 && tab.right <= size.row;
  };
  return { window, panel, root, row, openTab, inView };
}

(async () => {
  console.log("A narrow row, 400 pixels wide");
  let size = { row: 400 };
  let page = await open("/recommendations", size);
  check("seven tabs in Advanced", page.row.children.length === 7, page.row.children.length);
  check("the last tab opens in view", page.openTab() && page.openTab().textContent.startsWith("Recommendations") && page.inView(),
    { scroll: page.row.scrollLeft, tab: page.openTab() && page.openTab().getBoundingClientRect() });
  check("the row moved only as far as it needed", page.openTab().getBoundingClientRect().right === 400, page.openTab().getBoundingClientRect());

  page.row.scrollLeft = 0;
  page.panel._paintTabs();
  check("a refresh of the same tab leaves the row where the person put it", page.row.scrollLeft === 0, page.row.scrollLeft);

  page.row.scrollLeft = 900;
  [...page.row.children].find((tab) => tab.textContent === "Daily Brief").click();
  await settle();
  check("a tab at the other end comes back into view", page.openTab().textContent === "Daily Brief" && page.inView(),
    { tab: page.openTab().textContent, scroll: page.row.scrollLeft });
  check("and the row is back at its start", page.row.scrollLeft === 0, page.row.scrollLeft);
  page.window.close();

  page = await open("/devices", size);
  check("a tab partly out of view opens in view", page.openTab().textContent === "Devices" && page.inView(), page.row.scrollLeft);
  page.window.close();

  page = await open("", size);
  check("the first tab leaves the row at its start", page.row.scrollLeft === 0, page.row.scrollLeft);
  page.window.close();

  console.log("A wide row");
  size = { row: 2000 };
  page = await open("/recommendations", size);
  check("a row that holds every tab never moves", page.row.scrollLeft === 0 && page.inView(), page.row.scrollLeft);
  page.window.close();

  console.log("A row not yet laid out");
  size = { row: 0 };
  page = await open("/recommendations", size);
  check("nothing moves and nothing breaks", page.row.scrollLeft === 0 && page.row.children.length === 7, page.row.scrollLeft);
  size.row = 400;
  page.panel._paintTabs();
  check("the next paint brings the open tab into view", page.inView(), page.row.scrollLeft);
  page.window.close();

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
