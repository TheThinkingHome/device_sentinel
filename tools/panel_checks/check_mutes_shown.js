// File: tools/panel_checks/check_mutes_shown.js, Version: 0.33.3 (2026-12-28)
// Panel checks: every mute named where a device is, and the Battery Trends
// advice pointing at a control that exists.
// An integration's page counts its muted devices as the Integrations tab does.
// Run with: LC_ALL=en_US.UTF-8 node check_mutes_shown.js [path/to/panel.js]
// The harness behaves like Home Assistant's router: whenever the
// address changes, by a link, a pushState or the back button, it hands
// the panel its new route, which is how the panel learns where it is.
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const BRAVO = payloads._ids.bravo;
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

async function open(address) {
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
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  await settle();
  return { window, panel, root: panel.shadowRoot };
}

const selected = (root) => {
  const tab = root.querySelector('.tab[aria-selected="true"]');
  return tab ? tab.textContent : null;
};
const clickTab = (root, name) => [...root.querySelectorAll(".tab")].find((b) => b.textContent === name).click();
const where = (window) => window.location.pathname + window.location.search;
const backLink = (root) => {
  const link = root.querySelector(".pane > p:first-child a");
  return link ? { text: link.textContent, href: link.getAttribute("href") } : null;
};

const text = (root) => root.querySelector(".pane").textContent;

(async () => {
  console.log("A device's own page");
  let { window, root } = await open(`${PREFIX}/device/${BRAVO}?from=devices`);
  check("its standing names every mute, freeze before battery",
    text(root).includes("Watched, muted: freeze (device); battery (device)"), text(root).slice(0, 300));
  // A device's own Mute everything reads plain "muted", not its source
  // (rule MUTE-10).
  {
    const keptMute = payloads.device.identity.muted;
    payloads.device.identity.muted = "Global (device)";
    const { root: own } = await open(`${PREFIX}/device/${BRAVO}?from=devices`);
    check("its own Mute everything reads \"Watched, muted\"", /Watched, muted\./.test(text(own)) && !/Global \(device\)/.test(text(own)), text(own).slice(0, 300));
    // Muted for everything, a device is not judged: silent past its window
    // it says so, and never that it is reporting (rule DASH-08).
    const keptStatus = { ...payloads.device.status };
    const band = async (silent) => {
      Object.assign(payloads.device.status, { category: "reporting", window: 7200, last_activity: new Date(Date.now() - silent * 1000).toISOString() });
      delete payloads.device.status.muted_shown;
      const { root: page } = await open(`${PREFIX}/device/${BRAVO}?from=devices`);
      return page.querySelector(".devstatus").textContent;
    };
    const quiet = await band(3 * 86400);
    check("muted and silent past its window, it says how long", quiet.includes("Silent for 3 days, muted") && !quiet.includes("Reporting"), quiet);
    const heard = await band(600);
    check("muted and heard within it, it is reporting", heard.includes("Reporting, muted") && !heard.includes("Silent for"), heard);
    for (const key of Object.keys(payloads.device.status)) delete payloads.device.status[key];
    Object.assign(payloads.device.status, keptStatus);
    payloads.device.identity.muted = keptMute;
  }

  console.log("The Devices tab");
  ({ window, root } = await open(`${PREFIX}/devices`));
  const row = [...root.querySelectorAll(".pane tbody tr")].find((tr) => tr.cells[0].textContent === "Bravo Phone");
  const cells = row ? [...row.cells].map((td) => td.textContent) : [];
  check("the STANDING column names every mute", cells.includes("Muted: freeze (device); battery (device)"), cells);
  const chip = [...root.querySelectorAll(".pane .chip")].find((c) => c.textContent.startsWith("Muted"));
  check("its Muted filter counts the device muted for freeze and battery only", chip && chip.textContent === "Muted 3", chip && chip.textContent);

  console.log("An integration's page");
  ({ window, root } = await open(`${PREFIX}/integration/test?from=integrations`));
  check("its device list names every mute", text(root).includes("Watched, muted: freeze (device); battery (device)")
    && text(root).includes("Watched, muted: Global (device); battery (device)"), text(root).slice(0, 400));

  // Counted as the Integrations tab counts it: Bravo Phone,
  // muted for freeze and battery only, is not a muted device there.
  const globalOf = { "Alpha Panel": "Global (device)", "Charlie Plug": "Global (label: Garage sp)" };
  const kept = payloads.integration.devices;
  payloads.integration.devices = kept.map((d) => ({ ...d, muted_global: globalOf[d.name] || "" }));
  const tabCount = payloads.integration.devices.filter((d) => d.muted_global).length;
  ({ window, root } = await open(`${PREFIX}/integration/test?from=integrations`));
  check("its count of muted devices is the Integrations tab's", text(root).includes(`, ${tabCount} of them muted`)
    && !text(root).includes(`, ${tabCount + 1} of them muted`), text(root).match(/\d+ of them muted/));
  payloads.integration.devices = kept;

  console.log("Battery Trends");
  ({ window, root } = await open(`${PREFIX}/battery-trends`));
  check("the Not a Percentage note points to Configure, Low Battery",
    text(root).includes("To take them out of these lists, mute them for battery in Configure, Low Battery."), text(root).slice(-300));
  check("and no longer to a Battery switch that does not exist", !text(root).includes("Turn Battery off"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
