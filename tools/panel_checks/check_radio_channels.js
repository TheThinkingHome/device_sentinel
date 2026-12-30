// File: tools/panel_checks/check_radio_channels.js, Version: 0.33.11 (2026-12-30)
// Panel checks: radio channels (rules SIG-19, DASH-19, REC-13).
// The Networks tab's chart sits at the top, Advanced only, red where a
// network overlaps a Zigbee or Thread channel. A device page's Radio
// Channel row is Advanced only and carries its warning. The Wi-Fi page
// lists the networks the server hears; the Matter page its Thread
// channels. A channel card shows on its network's page and on the
// Recommendations tab.
// Run with: LC_ALL=en_US.UTF-8 node check_radio_channels.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PREFIX = "/device-sentinel";
const DEVICE = payloads._ids.bravo;

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) { passed += 1; console.log(`  ok    ${label}`); return; }
  failed += 1;
  console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));

const COUNTS = { frozen: 0, unavailable: 0, never_reported: 0, battery: 0, signal: 0, drops: 0 };
const AIR = {
  scanned_at: "2026-11-17T19:40:00+00:00", scan: "ok",
  wifi: [
    { ssid: "Neighbour", mhz: 2412, channel: 1, band: "2.4 GHz", signal: 52, own: false, bad: true },
    { ssid: "", mhz: 2412, channel: 1, band: "2.4 GHz", signal: 50, own: false, bad: true },
    { ssid: "Home", mhz: 2427, channel: 4, band: "2.4 GHz", signal: 84, own: true, bad: false },
    { ssid: "Across", mhz: 2437, channel: 6, band: "2.4 GHz", signal: 34, own: false, bad: false },
    { ssid: "Upstairs", mhz: 2462, channel: 11, band: "2.4 GHz", signal: 99, own: false, bad: false },
    { ssid: "Home", mhz: 5180, channel: 36, band: "5 GHz", signal: 70, own: true, bad: false },
  ],
  zigbee: [{ key: "z2m", name: "Zigbee2MQTT", channel: 11, mhz: 2405, devices: 74 }, { key: "zha", name: "ZHA", channel: 25, mhz: 2475, devices: 3 }],
  thread: [],
  overlaps: [],
};
const NETWORKS = { rows: [
  { key: "z2m", name: "Zigbee2MQTT", kind: "z2m", status: { state: "ok", words: "Running", since: null }, watched: 2,
    with_problem: 0, counts: COUNTS, last_outage: null, outages: 0 },
], air: AIR };
const WIFI_CARD = { kind: "channel", channel: 6, reason: "wifi:4:crowded", ack_key: "net:wifi:channel:wifi:4:crowded", acknowledged: false,
  sentence: "Your Wi-Fi on channel 4 overlaps a neighbor's network on channel 1, heard at 52%. If your router lets you choose, channel 6 is clearer: it covers none of your Zigbee or Thread channels, and the strongest network heard near it is at 34%.",
  question: "A mesh router that picks its own channel may change it back. Device Sentinel only hears Wi-Fi where your server is." };
const PAGE = (key, extra = {}) => ({
  key, name: key === "wifi" ? "Wi-Fi" : "Matter", kind: key, status: { state: "ok", words: "Running", since: null },
  watched: 1, with_problem: 0, counts: COUNTS, window_days: 30, hardware: [], outages: [], notices: [], sensors: [],
  signal: null, pairing: null, wifi: null, devices: [], makeup: { roles: [], power: [], makers: [], other_makers: 0 },
  up: {}, patterns: [], cards: [], offenders: { repeat: [], drops: [] }, wifi_changes: null,
  firmware: { updates: [], changed: [], mixed: [] }, noise: null, own_page: false, radio: null, ...extra,
});

async function open(path, mode = "advanced", answers = {}, width = 0) {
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
  if (width) Object.defineProperty(panel, "clientWidth", { value: width });
  const route = () => ({ prefix: PREFIX, path: window.location.pathname.slice(PREFIX.length) });
  window.addEventListener("location-changed", () => {
    if (window.location.pathname.startsWith(PREFIX)) panel.route = route();
  });
  window.document.body.append(panel);
  panel.route = route();
  const hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (answers[kind]) return answers[kind](message);
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: mode };
      if (kind === "networks") return JSON.parse(JSON.stringify(NETWORKS));
      if (kind === "device") {
        const page = JSON.parse(JSON.stringify(payloads.device));
        page.identity.device_id = message.device_id;
        page.identity.radio = { kind: "zigbee", channel: 11, words: "Zigbee channel 11, from Zigbee2MQTT",
          warn: "A neighbor's Wi-Fi on channel 1, heard at 52%, covers this channel." };
        return page;
      }
      if (kind === "device_choices") return { areas: [], labels: [] };
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    themes: { darkMode: false },
  };
  panel.hass = hass;
  await settle();
  await settle();
  return { window, panel, root: panel.shadowRoot };
}

const text = (root) => root.querySelector(".pane").textContent;
const noStrays = (root) => !/\b(null|undefined|NaN)\b|\[object/.test(text(root));
const chart = (root) => root.querySelector(".pane [data-chart=air]");

(async () => {
  console.log("The Networks tab's chart, Advanced");
  let { root } = await open("/networks");
  const c = chart(root);
  check("the chart is there", Boolean(c));
  check("it is the first thing on the tab", c && root.querySelector(".pane").firstElementChild === c);
  check("its title and caption", c && c.textContent.includes("What the Server Hears") && c.textContent.includes("share one band"));
  const shapes = c ? [...c.querySelectorAll("path")] : [];
  check("one shape a channel's networks within four points, none for 5 GHz", shapes.length === 4, shapes.length);
  const red = shapes.filter((p) => p.getAttribute("stroke").includes("error-color"));
  check("the networks over Zigbee channel 11 are one red shape, naming both", red.length === 1
    && red[0].textContent.startsWith("Neighbour, (hidden network)"), red.map((p) => p.textContent));
  check("the house's own network drawn in its own colour",
    shapes.some((p) => p.getAttribute("stroke").includes("primary-color")));
  const bars = c ? [...c.querySelectorAll("rect")] : [];
  check("one bar per Zigbee network", bars.length === 2, bars.length);
  check("the Zigbee networks are named with their channels", c && c.textContent.includes("Zigbee2MQTT on 11 \u00b7 ZHA on 25"));
  const labels = c ? [...c.querySelectorAll("text.netname")].map((t) => t.textContent) : [];
  check("a name over each channel's networks, the shortest first and the rest counted",
    JSON.stringify(labels.sort()) === JSON.stringify(["Across", "Home", "Neighbour +1", "Upstairs"]), labels);
  const zrow = c ? [...c.querySelectorAll("text")].filter((t) => /^(1[1-9]|2[0-6])$/.test(t.textContent) && t.getAttribute("y") < 60) : [];
  check("every Zigbee channel from 11 to 26 along the top", zrow.length === 16, zrow.length);
  check("the ones in use in colour", zrow.filter((t) => (t.getAttribute("style") || "").includes("success-color")).map((t) => t.textContent).join() === "11,25");
  // Rounded and level across the width: flat to 7 MHz from the middle,
  // nothing left at 12, and no corner between them (rule DASH-19).
  const PX = (900 - 56 - 16) / (2486 - 2397);
  const wide = shapes.map((p) => {
    const d = p.getAttribute("d");
    const xs = [...d.matchAll(/([\d.]+),[\d.]+/g)].map((m) => Number(m[1]));
    return { curves: (d.match(/C/g) || []).length, lines: (d.match(/L/g) || []).length,
      foot: (Math.max(...xs) - Math.min(...xs)) / PX, top: (xs[4] - xs[3]) / PX };
  });
  check("each shape has two rounded sides and one level top",
    wide.every((s) => s.curves === 2 && s.lines === 1), wide);
  check("24 MHz at the foot and 14 across the top",
    wide.every((s) => Math.abs(s.foot - 24) < 0.1 && Math.abs(s.top - 14) < 0.1), wide);
  // Each network's channel is marked under its middle, in its colour.
  const marks = c ? [...c.querySelectorAll("line.wifimark")] : [];
  const numbers = c ? [...c.querySelectorAll("text.wifinum")] : [];
  check("Wi-Fi channels 1 to 13 along the bottom", numbers.map((t) => t.textContent).join() === "1,2,3,4,5,6,7,8,9,10,11,12,13");
  const heard = [...new Set(AIR.wifi.filter((r) => r.band === "2.4 GHz").map((r) => String(r.channel)))].sort((a, b) => a - b);
  check("a mark under the middle of each network heard, and no other",
    numbers.filter((t) => /fill:/.test(t.getAttribute("style") || "")).map((t) => t.textContent).join() === heard.join()
    && marks.length === heard.length, [heard, marks.length]);
  check("each mark stands over its own number", marks.every((m) =>
    numbers.some((t) => /fill:/.test(t.getAttribute("style") || "") && t.getAttribute("x") === m.getAttribute("x1"))));
  check("the mark of a network over a Zigbee channel is red", marks.filter((m) => m.getAttribute("stroke").includes("error-color")).length === 1);
  check("the words say what the height and the width are, and what is missing", c && c.textContent.includes(
    "The height is how strongly your server hears the network. The width is the air it fills, not the channels your devices can use. The chart can't show how busy a network is."));
  check("thin lines", shapes.every((p) => Number(p.getAttribute("stroke-width")) <= 1.5));
  check("the chart keeps its own width", /\.airbox \{ max-width: 940px; \}/.test(root.querySelector("style").textContent));
  check("the 50% line is dashed", c && [...c.querySelectorAll("line")].some((l) => l.getAttribute("stroke-dasharray")));
  check("no stray words", noStrays(root), text(root));
  // Each network's name is in its own bar's colour, so Thread on 25 is
  // never in Zigbee green (rule SIG-12).
  const spans = c ? [...c.querySelectorAll("tspan")].filter((t) => / on \d+$/.test(t.textContent)) : [];
  check("each network's name in its bar's colour", spans.length === bars.length
    && spans.every((t, i) => (t.getAttribute("style") || "").includes(bars[i].getAttribute("fill"))),
    spans.map((t) => [t.textContent, t.getAttribute("style")]));
  // The names start far enough in that "Zigbee" is never cut off.
  const names = c ? [...c.querySelectorAll("text.axis")].find((t) => / on 11/.test(t.textContent)) : null;
  check("the names start inside the chart", names && Number(names.getAttribute("x")) >= 56, names && names.getAttribute("x"));
  const keys = [...root.querySelectorAll(".pane [data-chart=air] .legend > span")].map((s) => s.textContent);
  check("the key: both Wi-Fi colours, the red, Zigbee, and no Thread without Thread",
    keys.join() === "Your Wi-Fi,A neighbor's Wi-Fi,Covers a Zigbee or Thread channel,Zigbee", keys);
  check("the help says what the server hears and that another room differs",
    text(root).includes("This is what the server hears. A coordinator in another room can hear something else."), text(root));

  console.log("On a phone");
  {
    // Drawn as narrow as the page, so the lettering keeps its size, with
    // the channels in use always numbered.
    ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)),
      air: { ...AIR, zigbee: [{ ...AIR.zigbee[0], channel: 20, mhz: 2450 }, AIR.zigbee[1]] } }) }, 390));
    const small = chart(root).querySelector("svg.airchart");
    const wide = Number(small.getAttribute("viewBox").split(" ")[2]);
    check("the chart is as wide as the page", wide === 268, wide);
    const rows = [...small.querySelectorAll("text.axis")].filter((t) => /^\d+$/.test(t.textContent));
    const top = rows.filter((t) => !t.classList.contains("wifinum"));
    const low = rows.filter((t) => t.classList.contains("wifinum"));
    check("the channels in use, and the others where there is room", top.map((t) => t.textContent).join() === "11,13,15,17,20,23,25", top.map((t) => t.textContent));
    check("Wi-Fi channels the same", ["1", "4", "6", "11"].every((n) => low.some((t) => t.textContent === n)), low.map((t) => t.textContent));
    // A block of flats: 40 networks, on each channel.
    ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)), air: { ...AIR,
      wifi: Array.from({ length: 40 }, (_, i) => ({ ssid: `Neighbor number ${i}`, mhz: 2412 + 5 * (i % 13), channel: 1 + (i % 13), band: "2.4 GHz",
        signal: 5 + ((i * 37) % 95), own: i === 9, bad: false })) } }) }, 390));
    const crowd = chart(root).querySelector("svg.airchart");
    const crowded = [...crowd.querySelectorAll("text.wifinum")];
    check("a crowd keeps the house's own channel numbered", crowded.some((t) => t.textContent === "10"), crowded.map((t) => t.textContent));
    check("and every name above the floor", [...crowd.querySelectorAll("text.netname")].every((t) => Number(t.getAttribute("y")) < 254));
    for (const row of [top, low, crowded]) {
      const at = row.map((t) => [Number(t.getAttribute("x")), t.textContent.length * 6.7]);
      check("no two numbers touch", at.every(([x, w], i) => !i || x - at[i - 1][0] > (w + at[i - 1][1]) / 2), at);
    }
    check("nothing runs off the side", [...small.querySelectorAll("text.netname")].every((t) => {
      const half = t.textContent.length * 3.2;
      return Number(t.getAttribute("x")) - half >= 0 && Number(t.getAttribute("x")) + half <= wide;
    }));
  }

  console.log("Several networks on one channel");
  // The mark takes the color of the one that matters most, whichever the
  // scan lists first: red, then the house's own, then a neighbor's.
  const net = (ssid, channel, signal, own, bad) => ({ ssid, mhz: 2407 + 5 * channel, channel, band: "2.4 GHz", signal, own, bad });
  const mix = [net("Weak", 1, 20, false, false), net("Loud", 1, 60, false, true), net("Next door", 11, 90, false, false), net("Home", 11, 40, true, false)];
  for (const wifi of [mix, [...mix].reverse()]) {
    ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)), air: { ...AIR, wifi } }) }));
    const strokes = [...chart(root).querySelectorAll("line.wifimark")].map((m) => m.getAttribute("stroke"));
    check("one mark a channel, red before the house's own and its own before a neighbor's",
      strokes.length === 2 && strokes[0].includes("error-color") && strokes[1].includes("primary-color"), strokes);
  }

  console.log("A Thread network beside Zigbee");
  ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)),
    air: { ...AIR, zigbee: [AIR.zigbee[0]], thread: [{ key: "matter", name: "Thread", channel: 25, mhz: 2475, devices: 4 }] } }) }));
  const tc = chart(root);
  const tspans = tc ? [...tc.querySelectorAll("tspan")].filter((t) => / on \d+$/.test(t.textContent)) : [];
  const t25 = tspans.find((t) => t.textContent === "Thread on 25");
  check("Thread on 25 is in Thread's colour, not Zigbee's", t25 && /info-color/.test(t25.getAttribute("style") || "")
    && !/success-color/.test(t25.getAttribute("style") || ""), tspans.map((t) => [t.textContent, t.getAttribute("style")]));
  check("the key has Thread", [...root.querySelectorAll(".pane [data-chart=air] .legend > span")].some((s) => s.textContent === "Thread"));

  console.log("The chart, Simple");
  ({ root } = await open("/networks", "simple"));
  check("Simple shows the chart too, above the networks", Boolean(chart(root))
    && chart(root).compareDocumentPosition(root.querySelector(".pane table")) === 4);

  console.log("No Wi-Fi adapter");
  ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)),
    air: { ...AIR, scan: "no_adapter", scanned_at: null, wifi: [] } }) }));
  check("the Zigbee bars still show", chart(root) && chart(root).querySelectorAll("rect").length === 2);
  check("with a note saying why there is no Wi-Fi", text(root).includes("no Wi-Fi adapter"), text(root));
  const noWifiKeys = [...root.querySelectorAll(".pane [data-chart=air] .legend > span")].map((s) => s.textContent);
  check("no Wi-Fi colours in the key when no Wi-Fi is heard", noWifiKeys.join() === "Zigbee", noWifiKeys);
  check("and no line about what the server hears", !text(root).includes("This is what the server hears"), text(root));
  check("nor about a height and a width that are not there", !text(root).includes("The height is"), text(root));
  check("and no Wi-Fi channel marked", !chart(root).querySelector("line.wifimark"));

  check("no red key when nothing is red", !text(root).includes("Covers a Zigbee or Thread channel"));
  ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)),
    air: { ...AIR, scan: "adapter_off", scanned_at: null, wifi: [] } }) }));
  check("an adapter not connected says why no Wi-Fi is drawn", text(root).includes("adapter is not connected to a network, so only Zigbee and Thread channels can be shown."), text(root));

  console.log("Nothing to draw");
  ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)),
    air: { ...AIR, scan: "no_supervisor", wifi: [], zigbee: [], thread: [] } }) }));
  check("no chart at all", !chart(root));
  ({ root } = await open("/networks", "advanced", { networks: async () => ({ ...JSON.parse(JSON.stringify(NETWORKS)),
    air: { ...AIR, scan: "no_supervisor", scanned_at: null, wifi: [] } }) }));
  check("without Supervisor, the note says where Wi-Fi is heard",
    text(root).includes("Device Sentinel hears Wi-Fi only on Home Assistant OS or Supervised when enabled, so only the Zigbee and Thread channels are shown."), text(root));
  ({ root } = await open("/networks", "advanced", { networks: async () => ({ rows: NETWORKS.rows }) }));
  check("a 0.29.5 answer with no chart data still paints the tab", !chart(root) && text(root).includes("Zigbee2MQTT"));

  console.log("A device page's Radio Channel row");
  ({ root } = await open(`/device/${DEVICE}`));
  check("Advanced shows the row", text(root).includes("Radio Channel") && text(root).includes("Zigbee channel 11, from Zigbee2MQTT"), text(root));
  check("with its warning", text(root).includes("heard at 52%, covers this channel"));
  ({ root } = await open(`/device/${DEVICE}`, "simple"));
  check("Simple leaves it out", !text(root).includes("Radio Channel"));

  console.log("The Wi-Fi page");
  ({ root } = await open("/network/wifi?from=networks", "advanced", { network: async () => PAGE("wifi", {
    radio: { scanned_at: AIR.scanned_at, scan: "ok", heard: AIR.wifi }, cards: [WIFI_CARD] }) }));
  check("Networks the Server Hears", text(root).includes("Networks the Server Hears"), text(root));
  const rows = [...root.querySelectorAll(".pane table[data-shares=heard] tbody tr")];
  check("a row per network heard", rows.length === 6, rows.length);
  check("a hidden network reads so", rows[1] && rows[1].textContent.startsWith("Hidden network"));
  check("the house's own marked Yes", rows[2] && rows[2].children[1].textContent === "Yes");
  check("the channel 1 rows are red", rows[0] && /error-color/.test(rows[0].children[3].getAttribute("style") || ""));
  check("the channel card is on the page", text(root).includes("Recommendations for This Network") && text(root).includes("channel 6 is clearer"));
  check("no stray words", noStrays(root), text(root));
  let sent = [];
  ({ root } = await open("/network/wifi?from=networks", "advanced", {
    network: async () => PAGE("wifi", { radio: { scanned_at: AIR.scanned_at, scan: "ok", heard: AIR.wifi }, cards: [WIFI_CARD] }),
    recommendation_ack: async (m) => { sent.push(m); return {}; } }));
  const tick = root.querySelector(".pane article.rec input[type=checkbox][aria-label=Acknowledged]");
  check("the channel card has the Acknowledged tick, as every recommendation has", Boolean(tick));
  check("and no Dismiss button", ![...root.querySelectorAll(".pane button")].some((b) => b.textContent === "Dismiss"));
  if (tick) { tick.checked = true; tick.dispatchEvent(new root.ownerDocument.defaultView.Event("change")); await settle(); }
  check("ticking sends the card's own key", sent.length === 1 && sent[0].line === WIFI_CARD.ack_key && sent[0].on === true, sent);
  ({ root } = await open("/network/wifi?from=networks", "advanced", {
    network: async () => PAGE("wifi", { radio: { scanned_at: AIR.scanned_at, scan: "ok", heard: AIR.wifi },
      cards: [{ ...WIFI_CARD, acknowledged: true }] }) }));
  const faded = root.querySelector(".pane article.rec");
  check("a ticked card stays, faded, its box ticked", faded && faded.classList.contains("acked")
    && faded.querySelector("input[type=checkbox]").checked);
  ({ root } = await open("/network/wifi?from=networks", "advanced", { network: async () => PAGE("wifi", {
    radio: { scanned_at: null, scan: "no_adapter", heard: [] } }) }));
  check("no scan says why", text(root).includes("cannot scan for Wi-Fi"), text(root));
  check("no adapter is told as no adapter", text(root).includes("lists no Wi-Fi adapter") && !text(root).includes("Supervisor"), text(root));
  ({ root } = await open("/network/wifi?from=networks", "advanced", { network: async () => PAGE("wifi", {
    radio: { scanned_at: null, scan: "no_supervisor", heard: [] } }) }));
  check("no Supervisor is told as no Supervisor", text(root).includes("cannot reach the Supervisor") && !text(root).includes("no Wi-Fi adapter"), text(root));

  console.log("The Matter page");
  ({ root } = await open("/network/matter?from=networks", "advanced", { network: async () => PAGE("matter", {
    radio: { thread: [{ channel: 15, devices: 4 }] } }) }));
  check("Thread channels", text(root).includes("Thread Channels") && text(root).includes("Channel 15") && text(root).includes("4 devices report it"), text(root));

  console.log("The Recommendations tab");
  ({ root } = await open("/recommendations", "advanced", { recommendations: async () => ({
    ...JSON.parse(JSON.stringify(payloads.recommendations)), networks: [{ key: "wifi", name: "Wi-Fi", cards: [WIFI_CARD] }] }) }));
  const card = root.querySelector(".pane article[data-kind='network-wifi-channel-6']");
  check("the channel card names its network", card && card.textContent.startsWith("Wi-Fi"), card && card.textContent);
  check("with its caveat", card && card.textContent.includes("may change it back"));
  check("an unticked card counts in the tab", /Recommendations \(\d+\)/.test([...root.querySelectorAll(".tab")].map((t) => t.textContent).join()));
  const countOf = (r) => Number(([...r.querySelectorAll(".tab")].map((t) => t.textContent).find((t) => t.startsWith("Recommendations")) || "").replace(/\D/g, "") || 0);
  const before = countOf(root);
  ({ root } = await open("/recommendations", "advanced", { recommendations: async () => ({
    ...JSON.parse(JSON.stringify(payloads.recommendations)), networks: [{ key: "wifi", name: "Wi-Fi", cards: [{ ...WIFI_CARD, acknowledged: true }] }] }) }));
  check("a ticked card leaves the count", countOf(root) === before - 1, [before, countOf(root)]);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
