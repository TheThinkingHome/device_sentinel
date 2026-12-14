// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_recommendation_chips.js, Version: 0.31.9 (2026-12-14)
//
// The Recommendations tab's Open, Closed and All chips (rule REC-08),
// as GitHub shows issues: the tab opens on Open, which shows what
// waits; Closed shows what was acknowledged, at full strength; All
// shows both, the acknowledged ones faded. Each chip carries its count,
// and the tab's own count is the Open count.
// Run with: LC_ALL=en_US.UTF-8 node check_recommendation_chips.js [path/to/panel.js]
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

const row = (id, name, acknowledged = false) => ({ device_id: id, name, area: "Hall", acknowledged });
// Two open cards and a line; a whole card ticked, a card with every row
// ticked and a ticked line, closed; a network card each way.
let ticks = {};
const recs = () => ({
  lines: [
    { key: "no_target", text: "Notifications Recipient Not Set: no target.", rank: 1, acknowledged: Boolean(ticks.no_target) },
    { key: "router:unifi", text: "Eliminate noise: watching unifi.", rank: 19, acknowledged: true },
  ],
  devices: [
    { kind: "area", title: "No Area Assigned", rank: 21, body: "", devices: [row("a1", "Plug A"), row("a2", "Plug B", true)] },
    { kind: "slow", title: "Slow Reporting Devices", rank: 17, body: "", devices: [row("s1", "Garage Door", Boolean(ticks.s1))] },
    { kind: "shared_names", title: "Devices Sharing A Name", rank: 18, body: "", card_acknowledged: true, devices: [row("n1", "Lamp"), row("n2", "Lamp")] },
    { kind: "battery_off", title: "Battery Sensor Switched Off", rank: 5, body: "", devices: [row("b1", "Door", true), row("b2", "Window", true)] },
  ],
  networks: [{ key: "zigbee", name: "Zigbee", cards: [
    { kind: "crowded", key: "z1", sentence: "Zigbee Channel Crowded", acknowledged: false, ack_key: "z1" },
    { kind: "quiet", key: "z2", sentence: "Zigbee Quiet At Night", acknowledged: true, ack_key: "z2" },
  ] }],
  closing: "", network_rank: 16, power: {}, types: { choices: [], other: "Other" },
});

async function open(path = `${PREFIX}/recommendations`) {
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
      if (kind === "recommendations") return recs();
      if (kind === "recommendation_ack") {
        ticks[message.device_id || message.line] = message.on;
        return {};
      }
      if (kind.startsWith("device_") || kind === "device") return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    themes: { darkMode: false },
  };
  await settle(); await settle(); await settle();
  return { window, panel, root: panel.shadowRoot, calls };
}

(async () => {
  const page = await open();
  const { root } = page;
  const chips = () => [...root.querySelectorAll(".pane > .chips button.chip")];
  const chip = (start) => chips().find((c) => c.textContent.startsWith(start));
  const titles = () => [...root.querySelectorAll(".pane article.rec")].map((a) => (a.querySelector("h3") || a.querySelector("strong") || {}).textContent || "");
  const tab = () => [...root.querySelectorAll(".tab")].map((t) => t.textContent).find((t) => t.startsWith("Recommendations"));
  const press = async (c) => { c.click(); await settle(); };

  console.log("Three chips, Open first (rule REC-08)");
  check("the chips read Open, Closed and All, each with its count",
    JSON.stringify(chips().map((c) => c.textContent)) === JSON.stringify(["Open 4", "Closed 4", "All 8"]), chips().map((c) => c.textContent));
  check("the tab opens on Open", chip("Open").getAttribute("aria-pressed") === "true"
    && chip("Closed").getAttribute("aria-pressed") === "false" && chip("All").getAttribute("aria-pressed") === "false");
  check("the tab's own count is the Open count", tab() === "Recommendations (4)", tab());

  console.log("\nOpen: what waits");
  const open1 = titles();
  check("Open shows the four cards that wait, a card with one row left among them",
    open1.length === 4 && open1.includes("No Area Assigned (1)") && open1.includes("Slow Reporting Devices (1)")
      && open1.includes("Notifications Recipient Not Set") && root.querySelector('.pane article.rec[data-kind^="network-zigbee-crowded"]'), open1);
  check("and nothing acknowledged", !root.querySelector(".pane article.rec.acked"));

  console.log("\nClosed: what was acknowledged, at full strength");
  await press(chip("Closed"));
  const closed = titles();
  check("Closed shows the four acknowledged cards",
    closed.length === 4 && closed.includes("Battery Sensor Switched Off") && closed.includes("Devices Sharing A Name")
      && closed.includes("Eliminate noise") && root.querySelector('.pane article.rec[data-kind^="network-zigbee-quiet"]'), closed);
  check("the Closed chip is pressed", chip("Closed").getAttribute("aria-pressed") === "true");
  const list = root.querySelector(".pane .reclist");
  check("they are drawn at full strength, not faded", list && list.classList.contains("recclosed"));
  const css = root.querySelector("style").textContent;
  check("the full-strength rule covers the faded parts of a card and its rows",
    /\.recclosed \.rec\.acked > :not\(:has\(\.ack\)\)/.test(css) && /\.recclosed tr\.acked td:not\(\.ackcell\):not\(\.ackhold\) \{ opacity: 1; \}/.test(css));
  check("each still has its tick, to open it again", [...root.querySelectorAll(".pane article.rec")].every((a) => a.querySelector('input[type="checkbox"]')));

  console.log("\nAll: the page as before");
  await press(chip("All"));
  check("All shows all eight", titles().length === 8, titles());
  check("the acknowledged ones faded", root.querySelectorAll(".pane article.rec.acked").length === 3
    && !root.querySelector(".pane .reclist").classList.contains("recclosed"));

  console.log("\nA tick does not move the page");
  await press(chip("Open"));
  const slowTick = [...root.querySelectorAll(".pane article.rec")].find((a) => a.dataset.kind === "slow").querySelector("tbody input[type=checkbox]");
  slowTick.checked = true;
  slowTick.dispatchEvent(new page.window.Event("change"));
  await settle(); await settle();
  check("a card ticked closed stays where it is", titles().includes("Slow Reporting Devices"), titles());
  check("and the counts follow it", chip("Open").textContent === "Open 3" && chip("Closed").textContent === "Closed 5", chips().map((c) => c.textContent));
  check("and the tab's count", tab() === "Recommendations (3)", tab());
  await press(chip("Open"));
  check("pressing Open again leaves it out", !titles().includes("Slow Reporting Devices"), titles());

  console.log("\nLeaving the tab");
  await press(chip("Closed"));
  page.panel._navigate(`${PREFIX}/devices`);
  await settle(); await settle();
  page.panel._navigate(`${PREFIX}/recommendations`);
  await settle(); await settle();
  check("coming back opens on Open", chip("Open").getAttribute("aria-pressed") === "true");

  console.log("\nA brief's link to an acknowledged card");
  ticks = {};
  const linked = await open(`${PREFIX}/recommendations?open=shared_names`);
  const pressed = [...linked.root.querySelectorAll(".pane > .chips button.chip")].find((c) => c.getAttribute("aria-pressed") === "true");
  check("it shows All, so the card is there", pressed && pressed.textContent.startsWith("All")
    && !!linked.root.querySelector('.pane article.rec[data-kind="shared_names"]'), pressed && pressed.textContent);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
