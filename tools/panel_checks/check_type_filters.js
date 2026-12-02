// File: tools/panel_checks/check_type_filters.js, Version: 0.30.16 (2026-12-01)
// Panel checks: types on Battery Trends, Devices (set-aside devices too) and Recommendations, and no "null" for a missing type (rule DEV-12).
// Run with: LC_ALL=en_US.UTF-8 node check_type_filters.js [path/to/panel.js]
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
const CHOICES = ["Button", "CO Alarm", "Camera", "Cover", "Door/Window Sensor", "Leak Sensor", "Motion Sensor", "Plug",
  "Presence Sensor", "Smoke Alarm", "Soil Sensor", "Switch", "Temperature Sensor", "Vibration Sensor",
  "Voice Assistant", "Other"];
const ACTIONS = {
  area_id: null, name_by_user: null, integration_name: "0x00158d0001", labels: [], last_seen_off: false,
  mutes: { everything: { on: false }, freeze: { on: false }, battery: { on: false }, signal: { on: false } },
};
const block = (over) => Object.assign({ words: null, source: null, auto: null, choices: CHOICES, other: "Other" }, over);

let current = {};

async function open(path, overrides) {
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
    callWS: async (message) => {
      calls.push(message);
      const kind = message.type.replace("device_sentinel/", "");
      if (overrides && kind in overrides) return JSON.parse(JSON.stringify(overrides[kind]));
      if (kind.startsWith("device_")) return {};
      if (!(kind in payloads)) throw new Error(`no payload for ${kind}`);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    connection: { subscribeMessage: async () => () => {} },
    states: {},
    themes: { darkMode: false },
  };
  await settle();
  // Other Cells opens shut on Battery Trends (rule BAT-18): opened here,
  // so its table can be read.
  const show = panel.shadowRoot && [...panel.shadowRoot.querySelectorAll(".otherbox button")].find((b) => b.textContent === "Show");
  if (show) { show.click(); await settle(); }
  await settle();
  return { window, panel, root: panel.shadowRoot, calls };
}

const text = (node) => (node ? node.textContent.replace(/\s+/g, " ").trim() : "");
const section = (root, title) => {
  // Other Cells is a box of its own, not a heading (rule BAT-18).
  if (title === "Other Cells") return root.querySelector(".otherbox .scroll");
  const heads = [...root.querySelectorAll("h3.section")];
  const at = heads.find((h) => h.textContent.startsWith(title));
  if (!at) return null;
  let node = at.nextElementSibling;
  while (node && !node.querySelector("table") && node.tagName !== "TABLE"
    && !(node.tagName === "P" && !node.classList.contains("small"))) node = node.nextElementSibling;
  return node;
};
const tableRows = (node) => (node ? [...node.querySelectorAll("tbody tr")] : []);
const headers = (node) => (node ? [...node.querySelectorAll("thead th")].map((th) => th.textContent) : []);
const linkNamed = (root, label) => [...root.querySelectorAll("button.linkbtn")].find((b) => b.textContent === label);
const click = async (node) => { node.click(); await settle(); };
const choose = async (window, select, value) => { select.value = value; select.dispatchEvent(new window.Event("change")); await settle(); };

const cell = (id, name, maker, model, type, level, rate) => ({ device_id: id, name, maker, model, type, level, rate });
const CELLS = [
  cell("m1", "Motion Laundry", "Third Reality", "Wireless motion sensor", "Motion Sensor", 46, -0.3),
  cell("m2", "Motion Closet", "Third Reality", "Wireless motion sensor", "Motion Sensor", 52, -0.3),
  cell("m3", "Motion Hall", "Third Reality", "Wireless motion sensor", "Presence Sensor", 96, -0.1),
  cell("l1", "Leak Sink", "Third Reality", "Water sensor", "Leak Sensor", 75, -0.5),
  cell("d1", "Door Bedroom", "Third Reality", "Door sensor", "Door/Window Sensor", 19, -0.9),
  cell("x1", "Mystery Tag", "Acme", "Tag", null, 88, 0),
];
const row = (c, extra) => Object.assign({ device_id: c.device_id, name: c.name, type: c.type, level: c.level }, extra);
const BATTERY = {
  cells: CELLS.length,
  bank: [0, 1, 0, 0, 1, 1, 0, 1, 1, 1],
  models: [
    { maker: "Third Reality", model: "Door sensor", cells: 1, rate: -0.9, typical: 19, lowest: 19, lowest_name: "Door Bedroom", lowest_id: "d1", types: [["Door/Window Sensor", 1]] },
    { maker: "Third Reality", model: "Water sensor", cells: 1, rate: -0.5, typical: 75, lowest: 75, lowest_name: "Leak Sink", lowest_id: "l1", types: [["Leak Sensor", 1]] },
    { maker: "Third Reality", model: "Wireless motion sensor", cells: 3, rate: -0.3, typical: 52, lowest: 46, lowest_name: "Motion Laundry", lowest_id: "m1", types: [["Motion Sensor", 2], ["Presence Sensor", 1]] },
    { maker: "Acme", model: "Tag", cells: 1, rate: 0, typical: 88, lowest: 88, lowest_name: "Mystery Tag", lowest_id: "x1", types: [["", 1]] },
  ],
  falling: [row(CELLS[4], { weeks: [23.4, 22.9, 22.7, 21.6, 19.4], reading: "accelerating", pace: 0.9, left: "about 6 months", left_soon: false })],
  low: [],
  problems: [row(CELLS[4], { reading: "accelerating", state: "accelerating", left: "about 6 months", month_drop: 4 })],
  others: [CELLS[0], CELLS[1], CELLS[2], CELLS[3], CELLS[5]].map((c) => row(c, { days: 83, month_drop: 0.5, steps: "Smooth", state: "holding" })),
  unreadable: [],
  no_battery: 44,
  no_battery_types: { "Plug": 10, "Motion Sensor": 1 },
  cell_rows: CELLS,
  threshold: 15,
};

(async () => {
  console.log("\nThe word null never shows (0.25.3)");
  let { root, window } = await open(`${PREFIX}/battery-trends`, { battery_trends: BATTERY });
  check("Battery Trends with nothing that is not a percentage writes no \"null\"", !/null/.test(text(root)), text(root).match(/.{0,40}null.{0,40}/));
  ({ root } = await open(`${PREFIX}/daily-brief`));
  check("A Daily Brief with nothing needing attention writes no \"null\"", !/null/.test(text(root)), text(root).match(/.{0,40}null.{0,40}/));

  console.log("\nBattery Trends by type (0.25.3)");
  ({ root, window } = await open(`${PREFIX}/battery-trends`, { battery_trends: BATTERY }));
  let models = section(root, "By Model");
  check("By Model has a TYPE column after the model", headers(models).slice(0, 3).join("|") === "MAKER AND MODELTYPECELLS".replace(/(MODEL)(TYPE)(CELLS)/, "$1|$2|$3"), headers(models));
  const motion = tableRows(models).find((tr) => tr.firstChild.textContent === "Third Reality Wireless motion sensor");
  check("A model split between types lists each with its count, and keeps all its cells",
    motion && text(motion.children[1]) === "Motion Sensor 2, Presence Sensor 1" && text(motion.children[2]) === "3", motion && text(motion));
  check("A model with no type reads Not Set, a link that sets it", tableRows(models).some((tr) => text(tr.children[1]) === "Not Set"
    && tr.children[1].querySelector("button.linkbtn")));
  // A type that is set is a link that narrows the tab to it, the same
  // as choosing it in the Type filter (rule DEV-12).
  check("A type that is set is a link", Boolean(linkNamed(root, "Leak Sensor")));
  await click(linkNamed(root, "Leak Sensor"));
  models = section(root, "By Model");
  check("Pressing a type narrows the tab to it, and says so",
    tableRows(models).length > 0 && tableRows(models).every((tr) => /Leak Sensor/.test(text(tr.children[1])))
    && /Showing Leak Sensor only/.test(root.textContent), tableRows(models).map((tr) => text(tr.children[1])));
  await click([...root.querySelectorAll("button.linkbtn")].find((b) => b.textContent === "Show all"));
  models = section(root, "By Model");
  for (const title of ["Batteries With Problems", "Other Cells"]) {
    check(`${title} has a TYPE column`, headers(section(root, title)).includes("TYPE"), headers(section(root, title)));
  }
  const picker = root.querySelector('select[aria-label="Show one type"]');
  const options = picker ? [...picker.options].map((o) => o.textContent) : [];
  check("The type list counts each type and the unknown ones", options[0] === "All types 6" && options.includes("Motion Sensor 2")
    && options.includes("Not Set 1"), options);

  await choose(window, root.querySelector('select[aria-label="Show one type"]'), "Motion Sensor");
  models = section(root, "By Model");
  const steady = section(root, "Other Cells");
  check("Choosing a type says what is shown, with Show all", text(root.querySelector(".typeshowing")) === "Showing Motion Sensor only. Show all");
  check("By Model counts the model by the type chosen", tableRows(models).length === 1 && text(tableRows(models)[0].children[2]) === "2", tableRows(models).map(text));
  check("The lists show only that type", tableRows(steady).map((tr) => tr.firstChild.textContent).join("|") === "Motion Laundry|Motion Closet", tableRows(steady).map(text));
  const summary = text(root.querySelector("p"));
  check("The summary counts what is shown", summary.startsWith("2 cells report a level. 0 crossed the threshold, 0 voltage falling, 0 accelerating, 0 charge falling at a steady pace, 2 not judged or steady. 1 watched")
    && summary.includes("1 watched device reports no battery"), summary);
  const bands = [...root.querySelectorAll(".band .count")].map((n) => n.textContent);
  check("The bank counts only that type", bands.join(",") === ",,,,1,1,,,,", bands);
  check("Batteries With Problems says no battery of that type has one",
    tableRows(section(root, "Batteries With Problems")).map(text).join("|") === "No battery has a problem.");

  await click(linkNamed(root, "Show all"));
  await choose(window, root.querySelector('select[aria-label="Show one type"]'), "Presence Sensor");
  models = section(root, "By Model");
  check("Picking from the list narrows the same way; the split model shows its one presence cell",
    tableRows(models).length === 1 && text(tableRows(models)[0].children[2]) === "1" && text(tableRows(section(root, "Other Cells"))[0].firstChild) === "Motion Hall",
    tableRows(models).map(text));
  await choose(window, root.querySelector('select[aria-label="Show one type"]'), "Not Set");
  check("Not Set shows the devices with no type", tableRows(section(root, "Other Cells")).map((tr) => tr.firstChild.textContent).join("|") === "Mystery Tag");

  await click(linkNamed(root, "Show all"));
  await click([...section(root, "Other Cells").querySelectorAll("thead button")].find((b) => b.textContent === "TYPE"));
  check("Other Cells sorts by type", tableRows(section(root, "Other Cells")).map((tr) => text(tr.children[1])).join("|")
    === "Leak Sensor|Motion Sensor|Motion Sensor|Presence Sensor|Not Set", tableRows(section(root, "Other Cells")).map((tr) => text(tr.children[1])));
  check("Every device name and type is text, never markup", !root.querySelector("tbody img"));

  console.log("\nSet-aside devices by type, on the Devices tab (0.28.8)");
  const classification = JSON.parse(JSON.stringify(payloads.classification));
  classification.rows.forEach((r, i) => { r.watched = i === 0; r.set_aside = i === 0 ? "" : "service"; r.type = ["Plug", "Plug", "Switch", null][i % 4]; });
  ({ root, window } = await open(`${PREFIX}/devices`, { classification }));
  await click([...root.querySelectorAll(".chips .chip")].find((b) => b.textContent.startsWith("Set aside")));
  let table = root.querySelector("table");
  const aside = classification.rows.filter((r) => !r.watched);
  // LAST REPORT and WINDOW are blank here, so they do not sort.
  check("Set aside lists them, each sorting column a button", tableRows(table).length === aside.length
    && table.querySelectorAll("thead button.sort").length === 4, tableRows(table).length);
  await choose(window, root.querySelector('select[aria-label="Show one type"]'), "Plug");
  table = root.querySelector("table");
  check("Choosing a type narrows the set-aside devices", tableRows(table).length === aside.filter((r) => r.type === "Plug").length, tableRows(table).length);
  check("A set-aside device's type is words, with nothing to set", !table.querySelector("tbody a.notset"));

  console.log("\nDevices tab: a type in a row, and Not Set (0.27.14)");
  const devices = JSON.parse(JSON.stringify(payloads.devices));
  devices.rows.forEach((r, i) => { r.type = ["Plug", "Switch", null][i % 3]; });
  let devCalls;
  ({ root, window, calls: devCalls } = await open(`${PREFIX}/devices`, { devices }));
  check("A type in a row is a link", Boolean(linkNamed(root, "Switch")) && Boolean(linkNamed(root, "Plug")));
  await click(linkNamed(root, "Switch"));
  const pressed = tableRows(root.querySelector("table")).map((tr) => text(tr.children[1]));
  check("Pressing a type in a row narrows the rows to it, as the filter does",
    pressed.length && pressed.every((t) => t === "Switch")
    && root.querySelector('select[aria-label="Show one type"]').value === "Switch", pressed);
  await click([...root.querySelectorAll("button.linkbtn")].find((b) => b.textContent === "Show all"));
  check("Show all brings every type back",
    tableRows(root.querySelector("table")).length === devices.rows.length, tableRows(root.querySelector("table")).length);
  await choose(window, root.querySelector('select[aria-label="Show one type"]'), "Switch");
  const shown = tableRows(root.querySelector("table")).map((tr) => text(tr.children[1]));
  check("The Type filter narrows the rows", shown.length && shown.every((t) => t === "Switch"), shown);
  check("The tab says what is shown", text(root.querySelector(".typeshowing")) === "Showing Switch only. Show all");
  await click(linkNamed(root, "Show all"));
  const unset = tableRows(root.querySelector("table")).find((tr) => text(tr.children[1]) === "Not Set");
  check("A row with no type reads Not Set, a link", Boolean(unset && unset.children[1].querySelector("button.linkbtn")));
  await click(unset.children[1].querySelector("button.linkbtn"));
  check("Pressing it opens the type choices in the row, with Save and Cancel",
    Boolean(unset.children[1].querySelector('select[aria-label="What this device is"]'))
    && [...unset.children[1].querySelectorAll("button")].map((b) => b.textContent).join() === "Save,Cancel");

  console.log("\nRecommendations for types (0.25.3)");
  const recommendations = JSON.parse(JSON.stringify(payloads.recommendations));
  recommendations.types = { choices: ["Plug", "Switch", "Other"], other: "Other" };
  recommendations.devices = [
    { kind: "type", title: "Type Not Set", body: "1 device has no type.", devices: [{ device_id: "x1", name: "Mystery Tag", area: null }] },
    { kind: "mixed_types", title: "Model With More Than One Type", body: "1 model has devices of more than one type.",
      devices: [{ device_id: "m1", name: "Motion Laundry", area: "Laundry", model: "Third Reality Wireless motion sensor", type: "Motion Sensor" },
        { device_id: "m3", name: "Motion Hall", area: "Hall", model: "Third Reality Wireless motion sensor", type: "Presence Sensor" }] },
  ];
  let calls;
  ({ root, window, calls } = await open(`${PREFIX}/recommendations`, { recommendations }));
  const typeCard = root.querySelector('article[data-kind="type"]');
  const select = typeCard && typeCard.querySelector('select[aria-label="What this device is"]');
  const save = typeCard && [...typeCard.querySelectorAll("button")].find((b) => b.textContent === "Save");
  check("Type Not Set lists the device with the type choices", select && [...select.options].map((o) => o.textContent).join("|") === "Choose…|Plug|Switch|Other");
  check("Save waits for a choice", save && save.disabled);
  await choose(window, select, "Other");
  const other = typeCard.querySelector('input[aria-label="Your own words for what this device is"]');
  other.value = "Key Finder";
  await click(save);
  const sent = calls.find((c) => c.type === "device_sentinel/device_type");
  check("Save sends the choice and the words", sent && sent.device_id === "x1" && sent.choice === "Other" && sent.other === "Key Finder", sent);
  // Where it was pressed, so the log says so (rule BRIEF-07).
  check("It says it was set from the Recommendations tab", sent && sent.source === "recommendations", sent);
  const mixed = root.querySelector('article[data-kind="mixed_types"]');
  check("A split model's card names the model and each device's type", text(mixed).includes("Third Reality Wireless motion sensor: Presence Sensor")
    && text(mixed).includes("Motion Laundry"), text(mixed));

  console.log("\nBy Model with a type chosen keeps a device that names no product apart (rule BAT-18)");
  const boards = [
    Object.assign(cell("b1", "Dryer Sensor", "Espressif", "esp32", "Leak Sensor", 60, -0.4), { alone: true }),
    Object.assign(cell("b2", "Furnace Monitor", "Espressif", "esp32", "Leak Sensor", 70, -0.2), { alone: true }),
  ];
  const withBoards = Object.assign({}, BATTERY, { cell_rows: [...CELLS, ...boards], cells: CELLS.length + 2 });
  ({ root, window } = await open(`${PREFIX}/battery-trends`, { battery_trends: withBoards }));
  await click(linkNamed(root, "Leak Sensor"));
  const espRows = tableRows(section(root, "By Model")).filter((tr) => tr.firstChild.textContent.startsWith("Espressif esp32"));
  check("Two board devices of the type chosen are two rows, one cell each",
    espRows.length === 2 && espRows.every((tr) => text(tr.children[2]) === "1"), espRows.map((tr) => text(tr)));
  check("Each names its device, so the two can be told apart",
    espRows.map((tr) => tr.firstChild.textContent).sort().join("|") === "Espressif esp32 (Dryer Sensor)|Espressif esp32 (Furnace Monitor)",
    espRows.map((tr) => tr.firstChild.textContent));

  console.log("\nIn Simple, which leaves out WHICH ONE, rows that name no product still name their device (rule BAT-18)");
  const boardModels = [
    { maker: "Espressif", model: "esp32", cells: 1, rate: -0.4, typical: 60, lowest: 60, lowest_name: "Dryer Sensor", lowest_id: "b1", alone: true, types: [["Leak Sensor", 1]] },
    { maker: "Espressif", model: "esp32", cells: 1, rate: -0.2, typical: 70, lowest: 70, lowest_name: "Furnace Monitor", lowest_id: "b2", alone: true, types: [["Leak Sensor", 1]] },
  ];
  const simpleBoards = Object.assign({}, BATTERY, { models: [...BATTERY.models, ...boardModels] });
  ({ root, window } = await open(`${PREFIX}/battery-trends`, { battery_trends: simpleBoards, status: { ...payloads.status, dashboard: "simple" } }));
  const simpleRows = tableRows(section(root, "By Model")).filter((tr) => tr.firstChild.textContent.startsWith("Espressif esp32"));
  const named = simpleRows.map((tr) => tr.firstChild.textContent).sort();
  check("Both rows name their device in Simple", named.join("|") === "Espressif esp32 (Dryer Sensor)|Espressif esp32 (Furnace Monitor)", named);
  check("The name links to the device page", simpleRows.every((tr) => tr.firstChild.querySelector("a")), simpleRows.length);
  const plain = tableRows(section(root, "By Model")).find((tr) => tr.firstChild.textContent.startsWith("Third Reality Door sensor"));
  check("A model's row is unchanged", plain && plain.firstChild.textContent === "Third Reality Door sensor", plain && plain.firstChild.textContent);

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
