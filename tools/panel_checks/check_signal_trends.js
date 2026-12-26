// File: tools/panel_checks/check_signal_trends.js, Version: 0.32.12 (2026-12-26)
// Panel checks: the Signal Trends tab. Each row adds up: THIS WEEK
// less BEFORE THIS WEEK is CHANGE, no sign reads "+0" or "-0.0", and
// the columns and the caption name what they show (rule SIG-12).
// Run with: LC_ALL=en_US.UTF-8 node check_signal_trends.js [path/to/panel.js]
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

const row = (over) => ({
  device_id: "x", name: "Device", scale: "lqi", now: 100, normal: 100, line: 60,
  week: 100, usual: 100, change: 0, spreads: 0, bad_days: 0, readings_a_day: 24, days: 60, ...over,
});
// A real Temperature Living Room row: the last seven
// days' middle 174, the days before them 218, its normal 138.
const ROWS = [
  row({ device_id: "t", name: "Temperature Living Room", now: 188, normal: 138, line: 98,
    week: 174.4, usual: 218.4, change: -44.0, spreads: -2.5, bad_days: 1 }),
  row({ device_id: "s", name: "Steady Plug", week: 120.6, usual: 120.9, change: -0.3, spreads: -0.04 }),
  row({ device_id: "u", name: "Up Plug", week: 120.4, usual: 120.1, change: 0.3, spreads: 0.04 }),
];
const TRENDS = (reply) => ({ ...reply, devices: ROWS, scales: { lqi: 3 }, counts: { unsteady: 1, steady: 2 } });

(async () => {
  console.log("Signal Trends: each row adds up (0.27.3)");
  const { root } = await open(`${PREFIX}/signal-trends`, { signal_trends: TRENDS });
  const tables = [...root.querySelectorAll(".pane table")].filter((t) => /CHANGE/.test(t.textContent));
  const heads = tables.length ? [...tables[0].querySelectorAll("thead th")].map((th) => th.textContent.replace(/[▲▼↑↓\s]+$/u, "").trim()) : [];
  check("The first column of figures is THIS WEEK, not NOW or LAST 7 DAYS", heads.some((h) => h === "THIS WEEK")
    && !heads.some((h) => h.startsWith("NOW") || h.startsWith("LAST 7 DAYS")), heads);
  // One normal (rule SIG-12): NORMAL, the weeks before, stands just
  // before CHANGE; the low end is NORMAL LOW, and nothing reads ITS NORMAL.
  const usualAt = heads.findIndex((h) => h === "NORMAL");
  const changeAt = heads.findIndex((h) => h === "CHANGE");
  check("NORMAL stands just before CHANGE, NORMAL LOW is the low end, and no column reads USUAL or ITS NORMAL", usualAt >= 0 && changeAt === usualAt + 1
    && heads.includes("NORMAL LOW") && !heads.includes("USUAL") && !heads.includes("ITS NORMAL") && !heads.includes("BEFORE THIS WEEK"), heads);
  const caption = [...root.querySelectorAll(".pane p.small")].map((p) => p.textContent)
    .find((t) => t.startsWith("Each device's"));
  check("The caption is James's words exactly", caption === "Each device's typical signal this week, beside its history. "
    + "A large drop means its radio link has weakened this week.", caption);
  const bar = root.querySelector(".pane svg rect[role=link] title");
  check("A bar's words name the same two figures", !!bar && /this week against 218 before this week/.test(bar.textContent)
    && /, variance \u2212?\+?\d+\.\d\u00d7$/.test(bar.textContent) && !/usual|last 7 days/.test(bar.textContent), bar && bar.textContent);
  const cells = (name) => {
    for (const t of tables) {
      const tr = [...t.querySelectorAll("tbody tr")].find((r) => r.textContent.startsWith(name));
      if (tr) return [...tr.querySelectorAll("td")].map((td) => td.textContent);
    }
    return null;
  };
  const weekAt = heads.findIndex((h) => h === "THIS WEEK");
  const temp = cells("Temperature Living Room");
  check("Temperature Living Room reads 174, usual 218, change -44", !!temp && temp[weekAt] === "174" && temp[usualAt] === "218" && temp[changeAt] === "-44", temp);
  const steady = cells("Steady Plug");
  const up = cells("Up Plug");
  const swingAt = heads.findIndex((h) => h === "VARIANCE");
  const temp2 = cells("Temperature Living Room");
  check("The column is named VARIANCE, never spreads", swingAt >= 0 && !heads.some((h) => /SPREAD/.test(h)), heads);
  check("A row reads its variance: -2.5 reads \u22122.5\u00d7", !!temp2 && temp2[swingAt] === "\u22122.5\u00d7", temp2 && temp2[swingAt]);
  check("A change that rounds to nothing reads 0, not -0 or +0", !!steady && !!up && steady[changeAt] === "0" && up[changeAt] === "0", [steady && steady[changeAt], up && up[changeAt]]);
  check("Swings that round to nothing read 0.0\u00d7, never with a sign", !!steady && !!up && steady[swingAt] === "0.0\u00d7" && up[swingAt] === "0.0\u00d7", [steady && steady[swingAt], up && up[swingAt]]);
  const note = root.querySelector(".pane .statusline");
  check("The chart's note says how many are much weaker and much stronger than usual", !!note && /This week \d+ (is|are) much weaker than usual and \d+ much stronger\./.test(note.textContent) && !/spread/.test(note.textContent), note && note.textContent);
  check("A help line says what the usual swing is and what VARIANCE counts", /Its usual swing is how far its signal normally moves from one day to the next\. VARIANCE is how many of those swings this week's signal sits from its normal\./.test(root.querySelector(".pane").textContent));
  // The middle device reads against its normal, never "0 points" (rule
  // SIG-12).
  check("the middle device is told against its normal", !!note && /The middle device (sits at its normal|is \d+ points? (above|below) its normal)\./.test(note.textContent) && !/ 0 points/.test(note.textContent), note && note.textContent);

  // One normal: the bad-day threshold is red only on a row with a bad day
  // (rule SIG-12).
  const lineAt = heads.findIndex((h) => h === "BAD-DAY THRESHOLD");
  const lineCell = (name) => {
    const tr = [...root.querySelectorAll(".pane tbody tr")].find((r) => r.children[0] && r.children[0].textContent === name);
    return tr ? tr.children[lineAt] : null;
  };
  check("The bad-day threshold is red on a device with a bad day", /error-color/.test((lineCell("Temperature Living Room") || {}).getAttribute?.("style") || ""));
  check("and plain on a steady one", !/error-color/.test((lineCell("Steady Plug") || {}).getAttribute?.("style") || ""));
  check("The chart is titled for what it compares", [...root.querySelectorAll(".pane h3")].some((h) => h.textContent === "How Each Link Compares With Its Normal"));

  // A device silent for a week is named and left out (rule SIG-12).
  console.log("\nDevices silent this week (0.32.12)");
  const leftOut = async (names) => {
    const page = await open(`${PREFIX}/signal-trends`, { signal_trends: (reply) => ({ ...TRENDS(reply), silent: names.map((name) => ({ device_id: `id-${name}`, name })) }) });
    return page.root.querySelector(".pane");
  };
  const single = await leftOut(["Soil Irrigation"]);
  check("one is named, with a link to its page", single.textContent.includes("1 device has sent no signal in the last 7 days and is left out: Soil Irrigation.")
    && [...single.querySelectorAll("a")].some((a) => a.textContent === "Soil Irrigation" && a.getAttribute("href").includes("/device/id-Soil")), single.textContent.slice(0, 400));
  const many = await leftOut(["A1", "A2", "A3", "A4", "A5", "A6", "A7"]);
  check("over five, the rest are counted", many.textContent.includes("7 devices have sent no signal in the last 7 days and are left out: A1, A2, A3, A4, A5 and 2 more."), many.textContent.slice(0, 400));
  check("none, nothing is said", !(await leftOut([])).textContent.includes("left out"));

  // Days Several Devices Had a Bad Day: the last 30 days, older behind Show.
  console.log("\nThe last 30 days of bad days (0.30.13)");
  const day = (back) => new Date(Date.now() - back * 86400e3).toISOString().slice(0, 10);
  const days = await open(`${PREFIX}/signal-trends`, { signal_trends: (reply) => ({ ...TRENDS(reply),
    bad_days: [{ day: day(3), devices: 2 }, { day: day(20), devices: 3 }, { day: day(60), devices: 4 }, { day: day(90), devices: 2 }] }) });
  const dayTable = () => [...days.root.querySelectorAll(".pane table")].find((tb) => tb.textContent.startsWith("DAY"));
  check("Two recent days are shown", dayTable() && dayTable().querySelectorAll("tbody tr").length === 2, dayTable() && dayTable().querySelectorAll("tbody tr").length);
  const showOlder = [...days.root.querySelectorAll(".pane button")].find((b) => b.textContent === "Show 2 older days");
  check("and the older ones behind Show 2 older days", Boolean(showOlder));
  if (showOlder) { showOlder.click(); await settle(); }
  check("which shows all four", dayTable() && dayTable().querySelectorAll("tbody tr").length === 4);

  // A device whose comparison started again (rule SIG-21).
  console.log("\nStill Learning after a start again (0.30.13)");
  const again = await open(`${PREFIX}/signal-trends`, { signal_trends: (reply) => ({ ...TRENDS(reply),
    learning: [{ device_id: "r", name: "Re-paired Plug", scale: "lqi", now: 170, days: 3, from: day(-18),
      restarted: { since: day(3), reason: "repair" } },
    { device_id: "c", name: "Moved Plug", scale: "lqi", now: 168, days: 3, from: day(-18),
      restarted: { since: day(3), reason: "channel", before: 11, after: 20 } }], need: 21 }) });
  const learnHeads = [...again.root.querySelectorAll(".pane th")].map((h) => h.textContent);
  check("Still Learning says when each started again", learnHeads.includes("STARTED AGAIN"), learnHeads);
  const learnText = again.root.querySelector(".pane").textContent;
  check("re-paired, or the new channel, with the day", /re-paired \w+ \d+/.test(learnText) && /channel 20 from \w+ \d+/.test(learnText), learnText.slice(-400));

  // The kind chips choose between kinds of signal (rule SIG-12).
  console.log("\nKind chips only with two kinds of signal");
  const chipWords = (r) => [...r.querySelectorAll(".pane .chips .chip")].map((c) => c.textContent);
  const one = await open(`${PREFIX}/signal-trends`, { signal_trends: (reply) => ({ ...TRENDS(reply), scales: { rssi: 3 },
    devices: ROWS.map((r) => ({ ...r, scale: "rssi" })) }) });
  check("one kind: no All and RSSI chips", !chipWords(one.root).some((w) => /^(All|RSSI) \d/.test(w)), chipWords(one.root));
  check("one kind: every device still charted", one.root.querySelectorAll(".pane svg[aria-label^=\"Each device's signal\"] rect").length >= 3);
  const two = await open(`${PREFIX}/signal-trends`, { signal_trends: (reply) => ({ ...TRENDS(reply), scales: { lqi: 2, rssi: 1 },
    devices: [ROWS[0], ROWS[1], { ...ROWS[2], scale: "rssi" }] }) });
  const twoChips = chipWords(two.root);
  check("two kinds: All, link quality and RSSI chips", twoChips.includes("All 3") && twoChips.includes("link quality 2") && twoChips.includes("RSSI 1"), twoChips);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
