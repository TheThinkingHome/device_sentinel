// File: tools/panel_checks/check_help_above_tables.js, Version: 0.32.4 (2026-12-20)
// Panel checks: a table's help sits above it, on every tab and page, in
// Simple and Advanced (rule DASH-04). A chart's notes stay under the
// chart, so the device page's charts are not read here.
// Run with: LC_ALL=en_US.UTF-8 node check_help_above_tables.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
// PAYLOADS names another capture, such as a house's own replies.
const payloads = JSON.parse(fs.readFileSync(process.env.PAYLOADS || (__dirname + "/payloads.json"), "utf8"));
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

async function open(address, mode, extra) {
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
  const route = () => ({ prefix: PREFIX, path: window.location.pathname.slice(PREFIX.length) });
  window.addEventListener("location-changed", () => {
    if (window.location.pathname.startsWith(PREFIX)) panel.route = route();
  });
  window.document.body.append(panel);
  panel.route = route();
  panel.hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      const reply = JSON.parse(JSON.stringify(payloads[kind]));
      if (kind === "status") reply.dashboard = mode;
      return extra && extra[kind] ? extra[kind](reply) : reply;
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  await settle();
  // Open every box shut until opened, so the tables in them are read.
  for (const button of [...panel.shadowRoot.querySelectorAll(".otherbox button")].filter((b) => b.textContent === "Show")) {
    button.click();
    await settle();
  }
  for (const details of panel.shadowRoot.querySelectorAll("details")) details.open = true;
  await settle();
  return { window, panel, root: panel.shadowRoot };
}

// A paragraph of help: words enough to explain, not a one-line status.
const helpful = (node) => node && node.tagName === "P" && !node.closest(".legend") && node.textContent.trim().length > 60;
const isTable = (node) => node && (node.tagName === "TABLE" || (node.classList && node.classList.contains("scroll") && node.querySelector("table")));

// Each table, and the paragraph right after it, if there is one.
function helpUnder(root) {
  const found = [];
  for (const table of root.querySelectorAll(".pane table")) {
    if (table.closest(".chart") || table.closest(".fignarrow")) continue;
    let block = table;
    while (block.parentElement && !block.nextElementSibling && block.parentElement !== root.querySelector(".pane")) {
      block = block.parentElement;
    }
    const next = block.nextElementSibling;
    // A page's own closing words, last on the page, are about the page,
    // not the table above them.
    const closing = next && next === root.querySelector(".pane").lastElementChild;
    if (helpful(next) && !closing) found.push(next.textContent.trim().slice(0, 70));
  }
  return found;
}

const PAGES = [
  ["/", "Daily Brief"], ["/battery-trends", "Battery Trends"], ["/signal-trends", "Signal Trends"],
  ["/integrations", "Integrations"], ["/networks", "Networks"], ["/devices", "Devices"],
  ["/recommendations", "Recommendations"],
];

(async () => {
  for (const mode of ["advanced", "simple"]) {
    console.log(`\n${mode === "simple" ? "Simple" : "Advanced"}`);
    for (const [address, name] of PAGES) {
      const page = await open(address, mode);
      const tables = page.root.querySelectorAll(".pane table").length;
      const under = helpUnder(page.root);
      check(`${name}: no help under a table (${tables} tables)`, under.length === 0, under);
      page.window.close();
    }
    const ids = payloads._ids || {};
    if (ids.integration) {
      const page = await open(`/integration/${ids.integration}`, mode);
      check("An integration's page: no help under a table", helpUnder(page.root).length === 0, helpUnder(page.root));
      page.window.close();
    }
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
