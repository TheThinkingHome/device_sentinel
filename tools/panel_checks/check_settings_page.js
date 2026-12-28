// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_settings_page.js, Version: 0.33.2 (2026-12-28)
//
// The Settings page (rule DASH-22): opened from the ⋮ menu, Configure's
// screens under six headings, each closed until clicked, each with a
// Save that saves every change made on the page, and only those. The page is the real one
// the server sends (settings_page.json, captured from a test house).
// Run with: LC_ALL=en_US.UTF-8 node check_settings_page.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PAGE = JSON.parse(fs.readFileSync(__dirname + "/settings_page.json", "utf8"));
const PREFIX = "/device-sentinel";

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) { passed += 1; console.log(`  ok    ${label}`); return; }
  failed += 1;
  console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));

async function open({ saveAnswer = () => ({ saved: ["notifications"], refused: {} }), path = PREFIX } = {}) {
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
    language: "en",
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "settings") return JSON.parse(JSON.stringify(PAGE));
      if (kind === "settings_save") return saveAnswer(message);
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
  console.log("Opened from the menu (rule DASH-22)");
  let { window, panel, root, calls } = await open();
  root.querySelector(".toolbar .more > .dots").click();
  [...root.querySelectorAll(".more .menu button")].find((b) => b.textContent === "Settings").click();
  await settle(); await settle();
  check("the menu's Settings opens the dashboard's Settings page", window.location.pathname === `${PREFIX}/settings`, window.location.pathname);
  check("no tab reads as open over it", !root.querySelector('.tab[aria-selected="true"]'));
  check("it asks for the page in the person's language", calls.some((c) => c.type === "device_sentinel/settings" && c.language === "en"));
  const heads = () => [...root.querySelectorAll(".pane details.setheading")];
  check("six headings, in order",
    heads().map((d) => d.querySelector(".settitle").textContent).join(" | ")
      === "Notifications and Daily Brief | Exclusions and Muting | Low Battery | Wi-Fi | Advanced | Extended Diagnostics",
    heads().map((d) => d.querySelector(".settitle").textContent));
  check("each closed at first", heads().every((d) => !d.open));
  const configure = [...root.querySelectorAll(".pane a")].find((a) => a.textContent === "Configure");
  check("the tuning is a link away, in Configure", configure && configure.getAttribute("href") === "/config/integrations/integration/device_sentinel");
  const head = (id) => root.querySelector(`.pane details[data-heading="${id}"]`);
  const field = (id) => root.querySelector(`.pane [data-field="${id}"]`);

  console.log("\nA heading opens its settings");
  head("notifications").open = true;
  head("notifications").dispatchEvent(new window.Event("toggle"));
  const house = field("notifications.house_name");
  check("each setting has Configure's own name and help", house && house.querySelector(".setlabel").textContent === "House Name"
    && house.querySelector(".sethelp").textContent.startsWith("The name your alerts and Daily Brief use."));
  check("and its value now", house.querySelector("input").value === "Panorama", house.querySelector("input").value);
  const muting = head("muting");
  check("Exclusions and Muting names each list's kind", [...muting.querySelectorAll("h4")].map((h) => h.textContent).join(", ")
    === "Integrations and Devices to Exclude, Global Muting, Freeze Muting, Unavailable Muting, Signal Muting, Battery Muting",
    [...muting.querySelectorAll("h4")].map((h) => h.textContent));
  const save = () => head("notifications").querySelector(".actrow button.chip");
  check("Save waits for a change", save().disabled === true);
  const css = root.querySelector("style").textContent;
  check("a Save with nothing to save is greyed and faded",
    save().classList.contains("setsave") && /button\.chip\.setsave:disabled \{[^}]*opacity: 0\.45/.test(css));
  check("a Save with a change waiting is in the dashboard's colour",
    /button\.chip\.setsave:not\(:disabled\) \{[^}]*background: var\(--primary-color\)/.test(css));
  const excluded = muting.querySelector(".setdesc");
  check("each section says what Configure says above it, such as what excluding deletes",
    excluded && excluded.textContent.includes("discarded at the next local midnight"), excluded && excluded.textContent);
  check("a heading of one screen says what the screen says",
    head("battery").querySelector(".setdesc").textContent.startsWith("Device Sentinel watches each battery it finds by default."));
  check("with the screen's wiki link", [...head("wifi").querySelectorAll(".setdesc a")].some((a) => a.textContent === "Wi-Fi on the wiki"));

  console.log("\nA change, then Save");
  const box = house.querySelector("input");
  box.value = "Lake House";
  box.dispatchEvent(new window.Event("input"));
  check("the heading says it is not saved yet, in the dashboard's colour",
    !head("notifications").querySelector("summary .setdirty").hidden && /\.setdirty \{ color: var\(--primary-color\)/.test(css));
  check("every Save is ready", [...root.querySelectorAll(".pane details .actrow button.chip")].every((b) => !b.disabled));
  const time = field("notifications.quiet.quiet_hours_start").querySelector("input");
  time.value = "23:30";
  time.dispatchEvent(new window.Event("change"));
  // A live update draws nothing over what is being typed.
  panel._paintPane();
  check("a live update leaves the page as typed", field("notifications.house_name").querySelector("input").value === "Lake House");
  head("battery").querySelector(".actrow button.chip").click();
  check("pressed, every Save says it is saving and waits", [...root.querySelectorAll(".pane details .actrow button.chip")]
    .every((b) => b.disabled && b.textContent === "Saving\u2026"));
  await settle(); await settle(); await settle();
  const sent = calls.filter((c) => c.type === "device_sentinel/settings_save").pop();
  check("any Save sends what was changed on the page, and nothing else", sent
    && Object.keys(sent.values).sort().join(",") === "notifications.house_name,notifications.quiet.quiet_hours_start",
    sent && Object.keys(sent.values));
  check("with the change", sent && sent.values["notifications.house_name"] === "Lake House");
  check("a time keeps Configure's own form, with seconds", sent && sent.values["notifications.quiet.quiet_hours_start"] === "23:30:00",
    sent && sent.values["notifications.quiet.quiet_hours_start"]);
  check("and the page says it saved", root.querySelector(".pane").textContent.includes("Saved."));
  check("and reads the page again", calls.filter((c) => c.type === "device_sentinel/settings").length === 2);

  console.log("\nConfigure's own checks");
  ({ window, panel, root, calls } = await open({ path: `${PREFIX}/settings`,
    saveAnswer: () => ({ saved: [], refused: { notifications: "An email address cannot be a priority target." } }) }));
  const target = field("notifications.instant.high_priority_targets");
  const typed = target.querySelector('input[type="text"]');
  typed.value = "someone@example.com";
  typed.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter" }));
  check("a typed target joins the list", field("notifications.instant.high_priority_targets").textContent.includes("someone@example.com"));
  head("wifi").querySelector(".actrow button.chip").click();
  await settle(); await settle(); await settle();
  check("a refused heading opens and says why", head("notifications").open
    && head("notifications").querySelector(".refused").textContent === "An email address cannot be a priority target.");
  check("and keeps what was typed", field("notifications.instant.high_priority_targets").textContent.includes("someone@example.com"));

  console.log("\nPick lists");
  const picks = () => field("exclusions.muting.muted_devices");
  const add = picks().querySelector("select");
  add.value = add.options[1].value;
  add.dispatchEvent(new window.Event("change"));
  check("a device chosen shows as a chip with its name", picks().querySelector(".labelchip") && picks().querySelector(".labelchip").textContent.startsWith("Front Door"));
  picks().querySelector(".labelchip button").click();
  check("and × takes it off again", !picks().querySelector(".labelchip"));

  console.log("\nEnable Extended Diagnostics (rule STACK-11)");
  check("off, the hardware cannot be chosen", field("extended.study_hardware").classList.contains("greyed")
    && !field("extended.study_hardware").querySelector("select"));
  const on = field("extended.extended_diagnostics").querySelector("input");
  on.checked = true;
  on.dispatchEvent(new window.Event("change"));
  check("on, the hardware can be chosen", !field("extended.study_hardware").classList.contains("greyed"));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
