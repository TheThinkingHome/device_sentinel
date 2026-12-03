// File: tools/panel_checks/check_whats_new.js, Version: 0.30.19 (2026-12-02)
// Panel checks: the What's New tab (rule DASH-21). Its place on the tab
// row after an update, the hide tick and its note, the boxes, the
// welcome on a new install, the four ways to talk to the developer, the
// filled-in GitHub addresses, the live switches and the download.
// Run with: LC_ALL=en_US.UTF-8 node check_whats_new.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const PANEL = process.argv[2] || require("path").join(__dirname, "..", "..", "custom_components", "device_sentinel", "frontend", "panel.js");
const payloads = JSON.parse(fs.readFileSync(__dirname + "/payloads.json", "utf8"));
const PREFIX = "/device-sentinel";
const REPO = "https://github.com/TheThinkingHome/device_sentinel";

let passed = 0;
let failed = 0;
function check(label, ok, detail) {
  if (ok) { passed += 1; console.log(`  ok    ${label}`); return; }
  failed += 1;
  console.log(`  FAIL  ${label}${detail !== undefined ? `\n        got: ${JSON.stringify(detail)}` : ""}`);
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));

const VIEW = {
  shown: true, version: "0.30.19", since: "0.30.16", welcome: null,
  releases: [
    { version: "0.30.17", line: "**Matter.** A device paired to Home Assistant without a hub is now judged by its messages." },
    { version: "0.30.18", line: "**Tado and Lightwave hubs.** One alert when the hub goes down." },
    { version: "0.30.19", line: "**What's New.** This page." },
  ],
  breaking: [{ version: "0.30.18", text: "Automations that look for `hub_down`." }],
  looking_for: ["**Lutron.** Houses with a Caséta hub."],
  discussion: null,
  study: [{ label: "Tado", on: false }, { label: "Problem Sensors and Polling", on: true }],
  share_names: true, entry_id: "entry1", ha_version: "2026.10.3", repository: REPO,
};

async function open({ shown = true, view = VIEW, path = `${PREFIX}/whats-new`, simple = false } = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${path}`, virtualConsole,
  });
  const { window } = dom;
  window.customElements.define("ha-menu-button", class extends window.HTMLElement {});
  const opened = [];
  window.open = (url) => { opened.push(url); return null; };
  window.URL.createObjectURL = () => "blob:x";
  window.URL.revokeObjectURL = () => {};
  window.eval(fs.readFileSync(PANEL, "utf8"));
  const panel = window.document.createElement("device-sentinel-panel");
  const route = () => ({ prefix: PREFIX, path: window.location.pathname.slice(PREFIX.length) });
  window.addEventListener("location-changed", () => {
    if (window.location.pathname.startsWith(PREFIX)) panel.route = route();
  });
  window.document.body.append(panel);
  panel.route = route();
  const calls = [];
  const fetched = [];
  const hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "whats_new") return JSON.parse(JSON.stringify(view));
      if (kind === "whats_new_hide" || kind === "whats_new_switch") return {};
      if (kind === "status") {
        const status = JSON.parse(JSON.stringify(payloads.status));
        status.whats_new = shown;
        status.release = { words: "Device Sentinel 0.30.19", url: `${REPO}/releases/tag/0.30.19` };
        if (simple) status.dashboard = { mode: "simple" };
        return status;
      }
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    fetchWithAuth: async (url) => { fetched.push(url); return { ok: true, blob: async () => new window.Blob(["{}"]) }; },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    themes: { darkMode: false },
  };
  panel.hass = hass;
  for (let i = 0; i < 4; i += 1) await settle();
  return { window, panel, root: panel.shadowRoot, calls, opened, fetched };
}
const tabs = (root) => [...root.querySelectorAll(".tab")].map((t) => t.textContent.trim());
const text = (root) => root.textContent.replace(/\s+/g, " ");
const press = async (node) => { node.click(); await settle(); await settle(); };

(async () => {
  console.log("The tab row");
  {
    const { root } = await open({ path: `${PREFIX}/daily-brief` });
    const row = tabs(root);
    check("What's New follows Recommendations after an update", row.indexOf("What's New 0.30.19") === row.findIndex((t) => t.startsWith("Recommendations")) + 1, row);
    check("it carries the running version as a badge", root.querySelector(".wnbadge") && root.querySelector(".wnbadge").textContent === "0.30.19");
  }
  {
    const { root } = await open({ path: `${PREFIX}/daily-brief`, shown: false });
    check("hidden or turned off, it leaves the row", !tabs(root).some((t) => t.startsWith("What's New")), tabs(root));
  }
  {
    const { root } = await open({ shown: false });
    check("its address still opens it, and its tab shows while open", tabs(root).some((t) => t.startsWith("What's New")), tabs(root));
  }
  {
    const { root } = await open({ path: `${PREFIX}/daily-brief`, simple: true });
    check("it shows in Simple too", tabs(root).some((t) => t.startsWith("What's New")), tabs(root));
  }

  console.log("The page after an update");
  {
    const { root, calls } = await open();
    const all = text(root);
    check("the page is read with the seen flag", calls.some((c) => c.type === "device_sentinel/whats_new" && c.seen === true));
    check("the heading names the running version", all.includes("What's New in Device Sentinel 0.30.19"), all.slice(0, 200));
    check("it says since which version", all.includes("Everything since 0.30.16, the version this house ran before the update."));
    check("the hide tick is at the top", all.includes("Hide this page until the next update"));
    check("the note under it says permanently, in Settings", all.includes("You can turn What's New off permanently in Settings, Advanced."));
    const titles = [...root.querySelectorAll(".wntitle")].map((h) => h.childNodes[0].textContent);
    check("the boxes in order", JSON.stringify(titles) === JSON.stringify(["Breaking Changes", "What's New", "What I'm Looking For Right Now", "Talk to the Developer"]), titles);
    const lines = [...root.querySelectorAll(".wncard")[1].querySelectorAll("li")].map((li) => li.textContent);
    check("one line per release, each with its version", lines.length === 3 && lines[0].endsWith("(0.30.17)") && lines[2].endsWith("(0.30.19)"), lines);
    check("bold leads are bold, not stars", root.querySelectorAll(".wncard")[1].querySelectorAll("strong").length === 3 && !lines[0].includes("**"));
    check("a breaking change shows its code and version", root.querySelector(".wncard code") && root.querySelector(".wncard code").textContent === "hub_down" && all.includes("(0.30.18)"));
    check("the release notes link", [...root.querySelectorAll("a")].some((a) => a.href === `${REPO}/releases`));
    check("CONTRIBUTING.md is linked", [...root.querySelectorAll("a")].some((a) => a.href === `${REPO}/blob/main/CONTRIBUTING.md`));
    check("no discussion link until one is set", !all.includes("the pinned discussion"));
    check("each box scrolls on its own", root.querySelectorAll(".wnbody").length === 4);
  }
  {
    const { root } = await open({ view: { ...VIEW, breaking: [] } });
    check("no breaking change says so and what is kept", text(root).includes("None in this update. Your settings, mutes and learned rhythms are kept."));
  }
  {
    const { root } = await open({ view: { ...VIEW, discussion: `${REPO}/discussions/99` } });
    check("the pinned discussion is linked once set", [...root.querySelectorAll("a")].some((a) => a.href === `${REPO}/discussions/99`));
  }

  console.log("A new install");
  {
    const { root } = await open({ view: { ...VIEW, since: null, releases: [],
      welcome: "What you will see here.\n\nYour job is [excluding and muting](https://github.com/x/wiki/Exclusions) <b>them</b>." } });
    const titles = [...root.querySelectorAll(".wntitle")].map((h) => h.childNodes[0].textContent);
    check("a welcome takes the place of Breaking Changes and What's New", titles[0] === "Welcome" && !titles.includes("What's New") && !titles.includes("Breaking Changes"), titles);
    check("no since line", !text(root).includes("Everything since"));
    const card = root.querySelector(".wncard");
    check("each paragraph of the welcome is its own", card.querySelectorAll("p").length === 2);
    const link = card.querySelector("a");
    check("a wiki link in the welcome is a link, opening a new tab", link && link.textContent === "excluding and muting"
      && link.href === "https://github.com/x/wiki/Exclusions" && link.target === "_blank");
    check("markup in the shipped text stays text", !card.querySelector("b") && card.textContent.includes("<b>them</b>"));
  }

  console.log("The hide tick");
  {
    const { root, calls } = await open();
    const tick = root.querySelector("#wn-hide");
    tick.checked = true;
    tick.dispatchEvent(new tick.ownerDocument.defaultView.Event("change"));
    await settle();
    check("ticking it stores the hide for the house", calls.some((c) => c.type === "device_sentinel/whats_new_hide" && c.hidden === true));
    check("the open tab stays on the row", tabs(root).some((t) => t.startsWith("What's New")));
  }

  console.log("Talk to the Developer");
  {
    const { root, opened, fetched } = await open();
    const radios = [...root.querySelectorAll('input[name="wn-kind"]')];
    check("four choices", radios.length === 4, radios.map((r) => r.value));
    const box = root.querySelector("#wn-what");
    box.value = "Frozen at 3 am & again";
    box.dispatchEvent(new box.ownerDocument.defaultView.Event("input"));
    check("Needs a GitHub account", text(root).includes("Needs a GitHub account."));
    const button = [...root.querySelectorAll("button")].find((b) => b.textContent === "Download diagnostics and open GitHub");
    await press(button);
    const url = new URL(opened[0]);
    check("a problem opens the bug form", url.pathname === "/TheThinkingHome/device_sentinel/issues/new" && url.searchParams.get("template") === "bug_report.yml", opened[0]);
    check("its box and versions are filled in", url.searchParams.get("what-happened") === "Frozen at 3 am & again"
      && url.searchParams.get("versions") === "Device Sentinel 0.30.19, Home Assistant 2026.10.3", [...url.searchParams]);
    check("the diagnostics are downloaded signed in", fetched[0] === "/api/diagnostics/config_entry/entry1", fetched);
    check("the next steps name the file to check", /device_sentinel_diagnostics_\d{4}-\d\d-\d\d\.json/.test(text(root)) && text(root).includes("it names your devices"));
  }
  {
    const { root, opened, fetched } = await open();
    await press(root.querySelector('input[name="wn-kind"][value="feature"]'));
    root.querySelector('input[name="wn-kind"][value="feature"]').dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle(); await settle();
    const problem = root.querySelector("#wn-problem");
    check("a feature shows its two boxes", problem && root.querySelector("#wn-proposal"));
    problem.value = "x"; problem.dispatchEvent(new root.ownerDocument.defaultView.Event("input"));
    await press([...root.querySelectorAll("button")].find((b) => b.textContent === "Open GitHub"));
    const url = new URL(opened[0]);
    check("a feature opens its form, filled in", url.searchParams.get("template") === "feature_request.yml" && url.searchParams.get("problem") === "x", opened[0]);
    check("a feature downloads nothing", fetched.length === 0);
  }
  {
    const { root, opened } = await open();
    const radio = root.querySelector('input[name="wn-kind"][value="question"]');
    radio.dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle(); await settle();
    await press([...root.querySelectorAll("button")].find((b) => b.textContent === "Open GitHub Discussions"));
    const url = new URL(opened[0]);
    check("a question opens Discussions Q&A", url.pathname.endsWith("/discussions/new") && url.searchParams.get("category") === "q-a", opened[0]);
  }
  {
    const { root, opened, calls } = await open();
    const radio = root.querySelector('input[name="wn-kind"][value="contribute"]');
    radio.dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle(); await settle();
    const all = text(root);
    check("Contribute shows the house's study switches", all.includes("Tado") && all.includes("Problem Sensors and Polling"));
    check("and Share Names beside them", all.includes("Share Names in Diagnostics"));
    const ticks = [...root.querySelectorAll(".wnswitches input")];
    check("each switch shows its setting", ticks.length === 3 && !ticks[0].checked && ticks[1].checked && ticks[2].checked, ticks.map((t) => t.checked));
    ticks[0].checked = true;
    ticks[0].dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle();
    check("ticking one changes the setting at once", calls.some((c) => c.type === "device_sentinel/whats_new_switch" && c.study === "Tado" && c.on === true));
    ticks[2].checked = false;
    ticks[2].dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle();
    check("Share Names too", calls.some((c) => c.type === "device_sentinel/whats_new_switch" && c.share_names === false));
    const hw = root.querySelector("#wn-hardware");
    hw.value = "Tado"; hw.dispatchEvent(new root.ownerDocument.defaultView.Event("input"));
    await press([...root.querySelectorAll("button")].find((b) => b.textContent === "Download diagnostics and open GitHub"));
    const url = new URL(opened[0]);
    check("Contribute opens its form with title and kind", url.searchParams.get("template") === "contribution.yml"
      && url.searchParams.get("title") === "Extended Diagnostics: Tado" && url.searchParams.get("kind") === "An integration", opened[0]);
  }
  {
    const { root, opened } = await open();
    const box = root.querySelector("#wn-what");
    box.value = "x".repeat(9000);
    box.dispatchEvent(new box.ownerDocument.defaultView.Event("input"));
    await press([...root.querySelectorAll("button")].find((b) => b.textContent === "Download diagnostics and open GitHub"));
    check("a long message is shortened to fit the address", opened[0].length <= 8000, opened[0].length);
    check("and the person is told", text(root).includes("too long for the address and was shortened"));
  }

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
