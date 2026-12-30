// File: tools/panel_checks/check_tabs_read_when_opened.js, Version: 0.33.8 (2026-12-30)
// Panel checks: Battery Trends and Signal Trends, which take the most
// work, are read only when their tab is opened (rule DASH-02).
// Run with: LC_ALL=en_US.UTF-8 node check_tabs_read_when_opened.js [path/to/panel.js]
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

async function open(address, extra, calls = [], slow = null) {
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
      calls.push(kind);
      if (slow && slow.kind === kind) await new Promise((resolve) => { slow.go = resolve; });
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

const count = (calls, kind) => calls.filter((one) => one === kind).length;
const press = (window, root, name) => {
  const tab = [...root.querySelectorAll("a, button")].find((one) => one.textContent.startsWith(name));
  tab.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true, button: 0 }));
};
const pane = (root) => root.querySelector(".pane").textContent;

(async () => {
  {
    const calls = [];
    const { window, panel, root } = await open(PREFIX, { status: (one) => ({ ...one, dashboard: "advanced", battery_asking: 2 }) }, calls);
    check("the Daily Brief reads neither", !calls.includes("battery_trends") && !calls.includes("signal_trends") && calls.includes("brief"), calls);
    check("the tab's name says how many batteries it asks about", [...root.querySelectorAll("a, button")].some((one) => one.textContent === "Battery Trends (2)"));
    press(window, root, "Battery Trends");
    await settle();
    check("opening Battery Trends reads it, once", count(calls, "battery_trends") === 1 && !calls.includes("signal_trends"), calls);
    check("and draws it", pane(root).includes("Batteries") && !pane(root).includes("Loading."), pane(root).slice(0, 80));
    press(window, root, "Signal Trends");
    await settle();
    check("opening Signal Trends reads that", count(calls, "signal_trends") === 1, calls);
    press(window, root, "Battery Trends");
    await settle();
    check("going back reads nothing again", count(calls, "battery_trends") === 1);
    await panel._refresh();
    await settle();
    check("a refresh reads the open tab and not the other", count(calls, "battery_trends") === 2 && count(calls, "signal_trends") === 1, calls);
    press(window, root, "Signal Trends");
    await settle();
    check("a tab left before the refresh is read again when opened", count(calls, "signal_trends") === 2 && !pane(root).includes("Loading."));
  }
  {
    const calls = [];
    const { root } = await open(`${PREFIX}/battery-trends`, null, calls);
    check("opened at its own address it is read with the rest", count(calls, "battery_trends") === 1 && pane(root).includes("Batteries"), calls);
  }
  {
    const calls = [];
    const slow = { kind: "battery_trends" };
    const { window, root } = await open(PREFIX, { status: (one) => ({ ...one, dashboard: "advanced" }) }, calls, slow);
    press(window, root, "Battery Trends");
    await settle();
    check("while it is read, the tab says so", pane(root) === "Loading.", pane(root).slice(0, 80));
    press(window, root, "Daily Brief");
    await settle();
    slow.go();
    await settle();
    check("one that comes late never covers the tab opened since", !pane(root).includes("Battery Bank") && !pane(root).includes("Loading."), pane(root).slice(0, 80));
    press(window, root, "Battery Trends");
    await settle();
    check("and is there when its tab is opened", count(calls, "battery_trends") === 1 && !pane(root).includes("Loading."), calls);
  }
  {
    const { window, root } = await open(PREFIX, { battery_trends: () => { throw new Error("gone"); } });
    press(window, root, "Battery Trends");
    await settle();
    check("one that fails says so on its own tab", pane(root).includes("Device Sentinel did not answer: gone"), pane(root).slice(0, 80));
    press(window, root, "Daily Brief");
    await settle();
    check("and every other tab still opens", !pane(root).includes("did not answer"));
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
