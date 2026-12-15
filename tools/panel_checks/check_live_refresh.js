// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: tools/panel_checks/check_live_refresh.js, Version: 0.31.10 (2026-12-15)
//
// Live (rule DASH-02), as Latency Sentinel's: two presses of Refresh
// within half a second keep the page live; it reads again when Device
// Sentinel has kept something new, at most once every 5 seconds, never
// while someone types in a box, and stops on a press, on a past day of
// the Daily Brief and when the page is left. The page's clock and timers
// are driven by hand, so no check waits.
// Run with: LC_ALL=en_US.UTF-8 node check_live_refresh.js [path/to/panel.js]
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
const settle = () => new Promise((resolve) => setImmediate(resolve));
const settleAll = async () => { for (let i = 0; i < 20; i += 1) await settle(); };

async function open({ path = PREFIX } = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${path}`, virtualConsole,
  });
  const { window } = dom;
  // The page's own clock and timers, moved by hand.
  const clock = { now: 1_800_000_000_000, timers: [], next: 1 };
  window.Date.now = () => clock.now;
  window.setTimeout = (fn, ms = 0) => { const id = clock.next++; clock.timers.push({ id, fn, at: clock.now + ms }); return id; };
  window.clearTimeout = (id) => { clock.timers = clock.timers.filter((t) => t.id !== id); };
  window.setInterval = () => 0;
  window.clearInterval = () => {};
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
  const server = { marker: 1, listener: null, hold: null };
  panel.hass = {
    language: "en",
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "status") {
        if (server.hold) await server.hold;
        return { ...JSON.parse(JSON.stringify(payloads.status)), marker: server.marker };
      }
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async (cb) => { server.listener = cb; return () => { server.listener = null; }; } },
    states: {},
    themes: { darkMode: false },
  };
  await settleAll();
  const tick = async (ms) => {
    await settleAll();
    clock.now += ms;
    for (;;) {
      const due = clock.timers.filter((t) => t.at <= clock.now).sort((a, b) => a.at - b.at)[0];
      if (!due) break;
      clock.timers = clock.timers.filter((t) => t.id !== due.id);
      due.fn();
      await settleAll();
    }
    await settleAll();
  };
  const change = async () => {
    server.marker += 1;
    if (server.listener) server.listener({ marker: server.marker, panel: null });
    await settleAll();
  };
  const reads = () => calls.filter((c) => c.type === "device_sentinel/status").length;
  return { window, panel, root: panel.shadowRoot, calls, server, tick, change, reads, settleAll };
}

(async () => {
  console.log("Refresh as before");
  let h = await open();
  const button = () => h.root.querySelector(".actions button.refresh");
  check("Refresh says it can be kept live", button() && button().title === "Press twice to keep this page live.", button() && button().title);
  check("and turns off the phone's double-tap zoom", /\.pill\.refresh \{ touch-action: manipulation; \}/.test(h.root.querySelector("style").textContent));
  let before = h.reads();
  button().click();
  await h.settleAll();
  await h.tick(0);
  check("one press reads the page once", h.reads() === before + 1, h.reads() - before);
  await h.tick(600);
  button().click();
  await h.tick(0);
  check("two presses more than half a second apart are two reads, not Live",
    h.reads() === before + 2 && button().textContent === "Refresh", [h.reads() - before, button().textContent]);
  await h.change();
  check("new data lights Refresh as before", button().textContent === "Refresh: new data" && button().classList.contains("new"));

  console.log("\nTwo presses keep it live");
  h = await open();
  before = h.reads();
  button().click();
  await h.tick(200);
  button().click();
  await h.tick(0);
  check("the first press reads at once", h.reads() === before + 1, h.reads() - before);
  check("the second makes it Live, with its dot", button().textContent === "Live" && button().classList.contains("live")
    && /\.pill\.live::before \{[^}]*background: var\(--success-color/.test(h.root.querySelector("style").textContent));
  check("pointing at it says how to stop", button().title === "Live: this page reads new figures as they come. Press to stop.", button().title);
  before = h.reads();
  await h.tick(60000);
  check("nothing new, nothing read", h.reads() === before, h.reads() - before);
  await h.change();
  await h.tick(0);
  check("something new is read by itself", h.reads() === before + 1, h.reads() - before);
  check("and Live does not light as new data", !button().classList.contains("new") && button().textContent === "Live");
  await h.change();
  await h.tick(1000);
  check("at most once every 5 seconds", h.reads() === before + 1, h.reads() - before);
  await h.change();
  await h.tick(4000);
  check("the next read comes 5 seconds after the last", h.reads() === before + 2, h.reads() - before);
  button().click();
  await h.tick(0);
  check("one press stops it", button().textContent === "Refresh" && !button().classList.contains("live"));
  before = h.reads();
  await h.change();
  await h.tick(10000);
  check("and nothing more is read by itself", h.reads() === before, h.reads() - before);

  console.log("\nA press while the page reads");
  h = await open();
  let release;
  h.server.hold = new Promise((resolve) => { release = resolve; });
  button().click();
  await h.tick(100);
  check("Refresh greys while it reads but stays pressable", button().classList.contains("reading") && !button().disabled);
  button().click();
  await h.tick(0);
  check("so the second press still keeps it live", button().textContent === "Live");
  h.server.hold = null;
  release();
  await h.settleAll();
  await h.tick(0);
  check("and the grey goes once the read is done", !button().classList.contains("reading"));

  console.log("\nNothing typed is drawn over");
  h = await open({ path: `${PREFIX}/devices` });
  button().click();
  await h.tick(100);
  button().click();
  await h.tick(0);
  const box = h.root.querySelector('.pane input[type="search"], .pane input[type="text"]');
  check("the Devices tab has a box to type in", Boolean(box));
  box.focus();
  box.value = "kitch";
  before = h.reads();
  await h.change();
  await h.tick(6000);
  check("a read waits while someone types", h.reads() === before && box.isConnected, [h.reads() - before, box.isConnected]);
  box.blur();
  box.dispatchEvent(new h.window.FocusEvent("focusout", { bubbles: true, composed: true }));
  await h.tick(0);
  check("and runs when they leave the box", h.reads() === before + 1, h.reads() - before);

  console.log("\nA past day, and leaving the page");
  h = await open();
  button().click();
  await h.tick(100);
  button().click();
  await h.tick(0);
  await h.panel._briefGo("2026-09-24");
  await h.tick(0);
  check("going back to a past day of the Daily Brief stops it", button().textContent !== "Live" && !button().classList.contains("live"));
  check("on a past day, pointing at Refresh says it reads again", button().title === "Press to read the figures again.", button().title);
  button().click();
  await h.tick(100);
  button().click();
  await h.tick(0);
  check("a past day is never live", button().textContent !== "Live");
  await h.panel._briefGo(null);
  await h.tick(0);
  check("back on today, it can be kept live again", button().title === "Press twice to keep this page live.", button().title);
  await h.tick(600);
  button().click();
  await h.tick(100);
  button().click();
  await h.tick(0);
  h.panel.remove();
  await h.tick(0);
  check("leaving the page stops it", !h.panel._keepLive && button().textContent === "Refresh");

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
