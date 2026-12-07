// File: tools/panel_checks/check_recommendation_steps.js, Version: 0.31.1 (2026-12-07)
// Panel checks: a new install's recommendations in steps (rule REC-16).
// One card at the top of the Recommendations tab lists the five steps:
// the current one with its words and its tick, one done, and one waiting
// for its day. A card or line held for a later step is not drawn and
// not counted. Ticking a step skips it, "Show all recommendations" opens
// them all and can be taken back, the steps read the same in Simple and
// Advanced, and a house without steps sees the tab as before.
// Run with: LC_ALL=en_US.UTF-8 node check_recommendation_steps.js [path/to/panel.js]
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

const STEP = (number, title, day, over) => ({ number, title, words: `Words for step ${number}.`, day, open: false,
  left: 0, empty: false, skipped: false, finished: false, current: false, ...over });
const STEPS = (over = {}) => ({ day: 2, last_day: 14, all: false, shown: true, reached: 1, steps: [
  STEP(1, "Turn On the Sensors Home Assistant Switched Off", 1, { open: true, left: 1, current: true }),
  STEP(2, "Watch Your Wi-Fi", 1, { empty: true, finished: true }),
  STEP(3, "Exclude Integrations That Aren't Hardware", 3),
  STEP(4, "Set Each Device's Battery or Power Source", 7),
  STEP(5, "Everything Else", 14),
], ...over });
const ROW = (id) => ({ device_id: id, name: `Device ${id}`, acknowledged: false });
const CARD = (kind, title, held, simple = true) => ({ kind, title, body: `${title} body.`, devices: [ROW(`${kind}1`)],
  card_acknowledged: false, active: 1, simple, rank: 1, step: null, held });
const RECS = (steps, extra = {}) => ({
  steps,
  lines: [{ key: "no_target", text: "No target: set one.", simple: true, rank: 0, acknowledged: false, step: null, held: false }],
  closing: "None of these is required.",
  devices: [CARD("battery_off", "Battery Sensor Switched Off", false), CARD("power", "Power Not Set", true),
    CARD("type", "Type Not Set", true, false)],
  networks: [], network_rank: 5, power: { choices: [], battery_choices: [] }, types: { choices: [], other: "Other" },
  ...extra,
});

async function open(recs, { mode = "advanced", admin = true } = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}/recommendations`, virtualConsole,
  });
  const { window } = dom;
  window.customElements.define("ha-menu-button", class extends window.HTMLElement {});
  window.eval(fs.readFileSync(PANEL, "utf8"));
  const panel = window.document.createElement("device-sentinel-panel");
  window.document.body.append(panel);
  panel.route = { prefix: PREFIX, path: "/recommendations" };
  const calls = [];
  let current = recs;
  panel.hass = {
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "recommendations") return JSON.parse(JSON.stringify(current));
      if (kind === "status") return { ...JSON.parse(JSON.stringify(payloads.status)), dashboard: mode };
      if (kind === "recommendation_ack" || kind === "recommendation_steps") return {};
      return JSON.parse(JSON.stringify(payloads[kind] || {}));
    },
    connection: { subscribeMessage: async () => () => {} },
    user: { is_admin: admin },
    states: {},
  };
  await settle();
  return { window, panel, root: panel.shadowRoot, calls, swap: (next) => { current = next; } };
}

const pane = (root) => root.querySelector(".pane");
const titles = (root) => [...pane(root).querySelectorAll("article.rec h3")].map((h) => h.textContent.replace(/ \(\d+\)$/, ""));
const stepsCard = (root) => pane(root).querySelector('article.rec.steps');
const buttonIn = (node, text) => node && [...node.querySelectorAll("button")].find((b) => b.textContent === text);

(async () => {
  console.log("\nThe steps card");
  let { root, calls } = await open(RECS(STEPS()));
  const card = stepsCard(root);
  check("the steps card is the first card on the tab", card && pane(root).querySelector("article.rec") === card);
  check("its heading names the step and the day, not fourteen steps", titles(root)[0] === "Step 1 of 5 (Day 2)", titles(root)[0]);
  check("it opens with what the steps are for", card.querySelector("p").textContent.startsWith("Device Sentinel automatically detects as much as it can"),
    card.querySelector("p").textContent);
  const items = card ? [...card.querySelectorAll("li.step")] : [];
  if (items.length !== 5) {
    check("the steps card lists five steps", false, items.length);
    console.log(`\n${passed} passed, ${failed} failed`);
    process.exit(1);
  }
  check("it lists the five steps, numbered of five", items.length === 5
    && items[0].querySelector(".stephead").textContent === "Step 1 of 5: Turn On the Sensors Home Assistant Switched Off",
    items.map((i) => i.textContent));
  check("the current step is marked and shows its words and what is left", items[0].classList.contains("current")
    && items[0].textContent.includes("Words for step 1.") && items[0].textContent.includes("1 recommendation below."), items[0].textContent);
  check("a step after the current one waits, even on its day", items[1].textContent.includes("once the steps before it are done"),
    items[1].textContent);
  check("a step waiting says the day it may open", items[2].textContent.includes("Opens on day 3 or later, once the steps before it are done."),
    items[2].textContent);
  check("the last step opens on its day", items[4].textContent.includes("Opens on day 14."), items[4].textContent);

  console.log("\nCards held for a later step");
  check("a held card is not drawn; the others are", !titles(root).includes("Power Not Set") && !titles(root).includes("Type Not Set")
    && titles(root).includes("Battery Sensor Switched Off"), titles(root));
  check("a held card is not counted", pane(root).querySelector("p").textContent.startsWith("2 recommendations"),
    pane(root).querySelector("p").textContent);
  const active = [...root.querySelectorAll("button")].find((b) => b.textContent.startsWith("Active Recommendations"));
  check("the Active Recommendations button counts the same", active && active.textContent === "Active Recommendations (2)",
    active && active.textContent);

  console.log("\nSkipping a step");
  const tick = items[0].querySelector('input[type="checkbox"]');
  check("the current step has its tick", Boolean(tick) && !tick.checked);
  tick.checked = true;
  tick.dispatchEvent(new (tick.ownerDocument.defaultView.Event)("change"));
  await settle();
  const ack = calls.find((c) => c.type === "device_sentinel/recommendation_ack");
  check("ticking it sends the step", ack && ack.step === 1 && ack.on === true, ack);
  ({ root } = await open(RECS(STEPS({ steps: STEPS().steps.map((s) => (s.number === 1
    ? { ...s, skipped: true, finished: true, current: false, left: 0 } : s)) }))));
  const skipped = stepsCard(root).querySelector("li.step");
  const box = skipped.querySelector('input[type="checkbox"]');
  check("a skipped step keeps its tick, ticked, so it can be taken back", box && box.checked, skipped.textContent);
  ({ root } = await open(RECS(STEPS({ steps: STEPS().steps.map((s) => (s.number === 1
    ? { ...s, finished: true, current: false, left: 0 } : s.number === 2 ? { ...s, open: true } : s)) }))));
  const done = [...stepsCard(root).querySelectorAll("li.step")];
  check("a finished step says Done, with no tick", done[0].textContent.includes("Done.") && !done[0].querySelector("input"),
    done[0].textContent);
  check("an open step with nothing in it reads as nothing to do", done[1].textContent.includes("Nothing to do in this step."),
    done[1].textContent);

  console.log("\nShow all recommendations");
  ({ root, calls } = await open(RECS(STEPS())));
  const all = buttonIn(stepsCard(root), "Show all recommendations");
  check("the steps card offers Show all recommendations", Boolean(all));
  all.click();
  await settle();
  const sent = calls.find((c) => c.type === "device_sentinel/recommendation_steps");
  check("pressing it opens every step for the house", sent && sent.all === true, sent);
  ({ root, calls } = await open(RECS(STEPS({ all: true, shown: false }))));
  check("with everything shown there is no steps card", !stepsCard(root));
  const back = buttonIn(pane(root), "Show them in steps");
  check("a line offers the steps back", Boolean(back) && pane(root).textContent.includes("Showing all recommendations."));
  back.click();
  await settle();
  const undo = calls.find((c) => c.type === "device_sentinel/recommendation_steps");
  check("pressing it goes back to the steps", undo && undo.all === false, undo);
  ({ root } = await open(RECS(STEPS({ all: true, shown: false, day: 15 }))));
  check("after the last day the line is gone", !buttonIn(pane(root), "Show them in steps"));
  ({ root } = await open(RECS(STEPS()), { admin: false }));
  check("a person who is not an admin is not offered Show all", !buttonIn(stepsCard(root), "Show all recommendations"));

  ({ root } = await open(RECS(STEPS({ day: 2, steps: STEPS().steps.map((s) => (s.number <= 2
    ? { ...s, open: true, finished: true, current: false, left: 0 } : s)) }))));
  check("with the open steps done, the heading names the step that waits", titles(root)[0] === "Step 3 of 5 (Day 2)", titles(root)[0]);

  console.log("\nThe last step, Simple and Advanced");
  const last = STEPS({ day: 14, steps: STEPS().steps.map((s) => ({ ...s, open: true, finished: s.number < 5,
    current: s.number === 5, left: s.number === 5 ? 1 : 0 })) });
  ({ root } = await open(RECS(last), { mode: "simple" }));
  const simpleWords = stepsCard(root).querySelectorAll("li.step")[4].textContent;
  ({ root } = await open(RECS(last)));
  check("the last step reads the same in Simple and Advanced",
    simpleWords === stepsCard(root).querySelectorAll("li.step")[4].textContent, simpleWords);
  check("its heading names it on day 14", titles(root)[0] === "Step 5 of 5 (Day 14)", titles(root)[0]);

  console.log("\nNothing yet but the steps");
  ({ root } = await open(RECS(STEPS(), { lines: [], devices: [CARD("power", "Power Not Set", true)] })));
  check("the steps card shows above Nothing to recommend right now", Boolean(stepsCard(root))
    && pane(root).textContent.includes("Nothing to recommend right now."), pane(root).textContent);

  console.log("\nA house without steps");
  ({ root } = await open(RECS(null, { devices: [CARD("battery_off", "Battery Sensor Switched Off", false),
    CARD("power", "Power Not Set", false)] })));
  check("no steps card", !stepsCard(root) && !pane(root).textContent.includes("Showing all"));
  check("every card is drawn", titles(root).includes("Power Not Set") && titles(root).includes("Battery Sensor Switched Off"),
    titles(root));
  ({ root } = await open(RECS(undefined)));
  check("an older server's tab, with no steps at all, draws as before", titles(root).includes("Battery Sensor Switched Off"),
    titles(root));

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
