// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_text_sizes.js, Version: 0.30.13 (2026-11-28)
//
// Panel checks: the dashboard's text sizes (rule DASH-06). Normal text 15px; small grey help, column
// headings and their sort buttons, legends and the menu's help lines
// 13px; the smallest marks (Bank counts, chart axes, the rule line's
// figure, the in-use tag) 12px; chips, "As of" and the header labels
// 14px; headings unchanged. A sample of each is read on each tab, so a
// later change cannot drop one back.
//
// jsdom does not apply a stylesheet inside a shadow root, so each painted
// tab is copied into the light DOM beside the panel's stylesheet, as
// check_device_page_text.js does, and a size is worked out by walking up
// its parents.
// Run with: LC_ALL=en_US.UTF-8 node check_text_sizes.js [path/to/panel.js]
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

async function open(path, answers = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${path}`, virtualConsole,
  });
  const { window } = dom;
  window.customElements.define("ha-menu-button", class extends window.HTMLElement {});
  window.eval(fs.readFileSync(PANEL, "utf8"));
  const panel = window.document.createElement("device-sentinel-panel");
  window.document.body.append(panel);
  panel.route = { prefix: PREFIX, path: path.slice(PREFIX.length) };
  panel.hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (answers[kind]) return answers[kind](JSON.parse(JSON.stringify(payloads[kind] || {})));
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    themes: { darkMode: false },
  };
  await settle(); await settle(); await settle();
  return { window, root: panel.shadowRoot };
}

function lightCopy(window, root) {
  const doc = window.document;
  const style = doc.createElement("style");
  style.textContent = root.querySelector("style").textContent;
  const host = doc.createElement("div");
  host.innerHTML = [...root.childNodes].filter((n) => n.nodeName !== "STYLE").map((n) => n.outerHTML || "").join("");
  doc.body.replaceChildren(style, host);
  return host;
}

function sizeOf(window, node) {
  let scale = 1;
  for (let n = node; n && n.nodeType === 1; n = n.parentElement) {
    const size = window.getComputedStyle(n).fontSize;
    if (/px$/.test(size)) return `${Math.round(parseFloat(size) * scale * 10) / 10}px`;
    if (/em$/.test(size)) scale *= parseFloat(size);
  }
  return "Home Assistant's own size";
}

// The sizes of rule DASH-06, a selector each.
const SIZES = [
  ["table cell", ".pane td", "15px"],
  ["button", ".actions button", "15px"],
  ["small help", ".pane .small", "13px"],
  ["column heading", ".pane th", "13px"],
  ["sort button in a heading", ".pane th .sort", "13px"],
  ["chip", ".pane .chip", "14px"],
  ["As of", ".asof", "14px"],
  ["header label", ".part .label", "14px"],
  ["legend", ".legend", "13px"],
  ["Bank count", ".bank .count", "12px"],
  ["chart axis", ".chart .axis", "12px"],
];

(async () => {
  const tabs = ["daily-brief", "battery-trends", "signal-trends", "integrations", "networks", "devices", "recommendations"];
  const seen = new Set();
  for (const tab of tabs) {
    const { window, root } = await open(`${PREFIX}/${tab}`);
    const host = lightCopy(window, root);
    for (const [name, selector, want] of SIZES) {
      const node = host.querySelector(selector);
      if (!node) continue;
      seen.add(name);
      check(`${tab}: ${name} reads ${want}`, sizeOf(window, node) === want, [selector, sizeOf(window, node)]);
    }
    // Every grey help paragraph reads at the small size, none at an
    // inline size of its own.
    const inline = [...host.querySelectorAll("p.muted, div.muted")].filter((p) => /font-size/.test(p.getAttribute("style") || ""));
    check(`${tab}: no grey paragraph sets its own size`, inline.length === 0, inline.map((p) => p.textContent.slice(0, 40)));
  }
  const { window, root } = await open(`${PREFIX}/device/${payloads._ids.alpha}`);
  const host = lightCopy(window, root);
  const pane = host.querySelector(".pane.devpage");
  check("a device's page reads 15px", !!pane && sizeOf(window, pane) === "15px", pane && sizeOf(window, pane));
  const legend = host.querySelector(".legend");
  check("a device page's chart legend reads the page's 15px, as all its text does (rule DASH-06)", !!legend && sizeOf(window, legend) === "15px", legend && sizeOf(window, legend));
  for (const [name] of SIZES.filter(([n]) => ["table cell", "small help", "column heading", "chip", "As of", "header label"].includes(n))) {
    check(`${name} was found on some tab`, seen.has(name));
  }
  // The printout's own stylesheet, in the panel's source, is unchanged.
  const source = fs.readFileSync(PANEL, "utf8");
  check("the printout keeps its own sizes", /body \{[^}]*font-size: 12px/.test(source) && /\.pane\.devpage \{ font-size: 12px; \}/.test(source));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
