// File: tools/panel_checks/check_battery_low_at.js, Version: 0.31.3 (2026-12-10)
// Panel checks: the Low at row on a device's page (rule BAT-03). Under
// Battery level, it shows the line the battery is judged by, its own or
// its type's; Advanced has a pencil that sends a whole percentage, or
// none to go back to the type's line, and a refusal shows under the row.
// Simple shows the row only when the line is the device's own.
// Run with: LC_ALL=en_US.UTF-8 node check_battery_low_at.js [path/to/panel.js]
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
const DEVICE = payloads._ids ? payloads._ids.alpha : "alpha";

const ACTIONS = {
  area_id: null, name_by_user: null, integration_name: "Door Terrace", labels: [], last_seen_off: false,
  mutes: {
    everything: { on: false, source: null, here: false }, freeze: { on: false, source: null, here: false },
    battery: { on: false, source: null, here: false }, signal: { on: false, source: null, here: false },
  },
};
const TYPE_LINE = { percent: 10, own: false, type_line: 10, group: "alkaline" };
const OWN_LINE = { percent: 15, own: true, type_line: 10, group: "alkaline" };

async function open({ mode = "advanced", lowAt = TYPE_LINE, refuse = false }) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}/device/${DEVICE}`, virtualConsole,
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
  const calls = [];
  panel.hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: mode };
      if (kind === "device") {
        const page = JSON.parse(JSON.stringify(payloads.device));
        page.identity.device_id = DEVICE;
        page.identity.name = "Door Terrace";
        page.identity.low_at = lowAt;
        page.identity.actions = JSON.parse(JSON.stringify(ACTIONS));
        page.readings = [{ kind: "battery", entity_id: "sensor.door_battery" }];
        return page;
      }
      if (kind === "device_low_at") {
        if (refuse) throw { code: "refused", message: "Low at takes a whole number from 1 to 99%." };
        return {};
      }
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: { "sensor.door_battery": { state: "40", attributes: { unit_of_measurement: "%" }, last_changed: new Date().toISOString() } },
  };
  await settle();
  return { root: panel.shadowRoot, calls, window };
}

const labelsOf = (root) => [...root.querySelectorAll("table.kv tr")].map((tr) =>
  tr.classList.contains("kvgroup") ? `[${tr.textContent}]` : tr.firstChild.textContent);
const rowCell = (root, label) => {
  const row = [...root.querySelectorAll("table.kv tr:not(.kvgroup)")].find((tr) => tr.firstChild && tr.firstChild.textContent === label);
  return row ? row.lastChild : null;
};
const buttonIn = (node, text) => node && [...node.querySelectorAll("button")].find((b) => b.textContent === text || b.getAttribute("aria-label") === text);
const click = async (node) => { if (!node) { check("the button is there to press", false); return; } node.click(); await settle(); };

const type = async (window, input, text) => { input.value = text; input.dispatchEvent(new window.Event("input")); };

(async () => {
  console.log("\nThe Low at row, Advanced");
  let { root, calls, window } = await open({});
  let rows = labelsOf(root);
  check("Low at sits just under Battery level", rows.indexOf("Low at") === rows.indexOf("Battery level") + 1, rows);
  let cell = rowCell(root, "Low at");
  check("the type's line, named", cell && cell.textContent.includes("10%, the line for alkaline"), cell && cell.textContent);
  await click(buttonIn(cell, "Set this device's low battery line"));
  cell = rowCell(root, "Low at");
  let input = cell && cell.querySelector("input.lowatinput");
  check("the pencil opens a percentage from 1 to 99, starting at the line",
    !!input && input.min === "1" && input.max === "99" && input.value === "10", input && input.outerHTML);
  check("no way back to the type's line while it is on it", !buttonIn(cell, "Use the alkaline line, 10%"));
  await type(window, input, "15");
  await click(buttonIn(cell, "Save"));
  let sent = calls.find((c) => c.type === "device_sentinel/device_low_at");
  check("Save sends a whole number for this device", sent && sent.device_id === DEVICE && sent.percent === 15, sent);

  ({ root, calls, window } = await open({ lowAt: OWN_LINE }));
  cell = rowCell(root, "Low at");
  check("its own line, with its type's beside it", cell && cell.textContent.includes("15%, this device's own (alkaline is 10%)"),
    cell && cell.textContent);
  await click(buttonIn(cell, "Set this device's low battery line"));
  cell = rowCell(root, "Low at");
  await click(buttonIn(cell, "Use the alkaline line, 10%"));
  sent = calls.find((c) => c.type === "device_sentinel/device_low_at");
  check("going back to the type's line sends none", sent && sent.percent === null, sent);

  ({ root, calls, window } = await open({}));
  cell = rowCell(root, "Low at");
  await click(buttonIn(cell, "Set this device's low battery line"));
  cell = rowCell(root, "Low at");
  await type(window, cell.querySelector("input.lowatinput"), "12.5");
  await click(buttonIn(cell, "Save"));
  sent = calls.find((c) => c.type === "device_sentinel/device_low_at");
  check("a number that is not whole is never sent as one", sent && sent.percent === -1, sent);

  console.log("\nA refused line");
  ({ root, window } = await open({ refuse: true }));
  cell = rowCell(root, "Low at");
  await click(buttonIn(cell, "Set this device's low battery line"));
  cell = rowCell(root, "Low at");
  await click(buttonIn(cell, "Save"));
  cell = rowCell(root, "Low at");
  check("the reason shows under the row", cell && cell.textContent.includes("Low at takes a whole number from 1 to 99%."),
    cell && cell.textContent);

  console.log("\nSimple");
  ({ root } = await open({ mode: "simple" }));
  check("no row while it is on its type's line", !labelsOf(root).includes("Low at"), labelsOf(root));
  ({ root } = await open({ mode: "simple", lowAt: OWN_LINE }));
  cell = rowCell(root, "Low at");
  check("its own line shows, with no pencil", cell && cell.textContent.includes("15%, this device's own") && !cell.querySelector("button"),
    cell && cell.innerHTML);

  console.log("\nA device with no battery percentage");
  ({ root } = await open({ lowAt: null }));
  check("has no Low at row", !labelsOf(root).includes("Low at"), labelsOf(root));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
