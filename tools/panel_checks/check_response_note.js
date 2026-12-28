// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_response_note.js, Version: 0.33.2 (2026-12-28)
//
// Why a device's commands are not timed (rule SIG-28): its page carries a
// Response card saying why, with an invitation to become a contributor
// tester where a house could help, and none for a cloud or a polled
// integration. The integration's page carries the same in one line. A
// device whose responses are measured shows its figures, not the note.
// Simple shows neither, as it shows no History.
// Run with: LC_ALL=en_US.UTF-8 node check_response_note.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PREFIX = "/device-sentinel";
const LINK = "https://github.com/TheThinkingHome/device_sentinel/discussions/43";

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) { passed += 1; console.log(`  ok    ${label}`); return; }
  failed += 1;
  console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));
const DEVICE = payloads.devices.rows[1].device_id;
const DOMAIN = payloads.integration ? payloads.integration.domain : "zha";

async function open(path, mode, { note, response, integrationNote } = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}${path}`, virtualConsole,
  });
  const { window } = dom;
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
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: mode };
      if (kind === "device") {
        const page = JSON.parse(JSON.stringify(payloads.device));
        page.identity.device_id = message.device_id;
        page.response_note = note;
        page.response = response;
        return page;
      }
      if (kind === "integration") {
        const page = JSON.parse(JSON.stringify(payloads.integration));
        page.response_note = integrationNote;
        return page;
      }
      if (kind.startsWith("device_")) return {};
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

const text = (root) => (root.querySelector(".pane") || root).textContent;
const noStrays = (root) => !/\b(null|undefined|NaN)\b|\[object/.test(text(root));
const invite = (root) => [...root.querySelectorAll(".pane a")].find((a) => a.textContent === "become a contributor tester");

(async () => {
  console.log("A device on a network not proven yet, Advanced");
  let { root } = await open(`/device/${DEVICE}`, "advanced", { note: { kind: "not_proven", integration: "Zigbee Home Automation", link: LINK } });
  check("the Response card says why", text(root).includes("Device Sentinel does not time how fast this device carries out a command. Support for Zigbee Home Automation is built, but switched off until it is checked on a house that runs it."), text(root).slice(0, 400));
  check("the invitation", text(root).includes("If you run Zigbee Home Automation, you can help: become a contributor tester."));
  const a = invite(root);
  check("links to the discussion in a new tab", a && a.getAttribute("href") === LINK && a.getAttribute("target") === "_blank"
    && a.getAttribute("rel") === "noopener noreferrer");
  check("nothing stray", noStrays(root));

  console.log("Simple, which shows no History, as for a measured device");
  ({ root } = await open(`/device/${DEVICE}`, "simple", { note: { kind: "not_proven", integration: "Zigbee Home Automation", link: LINK } }));
  check("no note, the page still drawn", !text(root).includes("does not time") && text(root).includes("Powered by"));

  console.log("A device on a network not built");
  ({ root } = await open(`/device/${DEVICE}`, "advanced", { note: { kind: "not_built", integration: "Philips Hue", link: LINK } }));
  check("says it is not built, and invites", text(root).includes("Support for Philips Hue is not built yet.") && invite(root));

  console.log("A cloud and a polled device");
  ({ root } = await open(`/device/${DEVICE}`, "advanced", { note: { kind: "cloud", integration: "Lightwave", link: null } }));
  check("the cloud's reason", text(root).includes("Lightwave answers through the maker's cloud, so a slow answer could be the cloud's, not the device's."), text(root).slice(0, 400));
  check("no invitation", !invite(root) && !text(root).includes("contributor"));
  ({ root } = await open(`/device/${DEVICE}`, "advanced", { note: { kind: "polled", integration: "TP-Link", link: null } }));
  check("the timer's reason", text(root).includes("Home Assistant asks TP-Link for updates at set times, so an answer waits for the next one."));
  check("no invitation", !invite(root));

  console.log("A device whose commands are measured, and one with neither");
  const week = { commands: 6, slow: 0, missed: 0 };
  const response = { usual_ms: 140, learning: false, learned: 20, learn_needed: 20, slow_line_ms: 1140, window: week, window_days: 7,
    before: { commands: 0, slow: 0, missed: 0 }, before_days: 0, first: "2026-12-13", commands: [6], slowed: [0], missed: [0], usual: [140],
    others: null, entities: [], entities_from: null, last: [] };
  ({ root } = await open(`/device/${DEVICE}`, "advanced", { note: null, response }));
  check("its figures, not the note", text(root).includes("THIS DEVICE FAILS") && !text(root).includes("does not time"));
  ({ root } = await open(`/device/${DEVICE}`, "advanced", { note: null, response: null }));
  check("no Response card at all", !text(root).includes("this device missed or was slow to carry out") && text(root).includes("Powered by"));
  ({ root } = await open(`/device/${DEVICE}`, "advanced", { note: { kind: "something new", integration: null, link: null } }));
  check("a kind it does not know still reads", text(root).includes("Device Sentinel does not time how fast this device carries out a command.") && noStrays(root));

  if (payloads.integration) {
    console.log("The integration's page");
    ({ root } = await open(`/integration/${DOMAIN}`, "advanced", { integrationNote: { kind: "not_proven", integration: "Zigbee Home Automation", link: LINK } }));
    check("one line, with the invitation", text(root).includes("Response times are not measured on Zigbee Home Automation. Support is built, but switched off until it is checked on a house that runs it. If you run Zigbee Home Automation, you can help: become a contributor tester."), text(root).slice(0, 500));
    check("nothing stray", noStrays(root));
    ({ root } = await open(`/integration/${DOMAIN}`, "advanced", { integrationNote: { kind: "cloud", integration: "Lightwave", link: null } }));
    check("a cloud's line, no invitation", text(root).includes("Response times are not measured on Lightwave. Lightwave answers through the maker's cloud") && !invite(root));
    ({ root } = await open(`/integration/${DOMAIN}`, "advanced", { integrationNote: null }));
    check("no line when it is timed", !text(root).includes("Response times are not measured"));
  } else {
    check("an integration payload to draw", false);
  }

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
