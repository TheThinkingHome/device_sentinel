// File: tools/panel_checks/check_short_drop_outs.js, Version: 0.32.9 (2026-12-24)
// Panel checks: a device with short drop-outs, on its page, on Signal
// Trends and in the Daily Brief's own section (rules SIG-16, SIG-17,
// BRIEF-19).
// Run with: LC_ALL=en_US.UTF-8 node check_short_drop_outs.js [path/to/panel.js]
// The harness behaves like Home Assistant's router: whenever the
// address changes, by a link, a pushState or the back button, it hands
// the panel its new route, which is how the panel learns where it is.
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

const DEVICE = payloads._ids.bravo;

(async () => {
  console.log("The device page");
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      device: (d) => ({ ...d, status: { ...d.status, category: "short_drop_outs", flap: "3 in the last 12 hours" } }),
    });
    const said = text(root);
    check("reads Short drop-outs with the count", said.includes("Short drop-outs, 3 in the last 12 hours"), said.slice(0, 200));
  }
  {
    // Muted for freeze alone, the device is still listed with short
    // drop-outs: the word keeps its colour and says no "muted" (rule SIG-17).
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      device: (d) => ({ ...d, identity: { ...d.identity, muted: "freeze (integration)" },
        status: { ...d.status, category: "short_drop_outs", flap: "3 in the last 12 hours", muted_shown: false } }),
    });
    const said = text(root);
    check("a mute that does not cover it leaves it unmuted", said.includes("Short drop-outs, 3 in the last 12 hours")
      && !said.includes("12 hours, muted"), said.slice(0, 200));
  }
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      device: (d) => ({ ...d, identity: { ...d.identity, muted: "freeze (device)" },
        status: { ...d.status, category: "frozen", flap: "", muted_shown: true } }),
    });
    check("a mute that covers it says muted", text(root).includes("Frozen, muted"), text(root).slice(0, 200));
  }
  console.log("The Short drop-outs row (rule SIG-16)");
  const drops = { count: 3, longest: 1260, last: "2026-11-01T19:41:00+00:00", hours: 12 };
  const rowText = (root) => {
    const cells = [...root.querySelectorAll(".pane td, .pane th")];
    const at = cells.findIndex((c) => c.textContent === "Short drop-outs");
    return at < 0 ? null : cells[at + 1].textContent;
  };
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      status: (st) => ({ ...st, dashboard: "advanced" }),
      device: (d) => ({ ...d, identity: { ...d.identity, short_drops: drops, dropping_out: false } }),
    });
    const said = rowText(root);
    check("Advanced shows the row", said !== null, said);
    check("with the count, the longest and the last", said && said.startsWith("3 in the last 12 hours, the longest 21m, the last at "), said);
  }
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      status: (st) => ({ ...st, dashboard: "simple" }),
      device: (d) => ({ ...d, identity: { ...d.identity, short_drops: drops, dropping_out: false } }),
    });
    check("Simple leaves it out while the device is not dropping out", rowText(root) === null, rowText(root));
  }
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      status: (st) => ({ ...st, dashboard: "simple" }),
      device: (d) => ({ ...d, identity: { ...d.identity, short_drops: drops, dropping_out: true } }),
    });
    check("Simple shows it while the device keeps dropping out", rowText(root) !== null, rowText(root));
  }
  {
    const { root } = await open(`${PREFIX}/device/${DEVICE}`, {
      status: (st) => ({ ...st, dashboard: "advanced" }),
      device: (d) => ({ ...d, identity: { ...d.identity, short_drops: null, dropping_out: false } }),
    });
    check("no short drops, no row", rowText(root) === null, rowText(root));
  }
  console.log("Signal Trends");
  {
    const { root } = await open(`${PREFIX}/signal-trends`, {
      signal_trends: (s) => ({ ...s, dropping_out: [{ device_id: DEVICE, name: "S73 Door tilt sensor", drops: 5, since: "2026-09-24T12:00:00+00:00", signal: 110 }] }),
    });
    const heads = [...root.querySelectorAll("h3")].map((h) => h.textContent);
    check("has Devices With Short Drop-Outs", heads.some((h) => h.startsWith("Devices With Short Drop-Outs")), heads);
    check("its count column reads LAST 12 HOURS", text(root).includes("LAST 12 HOURS"));
    check("naming the device", text(root).includes("S73 Door tilt sensor"));
    check("with the check to make", text(root).includes("Check its signal and the router it connects through."));
  }
  {
    const { root } = await open(`${PREFIX}/signal-trends`, { signal_trends: (s) => ({ ...s, dropping_out: [] }) });
    check("an empty section says so", text(root).includes("No device has short drop-outs."));
  }
  console.log("The Daily Brief's section (rule BRIEF-19)");
  const DROPS = { help: "A short drop-out is a device that lost its connection for a few minutes.", rows: [
    { device_id: DEVICE, name: "Door Laundry", network: "Zigbee2MQTT", times: 3, longest: "9m", last: "2026-09-25T09:00:00+00:00", with: "Leak Laundry, Plug Laundry" },
  ] };
  const sections = (root) => [...root.querySelectorAll(".pane h3.section")].map((h) => h.textContent);
  {
    const { root } = await open(PREFIX, { brief: (b) => ({ ...b, drops: DROPS }) });
    check("between the Problem List and Repeat Offenders", JSON.stringify(sections(root))
      === JSON.stringify(["Problem List", "Short Drop-Outs", "Repeat Offenders", "What Happened"]), sections(root));
    const table = [...root.querySelectorAll(".pane table")].find((t) => t.textContent.includes("LAST 24 HOURS"));
    check("its columns", !!table && [...table.querySelectorAll("th")].map((th) => th.textContent).join()
      === "DEVICE,NETWORK,LAST 24 HOURS,LONGEST,LAST ONE,WITH");
    const cells = table ? [...table.querySelectorAll("tbody td")].map((td) => td.textContent) : [];
    check("the device linked, with its count, longest and companions", cells[0] === "Door Laundry" && cells[2] === "3" && cells[3] === "9m"
      && cells[5] === "Leak Laundry, Plug Laundry" && !!table.querySelector("tbody a"), cells);
    check("its help sits over the table", text(root).indexOf(DROPS.help) > 0 && text(root).indexOf(DROPS.help) < text(root).indexOf("LAST 24 HOURS"));
  }
  {
    const { root } = await open(PREFIX, { brief: (b) => ({ ...b, drops: { rows: [], help: DROPS.help } }) });
    check("nothing at all on a day with none", !sections(root).includes("Short Drop-Outs") && !text(root).includes(DROPS.help), sections(root));
    const older = await open(PREFIX, { brief: (b) => { delete b.drops; return b; } });
    check("an older server's answer draws as before", sections(older.root).length === 3, sections(older.root));
  }
  console.log(`${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
