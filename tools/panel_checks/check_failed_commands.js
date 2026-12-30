// File: tools/panel_checks/check_failed_commands.js, Version: 0.33.8 (2026-12-30)
// Panel checks: why a device's commands failed, on its page (rule
// DEV-22).
// Run with: LC_ALL=en_US.UTF-8 node check_failed_commands.js [path/to/panel.js]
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

const DEVICE = payloads._ids.bravo;
const ago = (days) => new Date(Date.now() - days * 86400e3).toISOString();
const F = { network_name: "Zigbee2MQTT", failed: 31, days: 14, since: ago(40), reasons: [
  { why: "no answer in time", times: 29, last: ago(1) }, { why: "no route", times: 1, last: ago(3) }, { why: "a reason of a newer release", times: 1, last: ago(4) }] };
const page = (value, dashboard = "advanced") => open(`${PREFIX}/device/${DEVICE}`, {
  status: (one) => ({ ...one, dashboard }), device: (one) => ({ ...one, failures: value }) });
const heading = (root) => [...root.querySelectorAll("h3")].some((h) => h.textContent === "Why Its Commands Failed");

(async () => {
  for (const mode of ["simple", "advanced"]) {
    const { root } = await page(F, mode);
    const table = root.querySelector("table.failures");
    check(`the section is on the device's page, ${mode}`, heading(root) && table !== null);
    const rows = [...table.querySelectorAll("tbody tr")].map((tr) => [...tr.children].slice(0, 3).map((td) => td.textContent));
    check("how many failed, and over how long", root.querySelector(".pane").textContent.includes("Zigbee2MQTT reported 31 commands to this device as failed in the last 14 days."));
    check("a row for each reason, how often and what it means", rows[0].join("|") === "No answer in time|29|The device did not reply in time. It may have carried out the command.", rows[0]);
    check("a reason not known is told as one", rows[2].join("|") === "A reason of a newer release|1|Zigbee2MQTT gave another reason. Its log has the details.", rows[2]);
    check("no stray words", !/undefined|NaN|null/.test(table.textContent));
  }
  {
    const { root } = await page({ ...F, failed: 1, since: ago(2), reasons: [F.reasons[1]].map((r) => ({ ...r, last: ago(1) })) });
    check("one, and since when it has counted", /reported 1 command to this device as failed since /.test(root.querySelector(".pane").textContent));
  }
  {
    const { root } = await page({ ...F, reasons: [] });
    check("counted but no reason kept: no empty table", heading(root) && root.querySelector("table.failures") === null);
  }
  for (const none of [null, undefined]) {
    const { root } = await page(none);
    check(`none failed (${none}): no section`, !heading(root) && root.querySelector("h3") !== null);
  }
  for (const mode of ["simple", "advanced"]) {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, { status: (one) => ({ ...one, dashboard: mode }),
      device: (one) => ({ ...one, setup: { network_name: "Zigbee2MQTT", at: ago(1) } }) });
    check(`a device that could not be set up says so, ${mode}`, root.querySelector(".notsetup").textContent.includes("press Reconfigure on its page in Zigbee2MQTT")
      && [...root.querySelectorAll("h3")].some((h) => h.textContent === "Zigbee2MQTT Could Not Set It Up"));
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
