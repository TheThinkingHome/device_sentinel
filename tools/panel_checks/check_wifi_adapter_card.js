// File: tools/panel_checks/check_wifi_adapter_card.js, Version: 0.32.7 (2026-12-23)
// Panel checks: the Wi-Fi adapter card at the top of the Networks tab
// (rule DASH-23): its six cases, the tab's count, Yes and its target,
// No folding it to one line, Show opening it again, and no card at all
// where the server reports none. The "Watch your Wi-Fi" section it
// replaces is gone.
// Run with: LC_ALL=en_US.UTF-8 node check_wifi_adapter_card.js [path/to/panel.js]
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

let AIR = {};
let CARD = null;
const ROWS = [{ key: "lutron:hub", name: "Lutron Smart Bridge", status: "up", watched: 4, with_problem: 0, counts: {}, last_outage: null, window_days: 14 }];
async function open(path, mode = "advanced", answers = {}) {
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
  const calls = [];
  const hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (answers[kind]) return answers[kind](message);
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: mode };
      if (kind === "networks") return { rows: ROWS, air: AIR, adapter_card: CARD ? { ...CARD } : null };
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
  };
  panel.hass = hass;
  await settle();
  return { window, panel, root: panel.shadowRoot, calls };
}

const text = (root) => root.querySelector(".pane").textContent;
const pics = (root) => [...root.querySelectorAll(".pane img")].map((img) => decodeURIComponent(img.getAttribute("src").split("/").pop()));
const noStrays = (root) => !/\b(null|undefined|NaN)\b|\[object/.test(text(root));
const STEPS = ["HA Network - Step 1 Choose the Wi-Fi Interface.png", "HA Network - Step 2 Open Wi-Fi.png",
  "HA Network - Step 3 Search Networks.png", "HA Network - Step 5 Choose the Network in Device Sentinel.png"];

(async () => {
  const card = (root) => root.querySelector('.pane [data-card="wifi-adapter"]');
  const tabs = (root) => [...root.querySelectorAll(".tab")].map((t) => t.textContent);
  const air = (extra) => ({ connected: null, wifi: [], zigbee: [], thread: [], overlaps: [], watching: true, ...extra });
  const WIKI = "https://github.com/TheThinkingHome/device_sentinel/wiki/WiFi#no-wi-fi-adapter";
  const cases = {
    off: ["Connect Your Server's Wi-Fi Adapter?", "(wlo1) isn't connected to a Wi-Fi network, so Device Sentinel can't monitor your Wi-Fi", "Yes, open network settings", "/config/network"],
    not_connected: ["Connect Your Server's Wi-Fi Adapter?", "so Device Sentinel can't monitor your Wi-Fi", "Yes, open network settings", "/config/network"],
    unconnected: ["Connect Your Server's Wi-Fi Adapter?", "Device Sentinel can hear your networks, but a scan can miss one that is up", "Yes, open network settings", "/config/network"],
    no_network: ["Show Device Sentinel Which Wi-Fi Networks Your IoT Devices Use?", "no Wi-Fi networks are chosen in Device Sentinel settings", "Yes, open Device Sentinel's settings", "/device-sentinel/settings"],
    no_adapter: ["Add a Wi-Fi Adapter to Your Server?", "has no Wi-Fi adapter", "Yes, show me how", null],
    other_network: ["Connect to the Network Device Sentinel Watches?", "(wlo1) is connected to Skynet, but you chose Skynet_iot in Device Sentinel's settings.",
      "Yes, open network settings", "/config/network"],
  };
  for (const mode of ["simple", "advanced"]) {
    for (const [kase, [title, words, yes, target]] of Object.entries(cases)) {
      console.log(`${kase}, ${mode}`);
      AIR = air({ scan: "ok" });
      CARD = { case: kase, adapter: kase === "no_adapter" ? null : "wlo1", declined: false, wiki: WIKI,
        ...(kase === "other_network" ? { joined: "Skynet", chosen: ["Skynet_iot"] } : {}) };
      const opened = [];
      const { window, root, calls } = await open("/networks", mode);
      window.open = (url) => { opened.push(url); };
      const c = card(root);
      check("the card is at the top of the tab", !!c && root.querySelector(".pane").firstElementChild === c);
      check("its title", c && c.querySelector("h3").textContent === title, c && c.textContent);
      check("its words", c && c.textContent.includes(words) && (["off", "not_connected", "no_network"].includes(kase)
        ? c.textContent.includes("not as accurate or reliable") : c.textContent.includes(kase === "unconnected" ? "will then know THAT network is up" : kase === "other_network" ? "because it is connected to it" : "a power cut can then look like a Wi-Fi outage")), c && c.textContent);
      check("the tab reads Networks (1)", tabs(root).includes("Networks (1)"), tabs(root));
      check("the networks are still listed", text(root).includes("Lutron Smart Bridge"));
      check("no Watch your Wi-Fi section", !root.querySelector(".pane details.watchwifi") && !text(root).includes("Watch your Wi-Fi"));
      check("nothing stray", noStrays(root), text(root));
      const yesButton = c.querySelector('[data-answer="yes"]');
      check("Yes reads as it should", yesButton.textContent === yes, yesButton.textContent);
      yesButton.click();
      await settle();
      if (target) check(`Yes opens ${target}`, window.location.pathname === target, window.location.pathname);
      else check("Yes opens the wiki's directions", opened.length === 1 && opened[0] === WIKI, opened);
      if (kase === "no_network") check("Settings opens with Wi-Fi in sight", window.document.querySelector("device-sentinel-panel")._settingsOpen.has("wifi"));
      check("Yes sends nothing to Device Sentinel", !calls.some((m) => m.type === "device_sentinel/wifi_adapter_no"));
    }
    console.log(`The steps in the card, ${mode}`);
    for (const kase of ["off", "not_connected", "unconnected", "no_network", "other_network", "no_adapter"]) {
      CARD = { case: kase, adapter: "wlo1", declined: false, wiki: WIKI, joined: "Skynet", chosen: ["Skynet_iot"] };
      const { root: r } = await open("/networks", mode);
      const how = () => card(r).querySelector('[data-answer="how"]');
      const has = ["off", "not_connected", "unconnected"].includes(kase);
      check(`${kase}: Show me how is there only to connect`, Boolean(how()) === has);
      if (!has) continue;
      check("no steps until asked", !card(r).querySelector("ol"));
      how().click();
      check("the five steps open in the card", card(r).querySelectorAll("ol li").length === 5 && how().textContent === "Hide the steps");
      check("the wired network is left alone", card(r).textContent.includes("Leave your wired network as it is.") && !card(r).textContent.includes("Static"));
      check("a house with one network", card(r).textContent.includes("If you have only one Wi-Fi network, choose that one."));
      how().click();
      check("and close", !card(r).querySelector("ol"));
    }
    console.log(`The step line, ${mode}`);
    for (const [kase, step, line] of [["unconnected", 1, "Wi-Fi setup, step 1 of 2: connect"],
      ["no_network", 2, "Wi-Fi setup, step 2 of 2: choose your network"], ["off", null, null], ["other_network", null, null]]) {
      CARD = { case: kase, step, adapter: "wlo1", declined: false, wiki: WIKI, joined: "Skynet", chosen: ["Skynet_iot"] };
      const { root: r } = await open("/networks", mode);
      const at = card(r).querySelector("[data-step]");
      check(`${kase}: ${line || "no step"}`, line ? at && at.textContent === line && at === card(r).firstElementChild : !at, at && at.textContent);
    }
    console.log(`No to connecting, then choose, ${mode}`);
    CARD = { case: "unconnected", adapter: "wlo1", declined: false, wiki: WIKI };
    const { root: next } = await open("/networks", mode, { wifi_adapter_no: () => ({ folded: true,
      card: { case: "no_network", adapter: "wlo1", declined: false, wiki: WIKI } }) });
    card(next).querySelector('[data-answer="no"]').click();
    await settle();
    check("the next question is asked at once", card(next).querySelector("h3")
      && card(next).querySelector("h3").textContent === "Show Device Sentinel Which Wi-Fi Networks Your IoT Devices Use?", card(next).textContent);
    check("the tab still counts it", tabs(next).includes("Networks (1)"), tabs(next));
    console.log(`No and Show, ${mode}`);
    CARD = { case: "off", adapter: "wlo1", declined: false, wiki: WIKI };
    let said = 0;
    let { root, calls } = await open("/networks", mode, { wifi_adapter_no: () => { said += 1; return { folded: true }; } });
    card(root).querySelector('[data-answer="no"]').click();
    await settle();
    check("No is sent once", said === 1 && calls.filter((m) => m.type === "device_sentinel/wifi_adapter_no").length === 1);
    const folded = card(root);
    check("the card folds to one line", folded && folded.hasAttribute("data-folded") && !folded.querySelector("h3"), folded && folded.outerHTML);
    check("the folded line says why", folded.textContent.includes("Device Sentinel is not using your Wi-Fi adapter. Wi-Fi outages are judged from your router integration instead."));
    check("the count is gone", tabs(root).includes("Networks") && !tabs(root).some((t) => t.startsWith("Networks (")), tabs(root));
    folded.querySelector("button").click();
    await settle();
    const shown = card(root);
    check("Show opens the card again", shown && !!shown.querySelector("h3") && !!shown.querySelector('[data-answer="yes"]'));
    check("an answered card offers no second No", !shown.querySelector('[data-answer="no"]'));
    check("the count stays gone", !tabs(root).some((t) => t.startsWith("Networks (")), tabs(root));
    console.log(`Answered before, ${mode}`);
    CARD = { case: "no_adapter", adapter: null, declined: true, wiki: WIKI };
    ({ root } = await open("/networks", mode));
    check("a No kept from before shows folded", card(root) && card(root).hasAttribute("data-folded"));
    check("its folded line", card(root).textContent.includes("No Wi-Fi adapter: Wi-Fi outages are judged from your router."));
    CARD = { case: "other_network", adapter: "wlo1", declined: true, wiki: WIKI, joined: "Skynet", chosen: ["A", "B", "C"] };
    ({ root } = await open("/networks", mode));
    check("connected to another network, folded", card(root).textContent.includes("a different network than the one you chose"));
    card(root).querySelector("button").click();
    await settle();
    check("several chosen networks are named", card(root).textContent.includes("but you chose A, B and C in"), card(root).textContent);
    console.log(`No card, ${mode}`);
    CARD = null;
    ({ root } = await open("/networks", mode));
    check("no card where the server reports none", !card(root));
    check("the tab reads Networks", tabs(root).includes("Networks"), tabs(root));
    console.log(`A failed No, ${mode}`);
    CARD = { case: "off", adapter: "wlo1", declined: false, wiki: WIKI };
    ({ root } = await open("/networks", mode, { wifi_adapter_no: () => { throw new Error("Device Sentinel is not loaded."); } }));
    card(root).querySelector('[data-answer="no"]').click();
    await settle();
    check("a refused No keeps the card open and says why",
      card(root) && !card(root).hasAttribute("data-folded") && card(root).textContent.includes("Device Sentinel is not loaded."));
    check("the count stays", tabs(root).includes("Networks (1)"), tabs(root));
    console.log(`Empty tab, ${mode}`);
    CARD = { case: "no_adapter", adapter: null, declined: false, wiki: WIKI };
    AIR = air({ scan: "no_adapter", watching: false });
    const saved = ROWS.splice(0);
    ({ root } = await open("/networks", mode));
    check("the card leads an empty tab too", card(root) && root.querySelector(".pane").firstElementChild === card(root));
    ROWS.push(...saved);
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
