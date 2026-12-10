// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_switch_on_to_watch.js, Version: 0.31.3 (2026-12-10)
//
// The Switch On to Watch card (rules WATCH-04, REC-05): each row's button
// names the sensor it turns on and sends that device's "watch" from the
// Recommendations tab; Turn All On sends every row Home Assistant
// switched off, never one the person switched off.
// Run with: LC_ALL=en_US.UTF-8 node check_switch_on_to_watch.js [path/to/panel.js]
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
const row = (id, name, detail, extra = {}) => ({ device_id: id, name, area: null, acknowledged: false, detail, ...extra });
const RECS = () => ({
  lines: [], closing: "", network_rank: 16, networks: [],
  devices: [{ kind: "switch_on_to_watch", title: "Switch On to Watch", rank: 5, active: 2, simple: true,
    body: "3 devices have nothing switched on that reports.",
    devices: [row("h1", "SwitchBot Hub 3", "RSSI"), row("r1", "Jumping Spider Relay", "Power"),
      row("u1", "Spare Plug", "RSSI", { by_user: true, acknowledged: true })] }],
  power: { choices: ["AA"], wired: [], quantity: [1], other: "Other" },
  types: { choices: ["Plug"], other: "Other" },
});

async function open() {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}/recommendations`, virtualConsole,
  });
  const { window } = dom;
  window.customElements.define("ha-menu-button", class extends window.HTMLElement {});
  window.eval(fs.readFileSync(PANEL, "utf8"));
  const panel = window.document.createElement("device-sentinel-panel");
  window.document.body.append(panel);
  panel.route = { prefix: PREFIX, path: "/recommendations" };
  const calls = [];
  panel.hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "recommendations") return RECS();
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {}, themes: { darkMode: false },
  };
  await settle(); await settle(); await settle();
  return { window, root: panel.shadowRoot, calls };
}

(async () => {
  let page = await open();
  const card = page.root.querySelector('article.rec[data-kind="switch_on_to_watch"]');
  check("the card is drawn", Boolean(card));
  if (card) { const d = card.querySelector("details"); if (d) d.open = true; }
  await settle();
  const buttons = card ? [...card.querySelectorAll("button")].map((b) => b.textContent) : [];
  check("each row's button names the sensor it turns on",
    buttons.includes("Turn on RSSI") && buttons.includes("Turn on Power"), buttons);
  const one = card && [...card.querySelectorAll("button")].find((b) => b.textContent === "Turn on Power");
  if (one) { one.click(); await settle(); await settle(); }
  const sent = page.calls.filter((c) => c.type === "device_sentinel/device_turn_on");
  check("it turns on that device's named sensor, from the tab",
    JSON.stringify(sent.map((c) => [c.device_id, c.kind, c.source])) === JSON.stringify([["r1", "watch", "recommendations"]]), sent);

  page = await open();
  const again = page.root.querySelector('article.rec[data-kind="switch_on_to_watch"]');
  const all = again && [...again.querySelectorAll("button")].find((b) => b.textContent === "Turn All On");
  check("Turn All On is offered", Boolean(all));
  if (all) { all.click(); await settle(); await settle(); }
  const turned = page.calls.filter((c) => c.type === "device_sentinel/device_turn_on");
  check("Turn All On leaves the sensor the person switched off",
    JSON.stringify(turned.map((c) => [c.device_id, c.kind])) === JSON.stringify([["h1", "watch"], ["r1", "watch"]]), turned);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
