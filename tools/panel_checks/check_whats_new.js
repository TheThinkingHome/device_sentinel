// File: tools/panel_checks/check_whats_new.js, Version: 0.32.0 (2026-12-18)
// Panel checks: the What's New tab (rule DASH-21). Its place on the tab
// row after an update, the hide tick and its note, the boxes, the
// welcome on a new install, the four ways to talk to the developers, the
// filled-in GitHub addresses, the folded study switches, the download,
// and the footer's link that reaches the page hidden or not.
// Run with: LC_ALL=en_US.UTF-8 node check_whats_new.js [path/to/panel.js]
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");
const yamlText = (name) => fs.readFileSync(require("path").join(__dirname, "..", "..", ".github", "ISSUE_TEMPLATE", name), "utf8");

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
  help_title: "From the Developers",
  help_intro: "Help make Device Sentinel better.",
  looking_for: ["**Lutron.** Houses with a Caséta hub.", "**Join in.** [The thread](https://github.com/TheThinkingHome/device_sentinel/discussions/55)."],
  discussion: null,
  extended: true,
  study: [{ label: "Tado", on: false }, { label: "Lutron", on: true }],
  share_names: true, entry_id: "entry1", ha_version: "2026.10.3", repository: REPO,
  files: { "device_telemetry.md": 44000, "classification.md": 20000 },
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
      if (kind === "whats_new_file") return { name: message.name, text: `# ${message.name}` };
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
    check("the heading says since which version, on the same line", root.querySelector(".wnh2 .wnsince") && root.querySelector(".wnh2 .wnsince").textContent === "since 0.30.16");
    check("the hide tick is on the heading's line", root.querySelector(".wnhead #wn-hide") && all.includes("Hide until the next update"));
    check("no note at the foot of the page", !root.querySelector(".wnnote") && !all.includes("Hidden pages come back"));
    check("the tick's ⓘ says permanently, in Settings, the page's name in quotes", root.querySelector(".wninfo")
      && root.querySelector(".wninfo").title === "Hidden pages come back after the next update. You can turn \"What's New\" off permanently in Settings, Advanced.");
    const titles = [...root.querySelectorAll(".wntitle")].map((h) => h.childNodes[0].textContent);
    check("the boxes in order", JSON.stringify(titles) === JSON.stringify(["What's New", "From the Developers", "Talk to the Developers"]), titles);
    const cols = [...root.querySelectorAll(".wncol")].map((c) => [...c.children].map((n) => n.className));
    check("What's New and the help box on the left, Talk to the Developers on the right", cols.length === 2
      && cols[0][0].includes("wnnew") && cols[0][1].includes("wnlook") && cols[1][0].includes("wntalk"), cols);
    const lines = [...root.querySelectorAll(".wnnew .wnbody > .wnlist > li")].map((li) => li.textContent);
    check("one line per release, each with its version", lines.length === 3 && lines[0].endsWith("(0.30.17)") && lines[2].endsWith("(0.30.19)"), lines);
    check("bold leads are bold, not stars", root.querySelectorAll(".wnnew .wnbody > .wnlist strong").length === 3 && !lines[0].includes("**"));
    const breakin = root.querySelector(".wnnew .wnbreakin");
    check("the breaking changes sit inside the What's New box, first", breakin && breakin.parentNode.firstElementChild === breakin
      && breakin.querySelector("h4").textContent === "Breaking Changes");
    check("a breaking change shows its code and version", breakin.querySelector("code") && breakin.querySelector("code").textContent === "hub_down" && breakin.textContent.includes("(0.30.18)"));
    check("the box's title counts them", root.querySelector(".wnnew .wntitle .wnchip.wnbad").textContent === "1 breaking change");
    check("the release notes link", [...root.querySelectorAll("a")].some((a) => a.href === `${REPO}/releases`));
    const how = root.querySelector(".wnlook .wnhow");
    check("How to help links CONTRIBUTING.md until a discussion is set", how && how.href === `${REPO}/blob/main/CONTRIBUTING.md`);
    check("each box scrolls on its own", root.querySelectorAll(".wnbody").length === 3);
    const intro = root.querySelector(".wnlook .wnbody > p.wnpara");
    check("the help card opens with its sentence", intro && intro.textContent === "Help make Device Sentinel better.", intro && intro.textContent);
    const items = [...root.querySelectorAll(".wnlook .wnbody > ol.wnlist > li")];
    check("the help card's items are numbered, bold leads bold", items.length === 2 && items[0].querySelector("strong").textContent === "Lutron.");
    const thread = items[1] && items[1].querySelector("a");
    check("an item's link opens in a new tab", thread && thread.href === `${REPO}/discussions/55` && thread.target === "_blank");
  }
  {
    const { root } = await open({ view: { ...VIEW, help_title: null, help_intro: null } });
    const title = root.querySelector(".wnlook .wntitle").childNodes[0].textContent;
    check("a file without a help title keeps the old title and no sentence", title === "Where You Can Help Right Now"
      && !root.querySelector(".wnlook .wnbody > p.wnpara"), title);
  }
  {
    const { root } = await open({ view: { ...VIEW, breaking: [] } });
    check("no breaking change says so in the box's title", root.querySelector(".wnnew .wntitle .wnchip").textContent === "✓ No breaking changes"
      && !root.querySelector(".wnbreakin"));
  }
  {
    const { root } = await open({ view: { ...VIEW, version: "0.30.21", since: "0.29.8", latest: true,
      releases: [{ version: "0.30.21", line: "**One** thing." }, { version: "0.30.21", line: "**Two** things." }],
      breaking: [{ version: "0.30.21", text: "**Names** changed." }] } });
    const lines = [...root.querySelectorAll(".wnnew .wnbody > .wnlist > li")].map((li) => li.textContent);
    check("a Latest's summary lines carry no version", JSON.stringify(lines) === JSON.stringify(["One thing.", "Two things."]), lines);
    const breakin = root.querySelector(".wnnew .wnbreakin");
    check("a Latest's breaking change carries no version", breakin && !breakin.textContent.includes("(0.30.21)"), breakin && breakin.textContent);
    check("a Latest's breaking changes are folded at the top, counted", breakin && breakin.tagName === "DETAILS" && !breakin.open
      && breakin.parentNode.firstElementChild === breakin && breakin.querySelector("summary").textContent === "Breaking Changes (1)");
  }
  {
    const { root } = await open({ view: { ...VIEW, discussion: `${REPO}/discussions/99` } });
    check("How to help links the pinned discussion once set", root.querySelector(".wnlook .wnhow").href === `${REPO}/discussions/99`);
  }

  console.log("A new install");
  {
    const { root } = await open({ view: { ...VIEW, since: null, releases: [],
      welcome: "What you will see here.\n\nYour job is [excluding and muting](https://github.com/x/wiki/Exclusions) <b>them</b>." } });
    const titles = [...root.querySelectorAll(".wntitle")].map((h) => h.childNodes[0].textContent);
    check("a welcome takes the place of What's New", titles[0] === "Welcome" && !titles.includes("What's New"), titles);
    check("no since", !root.querySelector(".wnsince"));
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

  console.log("Talk to the Developers");
  const typeInto = (root, id, value) => {
    const box = root.querySelector(`#wn-${id}`);
    box.value = value;
    box.dispatchEvent(new box.ownerDocument.defaultView.Event("input"));
  };
  const choose = async (root, key) => {
    const radio = root.querySelector(`input[name="wn-kind"][value="${key}"]`);
    radio.dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle(); await settle();
  };
  const button = (root, words) => [...root.querySelectorAll("button")].find((b) => b.textContent === words);
  const fieldsOf = (root) => [...root.querySelectorAll(".wntalk [data-field]")].map((n) => n.getAttribute("data-field"));
  // Each form's field ids, in its own order, read from the template.
  // A dropdown is asked only on GitHub: an address cannot fill it.
  const idsOf = (name) => [...yamlText(name).matchAll(/^\s+- type:\s*(\w+)\s*\n\s+id:\s*([\w-]+)\s*$/gm)]
    .filter((m) => m[1] !== "dropdown").map((m) => m[2]);
  {
    const { root, opened, fetched } = await open();
    const radios = [...root.querySelectorAll('input[name="wn-kind"]')];
    check("four choices", radios.length === 4, radios.map((r) => r.value));
    check("a problem shows a box or line for each field of the bug form, in its order",
      JSON.stringify(fieldsOf(root)) === JSON.stringify(["title", ...idsOf("bug_report.yml")]), fieldsOf(root));
    check("the versions are shown before they are sent", text(root).includes("Device Sentinel 0.30.19, Home Assistant 2026.10.3"));
    check("the attachments are listed before the press, with the diagnostics required",
      text(root).includes("Attachments") && /device_sentinel_diagnostics_\d{4}-\d\d-\d\d\.json/.test(text(root))
      && root.querySelector('[data-field="diagnostics"] .wnmust').textContent === "required");
    check("the bug form's own files each have their own download", [...root.querySelectorAll(".wnget")].map((b) => b.textContent.split(" ")[0]).join() === "device_telemetry.md,classification.md");
    await press(button(root, "Download diagnostics and open GitHub"));
    check("nothing opens without a title and what happened", opened.length === 0 && root.querySelector("#wn-title").classList.contains("wnmissing")
      && root.querySelector("#wn-what-happened").classList.contains("wnmissing"));
    typeInto(root, "title", "Hall light frozen");
    typeInto(root, "what-happened", "Frozen at 3 am & again");
    await press(button(root, "Download diagnostics and open GitHub"));
    const url = new URL(opened[0]);
    check("a problem opens the bug form", url.pathname === "/TheThinkingHome/device_sentinel/issues/new" && url.searchParams.get("template") === "bug_report.yml", opened[0]);
    check("its title, box and versions are filled in", url.searchParams.get("title") === "Hall light frozen"
      && url.searchParams.get("what-happened") === "Frozen at 3 am & again"
      && url.searchParams.get("versions") === "Device Sentinel 0.30.19, Home Assistant 2026.10.3", [...url.searchParams]);
    check("the diagnostics are downloaded signed in", fetched[0] === "/api/diagnostics/config_entry/entry1", fetched);
    check("the next steps name the file to check", /device_sentinel_diagnostics_\d{4}-\d\d-\d\d\.json/.test(text(root)) && text(root).includes("it names your devices"));
  }
  {
    const { root, calls } = await open();
    await press(root.querySelector(".wnget"));
    check("a file is fetched from Device Sentinel's own folder on its own press", calls.some((c) => c.type === "device_sentinel/whats_new_file" && c.name === "device_telemetry.md"));
  }
  {
    const { root, opened, fetched } = await open();
    await choose(root, "feature");
    check("a feature shows a box for each field of the feature form",
      JSON.stringify(fieldsOf(root)) === JSON.stringify(["title", ...idsOf("feature_request.yml")]), fieldsOf(root));
    typeInto(root, "title", "Weekly brief");
    typeInto(root, "problem", "x");
    typeInto(root, "proposal", "y");
    await press(button(root, "Open GitHub"));
    const url = new URL(opened[0]);
    check("a feature opens its form, filled in with its title", url.searchParams.get("template") === "feature_request.yml"
      && url.searchParams.get("title") === "Weekly brief" && url.searchParams.get("problem") === "x" && url.searchParams.get("proposal") === "y", opened[0]);
    check("a feature downloads nothing and lists no attachments", fetched.length === 0 && !text(root).includes("Attachments"));
  }
  {
    const { root, opened } = await open();
    await choose(root, "question");
    typeInto(root, "title", "Why frozen?");
    await press(button(root, "Open GitHub Discussions"));
    const url = new URL(opened[0]);
    check("a question opens Discussions Q&A with its title", url.pathname.endsWith("/discussions/new") && url.searchParams.get("category") === "q-a"
      && url.searchParams.get("title") === "Why frozen?", opened[0]);
  }
  {
    const { root, opened, calls } = await open();
    await choose(root, "contribute");
    check("Contribute shows a box or line for each field of the contribution form, in its order",
      JSON.stringify(fieldsOf(root)) === JSON.stringify(idsOf("contribution.yml")), fieldsOf(root));
    const all = text(root);
    check("\"What it is\" is left to GitHub", !all.includes("What it is") && !root.querySelector(".wntalk select"));
    const fold = root.querySelector(".wnstudy");
    check("the study switches fold to one line saying what is on", fold && !fold.open
      && fold.querySelector("summary").textContent === "Extended Diagnostics:On, with Lutron. Names shared.Change ▸", fold && fold.querySelector("summary").textContent);
    check("Contribute shows Enable Extended Diagnostics first, then the house's hardware",
      all.includes("Enable Extended Diagnostics") && all.includes("Tado") && all.includes("Lutron") && !all.includes("Problem Sensors and Polling"));
    check("and Share Names beside them", all.includes("Share Names in Diagnostics"));
    check("each text box starts at two lines", [...root.querySelectorAll(".wntalk textarea")].every((t) => t.getAttribute("rows") === "2"));
    check("a probe log not written yet says so", all.includes("Probe log: none written yet"));
    const ticks = [...root.querySelectorAll(".wnswitches input")];
    check("each switch shows its setting", ticks.length === 4 && ticks[0].checked && !ticks[1].checked && ticks[2].checked && ticks[3].checked, ticks.map((t) => t.checked));
    check("with the switch on, the hardware can be ticked", !ticks[1].disabled && !ticks[2].disabled);
    ticks[1].checked = true;
    ticks[1].dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle();
    check("ticking one changes the setting at once", calls.some((c) => c.type === "device_sentinel/whats_new_switch" && c.study === "Tado" && c.on === true));
    check("and the folded line says so", fold.querySelector("summary").textContent.includes("On, with Tado, Lutron."), fold.querySelector("summary").textContent);
    ticks[0].checked = false;
    ticks[0].dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle();
    check("turning Extended Diagnostics off changes the setting at once", calls.some((c) => c.type === "device_sentinel/whats_new_switch" && c.extended === false));
    check("and greys and unticks every hardware box", ticks[1].disabled && ticks[2].disabled && !ticks[1].checked && !ticks[2].checked);
    check("and Share Names stays its own switch", !ticks[3].disabled && ticks[3].checked);
    check("and the folded line says Off", fold.querySelector("summary").textContent.startsWith("Extended Diagnostics:Off. Names shared."), fold.querySelector("summary").textContent);
    ticks[0].checked = true;
    ticks[0].dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle();
    check("turning it back on lets the boxes be ticked again, all unticked", !ticks[1].disabled && !ticks[1].checked && !ticks[2].checked);
    ticks[3].checked = false;
    ticks[3].dispatchEvent(new root.ownerDocument.defaultView.Event("change"));
    await settle();
    check("Share Names too", calls.some((c) => c.type === "device_sentinel/whats_new_switch" && c.share_names === false));
    typeInto(root, "hardware", "Tado");
    typeInto(root, "what-tested", "Bridge off 14:05");
    await press(button(root, "Download diagnostics and open GitHub"));
    const url = new URL(opened[0]);
    check("Contribute opens its form with its title, and no kind", url.searchParams.get("template") === "contribution.yml"
      && url.searchParams.get("title") === "Extended Diagnostics: Tado" && !url.searchParams.has("kind"), opened[0]);
  }
  {
    const { root, opened } = await open({ view: { ...VIEW, files: { "stack_probe.md": 2048, "stack_probe.md.1": 900000 } } });
    await choose(root, "contribute");
    check("each probe log copy written has its own download", [...root.querySelectorAll(".wnget")].map((b) => b.textContent).join() === "stack_probe.md (2 KB),stack_probe.md.1 (879 KB)");
    void opened;
  }
  {
    const { root, opened } = await open();
    typeInto(root, "title", "t");
    typeInto(root, "what-happened", "x".repeat(9000));
    await press(button(root, "Download diagnostics and open GitHub"));
    check("a long message is shortened to fit the address", opened[0].length <= 8000, opened[0].length);
    check("and the person is told", text(root).includes("too long for the address and was shortened"));
  }

  console.log("The look");
  {
    const { root } = await open();
    const cards = [...root.querySelectorAll(".wncard")];
    check("each section is its own box", cards.length === 3 && cards.every((c) => c.tagName === "SECTION"));
    check("What's New and Talk to the Developers fill their columns, the help box does not",
      cards[0].classList.contains("wnfill") && cards[2].classList.contains("wnfill") && !cards[1].classList.contains("wnfill"));
    check("each box has a hidden More at its foot, shown when its words run past it",
      [...root.querySelectorAll(".wnbody")].every((b) => b.lastElementChild && b.lastElementChild.classList.contains("wnmore") && b.lastElementChild.hidden));
    // "More" is the only sign of more below: the boxes scroll with no
    // scroll bar shown (rule DASH-21).
    const css = [...root.querySelectorAll("style")].map((st) => st.textContent).join("\n");
    check("the boxes show no scroll bar, More is the sign",
      /\.wnbody \{[^}]*scrollbar-width: none/.test(css) && /\.wnbody::-webkit-scrollbar \{ display: none; \}/.test(css)
      && !/\.wnbody::-webkit-scrollbar-thumb/.test(css));
  }

  console.log("The footer's link");
  {
    const { root, window } = await open({ path: `${PREFIX}/daily-brief`, shown: false });
    const link = root.querySelector(".release .wntalklink");
    check("the footer has Talk to the Developers as its own button, after the release", link && link.textContent === "Talk to the Developers"
      && root.querySelector(".release .releaseword").textContent === "Device Sentinel 0.30.19"
      && root.querySelector(".release").lastElementChild === link, root.querySelector(".release") && root.querySelector(".release").textContent);
    await press(link); await settle();
    check("it opens What's New, hidden or not", window.location.pathname === `${PREFIX}/whats-new` && root.querySelector("#wn-talk"), window.location.pathname);
  }
  {
    const { root } = await open({ path: `${PREFIX}/daily-brief`, simple: true });
    check("in Simple too", root.querySelector(".release .wntalklink"));
  }

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
