// File: tools/panel_checks/check_device_actions.js, Version: 0.31.1 (2026-12-07)
// Panel checks: the device page's actions. Rename with its
// duplicate-name warning, the area and label pickers with a search box
// over a long list, the Heartbeat chip,
// the mute toggles and their confirmation, a refused write shown under
// its row, Open in Home Assistant, and no helper text. The Excluded row
// excludes one device from its page and shows only its button until
// pressed (rule MUTE-03), and the Muted row draws each mute that is on
// filled with a check mark (rule MUTE-09).
// Run with: LC_ALL=en_US.UTF-8 node check_device_actions.js [path/to/panel.js]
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
const DEVICE = payloads._ids ? payloads._ids.alpha : "alpha";

const ACTIONS = {
  area_id: "bedroom", name_by_user: "Button Randy Night Table", integration_name: "0x00158d0001",
  labels: [{ id: "quiet", name: "Quiet", meaning: "mutes battery and signal" }, { id: "bedside", name: "Bedside", meaning: "" }],
  last_seen_off: true,
  mutes: {
    everything: { on: false, source: null, here: false },
    freeze: { on: false, source: null, here: false },
    battery: { on: true, source: "label: Quiet", here: false, labels: ["quiet"] },
    signal: { on: true, source: "label: Quiet", here: false, labels: ["quiet"] },
  },
};
const CHOICES = { areas: [{ id: "bedroom", name: "Master Bedroom" }, { id: "laundry", name: "Laundry" }],
  labels: [{ id: "garage", name: "Garage", meaning: "mutes freeze" }, { id: "quiet", name: "Quiet", meaning: "mutes battery and signal" }] };

async function open(answers, tweak = () => {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (err) => {
    if (!String(err.message).includes("Not implemented")) console.log("jsdom:", err.message);
  });
  const dom = new JSDOM("<!DOCTYPE html><html><body></body></html>", {
    runScripts: "outside-only", url: `http://ha.local${PREFIX}/device/${DEVICE}`, virtualConsole,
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
      if (kind === "device") {
        const page = JSON.parse(JSON.stringify(payloads.device));
        page.identity.device_id = DEVICE;
        page.identity.name = "Button Randy Night Table";
        page.identity.area = "Master Bedroom";
        page.identity.muted = "battery (label: Quiet); signal (label: Quiet)";
        page.identity.actions = JSON.parse(JSON.stringify(ACTIONS));
        page.status.rule = "14-Day Trimmed Maximum";
        page.status.window = 43200;
        tweak(page);
        return page;
      }
      if (kind === "device_choices") return CHOICES;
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

const rowCell = (root, label) => {
  const row = [...root.querySelectorAll("table.kv tr:not(.kvgroup)")].find((tr) => tr.firstChild && tr.firstChild.textContent === label);
  return row ? row.lastChild : null;
};
const buttonIn = (node, text) => node && [...node.querySelectorAll("button")].find((b) => b.textContent === text);
const click = async (node) => { node.click(); await settle(); };

const labelsOf = (root) => [...root.querySelectorAll("table.kv tr")].map((tr) =>
  tr.classList.contains("kvgroup") ? `[${tr.textContent}]` : tr.firstChild.textContent);
const buttons = (cell) => (cell ? [...cell.querySelectorAll("button")].map((b) => b.textContent) : []);
const excludedPage = (excluded) => (p) => {
  p.identity.watched = !(excluded.here || excluded.integration);
  if (!p.identity.watched) p.identity.set_aside = "excluded";
  p.identity.actions.excluded = excluded;
};

(async () => {
  console.log("\nThe device page with its actions");
  let { root, calls } = await open({});
  check("No helper text beside the wait rule's button", !/Until this device has 28 new days/.test(root.textContent));
  const link = [...root.querySelectorAll("a")].find((a) => a.textContent === "Open in Home Assistant");
  check("Open in Home Assistant links to the device's own page", link && link.getAttribute("href") === `/config/devices/device/${DEVICE}`,
    link ? link.getAttribute("href") : null);

  const labels = rowCell(root, "Labels");
  check("Labels: each shows what it means", labels && /Quietmutes battery and signal/.test(labels.textContent), labels ? labels.textContent : null);
  const remove = labels && labels.querySelector('button[aria-label="Remove the label Bedside from this device"]');
  await click(remove);
  const removal = calls.find((c) => c.type === "device_sentinel/device_label");
  check("Labels: the remove mark takes the label off the device", removal && removal.label_id === "bedside" && removal.add === false, removal);

  ({ root, calls } = await open({}));
  // The chip sits in the Last seen group.
  await click(buttonIn(rowCell(root, "Last seen sensor"), 'Turn on its "Last seen"'));
  // Each turn-on says where it was pressed (rule BRIEF-07).
  check("Last seen sensor: the chip switches on this device's Last Seen, from the device page", calls.some((c) => c.type === "device_sentinel/device_turn_on"
    && c.kind === "last_seen" && c.device_id === DEVICE && c.source === "device_page"), calls.filter((c) => c.type === "device_sentinel/device_turn_on"));

  // A Battery or Signal sensor switched off: the row says so
  // and Turn it on asks for this device's own sensor of that kind
  // (rules REC-05, DASH-09).
  for (const [label, kind] of [["Battery sensor", "battery"], ["Signal sensor", "signal"]]) {
    ({ root, calls } = await open({}, (page) => {
      page.readings = (page.readings || []).filter((r) => r.kind !== kind);
      page.identity.actions[`${kind}_off`] = true;
    }));
    const cell = rowCell(root, label);
    check(`${label}: switched off reads so`, !!cell && /switched off/.test(cell.textContent), cell && cell.textContent);
    await click(buttonIn(cell, "Turn it on"));
    check(`${label}: Turn it on switches on this device's ${kind} sensor`,
      calls.some((c) => c.type === "device_sentinel/device_turn_on" && c.kind === kind && c.device_id === DEVICE && c.source === "device_page"));
  }

  ({ root, calls } = await open({}));
  const muted = rowCell(root, "Muted");
  // A mute from a label lights no button: the buttons show only the
  // device's own mutes, so every lit one lifts its mute (rule MUTE-09).
  const battery = buttonIn(muted, "Mute battery");
  check("Muted: a mute from a label lights no button",
    battery && battery.getAttribute("aria-pressed") === "false" && !battery.classList.contains("on")
    && ![...muted.querySelectorAll("button")].some((b) => b.classList.contains("on")));
  // The row says nothing in words; each mute that is on is filled
  // with a check mark, and one that is off is plain (rule MUTE-09).
  check("Muted: no word before the buttons, not even 'nothing'",
    !!muted && muted.querySelector(".actcol").firstChild.classList.contains("actrow")
    && !/nothing/.test(muted.textContent), muted && muted.innerHTML.slice(0, 80));
  check("Muted: the label is drawn lit in the Labels row instead",
    [...rowCell(root, "Labels").querySelectorAll(".labelchip.on")].map((c) => c.firstChild.textContent).join() === "Quiet",
    rowCell(root, "Labels").innerHTML.slice(0, 300));
  await click(battery);
  check("Muted: pressing it sets the device's own battery mute, the label's untouched",
    calls.some((c) => c.type === "device_sentinel/device_mute" && c.kind === "battery" && c.on === true));
  ({ root, calls } = await open({}, (p) => {
    p.identity.actions.mutes.freeze = { on: true, source: "device", here: true };
  }));
  const ownFreeze = buttonIn(rowCell(root, "Muted"), "\u2713 Mute freeze");
  check("Muted: a mute that is on is filled and checked, with the hover that says a press lifts it",
    Boolean(ownFreeze) && ownFreeze.classList.contains("on") && ownFreeze.getAttribute("title") === "Muted. Press to lift the mute."
    && !buttonIn(rowCell(root, "Muted"), "Mute signal").classList.contains("on"));
  await click(ownFreeze);
  check("Muted: pressing it lifts the mute", calls.some((c) => c.type === "device_sentinel/device_mute" && c.kind === "freeze" && c.on === false));
  const bothPage = await open({}, (p) => {
    p.identity.actions.mutes.battery = { on: true, source: "label: Quiet", here: true, labels: ["quiet"] };
  });
  const both = rowCell(bothPage.root, "Muted");
  check("Muted: its own mute under a label's: lit, and the line says the label's stays",
    buttonIn(both, "\u2713 Mute battery") && [...both.querySelectorAll(".actnote")].map((n) => n.textContent)
      .includes("Battery is also muted by the label Quiet, which stays when you lift your own."),
    [...both.querySelectorAll(".actnote")].map((n) => n.textContent));
  await click(buttonIn(rowCell(root, "Muted"), "Mute everything"));
  check("Muted: Mute everything sends at once, with no question",
    calls.some((c) => c.type === "device_sentinel/device_mute" && c.kind === "everything" && c.on === true)
    && !/\?/.test(rowCell(root, "Muted").textContent), rowCell(root, "Muted").textContent);

  // Mute everything on: the other four show on too, filled, and cannot
  // be pressed (rule MUTE-09).
  ({ root, calls } = await open({}, (p) => {
    p.identity.actions.mutes = {
      everything: { on: true, source: null, here: true },
      freeze: { on: false, source: null, here: false },
      battery: { on: false, source: null, here: false },
      signal: { on: false, source: null, here: false },
    };
  }));
  const all = rowCell(root, "Muted");
  const lit = [...all.querySelectorAll("button")].filter((b) => b.classList.contains("on")).map((b) => b.textContent);
  // The row holds Mute unavailable as well (rule MUTE-09).
  check("Muted: with Mute everything on, all five are filled and checked",
    lit.join() === "\u2713 Mute freeze,\u2713 Mute unavailable,\u2713 Mute battery,\u2713 Mute signal,\u2713 Mute everything", lit);
  check("Muted: the four it covers cannot be pressed",
    ["\u2713 Mute freeze", "\u2713 Mute unavailable", "\u2713 Mute battery", "\u2713 Mute signal"].every((t) => buttonIn(all, t) && buttonIn(all, t).getAttribute("aria-disabled") === "true"));
  const allButton = buttonIn(all, "\u2713 Mute everything");
  if (allButton) await click(allButton);
  const lift = calls.filter((c) => c.type === "device_sentinel/device_mute");
  check("Muted: pressing Mute everything again lifts it", lift.length === 1 && lift[0].kind === "everything" && lift[0].on === false, lift);

  // Each mute is its own kind (rule MUTE-06): Mute unavailable
  // on leaves Mute freeze plain and pressable, and a label's unavailable
  // mute names its section.
  ({ root, calls } = await open({}, (p) => {
    p.identity.actions.mutes = {
      everything: { on: false, source: null, here: false },
      freeze: { on: false, source: null, here: false },
      unavailable: { on: true, source: "device", here: true },
      battery: { on: false, source: null, here: false },
      signal: { on: false, source: null, here: false },
    };
  }));
  const una = rowCell(root, "Muted");
  const unaLit = [...una.querySelectorAll("button")].filter((b) => b.classList.contains("on")).map((b) => b.textContent);
  check("Muted: with Mute unavailable on, only it is lit", unaLit.join() === "\u2713 Mute unavailable", unaLit);
  check("Muted: no note ties freeze to unavailable", !/muted with unavailable/.test(una.textContent), una.textContent);
  await click(buttonIn(una, "Mute freeze"));
  const fz = calls.filter((c) => c.type === "device_sentinel/device_mute");
  check("Muted: Mute freeze can still be set", fz.length === 1 && fz[0].kind === "freeze" && fz[0].on === true, fz);
  ({ root, calls } = await open({}, (p) => {
    p.identity.actions.mutes = {
      everything: { on: false, source: null, here: false },
      freeze: { on: false, source: null, here: false },
      unavailable: { on: true, source: "label: Wall switched", here: false, labels: ["wall_switched"] },
      battery: { on: false, source: null, here: false },
      signal: { on: false, source: null, here: false },
    };
  }));
  const unl = rowCell(root, "Muted");
  check("Muted: a label's unavailable mute says to remove the label, and names its section",
    /Unavailable is muted by the label Wall switched\. Remove the label above to lift it for this device, or change it in Device Sentinel's settings, Configure, Freeze and Unavailable Detection\./.test(unl.textContent), unl.textContent);
  check("Muted: a label's unavailable mute lights no button",
    buttonIn(unl, "Mute unavailable") && !buttonIn(unl, "Mute unavailable").classList.contains("on"));
  // A label's name may hold a comma or any other mark: the label that
  // mutes is lit by its id, and its neighbour is not (rule MUTE-09).
  ({ root, calls } = await open({}, (p) => {
    p.identity.actions.labels = [{ id: "garden_front", name: "Garden, Front \u{1F337}", meaning: "mutes freeze" },
      { id: "front", name: "Front", meaning: "" }];
    p.identity.actions.mutes = {
      everything: { on: false, source: null, here: false },
      freeze: { on: true, source: "label: Garden, Front \u{1F337}", here: false, labels: ["garden_front"] },
      unavailable: { on: false, source: null, here: false },
      battery: { on: false, source: null, here: false },
      signal: { on: false, source: null, here: false },
    };
  }));
  const commaLit = [...rowCell(root, "Labels").querySelectorAll(".labelchip.on")].map((c) => c.firstChild.textContent);
  check("Labels: a muting label whose name holds a comma is drawn lit, and only it",
    commaLit.length === 1 && commaLit[0] === "Garden, Front \u{1F337}", commaLit);

  console.log("\nRenaming");
  ({ root, calls } = await open({
    device_rename: (m) => {
      if (!m.confirm) { const e = new Error("Another device is already named Button Randy Night Table (in the Living Room)."); e.code = "name_in_use"; throw e; }
      return {};
    },
  }));
  await click(rowCell(root, "Name").querySelector('button[aria-label="Rename"]'));
  const input = rowCell(root, "Name").querySelector("input.actinput");
  check("Rename: the edit mark opens the field with the name", input && input.value === "Button Randy Night Table", input ? input.value : null);
  await click(buttonIn(rowCell(root, "Name"), "Save"));
  check("Rename: a name in use is warned, not saved", /Another device is already named/.test(rowCell(root, "Name").textContent)
    && buttonIn(rowCell(root, "Name"), "Save anyway") && buttonIn(rowCell(root, "Name"), "Change name"));
  await click(buttonIn(rowCell(root, "Name"), "Save anyway"));
  const last = calls.filter((c) => c.type === "device_sentinel/device_rename").pop();
  check("Rename: Save anyway sends the confirmation", last && last.confirm === true, last);
  await click(rowCell(root, "Name").querySelector('button[aria-label="Rename"]'));
  const reset = buttonIn(rowCell(root, "Name"), "Reset to 0x00158d0001");
  check("Rename: Reset offers the integration's name", Boolean(reset), rowCell(root, "Name").textContent);
  await click(reset);
  const cleared = calls.filter((c) => c.type === "device_sentinel/device_rename").pop();
  check("Rename: Reset sends an empty name", cleared && cleared.name === "", cleared);

  console.log("\nThe area picker, and a refusal");
  ({ root, calls } = await open({
    device_area: () => { const e = new Error("Home Assistant has no such area"); e.code = "refused"; throw e; },
  }));
  await click(rowCell(root, "Area").querySelector('button[aria-label="Change area"]'));
  check("Area: the picker fetches the choices", calls.some((c) => c.type === "device_sentinel/device_choices"));
  const options = [...rowCell(root, "Area").querySelectorAll("label.pick")].map((l) => l.textContent);
  check("Area: the picker offers No area and every area", options.join("|") === "No area|Master Bedroom|Laundry", options);
  const laundry = [...rowCell(root, "Area").querySelectorAll("label.pick")].find((l) => l.textContent === "Laundry").querySelector("input");
  laundry.checked = true;
  laundry.dispatchEvent(new (laundry.ownerDocument.defaultView.Event)("change"));
  await settle();
  const note = rowCell(root, "Area").querySelector(".actnote.refused");
  check("Refusal: Home Assistant's reason shows under the row", note && note.textContent === "Home Assistant has no such area", note ? note.textContent : null);

  console.log("\nNo area asks first");
  ({ root, calls } = await open({}));
  await click(rowCell(root, "Area").querySelector('button[aria-label="Change area"]'));
  const pickNoArea = () => {
    const input = [...rowCell(root, "Area").querySelectorAll("label.pick")].find((l) => l.textContent === "No area").querySelector("input");
    input.checked = true;
    input.dispatchEvent(new (input.ownerDocument.defaultView.Event)("change"));
  };
  const areaCalls = () => calls.filter((c) => c.type === "device_sentinel/device_area");
  pickNoArea();
  await settle();
  check("No area: choosing it asks first and changes nothing yet",
    areaCalls().length === 0 && /from Master Bedroom in Home Assistant\?/.test(rowCell(root, "Area").textContent),
    rowCell(root, "Area").textContent);
  await click(buttonIn(rowCell(root, "Area"), "Keep its area"));
  check("No area: Keep its area changes nothing and the question goes",
    areaCalls().length === 0 && !/in Home Assistant\?/.test(rowCell(root, "Area").textContent));
  pickNoArea();
  await settle();
  await click(buttonIn(rowCell(root, "Area"), "Remove from area"));
  check("No area: Remove from area takes the device out of its area",
    areaCalls().length === 1 && areaCalls()[0].area_id === null, areaCalls());
  ({ root, calls } = await open({}));
  await click(rowCell(root, "Area").querySelector('button[aria-label="Change area"]'));
  const laundryPick = [...rowCell(root, "Area").querySelectorAll("label.pick")].find((l) => l.textContent === "Laundry").querySelector("input");
  laundryPick.checked = true;
  laundryPick.dispatchEvent(new (laundryPick.ownerDocument.defaultView.Event)("change"));
  await settle();
  check("Area: choosing another area moves it without asking",
    areaCalls().length === 1 && areaCalls()[0].area_id === "laundry", areaCalls());

  console.log("\nA move that would share a name asks first (0.29.5)");
  ({ root, calls } = await open({
    device_area: (m) => {
      if (!m.confirm) { const e = new Error("Another device is already named Button Randy Night Table (in the Laundry)."); e.code = "name_in_use"; throw e; }
      return {};
    },
  }));
  const pickLaundry = async () => {
    // Choose another area leaves the picker open.
    const change = rowCell(root, "Area").querySelector('button[aria-label="Change area"]');
    if (change) await click(change);
    const pick = [...rowCell(root, "Area").querySelectorAll("label.pick")].find((l) => l.textContent === "Laundry").querySelector("input");
    pick.checked = true;
    pick.dispatchEvent(new (pick.ownerDocument.defaultView.Event)("change"));
    await settle();
  };
  await pickLaundry();
  check("Area clash: the clash is said, with Choose another area and Move anyway",
    /Another device is already named Button Randy Night Table \(in the Laundry\)\./.test(rowCell(root, "Area").textContent)
    && buttonIn(rowCell(root, "Area"), "Choose another area") && buttonIn(rowCell(root, "Area"), "Move anyway"),
    rowCell(root, "Area").textContent);
  await click(buttonIn(rowCell(root, "Area"), "Choose another area"));
  check("Area clash: Choose another area sends nothing more, the clash goes and the picker stays open",
    areaCalls().length === 1 && !/already named/.test(rowCell(root, "Area").textContent)
    && rowCell(root, "Area").querySelectorAll("label.pick").length > 0, areaCalls());
  await pickLaundry();
  await click(buttonIn(rowCell(root, "Area"), "Move anyway"));
  const moved = areaCalls().pop();
  check("Area clash: Move anyway sends the same move with a yes",
    moved && moved.area_id === "laundry" && moved.confirm === true, moved);

  console.log("\nAfter a change, every tab is fetched again (0.25.0)");
  ({ root, calls } = await open({}));
  const before = calls.filter((c) => c.type === "device_sentinel/devices").length;
  await click(rowCell(root, "Name").querySelector('button[aria-label="Rename"]'));
  const field = rowCell(root, "Name").querySelector("input.actinput");
  field.value = "Randy's Button";
  field.dispatchEvent(new (field.ownerDocument.defaultView.Event)("input"));
  await click(buttonIn(rowCell(root, "Name"), "Save"));
  await settle();
  const after = calls.filter((c) => c.type === "device_sentinel/devices").length;
  check("A rename fetches the Devices tab again", after > before, { before, after });
  check("A rename fetches the Problem List again", calls.filter((c) => c.type === "device_sentinel/problem_list").length > 1);

  console.log("\nA new area or label from the picker (0.25.0)");
  ({ root, calls } = await open({}));
  await click(rowCell(root, "Area").querySelector('button[aria-label="Change area"]'));
  const areaInput = rowCell(root, "Area").querySelector('input[aria-label="New area"]');
  check("Area: the picker offers a new area", Boolean(areaInput) && Boolean(buttonIn(rowCell(root, "Area"), "Create and move here")));
  await click(buttonIn(rowCell(root, "Area"), "Create and move here"));
  check("Area: an empty name sends nothing", !calls.some((c) => c.type === "device_sentinel/device_new_area"));
  areaInput.value = "Garage";
  await click(buttonIn(rowCell(root, "Area"), "Create and move here"));
  const made = calls.find((c) => c.type === "device_sentinel/device_new_area");
  check("Area: the new area is sent with its name", made && made.name === "Garage" && made.device_id === DEVICE, made);
  ({ root, calls } = await open({}));
  await click(buttonIn(rowCell(root, "Labels"), "Add label"));
  const labelInput = rowCell(root, "Labels").querySelector('input[aria-label="New label"]');
  check("Labels: the picker offers a new label", Boolean(labelInput) && Boolean(buttonIn(rowCell(root, "Labels"), "Create and add")));
  labelInput.value = "Spare";
  labelInput.dispatchEvent(new (labelInput.ownerDocument.defaultView.KeyboardEvent)("keydown", { key: "Enter" }));
  await settle();
  const madeLabel = calls.find((c) => c.type === "device_sentinel/device_new_label");
  check("Labels: Enter sends the new label", madeLabel && madeLabel.name === "Spare", madeLabel);

  console.log("\nA search box over a long list of areas or labels (rule DASH-09)");
  const NAMES = ["Attic", "Basement", "Dining Room", "Garage", "Guest Bedroom", "Hallway", "Kitchen", "Laundry", "Living Room", "Office"];
  const MANY = { areas: NAMES.map((name) => ({ id: name.toLowerCase().replace(/ /g, "_"), name })),
    labels: NAMES.map((name) => ({ id: `l_${name.toLowerCase().replace(/ /g, "_")}`, name, meaning: "" })) };
  ({ root, calls } = await open({}));
  await click(rowCell(root, "Area").querySelector('button[aria-label="Change area"]'));
  check("Area: a short list has no search box", !rowCell(root, "Area").querySelector('input[aria-label="Search areas"]'));
  ({ root, calls } = await open({ device_choices: () => MANY }));
  await click(rowCell(root, "Area").querySelector('button[aria-label="Change area"]'));
  const findArea = rowCell(root, "Area").querySelector('input[aria-label="Search areas"]');
  check("Area: a long list has a search box", Boolean(findArea));
  const shown = () => [...rowCell(root, "Area").querySelectorAll("label.pick")].filter((l) => l.style.display !== "none").map((l) => l.textContent);
  const typeIn = (input, text) => { input.value = text; input.dispatchEvent(new (input.ownerDocument.defaultView.Event)("input")); };
  typeIn(findArea, "room");
  check("Area: typing narrows the list to the areas holding it, No area kept", shown().join("|") === "No area|Dining Room|Guest Bedroom|Living Room", shown());
  typeIn(findArea, "");
  check("Area: clearing the box shows every area again", shown().length === NAMES.length + 1, shown().length);
  typeIn(findArea, "gar");
  findArea.dispatchEvent(new (findArea.ownerDocument.defaultView.KeyboardEvent)("keydown", { key: "Enter" }));
  await settle();
  const chosen = calls.filter((c) => c.type === "device_sentinel/device_area").pop();
  check("Area: Enter chooses the first area left", chosen && chosen.area_id === "garage", chosen);
  ({ root, calls } = await open({ device_choices: () => MANY }));
  await click(buttonIn(rowCell(root, "Labels"), "Add label"));
  const findLabel = rowCell(root, "Labels").querySelector('input[aria-label="Search labels"]');
  check("Labels: a long list has a search box", Boolean(findLabel));
  typeIn(findLabel, "kit");
  const offered = [...rowCell(root, "Labels").querySelectorAll(".actrow")].filter((r) => r.style.display !== "none" && buttonIn(r, "Add")).map((r) => r.textContent);
  check("Labels: typing narrows the labels on offer", offered.join("|") === "AddKitchen", offered);
  findLabel.dispatchEvent(new (findLabel.ownerDocument.defaultView.KeyboardEvent)("keydown", { key: "Enter" }));
  await settle();
  const added = calls.filter((c) => c.type === "device_sentinel/device_label").pop();
  check("Labels: Enter adds the first label left", added && added.label_id === "l_kitchen" && added.add === true, added);

  console.log("\nThe Excluded row: one device excluded from its page");
  ({ root, calls } = await open({}, excludedPage({ here: false, integration: false })));
  const order = labelsOf(root);
  check("Excluded is the last row, after Muted", order.slice(-2).join() === "Muted,Excluded", order.slice(-3));
  const excludedRow = [...root.querySelectorAll("table.kv tr:not(.kvgroup)")].find((tr) => tr.firstChild.textContent === "Excluded");
  // Under Actions with Muted (rule DASH-08).
  check("It sits in the Actions group, after Muted", !!excludedRow && excludedRow.classList.contains("kvsub")
    && order.slice(-3).join() === "[Actions],Muted,Excluded", order.slice(-4));
  cell = rowCell(root, "Excluded");
  check("A watched device offers only Exclude this device, with no 'no'",
    cell.textContent === "Exclude this device" && buttons(cell).join() === "Exclude this device", cell.textContent);
  cell.querySelector("button").click();
  await settle();
  const sent = calls.filter((c) => c.type === "device_sentinel/device_exclude");
  check("One press excludes, with no question: it sends the device and on: true",
    sent.length === 1 && sent[0].on === true && sent[0].device_id === DEVICE, sent);

  ({ root, calls } = await open({}, excludedPage({ here: true, integration: false })));
  cell = rowCell(root, "Excluded");
  check("An excluded device says so and offers Cancel the exclusion",
    /^Excluded\. Device Sentinel has stopped watching this device and deletes its history at midnight\. After that this page is gone, and the device is taken back in Device Sentinel's settings, Exclusions and Muting\.Cancel the exclusion/.test(cell.textContent)
    && buttons(cell).join() === "Cancel the exclusion", cell.textContent);
  check("The head says it is set aside, excluded", /Set aside: excluded\./.test(root.querySelector(".pagehead").textContent));
  cell.querySelector("button").click();
  await settle();
  const back = calls.filter((c) => c.type === "device_sentinel/device_exclude");
  check("Cancel the exclusion sends on: false", back.length === 1 && back[0].on === false, back);

  ({ root, calls } = await open({}, excludedPage({ here: false, integration: true })));
  cell = rowCell(root, "Excluded");
  check("An excluded integration is named, with the way to the Integrations tab, and no button",
    /^Its integration is excluded\. Change it on the Integrations tab\./.test(cell.textContent)
    && buttons(cell).length === 0 && !!cell.querySelector("a"), cell.textContent);

  ({ root } = await open({}, (p) => {
    excludedPage({ here: true, integration: false })(p);
    p.identity.same_hardware = { watched_through: DEVICE, devices: [{ device_id: DEVICE }, { device_id: "other" }] };
  }));
  check("With another listing of the same hardware, the excluded row says it may take over",
    /If another listing of the same hardware can be watched, Device Sentinel watches the hardware through it instead\./.test(rowCell(root, "Excluded").textContent),
    rowCell(root, "Excluded").textContent);

  ({ root } = await open({}, (p) => { delete p.identity.actions.excluded; }));
  check("A page from an older server still draws the row", buttons(rowCell(root, "Excluded")).join() === "Exclude this device");

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
