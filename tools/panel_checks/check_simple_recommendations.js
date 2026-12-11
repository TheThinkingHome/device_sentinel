// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_simple_recommendations.js, Version: 0.31.4 (2026-12-10)
//
// Simple shows every recommendation Advanced shows (rule REC-09): a
// setup card such as No Area Assigned or Power Not Set, and a written
// line, are drawn and counted in Simple, and the emailed brief's
// ?open= link opens its card there.
// Run with: LC_ALL=en_US.UTF-8 node check_simple_recommendations.js [path/to/panel.js]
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
const row = (id, name) => ({ device_id: id, name, area: null, acknowledged: false });
// Cards as a release before this one marked them, the setup ones not
// for Simple: the view no longer reads the mark.
const RECS = () => ({
  lines: [{ key: "links", text: "Links in Reports is off.", simple: false, rank: 3, acknowledged: false }],
  closing: "", network_rank: 16, networks: [],
  devices: [
    { kind: "areas", title: "No Area Assigned", rank: 20, active: 1, simple: false, body: "1 device has no area.", devices: [row("a1", "Coop")] },
    { kind: "power", title: "Power Not Set", rank: 21, active: 2, simple: false, body: "2 devices have no power set.", devices: [row("p1", "Lamp"), row("p2", "Plug")] },
  ],
  power: { choices: ["AA"], wired: [], quantity: [1], other: "Other" },
  types: { choices: ["Plug"], other: "Other" },
});

async function open(address) {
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
  window.document.body.append(panel);
  panel.route = { prefix: PREFIX, path: address.split("?")[0] };
  panel.hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "recommendations") return RECS();
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: "simple" };
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {}, themes: { darkMode: false },
  };
  await settle(); await settle(); await settle();
  return panel.shadowRoot;
}

(async () => {
  let root = await open("/recommendations");
  const kinds = [...root.querySelectorAll("article.rec")].map((card) => card.getAttribute("data-kind"));
  check("Simple draws the setup cards", kinds.includes("areas") && kinds.includes("power"), kinds);
  check("Simple draws the written line", root.textContent.includes("Links in Reports is off."));
  root = await open("/recommendations?open=power");
  const opened = root.querySelector('article.rec[data-kind="power"] details');
  check("the brief's link opens its card in Simple", Boolean(opened && opened.open), opened && opened.outerHTML.slice(0, 120));
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
