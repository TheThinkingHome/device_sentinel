// Copyright (C) 2026 James Lander, The Thinking Home
// Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
// Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
//   Repository: https://github.com/TheThinkingHome/device_sentinel
// File: panel.js, Version: 0.33.18 (2027-01-01)
//
// The Device Sentinel dashboard. One plain custom element: no framework,
// no build step. Data comes from the integration's WebSocket commands
// when the page opens and when Refresh is pressed, never on a timer, so
// nothing moves while a person reads, unless they keep it live with two
// presses of Refresh. The change marker is the one live thing: when it
// moves past the snapshot on screen, Refresh lights up.
// Colours are Home Assistant's theme variables, so the page follows
// light, dark and custom themes. Every name is set as text, never as
// markup, because names come from a person's own registry.
//
// A tab left open across an update (rule DASH-14). Home Assistant serves this
// file at an address carrying a hash of its contents, so an update gives
// it a new address, and an open tab that reconnects is handed the new
// file while the old one still runs. The element can be registered only
// once in a tab, so the new file registers nothing and tells the running
// page instead; the server sends the hash it serves with every status
// and change marker too. A page that finds it is not the file being
// served says so and offers a reload.

const TABS = [
  "Daily Brief",
  "Battery Trends",
  "Signal Trends",
  "Integrations",
  "Networks",
  "Devices",
  "Recommendations",
  "What's New",
];
// Each tab's own address under the panel, so the back button, a reload
// and a bookmark all return to the tab that was on screen. The Daily
// Brief owns the bare address, so opening the dashboard lands on it.
// The tabs Simple leaves off the row (rule DASH-04).
const SIMPLE_HIDDEN_TABS = ["Signal Trends"];
const TAB_SLUG = Object.fromEntries(TABS.map((name) => [name, name.toLowerCase().replace(/'/g, "").replace(/ /g, "-")]));
// The addresses of tabs folded into others, so a bookmark or a back link
// still lands: Classification into Devices, the Problem List into the
// Daily Brief (rules DASH-02, DASH-12).
const OLD_SLUGS = { "classification": "Devices", "problem-list": "Daily Brief" };
const TAB_BY_SLUG = { ...Object.fromEntries(TABS.map((name) => [TAB_SLUG[name], name])), ...OLD_SLUGS };
// A type, an area or a battery nobody has set, the same words on
// every tab, and the Type filters' choice for it (rules DEV-10, DASH-04).
const NOT_SET = "Not Set";
const NOT_KNOWN_TYPE = NOT_SET;
// The Devices tab's TYPE for a device Device Sentinel does not watch and
// knows no type for: nothing to set (rule DEV-12).
const NOT_WATCHED = "Not Watched";
// The empty Networks tab's pictures, read from the repository so nothing
// more is served from Home Assistant (rule DASH-17).
const NETWORK_IMAGES = "https://raw.githubusercontent.com/TheThinkingHome/device_sentinel/main/docs/images/";

// Names in a sentence: "A", "A and B", "A, B and C".
const listWords = (names) => {
  const all = (names || []).map(String);
  return all.length < 2 ? all.join("") : `${all.slice(0, -1).join(", ")} and ${all[all.length - 1]}`;
};
// The Wi-Fi adapter card's words, by what the server has (rule DASH-23).
const SETUP_STEPS = { 1: "Wi-Fi setup, step 1 of 2: connect", 2: "Wi-Fi setup, step 2 of 2: choose your network" };
const CONNECT_TITLE = "Connect Your Server's Wi-Fi Adapter?";
const CONNECT_BODY = (adapter) => `Your server's Wi-Fi adapter${adapter} isn't connected to a Wi-Fi network, so Device `
  + "Sentinel can't monitor your Wi-Fi. It is now only able to detect a Wi-Fi outage from devices dropping from "
  + "your router, which is not as accurate or reliable. We recommend connecting the adapter to the network that "
  + "most of your IoT devices use. Device Sentinel will then know THAT network is up, even when a scan misses it.";
const ADAPTER_CARD = {
  off: {
    title: CONNECT_TITLE, body: CONNECT_BODY, yes: "Yes, open network settings", steps: true,
    folded: "Device Sentinel is not using your Wi-Fi adapter. Wi-Fi outages are judged from your router integration instead.",
  },
  not_connected: {
    title: CONNECT_TITLE, body: CONNECT_BODY, yes: "Yes, open network settings", steps: true,
    folded: "Device Sentinel is not using your Wi-Fi adapter. Wi-Fi outages are judged from your router integration instead.",
  },
  unconnected: {
    title: CONNECT_TITLE,
    body: (adapter) => `Your server's Wi-Fi adapter${adapter} isn't connected to a Wi-Fi network. Device Sentinel can `
      + "hear your networks, but a scan can miss one that is up. We recommend connecting the adapter to the network that "
      + "most of your IoT devices use. Device Sentinel will then know THAT network is up, even when a scan misses it.",
    yes: "Yes, open network settings", steps: true,
    folded: "Your server's Wi-Fi adapter isn't connected to a Wi-Fi network, so a scan can miss a network that is up.",
  },
  no_network: {
    title: "Show Device Sentinel Which Wi-Fi Networks Your IoT Devices Use?",
    body: (adapter) => `Your server's Wi-Fi adapter${adapter} is ready, but no Wi-Fi networks are chosen in Device `
      + "Sentinel settings. Until you choose one, Device Sentinel judges Wi-Fi outages from devices dropping from "
      + "your router, which is not as accurate or reliable. Select your IoT Wi-Fi networks in Device Sentinel's settings.",
    yes: "Yes, open Device Sentinel's settings",
    folded: "No Wi-Fi network chosen: Wi-Fi outages are judged from your router.",
  },
  other_network: {
    title: "Connect to the Network Device Sentinel Watches?",
    body: (adapter, card) => `Your server's Wi-Fi adapter${adapter} is connected to ${card.joined}, but you chose `
      + `${listWords(card.chosen)} in Device Sentinel's settings. We recommend using the same network for both, the `
      + "one most of your IoT devices use. Device Sentinel then knows that network is up because it is connected to it.",
    yes: "Yes, open network settings",
    folded: "Your server's Wi-Fi adapter is connected to a different network than the one you chose in Device Sentinel's settings.",
  },
  no_adapter: {
    title: "Add a Wi-Fi Adapter to Your Server?",
    body: () => "Your server has no Wi-Fi adapter, so Device Sentinel judges Wi-Fi outages from devices leaving "
      + "your router, and a power cut can then look like a Wi-Fi outage. An inexpensive USB Wi-Fi adapter lets "
      + "Device Sentinel hear your networks directly.",
    yes: "Yes, show me how",
    folded: "No Wi-Fi adapter: Wi-Fi outages are judged from your router.",
  },
};
// A Z-Wave controller's Status in words (rule STACK-15); a ready
// controller reads "Running", as on the Networks list (rule STACK-07).
const CONTROLLER_STATUS_WORDS = { ready: "Running", unresponsive: "Unresponsive", jammed: "Jammed" };
// How a battery's readings move, in words a reader can use (rule BAT-02).
const BATTERY_STEP_WORDS = { Smooth: "small steps", Coarse: "steps of 5% or more", "Not enough data": "not known yet",
  "Never changed": "never changed" };
// Each battery type as the Low Battery settings name it (rule BAT-03).
const BATTERY_GROUP_WORDS = { alkaline: "alkaline", lithium: "lithium and other", rechargeable: "rechargeable" };
// The Low at row's words: "15%, this device's own (alkaline is 10%)", or
// "10%, the line for alkaline" (rule BAT-03).
function lowAtWords(view) {
  const kind = BATTERY_GROUP_WORDS[view.group] || "its type";
  return view.own ? `${view.percent}%, this device's own (${kind} is ${view.type_line}%)`
    : `${view.percent}%, the line for ${kind}`;
}
// Whether a gap taught the device's rhythm, and if not, why (rule FRZ-12).
const LEARNED_WORDS = {
  yes: "Yes", "yes (downtime out)": "Yes, less Device Sentinel's own stops", "yes (truncated)": "Yes, up to the intervention",
  "no (pairing)": "No, re-paired", "no (maintenance)": "No, maintenance", "no (disabled)": "No, it was set aside",
  "no (handled)": "No, handled by hand", "no (commanded)": "No, a command woke it", "no (confirmed)": "No, marked back by hand", "no (unavailable)": "No, it was unavailable",
  "no (unknown)": "No, it read unknown", "no (bridge down)": "No, its bridge was down",
  "no (upstream down)": "No, its integration or network was down", "no (clock jump)": "No, the clock jumped",
  "no (unclean shutdown)": "No, Home Assistant stopped unexpectedly",
};
// Why the 42-day count started again, when the reset recorded it (rule FRZ-05).
const RESTART_WORDS = {
  battery: "after its battery was changed",
  repair: "after it was re-paired",
  firmware: "after its firmware was updated",
  slower: "after three days in a row of slower reporting",
  by_hand: "when Use the 14-Day Trimmed Maximum was pressed",
};
const learnedWords = (value) => (value ? LEARNED_WORDS[value] || value : "");
// The device commands that say where they were pressed (rules BRIEF-07,
// DEV-07): "device_page" from the device page, "recommendations" from a
// Recommendations card.
const PAGE_SOURCED = new Set(["device_sentinel/device_turn_on", "device_sentinel/device_power", "device_sentinel/device_type",
  "device_sentinel/device_area", "device_sentinel/device_new_area", "device_sentinel/device_rename"]);
// The hover on a ticked acknowledgment, wherever it sits (rule REC-07).
const ACK_HOVER = "Acknowledged. Press to take it back.";
// What each answer to words typed under Other does (rule DEV-08).
const OTHER_BATTERY_WORDS = "Device Sentinel tracks its battery and warns you when it runs low.";
const OTHER_WIRED_WORDS = "Device Sentinel stops watching a battery and judges it as a mains device.";
// The cards whose rows can be selected and answered together (rule REC-04).
const RECS_SELECTABLE = new Set(["power", "type", "area"]);
// A Thread link's strength as the page says it (rule STACK-18).
const THREAD_STRENGTH = { strong: "Strong", medium: "Medium", weak: "Weak" };
// The switched-off cards and the sensor each turns on (rule REC-05).
const RECS_TURN_ON = {
  last_seen: "last_seen", battery_off: "battery", signal_off: "signal",
  node_status_off: "node_status", voltage_off: "voltage", hub_link_off: "hub_link",
  // The one sensor named for a device set aside with nothing that reports
  // (rules WATCH-04, REC-05).
  switch_on_to_watch: "watch",
};
// What a Zigbee2MQTT row on the firmware card asks for (rule REC-12):
// Zigbee2MQTT finds a model's update on one device at a time, so a check
// of every device finds the rest.
const FIRMWARE_Z2M_WORDS = ", select OTA, tick the box that selects all devices and press Check selected. "
  + "Zigbee2MQTT finds updates one device at a time, so checking them all finds the update on "
  + "every device of this model. Each one then offers its update.";
// Where a "Not Set" was set from, by tab, so the brief says so
// (rule BRIEF-07).
const TAB_SOURCE = { "Battery Trends": "battery_trends", "Devices": "devices_tab",
  "Recommendations": "recommendations" };
// A battery level as reported, the same on every surface: "15.5%",
// "16%", one decimal at most, rounded half up on the number as
// written, as battery_level.py does, so the brief, the device page and
// the phone never disagree (rule NOTE-10).
const levelNumber = (v) => {
  const tenth = Number(`${Math.round(Number(`${Math.abs(v)}e1`))}e-1`) * Math.sign(v);
  return Number.isInteger(tenth) ? String(Math.abs(tenth) === 0 ? 0 : tenth) : tenth.toFixed(1);
};
// The first day of a run of days ending yesterday: "14 days ago", and
// nothing when the run is yesterday alone, which its other end says.
const daysAgo = (n) => (n > 1 ? `${n} days ago` : "");
const levelText = (v) => (typeof v === "number" && Number.isFinite(v) ? `${levelNumber(v)}%` : "");
// Today's lowest and highest level so far, said under a level when the
// two differ (rule BAT-17): "today 0 to 8%".
const todayRange = (today) => (today && typeof today.low === "number" && typeof today.high === "number"
  && today.low !== today.high ? `today ${levelNumber(today.low)} to ${levelText(today.high)}` : "");
const levelWithToday = (level, today) => [levelText(level),
  todayRange(today) ? el("div", { class: "small" }, todayRange(today)) : null];
// The battery's smoothed line (rule BAT-17): a local straight-line fit
// at each kept day, each neighbour weighted by its distance, fifteen
// days either side. Simple's chart and Advanced's long views draw the
// same line. Points are [index, level], index in days.
const smoothBattery = (points) => points.map(([i]) => {
  let sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0;
  for (const [j, v] of points) {
    const d = Math.abs(j - i) / 15;
    if (d >= 1) continue;
    const w = (1 - d * d * d) ** 3;
    sw += w; sx += w * j; sy += w * v; sxx += w * j * j; sxy += w * j * v;
  }
  const den = sw * sxx - sx * sx;
  const b = Math.abs(den) < 1e-9 ? 0 : (sw * sxy - sx * sy) / den;
  const a = (sy - b * sx) / sw;
  return [i, a + b * i];
});
// The kept days split where a smoothed line must not run across
// (rule BAT-17): a gap of more than three days with no reading, which
// a line would bridge as if it were data, and the day the battery was
// changed or charged (`cut`, the new battery's first slot), so the line
// never climbs from the old battery to the new one. Each stretch is
// smoothed on its own.
const batteryStretches = (points, cut = null) => {
  const stretches = [];
  let run = [];
  for (const point of points) {
    const last = run[run.length - 1];
    if (last && (point[0] - last[0] > 4 || (cut !== null && last[0] < cut && point[0] >= cut))) {
      stretches.push(run);
      run = [];
    }
    run.push(point);
  }
  if (run.length) stretches.push(run);
  return stretches;
};
// The smoothed battery line's words (rule BAT-17).
const SMOOTH_TOLD = { title: "Smoothed level.", text: "The daily readings averaged with the two weeks before and after, so you can see the trend through the daily swings." };
// What each line on a device's charts is, and why it is there, said in a
// box beside the pointer (rule DASH-24). `marks` hold their place in the
// chart's own units: { x, w } an upright line or an outage's band,
// { x, y } a point, { line: [[x, y, words]] } a line across. `words` is
// { title, text }, a line's own or that of the point nearest.
const TIP_MOUSE = 7;
const TIP_TOUCH = 14;
const TIP_MOST = 4;
const nearestOnLine = (points, px, py) => {
  let best = null;
  points.forEach(([x, y, words], i) => {
    const next = points[i + 1] || [x, y];
    const [dx, dy] = [next[0] - x, next[1] - y];
    const along = dx || dy ? Math.min(1, Math.max(0, ((px - x) * dx + (py - y) * dy) / (dx * dx + dy * dy))) : 0;
    const away = Math.hypot(px - x - along * dx, py - y - along * dy);
    if (!best || away < best.away) best = { away, words: (along > 0.5 && next[2]) || words };
  });
  return best;
};
// The marks near a place: upright lines and points first, and the lines
// across only where there are none, each nearest first.
const marksNear = (marks, px, py, reach) => {
  const near = (list) => list.filter(({ away }) => away <= reach).sort((a, b) => a.away - b.away).slice(0, TIP_MOST);
  const upright = near(marks.filter((m) => !m.line).map((m) => ({ mark: m, words: m.words,
    away: m.y === undefined ? Math.max(0, Math.abs(px - m.x) - (m.w || 0) / 2) : Math.hypot(px - m.x, py - m.y) })));
  if (upright.length) return upright;
  return near(marks.filter((m) => m.line && m.line.length).map((m) => {
    const found = nearestOnLine(m.line, px, py);
    return { mark: m, away: found.away, words: m.words || found.words };
  }));
};
const chartWithTips = (chart, marks, across = 1100) => {
  const tip = el("div", { class: "linetip", role: "status", hidden: true });
  const host = el("div", { class: "charthost" }, chart, tip);
  let lit = [];
  const clear = () => {
    lit.forEach((node) => node.classList.remove("lit"));
    lit = [];
    tip.hidden = true;
  };
  const show = (ev) => {
    const box = chart.getBoundingClientRect();
    const scale = box.width ? box.width / across : 1;
    const touch = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    const found = marksNear(marks, (ev.clientX - box.left) / scale, (ev.clientY - box.top) / scale, (touch ? TIP_TOUCH : TIP_MOUSE) / scale);
    clear();
    if (!found.length) return;
    lit = found.map(({ mark }) => mark.node).filter(Boolean);
    lit.forEach((node) => node.classList.add("lit"));
    tip.replaceChildren(...found.map(({ words }) => el("p", {}, el("strong", {}, words.title), words.text ? ` ${words.text}` : "")));
    tip.hidden = false;
    // Above the pointer where there is room, and inside the chart's width.
    const at = host.getBoundingClientRect();
    const left = ev.clientX - at.left - tip.offsetWidth / 2;
    tip.style.left = `${Math.max(0, Math.min(at.width - tip.offsetWidth, left))}px`;
    const above = ev.clientY - at.top - tip.offsetHeight - 14;
    tip.style.top = `${ev.clientY - tip.offsetHeight - 14 >= 0 ? above : ev.clientY - at.top + 18}px`;
  };
  host.addEventListener("mousemove", show);
  host.addEventListener("click", show);
  host.addEventListener("mouseleave", clear);
  return host;
};
// The line where the battery was changed (rule BAT-17): green, thicker
// than an outage's. `at` is where the new battery's first day begins.
const CHANGE_COLOUR = "var(--success-color, #43a047)";
const changeMark = (change, at) => {
  const day = fmtDay(new Date(`${change.day}T12:00:00`), { local: true });
  return { x: at, words: { title: `${change.done === "charged" ? "Battery charged" : "Battery changed"}, ${day}.`,
    text: change.done === "charged" ? "The readings before this line are from before the charge."
      : "The readings before this line are the old battery's. The new battery's begin here." },
  node: svg("line", { class: "changeline", x1: at, y1: 18, x2: at, y2: 190, stroke: CHANGE_COLOUR, "stroke-width": 4 }) };
};
// The lines where something was updated (rule DEV-15): purple, solid for
// the device's own firmware, dashed for what it reports through. Updates
// on one day share a line, solid where one of them is the device's own.
const UPDATE_COLOUR = "var(--purple-color, #926bc7)";
const OUTAGE_COLOUR = "var(--info-color, #4f7cac)";
// A change that is no update, such as a new Zigbee channel (rule SIG-32),
// has a kind and shares the network's line.
const updateWords = (u) => (u.kind ? u.said
  : `${u.own ? "firmware" : u.name} updated ${u.from ? `from ${u.from} ` : ""}to ${u.to}`);
// Older firmware can be put back, so the box says "changed".
const updateTold = (u) => (u.kind ? `${moment(u.at)}: ${u.said}.` : `${moment(u.at)}: ${u.own ? "this device's firmware" : u.name === "Zigbee2MQTT" ? u.name : `${u.name}'s firmware`} changed${u.from ? ` from ${u.from}` : ""} to ${u.to}.`);
// What a dashed purple line stands for, from the lines drawn.
const throughLegend = (list) => (list.some((u) => u.kind) ? "a change to its network, such as an update or a new channel"
  : "its coordinator, hub or Zigbee2MQTT was updated");
// The Response chart's help on a network's page (rule SIG-31), in the
// author's words; what a purple line can be and what to do about a weak
// corner of the house differ with the network.
const responseHelp = (key) => {
  const zigbee = /^(z2m|zha)/.test(key);
  const zwave = key === "zwave_js";
  const lines = key.startsWith("z2m") ? "A purple line is a change to your network, such as a coordinator or Zigbee2MQTT update, or a new Zigbee channel. A blue line is an outage."
    : zigbee ? "A purple line is a change to your network, such as a coordinator update or a new Zigbee channel. A blue line is an outage."
      : zwave ? "A purple line is an update to your Z-Wave controller. A blue line is an outage."
        : key.startsWith("hub:") ? "A purple line is an update to this hub."
          : key === "wifi" ? "A purple line is a new channel for your 2.4 GHz Wi-Fi. A blue line is an outage." : "";
  return [
    ["What this chart shows.", `Each bar is one day. Red is commands a device missed, and amber is commands it was slow to carry out.${lines ? ` ${lines}` : ""}`],
    ["Why it matters.", "Home Assistant commands a device, and the device does not respond, or it responds slower than usual. This graph can help you identify trends. "
      + (zigbee ? "Did a firmware update, a Wi-Fi or Zigbee channel change, or a new neighbor network improve or degrade your mesh? "
        : "Did a firmware update or a new device improve or degrade your network? ")
      + "This chart can help you identify signal issues that would otherwise be invisible."],
    ["How to use it.", `Choose 90 Days to look for a trend, or 14 Days to see each day up close. ${lines ? `Compare the bars before and after a change that affects your ${zigbee ? "mesh" : "network"}. ` : ""}`
      + "Then look at Worst Offenders. If a few devices have most of the failures, start with those. Are they in the same area of the house? "
      + (zigbee ? "You may need another Zigbee router there, such as a smart plug. "
        : zwave ? "You may need another Z-Wave device there that is always powered, such as a smart plug. " : "Check the signal there. ")
      + `If devices throughout the whole home are degrading, suspect ${zigbee ? "the coordinator" : zwave ? "the controller" : key.startsWith("hub:") ? "the hub" : key === "matter" ? "your border router, a hub" : "your router"} or a recent update.`],
  ];
};
const updateMark = (updates, at, network = false) => {
  const own = updates.some((u) => u.own);
  const through = updates.some((u) => !u.own);
  const what = updates.some((u) => u.kind) ? "change" : "update";
  return { x: at, words: { title: updates.map(updateTold).join(" "),
    text: network ? "If this network got better or worse from here, the change may be the reason."
      : `${through ? "This device reports through it. " : ""}If this device got better or worse from here, the ${what} may be the reason.` },
  node: svg("line", { class: "updateline", x1: at, y1: 18, x2: at, y2: 190, stroke: UPDATE_COLOUR, "stroke-width": 2,
    ...(own ? {} : { "stroke-dasharray": "5 4" }) }) };
};
// The line where a device's router changed (rule DEV-21): teal and dotted.
// It is placed where the change was seen, which can be days after it.
const MOVE_COLOUR = "var(--teal-color, #009688)";
const moveTold = (m) => `Its router changed from ${m.from.name} to ${m.to.name}.`;
const moveSeen = (m) => `Seen ${moment(m.at)}. At the reading before, ${moment(m.after)}, it had not.`;
const moveMark = (move, at) => ({ x: at, words: { title: moveTold(move), text: moveSeen(move) },
  node: svg("line", { class: "moveline", x1: at, y1: 18, x2: at, y2: 190, stroke: MOVE_COLOUR, "stroke-width": 2.5, "stroke-dasharray": "2 4", "stroke-linecap": "round" }) });
// A hop's strength: its number and its word, red where it is weak.
// A picture for each type of device (rule DEV-21). The shapes are from
// Material Design Icons, the set Home Assistant draws with: copyright
// Pictogrammers, Apache License 2.0, https://pictogrammers.com/docs/general/license/
const TYPE_PICTURES = {
  "Camera": "M6.03 12.03L8.03 15.5L5.5 18.68L2 12.62L6.03 12.03M17 18V15.29C17.88 14.9 18.5 14.03 18.5 13C18.5 12.43 18.3 11.9 17.97 11.5L19.94 10.35C20.95 9.76 21.3 8.47 20.71 7.46L19.33 5.06C18.74 4.05 17.45 3.7 16.44 4.28L8.31 9C7.36 9.53 7.03 10.75 7.58 11.71L9.08 14.31C9.63 15.26 10.86 15.59 11.81 15.04L13.69 13.96C13.94 14.55 14.41 15.03 15 15.29V18C15 19.1 15.9 20 17 20H22V18H17Z",
  "Voice Assistant": "M8,7A2,2 0 0,1 10,9V14A2,2 0 0,1 8,16A2,2 0 0,1 6,14V9A2,2 0 0,1 8,7M14,14C14,16.97 11.84,19.44 9,19.92V22H7V19.92C4.16,19.44 2,16.97 2,14H4A4,4 0 0,0 8,18A4,4 0 0,0 12,14H14M21.41,9.41L17.17,13.66L18.18,10H14A2,2 0 0,1 12,8V4A2,2 0 0,1 14,2H20A2,2 0 0,1 22,4V8C22,8.55 21.78,9.05 21.41,9.41Z",
  "Cover": "M3 4H21V8H19V20H17V8H7V20H5V8H3V4M8 9H16V11H8V9M8 12H16V14H8V12M8 15H16V17H8V15M8 18H16V20H8V18Z",
  "Leak Sensor": "M10 3.25C10 3.25 16 10 16 14C16 17.31 13.31 20 10 20S4 17.31 4 14C4 10 10 3.25 10 3.25M20 7V13H18V7H20M18 17H20V15H18V17Z",
  "Door/Window Sensor": "M12,3C10.89,3 10,3.89 10,5H3V19H2V21H22V19H21V5C21,3.89 20.11,3 19,3H12M12,5H19V19H12V5M5,11H7V13H5V11Z",
  "Vibration Sensor": "M16,19H8V5H16M16.5,3H7.5A1.5,1.5 0 0,0 6,4.5V19.5A1.5,1.5 0 0,0 7.5,21H16.5A1.5,1.5 0 0,0 18,19.5V4.5A1.5,1.5 0 0,0 16.5,3M19,17H21V7H19M22,9V15H24V9M3,17H5V7H3M0,15H2V9H0V15Z",
  "Motion Sensor": "M10,0.2C9,0.2 8.2,1 8.2,2C8.2,3 9,3.8 10,3.8C11,3.8 11.8,3 11.8,2C11.8,1 11,0.2 10,0.2M15.67,1A7.33,7.33 0 0,0 23,8.33V7A6,6 0 0,1 17,1H15.67M18.33,1C18.33,3.58 20.42,5.67 23,5.67V4.33C21.16,4.33 19.67,2.84 19.67,1H18.33M21,1A2,2 0 0,0 23,3V1H21M7.92,4.03C7.75,4.03 7.58,4.06 7.42,4.11L2,5.8V11H3.8V7.33L5.91,6.67L2,22H3.8L6.67,13.89L9,17V22H10.8V15.59L8.31,11.05L9.04,8.18L10.12,10H15V8.2H11.38L9.38,4.87C9.08,4.37 8.54,4.03 7.92,4.03Z",
  "Presence Sensor": "M21,9H15V22H13V16H11V22H9V9H3V7H21M12,2A2,2 0 0,1 14,4A2,2 0 0,1 12,6C10.89,6 10,5.1 10,4C10,2.89 10.89,2 12,2Z",
  "Smoke Alarm": "M12,18A6,6 0 0,0 18,12C18,8.68 15.31,6 12,6C8.68,6 6,8.68 6,12A6,6 0 0,0 12,18M19,3A2,2 0 0,1 21,5V19A2,2 0 0,1 19,21H5C3.89,21 3,20.1 3,19V5C3,3.89 3.89,3 5,3H19M8,12A4,4 0 0,1 12,8A4,4 0 0,1 16,12A4,4 0 0,1 12,16A4,4 0 0,1 8,12Z",
  "CO Alarm": "M8 7C6.9 7 6 7.9 6 9V15C6 16.11 6.9 17 8 17H11V15H8V9H11V7H8M14 7C12.9 7 12 7.9 12 9V15C12 16.11 12.9 17 14 17H16C17.11 17 18 16.11 18 15V9C18 7.9 17.11 7 16 7H14M14 9H16V15H14V9",
  "Switch": "M8 6V18H16V6H8M14 10H10V8H14V10M19.4 1.6C19 1.2 18.5 1 18 1H6C5.5 1 5 1.2 4.6 1.6C4.2 2 4 2.5 4 3V21C4 21.5 4.2 22 4.6 22.4C5 22.8 5.5 23 6 23H18C18.5 23 19 22.8 19.4 22.4C19.8 22 20 21.5 20 21V3C20 2.5 19.8 2 19.4 1.6M18 21H6V3H18V21Z",
  "Plug": "M8,7H10V12H8V7M4.22,2H19.78C21,2 22,3 22,4.22V19.78A2.22,2.22 0 0,1 19.78,22H4.22C3,22 2,21 2,19.78V4.22A2.22,2.22 0 0,1 4.22,2M12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20A8,8 0 0,0 20,12A8,8 0 0,0 12,4M14,7.5H16V11.5H14V7.5M10.5,16.25A1.5,1.5 0 0,1 12,14.75A1.5,1.5 0 0,1 13.5,16.25V17H10.5V16.25Z",
  "Soil Sensor": "M2,22V20C2,20 7,18 12,18C17,18 22,20 22,20V22H2M11.3,9.1C10.1,5.2 4,6.1 4,6.1C4,6.1 4.2,13.9 9.9,12.7C9.5,9.8 8,9 8,9C10.8,9 11,12.4 11,12.4V17C11.3,17 11.7,17 12,17C12.3,17 12.7,17 13,17V12.8C13,12.8 13,8.9 16,7.9C16,7.9 14,10.9 14,12.9C21,13.6 21,4 21,4C21,4 12.1,3 11.3,9.1Z",
  "Temperature Sensor": "M15 13V5A3 3 0 0 0 9 5V13A5 5 0 1 0 15 13M12 4A1 1 0 0 1 13 5V8H11V5A1 1 0 0 1 12 4Z",
  "Button": "M13 5C15.21 5 17 6.79 17 9C17 10.5 16.2 11.77 15 12.46V11.24C15.61 10.69 16 9.89 16 9C16 7.34 14.66 6 13 6S10 7.34 10 9C10 9.89 10.39 10.69 11 11.24V12.46C9.8 11.77 9 10.5 9 9C9 6.79 10.79 5 13 5M20 20.5C19.97 21.32 19.32 21.97 18.5 22H13C12.62 22 12.26 21.85 12 21.57L8 17.37L8.74 16.6C8.93 16.39 9.2 16.28 9.5 16.28H9.7L12 18V9C12 8.45 12.45 8 13 8S14 8.45 14 9V13.47L15.21 13.6L19.15 15.79C19.68 16.03 20 16.56 20 17.14V20.5M20 2H4C2.9 2 2 2.9 2 4V12C2 13.11 2.9 14 4 14H8V12L4 12L4 4H20L20 12H18V14H20V13.96L20.04 14C21.13 14 22 13.09 22 12V4C22 2.9 21.11 2 20 2Z",
  "Printer": "M18,3H6V7H18M19,12A1,1 0 0,1 18,11A1,1 0 0,1 19,10A1,1 0 0,1 20,11A1,1 0 0,1 19,12M16,19H8V14H16M19,8H5A3,3 0 0,0 2,11V17H6V21H18V17H22V11A3,3 0 0,0 19,8Z",
  "Dashboard": "M19,18H5V6H19M21,4H3C1.89,4 1,4.89 1,6V18A2,2 0 0,0 3,20H21A2,2 0 0,0 23,18V6C23,4.89 22.1,4 21,4M7,8H13V13H7V8M14,8H17V10H14V8M17,11V16H14V11H17M7,14H13V16H7V14Z",
  "Plant Waterer": "M18.5 7.47C17.76 8.2 17.57 9.25 17.92 10.15L15 13.07V11C15 10.45 14.55 10 14 10H12.97C13 9.83 13 9.67 13 9.5C13 6.46 10.54 4 7.5 4S2 6.46 2 9.5C2 11.21 2.78 12.73 4 13.74V20C4 20.55 4.45 21 5 21H14C14.55 21 15 20.55 15 20V15.89L19.33 11.56C20.23 11.91 21.28 11.73 22 11L18.5 7.47M4.05 10C4.03 9.83 4 9.67 4 9.5C4 7.57 5.57 6 7.5 6S11 7.57 11 9.5C11 9.67 10.97 9.83 10.95 10H4.05Z",
  "Multi Sensor": "M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,4A8,8 0 0,1 20,12C20,14.4 19,16.5 17.3,18C15.9,16.7 14,16 12,16C10,16 8.2,16.7 6.7,18C5,16.5 4,14.4 4,12A8,8 0 0,1 12,4M14,5.89C13.62,5.9 13.26,6.15 13.1,6.54L11.81,9.77L11.71,10C11,10.13 10.41,10.6 10.14,11.26C9.73,12.29 10.23,13.45 11.26,13.86C12.29,14.27 13.45,13.77 13.86,12.74C14.12,12.08 14,11.32 13.57,10.76L13.67,10.5L14.96,7.29L14.97,7.26C15.17,6.75 14.92,6.17 14.41,5.96C14.28,5.91 14.15,5.89 14,5.89M10,6A1,1 0 0,0 9,7A1,1 0 0,0 10,8A1,1 0 0,0 11,7A1,1 0 0,0 10,6M7,9A1,1 0 0,0 6,10A1,1 0 0,0 7,11A1,1 0 0,0 8,10A1,1 0 0,0 7,9M17,9A1,1 0 0,0 16,10A1,1 0 0,0 17,11A1,1 0 0,0 18,10A1,1 0 0,0 17,9Z",
  "Lock": "M12,17A2,2 0 0,0 14,15C14,13.89 13.1,13 12,13A2,2 0 0,0 10,15A2,2 0 0,0 12,17M18,8A2,2 0 0,1 20,10V20A2,2 0 0,1 18,22H6A2,2 0 0,1 4,20V10C4,8.89 4.9,8 6,8H7V6A5,5 0 0,1 12,1A5,5 0 0,1 17,6V8H18M12,3A3,3 0 0,0 9,6V8H15V6A3,3 0 0,0 12,3Z",
  "Thermostat": "M16.95,16.95L14.83,14.83C15.55,14.1 16,13.1 16,12C16,11.26 15.79,10.57 15.43,10L17.6,7.81C18.5,9 19,10.43 19,12C19,13.93 18.22,15.68 16.95,16.95M12,5C13.57,5 15,5.5 16.19,6.4L14,8.56C13.43,8.21 12.74,8 12,8A4,4 0 0,0 8,12C8,13.1 8.45,14.1 9.17,14.83L7.05,16.95C5.78,15.68 5,13.93 5,12A7,7 0 0,1 12,5M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12C22,6.47 17.5,2 12,2Z",
  "Valve": "M22 13V21H20V19H16.58C15.81 20.76 14.05 22 12 22S8.19 20.76 7.42 19H4V21H2V13H4V15H7.43C7.93 13.85 8.85 12.93 10 12.42V11H8V9H16V11H14V12.42C15.15 12.93 16.07 13.85 16.57 15H20V13H22M17 2H7C6.45 2 6 2.45 6 3S6.45 4 7 4H10V5H11V8H13V5H14V4H17C17.55 4 18 3.55 18 3S17.55 2 17 2Z",
  "Siren": "M12,8H4A2,2 0 0,0 2,10V14A2,2 0 0,0 4,16H5V20A1,1 0 0,0 6,21H8A1,1 0 0,0 9,20V16H12L17,20V4L12,8M21.5,12C21.5,13.71 20.54,15.26 19,16V8C20.53,8.75 21.5,10.3 21.5,12Z",
  "Fan": "M12,11A1,1 0 0,0 11,12A1,1 0 0,0 12,13A1,1 0 0,0 13,12A1,1 0 0,0 12,11M12.5,2C17,2 17.11,5.57 14.75,6.75C13.76,7.24 13.32,8.29 13.13,9.22C13.61,9.42 14.03,9.73 14.35,10.13C18.05,8.13 22.03,8.92 22.03,12.5C22.03,17 18.46,17.1 17.28,14.73C16.78,13.74 15.72,13.3 14.79,13.11C14.59,13.59 14.28,14 13.88,14.34C15.87,18.03 15.08,22 11.5,22C7,22 6.91,18.42 9.27,17.24C10.25,16.75 10.69,15.71 10.89,14.79C10.4,14.59 9.97,14.27 9.65,13.87C5.96,15.85 2,15.07 2,11.5C2,7 5.56,6.89 6.74,9.26C7.24,10.25 8.29,10.68 9.22,10.87C9.41,10.39 9.73,9.97 10.14,9.65C8.15,5.96 8.94,2 12.5,2Z",
  "Light": "M12,2A7,7 0 0,0 5,9C5,11.38 6.19,13.47 8,14.74V17A1,1 0 0,0 9,18H15A1,1 0 0,0 16,17V14.74C17.81,13.47 19,11.38 19,9A7,7 0 0,0 12,2M9,21A1,1 0 0,0 10,22H14A1,1 0 0,0 15,21V20H9V21Z",
  "Bluetooth Proxy": "M14.88,16.29L13,18.17V14.41M13,5.83L14.88,7.71L13,9.58M17.71,7.71L12,2H11V9.58L6.41,5L5,6.41L10.59,12L5,17.58L6.41,19L11,14.41V22H12L17.71,16.29L13.41,12L17.71,7.71Z",
  "ESPHome Device": "M6,4H18V5H21V7H18V9H21V11H18V13H21V15H18V17H21V19H18V20H6V19H3V17H6V15H3V13H6V11H3V9H6V7H3V5H6V4M11,15V18H12V15H11M13,15V18H14V15H13M15,15V18H16V15H15Z",
  "Appliance": "M14.83,11.17C16.39,12.73 16.39,15.27 14.83,16.83C13.27,18.39 10.73,18.39 9.17,16.83L14.83,11.17M6,2H18A2,2 0 0,1 20,4V20A2,2 0 0,1 18,22H6A2,2 0 0,1 4,20V4A2,2 0 0,1 6,2M7,4A1,1 0 0,0 6,5A1,1 0 0,0 7,6A1,1 0 0,0 8,5A1,1 0 0,0 7,4M10,4A1,1 0 0,0 9,5A1,1 0 0,0 10,6A1,1 0 0,0 11,5A1,1 0 0,0 10,4M12,8A6,6 0 0,0 6,14A6,6 0 0,0 12,20A6,6 0 0,0 18,14A6,6 0 0,0 12,8Z",
  "IR Remote": "M12,0C8.96,0 6.21,1.23 4.22,3.22L5.63,4.63C7.26,3 9.5,2 12,2C14.5,2 16.74,3 18.36,4.64L19.77,3.23C17.79,1.23 15.04,0 12,0M7.05,6.05L8.46,7.46C9.37,6.56 10.62,6 12,6C13.38,6 14.63,6.56 15.54,7.46L16.95,6.05C15.68,4.78 13.93,4 12,4C10.07,4 8.32,4.78 7.05,6.05M12,15A2,2 0 0,1 10,13A2,2 0 0,1 12,11A2,2 0 0,1 14,13A2,2 0 0,1 12,15M15,9H9A1,1 0 0,0 8,10V22A1,1 0 0,0 9,23H15A1,1 0 0,0 16,22V10A1,1 0 0,0 15,9Z",
  "Router": "M5 9C3.9 9 3 9.9 3 11V15C3 16.11 3.9 17 5 17H11V19H10C9.45 19 9 19.45 9 20H2V22H9C9 22.55 9.45 23 10 23H14C14.55 23 15 22.55 15 22H22V20H15C15 19.45 14.55 19 14 19H13V17H19C20.11 17 21 16.11 21 15V11C21 9.9 20.11 9 19 9H5M6 12H8V14H6V12M9.5 12H11.5V14H9.5V12M13 12H15V14H13V12Z",
  "NAS": "M4,5C2.89,5 2,5.89 2,7V17C2,18.11 2.89,19 4,19H20C21.11,19 22,18.11 22,17V7C22,5.89 21.11,5 20,5H4M4.5,7A1,1 0 0,1 5.5,8A1,1 0 0,1 4.5,9A1,1 0 0,1 3.5,8A1,1 0 0,1 4.5,7M7,7H20V17H7V7M8,8V16H11V8H8M12,8V16H15V8H12M16,8V16H19V8H16M9,9H10V10H9V9M13,9H14V10H13V9M17,9H18V10H17V9Z",
  "UPS": "M16.67,4H15V2H9V4H7.33A1.33,1.33 0 0,0 6,5.33V20.66C6,21.4 6.6,22 7.33,22H16.66C17.4,22 18,21.4 18,20.67V5.33C18,4.6 17.4,4 16.67,4M11,20V14.5H9L13,7V12.5H15",
  "Vacuum": "M12,2C14.65,2 17.19,3.06 19.07,4.93L17.65,6.35C16.15,4.85 14.12,4 12,4C9.88,4 7.84,4.84 6.35,6.35L4.93,4.93C6.81,3.06 9.35,2 12,2M3.66,6.5L5.11,7.94C4.39,9.17 4,10.57 4,12A8,8 0 0,0 12,20A8,8 0 0,0 20,12C20,10.57 19.61,9.17 18.88,7.94L20.34,6.5C21.42,8.12 22,10.04 22,12A10,10 0 0,1 12,22A10,10 0 0,1 2,12C2,10.04 2.58,8.12 3.66,6.5M12,6A6,6 0 0,1 18,12C18,13.59 17.37,15.12 16.24,16.24L14.83,14.83C14.08,15.58 13.06,16 12,16C10.94,16 9.92,15.58 9.17,14.83L7.76,16.24C6.63,15.12 6,13.59 6,12A6,6 0 0,1 12,6M12,8A1,1 0 0,0 11,9A1,1 0 0,0 12,10A1,1 0 0,0 13,9A1,1 0 0,0 12,8Z",
  "Hub": "M8.4 18.2C8.8 18.7 9 19.3 9 20C9 21.7 7.7 23 6 23S3 21.7 3 20 4.3 17 6 17C6.4 17 6.8 17.1 7.2 17.3L8.6 15.5C7.7 14.5 7.3 13.1 7.5 11.8L5.5 11.1C5 11.9 4.1 12.5 3 12.5C1.3 12.5 0 11.2 0 9.5S1.3 6.5 3 6.5 6 7.8 6 9.5V9.7L8 10.4C8.6 9.2 9.8 8.3 11.2 8.1V5.9C10 5.6 9 4.4 9 3C9 1.3 10.3 0 12 0S15 1.3 15 3C15 4.4 14 5.6 12.8 5.9V8.1C14.2 8.3 15.4 9.2 16 10.4L18 9.7V9.5C18 7.8 19.3 6.5 21 6.5S24 7.8 24 9.5 22.7 12.5 21 12.5C19.9 12.5 19 11.9 18.5 11.1L16.5 11.8C16.7 13.1 16.3 14.5 15.4 15.5L16.8 17.3C17.2 17.1 17.6 17 18 17C19.7 17 21 18.3 21 20S19.7 23 18 23 15 21.7 15 20C15 19.3 15.2 18.7 15.6 18.2L14.2 16.4C12.8 17.2 11.2 17.2 9.8 16.4L8.4 18.2Z",
  "home": "M20.2,5.9L21,5.1C19.6,3.7 17.8,3 16,3C14.2,3 12.4,3.7 11,5.1L11.8,5.9C13,4.8 14.5,4.2 16,4.2C17.5,4.2 19,4.8 20.2,5.9M19.3,6.7C18.4,5.8 17.2,5.3 16,5.3C14.8,5.3 13.6,5.8 12.7,6.7L13.5,7.5C14.2,6.8 15.1,6.5 16,6.5C16.9,6.5 17.8,6.8 18.5,7.5L19.3,6.7M19,13H17V9H15V13H5A2,2 0 0,0 3,15V19A2,2 0 0,0 5,21H19A2,2 0 0,0 21,19V15A2,2 0 0,0 19,13M8,18H6V16H8V18M11.5,18H9.5V16H11.5V18M15,18H13V16H15V18Z",
  "repeater": "M4.93,4.93C3.12,6.74 2,9.24 2,12C2,14.76 3.12,17.26 4.93,19.07L6.34,17.66C4.89,16.22 4,14.22 4,12C4,9.79 4.89,7.78 6.34,6.34L4.93,4.93M19.07,4.93L17.66,6.34C19.11,7.78 20,9.79 20,12C20,14.22 19.11,16.22 17.66,17.66L19.07,19.07C20.88,17.26 22,14.76 22,12C22,9.24 20.88,6.74 19.07,4.93M7.76,7.76C6.67,8.85 6,10.35 6,12C6,13.65 6.67,15.15 7.76,16.24L9.17,14.83C8.45,14.11 8,13.11 8,12C8,10.89 8.45,9.89 9.17,9.17L7.76,7.76M16.24,7.76L14.83,9.17C15.55,9.89 16,10.89 16,12C16,13.11 15.55,14.11 14.83,14.83L16.24,16.24C17.33,15.15 18,13.65 18,12C18,10.35 17.33,8.85 16.24,7.76M12,10A2,2 0 0,0 10,12A2,2 0 0,0 12,14A2,2 0 0,0 14,12A2,2 0 0,0 12,10Z",
  "other": "M21,16.5C21,16.88 20.79,17.21 20.47,17.38L12.57,21.82C12.41,21.94 12.21,22 12,22C11.79,22 11.59,21.94 11.43,21.82L3.53,17.38C3.21,17.21 3,16.88 3,16.5V7.5C3,7.12 3.21,6.79 3.53,6.62L11.43,2.18C11.59,2.06 11.79,2 12,2C12.21,2 12.41,2.06 12.57,2.18L20.47,6.62C20.79,6.79 21,7.12 21,7.5V16.5M12,4.15L6.04,7.5L12,10.85L17.96,7.5L12,4.15M5,15.91L11,19.29V12.58L5,9.21V15.91M19,15.91V9.21L13,12.58V19.29L19,15.91Z",
  "none": "M11,18H13V16H11V18M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,6A4,4 0 0,0 8,10H10A2,2 0 0,1 12,8A2,2 0 0,1 14,10C14,12 11,11.75 11,15H13C13,12.75 16,12.5 16,10A4,4 0 0,0 12,6Z",
};
const PICTURE_OF = {
  "Zigbee Coordinator (Zigbee2MQTT)": "home", "Zigbee Coordinator (ZHA)": "home", "Z-Wave Controller": "home",
  "Thread Border Router": "home", "Matter Bridge": "home", "Zigbee Router": "repeater", "Z-Wave Repeater": "repeater", "Thread Router": "repeater",
};
const typePicture = (type) => TYPE_PICTURES[PICTURE_OF[type] || type] || TYPE_PICTURES[type ? "other" : "none"];
// This many times in the picture's seven days is often.
const REJOINED_OFTEN = 10;
const strengthText = (hop, unit) => (hop.strength === null || hop.strength === undefined ? null
  : el("span", { class: "small", style: `white-space:nowrap${hop.word === "weak" ? `;color:${MISSED_COLOUR}` : ""}` }, `${hop.word}, ${hop.strength}${unit === "dBm" ? " dBm" : ""}`));
const todayTold = (today, now) => ({ title: "Today.", text: today
  ? `High ${levelText(today.high)}, low ${levelText(today.low)}${typeof now === "number" ? `, now ${levelText(now)}` : ""}.`
  : typeof now === "number" ? `Now ${levelText(now)}.` : "" });
const lowLineTold = (threshold) => ({ title: `Low battery threshold, ${threshold}%.`,
  text: "Device Sentinel reports this battery as low when it drops to this line." });
// The usual bounce around the smoothed line (rule BAT-17): at each day,
// the 10th to the 90th percentile of the readings' distance from the
// line, weighted the same way, fifteen days either side. Returns
// [index, low, high].
const bounceBand = (points, smooth) => {
  const fit = new Map(smooth);
  const away = points.map(([j, v]) => [j, v - fit.get(j)]);
  const quantile = (pairs, p) => {
    const sorted = pairs.slice().sort((a, b) => a[0] - b[0]);
    const total = sorted.reduce((sum, [, w]) => sum + w, 0);
    let seen = 0;
    for (const [r, w] of sorted) {
      seen += w;
      if (seen >= p * total) return r;
    }
    return sorted[sorted.length - 1][0];
  };
  return smooth.map(([i, centre]) => {
    const near = [];
    for (const [j, r] of away) {
      const d = Math.abs(j - i) / 15;
      if (d < 1) near.push([r, (1 - d * d * d) ** 3]);
    }
    return [i, centre + quantile(near, 0.1), centre + quantile(near, 0.9)];
  });
};
// A lithium cell's level holds near full until its end (rule BAT-16): said
// whenever the cell is not falling, so a steady reading is not taken
// for a healthy one.
// Named "3 V lithium cell", the one name the dashboard uses (rule BAT-16).
const lithiumWords = () => "This 3 V lithium cell holds its level near full for most of its life and falls quickly at the end, "
  + "so a steady reading says little about how long it has left.";
// The others of its model, as context and never as a time left: the
// slowest and fastest of them, sent only when two or more have a
// weekly fall (rule BAT-16).
const modelPaceRange = (pace) => (pace && typeof pace.pace_low === "number" && typeof pace.pace_high === "number"
  ? (levelNumber(pace.pace_low) === levelNumber(pace.pace_high) ? levelNumber(pace.pace_low)
    : `${levelNumber(pace.pace_low)} to ${levelNumber(pace.pace_high)}`)
  : "");
// "1 point", not "1 points"; a range that rounds to nothing reads
// "almost nothing".
const modelPaceWords = (pace) => {
  const range = modelPaceRange(pace);
  if (!range) return "";
  const high = levelNumber(pace.pace_high);
  if (high === "0") return "Others of this model lose almost nothing a week.";
  const said = levelNumber(pace.pace_low) === "0" && range !== high ? `up to ${high}` : range;
  return `Others of this model lose ${said} ${said === "1" || said === "up to 1" ? "point" : "points"} a week.`;
};
// The GitHub forms the What's New tab fills (rule DASH-21), field by
// field in each form's own order, by the form's own field ids. Kinds:
// title (the issue's title), line and text (boxes), choice (the form's
// dropdown, its options copied from the form), study (the Hardware to
// Study switches), diagnostics (the download from Settings), files
// (Device Sentinel's own files, each downloaded on its own press) and
// versions (filled in, shown read-only). Checked against the forms.
const WN_FORMS = {
  "problem": {
    "label": "Report a problem", "path": "issues/new", "template": "bug_report.yml",
    "button": "Download diagnostics and open GitHub",
    "fields": [
      { "id": "title", "kind": "title", "label": "Title", "help": "A few words: what went wrong.", "required": true },
      { "id": "what-happened", "kind": "text", "label": "What happened", "help": "What did Device Sentinel do, and what did you expect instead?", "required": true },
      { "id": "diagnostics", "kind": "diagnostics", "label": "Diagnostics download", "required": true },
      { "id": "reports", "kind": "files", "label": "Diagnostic files", "help": "Helpful if the problem is about rhythms, freeze windows, or what is watched.", "files": ["device_telemetry.md", "classification.md"] },
      { "id": "versions", "kind": "versions", "label": "Versions", "required": true }
    ]
  },
  "feature": {
    "label": "Suggest a feature", "path": "issues/new", "template": "feature_request.yml",
    "button": "Open GitHub",
    "fields": [
      { "id": "title", "kind": "title", "label": "Title", "help": "A few words: what you would like.", "required": true },
      { "id": "problem", "kind": "text", "label": "The problem it solves", "help": "What real situation in your home does this address?", "required": true },
      { "id": "proposal", "kind": "text", "label": "What you propose", "required": true }
    ]
  },
  "contribute": {
    "label": "Contribute my house's data", "path": "issues/new", "template": "contribution.yml",
    "button": "Download diagnostics and open GitHub", "title_from": "hardware", "title_prefix": "Extended Diagnostics: ",
    "fields": [
      { "id": "hardware", "kind": "line", "label": "Integration, hub or device", "help": "Name it the way Home Assistant does.", "required": true },
      { "id": "what-tested", "kind": "text", "label": "What you tested, and when", "help": "Each test with its times. Say your time zone once.", "required": true },
      { "id": "extended-diagnostics", "kind": "study", "label": "Extended Diagnostics" },
      { "id": "diagnostics", "kind": "diagnostics", "label": "Diagnostics download", "required": true },
      { "id": "probe-log", "kind": "files", "label": "Probe log", "help": "Written while hardware is studied.", "files": ["stack_probe.md", "stack_probe.md.1", "stack_probe.md.2", "stack_probe.md.3"] },
      { "id": "versions", "kind": "versions", "label": "Versions", "required": true },
      { "id": "anything-else", "kind": "text", "label": "Anything else", "help": "What you'd like Device Sentinel to do with this hardware, or anything odd you noticed." }
    ]
  },
  "question": {
    "label": "Ask a question", "path": "discussions/new", "category": "q-a",
    "button": "Open GitHub Discussions",
    "fields": [
      { "id": "title", "kind": "title", "label": "Your question", "required": true },
      { "id": "body", "kind": "text", "label": "More detail" }
    ]
  }
};
// end WN_FORMS
// The longest web address GitHub takes, near enough; past it the longest
// box is shortened and the person told (rule DASH-21).
const WN_LIMIT = 8000;
// A GitHub address filled in from the page: each value by its field's id.
function wnLink(base, values) {
  const url = new URL(base);
  for (const [key, value] of Object.entries(values)) url.searchParams.set(key, value);
  let shortened = false;
  while (url.href.length > WN_LIMIT) {
    const [key, value] = Object.entries(values).sort((a, b) => b[1].length - a[1].length)[0];
    if (!value) break;
    values[key] = value.slice(0, Math.max(0, value.length - Math.ceil((url.href.length - WN_LIMIT) / 3) - 20));
    url.searchParams.set(key, values[key]);
    shortened = true;
  }
  return { href: url.href, shortened };
}
// A file size in plain words.
function wnSize(bytes) {
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
const BUILT = new Set(["Daily Brief", "Battery Trends", "Signal Trends", "Integrations", "Networks", "Devices", "Recommendations", "What's New"]);
const PROBLEM_FILTERS = [
  ["all", "All"],
  ["open", "Open"],
  ["acknowledged", "Acknowledged"],
];
const SETTINGS_PATH = "/config/integrations/integration/device_sentinel";
// Each mute, the words for it, and the settings section that holds it.
const MUTE_SOURCES = [
  ["everything", "Everything", "Exclusions and Muting"],
  ["freeze", "Freeze", "Freeze and Unavailable Detection"],
  // By label or device, never integration (rule MUTE-06).
  ["unavailable", "Unavailable", "Freeze and Unavailable Detection"],
  ["battery", "Battery", "Low Battery"],
  ["signal", "Signal", "Signal Strength"],
];
const INTEGRATION_FILTERS = [
  ["all", "All"],
  ["watched", "Watched"],
  ["recommended", "Recommended"],
  ["trouble", "Trouble"],
  ["excluded", "Excluded"],
  ["muted", "Muted"],
];
// What each standing means, on the words under an integration's name
// when hovered.
const STANDING_MEANING = {
  service: "Its devices report themselves as services, so there is nothing to watch.",
  no_hardware: "An add-on with no hardware of its own. It puts its entities on devices other integrations own, as Battery Notes does, and they never count as the device reporting.",
  helper: "A Home Assistant helper you linked to a device. Its entities never count as the device reporting.",
  notices_only: "Its devices have nothing switched on that can report.",
};
// An integration's trouble, each kind in the Problem List's words, worst first.
const TROUBLE_WORDS = [
  ["unavailable", "unavailable"],
  ["frozen", "frozen"],
  ["unknown", "unknown"],
  ["never_reported", "never reported"],
  ["low_battery", "battery low"],
  ["falling_battery", "battery falling"],
  ["railed_signal", "signal railed"],
];
// The Devices tab's chips (rule DASH-12): it opens on Watched; Set
// aside is Advanced's.
const DEVICE_FILTERS = [
  ["all", "Watched"],
  ["problem", "With a problem"],
  ["muted", "Muted"],
  ["excluded", "Excluded"],
  ["aside", "Set aside"],
];
// A network page's problem groups, in its tiles' order, and their words
// (rule DASH-17). The first four always show; the others when counted.
const NETWORK_GROUPS = [
  ["frozen", "Frozen"],
  ["unavailable", "Unavailable"],
  ["battery", "Battery"],
  ["signal", "Signal railed"],
  ["never_reported", "Never reported"],
];
// How each group reads in a row's brackets, "(1 frozen, 2 never reported)",
// and in the Devices tab's "Showing" line.
const NETWORK_GROUP_BRACKET = { frozen: "frozen", unavailable: "unavailable", battery: "battery",
  signal: "signal railed", never_reported: "never reported" };
const NETWORK_GROUP_SHOWING = { frozen: "that are frozen", unavailable: "that are unavailable",
  battery: "with a battery problem", signal: "with a railed signal", never_reported: "that never reported" };
const NETWORK_COLOURS = {
  ok: "var(--success-color, #43a047)",
  pairing: "var(--warning-color, #ffa600)",
  warn: "var(--warning-color, #ffa600)",
  down: "var(--error-color, #db4437)",
};
// Where a network's own settings live in Home Assistant.
const NETWORK_INTEGRATION = { z2m: "mqtt", zha: "zha", zwave_js: "zwave_js", matter: "matter", mqtt: "mqtt" };
// A network's own page in Home Assistant, and the app (add-on) whose
// panel in the sidebar runs it, found by its name (rule DASH-17).
const NETWORK_PAGES = {
  zha: ["Open ZHA", "/config/zha/dashboard"],
  zwave_js: ["Open Z-Wave JS", "/config/zwave_js/dashboard"],
  matter: ["Open Matter", "/config/matter/dashboard"],
};
const NETWORK_APPS = {
  z2m: ["Open Zigbee2MQTT", ["zigbee2mqtt"]],
  zwave_js: ["Open Z-Wave JS UI", ["zwavejs2mqtt", "zwave-js-ui", "zwave_js_ui"]],
};
// The Area filter's choice for a device with no area (rule DASH-12).
const NO_AREA = "\u0000no area";
const RANGES = [["all", "All"], [360, "360 Days"], [180, "180 Days"], [90, "90 Days"], [30, "30 Days"], [14, "14 Days"]];
// Unavailable's colour, and the bar's colour past a device's rhythm
// while it is not yet called frozen (rule DASH-08).
const UNAVAILABLE_COLOUR = "#8a8a8a";
const OVERDUE_COLOUR = "var(--warning-color, #ffa600)";
const STATUS_WORDS = {
  reporting: ["Reporting", "var(--success-color, #43a047)"],
  frozen: ["Frozen", "var(--error-color, #db4437)"],
  // Gray, apart from frozen's red: Home Assistant says the device is
  // gone, which is not a freeze (rule DASH-08).
  unavailable: ["Unavailable", UNAVAILABLE_COLOUR],
  // A device with short drop-outs (rule SIG-17): a signal problem, in
  // the warning colour, since it reports between its drops.
  short_drop_outs: ["Short drop-outs", "var(--warning-color, #ffa600)"],
  unknown: ["Unknown", "var(--warning-color, #ffa600)"],
  never_reported: ["Never reported", "var(--error-color, #db4437)"],
  // Nobody is watching it, so there is no verdict to give (rule WATCH-03).
  set_aside: ["Set aside", "var(--disabled-text-color, #888)"],
};
const LIVE_SECONDS = 60;
// Two presses of Refresh this close keep the page live; while live the
// page reads again at most this often (rule DASH-02), as Latency
// Sentinel's does.
const KEEP_LIVE_DOUBLE_PRESS_MS = 500;
const KEEP_LIVE_EVERY_MS = 5000;
const PANEL_ELEMENT = "device-sentinel-panel";
const UPDATED_EVENT = "device-sentinel-updated";
// The hash in the address this copy was loaded from, read from
// where the browser says this code is running. A browser that names no
// such address leaves it to the first reply from the server, which comes
// a moment after the file was served.
const PANEL_FILE = (() => {
  try {
    const found = /\/device_sentinel_panel\/panel\.([0-9a-f]{12})\.js/.exec(String(new Error().stack || ""));
    return found ? found[1] : null;
  } catch (err) {
    return null;
  }
})();
let panelLoadedFrom = PANEL_FILE;
// The print view: dark text on white whatever the theme, the same
// colour names the page draws with, and nothing that only works on a
// screen. A browser's print dialog offers "Save as PDF" as well as a
// printer, so this is also how a page is saved.
const PRINT_STYLE = `
  :root { --primary-background-color: #ffffff; --card-background-color: #ffffff;
    --secondary-background-color: #f2f2f2; --primary-text-color: #1a1a19; --secondary-text-color: #5f5e5a;
    --divider-color: #d3d1c7; --primary-color: #1e6fb8; --text-primary-color: #ffffff;
    --success-color: #2e7d32; --warning-color: #c77700; --error-color: #c62828; --info-color: #4f7cac;
    --disabled-text-color: #9e9e9e; color-scheme: light; }
  /* Backgrounds are dropped from a printout unless the page asks for
     them, which would lose the rhythm bars, the status bar and the
     chips. */
  * { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  html, body { background: #ffffff; color: #1a1a19; margin: 0; }
  body { font-family: Roboto, "Helvetica Neue", Arial, sans-serif; font-size: 12px; padding: 16px; }
  .pane.devpage { font-size: 12px; }
  .printhead { border-bottom: 1px solid #d3d1c7; margin-bottom: 12px; padding-bottom: 8px; }
  .printhead h1 { margin: 0; font-size: 18px; font-weight: 500; }
  .printhead p { margin: 4px 0 0; color: #5f5e5a; }
  button.chip[aria-expanded], .sort::after { display: none; }
  button { border: 0; background: none; color: inherit; font: inherit; padding: 0; }
  button.chip { border: 1px solid #d3d1c7; border-radius: 12px; padding: 2px 8px; }
  button.chip[aria-pressed="true"] { border-color: #1e6fb8; color: #1e6fb8; }
  a { color: #1e6fb8; text-decoration: none; }
  /* The day table keeps its columns across a page break: a browser
     sizes each page's columns from the rows on that page, and the
     older days carry no battery or signal reading. */
  table.days { table-layout: fixed; width: 100%; }
  /* A pinned table keeps a minimum width on screen so a phone scrolls
     it; on paper it fits the page instead. */
  table.pinned { min-width: 0 !important; }
  table.days th:nth-child(1), table.days td:nth-child(1) { width: 8%; }
  table.days th:nth-child(2), table.days td:nth-child(2) { width: 8%; }
  table.days th:nth-child(3), table.days td:nth-child(3) { width: 11%; }
  table.days th:nth-child(4), table.days td:nth-child(4) { width: 9%; }
  table.days th:nth-child(5), table.days td:nth-child(5) { width: 11%; }
  table.days th:nth-child(6), table.days td:nth-child(6) { width: 9%; }
  table.days th:nth-child(7), table.days td:nth-child(7) { width: 44%; }
  th, td { overflow-wrap: anywhere; }
  thead { display: table-header-group; }
  tr { break-inside: avoid; }
  .chart, .stat, .devstatus, .rec { break-inside: avoid; }
  .scroll { overflow: visible; }
  @page { margin: 12mm; }
`;

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null) node.setAttribute(key, String(value));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function ago(iso, at) {
  if (!iso) return "never";
  const when = new Date(iso).getTime();
  // A time that cannot be read says so, never "NaN".
  if (!Number.isFinite(when)) return "at an unknown time";
  return `${span((at - when) / 1000)} ago`;
}

const STANDING = {
  watched: "Watched",
  excluded: "Excluded",
  muted: "Muted",
  service: "Service only",
  no_hardware: "No hardware",
  helper: "Helper",
  notices_only: "Nothing switched on to read",
};
// The key under the Integrations table, the same words as
// classification.md's. A test holds the two to one text.
const SVG_NS = "http://www.w3.org/2000/svg";

function checkIcon(label) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("width", "18");
  svg.setAttribute("height", "18");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", label);
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", "M4 12l5 5L20 6");
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "2.5");
  svg.append(path);
  return svg;
}

// Past two days a duration reads in days, and past a week and a half
// in weeks, in halves rounded down, the same rule and the same words
// as durations.py (rule GEN-09). A test holds the two to one wording.
function halves(value, noun) {
  const count = Math.floor(value * 2);
  const whole = Math.floor(count / 2);
  if (count % 2 === 0) return `${whole} ${noun}${whole === 1 ? "" : "s"}`;
  if (whole === 0) return `half a ${noun}`;
  if (whole === 1) return `a ${noun} and a half`;
  return `${whole} and a half ${noun}s`;
}

// The Short drop-outs row (rule SIG-16): "3 in the last 12 hours, the
// longest 21m, the last at 7:41 PM".
// A watched device's standing, with its mute. A device's own Mute
// everything reads plain "muted"; any other mute names its source (rule
// MUTE-10).
// Why a device's or an integration's commands are not timed (rule
// SIG-28): the reason in words, and, where a house could prove or help
// build it, the invitation with its link.
// Missed or slow commands out of those sent, as people say it: "1 in 10",
// "3 of 12" where so few were sent that a share would mislead, "none of
// 40" (rule SIG-30).
const failedOf = (row) => (row.missed || 0) + (row.slow || 0);
const rateWords = (row) => {
  const failed = failedOf(row);
  if (!row.commands) return "no commands";
  if (!failed) return `none of ${countText(row.commands)}`;
  const one = Math.round(row.commands / failed);
  return row.commands < 20 || one < 2 ? `${failed} of ${countText(row.commands)}` : `1 in ${countText(one)}`;
};
const MISSED_COLOUR = "var(--error-color, #db4437)";
const SLOW_COLOUR = "#e8a33d";
// A command that got no answer and asked for what the device was already
// doing (rule SIG-30).
const NEEDLESS_COLOUR = "#5b8fd6";
// An hour or a day of a network's health (rule STACK-30): usual, above
// it, bad, very bad.
// Each Day is drawn on the Wi-Fi page past this many days.
const WIFI_DAYS_LEAST = 7;
const SPELL_COLOURS = ["var(--spell-usual)", "var(--spell-above)", "#c07f1f", "var(--spell-worst)"];
// Messages lost on the way to a device, beside those lost from one.
const LOST_TO_COLOUR = "#f2a199";
const RESPONSE_NOTE_DEVICE = "commands from Home Assistant this device missed or was slow to carry out";
const speedText = (ms) => (ms === null || ms === undefined ? "\u2013" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`);
function responseNoteParts(note, whole) {
  const name = note.integration || "this integration";
  const what = whole ? `Response times are not measured on ${name}.` : "Device Sentinel does not time how fast this device carries out a command.";
  const why = {
    not_proven: whole
      ? "Support is built, but switched off until it is checked on a house that runs it."
      : `Support for ${name} is built, but switched off until it is checked on a house that runs it.`,
    not_built: `Support for ${name} is not built yet.`,
    cloud: `${name} answers through the maker's cloud, so a slow answer could be the cloud's, not the device's.`,
    polled: `Home Assistant asks ${name} for updates at set times, so an answer waits for the next one.`,
  }[note.kind] || "";
  const parts = [`${what} ${why}`.trim()];
  if (note.link) {
    parts.push(` If you run ${name}, you can help: `,
      el("a", { href: note.link, target: "_blank", rel: "noopener noreferrer" }, "become a contributor tester"), ".");
  }
  return parts;
}

function watchedWords(muted) {
  if (!muted) return "Watched";
  return muted === "Global (device)" ? "Watched, muted" : `Watched, muted: ${muted}`;
}

function shortDropWords(drops) {
  if (!drops || !drops.count) return "None";
  const last = new Date(drops.last);
  const at = Number.isNaN(last.getTime()) ? "" : `, the last at ${fmtTime(last)}`;
  return `${drops.count} in the last ${drops.hours || 12} hours, the longest ${span(drops.longest)}${at}`;
}

// One style for every length on the dashboard (rule GEN-09): seconds
// under ninety, minutes under an hour, whole hours under a day, days and
// hours under a week, then weeks in halves. No decimals.
function span(seconds) {
  if (!Number.isFinite(seconds)) return "";
  const s = Math.max(0, seconds);
  if (s < 90) return `${Math.round(s)}s`;
  const minutes = Math.round(s / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.round(s / 3600);
  if (hours < 24) return `${hours}h`;
  if (hours < 168) {
    const d = Math.floor(hours / 24), h = hours % 24;
    return `${d} ${d === 1 ? "day" : "days"}${h ? ` ${h}h` : ""}`;
  }
  // From 167.5 hours a length rounds to a week, never "half a week".
  return halves(Math.max(s / (7 * 86400), 1), "week");
}

// The header's and the printout's moment: the time, then the date in
// long form, both in the browser's language, so a printout or a screen
// capture says which day it shows. The language decides the order, the
// month's name and the 12 or 24 hour clock.
function longMoment(date) {
  const time = fmtTime(date);
  return `${time}, ${fmtDay(date, { year: true, month: "long" })}`;
}

// Home Assistant's own overflow icon, mdiDotsVertical from Material
// Design Icons (@mdi/js, Apache-2.0), so the menu looks like the one on
// its own pages.
const DOTS_PATH = "M12,16A2,2 0 0,1 14,18A2,2 0 0,1 12,20A2,2 0 0,1 10,18A2,2 0 0,1 12,16M12,10A2,2 0 0,1 14,12A2,2 0 0,1 12,14A2,2 0 0,1 10,12A2,2 0 0,1 12,10M12,4A2,2 0 0,1 14,6A2,2 0 0,1 12,8A2,2 0 0,1 10,6A2,2 0 0,1 12,4Z";

// Home Assistant's printer, mdiPrinter from the same icon set.
const PRINTER_PATH = "M18,3H6V7H18M19,12A1,1 0 0,1 18,11A1,1 0 0,1 19,10A1,1 0 0,1 20,11A1,1 0 0,1 19,12M16,19H8V14H16M19,8H5A3,3 0 0,0 2,11V17H6V21H18V17H22V11A3,3 0 0,0 19,8Z";

// Where a page was opened from, read out of its address. A
// tab is named by its slug. A device or integration page is named by
// its own address, which may carry an origin of its own, so the chain
// can be walked back to the tab it began on. Anything else names
// nothing, and the page falls back to Devices or Integrations.
function readOrigin(from) {
  if (!from) return null;
  if (TAB_BY_SLUG[from]) return { tab: TAB_BY_SLUG[from] };
  const page = /^\/(device|integration|network)\/([^/?]+)(?:\?(.*))?$/.exec(from);
  if (!page) return null;
  return {
    kind: page[1], id: decodeURIComponent(page[2]), path: from,
    inner: new URLSearchParams(page[3] || "").get("from"),
  };
}

function rootTab(from) {
  let origin = readOrigin(from);
  // Bounded, so an address built by hand cannot loop.
  for (let depth = 0; origin && depth < 8; depth += 1) {
    if (origin.tab) return origin.tab;
    origin = readOrigin(origin.inner);
  }
  return null;
}

// How much room a column needs, by its heading, so the columns never
// move when a filter changes.
// A table's widths depend only on its headings, never on the rows a
// filter or a sort leaves, so its columns stay still, and two tables
// with the same headings line up. Names and free text get more room
// than numbers, and the first column always gets a name's share.
const COLUMN_SHARE = {
  "DEVICE": 3, "MAKER AND MODEL": 3, "WHAT HAPPENED": 3,
  "MUTED": 2.5, "WHICH ONE": 2.5, "WHAT": 2.5,
  "PROBLEM": 2.2, "SET ASIDE": 2.2, "STANDING": 2, "DEVICES THAT WENT DOWN": 2,
  "INTEGRATION": 1.6, "SINCE": 1.4, "TIME": 1.4, "WENT DOWN": 1.4, "GAP STARTED": 1.4,
  // Room for "Door/Window Sensor" and "Judged by its connection" on one
  // line.
  "TYPE": 1.7, "AREA": 1.4, "WINDOW": 1.5, "LAST REPORT": 1.1, "BATTERY": 0.9,
  // A route names each router on its way (rule STACK-27).
  "ROUTE": 6, "ITS OWN ROUTE": 6, "WEAKEST HOP": 2.6, "ROUTER": 3, "DEVICES THROUGH IT": 1.3, "SEEN": 1.6, "FROM": 2.4, "TO": 2.4,
};
// Battery Trends' tables share one scale (their "data-base"), so DEVICE,
// TYPE and LEVEL sit in the same place in each, and a table with fewer
// columns ends short of the edge rather than spreading out (rule DASH-04).
const BATTERY_SHARE = {
  "DEVICE": 3, "MAKER AND MODEL": 3, "TYPE": 1.7, "LEVEL": 0.8, "CELLS": 0.8, "READING": 1,
  "TYPICAL RATE": 1.2, "TYPICAL LEVEL": 0.9, "LOWEST CELL": 0.9, "WHICH ONE": 2.2,
  "SINCE": 1.4, "PACE": 1.2, "LEFT": 1.6, "4 WEEKS": 1, "DAYS RECORDED": 1.35, "STEPS": 1.3,
  "CELL": 1.2, "MODEL, A WEEK": 1.1,
};
const BATTERY_BASE = 13.4;
// The Devices tab's own widths: eight columns in Advanced, each word
// whole, and STANDING wide enough for "Excluded by its integration." on
// one line on a wide screen (rules DASH-04, DASH-12).
const DEVICES_SHARE = {
  "DEVICE": 2.6, "TYPE": 2.0, "AREA": 1.5, "INTEGRATION": 1.6, "STANDING": 3.2, "PROBLEM": 1.6,
  "LAST REPORT": 1.15, "WINDOW": 1.4,
};
// The Integrations tab: the five buttons get the room they need on a
// wide screen, so none breaks inside a word (rule DASH-16).
const INTEGRATION_SHARE = { "INTEGRATION": 3, "EXCLUDE AND MUTE": 4.6, "SET ASIDE": 0.9, "OUTAGES, 14 DAYS": 1.1, "TROUBLE": 1.6 };
// The history table's own widths, the ones its printout uses.
const HISTORY_WIDTHS = [8, 8, 11, 9, 11, 9, 44];
// The Problem List: the reason beside the name, and the details with the
// room (rule LIST-15).
const PROBLEM_SHARE = { "": 0.45, "DEVICE": 2.2, "REASON": 1.25, "DETAILS": 4.3, "INTEGRATION": 1.25, "SINCE": 1.35, "FOR": 0.8 };

// A list of areas or labels this long or longer gets a search box over
// it on the device page (rule DASH-09).
const PICK_SEARCH_FROM = 8;

// What changed around a network: a date takes little room, and what
// changed takes the rest (rule SIG-31).
// Why Zigbee2MQTT says a command failed, and what each reason means
// (rule DEV-22).
const FAILURE_WORDS = {
  "no answer in time": "The device did not reply in time. It may have carried out the command.",
  "not acknowledged": "The next device on the way did not confirm that it got the message. Interference or a weak signal can cause this.",
  "no route": "The network had no path to the device.",
  "delivery failed": "The message did not reach the device.",
  "air busy": "Something else, such as Wi-Fi, was using the channel.",
  "not collected": "A sleeping device did not wake in time to collect the message.",
  "coordinator full": "The coordinator had too many messages waiting.",
  other: "Zigbee2MQTT gave another reason. Its log has the details.",
};
const FAILURE_SHARE = { "REASON": 1.2, "TIMES": 0.5, "WHAT IT MEANS": 4, "LATEST": 1 };
// What Zigbee2MQTT saw happen (rule STACK-31), by the kind of each event.
const HAPPENED_WORDS = {
  commands_failed: "A command failed",
  reads_failed: "It could not be read",
  not_answering: "Did not answer Zigbee2MQTT's check",
  setup_failed: "Could not be set up",
  set_up: "Was set up",
  left_the_network: "Left the network",
  went_offline: "Went offline",
  commands_refused: "Zigbee2MQTT did not send a command",
  interviews_failed: "Could not be paired",
  updates_failed: "Its update failed",
  address_conflicts: "Had the same address as another device",
  coordinator_lost: "Was lost, and Zigbee2MQTT stopped",
  coordinator_errors: "Reported an error",
};
// What Z-Wave JS said happened (rule STACK-32), and what lasts a while.
// A Z-Wave network's week, by what was counted, and what each means.
const ZWAVE_WEEK = [
  ["dead", "Times a device went dead", "Z-Wave calls a device dead when it doesn't confirm a command."],
  ["controller", "Times the controller was in trouble", "It stopped responding, or its radio was blocked and it could not send."],
  ["routes", "Messages that failed on the way", "A message did not get through between two devices on its route."],
  ["no_reply", "Commands with no reply", "The device took the command and did not send the answer."],
  ["dropped", "Commands that could not be sent", "The controller gave up before the device took the command."],
  ["unread", "Messages that could not be read", "A message from a device arrived damaged."],
  ["received", "Messages from your devices a day", "Everything your devices sent."],
  ["sent", "Messages to your devices a day", "Commands and checks that Home Assistant sent."],
];
const CHANNEL_COLOURS = ["#3987e5", "#d95926", "#199e70", "#c98500"];
const ZHA_WORDS = { rejoined: "Rejoined the network", went_offline: "Went offline", device_added: "Was paired", device_removed: "Was removed" };
const ZWAVE_WORDS = {
  went_dead: "Went dead",
  controller_unresponsive: "Stopped responding",
  controller_jammed: "Could not send",
  device_added: "Was added to the network",
  device_removed: "Was removed from the network",
  interviews_failed: "Could not be set up",
  routes_rebuilt: "Rebuilt the network's routes",
};
const ZWAVE_LASTED = ["went_dead", "controller_unresponsive", "controller_jammed"];
// How often a row's event came, and since when: nothing for a single one.
const timesSince = (one) => (one.times > 1 ? `, ${countText(one.times)} times since ${moment(one.since)}` : "");
const HAPPENED_WHY = ["commands_failed", "reads_failed", "commands_refused"];
// A Zigbee2MQTT's and its coordinator's own figures, and what each means.
const OWN_FIGURES = [
  ["messages", "Messages from your devices a day", "Everything your devices sent."],
  ["repeats", "Repeated messages a day", "A device or router sent the same message again, often because it got no answer the first time."],
  ["searches", "Searches for a route a day", "The coordinator looked for a way to a device."],
  ["stale", "Neighbors gone quiet a day", "The coordinator stopped hearing a router near it for a while."],
  ["neighbours", "Neighbors gained or dropped a day", "The coordinator changed its list of the routers near it."],
  ["joined", "Joins at the coordinator a day", "A device joined through the coordinator and not through a router."],
  ["link", "Errors on the coordinator's link a day", "This is the cable or the network between Zigbee2MQTT and the coordinator."],
  ["full", "Times the coordinator was full", "It had no room for more messages."],
  ["unreadable", "Messages it could not decrypt", "A device used a network key that did not fit."],
  ["conflicts", "Times two devices had one address", "Zigbee2MQTT makes both join again."],
  ["errors", "Times the coordinator failed", "Zigbee2MQTT's log has the details."],
  ["lost", "Times the coordinator was lost", "Zigbee2MQTT stops until it finds the coordinator again."],
  ["starts", "Times Zigbee2MQTT started", "Restarts and updates are counted too."],
  ["memory", "Zigbee2MQTT's highest memory", "It should stay about the same from week to week."],
  ["waiting", "Most messages waiting for the MQTT broker", "Zigbee2MQTT had them ready, and the broker had not taken them."],
  ["left", "Devices that left the network", "A device was removed or reset."],
  ["moved", "Times a device got a new address", "This can happen when a device rejoins."],
  ["unpaired", "Pairings that failed", "Try again with the device close to a router or the coordinator."],
  ["not_set_up", "Times a device could not be set up", "Wake the device, and press Reconfigure on its page in Zigbee2MQTT."],
  ["not_updated", "Device updates that failed", "Try again when the device has a good signal."],
  ["refused", "Commands Zigbee2MQTT did not send", "Something asked for a device, or a setting, that Zigbee2MQTT does not have. Its log says which."],
];
// What it counted of one device (rule DEV-24).
const DEVICE_FIGURES = [
  ["messages", "Messages from it a day"],
  ["rejoined", "Times it rejoined"],
  ["offline", "Times it went offline"],
  ["lost_from", "Messages lost on the way from it"],
  ["lost_to", "Messages lost on the way to it"],
  ["not_collected", "Messages it did not collect"],
  ["failed", "Commands that failed"],
  ["reads", "Other messages it did not answer"],
  ["refused", "Commands that were not sent"],
  ["left", "Times it left the network"],
  ["moved", "Times it got a new address"],
  ["conflicts", "Times it shared an address"],
];
const aDay = (week, field, hours) => (week[field] === null || week[field] === undefined || !hours ? "Not counted yet" : countText(Math.round((24 * week[field]) / Math.max(24, hours))));
const squareDay = (day) => fmtDay(new Date(`${day}T12:00:00`), { local: true });
const WRONG_WORDS = [["failed command"], ["rejoin"], ["router that went offline", "routers that went offline"], ["fault of the coordinator", "faults of the coordinator"]];
const TOGETHER_SHARE = { "WHEN": 1, "HOW LONG": 1, "DEVICES": 4 };
const DROPPED_SHARE = { "DEVICE": 1.7, "SIGNAL AS IT DROPPED": 1.7, "LAST TIME": 1.3 };
const HAPPENED_SHARE = { "WHAT": 3, "REASON": 3, "LATEST": 1.2, "WHEN": 1.2, "DEVICE": 1.5, "WHAT HAPPENED": 2.4 };
const AROUND_SHARE = { "DATE": 0.55, "WHEN": 0.85, "WHAT CHANGED": 2.6, "WHAT HAPPENED": 5, "RESULT": 1.15, "BEFORE": 1, "AFTER": 1 };

function pinTable(table) {
  if (table.classList.contains("pinned")) return;
  const heads = table.tHead && table.tHead.rows[0]
    ? [...table.tHead.rows[0].cells].map((cell) => cell.textContent.trim())
    : null;
  const count = heads ? heads.length : (table.rows[0] ? table.rows[0].cells.length : 0);
  if (!count) return;
  let shares;
  const base = Number(table.dataset.base) || 0;
  const own = table.dataset.shares === "battery" ? BATTERY_SHARE
    : table.dataset.shares === "integrations" ? INTEGRATION_SHARE
      : table.dataset.shares === "devices" ? DEVICES_SHARE
        : table.dataset.shares === "problems" ? PROBLEM_SHARE
          : table.dataset.shares === "around" ? AROUND_SHARE
            : table.dataset.shares === "failures" ? FAILURE_SHARE
              : table.dataset.shares === "together" ? TOGETHER_SHARE
                : table.dataset.shares === "dropped" ? DROPPED_SHARE
                  : table.dataset.shares === "happened" ? HAPPENED_SHARE : null;
  if (own && heads) shares = heads.map((head) => own[head] ?? 1);
  // Figures side by side, none of them a name (rule SIG-30).
  else if (table.dataset.shares === "even") shares = Array(count).fill(1);
  else if (table.classList.contains("days") && count === HISTORY_WIDTHS.length) shares = HISTORY_WIDTHS;
  else if (!heads) {
    // A recommendation card's tick box to select its row takes only the
    // room of the box (rule REC-04).
    const cells = table.rows[0] ? [...table.rows[0].cells] : [];
    shares = count === 2 ? [1, 2]
      : cells.length === count ? cells.map((cell) => (cell.classList.contains("selhold") ? 0.25 : 1))
        : Array(count).fill(1);
  }
  else {
    shares = heads.map((head, index) => {
      const share = COLUMN_SHARE[head] || (head === "" ? 0.5 : 1);
      return index === 0 && head !== "" ? Math.max(share, 2.5) : share;
    });
  }
  const total = shares.reduce((sum, share) => sum + share, 0);
  const scale = Math.max(base, total);
  const group = document.createElement("colgroup");
  for (const share of shares) {
    const col = document.createElement("col");
    col.style.width = `${((share / total) * 100).toFixed(3)}%`;
    group.append(col);
  }
  table.prepend(group);
  table.classList.add("pinned");
  // On a shared scale the table is only as wide as its columns.
  if (base) table.style.width = `${((total / scale) * 100).toFixed(3)}%`;
  // On a narrow screen the table scrolls sideways in its box rather than
  // crushing its columns. Each column gets at least the width its own
  // longest word needs, measured once the browser has laid the table
  // out, so it holds for larger text, a zoomed page and longer words
  // alike (rule DASH-04). Where the box is wide enough for every column
  // to keep its word whole at its own share, the shares stand; where it
  // is not, each column takes its need and the room left over is shared
  // out by the same shares. Until it is measured, and where nothing is
  // laid out, seventy pixels a share.
  if (table.parentElement && table.parentElement.classList.contains("scroll")) {
    table.style.minWidth = `${Math.round(total * 70)}px`;
    const fractions = shares.map((share) => share / total);
    const fit = () => {
      if (!table.isConnected || !table.parentElement) return;
      const copy = table.cloneNode(true);
      const cols = copy.querySelector("colgroup");
      if (cols) cols.remove();
      copy.classList.remove("pinned");
      copy.style.cssText = "position:absolute;visibility:hidden;left:0;top:0;table-layout:auto;width:min-content;min-width:0";
      table.parentElement.append(copy);
      const row = (copy.tHead && copy.tHead.rows[0]) || [...copy.rows].find((one) => one.cells.length === count);
      const needs = row && row.cells.length === count
        ? [...row.cells].map((cell) => cell.getBoundingClientRect().width) : [];
      copy.remove();
      if (needs.length !== count || needs.some((need) => !(need > 0))) {
        // Put away now, as the battery weeks for the other screen width
        // are: measured once a turned phone or a resized window shows it.
        if (typeof ResizeObserver === "function" && !table._waiting) {
          const box = table.parentElement;
          table._waiting = new ResizeObserver(() => {
            if (!box.clientWidth) return;
            table._waiting.disconnect();
            fit();
          });
          table._waiting.observe(box);
        }
        return;
      }
      table._needs = needs;
      arrange(table, group, fractions, base ? total / scale : 1);
      if (typeof ResizeObserver === "function" && !table._watching) {
        table._watching = new ResizeObserver(() => arrange(table, group, fractions, base ? total / scale : 1));
        table._watching.observe(table.parentElement);
      }
    };
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(fit);
  }
}

// Sets a pinned table's column widths and its least width from what each
// column needs to keep its words whole (rule DASH-04). A tenth more than
// the narrowest it can be, so a word does not sit against its column's
// edge.
function arrange(table, group, fractions, part) {
  const needs = table._needs;
  if (!needs || !table.isConnected || !table.parentElement) return;
  const room = table.parentElement.clientWidth * part;
  const atShares = Math.ceil(Math.max(...needs.map((need, index) => (need * 1.1) / fractions[index])));
  const cols = [...group.children];
  if (room >= atShares) {
    fractions.forEach((fraction, index) => { cols[index].style.width = `${(fraction * 100).toFixed(3)}%`; });
    table.style.minWidth = `${atShares}px`;
    return;
  }
  const sum = needs.reduce((all, need) => all + need, 0);
  const width = Math.max(room, Math.ceil(sum * 1.1));
  needs.forEach((need, index) => {
    const own = need + (width - sum) * fractions[index];
    cols[index].style.width = `${((own / width) * 100).toFixed(3)}%`;
  });
  table.style.minWidth = `${width}px`;
}

function moment(iso) {
  return fmtDayTime(new Date(iso));
}

const STATE_COLOURS = {
  running: "var(--success-color, #43a047)",
  binding: "var(--warning-color, #ffa600)",
  down: "var(--error-color, #db4437)",
};

// Times and dates as the person looking chose them in their Home
// Assistant profile, read from what Home Assistant stores and never from
// the browser: 12 or 24 hours and the order of day and month as chosen,
// or as the language has it. A choice that points to the browser follows
// the language, the time zone is Home Assistant's own, and a person with
// no choice saved follows Home Assistant's language. The words stay
// English, as the rest of the page is (rule GEN-11).
const CLOCK = { locale: {}, houseLanguage: undefined, serverZone: undefined, cache: {} };
function clockLanguage() {
  return CLOCK.locale.language || CLOCK.houseLanguage || "en";
}
function clockHour12() {
  const key = `h|${CLOCK.locale.time_format}|${clockLanguage()}`;
  if (CLOCK.cache.key12 !== key) {
    CLOCK.cache.key12 = key;
    CLOCK.cache.hour12 = clockHour12Uncached();
  }
  return CLOCK.cache.hour12;
}
function clockHour12Uncached() {
  const chosen = CLOCK.locale.time_format;
  if (chosen === "12") return true;
  if (chosen === "24") return false;
  const lang = clockLanguage();
  try {
    return new Date("January 1, 2023 22:00:00").toLocaleString(lang).includes("10");
  } catch (err) {
    return true;
  }
}
function clockOrder() {
  const key = `o|${CLOCK.locale.date_format}|${clockLanguage()}`;
  if (CLOCK.cache.keyOrder !== key) {
    CLOCK.cache.keyOrder = key;
    CLOCK.cache.order = clockOrderUncached();
  }
  return CLOCK.cache.order;
}
function clockOrderUncached() {
  const chosen = CLOCK.locale.date_format;
  if (["DMY", "MDY", "YMD"].includes(chosen)) return chosen;
  const lang = clockLanguage();
  try {
    const parts = new Intl.DateTimeFormat(lang, { year: "numeric", month: "numeric", day: "numeric" })
      .formatToParts(new Date(2023, 0, 22)).filter((part) => part.type !== "literal").map((part) => part.type[0]);
    const order = parts.join("").toUpperCase();
    return ["DMY", "MDY", "YMD"].includes(order) ? order : "MDY";
  } catch (err) {
    return "MDY";
  }
}
function clockZone() {
  return CLOCK.serverZone;
}
// The parts of a moment in the chosen zone, the month named in English.
// One formatter per zone and month length, as a table of hundreds of rows
// would otherwise build one per cell.
const CLOCK_FORMATS = new Map();
function clockParts(date, month = "short", zone = true) {
  const d = date instanceof Date ? date : new Date(date);
  const timeZone = zone ? clockZone() : undefined;
  const key = `${timeZone || ""}|${month}`;
  let format = CLOCK_FORMATS.get(key);
  if (!format) {
    format = new Intl.DateTimeFormat("en-US", { timeZone, year: "numeric", month,
      day: "numeric", weekday: "short", hour: "numeric", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
    CLOCK_FORMATS.set(key, format);
  }
  const parts = {};
  for (const part of format.formatToParts(d)) parts[part.type] = part.value;
  return parts;
}
// A count grouped as the viewer's language groups it: 12,345 or 12.345.
function countText(value) {
  try {
    return Number(value).toLocaleString(clockLanguage());
  } catch (err) {
    return Number(value).toLocaleString("en");
  }
}
// A moment's day in Home Assistant's time zone, as a date input reads
// it: 2026-11-24.
const HOUSE_DAYS = new Map();
function houseDay(date) {
  const d = date instanceof Date ? date : new Date(date);
  const timeZone = clockZone();
  let format = HOUSE_DAYS.get(timeZone || "");
  if (!format) {
    format = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" });
    HOUSE_DAYS.set(timeZone || "", format);
  }
  const parts = {};
  for (const part of format.formatToParts(d)) parts[part.type] = part.value;
  return `${parts.year}-${parts.month}-${parts.day}`;
}
// 5:34 PM, or 17:34; with seconds, 5:34:07 PM or 17:34:07.
function fmtTime(date, seconds = false) {
  const p = clockParts(date);
  const hour = Number(p.hour) % 24;
  const tail = seconds ? `:${p.second}` : "";
  return clockHour12() ? `${hour % 12 || 12}:${p.minute}${tail} ${hour < 12 ? "AM" : "PM"}`
    : `${String(hour).padStart(2, "0")}:${p.minute}${tail}`;
}
// An hour of the day, as the person's clock says it: 3:00 PM or 15:00.
const hourText = (n) => (clockHour12() ? `${n % 12 || 12}:00 ${n < 12 ? "AM" : "PM"}` : `${String(n).padStart(2, "0")}:00`);
// Nov 23, 23 Nov or 2026 Nov 23; with a weekday, a year, or the month
// spelled out.
// A calendar day, such as a chart's, is drawn where it falls (local: true).
function fmtDay(date, { weekday = false, year = false, month = "short", local = false } = {}) {
  const p = clockParts(date, month, !local);
  const order = clockOrder();
  let text = order === "DMY" ? `${p.day} ${p.month}${year ? ` ${p.year}` : ""}`
    : order === "YMD" ? `${year ? `${p.year} ` : ""}${p.month} ${p.day}`
      : `${p.month} ${p.day}${year ? `, ${p.year}` : ""}`;
  if (weekday) text = `${p.weekday} ${text}`;
  return text;
}
// Nov 23, 5:34 PM.
function fmtDayTime(date, seconds = false) {
  return `${fmtDay(date)}, ${fmtTime(date, seconds)}`;
}
// The seven days a battery week covers, counted back from yesterday:
// "Dec 13–19", or "Nov 29–Dec 5" across two months (rule BAT-18).
function weekSpan(back) {
  const today = new Date(`${houseDay(new Date())}T12:00:00`);
  const end = new Date(today.getTime() - (1 + 7 * back) * 86400000);
  const start = new Date(end.getTime() - 6 * 86400000);
  const a = clockParts(start, "short", false);
  const b = clockParts(end, "short", false);
  if (clockOrder() === "DMY") {
    return a.month === b.month ? `${a.day}\u2013${b.day} ${b.month}` : `${a.day} ${a.month}\u2013${b.day} ${b.month}`;
  }
  return a.month === b.month ? `${a.month} ${a.day}\u2013${b.day}` : `${a.month} ${a.day}\u2013${b.month} ${b.day}`;
}
// The time alone for a moment today, and the day with it for any
// other: 5:34 PM, or Sep 21, 7:27 PM (rule DASH-08).
function fmtWhen(date) {
  const p = clockParts(date);
  const today = clockParts(new Date());
  return p.year === today.year && p.month === today.month && p.day === today.day
    ? fmtTime(date) : fmtDayTime(date);
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "style") node.style.cssText = value;
    else if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
  .toolbar { display: flex; align-items: center; gap: 12px; height: 56px; padding: 0 16px;
    border-bottom: 1px solid var(--divider-color); font-size: 20px; }
  .dots, .print { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px;
    border: 0; border-radius: 22px; padding: 0; background: transparent; color: var(--primary-text-color); cursor: pointer; }
  .toolbar > .note { margin-left: auto; min-width: 0; font-size: 13px; color: var(--secondary-text-color);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .dots:hover, .print:hover { background: var(--secondary-background-color, rgba(127,127,127,0.1)); text-decoration: none; }
  .body { padding: 20px 24px; display: flex; flex-direction: column; gap: 16px; }
  .status { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
  .card { background: var(--card-background-color, var(--ha-card-background)); border-radius: var(--ha-card-border-radius, 12px);
    box-shadow: var(--ha-card-box-shadow, none); }
  .part { padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; }
  .part .label { font-size: 14px; color: var(--secondary-text-color); }
  .part .state { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 500; }
  .dot { width: 10px; height: 10px; border-radius: 5px; background: var(--disabled-text-color, #888); }
  .actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  button, select { font: inherit; font-size: 15px; font-weight: 500; }
  /* The browser draws a dropdown's open list on its own white
     background, so on a dark theme white choices vanish. Each choice
     takes the theme's card and text colours (rule DASH-05). */
  select option, select optgroup { background-color: var(--card-background-color, #ffffff);
    color: var(--primary-text-color, #212121); }
  .pill { min-height: 44px; padding: 0 18px; border-radius: 22px; cursor: pointer;
    background: var(--card-background-color); color: var(--primary-text-color); border: 1px solid var(--divider-color); }
  .pill:disabled { opacity: 0.6; cursor: default; }
  .pill.new { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .pill.refresh { touch-action: manipulation; }
  .pill.reading { opacity: 0.6; }
  .pill.live::before { content: ""; display: inline-block; width: 8px; height: 8px; border-radius: 4px; margin-right: 6px; background: var(--success-color, #43a047); }
  .modes { display: inline-flex; gap: 0; }
  .modes .pill.mode { border-radius: 0; }
  .modes .pill.mode:first-child { border-radius: 22px 0 0 22px; }
  .modes .pill.mode:last-child { border-radius: 0 22px 22px 0; }
  .pill.mode[aria-pressed="true"] { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .pill.active-recs { background: var(--warning-color, #ffa600); color: #1a1a1a; border-color: var(--warning-color, #ffa600); font-weight: 600; }
  .pill[hidden] { display: none; }
  /* An acknowledged row fades, all but its tick and the word beside it,
     so the tick still reads as something to press (rule REC-07). */
  tr.acked td:not(.ackcell):not(.ackhold) { opacity: 0.75; }
  .rec.acked > :not(:has(.ack)) { opacity: 0.75; }
  .rec.acked .actrow:has(> .ack) > :not(.ack) { opacity: 0.75; }
  label.ack { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; cursor: pointer; }
  /* A card's heading with the tick that silences the whole card (rule REC-07). */
  .rechead { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
  .recselect { margin: 6px 0; flex-wrap: wrap; }
  /* Shown only once a row is selected (rule REC-04). */
  .recselect[hidden] { display: none; }
  td.selhold { width: 1%; }
  .rec.acked .rechead > h3 { opacity: 0.75; }
  /* Closed shows each acknowledged card at full strength (rule REC-08). */
  .recclosed .rec.acked > :not(:has(.ack)), .recclosed .rec.acked .actrow:has(> .ack) > :not(.ack),
  .recclosed .rec.acked .rechead > h3, .recclosed tr.acked td:not(.ackcell):not(.ackhold) { opacity: 1; }
  .reclist { display: flex; flex-direction: column; gap: inherit; }
  /* The Settings page (rule DASH-22). */
  .settingspage { display: flex; flex-direction: column; gap: 12px; }
  .setheading { border: 1px solid var(--divider-color); border-radius: 10px; padding: 10px 16px; }
  .setheading > summary { cursor: pointer; font-size: 15px; font-weight: 500; color: var(--primary-color); }
  .setbody { display: flex; flex-direction: column; gap: 14px; padding-top: 12px; }
  .setgroup { display: flex; flex-direction: column; gap: 12px; }
  .setgroup h4 { margin: 0; font-size: 14px; font-weight: 500; }
  .setfield { display: flex; flex-direction: column; gap: 4px; }
  /* A list as wide as its longest device name pushed the page off a
     phone's screen. */
  .setpicks, .setpicks .actrow { max-width: 100%; min-width: 0; }
  .setfield select, .setfield input { max-width: 100%; box-sizing: border-box; }
  .setfield.greyed .setlabel { opacity: 0.6; }
  .setlabel { font-weight: 500; }
  .sethelp { line-height: 1.5; white-space: pre-line; }
  .setnumber { width: 7em; }
  .setdirty { color: var(--primary-color); }
  button.chip.setsave:not(:disabled) { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.chip.setsave:disabled { opacity: 0.45; cursor: default; color: var(--secondary-text-color, #6b6b6b); }
  .maint { display: flex; align-items: center; border: 1px solid var(--divider-color); border-radius: 22px;
    background: var(--card-background-color); }
  .maint .pill { border: 0; background: transparent; }
  .maint select { min-height: 44px; background: transparent; color: var(--primary-text-color); border: 0;
    border-left: 1px solid var(--divider-color); padding: 0 12px; border-radius: 0 22px 22px 0; }
  .asof { margin-left: auto; font-size: 14px; color: var(--secondary-text-color); }
  /* The header's ⋮ menu: Send Brief and Regenerate Reports (rule DASH-20). */
  .more { position: relative; display: inline-flex; align-items: center; gap: 8px; }
  .more .menu { position: absolute; top: calc(100% + 4px); right: 0; z-index: 5; font-size: 15px; min-width: 200px; padding: 6px 0;
    background: var(--card-background-color, #fff); border: 1px solid var(--divider-color); border-radius: 12px;
    box-shadow: var(--ha-card-box-shadow, 0 2px 8px rgba(0,0,0,0.25)); }
  .more .menu[hidden] { display: none; }
  .more .menu button { display: block; width: 100%; text-align: left; padding: 10px 16px; min-height: 44px;
    background: transparent; border: 0; color: var(--primary-text-color); cursor: pointer; }
  .more .menu button:disabled { color: var(--disabled-text-color, #888); cursor: default; }
  .more .menu .why { padding: 0 16px 8px; font-size: 13px; color: var(--secondary-text-color); }
  /* The release running, at the foot of every view (rule DASH-15). */
  .release { margin: 12px 4px 0; font-size: 13px; color: var(--secondary-text-color);
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  /* Talk to the Developers is a button of its own, apart from the version
     (rule DASH-15). */
  .release .wntalklink { display: inline-flex; align-items: center; min-height: 32px; padding: 0 14px;
    border: 1px solid var(--primary-color); border-radius: 16px; color: var(--primary-color); text-decoration: none; }
  .release .wntalklink:hover { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  /* The What's New tab (rule DASH-21): one screen with the same layout
     each time. Two columns reach the bottom of the window; a box whose
     words run past its space scrolls inside it, with "More" at its foot. */
  .wnbadge { display: inline-block; margin-left: 6px; padding: 1px 7px; border-radius: 9px; font-size: 12px; font-weight: 600;
    background: var(--primary-color); color: var(--text-primary-color, #fff); vertical-align: middle; }
  .wnpane { font-size: 14px; }
  .wnhead { display: flex; align-items: center; justify-content: space-between; gap: 8px 16px; flex-wrap: wrap; margin: 2px 0 12px; }
  .wnh2 { margin: 0; font-size: 21px; font-weight: 500; line-height: 1.3; }
  .wnsince { margin-left: 10px; font-size: 14px; font-weight: 400; color: var(--secondary-text-color); }
  .wnhidetick { display: flex; align-items: center; gap: 8px; cursor: pointer; font-size: 14px; }
  .wnhidetick input { width: 16px; height: 16px; margin: 0; accent-color: var(--primary-color); }
  .wninfo { display: inline-block; width: 16px; height: 16px; border-radius: 50%; border: 1px solid var(--secondary-text-color);
    color: var(--secondary-text-color); font-size: 11px; line-height: 15px; text-align: center; cursor: help; }
  .wngrid { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 20px; align-items: stretch; }
  .wncol { display: flex; flex-direction: column; gap: 20px; min-height: 0; min-width: 0; }
  .wncard { display: flex; flex-direction: column; flex: 0 1 auto; min-height: 0; min-width: 0; margin: 0; padding: 12px 18px;
    border: 1px solid var(--divider-color); border-radius: var(--ha-card-border-radius, 12px);
    background: var(--card-background-color, var(--ha-card-background)); }
  .wncol > .wnfill { flex: 1 1 auto; }
  .wntitle { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; margin: 0 0 8px; font-size: 17px; font-weight: 500; flex: none; }
  .wnchip { font-size: 12px; font-weight: 400; padding: 1px 8px; border-radius: 10px;
    border: 1px solid var(--success-color, #43a047); color: var(--success-color, #43a047); }
  .wnchip.wnbad { border-color: var(--primary-color); color: var(--primary-color); }
  .wnhow { margin-left: auto; font-size: 13px; font-weight: 400; }
  /* The box scrolls by wheel, trackpad or finger; "More" is its only
     sign of more below, so no scroll bar shows (rule DASH-21). */
  .wnbody { overflow: auto; min-height: 0; line-height: 1.5; scrollbar-width: none; }
  .wnbody::-webkit-scrollbar { display: none; }
  .wncol > .wnlook { flex: none; }
  .wnlook .wnbody { max-height: none; }
  .wnbreakin { border-left: 4px solid var(--primary-color); background: rgba(255, 152, 0, 0.08); padding: 8px 12px; margin: 0 0 12px; border-radius: 6px; }
  .wnbreakin h4 { margin: 0 0 4px; font-size: 14px; font-weight: 600; color: var(--primary-color); }
  .wnbreakin ul { margin: 0; padding-left: 20px; }
  .wnbreakin li { margin: 0 0 4px; }
  .wnbreakin summary { cursor: pointer; font-size: 14px; font-weight: 600; color: var(--primary-color); list-style: none; }
  .wnbreakin summary::-webkit-details-marker { display: none; }
  .wnbreakin summary::after { content: " ▸"; }
  .wnbreakin[open] summary::after { content: " ▾"; }
  .wnbreakin[open] summary { margin: 0 0 4px; }
  .wnpara { margin: 0 0 10px; }
  .wnlist { margin: 0; padding-left: 22px; }
  .wnlist li { margin: 0 0 6px; }
  .wnfoot { margin: 6px 0 0; font-size: 14px; color: var(--secondary-text-color); }
  /* "More" over the foot of a box that scrolls, gone once its end shows. */
  .wnmore { position: sticky; bottom: 0; display: flex; align-items: flex-end; justify-content: flex-end; height: 30px; margin-top: -30px;
    padding: 0 4px 2px; font-size: 13px; color: var(--primary-color); cursor: pointer;
    background: linear-gradient(to bottom, transparent, var(--card-background-color, var(--ha-card-background, #fff)) 65%); }
  .wnmore[hidden] { display: none; }
  .wnradios { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 0 0 2px; }
  .wnradio { display: flex; align-items: center; gap: 8px; cursor: pointer; }
  .wnradio input { width: 18px; height: 18px; margin: 0; accent-color: var(--primary-color); }
  .wnfield { display: flex; flex-direction: column; gap: 4px; margin: 9px 0 0; min-width: 0; }
  .wnlabel { font-size: 13px; color: var(--secondary-text-color); }
  .wnreq { color: var(--primary-color); }
  .wnhelp { font-size: 13px; color: var(--secondary-text-color); }
  .wninput { box-sizing: border-box; width: 100%; min-width: 0; font: inherit; font-size: 14px; padding: 7px 10px;
    border: 1px solid var(--divider-color); border-radius: 8px; background: var(--primary-background-color); color: var(--primary-text-color); }
  .wninput.wnmissing { border-color: var(--error-color, #db4437); }
  textarea.wninput { resize: vertical; overflow-y: hidden; }
  .wnversions { flex-direction: row; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
  .wnstudy summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; cursor: pointer; list-style: none; }
  .wnstudy summary::-webkit-details-marker { display: none; }
  .wnchange { color: var(--primary-color); font-size: 13px; white-space: nowrap; }
  .wnswitches { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr)); gap: 8px 16px; margin: 8px 0 4px; }
  .wnswitch { display: flex; align-items: center; gap: 10px; cursor: pointer; }
  .wnswitch input { appearance: none; -webkit-appearance: none; flex: none; position: relative; width: 40px; height: 22px; margin: 0;
    border-radius: 11px; background: var(--disabled-color, #6f6f6f); cursor: pointer; transition: background 0.15s; }
  .wnswitch input::before { content: ""; position: absolute; top: 3px; left: 3px; width: 16px; height: 16px; border-radius: 50%;
    background: #fff; transition: left 0.15s; }
  .wnswitch input:checked { background: var(--primary-color); }
  .wnswitch input:checked::before { left: 21px; }
  .wnswitch input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .wnatt { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
  .wntag { display: inline-block; padding: 0 7px; border-radius: 8px; font-size: 12px;
    border: 1px solid var(--divider-color); color: var(--secondary-text-color); }
  .wntag.wnmust { border-color: var(--primary-color); color: var(--primary-color); }
  .wnfile { font-family: var(--code-font-family, monospace); font-size: 13px; overflow-wrap: anywhere; }
  .wnget { font: inherit; font-size: 13px; padding: 3px 10px; border-radius: 14px; cursor: pointer; overflow-wrap: anywhere;
    border: 1px solid var(--divider-color); background: transparent; color: var(--primary-color); }
  .wnaction { margin-top: 12px; flex: none; }
  .wnnext { margin-top: 12px; padding: 10px 14px; border: 1px dashed var(--divider-color); border-radius: 10px; }
  .wnnext p { margin: 0 0 6px; }
  @media (max-width: 900px) {
    .wngrid { grid-template-columns: minmax(0, 1fr); }
    .wnbody { max-height: 60vh; }
    .wnlook .wnbody { max-height: none; }
  }
  .release a { color: inherit; }
  /* A tab older than the dashboard served (rule DASH-14). */
  .updated { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding: 12px 14px;
    border: 1px solid var(--warning-color, #ffa600); border-left-width: 6px;
    border-radius: var(--ha-card-border-radius, 12px); background: var(--card-background-color, var(--ha-card-background)); }
  .updated span { flex: 1 1 260px; }
  /* It glows three times when it appears, then holds still, so it
     catches the eye without blinking for as long as it is shown; a
     viewer who asked for less motion sees it still (rule DASH-14). */
  .updated { animation: ds-updated-glow 1.2s ease-in-out 3; }
  @keyframes ds-updated-glow {
    0%, 100% { box-shadow: 0 0 0 0 transparent; }
    50% { box-shadow: 0 0 0 4px var(--warning-color, #ffa600), 0 0 18px 6px var(--warning-color, #ffa600); }
  }
  @media (prefers-reduced-motion: reduce) { .updated { animation: none; } }
  /* The controls above sit in a band of their own, and the tabs read
     as tabs: a tinted strip joined to the content, labels in the main
     text colour, the active one bold with a thicker underline, so the
     tab row never reads as one more row of buttons (rule DASH-02). */
  .head { display: flex; flex-direction: column; gap: 12px; padding: 14px;
    background: var(--secondary-background-color, rgba(127,127,127,0.08)); border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px); margin-bottom: 8px; }
  /* One row where the screen is wide enough: the tiles at their own
     width on the left, the buttons on the right, falling back to two
     rows on a narrower screen; the time the figures were read sits in
     small text at the band's bottom right (rule DASH-02). */
  .body > .head { flex-direction: row; flex-wrap: wrap; align-items: center; column-gap: 20px;
    position: relative; padding-bottom: 22px; }
  .body > .head > .status { flex: 1 1 auto; display: flex; flex-wrap: wrap; gap: 8px; min-width: 0; }
  .body > .head > .status .part { padding: 6px 12px; flex: 0 0 auto; }
  .body > .head > .actions { flex: 0 1 auto; }
  .body > .head > .actions .asof { position: absolute; right: 18px; bottom: 4px; font-size: 14px; margin-left: 0; }
  .tabs { display: flex; gap: 2px; padding: 0 8px; border-bottom: 1px solid var(--divider-color); overflow-x: auto;
    background: var(--secondary-background-color, rgba(127,127,127,0.08));
    border-radius: var(--ha-card-border-radius, 12px) var(--ha-card-border-radius, 12px) 0 0; }
  .tab { min-height: 48px; padding: 0 18px; background: transparent; border: 0; border-bottom: 3px solid transparent;
    color: var(--primary-text-color); font-size: 15px; font-weight: 500; cursor: pointer; white-space: nowrap; }
  .tab:hover { background: rgba(127,127,127,0.12); }
  .tab[aria-selected="true"] { color: var(--primary-color); font-weight: 600; border-bottom-color: var(--primary-color);
    background: var(--card-background-color, var(--ha-card-background)); }
  .pane { padding: 18px 20px; display: flex; flex-direction: column; gap: 14px; }
  .muted { color: var(--secondary-text-color); }
  .chips { display: flex; gap: 8px; flex-wrap: wrap; }
  .chip { min-height: 28px; padding: 0 11px; border-radius: 14px; cursor: pointer; background: transparent;
    color: var(--primary-text-color); border: 1px solid var(--divider-color); font-size: 14px; }
  /* The device page's actions (rule DASH-09): small marks beside a value,
     and a line saying why a write was refused or asking first. */
  .edit { width: 28px; height: 28px; border: none; border-radius: 14px; background: transparent;
    color: var(--primary-color); display: inline-flex; align-items: center; justify-content: center;
    cursor: pointer; padding: 0; vertical-align: middle; }
  .actrow { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  dialog.history { border: 1px solid var(--divider-color); border-radius: 12px; padding: 0; max-width: min(760px, 94vw); max-height: 86vh;
    background: var(--card-background-color, #fff); color: var(--primary-text-color); }
  dialog.history::backdrop { background: rgba(0, 0, 0, 0.45); }
  .historybox { display: flex; flex-direction: column; gap: 12px; padding: 16px 18px; }
  @media (max-width: 640px) { .historybox { padding: 14px 12px; } .historybox th, .historybox td { padding-left: 4px; padding-right: 4px; } }
  .linkbtn { background: none; border: 0; padding: 0; font: inherit; color: var(--primary-color); cursor: pointer; text-decoration: underline; text-align: left; }
  .powericon { display: inline-flex; align-items: center; width: 20px; height: 20px; }
  .actcol { display: flex; flex-direction: column; gap: 6px; padding: 2px 0; }
  /* A chip keeps its words whole on a phone: a long label wraps between
     words, never inside one (rule DASH-04). */
  .labelchip { display: inline-flex; align-items: center; flex-wrap: wrap; column-gap: 4px; padding-left: 10px; border-radius: 13px;
    border: 1px solid var(--divider-color); font-size: 13px; overflow-wrap: normal; word-break: normal; max-width: 100%; }
  .labelchip .meaning { color: var(--warning-color, #b26a00); }
  /* The label that mutes this device, drawn lit (rule MUTE-09). */
  .labelchip.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .labelchip.on .meaning, .labelchip.on button { color: var(--text-primary-color, #fff); }
  .labelchip button { width: 24px; height: 24px; border: none; background: transparent; padding: 0;
    color: var(--secondary-text-color); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
  .actnote { padding: 6px 10px; border-radius: 6px; font-size: 13px; }
  .actnote.refused { background: rgba(219, 68, 55, 0.12); color: var(--error-color, #db4437); }
  .actnote.ask { background: rgba(255, 152, 0, 0.12); color: var(--warning-color, #b26a00); }
  .actinput { min-height: 30px; padding: 0 8px; border: 1px solid var(--divider-color); border-radius: 6px;
    background: transparent; color: var(--primary-text-color); font: inherit; min-width: 240px; }
  .noteinput { flex: 1 1 320px; min-width: 200px; }
  .note { overflow-wrap: anywhere; }
  .pick { display: flex; align-items: center; gap: 8px; min-height: 30px; }
  .chip[aria-pressed="true"] { color: var(--primary-color); border-color: var(--primary-color); }
  .otherbox { margin-top: 24px; border: 1px solid var(--divider-color, #3a3a3a); border-radius: 10px; padding: 12px 16px;
    background: var(--secondary-background-color, transparent); }
  .otherhead { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  .othertitle { font-size: 16px; font-weight: 500; }
  .otherhead .chip { margin-left: auto; }
  .otherbox > .scroll { margin-top: 10px; }
  .scroll { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 15px; }
  table.pinned { table-layout: fixed; }
  table.pinned th, table.pinned td { overflow-wrap: anywhere; }
  th { text-align: left; font-size: 13px; font-weight: 500; letter-spacing: 0.04em; color: var(--secondary-text-color);
    padding: 8px 10px; border-bottom: 1px solid var(--divider-color); }
  /* A sortable heading is a button, which the button rule would size as
     the rows; it reads at the heading's size. */
  th .sort { font-size: 13px; }
  td { padding: 9px 10px; border-bottom: 1px solid var(--divider-color); }
  a { color: var(--primary-color); text-decoration: none; }
  button.entity { background: none; border: 0; padding: 0; margin: 0; cursor: pointer; text-align: left;
    font: inherit; font-family: var(--code-font-family, monospace); font-size: 13px; color: var(--primary-color); }
  button.entity:hover { text-decoration: underline; }
  a:hover { text-decoration: underline; }
  .error { color: var(--error-color, #db4437); }
  .sort { background: transparent; border: 0; padding: 0; color: inherit; font: inherit; letter-spacing: inherit;
    cursor: pointer; display: inline-flex; align-items: center; gap: 4px; min-height: 32px; }
  .sort[aria-sort="ascending"]::after { content: "\\25B2"; font-size: 9px; }
  .sort[aria-sort="descending"]::after { content: "\\25BC"; font-size: 9px; }
  .ackcell { width: 56px; }
  .reason { white-space: nowrap; }
  .reason.bad { color: var(--error-color, #db4437); }
  .reason.warn { color: var(--warning-color, #ffa600); }
  /* The Problem List on a phone: each problem a block, its reason beside
     its name, in place of seven columns that run off the side. */
  @media (max-width: 640px) {
    table.problems { display: block; width: 100% !important; min-width: 0 !important; }
    table.routed, table.routed tbody, table.routed tr, table.routed td { display: block; width: auto !important; min-width: 0 !important; }
    table.routed colgroup, table.routed thead { display: none; }
    table.routed tr { padding: 8px 0; border-bottom: 1px solid var(--divider-color); }
    table.routed td { padding: 1px 0; border: 0; line-height: 1.5; }
    table.routed td[data-head]::before { content: attr(data-head); color: var(--secondary-text-color); }
    table.problems colgroup, table.problems thead { display: none; }
    table.problems tbody { display: block; }
    table.problems tr { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto; align-items: baseline;
      padding: 10px 0; border-bottom: 1px solid var(--divider-color); }
    table.problems tr:last-child { border-bottom: 0; }
    table.problems td { border: 0; padding: 3px 4px; width: auto; }
    table.problems td:nth-child(1) { grid-area: 1 / 1; }
    table.problems td:nth-child(2) { grid-area: 1 / 2; }
    table.problems td:nth-child(3) { grid-area: 1 / 3; text-align: right; }
    table.problems td:nth-child(4) { grid-area: 3 / 2 / 4 / 4; }
    table.problems td:nth-child(5) { display: none; }
    table.problems td:nth-child(6) { grid-area: 2 / 2; font-size: 13px; color: var(--secondary-text-color); }
    table.problems td:nth-child(7) { grid-area: 2 / 3; font-size: 13px; color: var(--secondary-text-color); text-align: right; }
  }
  .ackbox { display: inline-flex; align-items: center; justify-content: center; width: 44px; height: 44px; cursor: pointer; }
  .ackbox input { width: 20px; height: 20px; accent-color: var(--primary-color); cursor: pointer; }
  .rec { border: 1px solid var(--divider-color); border-radius: 10px; padding: 14px 16px; display: flex;
    flex-direction: column; gap: 6px; }
  .rec h3 { margin: 0; font-size: 15px; font-weight: 500; color: var(--primary-color); }
  .steplist { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 10px; }
  .steplist .step { display: flex; flex-direction: column; gap: 4px; padding-left: 10px; border-left: 3px solid var(--divider-color); }
  .steplist .step.current { border-left-color: var(--primary-color); }
  .steplist .step.current .stephead { font-weight: 500; }
  .steplist .step.done .stephead { opacity: 0.75; }
  .rec p { margin: 0; line-height: 1.5; }
  .devstatus { border: 1px solid var(--divider-color); border-radius: 10px; padding: 14px 16px; display: flex;
    flex-direction: column; gap: 8px; }
  .statusline { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 8px; }
  /* A trend tab still learning (rules BAT-19, SIG-18). */
  .learnbox { border: 1px solid var(--primary-color, #03a9f4); border-radius: 12px; padding: 16px 20px; margin: 0 0 18px;
    background: rgba(3, 169, 244, 0.07); }
  .learntitle { font-size: 18px; margin-bottom: 8px; }
  .learnbar { margin: 14px 0 4px; max-width: 640px; }
  .learnbar .statusline { color: var(--secondary-text-color); margin-bottom: 6px; }
  .learntrack { height: 10px; border-radius: 5px; background: var(--divider-color, #333); overflow: hidden; }
  .learntrack > div { height: 10px; border-radius: 5px; background: var(--primary-color, #03a9f4); }
  .bar { height: 10px; border-radius: 5px; background: var(--divider-color); overflow: hidden; }
  .bar > div { height: 100%; }
  .readings { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  .reading .v { font-size: 22px; font-weight: 500; }
  .twocol { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px; }
  .kv td { padding: 7px 0; border-bottom: 1px solid var(--divider-color); }
  .kv td:first-child { color: var(--secondary-text-color); width: 42%; }
  .gaps { display: flex; align-items: flex-end; gap: 4px; height: 140px; border-bottom: 1px solid var(--divider-color); }
  .gaps > div { flex: 1; border-radius: 3px 3px 0 0; background: var(--primary-color); }
  .bank { display: flex; align-items: flex-end; gap: 6px; height: 150px; border-bottom: 1px solid var(--divider-color); }
  .bank .band { flex: 1; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; }
  .bank .band > div:last-child { background: var(--primary-color); border-radius: 3px 3px 0 0; }
  .bank .count { text-align: center; font-size: 12px; color: var(--secondary-text-color); padding-bottom: 2px; }
  .gaps > div.aside { background: repeating-linear-gradient(45deg, var(--divider-color), var(--divider-color) 3px, transparent 3px, transparent 6px); }
  /* The device page's groups and rule charts. */
  .gaps > div.grey { background: var(--divider-color); }
  /* A day removed by hand: its own colour, kept at its height, never
     counted (rule FRZ-25). */
  .gaps > div.removed { background: var(--warning-color, #ff9800); opacity: 0.75; }
  .gaps > div.pressable { cursor: pointer; }
  .gaps > div.pressable:hover, .gaps > div.pressable:focus-visible { outline: 2px solid var(--primary-text-color); outline-offset: 1px; }
  .dayask { margin-top: 8px; padding: 10px 12px; border: 1px solid var(--divider-color); border-radius: 8px; line-height: 1.5; }
  .rulechart { position: relative; height: 110px; }
  .rulechart > .ruleline { position: absolute; left: 0; right: 0; height: 0; border-top: 2px solid #E24B4A; border-radius: 0; flex: none; background: none; }
  .ruleline > span { position: absolute; right: 0; top: -18px; font-size: 12px; color: #E24B4A; }
  .rulebox { margin-bottom: 28px; }
  /* An integration's Reporting Gaps charts (rule UP-20). */
  .gaps > div.floor { outline: 2px solid var(--warning-color, #ff9800); outline-offset: 1px; }
  .gaps > .needline { position: absolute; left: 0; right: 0; height: 0; flex: none; background: none; border-radius: 0; border-top: 2px dashed var(--secondary-text-color); }
  .gaplabels { display: flex; gap: 4px; margin-top: 4px; }
  .gaplabels > span { flex: 1; min-width: 0; text-align: center; font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; overflow: visible; }
  .gapresult { margin-top: 4px; padding: 10px 12px; border-radius: 8px; background: var(--secondary-background-color, rgba(127,127,127,.08)); }
  .ruletitle { font-weight: 500; font-size: 16px; margin-bottom: 4px; }
  .inuse { font-size: 12px; padding: 1px 8px; margin-left: 8px; border-radius: 10px; background: var(--success-color, #43a047); color: #fff; }
  .kv tr.kvgroup td { padding-top: 14px; font-size: 16px; font-weight: 500; color: var(--primary-text-color); border-bottom: 1px solid var(--divider-color); }
  .kv tr.kvsub td { background: var(--secondary-background-color, rgba(127,127,127,.06)); }
  .kv tr.kvsub td:first-child { padding-left: 10px; }
  .entitylink { font-family: var(--code-font-family, monospace); font-size: 12px; color: var(--primary-color); text-decoration: none; word-break: break-all; }
  .hbtag { font-size: 12px; padding: 1px 8px; border-radius: 10px; background: var(--secondary-background-color, rgba(127,127,127,.12)); color: var(--secondary-text-color); }
  .readingvalue { font-weight: 500; }
  .prevnext { font-size: 15px; }
  .chart { border: 1px solid var(--divider-color); border-radius: 10px; padding: 14px 16px; display: flex;
    flex-direction: column; gap: 8px; }
  .chart svg { width: 100%; height: auto; }
  /* What a line on a chart is, beside the pointer (rule DASH-24). */
  .charthost { position: relative; }
  .linetip { position: absolute; z-index: 3; box-sizing: border-box; width: max-content; max-width: min(340px, 100%); padding: 8px 12px; pointer-events: none;
    font-size: 13px; line-height: 1.45; color: var(--primary-text-color); background: var(--card-background-color, #fff);
    border: 1px solid var(--divider-color); border-radius: 8px; box-shadow: 0 2px 10px rgba(0, 0, 0, 0.35); }
  .linetip[hidden] { display: none; }
  .linetip p { margin: 0; }
  .linetip p + p { margin-top: 6px; padding-top: 6px; border-top: 1px solid var(--divider-color); }
  .updateline.lit, .moveline.lit, .beganline.lit, .restartline.lit, .nowline.lit { stroke-width: 4; }
  .changeline.lit { stroke-width: 7; }
  .outageband.lit { fill-opacity: 0.7; }
  .outageband.thin.lit { fill-opacity: 1; }
  .chart .axis { fill: var(--secondary-text-color); font-size: 12px; }
  /* The Response card (rules SIG-30, SIG-31). */
  .chart .faint { fill-opacity: 0.75; }
  .chart .barcount { fill: #fff; font-size: 13px; font-weight: 700; pointer-events: none; }
  .averageline.lit { stroke-width: 4; }
  .whichtwo { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 12px 26px; margin-top: 6px; }
  table.around th, table.around td { white-space: nowrap; }
  table.around td:nth-child(2) { white-space: normal; min-width: 150px; }
  table.around tr.hasmessages td { border-bottom: none; }
  table.around tr.messages td { padding-top: 0; color: var(--secondary-text-color); }
  @media (max-width: 600px) { table.around td:nth-child(2) { min-width: 96px; } table.around td:nth-child(3) { white-space: normal; min-width: 64px; } table.around th, table.around td { padding-left: 4px; padding-right: 6px; } }
  .whichtwo h4 { margin: 0 0 8px; font-size: 14px; font-weight: 600; }
  .whichrow { display: grid; grid-template-columns: minmax(90px, 30%) 1fr; gap: 10px; align-items: center; margin: 10px 0; font-size: 14px; }
  .whichbar { display: flex; flex-direction: column; gap: 3px; font-size: 13px; }
  .whichtrack { display: flex; gap: 2px; height: 14px; }
  .whichtrack i { display: block; height: 100%; border-radius: 2px; min-width: 2px; }
  .airbox { max-width: 940px; }
  .airchart .netname { font-size: 12px; font-weight: 500; paint-order: stroke;
    stroke: var(--card-background-color, #1c1c1c); stroke-width: 3px; stroke-linejoin: round; }
  .airchart text { font-family: inherit; }
  .chip[aria-disabled="true"] { opacity: 0.4; cursor: default; border-style: dashed; }
  .chip.mapbutton:disabled { opacity: 0.5; cursor: default; }
  /* A mute that is on (rule MUTE-09): filled, with its check mark, and
     still filled when it is set elsewhere and cannot be pressed here. */
  .chip.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .chip.on[aria-disabled="true"] { opacity: 1; border-style: solid; }
  /* The Integrations tab (rule MUTE-03): an excluded row is greyed,
     its mutes rest, and a recommendation reads under the name. */
  tr.excluded td { background: var(--secondary-background-color, rgba(127,127,127,0.08)); }
  tr.excluded .chip:not(.on) { opacity: 0.4; border-style: dashed; }
  .recommended { color: var(--warning-color, #b26a00); font-size: 13px; margin-top: 2px; line-height: 1.4; }
  td.trouble { color: var(--error-color, #db4437); }
  /* The five buttons share one line where there is room, and wrap onto
     a second on a narrow screen rather than widen the table: room for the
     first three keeps it to two lines. Each word stays whole. */
  .intbuttons { flex-wrap: wrap; gap: 6px; min-width: 346px; }
  .intbuttons .chip { white-space: nowrap; padding: 0 8px; text-align: center; }
  /* Each button keeps one width, lit or not, so they stand in columns. */
  .intbuttons .chip:nth-child(1) { min-width: 92px; }
  .intbuttons .chip:nth-child(2) { min-width: 134px; }
  .intbuttons .chip:nth-child(3) { min-width: 108px; }
  .intbuttons .chip:nth-child(4) { min-width: 114px; }
  .intbuttons .chip:nth-child(5) { min-width: 108px; }
  .figures th, .figures td { padding: 6px 8px; }
  /* Each battery week's dates under its name; on a phone the weeks are
     rows, newest first, and the wide table is put away (rule BAT-18). */
  .figures th .weekdates { display: block; font-size: 12px; font-weight: 400; letter-spacing: 0; margin-top: 2px; }
  .figrows .weekdates { white-space: nowrap; }
  .fignarrow { display: none; }
  .figkv { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; margin-bottom: 8px; }
  .figkv .k { font-size: 13px; letter-spacing: 0.04em; color: var(--secondary-text-color); }
  @media (max-width: 640px) {
    .figwide { display: none; }
    .fignarrow { display: block; }
  }
  /* A question Device Sentinel asks: an amber edge and tint, as the
     Active Recommendations button is, so it is not read as a card to
     acknowledge (rule BAT-06). */
  .rec.ask { border: 1px solid var(--warning-color, #ffa600); border-left: 6px solid var(--warning-color, #ffa600);
    background: rgba(255, 166, 0, 0.08); }
  .rec.ask h3 { color: var(--warning-color, #ffa600); font-weight: 600; }
  .askline { border-left: 6px solid var(--warning-color, #ffa600); background: rgba(255, 166, 0, 0.10);
    border-radius: 6px; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; margin-bottom: 8px; }
  .askline .q { color: var(--warning-color, #ffa600); font-weight: 600; }
  button.chip.yes { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .spelltitle { margin: 0; font-size: 22px; line-height: 1.25; font-weight: 500; }
  .spellhead { margin: 8px 0 0; font-size: 14px; font-weight: 600; }
  .spellcard { --spell-usual: rgba(127, 140, 150, 0.32); --spell-above: rgba(192, 127, 31, 0.45); --spell-worst: color-mix(in srgb, #ffb84d 45%, var(--primary-text-color)); }
  .squares { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 3px 8px; align-items: center; font-size: 12px; color: var(--secondary-text-color); }
  .squares .hours { display: grid; grid-template-columns: repeat(24, minmax(0, 1fr)); gap: 2px; }
  .squares .hourmarks { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); white-space: nowrap; }
  @media (max-width: 600px) { .squares .hourmarks div:nth-child(even) { visibility: hidden; } }
  .squares .square { height: 22px; border-radius: 2px; box-sizing: border-box; }
  .squares .square.none { border: 1px solid var(--divider-color); }
  .squares .square.later { background: none; }
  .squares .square.changed { border: 2px solid var(--purple-color, #926bc7); }
  .squares .weeks { display: grid; grid-auto-flow: column; grid-template-rows: repeat(7, 20px); gap: 2px; }
  .squares .weeks .square { height: 20px; }
  .squares .weekdays { display: grid; grid-template-rows: repeat(7, 20px); gap: 2px; line-height: 20px; }
  .squares .months { display: grid; gap: 2px; white-space: nowrap; }
  .squarekey { display: inline-block; width: 14px; height: 14px; border-radius: 2px; box-sizing: border-box; vertical-align: middle; margin-right: 6px; }
  .spells { display: flex; flex-direction: column; }
  @media (max-width: 600px) { table.turning th, table.turning td, table.weeks th, table.weeks td, table.rejoins th, table.rejoins td, table.offline th, table.offline td, table.reasons th, table.reasons td, table.roles th, table.roles td, table.latest th, table.latest td, table.ownfigures th, table.ownfigures td { padding-left: 4px; padding-right: 4px; letter-spacing: 0; } }
  .spell { display: flex; flex-wrap: wrap; gap: 4px 20px; padding: 10px 0; border-top: 1px solid var(--divider-color); line-height: 1.5; }
  .spell > div:first-child { flex: 1 1 250px; }
  .spell > div:last-child { flex: 3 1 330px; }
  .legend { display: flex; gap: 16px; flex-wrap: wrap; font-size: 13px; color: var(--secondary-text-color); align-items: center; }
  .legend .swatch { display: inline-block; width: 18px; vertical-align: middle; margin-right: 6px; }
  .readout { background: var(--secondary-background-color, rgba(127,127,127,0.1)); border-radius: 8px; padding: 10px 12px; min-height: 22px; }
  .small { font-size: 13px; color: var(--secondary-text-color); }
  /* The device page reads at one size (rule DASH-06): its secondary
     text, such as "heard by Device Sentinel 9m ago" and the heartbeat
     line, takes the page's size. Headings, the big figures, buttons,
     chips and the charts' own labels keep theirs.
     The heartbeat line is plain grey text and a sensor's name is in the
     page's own font, since a pill or monospace reads as a different
     size even at the same pixels. Other tabs are unchanged. */
  .pane.devpage { font-size: 15px; }
  .devpage .small, .devpage .legend, .devpage .actnote, .devpage .labelchip,
  .devpage .inuse, .devpage .entitylink, .devpage .hbtag { font-size: inherit; }
  .devpage .entitylink { font-family: inherit; }
  .devpage .hbtag { padding: 0; border-radius: 0; background: none; }
  .num { text-align: right; }
  .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
  .stat { border: 1px solid var(--divider-color); border-radius: 10px; padding: 12px 14px; }
  .stat .v { font-size: 22px; font-weight: 500; }
  .pagehead { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; }
  .pagehead h2 { margin: 0; font-size: 22px; font-weight: 500; }
  .links { display: flex; gap: 16px; flex-wrap: wrap; }
  h3.section { margin: 8px 0 0; font-size: 16px; font-weight: 500; }
  /* Its Way Home (rule DEV-21): down the page where it is narrow, across
     where the whole route fits. */
  .waybox { container-type: inline-size; }
  ol.way { list-style: none; margin: 6px 0 0; padding: 0; line-height: 1.4; }
  .way .stop { display: flex; align-items: center; gap: 12px; }
  .way .pic { flex: none; width: 44px; height: 44px; box-sizing: border-box; border: 1px solid var(--secondary-text-color); border-radius: 12px; display: grid; place-items: center; }
  .way .me .pic { border: 3px solid var(--primary-color); }
  .way .pic svg { width: 26px; height: 26px; fill: currentColor; }
  .way .kind { font-weight: 500; }
  .way .said { min-width: 0; overflow-wrap: anywhere; }
  .way .wrong { color: var(--error-color, #db4437); }
  .way .step { --way: var(--secondary-text-color); display: flex; align-items: center; min-height: 44px; margin: 3px 0 3px 21px; padding-left: 32px; position: relative; }
  .way .step.strong { --way: var(--success-color, #43a047); }
  .way .step.medium { --way: var(--info-color, #039be5); }
  .way .step.weak { --way: var(--error-color, #db4437); }
  .way .step.weak .word { color: var(--error-color, #db4437); font-weight: 500; }
  .way .step .line { position: absolute; left: 0; top: 0; bottom: 6px; border-left: 3px solid var(--way); }
  .way .step.weak .line { border-left-style: dashed; }
  .way .step .line::after { content: ""; position: absolute; left: -8px; bottom: -8px; border: 7px solid transparent; border-top: 9px solid var(--way); border-bottom: 0; }
  /* Where the whole route fits, a line joins each two stops, and from
     three stops on they go down and up by turns, so the names have room. */
  .way .step svg { display: none; }
  @container (min-width: 300px) { ol.way.w2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: 44px auto; row-gap: 6px; }
    ol.way.w2 .stop { display: contents; }
    ol.way.w2 .pic { justify-self: center; grid-column: var(--col); grid-row: 1; z-index: 1; background: var(--card-background-color, var(--primary-background-color)); }
    ol.way.w2 .said { grid-column: var(--col); grid-row: 2; align-self: start; text-align: center; padding: 0 4px; }
    ol.way.w2 .stop.mid .said { margin: 0 -28%; }
    ol.way.w2 .step { grid-column: 1 / -1; grid-row: 1; margin: 0; padding: 0; min-height: 0; display: block; }
    ol.way.w2 .step .line { display: none; }
    ol.way.w2 .step svg { display: block; position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
    ol.way.w2 .step .word { position: absolute; left: var(--at); top: 50%; transform: translate(-50%, -50%); z-index: 1; padding: 1px 8px; border-radius: 10px; font-size: 13px; white-space: nowrap; background: var(--card-background-color, var(--primary-background-color)); } }
  @container (min-width: 420px) { ol.way.w3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); grid-template-rows: auto 44px 62px 44px auto; row-gap: 0; }
    ol.way.w3 .stop { display: contents; }
    ol.way.w3 .pic { justify-self: center; grid-column: var(--col); grid-row: var(--picrow); z-index: 1; background: var(--card-background-color, var(--primary-background-color)); }
    ol.way.w3 .said { grid-column: var(--col); grid-row: var(--sayrow); align-self: var(--sayat); text-align: center; padding: 6px 4px; }
    ol.way.w3 .stop.mid .said { margin: 0 -28%; }
    ol.way.w3 .step { grid-column: 1 / -1; grid-row: 2 / 5; margin: 0; padding: 0; min-height: 0; display: block; }
    ol.way.w3 .step .line { display: none; }
    ol.way.w3 .step svg { display: block; position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
    ol.way.w3 .step .word { position: absolute; left: var(--at); top: 50%; transform: translate(-50%, -50%); z-index: 1; padding: 1px 8px; border-radius: 10px; font-size: 13px; white-space: nowrap; background: var(--card-background-color, var(--primary-background-color)); } }
  @container (min-width: 480px) { ol.way.w4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); grid-template-rows: auto 44px 62px 44px auto; row-gap: 0; }
    ol.way.w4 .stop { display: contents; }
    ol.way.w4 .pic { justify-self: center; grid-column: var(--col); grid-row: var(--picrow); z-index: 1; background: var(--card-background-color, var(--primary-background-color)); }
    ol.way.w4 .said { grid-column: var(--col); grid-row: var(--sayrow); align-self: var(--sayat); text-align: center; padding: 6px 4px; }
    ol.way.w4 .stop.mid .said { margin: 0 -28%; }
    ol.way.w4 .step { grid-column: 1 / -1; grid-row: 2 / 5; margin: 0; padding: 0; min-height: 0; display: block; }
    ol.way.w4 .step .line { display: none; }
    ol.way.w4 .step svg { display: block; position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
    ol.way.w4 .step .word { position: absolute; left: var(--at); top: 50%; transform: translate(-50%, -50%); z-index: 1; padding: 1px 8px; border-radius: 10px; font-size: 13px; white-space: nowrap; background: var(--card-background-color, var(--primary-background-color)); } }
  @container (min-width: 580px) { ol.way.w5 { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); grid-template-rows: auto 44px 62px 44px auto; row-gap: 0; }
    ol.way.w5 .stop { display: contents; }
    ol.way.w5 .pic { justify-self: center; grid-column: var(--col); grid-row: var(--picrow); z-index: 1; background: var(--card-background-color, var(--primary-background-color)); }
    ol.way.w5 .said { grid-column: var(--col); grid-row: var(--sayrow); align-self: var(--sayat); text-align: center; padding: 6px 4px; }
    ol.way.w5 .stop.mid .said { margin: 0 -28%; }
    ol.way.w5 .step { grid-column: 1 / -1; grid-row: 2 / 5; margin: 0; padding: 0; min-height: 0; display: block; }
    ol.way.w5 .step .line { display: none; }
    ol.way.w5 .step svg { display: block; position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
    ol.way.w5 .step .word { position: absolute; left: var(--at); top: 50%; transform: translate(-50%, -50%); z-index: 1; padding: 1px 8px; border-radius: 10px; font-size: 13px; white-space: nowrap; background: var(--card-background-color, var(--primary-background-color)); } }
  .way .step path.head { fill: var(--way); }
  .way .step line { stroke: var(--way); stroke-width: 3; }
  .way .step.weak line { stroke-dasharray: 7 5; }
  .sidecol { display: flex; flex-direction: column; gap: 12px; }
  /* The Networks tab and a network's page (rule DASH-17). */
  .netstate { display: inline-flex; align-items: center; gap: 8px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; }
  .tile { display: flex; justify-content: space-between; align-items: center; gap: 8px; min-height: 44px; padding: 8px 12px;
    border-radius: 8px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-text-color);
    font: inherit; cursor: pointer; text-align: left; }
  .tile strong { font-size: 18px; font-weight: 500; }
  .tile.some strong { color: var(--warning-color, #ffa600); }
  /* The two-column list on a network's page. Never the device page's
     table: as a grid, its rows sat one column to the right of Identity. */
  div.kv { display: grid; grid-template-columns: minmax(150px, max-content) 1fr; gap: 6px 16px; }
  .kv > .k { color: var(--secondary-text-color); }
  .notice { padding: 12px 14px; border-radius: 8px; border: 1px solid var(--warning-color, #ffa600);
    line-height: 1.5; }
  .notice strong { color: var(--warning-color, #ffa600); }
  .offlist { margin: 4px 0 0; padding-left: 18px; line-height: 1.8; }
  details.devlist > summary { cursor: pointer; color: var(--primary-color); padding: 6px 0; }
  tr.patternrow td { background: var(--secondary-background-color); line-height: 1.5; }
  tr.inpattern td:first-child { padding-left: 24px; }
`;

class DeviceSentinelPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "Daily Brief";
    // The dashboard's own Simple or Advanced switch (rule DASH-03): held
    // only while this page is open, and nothing is kept in the browser.
    // Leaving the dashboard, closing the window or reloading returns it
    // to the setting the status reply carries. Held on the dashboard
    // itself, never cleared when Home Assistant takes it out of a tab
    // hidden for five minutes and puts the same one back (rule DASH-03):
    // leaving for another page of Home Assistant builds a new dashboard
    // when it is opened again, which starts from the setting.
    this._modeChoice = null;
    // The Recommendations cards a person has open (rule REC-11): kept
    // while this dashboard is open, in memory only, so an answer or a
    // tick redraws the tab with the same cards open and the page where
    // it was. The address's ?open= opens its card once.
    this._openCards = new Set();
    this._openFromAddress = null;
    this._problemFilter = "all";
    this._problemSort = null;
    // The Recommendations tab's chips (rule REC-08): it opens on Open.
    this._recFilter = "open";
    this._recStay = new Set();
    // The Settings page (rule DASH-22): which headings are open and the
    // changes not yet saved, kept while the dashboard is open.
    this._settingsOpen = new Set();
    this._settingsDraft = {};
    this._settingsSaid = {};
    this._integrationFilter = "all";
    this._integrationSort = null;
    this._base = "/device-sentinel";
    this._view = null;
    this._page = null;
    this._deviceFilter = "all";
    this._deviceType = "";
    this._deviceSort = null;
    // The Devices tab's search, area and label (rule DASH-12).
    this._deviceSearch = "";
    this._deviceArea = "";
    this._deviceLabel = "";
    // One network and one problem group, set from a network's counts
    // (rule DASH-17).
    this._deviceNetwork = "";
    this._deviceGroup = "";
    // The graphs' range carries from one device page to the next.
    this._range = "all";
    this._hover = null;
    this._responseDay = null;
    this._tableOpen = false;
    this._briefDay = null;
    this._liveTimer = null;
    // Kept live: off at every start; two presses of Refresh turn it on
    // (rule DASH-02). Apart from the device page's own minute timer.
    this._keepLive = false;
    this._lastPress = 0;
    this._keepLiveTimer = null;
    this._keepLiveAt = 0;
    this._keepLiveHeld = false;
    this._reading = false;
    this._started = false;
    this._snapshot = null;
    this._shownMarker = null;
    this._latestMarker = null;
    this._unsubscribe = null;
    this._narrow = false;
    // Whether this tab runs an older dashboard than the one served.
    this._updated = false;
    this._onUpdated = (event) => {
      // Only the word a copy of this file sends: a detail naming its file,
      // or null where its browser could not say. Anything else is not this file's.
      const detail = event && event.detail;
      if (!detail || typeof detail !== "object" || !("file" in detail)) return;
      const file = detail.file;
      if (file !== null && typeof file !== "string") return;
      // Another copy running at all means Home Assistant loaded a file
      // at a new address; only a copy that names this very file is not.
      if (file && panelLoadedFrom && file === panelLoadedFrom) return;
      this._showUpdated();
    };
  }

  set hass(hass) {
    this._hass = hass;
    // Home Assistant's own language and zone; the viewer's stored
    // choices are read with the rest of the page, and again when the
    // viewer changes them (rule GEN-11).
    CLOCK.houseLanguage = hass && hass.config ? hass.config.language : undefined;
    CLOCK.serverZone = hass && hass.config ? hass.config.time_zone : undefined;
    const locale = JSON.stringify((hass && hass.locale) || {});
    if (this._started && locale !== this._localeSeen) this._refresh();
    this._localeSeen = locale;
    if (this._menu) this._menu.hass = hass;
    // Entity states arrive with every hass update, so the readings on
    // a device page redraw the moment one changes.
    if (this._readingCells && this._view && this._view.kind === "device") this._paintReadings();
    if (!this._started) {
      this._started = true;
      this._build();
      this._refresh();
      this._subscribe();
    }
  }

  set route(route) {
    // The firmware history belongs to the page it was opened on.
    this._closeDialog();
    if (route && route.prefix) this._base = route.prefix;
    const path = (route && route.path) || "";
    const integration = /^\/integration\/([^/]+)/.exec(path);
    const device = /^\/device\/([^/]+)/.exec(path);
    // A network's page (rule DASH-17).
    const network = /^\/network\/([^/]+)/.exec(path);
    // The Settings page (rule DASH-22), opened from the menu.
    const settingsPage = /^\/settings\/?$/.test(path);
    const next = settingsPage ? { kind: "settings" } : integration
      ? { kind: "integration", domain: decodeURIComponent(integration[1]) }
      : device ? { kind: "device", id: decodeURIComponent(device[1]) }
        : network ? { kind: "network", id: decodeURIComponent(network[1]) } : null;
    // A device or integration page carries, in its address, the page
    // it was opened from: a tab, or another page with an origin of its
    // own. Its back link leads to that page, and its highlighted tab is
    // the one the chain began on, so a reload keeps both. Opened from
    // anywhere else, it belongs to Devices or Integrations. A plain
    // address names its tab; one that names nothing falls back to the
    // Daily Brief.
    const from = next ? new URLSearchParams(window.location.search).get("from") || "" : "";
    const slug = path.replace(/^\/+|\/+$/g, "");
    // A folded tab's old address opens the tab it joined, so a bookmark
    // still works: Classification's on the devices it listed as set aside
    // (rule DASH-12), the Problem List's on the Daily Brief (rule DASH-02).
    if (!next && OLD_SLUGS[slug]) {
      if (slug === "classification") this._chooseDeviceChip("aside");
      history.replaceState(null, "", this._tabPath(OLD_SLUGS[slug]));
      // Home Assistant's router learns the new address, so it never
      // hands this page the old one again.
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
    }
    // The notification card's link asks for today once: the marker is
    // read here and taken off the address, so the link always opens
    // today's Problem List, and Home Assistant handing the page the same
    // address again keeps the day shown (rules NOTE-11, DASH-02).
    const params = new URLSearchParams(window.location.search);
    const askedToday = !next && params.get("open") === "today";
    // The card's link opens the Daily Brief at the Problem List
    // (rule NOTE-11): the brief scrolls there once it is drawn.
    if (askedToday) this._toProblemList = true;
    if (askedToday) {
      params.delete("open");
      const rest = params.toString();
      history.replaceState(null, "", `${window.location.pathname}${rest ? `?${rest}` : ""}`);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: true } }));
    }
    const tab = next
      ? rootTab(from) || ({ device: "Devices", network: "Networks", settings: this._tab || "Daily Brief" }[next.kind] || "Integrations")
      : TAB_BY_SLUG[slug] || "Daily Brief";
    const changed = JSON.stringify(next) !== JSON.stringify(this._view)
      || tab !== this._tab || from !== this._from;
    // The Send to Battery Notes offer belongs to the save that made it:
    // leaving the tab ends it (rule DEV-09).
    if (changed) this._recReport = null;
    // Coming to the Daily Brief from another tab opens it on today, so
    // the Problem List is the one to act on; Back, Forward, Refresh and a
    // page opened from the brief and left keep the day shown (rule DASH-02).
    const toToday = !next && tab === "Daily Brief" && Boolean(this._briefDay)
      && (this._tab !== "Daily Brief" || askedToday);
    // Coming to Recommendations from another tab opens it on Open; a
    // device page opened from it and left keeps the chip (rule REC-08).
    if (tab === "Recommendations" && this._tab !== "Recommendations") {
      this._recFilter = "open";
      this._recStay = new Set();
    }
    this._view = next;
    this._tab = tab;
    this._from = from;
    this._origin = readOrigin(from);
    if (this._started && changed) {
      this._paintTabs();
      this._openView();
      if (toToday) this._briefGo(null);
    } else if (this._started && toToday) {
      this._briefGo(null);
    }
  }

  _tabPath(name) {
    return name === "Daily Brief" ? this._base : `${this._base}/${TAB_SLUG[name]}`;
  }

  // The address of the page on screen, as an origin for the next one:
  // a tab's slug, or this page's own address with its own origin.
  _here() {
    if (!this._view) return TAB_SLUG[this._tab];
    const id = this._view.kind === "integration" ? this._view.domain : this._view.id;
    const own = this._from ? `?from=${encodeURIComponent(this._from)}` : "";
    return `/${this._view.kind}/${encodeURIComponent(id)}${own}`;
  }

  _devicePath(id) {
    return `${this._base}/device/${encodeURIComponent(id)}?from=${encodeURIComponent(this._here())}`;
  }

  // A device's name as a link: to its page here when Device Sentinel has
  // one, which a watched device has and one it once watched keeps until
  // its history goes; to Home Assistant's own device page for any other
  // device still in Home Assistant; and plain words for one removed from
  // it. So a name never opens "no record", and Previous and Next pass by
  // what has no page here (rule DASH-12). Without the tab's lists to go
  // by, the page here.
  _deviceLink(name, id) {
    const where = this._pageOf(id);
    if (where === "here") return this._link(name, this._devicePath(id));
    return where === "home_assistant" ? this._link(name, `/config/devices/device/${encodeURIComponent(id)}`) : name;
  }

  // A name in a list of devices Device Sentinel knows: its page here,
  // unless it is known to have none here, when Home Assistant's own page
  // opens instead (rule DASH-12).
  _nameLink(name, id) {
    return this._pageOf(id) === "home_assistant"
      ? this._link(name, `/config/devices/device/${encodeURIComponent(id)}`)
      : this._link(name, this._devicePath(id));
  }

  // Where a device's name leads (rule DASH-12): "here" for a device with
  // a page on this dashboard, "home_assistant" for one still in Home
  // Assistant with none here, null for one removed. Without the tabs'
  // lists to go by, here.
  _pageOf(id) {
    const snap = this._snapshot;
    if (!snap || !snap.devices || !Array.isArray(snap.devices.rows) || !snap.classification) return "here";
    const excluded = (snap.devices.excluded || []).find((row) => row.device_id === id);
    const found = (snap.classification.rows || []).find((row) => row.device_id === id);
    if (snap.devices.rows.some((row) => row.device_id === id) || (excluded && excluded.page) || (found && (found.watched || found.page))) {
      return "here";
    }
    return excluded || found ? "home_assistant" : null;
  }

  _integrationPath(domain) {
    return `${this._base}/integration/${encodeURIComponent(domain)}?from=${encodeURIComponent(this._here())}`;
  }

  _networkPath(key) {
    return `${this._base}/network/${encodeURIComponent(key)}?from=${encodeURIComponent(this._here())}`;
  }

  // The Devices tab, filtered to one network and, if given, one problem
  // group, opened from a network's counts (rule DASH-17).
  _devicesOnNetwork(key, group, problems = false) {
    this._deviceFilter = problems ? "problem" : "all";
    this._chipFinders = {};
    this._deviceType = "";
    this._deviceArea = "";
    this._deviceLabel = "";
    this._deviceSearch = "";
    this._deviceNetwork = key || "";
    this._deviceGroup = group || "";
    this._navigate(this._tabPath("Devices"));
  }

  // The link at the top of a device or integration page: the page it
  // was opened from, by name, or its tab when it came from a tab or
  // from nowhere the address can name.
  _backLink() {
    const origin = this._origin;
    if (origin && origin.kind) {
      const name = origin.kind === "integration" ? this._integrationName(origin.id)
        : origin.kind === "network" ? this._networkName(origin.id) : this._deviceName(origin.id);
      return this._link(`\u2039 ${name}`, `${this._base}${origin.path}`);
    }
    return this._link(`\u2039 ${this._tab}`, this._tabPath(this._tab));
  }

  _integrationName(domain) {
    const rows = (this._snapshot && this._snapshot.integrations && this._snapshot.integrations.rows) || [];
    const row = rows.find((r) => r.domain === domain);
    return row ? row.name : domain;
  }

  _networkName(key) {
    const rows = (this._snapshot && this._snapshot.networks && this._snapshot.networks.rows) || [];
    const row = rows.find((r) => r.key === key);
    return row ? row.name : "Network";
  }

  _deviceName(id) {
    const rows = (this._snapshot && this._snapshot.classification && this._snapshot.classification.rows) || [];
    const row = rows.find((r) => r.device_id === id);
    return row ? row.name : "Device";
  }

  async _fetchView() {
    const view = this._view;
    if (!view) return null;
    try {
      if (view.kind === "network") return await this._call({ type: "device_sentinel/network", key: view.id });
      if (view.kind === "settings") {
        return await this._call({ type: "device_sentinel/settings", ...(this._hass && this._hass.language ? { language: this._hass.language } : {}) });
      }
      return view.kind === "device"
        ? await this._call({ type: "device_sentinel/device", device_id: view.id })
        : await this._call({ type: "device_sentinel/integration", domain: view.domain });
    } catch (err) {
      if (err.code !== "not_found") return { error: String(err.message || err) };
      return {
        error: view.kind === "device"
          ? "Device Sentinel has no record of that device."
          : view.kind === "network" ? "This house has no such network."
            : "No device belongs to that integration.",
      };
    }
  }

  _setLive() {
    // A device page is the one live view: it asks again every minute,
    // on the integration's own tick, and stops when left.
    const live = this._view && this._view.kind === "device";
    if (live && !this._liveTimer) {
      this._liveTimer = setInterval(async () => {
        if (!this._view || this._view.kind !== "device") return;
        this._page = await this._fetchView();
        this._paintPane();
      }, LIVE_SECONDS * 1000);
    } else if (!live && this._liveTimer) {
      clearInterval(this._liveTimer);
      this._liveTimer = null;
    }
  }

  async _openView() {
    this._hover = null;
    this._responseDay = null;
    this._setLive();
    if (!this._view) {
      this._page = null;
      this._paintPane();
      return;
    }
    this._pane.replaceChildren(el("p", { class: "muted" }, "Loading."));
    this._page = await this._fetchView();
    this._paintPane();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  connectedCallback() {
    window.addEventListener(UPDATED_EVENT, this._onUpdated);
    // Back on the page: the Maintenance Mode countdown runs again.
    if (this._maintButton && this._snapshot) this._paintMaintButton();
    if (this._started && !this._unsubscribe) this._subscribe();
  }

  disconnectedCallback() {
    this._closeDialog();
    window.removeEventListener(UPDATED_EVENT, this._onUpdated);
    if (this._maintTimer) {
      clearInterval(this._maintTimer);
      this._maintTimer = null;
    }
    if (this._liveTimer) {
      clearInterval(this._liveTimer);
      this._liveTimer = null;
    }
    clearTimeout(this._mapTimer);
    this._setKeepLive(false);
    if (this._unsubscribe) {
      this._unsubscribe();
      this._unsubscribe = null;
    }
  }

  _call(message) {
    return this._hass.callWS(message);
  }

  async _subscribe() {
    try {
      this._unsubscribe = await this._hass.connection.subscribeMessage(
        (event) => {
          this._noteServed(event.panel);
          this._latestMarker = event.marker;
          this._paintRefresh();
          this._keepLiveRead();
        },
        { type: "device_sentinel/subscribe_changes" },
      );
    } catch (err) {
      this._unsubscribe = null;
    }
  }

  // The dashboard file the server says it serves (rule DASH-14). The first one
  // heard stands for this copy when the browser could not name it.
  _noteServed(file) {
    if (typeof file !== "string" || !file) return;
    if (panelLoadedFrom === null) {
      panelLoadedFrom = file;
      return;
    }
    if (file !== panelLoadedFrom) this._showUpdated();
  }

  _showUpdated() {
    this._updated = true;
    if (!this._body || this._notice) return;
    this._notice = el("div", { class: "updated", role: "status" },
      el("span", {}, "Device Sentinel was updated. Reload this page to use the new version."),
      el("button", { class: "pill", type: "button", onclick: () => window.location.reload() }, "Reload"));
    this._body.prepend(this._notice);
  }

  // The list a device page's Previous and Next step through, kept by a
  // page that sets its own order (rule DASH-09).
  _keepList(key, ids) {
    this._lists = { ...(this._lists || {}), [key]: ids };
    this._ownLists = new Set([...(this._ownLists || []), key]);
  }

  // A device opened from a page that keeps no list of its own steps
  // through the devices of the list it was pressed in (a table, a list,
  // a card), in the order shown, so Next never leaves that list; pressed
  // outside any, through every device the page links to (rule DASH-07).
  _captureList(path, anchor = null) {
    const base = `${this._base}/device/`;
    if (typeof path !== "string" || !path.startsWith(base) || !this._pane) return;
    const here = this._here();
    const from = (url) => new URL(url, window.location.origin).searchParams.get("from") || "";
    if (from(path) !== here || (this._ownLists && this._ownLists.has(here))) return;
    const section = anchor && typeof anchor.closest === "function" ? anchor.closest("tbody, ul, ol, .kv, article") : null;
    const scope = section && this._pane.contains(section) ? section : this._pane;
    const ids = [];
    for (const a of scope.querySelectorAll("a[href]")) {
      const href = a.getAttribute("href");
      if (!href.startsWith(base) || from(href) !== here) continue;
      const id = decodeURIComponent(href.slice(base.length).split("?")[0]);
      if (id && !ids.includes(id)) ids.push(id);
    }
    if (ids.length) this._lists = { ...(this._lists || {}), [here]: ids };
  }

  _navigate(path, anchor = null) {
    this._captureList(path, anchor);
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  // A Matter device's Thread rows on its page (rule STACK-18): a hint read
  // from the Matter server's map, never proof it is alive.
  _threadRows(t) {
    const carries = Number.isInteger(t.carries) && t.carries > 0
      ? `, ${t.carries} ${t.carries === 1 ? "device routes" : "devices route"} through it` : "";
    const rows = [["Thread Role", el("div", { class: "actcol" },
      el("span", {}, `${t.role_words || "Unknown"}${carries}`),
      el("span", { class: "muted small" }, "Read from the Matter server's network map, which can lag a few minutes."),
      typeof t.map_path === "string" && t.map_path.startsWith("/config/")
        ? this._link("Open Home Assistant's Matter map", t.map_path) : null)]];
    if (t.link && THREAD_STRENGTH[t.link.strength]) {
      rows.push(["Thread Link", `${THREAD_STRENGTH[t.link.strength]} to ${t.link.to || "an unknown router"}`]);
    }
    return rows;
  }

  // How many of each kind a Thread network holds, the kinds it has only,
  // in the words its table's ROLE column uses (rule STACK-18):
  // "2 border routers, 1 router-eligible end device, 6 sleepy end devices".
  _threadCounts(t) {
    const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
    return [
      [t.border_routers, "border router", "border routers"],
      [t.routers, "router", "routers"],
      [t.router_eligible, "router-eligible end device", "router-eligible end devices"],
      [t.end_devices, "end device", "end devices"],
      [t.sleepy, "sleepy end device", "sleepy end devices"],
    ].filter(([n]) => Number.isInteger(n) && n > 0).map(([n, one, many]) => count(n, one, many)).join(", ");
  }

  // The Thread network on the Matter network page (rule STACK-18): how
  // many of each kind, and in
  // Advanced each border router and router with what it carries.
  _threadCard(t, simple) {
    if (!t || !Array.isArray(t.rows)) return null;
    const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
    const counts = this._threadCounts(t) || "no devices on the map yet";
    const names = Array.isArray(t.networks) && t.networks.length ? ` (${t.networks.join(", ")})` : "";
    const table = simple || !t.rows.length ? null : el("div", { class: "scroll" }, el("table", { "data-shares": "thread" },
      el("thead", {}, el("tr", {}, ...["ROUTER", "ROLE", "CARRIES", "LINK"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...t.rows.map((row) => el("tr", {},
        el("td", {}, row.device_id ? this._deviceLink(row.name, row.device_id) : row.name),
        el("td", {}, row.role || "Router"),
        el("td", {}, count(Number.isInteger(row.carries) ? row.carries : 0, "device", "devices")),
        el("td", {}, THREAD_STRENGTH[row.link] || el("span", { class: "muted" }, "Not shown")))))));
    return el("div", { "data-thread": "card" },
      el("h3", { class: "section" }, "Thread"),
      el("p", { style: "margin:0;line-height:1.5" }, `Your Thread network${names}: ${counts}.`),
      table,
      el("p", { class: "muted", style: "margin:0;line-height:1.5" },
        "Read from the Matter server's network map, which can lag a few minutes. ",
        typeof t.map_path === "string" && t.map_path.startsWith("/config/")
          ? this._link("Open Home Assistant's Matter map", t.map_path) : null));
  }

  // The Thread card, or nothing where a map cannot be drawn: the rest of
  // the page still shows.
  _threadCardSafe(t, simple) {
    try {
      return this._threadCard(t, simple);
    } catch (err) {
      return null;
    }
  }

  // A temperature kept in °C, in the unit Home Assistant is set to.
  _temperatureWords(celsius) {
    const unit = this._hass && this._hass.config && this._hass.config.unit_system
      ? this._hass.config.unit_system.temperature : "\u00b0C";
    const minus = (n) => (n < 0 ? `\u2212${Math.abs(n)}` : `${n}`);
    return unit === "\u00b0F" ? `${minus(Math.round(celsius * 9 / 5 + 32))} \u00b0F` : `${minus(Math.round(celsius))} \u00b0C`;
  }

  _link(text, path) {
    return el("a", {
      href: path,
      onclick: (ev) => {
        ev.preventDefault();
        this._navigate(path, ev.currentTarget);
      },
    }, text);
  }

  // How a device never judged for freezing is judged: "Judged by its
  // hub, Garage Smart Bridge", the name a link to
  // the hub's page here, or Home Assistant's when the hub is not
  // watched; or "Judged by its connection". Null for any other device.
  _judgedByWords(judged, stop = "") {
    if (!judged) return null;
    if (judged.how === "hub") {
      const path = judged.hub_page ? this._devicePath(judged.hub_id)
        : `/config/devices/device/${encodeURIComponent(judged.hub_id)}`;
      return el("span", {}, "Judged by its hub, ", this._link(judged.hub_name || "its hub", path), stop);
    }
    return el("span", {}, `Judged by its connection${stop}`);
  }

  _build() {
    const root = this.shadowRoot;
    root.append(el("style", {}, STYLE));
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    // Print, then the ⋮ menu, at the top right as on Home Assistant's
    // own pages. The menu holds what writes or sends, and Settings,
    // which goes to the integration's own page, where Configure is one
    // click away: Home Assistant gives a custom panel no supported way
    // to open the options dialog itself (rule DASH-20). The toolbar is
    // not part of a printout.
    const printer = el("button", {
      class: "print", type: "button", title: "Print this page", "aria-label": "Print this page",
      onclick: () => this._print(),
    }, svg("svg", { width: "24", height: "24", viewBox: "0 0 24 24", "aria-hidden": "true" },
      svg("path", { d: PRINTER_PATH, fill: "currentColor" })));
    const settings = "/config/integrations/integration/device_sentinel";
    this._sendBriefItem = el("button", { type: "button", role: "menuitem", onclick: () => this._menuAction("send_brief") }, "Send Brief");
    this._sendBriefWhy = el("div", { class: "why", hidden: "" }, "No Daily Brief target is set. Choose one in Notifications and Daily Brief.");
    this._moreMenu = el("div", { class: "menu", role: "menu", hidden: "" },
      this._sendBriefItem, this._sendBriefWhy,
      el("button", { type: "button", role: "menuitem", onclick: () => this._menuAction("regenerate_reports") }, "Regenerate Reports"),
      el("button", { type: "button", role: "menuitem", class: "settings", onclick: () => {
        this._toggleMore(false);
        // The Settings page for an administrator (rule DASH-22); anyone
        // else is sent to the integration's own page, as before.
        const admin = !(this._hass && this._hass.user) || this._hass.user.is_admin !== false;
        this._navigate(admin ? `${this._base}/settings` : settings);
      } }, "Settings"));
    this._moreButton = el("button", { class: "dots", type: "button", "aria-label": "More actions", "aria-haspopup": "menu",
      "aria-expanded": "false", title: "More actions", onclick: (ev) => { ev.stopPropagation(); this._toggleMore(); } },
    svg("svg", { width: "24", height: "24", viewBox: "0 0 24 24", "aria-hidden": "true" },
      svg("path", { d: DOTS_PATH, fill: "currentColor" })));
    this._moreNote = el("span", { class: "note", role: "status" });
    const more = el("div", { class: "more" }, this._moreButton, this._moreMenu);
    root.addEventListener("click", () => this._toggleMore(false));
    root.addEventListener("keydown", (ev) => { if (ev.key === "Escape") this._toggleMore(false); });
    // A live read held while someone typed runs once they leave the box.
    root.addEventListener("focusout", () => {
      if (!this._keepLiveHeld) return;
      this._keepLiveHeld = false;
      setTimeout(() => this._keepLiveRead(), 0);
    });
    root.append(el("div", { class: "toolbar" }, this._menu, "Device Sentinel", this._moreNote, printer, more));

    this._statusRow = el("section", { class: "status", "aria-label": "Status" });
    this._refreshButton = el("button", { class: "pill refresh", type: "button", onclick: () => this._pressRefresh() }, "Refresh");
    this._maintButton = el("button", { class: "pill", type: "button", onclick: () => this._maintenance() }, "Start Maintenance Mode");
    this._minutes = el("select", { "aria-label": "Maintenance length" });
    this._asOf = el("span", { class: "asof" });
    // One highlighted button (rule DASH-02): the recommendations not yet
    // acknowledged, hidden at zero, opening the tab.
    this._activeButton = el("button", { class: "pill active-recs", type: "button", hidden: "",
      onclick: () => this._navigate(this._tabPath("Recommendations")) }, "");
    const actions = el(
      "section",
      { class: "actions", "aria-label": "Actions" },
      this._refreshButton,
      el("div", { class: "maint" }, this._maintButton, this._minutes),
      this._activeButton,
      this._modeSwitch = el("div", { class: "modes", role: "group", "aria-label": "Dashboard" }),
      this._asOf,
    );

    this._tabRow = el("div", { class: "tabs", role: "tablist", "aria-label": "Reports" });
    this._pane = el("div", { class: "pane", role: "tabpanel" });
    // A part left out (null) is dropped rather than drawn as the word
    // "null", on every tab and page the pane shows.
    const draw = this._pane.replaceChildren.bind(this._pane);
    this._pane.replaceChildren = (...parts) => draw(...parts.filter((part) => part !== null && part !== undefined && part !== false));
    // Every table the pane gains is pinned as it arrives, whichever tab,
    // page, filter or sort drew it, before the browser lays it out.
    new MutationObserver((records) => {
      for (const record of records) {
        for (const node of record.addedNodes) {
          if (node.nodeType !== Node.ELEMENT_NODE) continue;
          if (node.tagName === "TABLE") pinTable(node);
          node.querySelectorAll("table").forEach(pinTable);
        }
      }
    }).observe(this._pane, { childList: true, subtree: true });
    // The release running, linked to its notes (rule DASH-15), so a
    // person sees which one this is without opening Settings or the Marketplace.
    this._release = el("p", { class: "release" });
    this._body = el("div", { class: "body" },
      el("div", { class: "head" }, this._statusRow, actions),
      el("div", { class: "card" }, this._tabRow, this._pane),
      this._release);
    root.append(this._body);
    if (this._updated) this._showUpdated();
    this._paintTabs();
  }

  _print() {
    // The current tab or page, copied into a hidden frame and printed
    // from there, so the printout holds only what is on screen and not
    // Home Assistant's sidebar and bars. Built with DOM calls, as the
    // rest of the page is: nothing is written as markup.
    const view = this._view && this._view.kind === "device" && this._page && this._page.identity
      ? this._page.identity.name
      : this._view && (this._view.kind === "integration" || this._view.kind === "network") && this._page && this._page.name
        ? this._page.name
        : this._tab;
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.setAttribute("tabindex", "-1");
    // Off the side of the screen rather than hidden: a browser will
    // not print a frame it treats as not rendered, and prints the
    // whole page instead, sidebar and all.
    frame.style.cssText = "position:fixed;left:-10000px;top:0;width:1100px;height:600px;border:0;opacity:0";
    // On the page's own body, where every browser gives a frame a
    // document of its own; it is hidden, and removed after printing.
    document.body.append(frame);
    const doc = frame.contentDocument;
    doc.title = `Device Sentinel: ${view}`;
    const style = doc.createElement("style");
    style.textContent = STYLE + PRINT_STYLE;
    doc.head.append(style);
    const head = doc.createElement("div");
    head.className = "printhead";
    const title = doc.createElement("h1");
    title.textContent = `Device Sentinel: ${view}`;
    const when = doc.createElement("p");
    // The same long form as the header, so screen and paper agree.
    const taken = this._snapshot ? longMoment(this._snapshot.at) : "";
    when.textContent = `${taken ? `Data as of ${taken}. ` : ""}Printed ${longMoment(new Date())}.`;
    head.append(title, when);
    doc.body.append(head, doc.importNode(this._pane, true));
    // A browser names the PDF after the tab's title, not the print
    // view's, so the tab carries the name for the moment of printing.
    const tabTitle = document.title;
    const stamp = new Date();
    const at = clockParts(stamp);
    document.title = `Device Sentinel - ${view} - ${houseDay(stamp)} ${at.hour.padStart(2, "0")}${at.minute}`;
    const done = () => {
      document.title = tabTitle;
      frame.remove();
    };
    frame.contentWindow.addEventListener("afterprint", done);
    setTimeout(done, 60000);
    frame.contentWindow.focus();
    frame.contentWindow.print();
    // The name is taken when printing starts, so the tab's own title
    // goes back at once rather than waiting for the dialog to close.
    document.title = tabTitle;
  }

  async _refresh() {
    // Reading: greyed, but still pressable, so a second press can keep
    // the page live and a press while live always stops it (rule DASH-02).
    this._reading = true;
    this._refreshButton.classList.add("reading");
    this._areaChoices = null;
    try {
      const askedDay = this._briefDay;
      const heavy = this._heavyTab();
      const [status, classification, problems, recommendations, integrations, networks, devices, brief, battery, signal, stored] = await Promise.all([
        this._call({ type: "device_sentinel/status" }),
        this._call({ type: "device_sentinel/classification" }),
        this._call({ type: "device_sentinel/problem_list" }),
        this._call({ type: "device_sentinel/recommendations" }),
        this._call({ type: "device_sentinel/integrations" }),
        // The Networks tab alone goes without if its answer fails, so
        // every other tab still draws (rule DASH-17).
        this._call({ type: "device_sentinel/networks" }).catch(() => ({ rows: [], failed: true })),
        this._call({ type: "device_sentinel/devices" }),
        this._call({ type: "device_sentinel/brief", ...(askedDay ? { day: askedDay } : {}) }),
        // The two that take the most work are read only while their tab
        // is open, and otherwise when it is opened (rule DASH-02).
        heavy === "battery" ? this._call({ type: "device_sentinel/battery_trends" }) : null,
        heavy === "signal" ? this._call({ type: "device_sentinel/signal_trends" }) : null,
        // The viewer's time and date choices as Home Assistant stores
        // them; none saved, or none readable, leaves Home Assistant's own.
        this._call({ type: "frontend/get_user_data", key: "language" }).catch(() => null),
      ]);
      const chosen = stored && stored.value;
      CLOCK.locale = chosen && typeof chosen === "object" ? chosen : {};
      // A day stepped to while this was asked keeps its own brief.
      const shownBrief = askedDay === this._briefDay ? brief : (this._snapshot && this._snapshot.brief) || brief;
      this._snapshot = { status, classification, problems, recommendations, integrations, networks, devices, brief: shownBrief, battery, signal, at: new Date() };
      this._noteServed(status.panel);
      // The Settings page is read when opened and after its own save,
      // never on a live update, so nothing typed is drawn over.
      const settingsRead = this._view && this._view.kind === "settings" && this._page && Array.isArray(this._page.headings);
      if (this._view && !settingsRead) this._page = await this._fetchView();
      this._shownMarker = status.marker;
      if (this._latestMarker === null || this._latestMarker < status.marker) this._latestMarker = status.marker;
      this._paintStatus();
      this._paintPane();
    } catch (err) {
      this._pane.replaceChildren(el("p", { class: "error" }, `Device Sentinel did not answer: ${err.message || err.code || err}`));
    } finally {
      this._reading = false;
      this._refreshButton.classList.remove("reading");
      this._paintRefresh();
    }
  }

  // The open tab, where it is one of the two read when opened.
  _heavyTab() {
    return this._view ? null : { "Battery Trends": "battery", "Signal Trends": "signal" }[this._tab] || null;
  }

  // Read one of them, for a tab just opened, and draw it once it is here
  // if the tab is still open. A refresh in between brings its own.
  async _loadHeavy(slot) {
    const snapshot = this._snapshot;
    this._pane.replaceChildren(el("p", { class: "muted" }, "Loading."));
    if (this._loading === snapshot && this._loadingSlot === slot) return;
    this._loading = snapshot;
    this._loadingSlot = slot;
    let page = null;
    let failed = null;
    try {
      page = await this._call({ type: `device_sentinel/${slot}_trends` });
    } catch (err) {
      failed = err;
    }
    if (this._loading === snapshot && this._loadingSlot === slot) this._loading = null;
    if (page) snapshot[slot] = page;
    if (this._snapshot !== snapshot || this._heavyTab() !== slot) return;
    if (failed) this._pane.replaceChildren(el("p", { class: "error" }, `Device Sentinel did not answer: ${failed.message || failed.code || failed}`));
    else this._paintPane();
  }

  // The button says what pressing it does; open, with the minutes left,
  // counted down each half minute while it is open (rule DASH-02).
  _paintMaintButton() {
    const open = this._maintOpen();
    const maint = open ? this._snapshot.status.maintenance : null;
    const until = open ? new Date(maint.until).getTime() : NaN;
    const left = Number.isFinite(until) ? Math.max(1, Math.ceil((until - Date.now()) / 60000)) : null;
    this._maintButton.textContent = !open ? "Start Maintenance Mode"
      : left === null ? "End Maintenance Mode" : `End Maintenance Mode (${left} min left)`;
    if (open && !this._maintTimer) this._maintTimer = setInterval(() => this._paintMaintButton(), 30000);
    else if (!open && this._maintTimer) {
      clearInterval(this._maintTimer);
      this._maintTimer = null;
      // The window ran out while the page was open: read the house
      // again, so the tile and the length list say so too.
      this._refresh();
    }
  }

  // Open, and not yet past its end: a window that has run out reads as
  // off, so the button never offers to end what has ended.
  _maintOpen() {
    const maint = this._snapshot && this._snapshot.status && this._snapshot.status.maintenance;
    if (!maint || !maint.open) return false;
    const until = new Date(maint.until).getTime();
    return !Number.isFinite(until) || until > Date.now();
  }

  _paintRefresh() {
    const fresh = this._latestMarker !== null && this._shownMarker !== null && this._latestMarker > this._shownMarker;
    this._refreshButton.classList.toggle("new", fresh && !this._keepLive);
    this._refreshButton.classList.toggle("live", this._keepLive);
    this._refreshButton.textContent = this._keepLive ? "Live" : fresh ? "Refresh: new data" : "Refresh";
    this._refreshButton.title = this._keepLive
      ? "Live: this page reads new figures as they come. Press to stop."
      : this._pastDay() ? "Press to read the figures again." : "Press twice to keep this page live.";
  }

  // A past day of the Daily Brief never changes, so it is never live.
  _pastDay() {
    return Boolean(this._briefDay) && this._tab === "Daily Brief" && !this._view;
  }

  // One press reads the page again; a second within half a second keeps
  // it live, and a press while live stops it (rule DASH-02).
  _pressRefresh() {
    const now = Date.now();
    if (this._keepLive) {
      this._setKeepLive(false);
      return;
    }
    if (now - this._lastPress < KEEP_LIVE_DOUBLE_PRESS_MS && !this._pastDay()) {
      this._lastPress = 0;
      this._setKeepLive(true);
      return;
    }
    this._lastPress = now;
    // A single press while a read is under way waits for that read.
    if (!this._reading) this._refresh();
  }

  _setKeepLive(on) {
    this._keepLive = Boolean(on);
    this._keepLiveHeld = false;
    if (this._keepLiveTimer) {
      clearTimeout(this._keepLiveTimer);
      this._keepLiveTimer = null;
    }
    if (this._keepLive) {
      this._keepLiveAt = Date.now();
      this._keepLiveRead();
    }
    if (this._refreshButton) this._paintRefresh();
  }

  // Someone typing in a box on the page: a live read waits until they
  // leave it, so nothing typed is drawn over.
  _typing() {
    const at = this.shadowRoot && this.shadowRoot.activeElement;
    if (!at) return false;
    if (at.tagName === "TEXTAREA" || at.tagName === "SELECT") return true;
    return at.tagName === "INPUT" && !["checkbox", "radio", "button", "submit"].includes(at.type);
  }

  // While live, the page reads again when Device Sentinel has kept
  // something new, at most once every 5 seconds.
  _keepLiveRead() {
    if (!this._keepLive || this._keepLiveTimer) return;
    if (this._latestMarker === null || this._shownMarker === null || this._latestMarker <= this._shownMarker) return;
    const wait = Math.max(0, KEEP_LIVE_EVERY_MS - (Date.now() - this._keepLiveAt));
    this._keepLiveTimer = setTimeout(async () => {
      this._keepLiveTimer = null;
      if (!this._keepLive) return;
      // A read already under way brings the page up to date itself.
      if (this._reading) {
        this._keepLiveAt = Date.now();
        this._keepLiveRead();
        return;
      }
      if (this._typing()) {
        this._keepLiveHeld = true;
        return;
      }
      this._keepLiveAt = Date.now();
      await this._refresh();
      this._keepLiveRead();
    }, wait);
  }

  _paintStatus() {
    const { status, at } = this._snapshot;
    const parts = status.parts.map((part) =>
      el("div", { class: "card part" },
        el("div", { class: "label" }, part.name),
        el("div", { class: "state" },
          el("span", { class: "dot", style: STATE_COLOURS[part.state] ? `background:${STATE_COLOURS[part.state]}` : "" }),
          part.state)));
    const maint = status.maintenance;
    const until = maint.open ? fmtTime(new Date(maint.until)) : null;
    parts.push(el("div", { class: "card part" },
      el("div", { class: "label" }, "Maintenance"),
      el("div", { class: "state" },
        el("span", { class: "dot", style: maint.open ? "background:var(--warning-color, #ffa600)" : "" }),
        maint.open ? `open until ${until}` : "off")));
    this._statusRow.replaceChildren(...parts);

    this._paintMaintButton();
    // Send Brief greyed out with no target to send to (rule DASH-20); an
    // older server's reply carries no count, so it stays offered.
    const noTarget = status.brief_targets === 0;
    this._sendBriefItem.disabled = noTarget;
    this._sendBriefWhy.hidden = !noTarget;
    this._minutes.disabled = maint.open;
    const chosen = this._minutes.value || String(maint.default_minutes);
    this._minutes.replaceChildren(...[5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60].map((m) =>
      el("option", { value: String(m), ...(String(m) === chosen ? { selected: "" } : {}) }, `${m} min`)));
    this._asOf.textContent = `As of ${longMoment(at)}`;
    this._paintRelease(status.release);
    this._paintModes();
    this._paintActiveRecs();
  }

  // The same words in Simple and Advanced (rule DASH-15). A link only
  // when the server gave one, and only to the release notes page.
  _paintRelease(release) {
    if (!this._release) return;
    const words = release && typeof release.words === "string" ? release.words : "";
    const url = release && typeof release.url === "string"
      && release.url.startsWith("https://github.com/TheThinkingHome/device_sentinel/releases/tag/") ? release.url : null;
    // Talk to the Developers beside it, so the way to reach the developers
    // stays after the What's New page is hidden or turned off (rule DASH-21).
    const talk = el("a", { href: this._tabPath("What's New"), class: "wntalklink",
      onclick: (event) => {
        event.preventDefault();
        this._wnToTalk = true;
        if (this._tab === "What's New" && !this._view) this._paintWhatsNew();
        else this._navigate(this._tabPath("What's New"));
      } }, "Talk to the Developers");
    // The version alone on the left, the button on the right (rule DASH-15).
    this._release.replaceChildren(el("span", { class: "releaseword" }, ...(!words ? [] : url
      ? [el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, words)]
      : [words])), talk);
  }

  // The recommendations this view shows: the same in Simple and
  // Advanced (rule REC-09), so the emailed brief's links always find
  // their card.
  _recsInView() {
    const recs = (this._snapshot && this._snapshot.recommendations) || {};
    return {
      // A line or card in a step not yet open waits for its step (rule REC-16).
      lines: (recs.lines || []).filter((line) => !line.held),
      cards: (recs.devices || []).filter((card) => !card.held),
      // Each network's own cards, shown in Simple too (rule DASH-18).
      networks: (recs.networks || []).filter((row) => row && Array.isArray(row.cards) && row.cards.length),
    };
  }

  // What is not acknowledged in the cards and lines this view shows
  // (rule REC-08).
  // Cards, not rows (rule REC-08): a written line and a network's card
  // each count one, a device card one while any row waits, and a card
  // with every row acknowledged none.
  _activeRecs() {
    const { lines, cards, networks } = this._recsInView();
    return lines.filter((line) => !line.acknowledged).length
      + cards.filter((card) => this._recCardOpen(card)).length
      + networks.reduce((n, row) => n + row.cards.filter((card) => !card.acknowledged).length, 0);
  }

  // A device card is open while any of its rows waits; ticked whole,
  // or with every row ticked, it is closed (rule REC-08).
  _recCardOpen(card) {
    return !card.card_acknowledged && Array.isArray(card.devices)
      && card.devices.some((row) => row && !row.acknowledged);
  }

  // Simple or Advanced (rule DASH-03): the switch while it is
  // held, else the setting.
  _mode() {
    if (this._modeChoice) return this._modeChoice;
    const set = this._snapshot && this._snapshot.status && this._snapshot.status.dashboard;
    return set === "simple" ? "simple" : "advanced";
  }

  _isSimple() {
    return this._mode() === "simple";
  }

  _paintModes() {
    if (!this._modeSwitch) return;
    const mode = this._mode();
    this._modeSwitch.replaceChildren(...[["simple", "Simple"], ["advanced", "Advanced"]].map(([key, label]) =>
      el("button", { class: "pill mode", type: "button", "aria-pressed": String(mode === key),
        onclick: () => this._switchMode(key) }, label)));
  }

  // The switch (rule DASH-03); also what a Simple line that points to
  // Advanced presses. It changes the view at once and, for an admin,
  // saves it as the setting, so the next visit opens the same way. For
  // anyone else it lasts the visit.
  _switchMode(key) {
    if (this._mode() === key) return;
    this._modeChoice = key;
    this._devEdit = null;
    this._paintStatus();
    this._paintPane();
    const user = this._hass && this._hass.user;
    if (user && user.is_admin) {
      this._call({ type: "device_sentinel/dashboard_mode", mode: key }).catch(() => {});
    }
  }

  _paintActiveRecs() {
    if (!this._activeButton) return;
    const active = this._snapshot ? this._activeRecs() : 0;
    this._activeButton.hidden = active === 0;
    this._activeButton.textContent = `Active Recommendations (${active})`;
    this._paintTabs();
  }

  _paintTabs() {
    // Simple hides Signal Trends (rule DASH-04); it still opens from a
    // link, and its tab shows while it is open.
    const hidden = this._snapshot && this._isSimple() ? [...SIMPLE_HIDDEN_TABS] : [];
    // What's New is on the row after an update, until its tick hides it or
    // the setting turns it off; it still opens from its address (rule DASH-21).
    if (!(this._snapshot && this._snapshot.status && this._snapshot.status.whats_new === true)) hidden.push("What's New");
    const shown = TABS.filter((name) => !hidden.includes(name) || name === this._tab);
    this._tabRow.replaceChildren(...shown.map((name) =>
      el("button", {
        class: "tab", type: "button", role: "tab", "aria-selected": String(name === this._tab && !(this._view && this._view.kind === "settings")),
        onclick: () => {
          // The address moves, and the route that follows paints the
          // tab, the same way a link or the back button does.
          // The Daily Brief pressed while it shows a past day opens today,
          // with the list to act on (rule DASH-02).
          if (!this._view && name === this._tab) {
            if (name === "Daily Brief" && this._briefDay) this._briefGo(null);
            return;
          }
          this._navigate(this._tabPath(name));
        },
      }, name === "Recommendations" && this._snapshot && this._activeRecs()
        ? `Recommendations (${this._activeRecs()})`
        // The batteries Device Sentinel is asking about (rule BAT-06).
        : name === "Networks" && this._adapterCardAsking() ? "Networks (1)"
        // The Wi-Fi adapter question (rule DASH-23).
        : name === "Battery Trends" && this._batteryAsking()
          ? `Battery Trends (${this._batteryAsking()})`
        : name === "What's New" && this._runningVersion()
          ? [name, " ", el("span", { class: "wnbadge" }, this._runningVersion())] : name)));
    this._showOpenTab();
  }

  // How many batteries it is asking about: from the page once it is read,
  // and before that from the status.
  _batteryAsking() {
    const status = this._snapshot && this._snapshot.status;
    return this._snapshot && this._snapshot.battery ? this._batteryQuestions().length : (status && status.battery_asking) || 0;
  }

  // The rises Device Sentinel is asking about, from the battery snapshot.
  _batteryQuestions() {
    const battery = this._snapshot && this._snapshot.battery;
    return battery && Array.isArray(battery.questions) ? battery.questions : [];
  }

  // Device Sentinel's question about one battery's rise, with Yes and
  // No (rule BAT-06): a card at the top of Battery Trends, or a line at
  // the top of the device page's Battery card.
  _batteryQuestion(q, { card, after }) {
    const what = q.charged ? "charged" : "changed";
    const when = (() => {
      if (typeof q.at === "number") {
        const at = new Date(q.at * 1000);
        const day = houseDay(at);
        const today = houseDay(new Date());
        const yesterday = houseDay(new Date(Date.now() - 86400000));
        const time = fmtTime(at);
        return day === today ? `${time} today` : day === yesterday ? `${time} yesterday` : `${fmtDay(at)}, ${time}`;
      }
      return fmtDay(new Date(`${q.day}T12:00:00`), { local: true });
    })();
    // Against the week, or against the two days a cell collapsed in.
    const before = q.days === 2 ? "the two days before" : "all last week";
    const said = `read ${levelText(q.from)} ${before}. Since ${when} it reads ${levelText(q.now)}, and its lowest reading since then is ${levelText(q.low)}.`;
    // A refused answer says why under the buttons until the next answer.
    const send = async (action) => {
      try {
        await this._call({ type: "device_sentinel/device_battery", device_id: q.device_id, action });
        this._questionError = null;
      } catch (err) {
        this._questionError = { id: q.device_id, text: (err && err.message) || "That did not save." };
      }
      await after();
    };
    const refused = this._questionError && this._questionError.id === q.device_id
      ? el("div", { class: "actnote refused" }, this._questionError.text) : null;
    const buttons = el("div", { class: "actrow" },
      el("button", { class: "chip yes", type: "button", onclick: () => send("yes") }, q.charged ? "Yes, I charged it" : "Yes, I changed it"),
      el("button", { class: "chip", type: "button", onclick: () => send("no") }, "No"));
    if (!card) {
      return el("div", { class: "askline" },
        el("span", { class: "q" }, `Was this battery ${what}?`),
        el("span", {}, `It read ${levelText(q.from)} ${before} and ${levelText(q.now)} since ${when}.`), buttons, refused);
    }
    return el("article", { class: "rec ask" },
      el("h3", {}, q.charged ? "Was This Battery Charged?" : "Was This Battery Changed?"),
      el("p", {}, this._nameLink(q.name, q.device_id), ` ${said}`),
      buttons, refused,
      el("p", { class: "small" }, "Yes restarts its battery history. No keeps the rise as the old battery's movement."));
  }

  // The question about this device's rise, at the top of its Battery
  // card, in Simple and Advanced (rule BAT-06).
  _deviceQuestion(page) {
    const q = page && page.identity && page.identity.battery_question;
    if (!q) return null;
    return this._batteryQuestion(q, { card: false, after: async () => {
      await this._refresh();
      this._paintDevicePage();
    } });
  }

  _showOpenTab() {
    // On a narrow or zoomed screen the tab row scrolls sideways. The tab
    // that opens is brought into the row's view, so the row never shows a
    // page whose tab is out of sight. Only the row moves, never the page,
    // and a refresh of the same tab leaves a row the person scrolled alone.
    if (this._tabShown === this._tab) return;
    const row = this._tabRow;
    const open = row.querySelector('[aria-selected="true"]');
    if (!open) return;
    const box = row.getBoundingClientRect();
    if (!box.width) return;
    const tab = open.getBoundingClientRect();
    if (tab.right > box.right) row.scrollLeft += Math.ceil(tab.right - box.right);
    else if (tab.left < box.left) row.scrollLeft -= Math.ceil(box.left - tab.left);
    this._tabShown = this._tab;
  }

  _paintPane() {
    // Pointing at Refresh says what a press does on this view.
    if (this._refreshButton) this._paintRefresh();
    // The device page reads at one size (rule DASH-06); every other view keeps
    // its own.
    this._pane.classList.toggle("devpage", Boolean(this._view && this._view.kind === "device"));
    if (!BUILT.has(this._tab)) {
      this._pane.replaceChildren(el("p", { class: "muted" }, `${this._tab} arrives in a later release.`));
      return;
    }
    if (!this._snapshot) {
      this._pane.replaceChildren(el("p", { class: "muted" }, "Loading."));
      return;
    }
    if (this._view && this._view.kind === "settings") this._paintSettingsPage();
    else if (this._view && this._view.kind === "integration") this._paintIntegrationPage();
    else if (this._view && this._view.kind === "network") this._paintNetworkPage();
    else if (this._view && this._view.kind === "device") this._paintDevicePage();
    else if (this._tab === "Networks") this._paintNetworks();
    else if (this._tab === "Devices") this._paintDevices();
    else if (this._tab === "Daily Brief") this._paintBrief();
    else if (this._tab === "Battery Trends") this._paintBatteryTrends();
    else if (this._tab === "Signal Trends") this._paintSignalTrends();
    else if (this._tab === "Integrations") this._paintIntegrations();
    else if (this._tab === "What's New") this._paintWhatsNew();
    else this._paintRecommendations();
  }

  // The Settings page (rule DASH-22): Configure's screens under six
  // headings, each closed until clicked. Any Save saves every change on
  // the page, through Configure itself, so its checks apply.
  _paintSettingsPage() {
    const page = this._page;
    // A live update redraws nothing here: the person may be typing.
    if (this._settingsNode && this._settingsNode.isConnected && this._settingsDrawn === page) return;
    if (!page || page.error || !Array.isArray(page.headings)) {
      this._pane.replaceChildren(el("div", { class: "pagehead" }, el("h2", {}, "Settings")),
        el("p", { class: "muted" }, (page && page.error) || "Loading."),
        el("p", {}, this._link("Open Device Sentinel in Home Assistant's settings", SETTINGS_PATH)));
      this._settingsNode = null;
      return;
    }
    const fields = {};
    for (const heading of page.headings) for (const group of heading.groups) for (const field of group.fields) fields[field.id] = { ...field, heading: heading.id };
    const valueOf = (id) => (id in this._settingsDraft ? this._settingsDraft[id] : fields[id].value);
    const saveButtons = [];
    const marks = {};
    const dirty = () => Object.keys(this._settingsDraft).length > 0;
    const sayDirty = () => {
      for (const button of saveButtons) {
        button.disabled = !dirty() || this._settingsSaving;
        button.textContent = this._settingsSaving ? "Saving\u2026" : "Save";
      }
      for (const [id, mark] of Object.entries(marks)) {
        mark.hidden = !Object.keys(this._settingsDraft).some((fid) => fields[fid] && fields[fid].heading === id);
      }
    };
    const set = (id, value) => {
      const same = JSON.stringify(value) === JSON.stringify(fields[id].value);
      if (same) delete this._settingsDraft[id]; else this._settingsDraft[id] = value;
      sayDirty();
    };
    const holders = {};
    const control = (field) => this._settingsControl(field, valueOf(field.id), (value) => {
      set(field.id, value);
      // Off, no hardware box can be ticked (rule STACK-11).
      if (field.id === "extended.extended_diagnostics") {
        if (!value) set("extended.study_hardware", []);
        const study = holders["extended.study_hardware"];
        if (study) study.replaceWith(holders["extended.study_hardware"] = drawField(fields["extended.study_hardware"]));
      }
    });
    const drawField = (field) => {
      const greyed = field.id === "extended.study_hardware" && !valueOf("extended.extended_diagnostics");
      const node = el("div", { class: greyed ? "setfield greyed" : "setfield", "data-field": field.id },
        el("div", { class: "setlabel" }, field.label),
        greyed ? el("div", { class: "muted small" }, "Turn on Enable Extended Diagnostics to choose hardware.") : control(field),
        field.help ? el("div", { class: "muted small sethelp" }, ...this._helpWords(field.help)) : null);
      holders[field.id] = node;
      return node;
    };
    // Only what was changed on this page is sent, so a change made in
    // Configure after the page opened is never put back.
    const save = async () => {
      if (this._settingsSaving || !dirty()) return;
      this._settingsSaving = true;
      sayDirty();
      const values = {};
      for (const id of Object.keys(this._settingsDraft)) if (fields[id]) values[id] = this._settingsDraft[id];
      let result = null;
      try {
        result = await this._call({ type: "device_sentinel/settings_save", values,
          ...(this._hass && this._hass.language ? { language: this._hass.language } : {}) });
      } catch (err) {
        this._settingsSaving = false;
        this._settingsSaid = { _all: err.message || "Home Assistant refused the change." };
        this._settingsDrawn = null;
        this._paintSettingsPage();
        return;
      }
      const refused = result.refused || {};
      // A refused heading keeps what was typed; the rest is saved.
      for (const id of Object.keys(this._settingsDraft)) {
        if (!fields[id] || !(fields[id].heading in refused)) delete this._settingsDraft[id];
      }
      this._settingsSaid = { ...refused, _saved: Object.keys(refused).length ? "Saved, except where a heading says why." : "Saved." };
      for (const id of Object.keys(refused)) this._settingsOpen.add(id);
      this._settingsSaving = false;
      this._page = await this._fetchView();
      this._settingsDrawn = null;
      this._paintSettingsPage();
      await this._refresh();
    };
    const headings = page.headings.map((heading) => {
      const mark = el("span", { class: "small setdirty", hidden: "" }, " Not saved yet");
      marks[heading.id] = mark;
      const button = el("button", { class: "chip setsave", type: "button", onclick: save }, "Save");
      saveButtons.push(button);
      const said = this._settingsSaid[heading.id];
      return el("details", { class: "setheading", "data-heading": heading.id, ...(this._settingsOpen.has(heading.id) ? { open: "" } : {}),
        ontoggle: (ev) => { if (ev.target.open) this._settingsOpen.add(heading.id); else this._settingsOpen.delete(heading.id); } },
      el("summary", {}, el("span", { class: "settitle" }, heading.title), mark),
      el("div", { class: "setbody" },
        ...heading.groups.map((group) => el("div", { class: "setgroup" },
          group.title ? el("h4", {}, group.title) : null,
          group.description ? el("div", { class: "muted small sethelp setdesc" }, ...this._helpWords(group.description)) : null,
          ...group.fields.map(drawField))),
        said ? el("p", { class: "actnote refused" }, said) : null,
        el("div", { class: "actrow" }, button,
          this._settingsSaid._saved && !said ? el("span", { class: "muted small" }, this._settingsSaid._saved) : null)));
    });
    const node = el("div", { class: "settingspage" },
      el("div", { class: "pagehead" }, el("h2", {}, "Settings")),
      el("p", { style: "margin:0" }, "The settings people change most, the same as in Configure. Any Save saves every change made on this page. ",
        "The fine tuning and the Data Trim tool are in ", this._link("Configure", SETTINGS_PATH), "."),
      this._settingsSaid._all ? el("p", { class: "actnote refused" }, this._settingsSaid._all) : null,
      ...headings);
    this._settingsSaid = {};
    this._settingsNode = node;
    this._settingsDrawn = page;
    this._pane.replaceChildren(node);
    sayDirty();
  }

  // A help line's own links, [words](address), as links (rule DASH-22).
  _helpWords(text) {
    const parts = [];
    const pattern = /\[([^\]]+)\]\(([^)\s]+)\)/g;
    let at = 0;
    let match;
    while ((match = pattern.exec(text))) {
      if (match.index > at) parts.push(text.slice(at, match.index));
      const address = match[2];
      parts.push(/^https:\/\//.test(address)
        ? el("a", { href: address, target: "_blank", rel: "noopener noreferrer" }, match[1])
        : address.startsWith("/") ? this._link(match[1], address) : match[1]);
      at = match.index + match[0].length;
    }
    if (at < text.length) parts.push(text.slice(at));
    return parts;
  }

  // One setting's control, drawn from Configure's own selector.
  _settingsControl(field, value, change) {
    const sel = field.selector || {};
    const label = field.label;
    if (sel.type === "boolean") {
      return el("label", { class: "wnswitch" }, el("input", { type: "checkbox", role: "switch", "aria-label": label,
        ...(value ? { checked: "" } : {}), onchange: (ev) => change(ev.target.checked) }), el("span", {}, value ? "On" : "Off"));
    }
    if (sel.type === "number") {
      const unit = sel.unit_of_measurement;
      const input = el("input", { type: "number", "aria-label": label, class: "setnumber",
        ...(sel.min !== undefined ? { min: String(sel.min) } : {}), ...(sel.max !== undefined ? { max: String(sel.max) } : {}),
        ...(sel.step !== undefined ? { step: String(sel.step) } : {}),
        oninput: (ev) => { const n = Number(ev.target.value); if (ev.target.value !== "" && Number.isFinite(n)) change(n); } });
      input.value = value === null || value === undefined ? "" : String(value);
      return el("span", {}, input, unit ? ` ${unit}` : null);
    }
    if (sel.type === "time") {
      // Kept to Configure's own form, hours, minutes and seconds.
      const input = el("input", { type: "time", "aria-label": label,
        onchange: (ev) => { if (ev.target.value) change(ev.target.value.length === 5 ? `${ev.target.value}:00` : ev.target.value); } });
      input.value = typeof value === "string" ? value.slice(0, 5) : "";
      return input;
    }
    if ((sel.type === "select" || sel.type === "label") && !sel.multiple) {
      const box = el("select", { "aria-label": label, onchange: (ev) => change(ev.target.value) },
        ...(sel.options || []).map((option) => el("option", { value: option.value, ...(option.value === value ? { selected: "" } : {}) }, option.label)));
      return box;
    }
    if (sel.type === "select" || sel.type === "label") {
      const chosen = Array.isArray(value) ? [...value] : [];
      const named = new Map((sel.options || []).map((option) => [option.value, option.label]));
      const holder = el("div", { class: "setpicks" });
      const draw = () => {
        const left = (sel.options || []).filter((option) => !chosen.includes(option.value));
        const add = el("select", { "aria-label": `Add to ${label}`, onchange: (ev) => {
          if (!ev.target.value) return;
          chosen.push(ev.target.value);
          change([...chosen]);
          draw();
        } }, el("option", { value: "" }, left.length ? "Add…" : "Nothing more to add"),
        ...left.map((option) => el("option", { value: option.value }, option.label)));
        if (!left.length) add.disabled = true;
        const typed = sel.custom_value ? el("input", { type: "text", "aria-label": `Type a value for ${label}`, placeholder: "Or type one",
          onkeydown: (ev) => {
            const text = ev.target.value.trim();
            if (ev.key !== "Enter" || !text) return;
            ev.preventDefault();
            if (!chosen.includes(text)) chosen.push(text);
            change([...chosen]);
            draw();
          } }) : null;
        holder.replaceChildren(
          el("div", { class: "chips" }, ...(chosen.length ? chosen.map((item) => el("span", { class: "labelchip" }, named.get(item) || item,
            el("button", { type: "button", "aria-label": `Remove ${named.get(item) || item}`, onclick: () => {
              chosen.splice(chosen.indexOf(item), 1);
              change([...chosen]);
              draw();
            } }, "×"))) : [el("span", { class: "muted small" }, "None chosen.")])),
          el("div", { class: "actrow" }, add, typed));
      };
      draw();
      return holder;
    }
    const input = el("input", { type: "text", "aria-label": label, oninput: (ev) => change(ev.target.value) });
    input.value = value === null || value === undefined ? "" : String(value);
    return input;
  }

  _sortHeader(label, key) {
    const current = this._problemSort;
    const direction = current && current.key === key ? current.dir : null;
    const button = el("button", {
      class: "sort", type: "button",
      "aria-sort": direction === 1 ? "ascending" : direction === -1 ? "descending" : "none",
      onclick: () => {
        this._problemSort = { key, dir: direction === 1 ? -1 : 1 };
        this._paintBrief();
      },
    }, label);
    return button;
  }

  // The Daily Brief's Problem List section for today: every problem
  // standing now, worst first, with its filters, sorts, ticks and mutes
  // (rules DASH-02, LIST). Its rows are a list of their own for a device
  // page's Previous and Next, as each of the brief's tables is.
  _problemParts() {
    const all = this._snapshot.problems.rows;
    const at = this._snapshot.at.getTime();
    const acked = all.filter((row) => row.acknowledged).length;
    const keep = {
      all: () => true,
      open: (row) => !row.acknowledged,
      acknowledged: (row) => row.acknowledged,
    }[this._problemFilter];
    let rows = all.filter(keep);
    const sort = this._problemSort;
    if (sort) {
      const value = {
        acknowledged: (row) => (row.acknowledged ? 1 : 0),
        name: (row) => row.name.toLowerCase(),
        integration: (row) => (row.integration_name || row.integration).toLowerCase(),
        // Worst first (rule LIST-15).
        reason: (row) => row.rank || 0,
        since: (row) => (row.since ? new Date(row.since).getTime() : 0),
      }[sort.key];
      rows = [...rows].sort((a, b) => (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0) * sort.dir);
    }
    if (!all.length) return [el("p", { class: "muted", style: "margin:0" }, "Nothing needs attention.")];
    const summary = el("p", { style: "margin:0" },
      `${all.length} ${all.length === 1 ? "problem" : "problems"}, by device name. ${acked} acknowledged.`);
    const chips = el("div", { class: "chips" },
      ...PROBLEM_FILTERS.map(([key, label]) => el("button", {
        class: "chip", type: "button", "aria-pressed": String(key === this._problemFilter),
        onclick: () => {
          this._problemFilter = key;
          this._paintBrief();
        },
      }, `${label} ${key === "all" ? all.length : key === "open" ? all.length - acked : acked}`)),
      sort ? el("button", {
        class: "chip", type: "button",
        onclick: () => {
          this._problemSort = null;
          this._paintBrief();
        },
      }, "Worst first") : null);
    const ackHead = this._sortHeader("", "acknowledged");
    ackHead.append(checkIcon("Acknowledged"));
    // On a phone each problem is a block of its own, its reason beside its
    // name, in place of a table that runs off the side (rule LIST-15).
    const table = el("table", { class: "problems", "data-shares": "problems" },
      el("thead", {}, el("tr", {},
        el("th", { class: "ackcell" }, ackHead),
        el("th", {}, this._sortHeader("DEVICE", "name")),
        el("th", {}, this._sortHeader("REASON", "reason")),
        el("th", {}, "DETAILS"),
        el("th", {}, this._sortHeader("INTEGRATION", "integration")),
        el("th", {}, this._sortHeader("SINCE", "since")),
        el("th", {}, "FOR"))),
      el("tbody", {}, ...rows.map((row) => el("tr", { class: row.acknowledged ? "acked" : "" },
        el("td", { class: "ackcell" }, el("label", { class: "ackbox", ...(row.acknowledged ? { title: ACK_HOVER } : {}) },
          el("input", {
            type: "checkbox", "aria-label": `Acknowledge ${row.name}`,
            ...(row.acknowledged ? { checked: "" } : {}),
            onchange: (ev) => this._acknowledge(row.uid, ev.target.checked),
          }))),
        // An outage's row, or several devices' short drop-outs, is no
        // device's and has no page.
        el("td", {}, String(row.device_id).startsWith("upstream:") ? row.name : this._nameLink(row.name, row.device_id)),
        // The one thing that put it here, red for a device that is not
        // working and amber for one that is (rule LIST-15).
        el("td", {}, el("strong", { class: `reason ${row.tone === "warn" ? "warn" : "bad"}` }, row.reason)),
        // The mute that matches each problem, beside it (rule MUTE-09).
        el("td", {}, el("div", { class: "actrow" }, el("span", {}, row.details),
          ...(row.mutes || []).map((kind) => el("button", { class: "chip", type: "button",
            onclick: () => this._muteFromList(row.device_id, kind) }, `Mute ${kind}`)))),
        el("td", {}, row.integration
          ? this._link(row.integration_name || row.integration, this._integrationPath(row.integration))
          : ""),
        // A device that never reported has no moment it stopped: the
        // time is when it was discovered, and it says so, as the Daily
        // Brief does (rule LIST-10).
        el("td", {}, row.since ? `${row.never_reported ? "discovered " : ""}${moment(row.since)}` : ""),
        el("td", {}, row.since ? span((at - new Date(row.since).getTime()) / 1000) : "")))));
    // A table's help sits above it, on every tab (rule DASH-04).
    return [summary, el("p", { class: "muted small", style: "margin:0" },
      "Tick a problem to acknowledge it: it stays listed, but nothing reminds you of it again. "
      + "Its recovery is still reported, and the same tick shows on the to-do list."),
    chips, el("div", { class: "scroll" }, table)];
  }

  // A mute beside a Problem List item: the item leaves the list
  // silently on the refresh, as a mute always makes it (rule MUTE-07).
  async _muteFromList(device_id, kind) {
    try {
      await this._call({ type: "device_sentinel/device_mute", device_id, kind, on: true, source: "problem_list" });
    } catch (err) {
      // Gone since the snapshot; the refresh below shows the list as it stands.
    }
    await this._refresh();
  }

  async _acknowledge(uid, acknowledged) {
    try {
      await this._call({ type: "device_sentinel/acknowledge", uid, acknowledged });
    } catch (err) {
      // Cleared since the snapshot; the refresh below shows it gone.
    }
    await this._refresh();
  }

  // The number of the release running, from the foot's words (rule DASH-15).
  _runningVersion() {
    const release = this._snapshot && this._snapshot.status && this._snapshot.status.release;
    const found = release && typeof release.words === "string" ? release.words.match(/\d+\.\d+\.\d+/) : null;
    return found ? found[0] : null;
  }

  // The What's New tab (rule DASH-21): what changed since the house last
  // looked, what the developer is looking for, and a way to reach him.
  // Separate boxes, each as tall as its words; the page fits one screen,
  // and a box scrolls only when its words run past its share of it.
  // Everything is read from Home Assistant; only the person's own press
  // opens GitHub.
  async _paintWhatsNew() {
    if (!this._wn || this._wnStale) {
      this._wnStale = false;
      try {
        this._wn = await this._call({ type: "device_sentinel/whats_new", seen: true });
      } catch (err) {
        this._wn = null;
      }
      if (this._tab !== "What's New" || this._view) return;
    }
    const wn = this._wn;
    if (!wn) {
      this._pane.replaceChildren(el("p", { class: "muted" }, "What's New could not be read just now."));
      return;
    }
    const rich = (text) => {
      // "**bold**", "`code`" and links in the shipped lines, built as elements, never as markup.
      const parts = [];
      // "[words](https://...)" as a link that opens in a new tab.
      String(text).split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https:\/\/[^)\s]+\))/).forEach((part) => {
        const link = part.match(/^\[([^\]]+)\]\((https:\/\/[^)\s]+)\)$/);
        if (link) parts.push(el("a", { href: link[2], target: "_blank", rel: "noopener noreferrer" }, link[1]));
        else if (part.startsWith("**") && part.endsWith("**")) parts.push(el("strong", {}, part.slice(2, -2)));
        else if (part.startsWith("`") && part.endsWith("`")) parts.push(el("code", {}, part.slice(1, -1)));
        else if (part) parts.push(part);
      });
      return parts;
    };
    const card = (title, extra, cls, ...body) => el("section", { class: `wncard${cls ? ` ${cls}` : ""}` },
      el("h3", { class: "wntitle" }, title, ...(extra || [])),
      el("div", { class: "wnbody" }, ...body));
    const off = "Hidden pages come back after the next update. You can turn \"What's New\" off permanently in Settings, Advanced.";
    const hide = el("input", { type: "checkbox", id: "wn-hide",
      onchange: async (event) => {
        const hidden = event.target.checked;
        try {
          await this._call({ type: "device_sentinel/whats_new_hide", hidden });
          if (this._snapshot && this._snapshot.status) this._snapshot.status.whats_new = !hidden;
          this._paintTabs();
        } catch (err) {
          event.target.checked = !hidden;
        }
      } });
    if (this._snapshot && this._snapshot.status && this._snapshot.status.whats_new === false) hide.checked = true;
    const head = el("div", { class: "wnhead" },
      el("h2", { class: "wnh2" }, `What's New in Device Sentinel ${wn.version}`,
        wn.since && !wn.welcome ? el("span", { class: "wnsince" }, `since ${wn.since}`) : null),
      el("label", { for: "wn-hide", class: "wnhidetick" }, hide, "Hide until the next update",
        el("span", { class: "wninfo", title: off, "aria-label": off }, "i")));
    // A Latest's summary is one release, so its lines carry no version
    // (rule DASH-21).
    const list = (rows, line) => el("ul", { class: "wnlist" }, ...rows.map((row) => el("li", {}, ...rich(line(row)), wn.latest ? null : ` (${row.version})`)));
    let news;
    if (wn.welcome) {
      news = card("Welcome", null, "wnwelcome wnfill", ...String(wn.welcome).split(/\n\s*\n/).map((part) => el("p", { class: "wnpara" }, ...rich(part))));
    } else {
      const count = wn.breaking.length;
      news = card("What's New",
        [count
          ? el("span", { class: "wnchip wnbad" }, `${count} breaking change${count === 1 ? "" : "s"}`)
          : el("span", { class: "wnchip" }, "✓ No breaking changes")],
        "wnnew wnfill",
        // A Latest's summary leads, so its breaking changes stay folded
        // at the top until pressed (rule DASH-21).
        count && wn.latest ? el("details", { class: "wnbreakin" }, el("summary", {}, `Breaking Changes (${count})`), list(wn.breaking, (row) => row.text))
          : count ? el("div", { class: "wnbreakin" }, el("h4", {}, "Breaking Changes"), list(wn.breaking, (row) => row.text)) : null,
        wn.releases.length ? list(wn.releases, (row) => row.line) : el("p", { class: "wnpara" }, "Nothing new to show."),
        el("p", { class: "wnfoot" }, "Every change in full: ",
          el("a", { href: `${wn.repository}/releases`, target: "_blank", rel: "noopener noreferrer" }, "Release notes on GitHub")));
    }
    // The shipped help card: its title, a sentence and numbered items.
    const look = card(wn.help_title || "Where You Can Help Right Now",
      [el("a", { class: "wnhow", href: wn.discussion || `${wn.repository}/blob/main/CONTRIBUTING.md`, target: "_blank", rel: "noopener noreferrer" },
        "How to help")],
      "wnlook",
      wn.help_intro ? el("p", { class: "wnpara" }, ...rich(wn.help_intro)) : null,
      wn.looking_for.length ? el("ol", { class: "wnlist" }, ...wn.looking_for.map((text) => el("li", {}, ...rich(text)))) : null);
    const talk = card("Talk to the Developers", null, "wntalk wnfill", ...this._wnTalk(wn));
    talk.id = "wn-talk";
    // The button stays in sight under the form; the form scrolls above it.
    const action = talk.querySelector(".wnaction");
    if (action) talk.append(action);
    const grid = el("div", { class: "wngrid" },
      el("div", { class: "wncol" }, news, look), el("div", { class: "wncol" }, talk));
    this._pane.classList.add("wnpane");
    this._pane.replaceChildren(head, grid);
    this._wnFit();
    if (!this._wnResize) {
      this._wnResize = () => { if (this._tab === "What's New") this._wnFit(); };
      window.addEventListener("resize", this._wnResize);
    }
    // The footer's link opens the page with Talk to the Developers in view.
    if (this._wnToTalk) {
      this._wnToTalk = false;
      if (typeof talk.scrollIntoView === "function") talk.scrollIntoView({ block: "nearest" });
    }
  }

  // One screen (rule DASH-21): on a wide screen both columns reach the
  // bottom of the window, above the note, whatever their words, so the
  // page looks the same each time. A box past its space scrolls, and
  // "More" at its foot says so on a screen that hides scroll bars.
  _wnFit() {
    const grid = this._pane && this._pane.querySelector(".wngrid");
    if (!grid) return;
    const wide = window.matchMedia ? !window.matchMedia("(max-width: 900px)").matches : true;
    const room = Math.max(320, Math.floor(window.innerHeight - grid.getBoundingClientRect().top - 16));
    for (const col of grid.querySelectorAll(".wncol")) col.style.height = wide ? `${room}px` : "";
    this._wnSplit(grid, wide ? room : 0);
    for (const body of grid.querySelectorAll(".wnbody")) {
      let more = body.querySelector(":scope > .wnmore");
      if (!more) {
        more = el("div", { class: "wnmore", hidden: "", "aria-hidden": "true",
          onclick: () => body.scrollBy({ top: Math.max(60, body.clientHeight - 60), behavior: "smooth" }) }, "More ▾");
        body.append(more);
        body.addEventListener("scroll", () => { more.hidden = body.scrollTop + body.clientHeight >= body.scrollHeight - 4; });
      }
      more.hidden = body.scrollTop + body.clientHeight >= body.scrollHeight - 4;
    }
  }

  // The left column on a wide screen (rule DASH-21): when What's New and
  // the help card both fit, each shows in full and What's New fills the
  // rest. When they don't, What's New gets 60% and the help card 40%,
  // each scrolling, and a box that needs less than its share gives the
  // rest to the other.
  _wnSplit(grid, room) {
    const news = grid.querySelector(".wncol > .wnnew, .wncol > .wnwelcome");
    const look = grid.querySelector(".wncol > .wnlook");
    for (const card of [news, look]) if (card) { card.style.flex = ""; card.style.boxSizing = ""; }
    if (!room || !news || !look) return;
    const natural = (card) => {
      const body = card.querySelector(".wnbody");
      return card.offsetHeight - (body ? body.clientHeight - body.scrollHeight : 0);
    };
    const gap = parseFloat(getComputedStyle(news.parentNode).rowGap) || 0;
    const space = room - gap;
    const want = [natural(news), natural(look)];
    if (want[0] + want[1] <= space) return;
    let first = Math.floor(space * 0.6);
    if (want[1] < space - first) first = space - want[1];
    else if (want[0] < first) first = want[0];
    // The share counts the card's border and padding, as its height does.
    news.style.boxSizing = look.style.boxSizing = "border-box";
    news.style.flex = `0 0 ${first}px`;
    look.style.flex = `0 0 ${space - first}px`;
  }

  // Talk to the Developers (rule DASH-21): the chosen GitHub form, box for
  // box in its own order, the files it asks for, and one button that
  // opens GitHub filled in and, where the form asks for it, downloads
  // the diagnostics. Nothing is sent by Device Sentinel.
  _wnTalk(wn) {
    const kind = this._wnKind || "problem";
    const spec = WN_FORMS[kind];
    const forms = this._wnForms || (this._wnForms = {});
    const form = forms[kind] || (forms[kind] = {});
    const versions = `Device Sentinel ${wn.version}, Home Assistant ${wn.ha_version}`;
    // The person's own date, as the file they will look for is named.
    const today = new Date();
    const date = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    const radios = el("div", { class: "wnradios", role: "radiogroup" }, ...Object.entries(WN_FORMS).map(([key, other]) =>
      el("label", { class: "wnradio" },
        el("input", { type: "radio", name: "wn-kind", value: key, ...(key === kind ? { checked: "" } : {}),
          onchange: () => { this._wnKind = key; this._wnNext = null; this._paintWhatsNew(); } }), other.label)));
    const labelled = (field, ...control) => el("label", { class: "wnfield", "data-field": field.id, for: `wn-${field.id}` },
      el("span", { class: "wnlabel" }, field.label, field.required ? el("span", { class: "wnreq" }, " *") : null),
      ...control);
    // A box's help is its placeholder, so the form stays short. A text
    // box starts at two lines and grows as the person writes.
    const grow = (input) => {
      if (input.tagName !== "TEXTAREA") return;
      input.style.height = "auto";
      input.style.height = `${Math.min(input.scrollHeight + 2, 240)}px`;
      input.style.overflowY = input.scrollHeight + 2 > 240 ? "auto" : "hidden";
    };
    const box = (field, tag) => {
      const input = el(tag, { class: "wninput", id: `wn-${field.id}`, ...(tag === "input" ? { type: "text" } : { rows: "2" }),
        ...(field.help ? { placeholder: field.help } : {}),
        oninput: (event) => {
          form[field.id] = event.target.value;
          event.target.classList.remove("wnmissing");
          grow(event.target);
          this._wnFit();
        } });
      input.value = form[field.id] || "";
      if (input.value) setTimeout(() => grow(input), 0);
      return labelled(field, input);
    };
    // The study switches fold to one line that says what is on; "Change"
    // opens them. They are the same switches as Extended Diagnostics.
    const switches = () => {
      const state = el("span", {});
      const sayState = () => {
        const on = wn.study.filter((row) => row.on).map((row) => row.label);
        const what = !wn.extended ? "Off" : on.length ? `On, with ${on.join(", ")}` : "On";
        state.textContent = `${what}. Names ${wn.share_names ? "shared" : "hidden"}.`;
      };
      sayState();
      // Off, no hardware box can be ticked: each is greyed (rule STACK-11).
      const hardware = [];
      const greyHardware = () => {
        for (const box of hardware) {
          box.disabled = !wn.extended;
          if (!wn.extended) box.checked = false;
        }
      };
      const toggle = (label, on, message, keep, isHardware = false) => {
        const box = el("input", { type: "checkbox", role: "switch", ...(on ? { checked: "" } : {}),
          onchange: async (event) => {
            const now = event.target.checked;
            try {
              await this._call({ type: "device_sentinel/whats_new_switch", ...message(now) });
              keep(now);
              greyHardware();
              sayState();
              this._wnStale = true;
            } catch (err) {
              event.target.checked = !now;
            }
          } });
        if (isHardware) hardware.push(box);
        return el("label", { class: "wnswitch" }, box, el("span", {}, label));
      };
      const change = el("span", { class: "wnchange" }, this._wnStudyOpen ? "Done ▴" : "Change ▸");
      const fold = el("details", { class: "wnstudy", ...(this._wnStudyOpen ? { open: "" } : {}),
        ontoggle: (event) => {
          this._wnStudyOpen = event.target.open;
          change.textContent = event.target.open ? "Done ▴" : "Change ▸";
          this._wnFit();
        } },
        el("summary", {}, el("span", { class: "wnlabel" }, "Extended Diagnostics:"), state, change),
        el("div", { class: "wnswitches" },
          toggle("Enable Extended Diagnostics", wn.extended, (on) => ({ extended: on }), (on) => {
            wn.extended = on;
            if (!on) for (const row of wn.study) row.on = false;
          }),
          ...wn.study.map((row) => toggle(row.label, row.on, (on) => ({ study: row.label, on }), (on) => { row.on = on; }, true)),
          toggle("Share Names in Diagnostics", wn.share_names, (on) => ({ share_names: on }), (on) => { wn.share_names = on; })),
        el("span", { class: "wnhelp" }, "The same switches as Extended Diagnostics in Settings. Only the hardware this house has is listed."));
      greyHardware();
      return el("div", { class: "wnfield", "data-field": "extended-diagnostics" }, fold);
    };
    const files = wn.files || {};
    const attachments = [];
    const fields = [];
    for (const field of spec.fields) {
      if (field.kind === "title" || field.kind === "line") fields.push(box(field, "input"));
      else if (field.kind === "text") fields.push(box(field, "textarea"));
      else if (field.kind === "study") fields.push(switches());
      else if (field.kind === "versions") {
        fields.push(el("div", { class: "wnfield wnversions", "data-field": field.id },
          el("span", { class: "wnlabel" }, field.label), el("span", {}, versions)));
      } else if (field.kind === "diagnostics") {
        if (!attachments.length) fields.push(null);
        attachments.push(el("div", { class: "wnatt", "data-field": field.id, title: "Downloaded with the button." },
          el("span", { class: "wnfile" }, `device_sentinel_diagnostics_${date}.json`),
          el("span", { class: "wntag wnmust" }, "required")));
      } else if (field.kind === "files") {
        if (!attachments.length) fields.push(null);
        const have = field.files.filter((name) => name in files);
        attachments.push(el("div", { class: "wnatt", "data-field": field.id, title: field.help || "" },
          ...(have.length
            ? have.map((name) => el("button", { class: "wnget", type: "button",
                title: `Download ${name}`, onclick: () => this._wnDownloadFile(name) }, `${name} (${wnSize(files[name])})`))
            : [el("span", { class: "wnhelp" }, `${field.label}: none written yet`)]),
          el("span", { class: "wntag" }, "optional")));
      }
    }
    // The attachments sit where the form first asks for a file.
    const attach = attachments.length ? el("div", { class: "wnfield wnattach" },
      el("span", { class: "wnlabel" }, "Attachments"),
      ...attachments,
      el("span", { class: "wnhelp" }, "Check each file before you attach it: it names your devices.")) : null;
    const go = () => {
      const missing = spec.fields.filter((field) => field.required && ["title", "line", "text"].includes(field.kind) && !String(form[field.id] || "").trim());
      for (const field of missing) {
        const input = this._pane.querySelector(`#wn-${field.id}`);
        if (input) input.classList.add("wnmissing");
      }
      if (missing.length) {
        const first = this._pane.querySelector(`#wn-${missing[0].id}`);
        if (first) first.focus();
        return;
      }
      const values = {};
      if (spec.template) values.template = spec.template;
      if (spec.category) values.category = spec.category;
      if (spec.title_from) values.title = `${spec.title_prefix || ""}${form[spec.title_from] || ""}`;
      for (const field of spec.fields) {
        if (field.kind === "title") values.title = form[field.id] || "";
        else if (["line", "text"].includes(field.kind)) values[field.id] = form[field.id] || "";
        else if (field.kind === "versions") values[field.id] = versions;
      }
      const url = wnLink(`${wn.repository}/${spec.path}`, values);
      // Opened first, inside the press, so the browser lets the tab open.
      window.open(url.href, "_blank", "noopener");
      const download = spec.fields.some((field) => field.kind === "diagnostics");
      if (download) this._wnDownload(wn.entry_id, date);
      this._wnNext = { kind, date, shortened: url.shortened, download };
      this._paintWhatsNew();
    };
    const action = el("div", { class: "actrow wnaction" },
      el("button", { class: "pill new", type: "button", onclick: go }, spec.button),
      el("span", { class: "wnhelp" }, "Needs a GitHub account."));
    const next = this._wnNext && this._wnNext.kind === kind ? this._wnNext : null;
    const steps = next ? el("div", { class: "wnnext" },
      next.shortened ? el("p", {}, "Your message was too long for the address and was shortened. Paste the rest into GitHub.") : null,
      next.failed ? el("p", {}, "The diagnostics could not be downloaded. Download them from Settings, Devices and Services, Device Sentinel, three-dot menu, Download diagnostics.") : null,
      el("p", {}, el("strong", {}, "Next: "), "a new GitHub tab opens with your words and versions already filled in."),
      ...(next.download ? [
        el("p", {}, "1. Open ", el("strong", {}, `device_sentinel_diagnostics_${next.date}.json`),
          " from your Downloads and check it: it names your devices."),
        el("p", {}, "2. Drag it into the ", el("strong", {}, "Diagnostics download"), " box, and any file you downloaded above into the box of the same name."),
        el("p", {}, "3. Press ", el("strong", {}, "Create"), "."),
        el("p", { class: "wnhelp" }, "Rather it wasn't public? Leave the files out, and you'll be given an email address to send them to.")]
        : [el("p", {}, "Then press ", el("strong", {}, "Create"), " on GitHub.")])) : null;
    const at = fields.indexOf(null);
    if (at >= 0) fields[at] = attach;
    return [radios, ...fields, action, steps];
  }

  // The diagnostics, downloaded through the browser as Settings downloads
  // them, signed in as the person (rule DASH-21).
  async _wnDownload(entryId, date) {
    try {
      const response = await this._hass.fetchWithAuth(`/api/diagnostics/config_entry/${entryId}`);
      if (!response.ok) throw new Error(String(response.status));
      this._wnSave(await response.blob(), `device_sentinel_diagnostics_${date}.json`);
    } catch (err) {
      this._wnNext = { ...(this._wnNext || {}), failed: true };
      if (this._tab === "What's New") this._paintWhatsNew();
    }
  }

  // One of Device Sentinel's own files a form asks for, downloaded on the
  // person's press (rule DASH-21).
  async _wnDownloadFile(name) {
    try {
      const file = await this._call({ type: "device_sentinel/whats_new_file", name });
      this._wnSave(new Blob([file.text], { type: "text/markdown" }), name);
    } catch (err) {
      this._wnStale = true;
      if (this._tab === "What's New") this._paintWhatsNew();
    }
  }

  _wnSave(blob, name) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  }

  _paintRecommendations() {
    const { closing } = this._snapshot.recommendations;
    const { lines, cards: devices, networks } = this._recsInView();
    const report = this._recReport ? el("div", { class: "actrow" },
      el("span", { class: "muted" }, `${this._recReport.name} saved. Battery Notes' library does not list this yet.`),
      el("a", { class: "chip", href: this._recReport.url, target: "_blank", rel: "noopener noreferrer",
        style: "display:inline-flex;align-items:center;text-decoration:none",
        onclick: () => { this._recReport = null; } }, "Send to Battery Notes")) : null;
    const steps = this._recSteps();
    if (!lines.length && !devices.length && !networks.length) {
      this._pane.replaceChildren(...(steps ? [steps] : []), el("p", {}, "Nothing to recommend right now."), ...(report ? [report] : []));
      return;
    }
    const cards = lines.map((line) => {
      try {
        return this._recLineCard(line);
      } catch (err) {
        return el("article", { class: "rec" }, el("p", { class: "muted" }, "Device Sentinel could not draw this card."));
      }
    });
    // Recommendations about single devices, each listing its devices
    // (rule REC-04); a brief's "Open the list" arrives with its card
    // open, and is scrolled to once, not again at each answer (rule REC-11).
    const open = new URLSearchParams(window.location.search).get("open");
    let scrollTo = null;
    if (open && this._openFromAddress !== window.location.href) {
      this._openFromAddress = window.location.href;
      this._openCards.add(open);
      scrollTo = open;
    }
    // Each card drawn on its own (rule REC-14): one that cannot be drawn
    // shows a short note of its own, and the rest of the tab draws.
    const drawOne = (title, draw) => {
      try {
        return draw();
      } catch (err) {
        return el("article", { class: "rec" }, title ? el("h3", {}, title) : null,
          el("p", { class: "muted" }, "Device Sentinel could not draw this card."));
      }
    };
    const networkRank = Number.isFinite(this._snapshot.recommendations.network_rank)
      ? this._snapshot.recommendations.network_rank : 0;
    const rankOf = (value) => (Number.isFinite(value) ? value : Number.MAX_SAFE_INTEGER);
    // Most severe first; inside a place, lines, then device cards, then
    // the networks' cards, each in the order given (rule REC-01).
    const placed = [
      ...lines.map((line, i) => ({ rank: rankOf(line.rank), order: i, open: !line.acknowledged, key: `line:${line.key}`,
        node: () => drawOne("", () => cards[i]) })),
      ...devices.map((card, i) => ({ rank: rankOf(card.rank), order: 1000 + i, kind: card.kind, key: `card:${card.kind}`,
        // A card that could not be drawn stays under Open, with its note,
        // though it is not counted: what it holds is not known.
        open: Boolean(card.failed) || !Array.isArray(card.devices) || this._recCardOpen(card),
        // A card Home Assistant could not build arrives marked failed and
        // shows the same note (rules REC-14, CODE-20).
        node: () => drawOne(card.title, () => {
          if (card.failed) throw new Error("not built");
          return this._recDeviceCard(card, this._openCards.has(card.kind));
        }) })),
      ...networks.flatMap((row) => row.cards.map((card) => ({ rank: networkRank, card, row })))
        .map((item, i) => ({ rank: item.rank, order: 2000 + i, open: !item.card.acknowledged,
          key: `network:${item.row.key}:${item.card.kind}:${item.card.minute ?? item.card.channel ?? item.card.key ?? i}`,
          node: () => drawOne(item.card.title, () => this._networkCard(item.row, item.card, true)) })),
    ].sort((a, b) => a.rank - b.rank || a.order - b.order);
    // The cards still waiting, as the tab name and the Active
    // Recommendations button count them (rule REC-08).
    const count = this._activeRecs();
    const closedCount = placed.filter((item) => !item.open).length;
    // A brief's link to a closed card shows it under All.
    if (scrollTo && placed.some((item) => item.kind === scrollTo && !item.open)) this._recFilter = "all";
    const filter = this._recFilter || "open";
    // Open, Closed and All, as GitHub shows issues (rule REC-08): Open
    // is what waits, Closed is what was acknowledged, at full strength
    // so it reads, and All is both, the acknowledged ones faded.
    // A card ticked or unticked here stays where it is until the chip or
    // the tab changes, so the person is not moved mid-work (rule REC-11).
    const shown = placed.filter((item) => filter === "all" || (filter === "open") === item.open || this._recStay.has(item.key));
    this._recStay = new Set(shown.map((item) => item.key));
    const chips = el("div", { class: "chips" }, ...[["open", "Open", count], ["closed", "Closed", closedCount],
      ["all", "All", placed.length]].map(([key, label, n]) => el("button", {
      class: "chip", type: "button", "aria-pressed": String(key === filter),
      onclick: () => {
        this._recFilter = key;
        this._recStay = new Set();
        this._paintRecommendations();
      },
    }, `${label} ${n}`)));
    const empty = shown.length ? null : el("p", { class: "muted", style: "margin:0" },
      filter === "closed" ? "Nothing acknowledged yet." : "Nothing open. Every recommendation is acknowledged.");
    this._keepScroll(() => this._pane.replaceChildren(
      // Ordered by what ignoring each costs, and none is required
      // (rule REC-01).
      el("p", { style: "margin:0" }, count
        ? `${count} ${count === 1 ? "recommendation" : "recommendations"} to help Device Sentinel run better. None of them is required.`
        : "Nothing new to recommend."),
      chips, steps, report, empty,
      el("div", { class: filter === "closed" ? "reclist recclosed" : "reclist" }, ...shown.map((item) => item.node())),
      el("p", { class: "muted small", style: "margin:0;line-height:1.5" }, closing)));
    const target = scrollTo ? [...this._pane.querySelectorAll("article.rec")].find((a) => a.dataset.kind === scrollTo) : null;
    // A scroll is a nicety; a browser without one still shows the tab.
    if (target && typeof target.scrollIntoView === "function") target.scrollIntoView({ block: "start" });
  }

  // A new install's steps (rule REC-16): one card at the top of the tab
  // listing the five steps, which are done, which is current, and the
  // day each one waits for, the same in Simple and Advanced. Acknowledging a step skips it, and "Show all
  // recommendations" opens every step for the house.
  _recSteps() {
    const steps = this._snapshot.recommendations.steps;
    if (!steps || !Array.isArray(steps.steps)) return null;
    const admin = !(this._hass && this._hass.user) || this._hass.user.is_admin !== false;
    const setAll = async (on) => {
      try {
        await this._call({ type: "device_sentinel/recommendation_steps", all: on });
        this._snapshot.recommendations = await this._call({ type: "device_sentinel/recommendations" });
      } catch (err) {
        return;
      }
      this._paintActiveRecs();
      if (this._tab === "Recommendations" && !this._view) this._paintRecommendations();
    };
    if (!steps.shown) {
      // The person chose to see everything; the steps can come back
      // until the last day.
      return steps.all && steps.day <= steps.last_day && admin
        ? el("p", { class: "muted", style: "margin:0" }, "Showing all recommendations. ",
          el("button", { class: "linkbtn", type: "button", onclick: () => setAll(false) }, "Show them in steps"))
        : null;
    }
    const count = steps.steps.length;
    const rows = steps.steps.map((step) => {
      const head = `Step ${step.number} of ${count}: ${step.title}`;
      if (!step.open) {
        return el("li", { class: "step waiting" }, el("div", { class: "muted" }, head),
          el("div", { class: "muted small" }, step.day >= steps.last_day ? `Opens on day ${step.day}.`
            : `Opens on day ${step.day} or later, once the steps before it are done.`));
      }
      const words = step.words;
      // The Wi-Fi adapter step's question is on the Networks tab (rule DASH-23).
      const state = step.skipped ? null
        : step.finished ? (step.empty ? "Nothing to do in this step." : "Done.")
          : step.networks ? this._link("Open the Networks tab", this._tabPath("Networks"))
            : `${step.left} ${step.left === 1 ? "recommendation" : "recommendations"} below.`;
      return el("li", { class: step.current ? "step current" : (step.finished ? "step done" : "step") },
        el("div", { class: "stephead" }, head),
        step.current || !step.finished ? el("div", {}, words) : null,
        el("div", { class: "actrow" },
          state ? el("span", { class: "muted" }, state) : null,
          // Acknowledging the step skips it: each card and line in it is
          // acknowledged too, and unticking takes them back (rule REC-16).
          !step.finished || step.skipped ? this._ackBox(step.skipped, { step: step.number }) : null));
    });
    // The heading names the step the person is on, the first not yet
    // finished, with the day beside it, so it never reads as 14 steps.
    const on = steps.steps.find((step) => !step.finished) || steps.steps[count - 1];
    return el("article", { class: "rec steps", "data-kind": "steps" },
      el("h3", {}, `Step ${on.number} of ${count} (Day ${steps.day})`),
      el("p", { style: "margin:0" }, "Device Sentinel automatically detects as much as it can, but a few details from you will help it work more accurately in your home. To keep setup easy, we'll walk you through it one step at a time over the next two weeks."),
      el("ol", { class: "steplist" }, ...rows),
      admin ? el("div", { class: "actrow" },
        el("button", { class: "chip", type: "button", onclick: () => setAll(true) }, "Show all recommendations")) : null);
  }

  // Redraw without moving the page (rule REC-11): every scrolled
  // element from the pane up through Home Assistant's own, across the
  // shadow roots, is put back where it was.
  _keepScroll(redraw) {
    const kept = [];
    let node = this._pane;
    while (node) {
      if (node.scrollTop) kept.push([node, node.scrollTop]);
      node = node.parentNode || (node.host !== undefined ? node.host : null);
    }
    const page = document.scrollingElement;
    if (page && page.scrollTop && !kept.some(([n]) => n === page)) kept.push([page, page.scrollTop]);
    redraw();
    for (const [n, top] of kept) n.scrollTop = top;
  }

  // The acknowledgment tick (rule REC-07): one device on one card, or
  // one written line, and it can be unticked again.
  // A written line's card (rule REC-02).
  _recLineCard(line) {
    const text = line.text;
    const at = text.indexOf(":");
    const title = at > 0 ? text.slice(0, at) : "";
    const rest = (at > 0 ? text.slice(at + 1) : text).trim();
    const body = rest.charAt(0).toUpperCase() + rest.slice(1);
    // An integration recommended for exclusion, one card each (rules
    // MUTE-02, REC-03): its devices, and Exclude beside the tick that
    // keeps it watched.
    if (line.exclude) {
      const devices = line.devices || [];
      return el("article", { class: line.acknowledged ? "rec acked" : "rec" },
        title ? el("h3", {}, title) : null,
        el("p", {}, body),
        devices.length ? el("p", { class: "muted" }, devices.join(", ")) : null,
        el("div", { class: "actrow" },
          el("button", { class: "chip", type: "button", onclick: async (ev) => {
            // Held now: once the click is handled, a shadow root's event
            // no longer names its target.
            const btn = ev.target;
            btn.disabled = true;
            try {
              await this._call({ type: "device_sentinel/integration_exclude", domain: line.exclude, on: true, source: "recommendations_tab" });
            } catch (err) {
              btn.disabled = false;
              btn.after(el("span", { class: "actnote refused" }, err.message || "Home Assistant refused the change."));
              return;
            }
            await this._refresh();
          } }, "Exclude"),
          el("label", { class: "actrow" }, this._ackBox(line.acknowledged, { line: line.key }), "Keep watching it")));
    }
    return el("article", { class: line.acknowledged ? "rec acked" : "rec" },
      title ? el("h3", {}, title) : null,
      el("p", {}, body),
      el("div", { class: "actrow" },
        // What is changed in Zigbee2MQTT opens its page here, which has
        // the link to it.
        line.network ? this._link("Open Zigbee2MQTT's page", this._networkPath(line.network))
          : this._link("Open Device Sentinel settings", SETTINGS_PATH),
        this._ackBox(line.acknowledged, { line: line.key })));
  }

  _ackBox(on, which, after = null) {
    const box = el("input", { type: "checkbox", "aria-label": "Acknowledged", ...(on ? { checked: "" } : {}) });
    box.addEventListener("change", async () => {
      box.disabled = true;
      try {
        await this._call({ type: "device_sentinel/recommendation_ack", on: box.checked, ...which });
        this._snapshot.recommendations = await this._call({ type: "device_sentinel/recommendations" });
        if (after) await after();
      } catch (err) {
        box.checked = !box.checked;
      }
      this._paintActiveRecs();
      if (this._tab === "Recommendations" && !this._view) this._paintRecommendations();
    });
    // Ticked, it says it can be taken back (rule REC-07).
    return el("label", { class: "ack small", ...(on ? { title: ACK_HOVER } : {}) }, box, " Acknowledged");
  }

  _recDeviceCard(card, open) {
    // Previous and Next step only through the devices with a page here
    // (rule DASH-12).
    const ids = [...new Set(card.devices.map((row) => row.device_id))].filter((id) => this._pageOf(id) !== "home_assistant");
    // A whole card ticked counts nothing until it is unticked or opened
    // (rule REC-07).
    const unticked = card.card_acknowledged ? 0 : card.devices.filter((row) => !row.acknowledged).length;
    const from = TAB_SLUG.Recommendations;
    // A device set aside has no page here, so its name opens Home
    // Assistant's own page for it, never "no record" (rule DASH-12).
    const nameLink = (row) => (this._pageOf(row.device_id) === "home_assistant" ? this._nameLink(row.name, row.device_id) : el("a", {
      href: `${this._base}/device/${encodeURIComponent(row.device_id)}?from=${from}`,
      onclick: (ev) => {
        ev.preventDefault();
        // Previous and Next on the device page step through this card.
        this._keepList(from, ids);
        this._navigate(`${this._base}/device/${encodeURIComponent(row.device_id)}?from=${from}`);
      },
    }, row.name));
    // A save on a card reads everything again, so a new name, area or
    // type shows on the other tabs at once (rule DASH-11). Working on a
    // row takes the whole card's tick off (rule REC-07).
    const refresh = async () => {
      if (card.card_acknowledged) await this._untickCard(card);
      return this._refresh();
    };
    const pick = RECS_SELECTABLE.has(card.kind) ? this._recSelection(card, refresh) : null;
    const rows = card.devices.map((row) => {
      const note = el("span", { class: "small" }, "");
      const fail = (err) => { note.textContent = (err && err.message) || "That did not save."; };
      let action = null;
      if (card.kind === "power") action = this._recPowerPicker(row.device_id, refresh, fail, row.name);
      if (card.kind === "type") action = this._recTypePicker(row.device_id, refresh, fail);
      // Every card is answered in its own rows, as Power and Type are
      // (rule REC-04): the area, the name, the model's type.
      if (card.kind === "area") action = this._recAreaPicker(row.device_id, refresh, fail);
      if (card.kind === "names") action = this._recRename(row, refresh, fail);
      // A model split between types: which model and what this device
      // is now, then the type for the whole model.
      if (card.kind === "mixed_types") {
        action = el("span", { class: "actcol" }, el("span", { class: "small" }, `${row.model || "Unknown model"}: ${row.type}`),
          this._recTypePicker(row.device_id, refresh, fail));
      }
      // Words typed under Other, saved as a battery before Other asked:
      // answered battery or wired, each saying what it does (rule DEV-08).
      if (card.kind === "other_power") {
        const answer = (wiredAnswer) => el("button", { class: "chip", type: "button", onclick: async () => {
          const message = { type: "device_sentinel/device_power", device_id: row.device_id, choice: "Other",
            other: row.detail, wired: wiredAnswer, source: "recommendations" };
          if (!wiredAnswer) message.quantity = Number(row.quantity) || 1;
          try { await this._call(message); await refresh(); } catch (err) { fail(err); }
        } }, wiredAnswer ? "Wired" : "Battery");
        action = el("span", { class: "actcol" },
          el("span", { class: "small" }, `Typed: ${row.detail}`),
          el("span", { class: "actrow" }, answer(false), el("span", { class: "small muted" }, OTHER_BATTERY_WORDS)),
          el("span", { class: "actrow" }, answer(true), el("span", { class: "small muted" }, OTHER_WIRED_WORDS)));
      }
      // A battery device Zigbee2MQTT takes for mains-powered (rule REC-17).
      if (card.kind === "called_mains") action = el("span", { class: "small" }, row.detail);
      // The address two devices hold at once (rule UP-19).
      if (card.kind === "shared_address") action = el("span", { class: "small" }, `Address ${row.detail}`);
      // The switched-off cards (rule REC-05): one device, one kind.
      const TURN_ON = {
        last_seen: ["last_seen", 'Turn on its "Last seen"'],
        // Named for what it reports (rule REC-05).
        battery_off: ["battery", "Turn on its battery percentage sensor"],
        signal_off: ["signal", "Turn on its signal sensor"],
        node_status_off: ["node_status", "Turn on its Z-Wave status"],
        voltage_off: ["voltage", "Turn on its battery voltage sensor"],
        // A Lightwave or Tado connection sensor (rules STACK-16, STACK-17).
        hub_link_off: ["hub_link", "Turn on its connection sensor"],
        // Names the sensor it turns on (rules WATCH-04, REC-05).
        switch_on_to_watch: ["watch", `Turn on ${row.detail || "its sensor"}`],
      };
      if (TURN_ON[card.kind]) {
        const [kind, words] = TURN_ON[card.kind];
        action = el("button", { class: "chip", type: "button", onclick: async () => {
          // Where it was pressed, so the log says so (rules BRIEF-07, DEV-07).
          try { await this._call({ type: "device_sentinel/device_turn_on", device_id: row.device_id, kind, source: "recommendations" }); await refresh(); } catch (err) { fail(err); }
        } }, words);
      }
      // A device slow to judge for freeze (rule REC-06): the
      // same mute its device page offers, in the list. The device
      // leaves the card once muted.
      // A model that may report live, or cached values, after a restart
      // (rule WATCH-12): what was seen, the button that sets the model,
      // and what the setting does.
      if (card.kind === "restart_live" || card.kind === "restart_cached") {
        action = el("div", { class: "actcol" },
          el("span", {}, row.text),
          el("div", { class: "actrow" }, el("button", { class: "chip", type: "button", onclick: async () => {
            try { await this._call({ type: "device_sentinel/device_restart", device_id: row.device_id, mode: row.mode, source: "recommendations" }); await refresh(); } catch (err) { fail(err); }
          } }, row.button)),
          el("span", { class: "small muted" }, row.under));
      }
      // A model with devices behind on firmware (rule REC-12): what is
      // behind, the devices to open in Home Assistant, where the update
      // is installed, and for Zigbee2MQTT how to have every device checked.
      if (card.kind === "firmware") action = this._recFirmware(row);
      // A device that has never reported: excluded from the row, or
      // checked and left (rule REC-15).
      if (card.kind === "never_reported") {
        action = el("button", { class: "chip", type: "button", onclick: async () => {
          try { await this._call({ type: "device_sentinel/device_exclude", device_id: row.device_id, on: true, source: "recommendations" }); await refresh(); } catch (err) { fail(err); }
        } }, "Exclude");
      }
      if (card.kind === "slow") {
        action = el("button", { class: "chip", type: "button", onclick: async () => {
          try { await this._call({ type: "device_sentinel/device_mute", device_id: row.device_id, kind: "freeze", on: true, source: "recommendations" }); await refresh(); } catch (err) { fail(err); }
        } }, "Mute freeze");
      }
      return el("tr", row.acknowledged ? { class: "acked" } : {},
        pick ? pick.box(card.grouped ? (row.model_key || row.device_id) : row.device_id) : null,
        el("td", {}, nameLink(row)),
        // The area, or "Not Set" to set it; on the area card the row's own
        // chooser does that (rule DASH-04).
        el("td", { class: "small" }, card.kind === "area" ? el("span", { class: "muted" }, NOT_SET)
          // A row for a model has no area of its own.
          : card.kind.startsWith("restart_") || card.kind === "firmware" ? null
          : this._areaWords(row.area, row.device_id)),
        el("td", {}, el("div", { class: "actrow" }, action, note)),
        // Several updates can wait on one device, each with its own tick
        // (rule REC-12).
        el("td", { class: "ackhold" }, this._ackBox(row.acknowledged, { kind: card.kind, device_id: row.ack || row.device_id })));
    });
    if (card.grouped) return this._recModelCard(card, open, rows, nameLink, refresh, pick);
    // Every sensor Home Assistant switched off, turned on at once; one
    // the person switched off is left as it is (rule REC-05).
    let allOn = null;
    if (RECS_TURN_ON[card.kind]) {
      const ids = card.devices.filter((row) => !row.by_user).map((row) => row.device_id);
      if (ids.length) {
        const note = el("span", { class: "small" }, "");
        allOn = el("div", { class: "actrow" }, el("button", { class: "chip", type: "button", onclick: async (ev) => {
          const button = ev.target;
          button.disabled = true;
          const refused = await this._sendEach(ids, (id) => ({
            type: "device_sentinel/device_turn_on", device_id: id, kind: RECS_TURN_ON[card.kind], source: "recommendations",
          }));
          await refresh();
          if (refused) note.textContent = refused.message || "Home Assistant refused the change.";
          button.disabled = false;
        } }, "Turn All On"), note);
      }
    }
    return el("article", { class: card.card_acknowledged ? "rec acked" : "rec", "data-kind": card.kind },
      // The rows not yet acknowledged, the answers still needed (rule
      // REC-08); no number once every row is acknowledged.
      this._recHead(card, unticked ? `${card.title} (${unticked})` : card.title),
      card.body ? el("p", {}, card.body) : null,
      this._recDetails(card.kind, open, card,
        el("summary", {}, card.kind === "firmware"
          ? `Show the ${card.devices.length} ${card.devices.length === 1 ? "update" : "updates"}`
          : card.kind.startsWith("restart_")
          ? `Show the ${card.devices.length} ${card.devices.length === 1 ? "model" : "models"}`
          : `Show the ${card.devices.length} ${card.devices.length === 1 ? "device" : "devices"}`),
        allOn,
        pick ? el("div", {}, pick.all, pick.bar) : null,
        el("div", { class: "scroll" }, el("table", {}, el("tbody", {}, ...rows)))));
  }

  // The firmware card's row (rule REC-12). Each device behind opens its
  // Home Assistant device page, where the update entity's Install button
  // is. Zigbee2MQTT finds updates a device at a time, so its rows say how
  // to have it check them all, with a link to its dashboard where one is
  // in the sidebar.
  _recFirmware(row) {
    const devices = (row.behind || []).map((item) => el("li", {},
      el("a", { href: `/config/devices/device/${encodeURIComponent(item.device_id)}` }, item.name),
      item.installed ? el("span", { class: "small muted" }, ` ${item.installed}`) : null));
    let z2m = null;
    if (row.zigbee2mqtt) {
      // The same lookup the network page uses for the app's link.
      const found = this._networkApp("z2m");
      const where = found
        ? el("a", { href: found[1] }, "Open the Zigbee2MQTT dashboard")
        : "Open the Zigbee2MQTT dashboard";
      z2m = el("span", { class: "small" }, where, FIRMWARE_Z2M_WORDS);
    }
    return el("div", { class: "actcol" },
      el("span", {}, row.text),
      el("details", {}, el("summary", { class: "small" },
        `Show the ${devices.length} ${devices.length === 1 ? "device" : "devices"} to update`),
        el("ul", { class: "small" }, ...devices)),
      z2m);
  }

  // A card whose answer covers a model, one row per model (rules DEV-06,
  // REC-04): the maker and model, how many devices, one chooser and one
  // tick for them all, and the devices listed when the row is opened. A
  // device with no model, or one that stands for none, keeps its own
  // row, drawn as on any card.
  _recModelCard(card, open, deviceRows, nameLink, refresh, pick = null) {
    const groups = [];
    const byKey = new Map();
    card.devices.forEach((row, index) => {
      if (!row.model_key) { groups.push({ single: deviceRows[index], rows: [row] }); return; }
      let group = byKey.get(row.model_key);
      if (!group) { group = { key: row.model_key, model: row.model, rows: [], index }; byKey.set(row.model_key, group); groups.push(group); }
      group.rows.push(row);
      group.single = group.rows.length === 1 ? deviceRows[index] : null;
    });
    const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
    const drawn = groups.map((group) => {
      if (group.single) return group.single;
      const first = group.rows[0];
      const note = el("span", { class: "small" }, "");
      const fail = (err) => { note.textContent = (err && err.message) || "That did not save."; };
      let action = null;
      if (card.kind === "power") action = this._recPowerPicker(first.device_id, refresh, fail, group.model);
      if (card.kind === "type") action = this._recTypePicker(first.device_id, refresh, fail);
      if (card.kind === "mixed_types") {
        const counts = {};
        for (const row of group.rows) counts[row.type] = (counts[row.type] || 0) + 1;
        const split = Object.keys(counts).sort().map((type) => `${counts[type]} ${type}`).join(", ");
        action = el("span", { class: "actcol" }, el("span", { class: "small" }, split),
          this._recTypePicker(first.device_id, refresh, fail, "recommendations", true));
      }
      const acked = group.rows.every((row) => row.acknowledged);
      const list = el("details", {},
        el("summary", {}, `${group.model}, ${plural(group.rows.length, "device", "devices")}`),
        el("ul", { class: "modeldevices", style: "margin:4px 0 0;padding-left:18px" },
          ...group.rows.map((row) => el("li", {}, nameLink(row),
            card.kind === "mixed_types" ? el("span", { class: "small" }, `, ${row.type}`) : null,
            row.area ? el("span", { class: "small muted" }, `, ${row.area}`) : null))));
      return el("tr", acked ? { class: "acked" } : {},
        pick ? pick.box(group.key) : null,
        el("td", {}, list),
        el("td", { class: "small" }, ""),
        el("td", {}, el("div", { class: "actrow" }, action, note)),
        el("td", { class: "ackhold" }, this._ackGroupBox(acked, card.kind, group.rows.map((row) => row.device_id))));
    });
    const left = card.devices.filter((row) => !row.acknowledged);
    // The answers still needed: one for each model, one for each device
    // with no model (rule REC-08), as the server counts them.
    const needed = new Set(left.map((row) => row.model_key || row.device_id)).size;
    const all = new Set(card.devices.filter((row) => row.model_key).map((row) => row.model_key)).size;
    const counted = needed && !card.card_acknowledged ? ` (${needed})` : "";
    return el("article", { class: card.card_acknowledged ? "rec acked" : "rec", "data-kind": card.kind },
      this._recHead(card, `${card.title}${counted}`),
      el("p", {}, card.body),
      this._recDetails(card.kind, open, card,
        el("summary", {}, `Show the ${all ? `${plural(all, "model", "models")} and ` : ""}${plural(card.devices.length, "device", "devices")}`),
        pick ? el("div", {}, pick.all, pick.bar) : null,
        el("div", { class: "scroll" }, el("table", {}, el("tbody", {}, ...drawn)))));
  }

  // One tick for a model's row: each of its devices ticked or unticked
  // together (rule REC-07).
  _ackGroupBox(on, kind, ids) {
    const box = el("input", { type: "checkbox", "aria-label": "Acknowledged", ...(on ? { checked: "" } : {}) });
    box.addEventListener("change", async () => {
      box.disabled = true;
      try {
        for (const id of ids) await this._call({ type: "device_sentinel/recommendation_ack", on: box.checked, kind, device_id: id });
        this._snapshot.recommendations = await this._call({ type: "device_sentinel/recommendations" });
      } catch (err) {
        box.checked = !box.checked;
      }
      this._paintActiveRecs();
      if (this._tab === "Recommendations" && !this._view) this._paintRecommendations();
    });
    return el("label", { class: "ack small", ...(on ? { title: ACK_HOVER } : {}) }, box, " Acknowledged");
  }

  // A card's device list, remembered open or closed as the person
  // leaves it (rule REC-11).
  _recDetails(kind, open, card, ...children) {
    const details = el("details", open ? { open: "" } : {}, ...children);
    // A card drawn again already open reports a toggle in some browsers;
    // only a card the person opens counts as opened.
    let wasOpen = Boolean(open);
    details.addEventListener("toggle", async () => {
      const opened = details.open && !wasOpen;
      wasOpen = details.open;
      if (details.open) this._openCards.add(kind);
      else this._openCards.delete(kind);
      // Opening a ticked card is working on it again: the whole card's
      // tick comes off and its count returns (rule REC-07).
      if (opened && card && card.card_acknowledged) {
        await this._untickCard(card);
        this._paintActiveRecs();
        if (this._tab === "Recommendations" && !this._view) this._paintRecommendations();
      }
    });
    return details;
  }

  // A card's heading, with the tick that silences the whole card, closed
  // or open (rule REC-07).
  _recHead(card, title) {
    const head = el("h3", {}, title);
    return el("div", { class: "rechead" }, head, this._ackBox(Boolean(card.card_acknowledged), { card: card.kind }));
  }

  async _untickCard(card) {
    card.card_acknowledged = false;
    try {
      await this._call({ type: "device_sentinel/recommendation_ack", on: false, card: card.kind });
      this._snapshot.recommendations = await this._call({ type: "device_sentinel/recommendations" });
    } catch (err) {
      // The card was taken back on the server, or is gone: the next
      // reading shows it as it is.
    }
  }

  // The Power choices in a list row, as the device page's pencil
  // offers them; Save sets the whole model, as there.
  // Rows selected and answered together (rule REC-04): a box on each
  // row and one for all, and once a row is selected, one answer at the
  // top that sets every selected row as if each were answered in turn.
  // A grouped card's row is a model, and one answer sets its devices.
  _recSelection(card, refresh) {
    const groups = [];
    const byKey = new Map();
    for (const row of card.devices) {
      const key = card.grouped ? (row.model_key || row.device_id) : row.device_id;
      let group = byKey.get(key);
      if (!group) {
        group = { key, model: Boolean(card.grouped && row.model_key), devices: [], first: row.device_id };
        byKey.set(key, group);
        groups.push(group);
      }
      group.devices.push(row.device_id);
    }
    const chosen = new Set();
    const boxes = new Map();
    const words = el("span", { class: "small" }, "");
    const note = el("span", { class: "small" }, "");
    const control = el("span", { class: "actrow" });
    const bar = el("div", { class: "actrow recselect", hidden: "" }, words, control, note);
    const all = el("input", { type: "checkbox", "aria-label": "Select all" });
    const paint = () => {
      const picked = groups.filter((group) => chosen.has(group.key));
      bar.hidden = picked.length === 0;
      all.checked = groups.length > 0 && picked.length === groups.length;
      const models = picked.filter((group) => group.model).length;
      const lone = picked.length - models;
      const devices = picked.reduce((n, group) => n + group.devices.length, 0);
      const parts = [];
      if (models) parts.push(`${models} ${models === 1 ? "model" : "models"}`);
      if (lone) parts.push(`${lone} ${lone === 1 ? "device" : "devices"}`);
      words.textContent = `${parts.join(" and ")} selected`
        + (models ? `, ${devices} ${devices === 1 ? "device" : "devices"}` : "");
      note.textContent = "";
    };
    all.addEventListener("change", () => {
      for (const group of groups) {
        if (all.checked) chosen.add(group.key); else chosen.delete(group.key);
        const box = boxes.get(group.key);
        if (box) box.checked = all.checked;
      }
      paint();
    });
    const box = (key) => {
      const input = el("input", { type: "checkbox", "aria-label": "Select" });
      boxes.set(key, input);
      input.addEventListener("change", () => {
        if (input.checked) chosen.add(key); else chosen.delete(key);
        paint();
      });
      return el("td", { class: "selhold" }, input);
    };
    const fail = (err) => { note.textContent = (err && err.message) || "That did not save."; };
    // One device answers for a model (rule DEV-06); an area is each device's own.
    const targets = () => {
      const picked = groups.filter((group) => chosen.has(group.key));
      return card.kind === "area" ? picked.flatMap((group) => group.devices) : picked.map((group) => group.first);
    };
    if (card.kind === "power") control.append(this._recPowerPicker(null, refresh, fail, "", "recommendations", targets));
    if (card.kind === "type") control.append(this._recTypePicker(null, refresh, fail, "recommendations", false, targets));
    if (card.kind === "area") {
      this._areaPicker(null, refresh, fail, "recommendations", targets).then((picker) => control.replaceChildren(picker));
    }
    paint();
    return { bar, all: el("label", { class: "small" }, all, " Select all"), box };
  }

  // Battery or wired, for words typed under Other (rule DEV-08).
  _otherHow(about = "", value = "") {
    const how = el("select", { class: "actinput", "aria-label": `Battery or wired${about ? ` ${about}` : ""}` },
      el("option", { value: "" }, "Battery or wired?"),
      el("option", { value: "battery" }, "Battery"),
      el("option", { value: "wired" }, "Wired"));
    how.value = value;
    return how;
  }

  // Each target in turn, the first refusal kept and the rest still sent.
  async _sendEach(ids, message) {
    let first = null;
    for (const id of ids) {
      try { await this._call(message(id)); } catch (err) { if (!first) first = err; }
    }
    return first;
  }

  _recPowerPicker(deviceId, refresh, fail, deviceName = "", source = "recommendations", targets = null) {
    const power = this._snapshot.recommendations.power || {};
    const [qmin, qmax] = power.quantity || [1, 8];
    const wired = power.wired || [];
    const select = el("select", { class: "actinput", "aria-label": targets ? "What powers the selected devices" : "What powers this device" },
      el("option", { value: "" }, "Choose…"), ...(power.choices || []).map((c) => el("option", { value: c }, c)));
    const quantity = el("select", { class: "actinput", "aria-label": targets ? "How many in each selected device" : "How many" },
      ...Array.from({ length: qmax - qmin + 1 }, (_, i) => qmin + i).map((n) => el("option", { value: String(n) }, `× ${n}`)));
    const other = el("input", { class: "actinput", type: "text", maxlength: "40", placeholder: "Battery or power source",
      "aria-label": targets ? "Battery or power source for the selected devices" : "Battery or power source" });
    // Words typed under Other are a battery or a wired source (rule DEV-08).
    const how = this._otherHow(targets ? "for the selected devices" : "");
    const repaint = () => {
      const typed = select.value === power.other;
      quantity.style.display = select.value && !wired.includes(select.value) && (!typed || how.value === "battery") ? "" : "none";
      other.style.display = typed ? "" : "none";
      how.style.display = typed ? "" : "none";
    };
    how.addEventListener("change", repaint);
    select.addEventListener("change", repaint);
    repaint();
    const save = el("button", { class: "chip", type: "button", onclick: async () => {
      if (!select.value) return;
      // Where it was set, so the log says so (rules BRIEF-07, DEV-07).
      const message = { type: "device_sentinel/device_power", device_id: deviceId, choice: select.value, source };
      if (!wired.includes(select.value)) message.quantity = Number(quantity.value);
      if (select.value === power.other) {
        if (!how.value) { fail({ message: "Choose battery or wired." }); return; }
        message.other = other.value;
        message.wired = how.value === "wired";
        if (message.wired) delete message.quantity;
      }
      if (targets) {
        const ids = targets();
        if (!ids.length) return;
        const refused = await this._sendEach(ids, (id) => ({ ...message, device_id: id }));
        await refresh();
        if (refused) fail(refused);
        return;
      }
      try {
        const reply = await this._call(message);
        // The device leaves the card once saved, so Send to Battery
        // Notes is offered above the cards (rule DEV-09).
        if (source === "recommendations") {
          this._recReport = reply && reply.report_url
            ? { device_id: deviceId, name: deviceName, url: reply.report_url } : null;
        }
        await refresh();
      } catch (err) { fail(err); }
    } }, targets ? "Set selected" : "Save");
    return el("span", { class: "actrow" }, select, other, how, quantity, save);
  }


  // The Type choices in a list row, as the device page's
  // pencil offers them; Save sets the whole model, as there.
  _recTypePicker(deviceId, refresh, fail, source = "recommendations", wholeModel = false, targets = null) {
    const kinds = this._snapshot.recommendations.types || { choices: [], other: "Other" };
    const select = el("select", { class: "actinput", "aria-label": targets ? "What the selected devices are" : "What this device is" },
      el("option", { value: "" }, "Choose…"), ...kinds.choices.map((c) => el("option", { value: c }, c)));
    const other = el("input", { class: "actinput", type: "text", maxlength: "40", placeholder: "What it is",
      "aria-label": targets ? "Your own words for what the selected devices are" : "Your own words for what this device is" });
    const save = el("button", { class: "chip", type: "button", disabled: "", onclick: async () => {
      if (!select.value) return;
      // Where it was set, so the log says so (rules BRIEF-07, DEV-07).
      const message = { type: "device_sentinel/device_type", device_id: deviceId, choice: select.value, source };
      if (select.value === kinds.other) message.other = other.value;
      // A model's row sets the whole model, its devices' own answers with it (rule REC-04).
      if (wholeModel) message.whole_model = true;
      if (targets) {
        const ids = targets();
        if (!ids.length) return;
        const refused = await this._sendEach(ids, (id) => ({ ...message, device_id: id }));
        await refresh();
        if (refused) fail(refused);
        return;
      }
      try { await this._call(message); await refresh(); } catch (err) { fail(err); }
    } }, targets ? "Set selected" : "Save");
    const repaint = () => {
      other.style.display = select.value === kinds.other ? "" : "none";
      save.disabled = !select.value;
    };
    select.addEventListener("change", repaint);
    repaint();
    return el("span", { class: "actrow" }, select, other, save);
  }

  // The area chooser in a No Area Assigned row (rule REC-04): the
  // same areas the device page offers; Save moves this one device, in
  // Home Assistant.
  _recAreaPicker(deviceId, refresh, fail) {
    const holder = el("span", { class: "actrow" }, el("span", { class: "muted small" }, "Loading the areas."));
    this._areaPicker(deviceId, refresh, fail, "recommendations").then((picker) => holder.replaceChildren(picker));
    return holder;
  }

  // A new name in a Devices Sharing A Name row (rule REC-04), held for a
  // yes when another device shows it, as on the device page (rule
  // DASH-10). The device leaves the card once no other device shares
  // its name.
  _recRename(row, refresh, fail) {
    const input = el("input", { class: "actinput", type: "text", "aria-label": `A new name for ${row.name}`, value: row.own_name || row.name || "" });
    const ask = el("span", { class: "actrow" });
    const send = async (confirm) => {
      ask.replaceChildren();
      try {
        await this._call({ type: "device_sentinel/device_rename", device_id: row.device_id, name: input.value,
          confirm, source: "recommendations" });
        await refresh();
      } catch (err) {
        if (err && err.code === "name_in_use") {
          ask.replaceChildren(el("span", { class: "small" }, err.message),
            el("button", { class: "chip", type: "button", onclick: () => send(true) }, "Save anyway"));
        } else fail(err);
      }
    };
    const save = el("button", { class: "chip", type: "button", onclick: () => send(false) }, "Save");
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") send(false); });
    return el("span", { class: "actcol" }, el("span", { class: "actrow" }, input, save), ask);
  }

  _standingText(row) {
    return row.standing === "excluded" && row.first_seen ? "Excluded when first seen" : STANDING[row.standing];
  }

  _outageDevices(outage) {
    if (outage.open) return "still down";
    if (outage.devices === null || outage.devices === undefined) return "";
    if (!outage.worst) return `none of ${outage.devices}`;
    return `${outage.worst} of ${outage.devices}`;
  }

  _paintIntegrations() {
    const all = this._snapshot.integrations.rows;
    const simple = this._isSimple();
    const owns = (row) => Boolean(row.devices);
    const muted = (row) => Boolean(row.mutes && Object.values(row.mutes).some(Boolean));
    const hasTrouble = (row) => Boolean(row.down_since || Object.keys(row.trouble || {}).length);
    // Watched, recommended, with trouble, excluded and muted, each its
    // own chip (rule DASH-16). Watched is an integration with devices to
    // watch, neither excluded nor muted for everything.
    const filters = {
      all: () => true,
      watched: (row) => !row.excluded && !(row.mutes && row.mutes.everything) && (row.watched || 0) > 0,
      recommended: (row) => Boolean(row.recommended),
      trouble: (row) => !row.excluded && hasTrouble(row),
      excluded: (row) => Boolean(row.excluded),
      muted: (row) => !row.excluded && muted(row),
    };
    const counts = Object.fromEntries(INTEGRATION_FILTERS.map(([key]) => [key, all.filter(filters[key]).length]));
    if (!filters[this._integrationFilter]) this._integrationFilter = "all";
    let rows = all.filter(filters[this._integrationFilter]);
    const sort = this._integrationSort;
    if (sort) {
      rows = [...rows].sort((a, b) => (a.name.toLowerCase() < b.name.toLowerCase() ? -1 : 1) * sort.dir);
    }
    const direction = sort ? sort.dir : 1;
    const header = el("button", {
      class: "sort", type: "button",
      "aria-sort": !sort ? "none" : direction === 1 ? "ascending" : "descending",
      onclick: () => {
        this._integrationSort = { key: "name", dir: sort && direction === 1 ? -1 : 1 };
        this._paintIntegrations();
      },
    }, "INTEGRATION");
    const devices = all.filter((row) => !row.excluded).reduce((n, row) => n + (row.watched || 0), 0);
    const open = all.filter((row) => row.recommended).length;
    const summary = el("p", { style: "margin:0;line-height:1.5" },
      `${all.length} ${all.length === 1 ? "integration" : "integrations"}, ${devices} ${devices === 1 ? "device" : "devices"} watched.`
      + (open ? ` ${open} ${open === 1 ? "is" : "are"} recommended for exclusion.` : ""));
    const how = el("p", { class: "muted small", style: "margin:0;line-height:1.5" },
      "Each button works on all the integration's devices at once, and pressing it again undoes it. ",
      el("strong", {}, "Exclude"), " stops the watching; what its devices recorded is deleted at midnight, "
      + "so pressing it again before then loses nothing. ",
      el("strong", {}, "Mute"), " keeps the watching and stops the reports. A single device is muted or "
      + "excluded on its own page.");
    const chips = el("div", { class: "chips" }, ...INTEGRATION_FILTERS.filter(([key]) =>
      key === "all" || counts[key] || this._integrationFilter === key).map(([key, label]) =>
      el("button", {
        class: "chip", type: "button", "aria-pressed": String(key === this._integrationFilter),
        onclick: () => {
          this._integrationFilter = key;
          this._paintIntegrations();
        },
      }, `${label} ${counts[key]}`)));
    // Integrations with nothing to watch, Home Assistant's own services,
    // fold into one closed row under the rest (rule DASH-16).
    const folds = (row) => row.standing === "service" && !row.excluded && !muted(row);
    const folded = this._integrationFilter === "all" ? rows.filter(folds) : [];
    if (folded.length) rows = rows.filter((row) => !folds(row));
    this._servicesOpen = !!this._servicesOpen;
    const columns = simple ? 3 : 5;
    const table = el("table", { "data-shares": "integrations" },
      el("thead", {}, el("tr", {},
        el("th", {}, header), el("th", {}, "EXCLUDE AND MUTE"),
        // Advanced adds the counts nothing else on the tab shows (rule DASH-16).
        simple ? null : el("th", { class: "num" }, "SET ASIDE"),
        simple ? null : el("th", { class: "num" }, "OUTAGES, 14 DAYS"),
        el("th", {}, "TROUBLE"))),
      el("tbody", {}, ...rows.map((row) => el("tr", { class: row.excluded ? "excluded" : "" },
        el("td", {},
          this._link(row.name, this._integrationPath(row.domain)),
          owns(row) ? ` (${row.devices}) ` : " ",
          el("span", { class: "small" }, row.domain),
          // An integration with no hardware, or one with nothing to
          // watch, says so under its name.
          !owns(row) || !["watched", "excluded", "muted"].includes(row.standing)
            ? el("div", { class: "small", title: STANDING_MEANING[row.standing] || "" }, this._standingText(row)
              + ((row.standing === "no_hardware" || row.standing === "helper") && row.adds_to
                ? `, on ${row.adds_to} ${row.adds_to === 1 ? "device" : "devices"}` : ""))
            : null,
          // What Device Sentinel recommends, under the name (rule MUTE-02).
          row.recommended
            ? el("div", { class: "recommended" }, "Recommended: ", el("strong", {}, "Exclude"), `, ${row.recommended}`)
            : null,
          // A polling integration's note, under the name: what Device
          // Sentinel can and cannot see through it (rule UP-18).
          row.note ? el("div", { class: "small", style: "margin-top:2px;line-height:1.4" }, row.note) : null),
        el("td", {}, owns(row) ? this._integrationButtons(row) : null),
        simple ? null : el("td", { class: "num" }, row.set_aside ? String(row.set_aside) : ""),
        simple ? null : el("td", { class: "num" }, row.outages ? String(row.outages) : ""),
        el("td", { class: "trouble" }, row.excluded ? "" : this._troubleText(row)))),
      ...(folded.length ? [el("tr", { class: "foldrow" }, el("td", { colspan: String(columns) },
        el("span", {}, `Integrations with nothing to watch (${folded.length})`), " ",
        el("button", { class: "chip", type: "button", "aria-expanded": String(this._servicesOpen),
          onclick: () => { this._servicesOpen = !this._servicesOpen; this._paintIntegrations(); } },
        this._servicesOpen ? "Hide" : "Show")))] : []),
      ...(this._servicesOpen ? folded.map((row) => el("tr", {},
        el("td", {}, this._link(row.name, this._integrationPath(row.domain)),
          owns(row) ? ` (${row.devices}) ` : " ", el("span", { class: "small" }, row.domain),
          el("div", { class: "small", title: STANDING_MEANING[row.standing] || "" }, this._standingText(row))),
        el("td", {}, owns(row) ? this._integrationButtons(row) : null),
        simple ? null : el("td", { class: "num" }, row.set_aside ? String(row.set_aside) : ""),
        simple ? null : el("td", { class: "num" }, row.outages ? String(row.outages) : ""),
        el("td", { class: "trouble" }, this._troubleText(row)))) : [])));
    const note = this._integrationNote && this._integrationNote.domain === "*"
      ? el("p", { class: "actnote refused" }, this._integrationNote.text) : null;
    this._pane.replaceChildren(...[summary, how, chips, note, el("div", { class: "scroll" }, table),
      ...this._expectedOutages()].filter((part) => part));
  }

  // An integration's five buttons: one press each, no confirm, and a
  // second press undoes it (rules MUTE-03, MUTE-09). Mute everything
  // lights the three single mutes and holds them; an excluded
  // integration's mutes rest. Unavailable is never muted by
  // integration (rule MUTE-06).
  _integrationButtons(row, source = "integrations_tab") {
    const act = async (message) => {
      this._integrationNote = null;
      try {
        await this._call(message);
      } catch (err) {
        // On the tab, the refusal names the integration above the table;
        // on its own page, it sits under its buttons.
        this._integrationNote = source === "integration_page"
          ? { domain: row.domain, text: err.message || "Home Assistant refused the change." }
          : { domain: "*", text: `${row.name}: ${err.message || "Home Assistant refused the change."}` };
      }
      await this._refresh();
    };
    const mutes = row.mutes || {};
    const exclude = el("button", {
      class: row.excluded ? "chip on" : "chip", type: "button", "aria-pressed": String(Boolean(row.excluded)),
      title: row.excluded ? "History deleted at midnight. Press again before then to keep it." : "",
      onclick: () => act({ type: "device_sentinel/integration_exclude", domain: row.domain, on: !row.excluded, source }),
    }, row.excluded ? "✓ Excluded" : "Exclude");
    const mute = (kind, words) => {
      const covered = kind !== "everything" && mutes.everything;
      const lit = Boolean(mutes[kind] || covered);
      const resting = Boolean(row.excluded) || covered;
      return el("button", {
        class: lit ? "chip on" : "chip", type: "button", "aria-pressed": String(lit),
        ...(resting ? { "aria-disabled": "true" } : {}),
        onclick: () => {
          if (resting) return;
          act({ type: "device_sentinel/integration_mute", domain: row.domain, kind, on: !mutes[kind], source });
        },
      }, lit ? `✓ ${words}` : words);
    };
    return el("div", { class: "actrow intbuttons" }, exclude,
      mute("everything", "Mute everything"), mute("freeze", "Mute freeze"),
      mute("battery", "Mute battery"), mute("signal", "Mute signal"));
  }

  // What is wrong now on an integration's devices, worst first, and
  // whether it is down (rule DASH-16).
  _troubleText(row) {
    const parts = [];
    if (row.down_since) parts.push(`Down since ${moment(row.down_since)}`);
    for (const [kind, words, one] of TROUBLE_WORDS) {
      const n = (row.trouble || {})[kind];
      if (n) parts.push(`${n} ${n === 1 && one ? one : words}`);
    }
    return parts.join(", ");
  }

  // Home Assistant's own window for an entity, the one a dashboard
  // opens: its value, its history, and a gear to its settings.
  _moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", {
      detail: { entityId }, bubbles: true, composed: true,
    }));
  }

  // An integration with no hardware of its own, or a helper: the
  // devices it adds entities to, each device opening its page here and
  // each entity opening Home Assistant's window.
  _paintRiderPage(page, back) {
    const count = page.devices.length;
    const what = page.standing === "helper"
      ? `Helper. A Home Assistant helper linked to ${count} ${count === 1 ? "device" : "devices"}.`
      : `No hardware. An add-on that puts its entities on ${count} ${count === 1 ? "device" : "devices"} other integrations own.`;
    const head = el("div", { class: "pagehead" },
      el("div", {},
        el("h2", {}, page.name, " ", el("span", { class: "small" }, page.domain)),
        el("div", { class: "muted" }, `${what} Its entities never count as ${count === 1 ? "that device" : "those devices"} reporting.`)),
      el("div", { class: "links" },
        this._link("Open in Home Assistant", `/config/integrations/integration/${encodeURIComponent(page.domain)}`)));
    const entity = (id) => el("button", {
      class: "entity", type: "button", title: "Open in Home Assistant",
      onclick: () => this._moreInfo(id),
    }, id);
    const table = el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["DEVICE", "AREA", "ITS ENTITIES"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...page.devices.map((d) => el("tr", {},
        el("td", {}, this._nameLink(d.name, d.device_id)),
        el("td", {}, d.area || ""),
        el("td", {}, ...d.entities.flatMap((id, i) => (i ? [el("br"), entity(id)] : [entity(id)]))))))));
    this._pane.replaceChildren(back, head, table);
  }

  _paintIntegrationPage() {
    const page = this._page;
    const back = el("p", { style: "margin:0" }, this._backLink());
    if (!page) {
      this._pane.replaceChildren(back, el("p", { class: "muted" }, "Loading."));
      return;
    }
    if (page.error) {
      this._pane.replaceChildren(back, el("p", {}, page.error));
      return;
    }
    if (page.rider) {
      this._paintRiderPage(page, back);
      return;
    }
    const watched = page.devices.filter((d) => d.watched).length;
    // Counted as the Integrations tab counts it: muted from
    // everything, not a battery or signal mute alone.
    const muted = page.devices.filter((d) => (d.muted_global === undefined ? d.muted : d.muted_global)).length;
    // An excluded device is counted and worded as the Devices tab has
    // it, not as set aside (rules DASH-12, MUTE-03).
    const isExcluded = (d) => !d.watched && /^excluded\b/.test(d.set_aside || "");
    const excludedCount = page.devices.filter(isExcluded).length;
    const aside = page.devices.length - watched - excludedCount;
    const standingOf = (d) => (d.watched ? watchedWords(d.muted)
      : isExcluded(d) ? (/^excluded \(integration/.test(d.set_aside) ? "Excluded by its integration."
        : `Excluded by you, ${d.page === false ? "history deleted" : "history kept until midnight"}.`)
        : `Set aside: ${d.set_aside}`);
    const open = page.devices.filter((d) => d.problem && !d.acknowledged).length;
    const acked = page.devices.filter((d) => d.acknowledged).length;
    const standingLine = `${this._standingText(page)}. ${watched} watched`
      + `${muted ? `, ${muted} of them muted` : ""}${excludedCount ? `, ${excludedCount} excluded` : ""}${aside ? `, ${aside} set aside` : ""}.`;
    const head = el("div", { class: "pagehead" },
      el("div", {},
        el("h2", {}, page.name, " ", el("span", { class: "small" }, page.domain)),
        el("div", { class: "muted" }, standingLine),
        // A polling integration's note (rule UP-18).
        page.note ? el("p", { class: "small", style: "margin:6px 0 0;line-height:1.5" }, page.note) : null,
        // Why its devices' commands are not timed (rule SIG-28).
        page.response_note ? el("p", { class: "small", style: "margin:6px 0 0;line-height:1.5" },
          ...responseNoteParts(page.response_note, true)) : null),
      el("div", { class: "links" },
        this._link("Open in Home Assistant", `/config/integrations/integration/${encodeURIComponent(page.domain)}`),
        this._link("Device Sentinel settings", SETTINGS_PATH)));
    // Exclude the integration, or take it back, here as well as in
    // Settings, in Simple and Advanced alike (rule MUTE-03).
    // The Integrations tab's five buttons for this integration, the same
    // look and the same rules: lit when on, and a second press undoes
    // each (rules MUTE-03, DASH-16). Lit as the page read them, which is
    // newer than the tab's list.
    const tabRow = { domain: page.domain, name: page.name, excluded: page.excluded, mutes: page.mutes || {} };
    const exclusion = el("div", { style: "display:flex;flex-direction:column;gap:6px" },
      this._integrationButtons(tabRow, "integration_page"),
      // Keeping the history is offered only while there is some to keep:
      // after the midnight that deleted it, the page says so (rule MUTE-03).
      page.excluded
        ? el("span", { class: "muted" }, page.history_kept === false
          ? "Device Sentinel does not watch its devices. Their history was deleted at the midnight after it was excluded."
          : "Device Sentinel does not watch its devices, and deletes their history at the midnight after it is excluded. Press Excluded again before then to keep it.")
        : null,
      this._integrationNote && this._integrationNote.domain === page.domain
        ? el("span", { class: "actnote refused" }, this._integrationNote.text) : null);
    const stat = (label, value, note) => el("div", { class: "stat" },
      el("div", { class: "small" }, label), el("div", { class: "v" }, value, note ? el("span", { class: "small" }, ` ${note}`) : null));
    const stats = el("div", { class: "stats" },
      stat("Watched", String(watched)),
      stat("Problems", String(open + acked), acked ? `${acked} acknowledged` : ""),
      stat("Outages, 14 days", String(page.outages.length)),
      stat("Bursts of updates, 7 days", String(page.bursts)));
    const recs = page.recommendations.length
      ? page.recommendations.map((line) => el("p", { style: "margin:0;line-height:1.5" }, line))
      : [el("p", { class: "muted", style: "margin:0" }, "None for this integration.")];
    const outages = page.outages.length
      ? el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {}, ...["WENT DOWN", "WHAT", "FOR", "DEVICES THAT WENT DOWN"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...page.outages.map((o) => el("tr", {},
          el("td", {}, moment(o.went_down)),
          el("td", {}, o.what),
          el("td", {}, o.open ? "still down" : o.duration === null ? "not recorded" : span(o.duration)),
          el("td", {}, this._outageDevices(o)))))))
      : el("p", { class: "muted", style: "margin:0" }, "None in the last 14 days.");
    const devices = el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["DEVICE", "STANDING", "PROBLEM"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...page.devices.map((d) => el("tr", {},
        // A device set aside that Device Sentinel never watched has no
        // page here, so its name opens Home Assistant's own, and
        // Previous and Next pass it by (rule DASH-12).
        el("td", {}, d.page === false ? this._link(d.name, `/config/devices/device/${encodeURIComponent(d.device_id)}`)
          : this._nameLink(d.name, d.device_id)),
        el("td", {}, standingOf(d)),
        el("td", {}, d.problem ? `${d.problem}${d.acknowledged ? ", acknowledged" : ""}` : ""))))));
    // Devices another integration owns that reach Home Assistant
    // through the broker, such as Tasmota's, on MQTT's page beneath
    // its own (rule DASH-13).
    const riders = page.behind_broker || [];
    const ridersTable = riders.length
      ? el("div", { class: "scroll" }, el("table", {},
          el("thead", {}, el("tr", {}, ...["DEVICE", "INTEGRATION", "STANDING", "PROBLEM"].map((h) => el("th", {}, h)))),
          el("tbody", {}, ...riders.map((d) => el("tr", {},
            el("td", {}, this._deviceLink(d.name, d.device_id)),
            el("td", {}, d.integration),
            el("td", {}, d.watched ? watchedWords(d.muted) : `Set aside: ${d.set_aside}`),
            el("td", {}, d.problem ? `${d.problem}${d.acknowledged ? ", acknowledged" : ""}` : ""))))))
      : null;
    // An integration that reports on a schedule: how many days each gap
    // between its updates was seen, over 180 days and 14, and the gap
    // its stop is judged against (rule UP-20). Each chart's longest
    // regular gap is blue, the rest grey; the dashed line is the days a
    // gap needs to be regular; a known speed, as Tado's 30 minutes, is
    // outlined.
    const gaps = page.gaps;
    const gapChart = (c) => {
      const top = Math.max(c.need, ...c.bars.map((b) => b.days), 1) * 1.15;
      const every = Math.max(1, Math.ceil(c.bars.length / 8));
      const named = (b, i) => c.bars.length <= 14 || i === 0 || i === c.bars.length - 1
        || b.step === c.regular || b.step === gaps.floor || i % every === 0;
      const regular = c.bars.find((b) => b.step === c.regular);
      return el("div", { class: "rulebox" },
        el("div", { class: "ruletitle" }, c.title, " ", el("span", { class: "small" }, `· ${c.detail}`)),
        el("div", { class: "gaps rulechart", role: "img",
          "aria-label": `${c.title}: the days each gap was seen${regular ? `, longest regular gap ${regular.label}` : ", no regular gap yet"}` },
          ...c.bars.map((b) => el("div", {
            class: [b.step === c.regular ? "" : "grey", b.step === gaps.floor ? "floor" : ""].filter(Boolean).join(" "),
            style: `height:${b.days ? Math.max(2, Math.min(100, (b.days / top) * 100)).toFixed(1) : 0}%`,
            title: `${b.label}: seen on ${b.days} ${b.days === 1 ? "day" : "days"}`,
          })),
          el("div", { class: "needline", style: `bottom:${Math.min(100, (c.need / top) * 100).toFixed(1)}%` })),
        el("div", { class: "gaplabels" }, ...c.bars.map((b, i) => el("span", {}, named(b, i) ? b.label : ""))));
    };
    const gapSection = gaps ? [
      el("h3", { class: "section" }, "Reporting Gaps"),
      ...gaps.intro.map((text) => el("p", { class: "small", style: "margin:0 0 8px;line-height:1.6" }, text)),
      el("div", { class: "twocol" }, ...gaps.charts.map(gapChart)),
      el("p", { class: "small muted", style: "margin:0 0 8px" },
        `Blue: the longest regular gap. Gray: other gaps. Dashed line: regular from here.${gaps.floor_words ? ` Outlined: ${gaps.floor_words}.` : ""}`),
      el("div", { class: "gapresult" }, ...gaps.lines.map((line) => el("p", { style: "margin:0;line-height:1.6" }, line))),
    ] : [];
    this._pane.replaceChildren(back, head, ...(exclusion ? [exclusion] : []), stats,
      el("h3", { class: "section" }, "Recommendations"), ...recs,
      // Headings in Title Case, book-title style (rule GEN-06).
      el("h3", { class: "section" }, "Outages, Last 14 Days"), outages,
      ...gapSection,
      el("h3", { class: "section" }, `Devices `, el("span", { class: "small" }, `${page.devices.length}, problems first`)),
      // How its devices are judged, where that is its own, as Tado's
      // Connection State sensors (rule STACK-20).
      ...(page.devices_words ? [el("p", { class: "small", style: "margin:0 0 8px;line-height:1.6" }, page.devices_words)] : []),
      devices,
      ...(ridersTable ? [
        el("h3", { class: "section" }, "Also on the Broker ", el("span", { class: "small" },
          `${riders.length}, owned by another integration, and down whenever the broker is`)),
        ridersTable] : []));
  }

  // A network's state: its dot and its words, and since when.
  _networkState(status) {
    const since = status.since ? ` since ${moment(status.since)}` : "";
    return el("span", { class: "netstate" },
      el("span", { class: "dot", style: NETWORK_COLOURS[status.state] ? `background:${NETWORK_COLOURS[status.state]}` : "" }),
      `${status.words}${since}`);
  }

  _outageLine(o, days, from) {
    // Watched for less than the days covered: none is known since then
    // (rule UP-22).
    if (!o) return el("span", { class: "muted" }, from ? `None since ${moment(from)}` : `None in ${days || 30} days`);
    const how = o.open ? "still down" : o.duration === null || o.duration === undefined ? "length not recorded" : span(o.duration);
    // How many went down of those behind it, as the outage table says
    // it; the devices behind it alone while it is open or where the count
    // was not kept (rule DASH-17).
    const counted = typeof o.worst === "number" && !o.open;
    const devices = !o.devices ? ""
      : counted ? `, ${o.worst} of ${o.devices} ${o.devices === 1 ? "device" : "devices"} down`
      : `, ${o.devices} ${o.devices === 1 ? "device" : "devices"}`;
    // An outage the person expects is marked so (rule DASH-18).
    return `${moment(o.went_down)}, ${how}${devices}${o.expected ? " (expected)" : ""}`;
  }

  _problemWords(counts) {
    return NETWORK_GROUPS.filter(([key]) => counts && counts[key])
      .map(([key]) => `${counts[key]} ${NETWORK_GROUP_BRACKET[key]}`).join(", ");
  }

  // The Networks tab (rule DASH-17): each network the house has, its
  // state, its devices, those with a problem and its last outage. Simple
  // leaves out the last outage.
  // The Networks tab's radio chart, Advanced only (rule DASH-19): the
  // 2.4 GHz band at the server's last scan, each Wi-Fi network as wide
  // as the air it fills and as tall as its signal, its channel marked
  // under its middle, and each Zigbee and Thread channel as a bar. Red where the house's own Wi-Fi, or a neighbour's
  // heard at 50% or more, covers a Zigbee or Thread channel.
  _airChart(air) {
    if (!air) return null;
    const wifi = (air.wifi || []).filter((r) => r.band === "2.4 GHz");
    const bars = [...(air.zigbee || []).map((z) => ({ ...z, label: z.name, colour: "var(--success-color, #43a047)" })),
      ...(air.thread || []).map((t) => ({ ...t, label: "Thread", colour: "var(--info-color, #039be5)" }))];
    if (!wifi.length && !bars.length) return null;
    // Drawn at its own size: wider than this, the lettering would grow
    // with the page and the band would read thin. On a phone it is drawn
    // as narrow as the page, so the lettering keeps its size there too.
    // The left margin holds the word "Zigbee" over the channel row whole.
    const W = this.clientWidth ? Math.max(260, Math.min(900, this.clientWidth - 122)) : 900;
    const narrow = W < 600;
    const H = 300, L = narrow ? 46 : 56, R = narrow ? 8 : 16, T = 58, B = 46;
    const lo = 2397, hi = 2486;
    const x = (mhz) => L + ((mhz - lo) / (hi - lo)) * (W - L - R);
    const y = (pct) => T + (1 - pct / 100) * (H - T - B);
    const own = "var(--primary-color, #03a9f4)";
    const other = "var(--secondary-text-color, #727272)";
    const bad = "var(--error-color, #db4437)";
    const zigbeeColour = "var(--success-color, #43a047)";
    const parts = [];
    for (const pct of [0, 50, 100]) {
      parts.push(svg("line", { x1: L, x2: W - R, y1: y(pct), y2: y(pct), stroke: "var(--divider-color, #ccc)",
        "stroke-width": 1, "stroke-dasharray": pct === 50 ? "4 3" : null }));
      parts.push(svg("text", { class: "axis", x: L - 6, y: y(pct) + 4, "text-anchor": "end" }, `${pct}%`));
    }
    // Every Zigbee and Thread channel along the top, the ones in use
    // named and in colour, so a free channel can be read off the chart.
    const used = new Map(bars.map((b) => [b.channel, b]));
    // The numbers there is room for: those that matter most first, then
    // the odd ones. On a wide page that is all of them.
    const withRoom = (first, last, at, worth) => {
      const kept = [];
      const wide = (c) => String(c).length * 7;
      const all = Array.from({ length: last - first + 1 }, (_, i) => first + i);
      for (const c of all.sort((a, b) => worth(b) - worth(a) || (b % 2) - (a % 2) || a - b)) {
        if (kept.every((k) => Math.abs(at(k) - at(c)) >= (wide(k) + wide(c)) / 2 + 3)) kept.push(c);
      }
      return new Set(kept);
    };
    const zigbeeNumbers = withRoom(11, 26, (c) => x(2405 + 5 * (c - 11)), (c) => (used.has(c) ? 1 : 0));
    parts.push(svg("text", { class: "axis", x: L - 6, y: T - 10, "text-anchor": "end" }, "Zigbee"));
    for (let c = 11; c <= 26; c += 1) {
      const mhz = 2405 + 5 * (c - 11);
      const bar = used.get(c);
      if (zigbeeNumbers.has(c)) {
        parts.push(svg("text", { class: "axis", x: x(mhz), y: T - 10, "text-anchor": "middle",
          style: bar ? `fill:${bar.colour};font-weight:600` : null }, String(c)));
      }
      parts.push(svg("line", { x1: x(mhz), x2: x(mhz), y1: T - 4, y2: T, stroke: "var(--divider-color, #ccc)", "stroke-width": 1 }));
    }
    // Every Wi-Fi channel along the bottom, with a mark under the middle
    // of each network heard: a network has one channel, and the width of
    // its shape is not a range of channels its devices can use.
    const colourOf = (r) => (r.bad ? bad : r.own ? own : other);
    const rank = (r) => (r.bad ? 2 : r.own ? 1 : 0);
    const heard = new Map();
    for (const r of wifi) {
      const at = heard.get(r.mhz);
      if (!at || rank(r) > rank(at)) heard.set(r.mhz, r);
    }
    const wifiNumbers = withRoom(1, 13, (c) => x(2407 + 5 * c), (c) => (heard.has(2407 + 5 * c) ? 1 + rank(heard.get(2407 + 5 * c)) : 0));
    for (let c = 1; c <= 13; c += 1) {
      const mhz = 2407 + 5 * c;
      const net = heard.get(mhz);
      if (wifiNumbers.has(c)) {
        parts.push(svg("text", { class: "axis wifinum", x: x(mhz), y: H - B + 16, "text-anchor": "middle",
          style: net ? `fill:${colourOf(net)};font-weight:600` : null }, String(c)));
      }
      if (net) {
        parts.push(svg("line", { class: "wifimark", x1: x(mhz), x2: x(mhz), y1: y(0), y2: y(0) + 5,
          stroke: colourOf(net), "stroke-width": 2 }));
      }
    }
    parts.push(svg("text", { class: "axis", x: (L + W - R) / 2, y: H - B + 34, "text-anchor": "middle" }, "Wi-Fi channel"));
    // One shape a network, weakest first so a strong one is drawn over a
    // weak one; one name a channel and owner, over its highest shape.
    // A router's main, guest, IoT and hidden networks on one radio come
    // in a point or two apart: one shape, at the strongest, so their
    // fills do not pile up and its tooltip names them all.
    const groups = new Map();
    const shapes = [];
    for (const r of [...wifi].sort((a, b) => (b.signal || 0) - (a.signal || 0))) {
      const shape = shapes.find((s) => s.mhz === r.mhz && s.own === r.own && s.bad === r.bad
        && (s.signal || 0) - (r.signal || 0) <= 4);
      if (shape) shape.names.push(r.ssid || "(hidden network)");
      else shapes.push({ ...r, names: [r.ssid || "(hidden network)"] });
    }
    // Level across the width, since Wi-Fi fills its channel evenly, and
    // rounded at the sides, down to nothing 12 MHz from the middle.
    const FLAT = 7, FOOT = 12, THIRD = (FOOT - FLAT) / 3;
    for (const r of [...shapes].sort((a, b) => (a.signal || 0) - (b.signal || 0))) {
      const top = y(r.signal || 0), base = y(0);
      const at = (off) => x(r.mhz + off);
      const colour = colourOf(r);
      const name = r.names.join(", ");
      parts.push(svg("path", {
        d: `M${at(-FOOT)},${base} C${at(-FOOT + THIRD)},${base} ${at(-FLAT - THIRD)},${top} ${at(-FLAT)},${top}`
          + ` L${at(FLAT)},${top} C${at(FLAT + THIRD)},${top} ${at(FOOT - THIRD)},${base} ${at(FOOT)},${base} Z`,
        fill: colour, "fill-opacity": r.own ? 0.14 : 0.06, stroke: colour, "stroke-width": r.bad ? 1.5 : 1,
        "stroke-linejoin": "round",
      }, svg("title", {}, `${name}, ${r.own ? "yours" : "a neighbor's"}, channel ${r.channel}, ${r.signal ?? "?"}%`)));
      const key = `${r.mhz}|${r.own ? 1 : 0}`;
      const group = groups.get(key) || { mhz: r.mhz, own: r.own, bad: false, top: Infinity, names: [] };
      group.top = Math.min(group.top, top);
      group.bad = group.bad || r.bad;
      group.names.push(...r.names.map((n) => (n === "(hidden network)" ? "" : n)));
      groups.set(key, group);
    }
    const placed = [];
    const most = narrow ? 14 : 20;
    const short = (s) => (s.length > most ? `${s.slice(0, most - 1)}…` : s);
    for (const g of [...groups.values()].sort((a, b) => a.top - b.top)) {
      // The shortest name leads, which for a router's main, guest and
      // IoT networks is the main one; the rest are counted once each.
      const named = [...new Set(g.names.filter(Boolean))].sort((a, b) => a.length - b.length || a.localeCompare(b));
      const rest = named.length - 1 + (g.names.some((n) => !n) ? 1 : 0);
      const words = named.length ? `${short(named[0])}${rest > 0 ? ` +${rest}` : ""}` : "(hidden)";
      const width = words.length * 6.4;
      const cx = Math.min(Math.max(x(g.mhz), L + width / 2), W - R - width / 2);
      // Too near the top for the line above it: inside the shape instead.
      let ty = g.top - 6 < T + 12 ? g.top + 16 : g.top - 6;
      // A label that would sit on another moves down a line.
      while (placed.some((p) => Math.abs(p.y - ty) < 13 && Math.abs(p.x - cx) < (p.w + width) / 2 + 4)) ty += 14;
      // No room left above the floor: its shape and the Wi-Fi page name it.
      if (ty > y(0) - 3) continue;
      placed.push({ x: cx, y: ty, w: width });
      parts.push(svg("text", { class: "netname", x: cx, y: ty, "text-anchor": "middle",
        style: `fill:${g.bad ? bad : g.own ? own : other}` }, words));
    }
    for (const b of bars) {
      parts.push(svg("rect", { x: x(b.mhz) - 1.5, y: y(100), width: 3, height: y(0) - y(100), fill: b.colour },
        svg("title", {}, `${b.label}, channel ${b.channel}`)));
    }
    // The names of the Zigbee and Thread networks, beside the row of
    // channels, each in its own bar's colour.
    parts.push(svg("text", { class: "axis", x: L, y: 14 }, ...bars.flatMap((b, i) => [
      i ? svg("tspan", { style: "fill:var(--secondary-text-color, #727272)" }, " · ") : null,
      svg("tspan", { style: `fill:${b.colour}` }, `${b.label} on ${b.channel}`),
    ])));
    const chart = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", class: "airchart",
      "aria-label": "The 2.4 GHz band as the server hears it: each Wi-Fi network, and each Zigbee and Thread channel" }, ...parts);
    const swatch = (colour, text, fill) => el("span", {},
      el("span", { class: "swatch", style: `width:12px;height:10px;border:1px solid ${colour};background:${fill ? colour : "none"}` }), text);
    // A key only for what the chart draws: no Wi-Fi colours on a server
    // that hears no Wi-Fi, and no Zigbee colour without a Zigbee channel.
    const legend = el("div", { class: "legend" },
      ...(wifi.length ? [swatch(own, "Your Wi-Fi"), swatch(other, "A neighbor's Wi-Fi")] : []),
      ...(wifi.some((r) => r.bad) ? [swatch(bad, "Covers a Zigbee or Thread channel")] : []),
      ...((air.zigbee || []).length ? [swatch(zigbeeColour, "Zigbee", true)] : []),
      ...((air.thread || []).length ? [swatch("var(--info-color, #039be5)", "Thread", true)] : []));
    const when = air.scanned_at ? new Date(air.scanned_at) : null;
    const note = air.scan === "ok" && when && Number.isFinite(when.getTime())
      ? `Last scan ${clockParts(when).weekday} ${fmtTime(when)}`
      : "";
    const why = {
      no_adapter: "This server has no Wi-Fi adapter, so only the Zigbee and Thread channels are shown.",
      adapter_off: "Your server's Wi-Fi adapter is not connected to a network, so only Zigbee and Thread channels can be shown.",
      no_supervisor: "Device Sentinel hears Wi-Fi only on Home Assistant OS or Supervised when enabled, so only the Zigbee and Thread channels are shown.",
      not_yet: "The first Wi-Fi scan has not run yet. It runs about a minute after Home Assistant starts.",
    }[air.scan];
    return el("div", { class: "chart airbox", "data-chart": "air" },
      el("div", { class: "statusline" }, el("strong", {}, "What the Server Hears"), el("span", { class: "small" }, note)),
      chart, legend,
      el("p", { class: "muted", style: "margin:0;line-height:1.5" },
        "Zigbee, Thread and 2.4 GHz Wi-Fi share one band. A Wi-Fi network over a Zigbee or Thread channel can drown it out."
        + (wifi.length ? " This is what the server hears. A coordinator in another room can hear something else." : "")),
      wifi.length ? el("p", { class: "muted", style: "margin:0;line-height:1.5" },
        "The height is how strongly your server hears the network. The width is the air it fills, not the channels "
        + "your devices can use. The chart can't show how busy a network is.") : null,
      why ? el("p", { class: "muted", style: "margin:0" }, why) : null);
  }

  // The steps that let Device Sentinel hear Wi-Fi, with their pictures
  // (rule DASH-17).
  _wifiSteps() {
    const pic = (file, alt) => el("img", { src: `${NETWORK_IMAGES}${encodeURIComponent(file)}`, alt,
      loading: "lazy", style: "display:block;max-width:100%;width:560px;margin:8px 0;border-radius:8px" });
    return el("ol", { style: "margin:0;padding-left:20px;line-height:1.5" },
      el("li", {}, "In Home Assistant, open Settings, System, Network, and choose your Wi-Fi interface, often named wlo1 or wlan0.",
        pic("HA Network - Step 1 Choose the Wi-Fi Interface.png", "The Wi-Fi interface tab, wlo1, marked")),
      el("li", {}, "Open the Wi-Fi section.", pic("HA Network - Step 2 Open Wi-Fi.png", "The Wi-Fi row, marked")),
      el("li", {}, "Press Search networks, choose the network to connect to and enter its password. We recommend the "
        + "network your IoT devices use, because a scan can miss a network the adapter isn't connected to. If you have "
        + "only one Wi-Fi network, choose that one.",
        pic("HA Network - Step 3 Search Networks.png", "Search networks, marked, with the networks it found")),
      el("li", {}, "Choose Automatic for its address, and press Save. Nothing uses this address, so it doesn't matter "
        + "if your router changes it. Leave your wired network as it is."),
      el("li", {}, "Then choose the same network in Device Sentinel's settings, under Wi-Fi. When both are the same, "
        + "Device Sentinel knows your network is up because it is connected to it.",
        pic("HA Network - Step 5 Choose the Network in Device Sentinel.png",
          "The network chosen under Your IoT Wi-Fi Networks, and Submit, marked")));
  }

  // What a server with no Wi-Fi adapter needs (rule DASH-17).
  _adapterAdvice() {
    return [
      el("p", { style: "margin:0;line-height:1.5" },
        "Your server has no Wi-Fi adapter. An inexpensive USB Wi-Fi adapter will allow Device Sentinel to monitor "
        + "your Wi-Fi network and tell you when it goes down. Home Assistant OS works with adapters built on the MediaTek "
        + "MT7601U, MT7612U, MT7663U or MT7921U, and Realtek RTL8188, RTL8192, RTL8812AU, RTL8821AU, RTL8821CU, "
        + "RTL8822BU or RTL8822CU chip sets. Plug it in on an extension cable, "
        + "away from a Zigbee USB stick, since both use 2.4 GHz. If Home Assistant runs in a virtual machine, pass the "
        + "adapter through to it. Then set it up as below."),
      el("img", { src: `${NETWORK_IMAGES}${encodeURIComponent("usb_wifi_adapter.png")}`,
        alt: "A USB Wi-Fi adapter with an external antenna", loading: "lazy",
        style: "display:block;max-width:100%;width:560px;margin:8px 0;border-radius:8px" }),
      this._wifiSteps()];
  }

  // Why the Networks tab is empty, from what the server's Wi-Fi scan found,
  // and how to let Device Sentinel hear Wi-Fi (rule DASH-17).
  _emptyNetworks(air) {
    const p = (text) => el("p", { style: "margin:0;line-height:1.5" }, text);
    const out = [p("No Wi-Fi or other networks found. Device Sentinel lists a Zigbee, Z-Wave, Matter or Thread network once its "
      + "integration is found, and your Wi-Fi once your server reports it.")];
    if (air.scan === "no_supervisor") {
      out.push(p("Your Home Assistant server runs without the Supervisor, as a Container or Core install does, so Device "
        + "Sentinel cannot use a Wi-Fi adapter. Install your router's integration. A router integration that tracks its "
        + "clients, such as UniFi, TP-Link Omada, TP-Link Router or FRITZ!Box, will allow Device Sentinel to report your "
        + "Wi-Fi network's status."));
    } else if (air.scan === "no_adapter") {
      out.push(...this._adapterAdvice());
    } else if (air.scan === "adapter_off") {
      out.push(p("Your server's Wi-Fi adapter is not connected to a network. We recommend connecting it to your IoT "
        + "network for better Wi-Fi monitoring. Here is how:"), this._wifiSteps());
    } else if (air.scan === "ok") {
      // Connected or not: it names networks, so it can be used (rule UP-12).
      out.push(p("Your server's Wi-Fi adapter is able to detect Wi-Fi networks. Choose your IoT network in Device "
        + "Sentinel's settings so that Device Sentinel knows which network your devices connect to."));
    }
    return out;
  }

  // The Wi-Fi adapter card at the top of the Networks tab (rule DASH-23):
  // a question while the server has a Wi-Fi adapter Device Sentinel isn't
  // using, or none. Yes opens where to fix it; No folds it to one line,
  // which Show opens again.
  _adapterCardData() {
    const card = this._snapshot && this._snapshot.networks && this._snapshot.networks.adapter_card;
    return card && ADAPTER_CARD[card.case] ? card : null;
  }

  _adapterCardAsking() {
    const card = this._adapterCardData();
    return Boolean(card && !card.declined);
  }

  _adapterCard() {
    const card = this._adapterCardData();
    if (!card) return null;
    const words = ADAPTER_CARD[card.case];
    const adapter = card.adapter ? ` (${card.adapter})` : "";
    if (card.declined && !this._adapterCardShown) {
      return el("div", { class: "askline", "data-card": "wifi-adapter", "data-folded": "", "data-case": card.case },
        el("span", { class: "muted" }, words.folded),
        el("button", { class: "linkbtn", type: "button", onclick: () => {
          this._adapterCardShown = true;
          this._paintNetworks();
        } }, "Show"));
    }
    const yes = () => {
      if (card.case === "no_adapter") {
        window.open(card.wiki, "_blank", "noopener");
      } else if (card.case === "no_network") {
        // Settings opens with Wi-Fi in sight.
        this._settingsOpen.add("wifi");
        this._navigate(`${this._base}/settings`);
      } else {
        this._navigate("/config/network");
      }
    };
    const no = async () => {
      try {
        const said = await this._call({ type: "device_sentinel/wifi_adapter_no" });
        card.declined = true;
        // Another question can be next: a No to connecting still leaves
        // the network to choose.
        if (said && said.card) this._snapshot.networks.adapter_card = said.card;
        this._adapterCardShown = false;
        this._adapterCardError = null;
      } catch (err) {
        this._adapterCardError = (err && err.message) || "That did not save.";
      }
      this._paintTabs();
      this._paintNetworks();
    };
    return el("article", { class: "rec ask", "data-card": "wifi-adapter", "data-case": card.case },
      SETUP_STEPS[card.step] ? el("div", { class: "muted small", "data-step": String(card.step) }, SETUP_STEPS[card.step]) : null,
      el("h3", {}, words.title),
      el("p", {}, words.body(adapter, card)),
      el("div", { class: "actrow" },
        el("button", { class: "chip yes", type: "button", "data-answer": "yes", onclick: yes }, words.yes),
        words.steps ? el("button", { class: "chip", type: "button", "data-answer": "how",
          "aria-expanded": String(Boolean(this._adapterStepsShown)), onclick: () => {
            this._adapterStepsShown = !this._adapterStepsShown;
            this._paintNetworks();
          } }, this._adapterStepsShown ? "Hide the steps" : "Show me how") : null,
        card.declined ? null
          : el("button", { class: "chip", type: "button", "data-answer": "no", onclick: no }, "No")),
      words.steps && this._adapterStepsShown ? el("div", { class: "adaptersteps" }, this._wifiSteps()) : null,
      this._adapterCardError ? el("div", { class: "actnote refused" }, this._adapterCardError) : null);
  }

  _paintNetworks() {
    const rows = (this._snapshot.networks && this._snapshot.networks.rows) || [];
    const simple = this._isSimple();
    const intro = el("p", { style: "margin:0;line-height:1.5" },
      "The networks your devices report through, and how each is doing. Press a network to see "
      + (simple ? "its devices and anything to turn on." : "its outages, its devices and its settings."));
    if (this._snapshot.networks && this._snapshot.networks.failed) {
      this._pane.replaceChildren(intro, el("p", { class: "error", style: "margin:0" },
        "Device Sentinel could not load the networks. Press Refresh to try again."));
      return;
    }
    const adapterCard = this._adapterCard();
    if (!rows.length) {
      this._pane.replaceChildren(...(adapterCard ? [adapterCard] : []), intro,
        ...this._emptyNetworks((this._snapshot.networks || {}).air || {}));
      return;
    }
    const heads = ["NETWORK", "STATUS", "DEVICES", "WITH A PROBLEM", ...(simple ? [] : ["LAST OUTAGE"])];
    const thread = this._snapshot.networks.thread;
    // A Wi-Fi row whose devices only a router integration can tell, before
    // it has answered: not "0 watched" (rule DASH-17).
    const waits = (row) => (row.waiting_for || []).join(" and ");
    const table = el("table", { "data-shares": "networks" },
      el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((row) => {
        const words = this._problemWords(row.counts);
        return el("tr", {},
          el("td", {}, this._link(row.name, this._networkPath(row.key)),
            // Matter's Thread network, which its page shows (rule STACK-18).
            row.key === "matter" && thread && this._threadCounts(thread)
              ? el("div", { class: "muted small" }, this._link(`Thread: ${this._threadCounts(thread)}`, this._networkPath(row.key)))
              : null),
          el("td", {}, this._networkState(row.status),
            // Many of its devices slow together yesterday (rule SIG-25).
            row.slow_response
              ? el("div", { class: "small", style: "color:var(--error-color, #db4437)" },
                `${row.slow_response.slow} of ${row.slow_response.measured} slow to respond yesterday`)
              : null),
          // The internet's row counts no devices: which ones need it, no
          // integration says (rule UP-22).
          el("td", {}, row.key === "internet" ? "" : waits(row) ? el("span", { class: "muted" }, `Waiting for ${waits(row)}`)
            : `${row.watched} ${row.key === "mqtt" ? "through it" : "watched"}`),
          el("td", {}, row.key === "internet" ? "" : waits(row) ? el("span", { class: "muted" }, "Not known yet") : row.with_problem
            ? [el("button", { class: "linkbtn", type: "button", onclick: () => this._devicesOnNetwork(row.key, "", true) },
                String(row.with_problem)), words ? el("span", { class: "muted" }, ` (${words})`) : null]
            : el("span", { class: "muted" }, "None")),
          simple ? null : el("td", {}, this._outageLine(row.last_outage, row.window_days, row.watched_from)));
      })));
    const foot = el("p", { class: "muted", style: "margin:0;line-height:1.5" },
      "A network appears only where your house has it. Devices that reach Home Assistant through the MQTT broker, "
      + "such as Tasmota, are counted under the broker as well.");
    // The radio chart first, in Simple too: it is about every network
    // at once (rule DASH-19).
    const air = this._airChart(this._snapshot.networks.air);
    // A table's help sits above it, on every tab (rule DASH-04). The Wi-Fi
    // adapter card comes first of all (rule DASH-23).
    this._pane.replaceChildren(...(adapterCard ? [adapterCard] : []), ...(air ? [air] : []), intro, foot,
      el("div", { class: "scroll" }, table));
  }

  // A network's page (rule DASH-17). Simple shows its state, its devices
  // and anything to turn on; Advanced adds its hardware, its outages,
  // signal health, pairing and, for Wi-Fi, its access points and
  // shared addresses.
  // The sidebar panel of the app that runs a network, as [words, path],
  // or null when no such panel is installed. Matched on the app's name
  // in its panel address or settings, which differ between versions.
  _networkApp(key) {
    const want = NETWORK_APPS[key];
    const panels = this._hass && this._hass.panels ? Object.values(this._hass.panels) : [];
    if (!want) return null;
    for (const panel of panels) {
      if (!panel || typeof panel.url_path !== "string") continue;
      const cfg = panel.config && typeof panel.config === "object" ? panel.config : {};
      const names = [panel.url_path, cfg.addon, cfg.ingress].filter((s) => typeof s === "string").map((s) => s.toLowerCase());
      if (names.some((s) => want[1].some((w) => s.includes(w)))) return [want[0], `/${panel.url_path}`];
    }
    return null;
  }

  // The Internet page's own part (rule UP-22): what tells Device Sentinel
  // that the internet is down, and what became unavailable in the last
  // outage.
  _internetSections(net) {
    const heads = (...names) => el("thead", {}, el("tr", {}, ...names.map((h) => el("th", {}, h))));
    const rows = net.sources || [];
    const deciding = rows.filter((r) => r.decides);
    const others = rows.filter((r) => r.entity_id && !r.chosen);
    const settings = (words) => el("button", { class: "linkbtn", type: "button", onclick: () => {
      this._settingsOpen.add("internet");
      this._navigate(`${this._base}/settings`);
    } }, words);
    const says = deciding.length && deciding[0].entity_id
      ? `${listWords(deciding.map((r) => r.name))} ${deciding.length === 1 ? "decides" : net.any ? "decide, and any one of them is enough" : "decide together"}. `
      : deciding.length ? `${net.chosen ? "None of the sensors you chose has a reading, so Home Assistant OS decides."
        : "Home Assistant OS decides, because you have not chosen a sensor."} It can take several minutes to notice. `
        : net.chosen ? "None of the sensors you chose has a reading. " : "Nothing tells Device Sentinel whether your internet is up. ";
    const parts = [el("h3", { class: "section" }, "How Device Sentinel Knows"),
      el("p", { style: "margin:0;line-height:1.5" }, says,
        !net.chosen && others.length
          ? [`${others.length === 1 ? "Your house has a sensor that" : "Your house has sensors that"} may know sooner. `, settings("Choose one in Settings")]
          : settings("Change it in Settings"))];
    if (rows.length) {
      parts.push(el("div", { class: "scroll" }, el("table", { "data-shares": "internet" }, heads("SOURCE", "SAYS", "SINCE", "DECIDES"),
        el("tbody", {}, ...rows.map((r) => el("tr", {}, el("td", {}, r.name),
          el("td", {}, r.says === "up" ? "Up" : r.says === "down" ? el("span", { style: "color:var(--error-color, #db4437)" },
              r.been_up === false ? "Down since Device Sentinel first asked, so it is not used" : "Down")
            : el("span", { class: "muted" }, "No reading")),
          el("td", {}, r.since && r.says ? moment(r.since) : ""), el("td", {}, r.decides ? "Yes" : "")))))));
    }
    const last = net.last;
    if (last && last.start) {
      parts.push(el("h3", { class: "section" }, "What Became Unavailable in the Last Outage"),
        (last.integrations || []).length
          ? el("p", { class: "muted small", style: "margin:0;line-height:1.5" },
            `Integrations with entities that became unavailable from 15 minutes before the outage of ${moment(last.start)} to its end. `
            + "The internet may not be the cause of each one.")
          : el("p", { class: "muted", style: "margin:0" }, `Nothing did in the outage of ${moment(last.start)}.`));
      if ((last.integrations || []).length) {
        parts.push(el("div", { class: "scroll" }, el("table", { "data-shares": "internet-went" },
          heads("INTEGRATION", "WENT", "BACK", "ENTITIES", "REACHED THROUGH"),
          el("tbody", {}, ...last.integrations.map((r) => el("tr", {}, el("td", {}, r.name), el("td", {}, moment(r.went)),
            el("td", {}, r.back ? moment(r.back) : "Not yet"),
            el("td", {}, r.of ? `${r.entities} of ${r.of}` : String(r.entities || "")),
            el("td", {}, r.cloud ? "The cloud" : "Your home network")))))));
      }
    }
    return parts;
  }

  // A network's own recommendation: an outage pattern with its question,
  // an expected outage that ran long, or Z-Wave radio noise (rule
  // DASH-18). On the Recommendations tab it names its network.
  _networkCard(net, card, named = false) {
    const when = (iso) => {
      const at = new Date(iso);
      return Number.isFinite(at.getTime()) ? fmtTime(at) : "";
    };
    const actions = [];
    // Only a pattern whose outages have a recorded length can be
    // expected: without one, no outage could be held to it.
    if (card.kind === "pattern" && card.usual_words) {
      actions.push(el("button", { class: "chip", type: "button", onclick: async (ev) => {
        // Held now: once the click is handled, a shadow root's event
        // no longer names its target.
        const btn = ev.target;
        btn.disabled = true;
        try {
          await this._call({ type: "device_sentinel/network_expected", key: net.key, minute: card.minute, on: true });
        } catch (err) {
          btn.disabled = false;
          btn.after(el("span", { class: "actnote refused" }, err.message || "That did not save."));
          return;
        }
        await this._refresh();
      } }, "Yes, it is expected"));
    }
    const book = card.logbook;
    if (book && book.start && book.end) {
      // Worded in the house's own time, as the sentence is.
      actions.push(this._link(`Open the logbook, ${book.words || `${book.day}, ${when(book.start)} to ${when(book.end)}`}`,
        `/logbook?start_date=${encodeURIComponent(book.start)}&end_date=${encodeURIComponent(book.end)}`));
    }
    const app = this._networkApp(net.key);
    if (app) actions.push(this._link(app[0], app[1]));
    else if (named) actions.push(this._link(`Open ${net.name}'s page`, this._networkPath(net.key)));
    // The Acknowledged tick, as on every recommendation (rule REC-07):
    // a ticked card stays, faded, and leaves the count. On the network's
    // own page the page is read again.
    if (card.ack_key) {
      actions.push(this._ackBox(Boolean(card.acknowledged), { line: card.ack_key }, named ? null : () => this._refresh()));
    }
    return el("article", { class: card.acknowledged ? "rec acked" : "rec",
      "data-kind": `network-${net.key}-${card.kind}-${card.minute ?? card.channel ?? ""}` },
      named ? el("h3", {}, net.name) : null,
      el("p", {}, el("strong", {}, card.sentence)),
      card.question ? el("p", {}, card.question) : null,
      actions.length ? el("div", { class: "actrow" }, ...actions.flatMap((a, i) => (i ? [" ", a] : [a]))) : null);
  }

  // The outages a person expects, on the Integrations tab with the
  // mutes, each to be taken back (rule DASH-18).
  _expectedOutages() {
    const rows = (this._snapshot && this._snapshot.integrations && this._snapshot.integrations.expected) || [];
    if (!rows.length) return [];
    return [el("h3", { class: "section" }, "Expected Outages"),
      el("p", { class: "muted small", style: "margin:0;line-height:1.5" },
        "On the Networks tab and each network's page, outages at these times are marked expected and never recommended on, and the Daily Brief says so (for a hub, on its page only). One that runs well past its usual length, or one at another time, is still told."),
      el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {}, ...["NETWORK", "AROUND", "USUALLY LASTS", ""].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map((row) => el("tr", {},
          el("td", {}, this._link(row.name, this._networkPath(row.network))),
          el("td", {}, row.time),
          el("td", {}, row.usual || "not recorded"),
          el("td", {}, el("button", { class: "chip", type: "button", onclick: async (ev) => {
            // Held now: once the click is handled, a shadow root's event
            // no longer names its target.
            const btn = ev.target;
            btn.disabled = true;
            try {
              await this._call({ type: "device_sentinel/network_expected", key: row.network, minute: row.minute, on: false });
            } catch (err) {
              btn.disabled = false;
              btn.after(el("span", { class: "actnote refused" }, err.message || "That did not save."));
              return;
            }
            await this._refresh();
          } }, "Stop expecting this")))))))];
  }

  _paintNetworkPage() {
    const page = this._page;
    const back = el("p", { style: "margin:0" }, this._backLink());
    if (!page) {
      this._pane.replaceChildren(back, el("p", { class: "muted" }, "Loading."));
      return;
    }
    if (page.error) {
      this._pane.replaceChildren(back, el("p", {}, page.error));
      return;
    }
    const simple = this._isSimple();
    const domain = page.key.startsWith("z2m:") ? "mqtt" : NETWORK_INTEGRATION[page.key];
    const hub = page.key.startsWith("hub:") ? page.key.slice(4) : null;
    const open = domain ? this._link("Open in Home Assistant", `/config/integrations/integration/${encodeURIComponent(domain)}`)
      : hub ? this._link("Open the hub", this._devicePath(hub)) : null;
    const own = NETWORK_PAGES[page.key] ? this._link(...NETWORK_PAGES[page.key]) : null;
    const app = this._networkApp(page.key);
    const links = [own, app ? this._link(app[0], app[1]) : null, open].filter(Boolean);
    const head = el("div", { class: "pagehead" },
      el("div", {}, el("h2", {}, page.name), el("div", {}, this._networkState(page.status))),
      links.length ? el("div", { class: "links" }, ...links.flatMap((a, i) => (i ? [" \u00b7 ", a] : [a]))) : null);
    const sections = [back, head];

    // Its own recommendations: outage patterns, an expected outage that
    // ran long, radio noise. One sentence each, also on the
    // Recommendations tab (rule DASH-18).
    const recCards = [...(page.cards || []), ...((page.noise && page.noise.cards) || [])];
    if (recCards.length) {
      sections.push(el("h3", { class: "section" }, "Recommendations for This Network"),
        ...recCards.map((card) => this._networkCard(page, card)));
    }
    // Its devices: a count per problem group, each opening the Devices
    // tab on those devices.
    const tiles = NETWORK_GROUPS.filter(([key], i) => i < 4 || (page.counts && page.counts[key]))
      .map(([key, words]) => {
        const n = (page.counts && page.counts[key]) || 0;
        return el("button", { class: `tile${n ? " some" : ""}`, type: "button",
          "aria-label": `${words}: ${n}. Show them on the Devices tab.`,
          onclick: () => this._devicesOnNetwork(page.key, key) }, el("span", {}, words), el("strong", {}, String(n)));
      });
    if (page.internet) sections.push(...this._internetSections(page.internet));
    else sections.push(el("h3", { class: "section" }, "Its Devices"));
    if (page.internet) {
      // It has no devices to count (rule UP-22).
    } else if (page.watched) {
      sections.push(el("p", { style: "margin:0;line-height:1.5" },
        `${page.watched} ${page.key === "mqtt" ? "reach Home Assistant through it" : "watched"}`
        + `${page.with_problem ? `, ${page.with_problem} with a problem` : ""}. Press a number to see those devices. `,
        el("button", { class: "linkbtn", type: "button", onclick: () => this._devicesOnNetwork(page.key, "") },
          page.watched === 1 ? "See it" : `See all ${page.watched}`)),
      el("div", { class: "tiles" }, ...tiles));
    } else if ((page.waiting_for || []).length) {
      const names = page.waiting_for.join(" and ");
      sections.push(el("p", { class: "muted", style: "margin:0;line-height:1.5" },
        `Device Sentinel is waiting for ${names} to say which devices are on your Wi-Fi. After a restart, this can take several minutes.`));
    } else {
      // Nothing to press: no watched device reports through it.
      sections.push(el("p", { class: "muted", style: "margin:0" }, "No watched device reports through it."));
    }

    // Every device on it, by name, folded away until asked for (rule
    // DASH-17); Previous and Next on a device opened here walk this list.
    const devs = page.devices || [];
    if (devs.length) {
      const roles = devs.some((d) => d.role);
      const cols = [["DEVICE", (d) => this._nameLink(d.name, d.device_id)],
        ["MODEL", (d) => d.model || ""],
        ...(simple ? [] : [["MAKER", (d) => d.maker || ""]]),
        ...(roles && !simple ? [["IN THE MESH", (d) => d.role || ""]] : []),
        ...(simple ? [] : [["POWER", (d) => d.power || ""], ["FIRMWARE", (d) => d.firmware || ""]]),
        ["PROBLEM", (d) => (d.problem ? (NETWORK_GROUPS.find(([key]) => key === d.problem) || [null, d.problem])[1] : "")]];
      sections.push(el("details", { class: "devlist" },
        el("summary", {}, `Its ${devs.length} ${devs.length === 1 ? "device" : "devices"}`),
        el("div", { class: "scroll" }, el("table", {},
          el("thead", {}, el("tr", {}, ...cols.map(([h]) => el("th", {}, h)))),
          el("tbody", {}, ...devs.map((d) => el("tr", {}, ...cols.map(([, cell]) => el("td", {}, cell(d))))))))));
    }
    // What the network says about itself, with Measure Network Health on (rules
    // STACK-28, STACK-30): first on the page once it can tell a bad hour's
    // share, and otherwise under the commands.
    const health = page.health ? this._networkHealth(page.health, page.response, () => this._paintNetworkPage()) : [];
    if (page.health && (page.health.log_level || page.health.spells || (page.health.events && page.health.events.squares))) sections.push(...health.splice(0));
    // The commands its devices missed or were slow to carry out, and the
    // devices that had the most of them (rule SIG-31).
    if (page.response) {
      sections.push(this._responseCard(page.response, { network: page.key, updates: page.response.updates || [], paint: () => this._paintNetworkPage() }),
        ...this._worstOffenders(page.response));
    } else if ((page.changes || []).length) {
      // No command was timed, so there is no chart to draw them on.
      sections.push(el("h3", { class: "section" }, `What Changed Around This Network (${page.changes.length})`), this._eventTable(page.changes));
    }
    // Each device's way to the coordinator (rule STACK-27).
    sections.push(...health);
    if (page.zha) sections.push(...this._zhaHappened(page.zha, () => this._paintNetworkPage()));
    if (page.wifi_health) sections.push(...this._wifiHealth(page.wifi_health, () => this._paintNetworkPage()));
    if (page.signal_days) sections.push(...this._signalByDay(page.signal_days, page.key === "wifi"));
    if (page.zwave) sections.push(...this._zwaveHappened(page.zwave, () => this._paintNetworkPage()));
    if (page.routes) sections.push(...this._networkRoutes(page.key, page.name, page.routes));
    if (!simple && page.makeup) {
      const m = page.makeup;
      const list = (rows, other = 0) => rows.map((r) => `${r.devices} ${r.name}`).join(", ") + (other ? `, and ${other} more` : "");
      const kv = el("div", { class: "kv" });
      // "65 end devices, 11 routers", "52 battery, 24 mains".
      const roles = (m.roles || []).map((r) => `${r.devices} ${String(r.name).toLowerCase()}${r.devices === 1 ? "" : "s"}`).join(", ");
      const power = (m.power || []).map((r) => `${r.devices} ${String(r.name).toLowerCase()}`).join(", ");
      if (roles) kv.append(el("span", { class: "k" }, "In the mesh"), el("span", {}, roles));
      if (power) kv.append(el("span", { class: "k" }, "Powered by"), el("span", {}, power));
      if ((m.makers || []).length) kv.append(el("span", { class: "k" }, "Makers"), el("span", {}, list(m.makers, m.other_makers || 0)));
      if (kv.childNodes.length) sections.push(el("h3", { class: "section" }, "What It Is Made Of"), kv);
    }

    // Status sensors and settings: what is on, and each device with one
    // switched off, to turn on one at a time (rule REC-05). Never a
    // setting of the network's own, which only directions point to
    // (rule STACK-13).
    const sensorParts = [];
    for (const notice of page.notices || []) {
      if (notice.on) {
        sensorParts.push(el("p", { style: "margin:0" }, notice.words));
        continue;
      }
      // The notice's own app, one press away, when its panel is in the
      // sidebar (rule DASH-17).
      const noticeApp = notice.open ? this._networkApp(page.key) : null;
      sensorParts.push(el("div", { class: "notice" },
        notice.title ? el("strong", {}, notice.title) : null, " ", notice.words,
        noticeApp ? el("p", { style: "margin:8px 0 0" }, this._link(noticeApp[0], noticeApp[1])) : null));
    }
    if ((page.sensors || []).length) {
      const kv = el("div", { class: "kv" });
      for (const row of page.sensors) {
        kv.append(el("span", { class: "k" }, row.label),
          el("span", {}, row.off.length ? `${row.on} of ${row.have} on` : `All ${row.have} on`));
      }
      sensorParts.push(kv);
      for (const row of page.sensors) {
        if (!row.off.length) continue;
        sensorParts.push(el("p", { style: "margin:8px 0 0" }, `${row.label} switched off:`),
          el("ul", { class: "offlist" }, ...row.off.map((d) => el("li", {},
            this._nameLink(d.name, d.device_id),
            d.by === "user" ? el("span", { class: "muted" }, " (switched off by a person)") : null, " ",
            el("button", { class: "chip", type: "button", onclick: async (ev) => {
              // Held now: once the click is handled, a shadow root's event
              // no longer names its target.
              const btn = ev.target;
              btn.disabled = true;
              try {
                await this._call({ type: "device_sentinel/device_turn_on", device_id: d.device_id, kind: row.kind, source: "network_page" });
              } catch (err) {
                btn.replaceWith(el("span", { class: "actnote refused" }, err.message || "Home Assistant refused the change."));
                return;
              }
              await this._refresh();
            } }, "Turn it on")))));
      }
    }
    if (sensorParts.length) sections.push(el("h3", { class: "section" }, "Status Sensors and Settings"), ...sensorParts);

    // The internet's outages are its whole page, so Simple shows them too.
    if (!simple || page.internet) {
      if ((page.hardware || []).length) {
        const kv = el("div", { class: "kv" });
        for (const row of page.hardware) {
          kv.append(el("span", { class: "k" }, row.label),
            el("span", {}, row.device_id ? this._deviceLink(row.value, row.device_id) : row.value));
        }
        sections.push(el("h3", { class: "section" }, hub ? "The Hub" : page.key === "zwave_js" ? "The Controller" : "The Coordinator"), kv);
      }
      const outages = page.outages || [];
      const up = page.up || {};
      const outageCells = (o) => [
        el("td", {}, moment(o.went_down)),
        el("td", {}, o.open ? "still down" : o.duration === null || o.duration === undefined ? "not recorded" : span(o.duration),
          page.internet && o.expected ? el("span", { class: "muted" }, " (expected)") : null),
        // How many went down, of the devices behind it; an outage still
        // open, or one recorded before the count was kept, shows the
        // devices behind it alone (rule DASH-17).
        // The internet's row names neither (rule UP-22).
        ...(page.internet ? [] : [el("td", {}, o.devices === null || o.devices === undefined ? ""
          : o.worst === null || o.worst === undefined || o.open ? String(o.devices)
          : `${o.worst} of ${o.devices}`),
        el("td", {}, o.what, o.expected ? el("span", { class: "muted" }, " (expected)") : null)])];
      // Each pattern's sentence heads the outages it covers, the same
      // sentence its recommendation shows (rule DASH-18).
      const inPattern = new Set();
      const bodyRows = [];
      for (const pattern of page.patterns || []) {
        const stop = pattern.expected ? el("button", { class: "chip", type: "button", onclick: async (ev) => {
          // Held now: once the click is handled, a shadow root's event
          // no longer names its target.
          const btn = ev.target;
          btn.disabled = true;
          try {
            await this._call({ type: "device_sentinel/network_expected", key: page.key, minute: pattern.minute, on: false });
          } catch (err) {
            btn.disabled = false;
            btn.after(el("span", { class: "actnote refused" }, err.message || "That did not save."));
            return;
          }
          await this._refresh();
        } }, "Stop expecting this") : null;
        bodyRows.push(el("tr", { class: "patternrow" }, el("td", { colspan: page.internet ? "2" : "4" },
          el("strong", {}, pattern.sentence), pattern.expected ? " Expected. " : " ", stop)));
        // Newest first, as the rest of the table.
        for (const i of [...pattern.outages].sort((a, b) => a - b)) {
          if (!outages[i]) continue;
          inPattern.add(i);
          bodyRows.push(el("tr", { class: "inpattern" }, ...outageCells(outages[i])));
        }
      }
      outages.forEach((o, i) => { if (!inPattern.has(i)) bodyRows.push(el("tr", {}, ...outageCells(o))); });
      const upWords = up.back_since ? el("p", { style: "margin:0" }, `${page.internet ? "Connected" : "Running"} since its last outage ended, ${moment(up.back_since)}.`) : null;
      sections.push(el("h3", { class: "section" }, `Outages in the Last ${page.window_days} Days`), upWords,
        outages.length
          ? el("div", { class: "scroll" }, el("table", {},
            el("thead", {}, el("tr", {}, ...["WENT DOWN", "HOW LONG", ...(page.internet ? [] : ["DEVICES DOWN", "WHAT WENT DOWN"])].map((h) => el("th", {}, h)))),
            el("tbody", {}, ...bodyRows)))
          : el("p", { class: "muted", style: "margin:0" }, page.watched_from
            ? `None since ${moment(page.watched_from)}, when Device Sentinel began to watch it.`
            : `None in the last ${page.window_days} days.`));
      // Wi-Fi has its drop-outs in its Network Health (rule STACK-36).
      const off = { ...(page.offenders || {}), ...(page.wifi_health ? { drops: [] } : {}) };
      if ((off.repeat || []).length || (off.drops || []).length) {
        sections.push(el("h3", { class: "section" }, "Devices That Keep Failing This Week"));
        if ((off.repeat || []).length) {
          sections.push(el("ul", { class: "offlist" }, ...off.repeat.map((r) => el("li", {},
            this._nameLink(r.name, r.device_id), `: ${r.what}, ${r.times} ${r.times === 1 ? "time" : "times"}`))));
        }
        if ((off.drops || []).length) {
          sections.push(el("p", { style: "margin:8px 0 0" }, "Most short drop-outs:"),
            el("ul", { class: "offlist" }, ...off.drops.map((r) => el("li", {},
              this._nameLink(r.name, r.device_id), `: ${r.drops}`))));
        }
      }
      const sig = page.signal || {};
      const sigKv = el("div", { class: "kv" },
        el("span", { class: "k" }, "Devices with a bad-signal day"), el("span", {}, String(sig.weak_week || 0)),
        el("span", { class: "k" }, "Short drop-outs"),
        el("span", {}, sig.drops ? `${sig.drops}, on ${sig.drop_devices} ${sig.drop_devices === 1 ? "device" : "devices"}` : "0"),
        el("span", { class: "k" }, "Signal railed"), el("span", {}, String(sig.railed || 0)));
      // Left off a network where no device reports a signal (rule DASH-17).
      if (sig.shown !== false && !page.internet) sections.push(el("h3", { class: "section" }, "Signal Health This Week"), sigKv);
      if (page.pairing) {
        const p = page.pairing;
        const last = p.last
          ? `${moment(p.last.opened)}, ${p.last.open ? "still open"
            : p.last.duration === null || p.last.duration === undefined ? "length not recorded" : span(p.last.duration)}`
          : `None in ${page.window_days} days`;
        // Only Zigbee2MQTT says when pairing opens; the others give the
        // devices added alone.
        const windowRows = p.windows === null || p.windows === undefined ? [] : [
          el("span", { class: "k" }, "Last pairing window"), el("span", {}, last),
          el("span", { class: "k" }, `Windows in ${page.window_days} days`), el("span", {}, String(p.windows))];
        sections.push(el("h3", { class: "section" }, "Pairing"), el("div", { class: "kv" }, ...windowRows,
          el("span", { class: "k" }, `Devices added in ${page.window_days} days`), el("span", {}, String(p.new_devices))));
      }
      if (page.wifi) {
        const w = page.wifi;
        const cells = (...values) => el("tr", {}, ...values.map((v) => el("td", {}, v)));
        const heads = (...names) => el("thead", {}, el("tr", {}, ...names.map((h) => el("th", {}, h))));
        const percent = (v) => (v === null || v === undefined ? "" : `${v}%`);
        const links = w.connections || [];
        if (links.length) {
          sections.push(el("h3", { class: "section" }, "Your Server's Connections"));
          sections.push(el("div", { class: "scroll" }, el("table", { "data-shares": "connections" },
            heads("ADAPTER", "TYPE", "CONNECTED TO", "SIGNAL", "ADDRESS"),
            el("tbody", {}, ...links.map((c) => cells(c.adapter, c.type,
              !c.connected ? "Not connected" : c.network || (c.type === "Wi-Fi" ? "Connected" : "Your wired network"),
              percent(c.signal), (c.addresses || []).join(", ")))))));
        }
        const chosen = w.chosen || [];
        const through = (name) => (links.find((c) => c.network === name) || {}).adapter;
        // The network the server is on has the signal of its connection,
        // as in the table above; the last scan can hear a nearer access
        // point of the same network, which the server does not use.
        const signalOf = (n) => {
          const link = n.joined ? links.find((c) => c.network === n.name) : null;
          return link && typeof link.signal === "number" ? link.signal : n.signal;
        };
        sections.push(el("h3", { class: "section" }, "The Networks You Chose"));
        if (w.joined) {
          sections.push(el("p", { style: "margin:0" }, `Your server is connected to ${w.joined}, `
            + (w.watched_networks.length > 1 ? "one of the networks you chose." : "the network you chose.")));
        }
        sections.push(
          chosen.length
            ? el("div", { class: "scroll" }, el("table", { "data-shares": "chosen" },
              heads("NETWORK", "STATUS", "SIGNAL", "CHANNEL", "ACCESS POINTS HEARD"),
              el("tbody", {}, ...chosen.map((n) => cells(n.name,
                n.joined ? (through(n.name) ? `Connected through ${through(n.name)}` : "Connected")
                  : n.missing_since ? `Missing since ${moment(new Date(n.missing_since * 1000).toISOString())}`
                    : n.heard ? "Heard at the last scan" : "Not heard at the last scan",
                percent(signalOf(n)), n.channels.join(", "), n.access_points ? String(n.access_points) : "")))))
            : el("p", { class: "muted", style: "margin:0" }, "None chosen in Settings."));
        if (w.access_points.length && !(page.wifi_health && page.wifi_health.points)) {
          sections.push(el("h3", { class: "section" }, "Devices on Each Access Point"));
          sections.push(el("div", { class: "scroll" }, el("table", {},
            el("thead", {}, el("tr", {}, el("th", {}, "ACCESS POINT"), el("th", {}, "DEVICES JOINED"))),
            el("tbody", {}, ...w.access_points.map((ap) => el("tr", {}, el("td", {}, ap.name), el("td", {}, String(ap.devices))))))));
        }
        sections.push(el("h3", { class: "section" }, "Shared Addresses"),
          w.shared.length
            ? el("ul", { class: "offlist" }, ...w.shared.map((row) => el("li", {}, `${row.address}: `,
              ...row.devices.flatMap((d, i) => [i ? ", " : "", this._nameLink(d.name, d.device_id)]))))
            : el("p", { class: "muted", style: "margin:0" }, "No address is held by two devices at once."));
      }
      const fw = page.firmware || {};
      if ((fw.updates || []).length || (fw.changed || []).length || (fw.mixed || []).length) {
        sections.push(el("h3", { class: "section" }, "Firmware"));
        if ((fw.updates || []).length) {
          // A device with several waiting has a line for each, by name.
          const offered = new Set(fw.updates.map((u) => u.device_id)).size;
          sections.push(el("p", { style: "margin:0" }, `Home Assistant offers an update for ${offered} ${offered === 1 ? "device" : "devices"}:`),
            el("ul", { class: "offlist" }, ...fw.updates.map((u) => el("li", {},
              this._nameLink(u.name, u.device_id), u.title ? `, ${u.title}` : "",
              u.installed && u.latest ? `: ${u.installed} to ${u.latest}` : u.latest ? `: ${u.latest}` : ""))));
        }
        if ((fw.changed || []).length) {
          sections.push(el("p", { style: "margin:8px 0 0" }, "Changed in the last 30 days:"),
            el("ul", { class: "offlist" }, ...fw.changed.map((c) => el("li", {},
              this._nameLink(c.name, c.device_id), `: ${c.from} to ${c.to}, ${moment(c.when)}`))));
        }
        if ((fw.mixed || []).length) {
          sections.push(el("p", { style: "margin:8px 0 0" }, "Models whose devices run different versions:"),
            el("ul", { class: "offlist" }, ...fw.mixed.map((m) => el("li", {},
              `${m.maker} ${m.model}: ${m.versions.map((v) => `${v.version} on ${v.devices}`).join(", ")}`))));
        }
      }
      // The moves are in Network Health where the router names them.
      const moved = !(page.wifi_health && page.wifi_health.points);
      const addresses = (page.wifi_changes || []).filter((r) => moved || r.addresses);
      if (addresses.length) {
        sections.push(el("h3", { class: "section" }, `Address Changes in the Last ${page.window_days} Days`),
          el("div", { class: "scroll" }, el("table", {},
            el("thead", {}, el("tr", {}, ...["DEVICE", "NEW ADDRESSES", ...(moved ? ["ACCESS POINT MOVES"] : []), "LAST CHANGE"].map((h) => el("th", {}, h)))),
            el("tbody", {}, ...addresses.map((r) => el("tr", {},
              el("td", {}, this._nameLink(r.name, r.device_id)),
              el("td", {}, String(r.addresses)), moved ? el("td", {}, String(r.moves)) : null, el("td", {}, r.last ? moment(r.last) : "")))))));
      }
      // Every Wi-Fi network the server heard at its last scan, and a
      // Matter network's Thread channels (rule DASH-19).
      const radio = page.radio || {};
      if ((radio.heard || []).length) {
        sections.push(el("h3", { class: "section" }, "Networks the Server Hears"),
          el("p", { class: "muted small", style: "margin:0;line-height:1.5" },
            "Each Wi-Fi network the server heard at its last scan, strongest first on each channel. "
            + "Red: your own Wi-Fi, or a neighbor's heard at 50% or more, over a Zigbee or Thread channel."),
          el("div", { class: "scroll" }, el("table", { "data-shares": "heard" },
            el("thead", {}, el("tr", {}, ...["NETWORK", "YOURS", "BAND", "CHANNEL", "SIGNAL"].map((h) => el("th", {}, h)))),
            el("tbody", {}, ...radio.heard.map((r) => el("tr", {},
              el("td", {}, r.ssid || el("span", { class: "muted" }, "Hidden network")),
              el("td", {}, r.own ? "Yes" : ""),
              el("td", {}, r.band),
              el("td", { style: r.bad ? "color:var(--error-color, #db4437);font-weight:600" : null }, String(r.channel)),
              el("td", {}, r.signal === null || r.signal === undefined ? "" : `${r.signal}%`)))))));
      } else if (page.key === "wifi" && radio.scan && radio.scan !== "ok") {
        sections.push(el("h3", { class: "section" }, "Networks the Server Hears"),
          el("p", { class: "muted", style: "margin:0" }, radio.scan === "not_yet"
            ? "The first scan has not run yet."
            : radio.scan === "adapter_off"
              ? "Your server's Wi-Fi adapter is not connected to a network. For better Wi-Fi monitoring, we recommend connecting it to your IoT network in Settings, System, Network."
              // Each cause in its own words, so the person knows which to check.
              : radio.scan === "no_adapter"
                ? "The server cannot scan for Wi-Fi: Home Assistant lists no Wi-Fi adapter on it. Check Settings, System, Network."
                : "The server cannot scan for Wi-Fi: Device Sentinel cannot reach the Supervisor, which only Home Assistant OS and Supervised have."));
      }
      if ((radio.thread || []).length) {
        sections.push(el("h3", { class: "section" }, "Thread Channels"),
          el("div", { class: "kv" }, ...radio.thread.flatMap((t) => [
            el("span", { class: "k" }, `Channel ${t.channel}`),
            el("span", {}, `${t.devices} ${t.devices === 1 ? "device reports" : "devices report"} it`)])));
      }
      // The Thread network, from the Matter server's map (rule STACK-18).
      const thread = this._threadCardSafe(page.thread, simple);
      if (thread) sections.push(thread);
      if (page.noise && (page.noise.channels || []).length) {
        const dbm = (v) => (v === null || v === undefined ? "" : `${Math.round(v)} dBm`);
        sections.push(el("h3", { class: "section" }, "Radio Noise"),
          el("p", { class: "muted small", style: "margin:0;line-height:1.5" },
            "The radio noise the controller hears on each channel. Lower is quieter. Typical is the middle of its daily readings over 30 days, from Home Assistant's statistics."),
          el("div", { class: "scroll" }, el("table", {},
            el("thead", {}, el("tr", {}, ...["CHANNEL", "NOW", "Z-WAVE JS AVERAGE", "TYPICAL"].map((h) => el("th", {}, h)))),
            el("tbody", {}, ...page.noise.channels.map((c) => el("tr", {},
              el("td", {}, String(c.channel)), el("td", {}, dbm(c.now)), el("td", {}, dbm(c.average)),
              el("td", {}, c.typical === null || c.typical === undefined ? el("span", { class: "muted" }, `learning, ${c.days} of 14 days`) : dbm(c.typical))))))));
      }
    } else {
      const thread = this._threadCardSafe(page.thread, simple);
      if (thread) sections.push(thread);
    }
    // Previous and Next on a device opened from here step through the
    // devices this page links to, in its order (rule DASH-09).
    this._pane.replaceChildren(...sections);
  }

  async _briefGo(day) {
    // Stepping to another day asks for that day only; the rest of the
    // snapshot stays as it was. A past day is never live.
    this._briefDay = day;
    if (day) this._setKeepLive(false);
    else this._paintRefresh();
    try {
      const brief = await this._call({ type: "device_sentinel/brief", ...(day ? { day } : {}) });
      // An older step's reply never overwrites the day now chosen.
      if (this._briefDay !== day) return;
      this._snapshot.brief = brief;
    } catch (err) {
      if (this._briefDay !== day) return;
      this._snapshot.brief = { error: day ? "That day is no longer kept." : "Today's brief could not be read. Press Refresh to try again." };
    }
    // A reply that comes after another tab, a page or another day was
    // chosen is not drawn over it.
    if (this._briefDay !== day || this._view || this._tab !== "Daily Brief") return;
    this._paintBrief();
  }

  _paintBrief() {
    const brief = this._snapshot.brief;
    if (!brief || brief.error) {
      // Today's Problem List is read on its own, so it still shows when
      // the rest of today's brief could not be read.
      this._pane.replaceChildren(el("p", {}, (brief && brief.error) || "Loading."),
        this._briefDay ? el("div", { class: "chips" }, el("button", { class: "chip", type: "button", onclick: () => this._briefGo(null) }, "Today")) : null,
        ...(!this._briefDay && this._snapshot.problems ? [el("h3", { class: "section" }, "Problem List"), ...this._problemParts()] : []));
      return;
    }
    const at = this._snapshot.at.getTime();
    const dayDate = new Date(`${brief.day}T12:00:00`);
    const label = brief.is_today
      ? `Today, ${fmtDay(dayDate, { local: true })}`
      : fmtDay(dayDate, { weekday: true, local: true });
    const windowWords = brief.is_today
      ? `Midnight to ${fmtTime(new Date(brief.window.end))}, still running.`
      : "Midnight to midnight.";
    const step = (text, day, ariaLabel) => el("button", {
      class: "chip", type: "button", "aria-disabled": String(!day), "aria-label": ariaLabel,
      onclick: () => {
        if (day) this._briefGo(day);
      },
    }, text);
    const nav = el("div", { class: "chips", style: "align-items:center" },
      step("\u2039 Back", brief.back, "The day before"),
      el("strong", { style: "min-width:190px;text-align:center" }, label),
      step("Forward \u203a", brief.forward, "The day after"),
      el("button", {
        class: "chip", type: "button", "aria-pressed": String(brief.is_today),
        onclick: () => this._briefGo(null),
      }, "Today"),
      el("span", { class: "small" }, windowWords));

    const nowRows = brief.now;
    const nowTable = nowRows.length
      ? el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {},
          brief.is_today ? el("th", { class: "ackcell" }, (() => {
            const head = el("span", {});
            head.append(checkIcon("Acknowledged"));
            return head;
          })()) : null,
          ...["DEVICE", "PROBLEM", "SINCE", "FOR"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...nowRows.map((row) => el("tr", { class: row.acknowledged ? "acked" : "" },
          brief.is_today ? el("td", { class: "ackcell" }, el("label", { class: "ackbox", ...(row.acknowledged ? { title: ACK_HOVER } : {}) },
            el("input", {
              type: "checkbox", "aria-label": `Acknowledge ${row.name}`,
              ...(row.acknowledged ? { checked: "" } : {}),
              onchange: (ev) => this._acknowledge(row.uid, ev.target.checked),
            }))) : null,
          el("td", {}, this._deviceLink(row.name, row.device_id)),
          el("td", {}, row.problem),
          el("td", {}, row.since ? moment(row.since) : ""),
          el("td", {}, row.seconds ? span(row.seconds) : ""))))))
      : el("p", { class: "muted", style: "margin:0" }, "Nothing needed attention.");
    // A past day has a row for each problem, so a device can have two: the
    // line counts devices, never rows (rule DASH-02).
    const down = new Set(nowRows.map((row) => row.device_id || row.name)).size;
    const nowLine = !nowRows.length ? ""
      : nowRows.length > down
        ? `${nowRows.length} problems on ${down} ${down === 1 ? "device" : "devices"}.`
        : `${down} ${down === 1 ? "device" : "devices"} needed attention.`;

    // The rows themselves, drawn as the table the brief file shows,
    // never as the file's Markdown rows (rule BRIEF-09).
    const repeatRows = brief.repeat.rows || [];
    // The author's paragraph, in the small help style above its table,
    // as every table's help sits (rules BRIEF-09, DASH-04).
    const repeat = repeatRows.length
      ? [el("p", { class: "small", style: "margin:0 0 8px;line-height:1.5" }, "How to read this table. ", brief.repeat.paragraph),
        el("div", { class: "scroll" }, el("table", {},
          el("thead", {}, el("tr", {}, ...["DEVICE", "WHAT HAPPENED", "TIMES", "WHEN", "TYPICAL", "WITH"]
            .map((h) => el("th", {}, h)))),
          el("tbody", {}, ...repeatRows.map((row) => el("tr", {},
            el("td", {}, row.device_id ? this._deviceLink(row.name, row.device_id) : row.name),
            el("td", {}, row.what),
            el("td", {}, String(row.times)),
            el("td", {}, row.when),
            el("td", {}, row.typical),
            el("td", {}, row.with))))))]
      : [el("p", { class: "muted", style: "margin:0" }, brief.repeat.words)];

    // Devices with short drop-outs, between the problems and the repeat
    // offenders, with the help that says what several at once mean (rule
    // BRIEF-19). Nothing at all on a day with none.
    const dropRows = (brief.drops && brief.drops.rows) || [];
    const drops = dropRows.length
      ? [el("h3", { class: "section" }, "Short Drop-Outs"),
        el("p", { class: "small", style: "margin:0 0 8px;line-height:1.5" }, brief.drops.help),
        el("div", { class: "scroll" }, el("table", {},
          el("thead", {}, el("tr", {}, ...["DEVICE", "NETWORK", "LAST 24 HOURS", "LONGEST", "LAST ONE", "WITH"]
            .map((h) => el("th", {}, h)))),
          el("tbody", {}, ...dropRows.map((row) => el("tr", {},
            el("td", {}, this._deviceLink(row.name, row.device_id)),
            el("td", {}, row.network || ""),
            el("td", {}, String(row.times)),
            el("td", {}, row.longest),
            el("td", {}, row.last ? moment(row.last) : ""),
            el("td", {}, row.with))))))]
      : [];

    // The devices that keep rejoining (rule BRIEF-20): never unavailable,
    // so no other part of the brief has them.
    const rejoinRows = (brief.rejoins && brief.rejoins.rows) || [];
    const rejoinDays = brief.is_today ? ["YESTERDAY", "TODAY"] : ["THE DAY BEFORE", "THIS DAY"];
    const rejoins = rejoinRows.length
      ? [el("h3", { class: "section" }, "Devices That Keep Rejoining"),
        el("p", { class: "small", style: "margin:0 0 8px;line-height:1.5" }, brief.rejoins.help),
        el("div", { class: "scroll" }, el("table", { class: "routed rejoining" },
          el("thead", {}, el("tr", {}, ...["DEVICE", "NETWORK", ...rejoinDays].map((h) => el("th", {}, h)))),
          el("tbody", {}, ...rejoinRows.map((row) => el("tr", {}, ...[this._deviceLink(row.name, row.device_id), row.network, countText(row.before), countText(row.times)]
            .map((cell, at) => { const head = ["", "NETWORK", ...rejoinDays][at]; return el("td", { "data-head": head ? `${head[0]}${head.slice(1).toLowerCase()}: ` : null }, cell); }))))))]
      : [];

    const counts = brief.counts;
    const eventsLine = counts.events
      ? `${counts.events} ${counts.events === 1 ? "event" : "events"}. ${counts.opened} `
        + `${counts.opened === 1 ? "problem" : "problems"} started, ${counts.resolved} ended.`
      : "Nothing happened.";
    const eventsTable = brief.events.length
      ? el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {}, ...["TIME", "DEVICE", "WHAT HAPPENED"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...brief.events.map((row) => el("tr", {},
          el("td", {}, fmtDayTime(new Date(row.when), true)),
          el("td", {}, row.device_id ? this._deviceLink(row.who, row.device_id) : row.who),
          el("td", {}, row.what))))))
      : null;

    // Empty parts left out: the browser writes a missing one as "null".
    // A line at the top while recommendations are not acknowledged,
    // counting what this view shows, as the emailed Brief does (rule REC-10).
    const active = this._activeRecs();
    const recLine = active ? el("p", { class: "recline", style: "margin:0" },
      `${active} active ${active === 1 ? "recommendation" : "recommendations"} on the `,
      el("a", { href: this._tabPath("Recommendations"), onclick: (ev) => {
        ev.preventDefault();
        this._navigate(this._tabPath("Recommendations"));
      } }, "Recommendations tab"), ".") : null;
    this._pane.replaceChildren(...[recLine, nav,
      // Today's problems are the Problem List itself, to act on; a past
      // day's are the ones that stood that night, to read (rule DASH-02).
      el("h3", { class: "section" }, "Problem List"),
      ...(brief.is_today ? this._problemParts() : [nowLine ? el("p", { style: "margin:0" }, nowLine) : null, nowTable]),
      ...drops, ...rejoins,
      el("h3", { class: "section" }, "Repeat Offenders"), ...repeat,
      el("h3", { class: "section" }, "What Happened"),
      el("p", { style: "margin:0" }, eventsLine), eventsTable].filter((part) => part));
    this._scrollToProblemList();
  }

  // Once, after the card's link: the Problem List's heading brought into
  // view (rule NOTE-11). A browser without scrolling still shows the tab.
  _scrollToProblemList() {
    if (!this._toProblemList || !this._pane) return;
    const heading = [...this._pane.querySelectorAll("h3.section")].find((h) => h.textContent === "Problem List");
    if (!heading) return;
    this._toProblemList = false;
    if (typeof heading.scrollIntoView === "function") heading.scrollIntoView({ block: "start" });
  }

  _sorter(state, key, repaint) {
    // One sortable heading: first press sorts, second reverses.
    const direction = state.key === key ? state.dir : null;
    return el("button", {
      class: "sort", type: "button",
      "aria-sort": direction === 1 ? "ascending" : direction === -1 ? "descending" : "none",
      onclick: () => {
        state.key = key;
        state.dir = direction === 1 ? -1 : 1;
        repaint();
      },
    }, "");
  }

  _sortHead(state, label, key, repaint, cls) {
    const button = this._sorter(state, key, repaint);
    button.textContent = label;
    return el("th", cls ? { class: cls } : {}, button);
  }

  _sortRows(rows, state, values) {
    if (!state.key || !values[state.key]) return rows;
    const value = values[state.key];
    return [...rows].sort((a, b) => {
      const x = value(a);
      const y = value(b);
      return (x < y ? -1 : x > y ? 1 : 0) * state.dir;
    });
  }

  // Types on a tab (rule DEV-12). Each tab keeps its own choice: "" for
  // every type, NOT_KNOWN_TYPE for devices with none, else the type.
  _typeMatch(chosen, type) {
    if (!chosen) return true;
    return chosen === NOT_KNOWN_TYPE ? !type : type === chosen;
  }

  // A device's type in a list (rules DEV-10, DEV-12): on a tab with a
  // type filter, a type that is set is a link that narrows the tab to
  // it, the same as choosing it in the filter; elsewhere it is plain
  // words. One nobody has set is "Not Set", which opens the way to set
  // it.
  _typeLink(type, deviceId, pick) {
    if (type && pick) {
      return el("button", { class: "linkbtn", type: "button", title: `Show ${type} only`,
        onclick: () => pick(type) }, type);
    }
    if (type) return el("span", {}, type);
    return deviceId ? this._notSet("type", deviceId) : el("span", { class: "muted" }, NOT_SET);
  }

  // "Not Set" (rules DEV-10, DASH-04): a type, an area or a battery
  // nobody has set, a link that opens the way to set it in place, with
  // no question first. A type and a battery are set for the whole
  // model; an area for this one device, in Home Assistant. Saved, the
  // dashboard reads everything again, so every tab shows it.
  _notSet(kind, deviceId, opts = {}) {
    const source = opts.source || (this._view ? "device_page" : TAB_SOURCE[this._tab]) || "device_page";
    const holder = el("span", { class: "actrow notset" });
    const note = el("span", { class: "small" }, "");
    const fail = (err) => { note.textContent = (err && err.message) || "That did not save."; };
    const done = async () => {
      await this._refresh();
      // A battery set on a device's page offers Send to Battery Notes
      // below it, as the pencil does (rule DEV-09).
      const fresh = this._page && this._page.identity;
      if (kind === "power" && source === "device_page" && fresh && fresh.device_id === deviceId && fresh.power && fresh.power.report_url) {
        this._devEdit = { device: deviceId, row: "power-saved", saved: true };
        this._paintDevicePage();
      }
    };
    const link = el("button", { class: "linkbtn", type: "button", "aria-label": `${NOT_SET}: set it`, onclick: async () => {
      const picker = kind === "type" ? this._recTypePicker(deviceId, done, fail, source)
        : kind === "power" ? this._recPowerPicker(deviceId, done, fail, opts.name || "", source)
          : await this._areaPicker(deviceId, done, fail, source);
      holder.replaceChildren(picker, el("button", { class: "chip", type: "button",
        onclick: () => { note.textContent = ""; holder.replaceChildren(link, note); } }, "Cancel"), note);
    } }, NOT_SET);
    holder.append(link, note);
    return holder;
  }

  // The areas Home Assistant holds, to choose one in place; Save
  // moves this one device there (rule DASH-09).
  async _areaPicker(deviceId, done, fail, source, targets = null) {
    let choices;
    try {
      // Asked once for a whole card's rows, again after the next refresh.
      if (!this._areaChoices) this._areaChoices = this._call({ type: "device_sentinel/device_choices" });
      choices = await this._areaChoices;
    } catch (err) {
      this._areaChoices = null;
      fail(err);
      return el("span", {});
    }
    const select = el("select", { class: "actinput", "aria-label": targets ? "Which area for the selected devices" : "Which area" },
      el("option", { value: "" }, "Choose…"), ...(choices.areas || []).map((a) => el("option", { value: a.id }, a.name)));
    // A move that leaves the device beside one of the same name is held
    // for a yes, as on the device page (rules REC-04, DASH-10).
    const ask = el("span", { class: "actrow" });
    const send = async (confirm, only = null) => {
      if (!select.value) return;
      ask.replaceChildren();
      if (targets) {
        // Each selected device in turn; one that would sit beside a
        // device of the same name waits for a yes (rule DASH-10).
        const ids = only || targets();
        if (!ids.length) return;
        const held = [];
        let refused = null;
        for (const id of ids) {
          try {
            await this._call({ type: "device_sentinel/device_area", device_id: id, area_id: select.value, confirm, source });
          } catch (err) {
            if (err && err.code === "name_in_use") held.push(id);
            else if (!refused) refused = err;
          }
        }
        if (held.length) {
          ask.replaceChildren(el("span", { class: "small" },
            `${held.length} ${held.length === 1 ? "device would sit" : "devices would sit"} beside a device of the same name.`),
          el("button", { class: "chip", type: "button", onclick: () => send(true, held) }, "Move anyway"));
          if (refused) fail(refused);
          return;
        }
        await done();
        if (refused) fail(refused);
        return;
      }
      try {
        await this._call({ type: "device_sentinel/device_area", device_id: deviceId, area_id: select.value, confirm, source });
        await done();
      } catch (err) {
        if (err && err.code === "name_in_use") {
          ask.replaceChildren(el("span", { class: "small" }, err.message),
            el("button", { class: "chip", type: "button", onclick: () => send(true) }, "Save anyway"));
        } else fail(err);
      }
    };
    const save = el("button", { class: "chip", type: "button", disabled: "", onclick: () => send(false) }, targets ? "Set selected" : "Save");
    select.addEventListener("change", () => { save.disabled = !select.value; ask.replaceChildren(); });
    return el("span", { class: "actcol" }, el("span", { class: "actrow" }, select, save), ask);
  }

  // A device's area in a list: set, its name; else "Not Set" to set it.
  // On the Devices tab, where an Area filter narrows the list, a set
  // area is a link that narrows it the same way (rule DASH-12).
  _areaWords(area, deviceId, pick) {
    if (area && pick) {
      return el("button", { class: "linkbtn", type: "button", title: `Show ${area} only`,
        onclick: () => pick(area) }, area);
    }
    if (area) return el("span", {}, area);
    return deviceId ? this._notSet("area", deviceId) : el("span", { class: "muted" }, NOT_SET);
  }

  // The list of types beside a tab's filters, with how many of each.
  _typePicker(types, chosen, pick, label) {
    const counted = [...types.entries()]
      .filter(([type]) => type)
      .sort(([a], [b]) => a.localeCompare(b, undefined, { sensitivity: "base" }) || (a < b ? -1 : a > b ? 1 : 0));
    const total = [...types.values()].reduce((sum, n) => sum + n, 0);
    const unknown = types.get("") || 0;
    return el("select", { class: "actinput", "aria-label": label || "Show one type", onchange: (ev) => pick(ev.target.value) },
      el("option", { value: "", ...(!chosen ? { selected: "" } : {}) }, `All types ${total}`),
      ...counted.map(([type, n]) => el("option", { value: type, ...(chosen === type ? { selected: "" } : {}) }, `${type} ${n}`)),
      ...(unknown ? [el("option", { value: NOT_KNOWN_TYPE, ...(chosen === NOT_KNOWN_TYPE ? { selected: "" } : {}) },
        `${NOT_KNOWN_TYPE} ${unknown}`)] : []));
  }

  // "Showing" for a network and problem group chosen from a network's
  // page, with the way back to every device (rule DASH-17).
  _networkShowing() {
    if (!this._deviceNetwork && !this._deviceGroup) return null;
    const on = this._deviceNetwork ? ` on ${this._networkName(this._deviceNetwork)}` : "";
    const which = this._deviceGroup ? ` ${NETWORK_GROUP_SHOWING[this._deviceGroup] || ""}`
      : this._deviceFilter === "problem" ? " with a problem" : "";
    return el("p", { class: "typeshowing", style: "margin:0" }, `Showing the devices${on}${which} only. `,
      el("button", { class: "linkbtn", type: "button", onclick: () => {
        // Every device again, the problem filter a network's count set
        // included.
        this._deviceNetwork = "";
        this._deviceGroup = "";
        this._chooseDeviceChip("all");
        this._paintDevices();
      } }, "Show all"));
  }

  _typeShowing(chosen, pick) {
    return chosen ? el("p", { class: "typeshowing", style: "margin:0" }, `Showing ${chosen} only. `,
      el("button", { class: "linkbtn", type: "button", onclick: () => pick("") }, "Show all")) : null;
  }

  _countTypes(rows) {
    const types = new Map();
    for (const row of rows) types.set(row.type || "", (types.get(row.type || "") || 0) + 1);
    return types;
  }

  _paintBatteryTrends() {
    const page = this._snapshot.battery;
    if (!page) {
      this._loadHeavy("battery");
      return;
    }
    // Simple reads the type and asks for nothing (rule DASH-04).
    const simpleView = this._isSimple();
    // Points a week and points over four weeks, from weekly averages
    // because a rate per day describes a wobble (rule BAT-18).
    // A battery gains charge only when it is changed or charged, which
    // starts its history again, so no fall reads "stable", never "up"
    // (rule BAT-18).
    const perWeek = (v) => (v === null || v === undefined ? "–"
      : v <= -0.05 ? `down ${(-v).toFixed(1)} a week` : "stable");
    const moved = (v) => (v === null || v === undefined ? "–"
      : v >= 0.05 ? `down ${v.toFixed(1)}` : "stable");
    const pct = (v) => (v === null || v === undefined ? "" : `${Math.round(v)}%`);
    this._batterySort = this._batterySort || { key: null, dir: 1 };
    this._modelSort = this._modelSort || { key: null, dir: 1 };
    this._lowSort = this._lowSort || { key: null, dir: 1 };
    this._steadySort = this._steadySort || { key: null, dir: 1 };
    const again = () => this._paintBatteryTrends();
    // One type at a time (rule DEV-12): the whole tab narrows, the bank, the
    // models and every list, and the summary counts what is shown.
    const allCells = page.cell_rows || [];
    const everyone = [...allCells, ...page.unreadable];
    const types = this._countTypes(everyone);
    let chosen = this._batteryType || "";
    if (chosen && !everyone.some((row) => this._typeMatch(chosen, row.type))) chosen = this._batteryType = "";
    const pick = (type) => { this._batteryType = type; again(); };
    const keep = (row) => this._typeMatch(chosen, row.type);
    const cells = allCells.filter(keep);
    // Batteries With Problems and every other cell, as the server groups
    // them, so this page says what the Problem List says (rule BAT-18).
    const problemsAll = (page.problems || []).filter(keep);
    // Falling, with a time left inside Days Till Low Warning: in sight,
    // under the name the Daily Brief gives them (rule BAT-14).
    const watchAll = (page.others || []).filter((row) => keep(row) && row.watch);
    const steadyAll = (page.others || []).filter((row) => keep(row) && !row.watch);
    const unreadableRows = page.unreadable.filter(keep);
    const noBattery = chosen
      ? ((page.no_battery_types || {})[chosen === NOT_KNOWN_TYPE ? "" : chosen] || 0) : page.no_battery;
    const middle = (values) => {
      const s = [...values].sort((a, b) => a - b);
      const n = s.length;
      return !n ? 0 : n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
    };
    let bankCounts = page.bank;
    let modelRows = page.models;
    if (chosen) {
      bankCounts = Array(10).fill(0);
      for (const cell of cells) bankCounts[Math.min(9, Math.floor(cell.level / 10))] += 1;
      // Counted by type, so a model row matches the lists below: a
      // model with one device set apart shows only the cells of the
      // type chosen.
      const byModel = new Map();
      for (const cell of cells) {
        // A device that names no product stays a row of its own (rule BAT-18).
        const key = cell.alone ? `\u0001${cell.device_id}` : `${cell.maker}\u0000${cell.model}`;
        if (!byModel.has(key)) byModel.set(key, []);
        byModel.get(key).push(cell);
      }
      modelRows = [...byModel.values()].map((group) => {
        const lowest = group.reduce((a, b) => (b.level < a.level ? b : a));
        return { maker: group[0].maker, model: group[0].model, cells: group.length,
          rate: middle(group.map((c) => c.rate)), typical: middle(group.map((c) => c.level)),
          lowest: lowest.level, lowest_today: lowest.today, lowest_name: lowest.name, lowest_id: lowest.device_id,
          learning: group.every((c) => c.learning), alone: !!group[0].alone,
          types: [[group[0].type || "", group.length]] };
      }).sort((a, b) => a.rate - b.rate || b.cells - a.cells);
    }
    // The parts add up to the cells (rule BAT-18): each cell is counted
    // once, in its worst state.
    const stateCount = (state) => problemsAll.filter((row) => row.state === state).length;
    const steadyCount = steadyAll.filter((row) => row.state === "steady").length;
    const cellCount = problemsAll.length + steadyAll.length;
    // While no battery has four weeks heard, a box says when forecasts
    // start, and the headline says only what is known (rule BAT-19).
    const learn = page.learning;
    // Each battery type's low line (rule BAT-03): "10% for alkaline, 20% for
    // lithium and other, 20% for rechargeable".
    // An older server's answer carries one threshold for every type.
    const th = page.thresholds;
    const lines = th ? `${th.alkaline}% for alkaline, ${th.lithium}% for lithium and other, ${th.rechargeable}% for rechargeable`
      : typeof page.threshold === "number" ? `${page.threshold}%` : "as set";
    const learnBox = learn ? this._learningBox(
      "Battery forecasts start on ", learn.start,
      ["Device Sentinel needs four weeks of readings to tell a battery that is falling from one that only "
        + "wobbles, and to forecast its time left. Until then each level is shown as it is read, and a "
        + `battery at or under its type's threshold (${lines}) is reported from the first day: `,
      el("strong", {}, learn.low_now === 0 ? "none are now" : learn.low_now === 1 ? "1 is now" : `${learn.low_now} are now`), "."],
      learn.day, learn.need) : null;
    const rest = steadyAll.length - steadyCount;
    const summary = el("p", { style: "margin:0;line-height:1.5" },
      `${cellCount} ${cellCount === 1 ? "device reports" : "devices report"} a battery level. ${stateCount("low")} crossed the threshold, `
      + `${stateCount("volts")} voltage falling, ${stateCount("accelerating")} falling and speeding up, `
      + `${steadyCount} falling, `
      + (learn ? `${rest} not yet judged. Device Sentinel needs four weeks of readings to judge a battery.`
        : `${rest} stable or not judged. ${noBattery} watched ${noBattery === 1 ? "device reports" : "devices report"} no battery at all.`)
      // Said only when there is one to say (rule BAT-18).
      + (unreadableRows.length
        ? ` ${unreadableRows.length} ${unreadableRows.length === 1 ? "reports" : "report"} a reading that is not a percentage.` : ""));
    // The bank.
    const top = Math.max(...bankCounts, 1);
    const bank = el("div", {},
      el("div", { class: "bank", role: "img", "aria-label": "How many devices sit in each ten percent band of charge" },
        ...bankCounts.map((count, index) => el("div", {
          class: "band",
          title: `${count} device${count === 1 ? "" : "s"} between ${index * 10}% and ${index * 10 + 10}%`,
        },
        el("div", { class: "count" }, count ? String(count) : ""),
        // An empty band draws nothing: a sliver reads as one device.
        el("div", { style: `height:${count ? Math.max(3, (count / top) * 100) : 0}%` })))),
      el("div", { class: "statusline small" }, el("span", {}, "0%"),
        el("span", {}, "devices by state of charge"), el("span", {}, "100%")));
    // Every model, with the types of its cells: one type as a link, a
    // model split between types as each type and its count.
    const typeCell = (row) => {
      const list = row.types || [];
      // Any device of the model sets the model's type (rule DEV-10).
      if (list.length <= 1) return this._typeLink((list[0] || [""])[0], row.lowest_id, pick);
      return el("span", {}, ...list.flatMap(([type, n], i) => [i ? ", " : null, this._typeLink(type, row.lowest_id, pick), ` ${n}`]));
    };
    const modelSort = simpleView && ["typical", "lowest"].includes(this._modelSort.key) ? {} : this._modelSort;
    const models = this._sortRows(modelRows, modelSort, {
      name: (row) => `${row.maker} ${row.model}`.toLowerCase(),
      type: (row) => (((row.types || [])[0] || [""])[0] || "￿").toLowerCase(),
      cells: (row) => row.cells,
      rate: (row) => row.rate,
      typical: (row) => row.typical,
      lowest: (row) => row.lowest,
    });
    // Simple leaves out TYPICAL LEVEL, LOWEST LEVEL and WHICH ONE (rule DASH-04).
    const fewer = simpleView;
    const modelTable = el("table", { "data-shares": "battery", "data-base": BATTERY_BASE },
      el("thead", {}, el("tr", {},
        this._sortHead(this._modelSort, "MAKER AND MODEL", "name", again),
        this._sortHead(this._modelSort, "TYPE", "type", again),
        this._sortHead(this._modelSort, "DEVICES", "cells", again, "num"),
        this._sortHead(this._modelSort, "TYPICAL RATE", "rate", again, "num"),
        ...(fewer ? [] : [
          this._sortHead(this._modelSort, "TYPICAL LEVEL", "typical", again, "num"),
          this._sortHead(this._modelSort, "LOWEST LEVEL", "lowest", again, "num"),
          el("th", {}, "WHICH ONE")]))),
      el("tbody", {}, ...models.map((row) => el("tr", {},
        // A device that names no product is a row of its own: it is
        // named, as WHICH ONE is not shown in Simple (rule BAT-18).
        el("td", {}, `${row.maker} ${row.model}`, ...(row.alone
          ? [" (", this._link(row.lowest_name, this._devicePath(row.lowest_id)), ")"] : [])),
        el("td", {}, typeCell(row)),
        el("td", { class: "num" }, String(row.cells)),
        // Under four weeks heard, a rate says nothing yet (rule BAT-19).
        row.learning ? el("td", { class: "num muted" }, "learning")
          : el("td", { class: "num", style: row.rate <= -1 ? "color:var(--error-color, #db4437)" : "" }, perWeek(row.rate)),
        ...(fewer ? [] : [
          el("td", { class: "num" }, pct(row.typical)),
          el("td", { class: "num" }, levelText(row.lowest), todayRange(row.lowest_today) ? el("div", { class: "small" }, todayRange(row.lowest_today)) : null),
          el("td", {}, this._link(row.lowest_name, this._devicePath(row.lowest_id)))])))));
    const byType = (row) => (row.type || "￿").toLowerCase();
    const byName = (row) => (row.name || "").toLowerCase();
    // Points lost over four weeks; "not yet" while a cell has too few
    // weeks heard to say (rule BAT-19).
    const fourWeeks = (row) => (row.month_drop === null || row.month_drop === undefined ? "not yet" : moved(row.month_drop));
    // The voltage, and for a coin cell the scale it is read against
    // (rule BAT-03).
    const voltsCell = (row) => el("td", { class: "num" }, row.volts ? `${row.volts} V` : "\u2013",
      row.volts && row.coin ? el("div", { class: "small", style: "white-space:nowrap" }, "new 3.0, spent 2.0") : "");
    const cellWords = (row) => (row.cell ? row.cell
      : this._notSet("power", row.device_id, { name: row.name }));
    // Batteries With Problems, worst first: crossed the threshold, then
    // accelerating, then voltage falling (rule BAT-18).
    const STATES = [["all", "All"], ["low", "Crossed the Threshold"], ["accelerating", "Speeding Up"], ["volts", "Voltage Falling"]];
    // Every part of the reading said together, as the device page says it
    // (rule BAT-12); a coin cell's voltage has its own words.
    const STATE_WORDS = { low: "Crossed the threshold", accelerating: "Falling, speeding up", volts: "Voltage falling" };
    const stateWords = (row) => (row.state === "volts" ? STATE_WORDS.volts : row.words || STATE_WORDS[row.state]);
    const STATE_RANK = { low: 0, accelerating: 1, volts: 2 };
    this._batteryFilter = this._batteryFilter || "all";
    const chosenProblems = problemsAll.filter((row) => this._batteryFilter === "all" || row.state === this._batteryFilter);
    const ordered = this._batterySort.key ? chosenProblems
      : [...chosenProblems].sort((x, y) => STATE_RANK[x.state] - STATE_RANK[y.state] || (x.level ?? 0) - (y.level ?? 0));
    const problemRows = this._sortRows(ordered, this._batterySort, {
      name: byName, type: byType, state: (row) => STATE_RANK[row.state], level: (row) => row.level ?? 0,
      volts: (row) => Number(row.volts || 0), since: (row) => row.since || "",
    });
    const chips = el("div", { class: "chips" }, ...STATES.map(([key, label]) => el("button", {
      class: "chip", type: "button", "aria-pressed": String(key === this._batteryFilter),
      onclick: () => { this._batteryFilter = key; again(); },
    }, `${label} ${key === "all" ? problemsAll.length : stateCount(key)}`)));
    const lowLeft = (row) => {
      if (row.state === "volts") return row.left || "not yet predicted";
      if (row.state !== "low") return row.left || "";
      if (row.stopped) return "empty";
      if (row.unavailable) return "";
      if (row.left) return row.left;
      // Large steps give no forecast, and no word on falling (rule BAT-10).
      if (row.coarse) return "can't tell";
      return row.learning ? "learning" : "not falling";
    };
    const problemTable = el("div", { class: "scroll" }, el("table", { "data-shares": "battery", "data-base": BATTERY_BASE },
      el("thead", {}, el("tr", {},
        this._sortHead(this._batterySort, "DEVICE", "name", again),
        this._sortHead(this._batterySort, "TYPE", "type", again),
        this._sortHead(this._batterySort, "STATE", "state", again),
        this._sortHead(this._batterySort, "LEVEL", "level", again, "num"),
        this._sortHead(this._batterySort, "VOLTAGE", "volts", again, "num"),
        el("th", {}, "CELL"),
        // Simple leaves out the four weeks (rule DASH-04).
        simpleView ? null : el("th", { class: "num" }, "4 WEEKS"),
        this._sortHead(this._batterySort, "SINCE", "since", again),
        el("th", {}, "TIME LEFT"))),
      el("tbody", {}, ...(problemRows.length ? problemRows.map((row) => el("tr", {},
        el("td", {}, this._nameLink(row.name, row.device_id)),
        el("td", {}, this._typeLink(row.type, row.device_id, pick)),
        el("td", { style: row.state === "volts" ? "color:var(--warning-color, #ff9800)" : "color:var(--error-color, #db4437)" },
          stateWords(row), row.swing ? el("div", { class: "small" }, "Its readings swing widely") : ""),
        el("td", { class: "num" }, ...levelWithToday(row.level, row.today)),
        voltsCell(row),
        el("td", {}, cellWords(row)),
        simpleView ? null : el("td", { class: "num" }, fourWeeks(row)),
        el("td", {}, row.since ? moment(row.since) : ""),
        // A falling voltage has no time left until there is data to
        // forecast from (rule BAT-03); a low cell reads "empty" once its
        // device has stopped reporting for two days, nothing while it is
        // unavailable for less, its empty in once it is measurably falling,
        // 0% readings included, "can't tell" where it reports in large
        // steps, "learning" under four weeks, and "not falling" otherwise
        // (rule BAT-13).
        el("td", {}, lowLeft(row)))) : [el("tr", {},
        el("td", { colspan: "9", class: "muted" }, this._batteryFilter === "all" ? "No battery has a problem." : "None."))]))));
    // How to read the table, in the author's words (rule BAT-18).
    const howTo = el("p", { class: "small", style: "margin:0;line-height:1.5" },
      "How to read this table. ", el("strong", {}, "Crossed the threshold:"),
      " a battery's percentage reached its type's threshold. It stays here until the battery is replaced or recharged, "
      + "since a tired cell climbs back a few points at rest and falls again. ",
      el("strong", {}, "Voltage falling:"),
      " a 3 V lithium cell has dropped under 2.9 V. For most of its life, a 3 V lithium cell can deliver a steady 3.0 V, then drops quickly, "
      + "and Energizer says it is fully discharged at 2.0 V. When a 3 V lithium cell's voltage falls below 2.9 V, it is near its end, "
      + "whatever its percentage shows. ", el("strong", {}, "Falling, speeding up:"),
      " the smoothed line fell at least half as fast again over the last two weeks as over the last four, as a battery near its end does. ",
      el("strong", {}, "Falling:"),
      " the smoothed line falls at least half a point a week. ", el("strong", {}, "Its readings swing widely:"),
      " the readings stray far from the smoothed line, further than eight weeks ago. A battery near its end holds its charge at rest "
      + "but sags each time the device is active. A battery is judged, and given a time left, only at or under three times its type's threshold.");
    // A cell not judged says why, in its own type's number: it is above
    // three times its threshold (rule BAT-18).
    const OTHER_WORDS = { steady: "Falling", holding: "Stable", not_judged: "Not judged" };
    const otherReading = (row) => (row.state === "not_judged" && typeof row.ceiling === "number"
      ? `Above ${levelText(row.ceiling)}` : row.words || OTHER_WORDS[row.state] || "");
    // TIME LEFT only when a cell has one: a cell above its threshold and
    // not falling needs none (rule BAT-18).
    const anyLeft = steadyAll.some((row) => row.left);
    const steadySort = simpleView && ["days", "steps"].includes(this._steadySort.key) ? {} : this._steadySort;
    const steadyRows = this._sortRows(steadyAll, steadySort, { name: byName, type: byType,
      level: (row) => row.level, month: (row) => row.month_drop || 0, days: (row) => row.days || 0,
      steps: (row) => row.steps || "", reading: (row) => row.state || "" });
    const steady = el("div", { class: "scroll" }, el("table", { "data-shares": "battery", "data-base": BATTERY_BASE },
      el("thead", {}, el("tr", {},
        this._sortHead(this._steadySort, "DEVICE", "name", again),
        this._sortHead(this._steadySort, "TYPE", "type", again),
        this._sortHead(this._steadySort, "LEVEL", "level", again, "num"),
        el("th", { class: "num" }, "VOLTAGE"),
        this._sortHead(this._steadySort, "4 WEEKS", "month", again, "num"),
        this._sortHead(this._steadySort, "READING", "reading", again),
        anyLeft ? el("th", {}, "TIME LEFT") : null,
        // Simple leaves out how well each cell is measured (rule DASH-04).
        simpleView ? null : this._sortHead(this._steadySort, "DAYS RECORDED", "days", again, "num"),
        simpleView ? null : this._sortHead(this._steadySort, "STEPS", "steps", again),
        el("th", {}, "CELL"),
        simpleView ? null : el("th", { class: "num" }, "MODEL, A WEEK"))),
      el("tbody", {}, ...steadyRows.map((row) => el("tr", {},
        el("td", {}, this._nameLink(row.name, row.device_id)),
        el("td", {}, this._typeLink(row.type, row.device_id, pick)),
        el("td", { class: "num" }, ...levelWithToday(row.level, row.today)),
        voltsCell(row),
        el("td", { class: "num" }, fourWeeks(row)),
        el("td", {}, otherReading(row)),
        anyLeft ? el("td", {}, row.left || "") : null,
        simpleView ? null : el("td", { class: "num" }, String(row.days ?? (row.weeks || []).length * 7)),
        // How the cell reports (rule BAT-09): a coarse cell that is falling
        // sits here with no forecast, and this says why.
        simpleView ? null : el("td", {}, row.steps || ""),
        // The battery it takes, as its Power row says it, lithium named
        // (rule BAT-16); "Not Set" when nobody has said, which opens the
        // way to set it in place, for the whole model (rule DASH-04).
        el("td", {}, cellWords(row)),
        // How fast the others of its model fall (rule BAT-16).
        simpleView ? null : el("td", { class: "num" }, modelPaceRange(row.model_pace) || "\u2013"))))));
    // Batteries to Watch, soonest first: no alert, but the time to buy the
    // battery (rule BAT-14). Nothing at all with none.
    const watchRows = [...watchAll].sort((x, y) => (x.days_left ?? Infinity) - (y.days_left ?? Infinity) || (x.level ?? 0) - (y.level ?? 0));
    const watchPart = watchRows.length ? [
      el("h3", { class: "section" }, "Batteries to Watch"),
      el("p", { class: "small", style: "margin:0;line-height:1.5" },
        watchRows.length === 1
          ? "This battery is falling at a steady pace and may run low soon. Device Sentinel does not alert you about it yet."
          : "These batteries are falling at a steady pace and may run low soon. Device Sentinel does not alert you about them yet."),
      el("div", { class: "scroll" }, el("table", { "data-shares": "battery", "data-base": BATTERY_BASE },
        el("thead", {}, el("tr", {}, el("th", {}, "DEVICE"), el("th", {}, "TYPE"), el("th", { class: "num" }, "LEVEL"),
          el("th", {}, "TIME LEFT"), el("th", {}, "CELL"), el("th", { class: "num" }, "4 WEEKS"))),
        el("tbody", {}, ...watchRows.map((row) => el("tr", {},
          el("td", {}, this._nameLink(row.name, row.device_id)),
          el("td", {}, this._typeLink(row.type, row.device_id, pick)),
          el("td", { class: "num" }, ...levelWithToday(row.level, row.today)),
          el("td", {}, row.left || ""),
          el("td", {}, cellWords(row)),
          el("td", { class: "num" }, fourWeeks(row)))))))] : [];
    // Other Devices in a box across the page, shut until opened (rule BAT-18).
    this._otherCellsOpen = !!this._otherCellsOpen;
    const othersBox = el("div", { class: "otherbox" },
      el("div", { class: "otherhead" },
        el("span", { class: "othertitle" }, "Other Devices"),
        el("span", { class: "small muted" },
          steadyAll.length === 1 ? "1 device whose battery is not low"
            : `${steadyAll.length} devices whose batteries are not low`),
        el("button", { class: "chip", type: "button", "aria-expanded": String(this._otherCellsOpen),
          onclick: () => { this._otherCellsOpen = !this._otherCellsOpen; again(); } },
        this._otherCellsOpen ? "Hide" : "Show")),
      // A table's help sits above it, on every tab (rule DASH-04). One
      // line each, shown when its rows are there, so the MODEL, A WEEK
      // line never hides behind the lithium one.
      ...(this._otherCellsOpen ? [
        steadyAll.some((row) => row.lithium) ? el("p", { class: "small", style: "margin:10px 0 0;line-height:1.5" },
          "A 3 V lithium cell holds its level near full until close to its end, so its four weeks say little about how long it has left.") : null,
        !simpleView && steadyAll.some((row) => modelPaceRange(row.model_pace)) ? el("p", { class: "small", style: "margin:6px 0 0;line-height:1.5" },
          "MODEL, A WEEK is how many points the other devices of the same model lose a week, slowest to fastest: context, not this device's time left.") : null,
        !simpleView && steadyAll.some((row) => !row.cell) ? el("p", { class: "small", style: "margin:6px 0 0;line-height:1.5" },
          "Not Set: no battery type is known for the device. Press Not Set to choose it; one answer covers every device of the same model.") : null,
        steady,
      ].filter((part) => part) : []));
    // A raw sensor value is no level to act on: Advanced only (rule DASH-04).
    // A table's help sits above it, on every tab (rule DASH-04).
    const unreadable = unreadableRows.length && !simpleView
      ? el("div", {}, el("p", { class: "small", style: "margin:0 0 6px" },
        "These report a raw sensor value rather than a battery level, and are never called low. To take them out of these lists, "
        + "mute them for battery in Configure, Low Battery."),
      el("div", { class: "scroll" }, el("table", { "data-shares": "battery", "data-base": BATTERY_BASE },
        el("thead", {}, el("tr", {}, el("th", {}, "DEVICE"), el("th", {}, "TYPE"), el("th", { class: "num" }, "READING"))),
        el("tbody", {}, ...unreadableRows.map((row) => el("tr", {},
          el("td", {}, this._nameLink(row.name, row.device_id)),
          el("td", {}, this._typeLink(row.type, row.device_id, pick)),
          el("td", { class: "num" }, levelText(row.level))))))))
      : null;
    const cellTotal = modelRows.reduce((sum, row) => sum + row.cells, 0);
    // Empty parts are left out before the page is filled: the browser
    // writes a missing one as the word "null", and two read "nullnull".
    // The batteries Device Sentinel is asking about, first (rule BAT-06).
    const questions = this._batteryQuestions().map((q) => this._batteryQuestion(q, { card: true,
      after: async () => { await this._refresh(); } }));
    this._pane.replaceChildren(...[...questions, learnBox, summary,
      el("div", { class: "actrow" }, this._typePicker(types, chosen, pick)),
      this._typeShowing(chosen, pick),
      el("h3", { class: "section" }, "Devices by State of Charge"), bank,
      // A table's help sits above it, on every tab (rule DASH-04).
      el("h3", { class: "section" }, "Batteries With Problems"), howTo, chips, problemTable, ...watchPart,
      el("h3", { class: "section" }, "By Model ",
        el("span", { class: "small" }, modelRows.length
          ? `${modelRows.length} ${modelRows.length === 1 ? "model" : "models"}, ${cellTotal} ${cellTotal === 1 ? "device" : "devices"}${chosen ? "" : ", all of them"}`
          : "No models yet")),
      el("p", { class: "small", style: "margin:0;line-height:1.5" },
        "Which of your models eat batteries, and which do not. The rate is the middle of that model's devices: points lost a week over the last four weeks, from weekly averages. Mains-powered devices are absent: they report no battery."),
      el("div", { class: "scroll" }, modelTable),
      othersBox,
      unreadable ? el("h3", { class: "section" }, "Not a Percentage") : null, unreadable].filter((part) => part));
  }

  _paintSignalTrends() {
    const page = this._snapshot.signal;
    if (!page) {
      this._loadHeavy("signal");
      return;
    }
    this._signalSort = this._signalSort || { key: null, dir: 1 };
    this._signalFilter = this._signalFilter || "all";
    const again = () => this._paintSignalTrends();
    const scales = Object.entries(page.scales);
    const named = { lqi: "link quality", rssi: "RSSI" };
    const summary = el("p", { style: "margin:0;line-height:1.5" },
      `${page.devices.length} devices report a signal`
      + `${scales.length ? `: ${scales.map(([scale, count]) => `${count} as ${named[scale] || scale}`).join(", ")}` : ""}. `
      + `Over the last 14 days, ${page.counts.unsteady} had at least one bad day and ${page.counts.steady} had none.`
      + (scales.length > 1 ? " The scales are listed apart: a link quality of 180 and an RSSI of -60 cannot share an axis." : ""));
    // A device silent for a week has no signal this week to compare: it
    // is named here and left out below (rule SIG-12).
    const silent = page.silent || [];
    const silentNamed = silent.slice(0, 5).flatMap((row, index) => [index ? ", " : "", this._nameLink(row.name, row.device_id)]);
    const silentNote = silent.length ? el("p", { class: "small", style: "margin:8px 0 0;line-height:1.5" },
      `${silent.length} ${silent.length === 1 ? "device has" : "devices have"} sent no signal in the last 7 days and ${silent.length === 1 ? "is" : "are"} left out: `,
      ...silentNamed, silent.length > 5 ? ` and ${silent.length - 5} more.` : ".") : null;
    // The chips choose between kinds of signal, so a house with one kind
    // has none: "All 10" beside "RSSI 10" chose nothing (rule SIG-12).
    if (scales.length < 2) this._signalFilter = "all";
    // Where each link sits against its own normal.
    const filters = [["all", "All"], ...scales.map(([scale]) => [scale, named[scale] || scale])];
    const chips = scales.length < 2 ? null : el("div", { class: "chips" }, ...filters.map(([key, label]) => el("button", {
      class: "chip", type: "button", "aria-pressed": String(key === this._signalFilter),
      onclick: () => {
        this._signalFilter = key;
        again();
      },
    }, `${label} ${key === "all" ? page.devices.length : page.scales[key]}`)));
    const showing = page.devices.filter((row) => this._signalFilter === "all" || row.scale === this._signalFilter);
    // The two middles CHANGE is taken between: this week's and
    // the days before this week, so a row adds up. The second leaves
    // the last seven days out, which is why it is named Before This
    // Week (rule SIG-12).
    const weekOf = (row) => (row.week === undefined ? row.now : row.week);
    const usualOf = (row) => (row.usual === undefined ? row.normal : row.usual);
    // Each sign is taken from the number as shown, so nothing reads
    // "+0" or "-0.0" (rule SIG-12).
    const sign = (v) => {
      if (v === null || v === undefined) return "";
      const shown = Math.round(v) || 0;
      return `${shown > 0 ? "+" : ""}${shown}`;
    };
    // The SCALE column belongs to the house, not to the chip: a filter to
    // one scale keeps it, so the columns stay where the All view put them
    // (rule SIG-12).
    // Its variance: the number of its usual day-to-day swings this
    // week sits from its normal (rule SIG-12): "−11.5×".
    const swings = (v) => {
      if (v === null || v === undefined) return "";
      const shown = Number(v.toFixed(1)) || 0;
      return `${shown < 0 ? "\u2212" : shown > 0 ? "+" : ""}${Math.abs(shown).toFixed(1)}\u00d7`;
    };
    const mixed = scales.length > 1;
    const cap = 6;
    const chart = svg("svg", { viewBox: "0 0 1100 170", role: "img",
      "aria-label": "Each device's signal this week against its normal, as its variance" });
    chart.append(svg("line", { x1: 20, y1: 85, x2: 1080, y2: 85, stroke: "var(--divider-color)" }));
    const width = 1060 / Math.max(1, showing.length);
    showing.forEach((row, index) => {
      const z = Math.max(-cap, Math.min(cap, row.spreads || 0));
      const height = Math.abs(z) / cap * 70;
      // In the columns' own words, so the bar and its row agree (rule SIG-12).
      const words = `${row.name}: ${Math.round(weekOf(row))} this week against ${Math.round(usualOf(row))} before this week, `
        + `variance ${swings(row.spreads || 0)}`;
      const open = () => this._navigate(this._devicePath(row.device_id));
      // A thin bar is a small target, so the whole column is clickable
      // and the drawn bar sits on top of it.
      const column = svg("rect", {
        x: 20 + index * width, y: 15, width: Math.max(1, width), height: 140,
        fill: "transparent", role: "link", tabindex: 0, "aria-label": `${words}. Open its page.`,
        style: "cursor:pointer", onclick: open,
        onkeydown: (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            open();
          }
        },
      }, svg("title", {}, words));
      chart.append(svg("rect", {
        x: 20 + index * width, y: z >= 0 ? 85 - height : 85,
        width: Math.max(1, width - 1), height: Math.max(1, height),
        style: "pointer-events:none",
        fill: (row.spreads || 0) <= -2 ? "var(--error-color, #db4437)"
          : (row.spreads || 0) >= 2 ? "var(--success-color, #43a047)" : "var(--secondary-text-color)",
      }), column);
    });
    const below = showing.filter((row) => (row.spreads || 0) <= -2).length;
    const above = showing.filter((row) => (row.spreads || 0) >= 2).length;
    const middleChange = showing.length
      ? [...showing].map((row) => row.change).sort((a, b) => a - b)[Math.floor(showing.length / 2)]
      : 0;
    // The middle device against its own normal, in the words the table
    // uses (rule SIG-12).
    const middleWords = (change) => {
      const shown = Math.round(change || 0);
      if (!shown) return "The middle device sits at its normal.";
      const size = Math.abs(shown);
      return `The middle device is ${size} ${size === 1 ? "point" : "points"} ${shown > 0 ? "above" : "below"} its normal.`;
    };
    const chartNote = el("div", { class: "statusline small" },
      el("span", {}, "weaker than its normal"),
      el("span", {}, `${showing.length} ${showing.length === 1 ? "device" : "devices"}. This week ${below} ${below === 1 ? "is" : "are"} much weaker than usual and ${above} much stronger. `
        + middleWords(middleChange)),
      el("span", {}, "stronger"));
    // The two lists.
    // Link quality runs from 0 up, so a line below zero is off the
    // bottom of the scale: that device cannot have a bad day at its
    // present spread. RSSI is negative by nature and keeps its number.
    const lineWords = (row) => {
      if (row.line === null || row.line === undefined) return "";
      if (row.scale !== "rssi" && row.line < 0) return "below the scale";
      return String(Math.round(row.line));
    };
    const colour = (v) => ((v || 0) <= -2 ? "color:var(--error-color, #db4437)" : (v || 0) >= 2 ? "color:var(--success-color, #43a047)" : "");
    const pick = (wanted) => this._sortRows(
      showing.filter((row) => (wanted === "unsteady" ? row.bad_days : !row.bad_days)),
      this._signalSort,
      {
        name: (row) => row.name.toLowerCase(),
        now: (row) => weekOf(row) || 0,
        bad: (row) => row.bad_days,
        change: (row) => row.spreads || 0,
      },
    );
    // Both tables carry BAD DAYS, so their columns line up and they read
    // as one table split in two; in the steady one it reads 0, which is
    // why each device is there.
    const responseWords = (r) => {
      if (!r) return "";
      if (r.learning || r.usual_ms == null) return "learning";
      const usual = r.usual_ms < 1000 ? `${Math.round(r.usual_ms)} ms` : `${(r.usual_ms / 1000).toFixed(1)} s`;
      return `${usual}${r.missed ? `, ${r.missed} missed` : ""}${r.slow ? `, ${r.slow} slow` : ""}`;
    };
    const table = (rows) => {
      if (!rows.length) return el("p", { class: "muted", style: "margin:0" }, "None.");
      const head = el("tr", {},
        this._sortHead(this._signalSort, "DEVICE", "name", again),
        mixed ? el("th", {}, "SCALE") : null,
        // The column names of rule SIG-12, in capitals as every
        // column head on the dashboard is.
        // One normal (rule SIG-12): NORMAL is the typical reading of
        // the weeks before this one, the figure the change is taken
        // from; NORMAL LOW is the low end the bad-day threshold is drawn from.
        this._sortHead(this._signalSort, "THIS WEEK", "now", again, "num"),
        el("th", { class: "num" }, "NORMAL"),
        this._sortHead(this._signalSort, "CHANGE", "change", again, "num"),
        el("th", { class: "num" }, "VARIANCE"),
        el("th", { class: "num" }, "NORMAL LOW"),
        el("th", { class: "num" }, "BAD-DAY THRESHOLD"),
        this._sortHead(this._signalSort, "BAD DAYS", "bad", again, "num"),
        el("th", { class: "num" }, "READINGS A DAY"),
        // How fast it carries out a command, for a device whose commands
        // are measured (rule SIG-25).
        el("th", { class: "num" }, "RESPONSE"));
      const body = rows.map((row) => el("tr", {},
        el("td", {}, this._nameLink(row.name, row.device_id)),
        mixed ? el("td", {}, named[row.scale] || row.scale) : null,
        el("td", { class: "num" }, weekOf(row) === null ? "" : String(Math.round(weekOf(row)))),
        el("td", { class: "num" }, usualOf(row) === null ? "" : String(Math.round(usualOf(row)))),
        // The change as the two shown numbers give it, so the row adds up.
        el("td", { class: "num", style: colour(row.spreads) },
          weekOf(row) === null || usualOf(row) === null ? sign(row.change) : sign(Math.round(weekOf(row)) - Math.round(usualOf(row)))),
        el("td", { class: "num", style: colour(row.spreads) }, swings(row.spreads)),
        el("td", { class: "num" }, String(Math.round(row.normal))),
        // Red only on a device that had a bad day: on a steady one the
        // line is a number, not an alarm.
        el("td", { class: "num", style: row.bad_days ? "color:var(--error-color, #db4437)" : "" }, lineWords(row)),
        el("td", { class: "num" }, String(row.bad_days)),
        el("td", { class: "num" }, row.readings_a_day === null ? "" : String(Math.round(row.readings_a_day))),
        el("td", { class: "num", style: row.response && row.response.missed ? "color:var(--error-color, #db4437)" : "" }, responseWords(row.response))));
      return el("div", { class: "scroll" },
        el("table", {}, el("thead", {}, head), el("tbody", {}, ...body)));
    };
    // Two short columns: on a scale of its own, so DEVICES sits beside
    // DAY instead of across the page.
    // The last 30 days, older ones behind Show (rule SIG-12).
    const cutoff = new Date(Date.now() - 30 * 86400e3).toISOString().slice(0, 10);
    const recentBad = page.bad_days.filter((row) => row.day >= cutoff);
    const olderBad = page.bad_days.length - recentBad.length;
    const shownBad = this._badDaysAll ? page.bad_days : recentBad;
    const badMore = olderBad ? el("button", { class: "chip", type: "button",
      onclick: () => { this._badDaysAll = !this._badDaysAll; again(); } },
    this._badDaysAll ? "Hide older days" : `Show ${olderBad} older ${olderBad === 1 ? "day" : "days"}`) : null;
    const badDays = page.bad_days.length
      ? el("div", { class: "scroll" }, shownBad.length ? el("table", { "data-base": 12 },
        el("thead", {}, el("tr", {}, el("th", {}, "DAY"), el("th", { class: "num" }, "DEVICES"))),
        el("tbody", {}, ...shownBad.map((row) => el("tr", {},
          el("td", {}, moment(`${row.day}T12:00:00`).replace(/,[^,]*$/, "")),
          el("td", { class: "num" }, String(row.devices))))))
        : el("p", { class: "muted", style: "margin:0" }, "None in the last 30 days."), badMore)
      : el("p", { class: "muted", style: "margin:0" }, "No day had more than one device fall below its line.");
    const unsteady = pick("unsteady");
    const steady = pick("steady");
    // Devices with short drop-outs (rule SIG-17): worded as something
    // to check, because short drop-outs do not prove a weak link.
    const flapping = page.dropping_out || [];
    const dropping = flapping.length
      ? el("div", { class: "scroll" }, el("table", {},
          el("thead", {}, el("tr", {}, el("th", {}, "DEVICE"), el("th", { class: "num" }, "LAST 12 HOURS"),
            el("th", {}, "SINCE"), el("th", { class: "num" }, "SIGNAL"))),
          el("tbody", {}, ...flapping.map((row) => el("tr", {},
            el("td", {}, this._nameLink(row.name, row.device_id)),
            el("td", { class: "num" }, String(row.drops)),
            el("td", {}, row.since ? moment(row.since) : ""),
            el("td", { class: "num" }, row.signal === null || row.signal === undefined ? "" : String(Math.round(row.signal))))))))
      : el("p", { class: "muted", style: "margin:0" }, "No device has short drop-outs.");
    // Devices with a signal and too few days for a trend (rule SIG-18):
    // the day each one's trend starts. Until one device has its days,
    // the tab is a box saying when, the drop-outs, and this list.
    const learning = page.learning || [];
    const need = page.need || 21;
    const signalWords = (row) => {
      if (row.now === null || row.now === undefined) return "";
      const label = { lqi: "LQI", rssi: "RSSI" }[row.scale] || "";
      const value = Math.round(row.now);
      return `${label} ${value < 0 ? `\u2212${-value}` : value}`.trim();
    };
    // A device whose comparison started again says why (rule SIG-21).
    const restartedWords = (row) => {
      const r = row.restarted;
      if (!r || !r.since) return "";
      const day = this._learningDay(r.since, "short");
      return r.reason === "channel" && r.after ? `channel ${r.after} from ${day}` : `re-paired ${day}`;
    };
    const anyRestarted = learning.some((row) => row.restarted);
    const stillLearning = learning.length ? [
      el("h3", { class: "section" }, "Still Learning ",
        el("span", { class: "small" }, `${learning.length} ${learning.length === 1 ? "device" : "devices"}`)),
      el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {}, el("th", {}, "DEVICE"), el("th", { class: "num" }, "SIGNAL TODAY"),
          el("th", { class: "num" }, "DAYS RECORDED"), el("th", { class: "num" }, "TREND FROM"),
          anyRestarted ? el("th", {}, "STARTED AGAIN") : null)),
        el("tbody", {}, ...learning.map((row) => el("tr", {},
          el("td", {}, this._nameLink(row.name, row.device_id)),
          el("td", { class: "num" }, signalWords(row)),
          el("td", { class: "num" }, String(row.days)),
          el("td", { class: "num" }, this._learningDay(row.from, "short")),
          anyRestarted ? el("td", {}, restartedWords(row)) : null))))),
    ] : [];
    const dropParts = [
      el("h3", { class: "section" }, "Devices With Short Drop-Outs"),
      el("p", { class: "small", style: "margin:0;line-height:1.5" },
        "A device that went unavailable and came back on its own, each time within its Short Drop-Out Limit, twice in 12 hours. It stays listed until 12 hours pass with none. Check its signal and the router it connects through."),
      dropping];
    if (!page.devices.length && learning.length) {
      const most = Math.max(...learning.map((row) => row.days));
      const start = learning.reduce((a, b) => (b.from < a.from ? b : a)).from;
      this._pane.replaceChildren(
        this._learningBox("Signal trends start on ", start,
          [el("strong", {}, `${learning.length} ${learning.length === 1 ? "device reports" : "devices report"} a signal.`),
            ` Device Sentinel needs ${need} days of readings from each device to learn its own normal, so a weakening `
            + "link can be told apart from an ordinary bad day. Until then each device's signal is shown on its own "
            + "page, and short drop-outs are reported from the first day."],
          most, need),
        ...dropParts, ...stillLearning);
      return;
    }
    this._pane.replaceChildren(summary, ...(silentNote ? [silentNote] : []),
      ...dropParts,
      el("h3", { class: "section" }, "Days Several Devices Had a Bad Day"),
      el("p", { class: "small", style: "margin:0;line-height:1.5" },
        "One device having a bad day is its own business. Several on the same day usually means something happened to the mesh or the house."),
      badDays,
      el("h3", { class: "section" }, "How Each Link Compares With Its Normal"),
      el("p", { class: "small", style: "margin:0;line-height:1.5" },
        // The second figure leaves this week out, so "its whole
        // history" would not be true (rule SIG-12).
        "Each device's typical signal this week, beside its history. A large drop means its radio link has weakened this week."),
      chips, chart, chartNote,
      el("p", { class: "muted small", style: "margin:4px 0 0;line-height:1.5" },
        "Each device is compared with itself. Its usual swing is how far its signal normally moves from one day to the next. "
        + "VARIANCE is how many of those swings this week's signal sits from its normal. Red is 2 or more below, green 2 or more above."),
      el("h3", { class: "section" }, "Devices With Unsteady Signals ", el("span", { class: "small" }, `${unsteady.length} shown`)),
      table(unsteady),
      el("h3", { class: "section" }, "Devices With Steady Signals ", el("span", { class: "small" }, `${steady.length} shown`)),
      table(steady), ...stillLearning);
  }

  // A day from the server, written as the month and the day.
  _learningDay(iso, size = "long") {
    const [y, m, d] = String(iso || "").split("-").map(Number);
    if (!y || !m || !d) return "";
    return fmtDay(new Date(y, m - 1, d, 12), { month: size, local: true });
  }

  // The box at the top of a trend tab while it is still learning
  // (rules BAT-19, SIG-18): when the trends start, why there is a wait,
  // what works already, and how far along the house is.
  _learningBox(title, startIso, body, day, need) {
    const done = Math.max(0, Math.min(day, need));
    const left = need - done;
    return el("div", { class: "learnbox" },
      el("div", { class: "learntitle" }, title, el("strong", {}, this._learningDay(startIso))),
      el("div", { style: "line-height:1.5" }, ...body),
      el("div", { class: "learnbar" },
        el("div", { class: "statusline small" }, el("span", {}, `Day ${done} of ${need}`),
          el("span", {}, `${left} ${left === 1 ? "day" : "days"} to go`)),
        el("div", { class: "learntrack" }, el("div", { style: `width:${Math.round((done / need) * 100)}%` }))));
  }

  // Each Devices chip keeps its own Area, Label and Type choices, so going
  // back to a chip finds them as they were; a chip not chosen before
  // starts from the choices showing (rule DASH-12).
  _chooseDeviceChip(key) {
    if (key === this._deviceFilter) return;
    this._chipFinders = { ...(this._chipFinders || {}),
      [this._deviceFilter]: { area: this._deviceArea, label: this._deviceLabel, type: this._deviceType } };
    const kept = this._chipFinders[key];
    if (kept) {
      this._deviceArea = kept.area;
      this._deviceLabel = kept.label;
      this._deviceType = kept.type;
    }
    this._deviceFilter = key;
  }

  _paintDevices() {
    const all = this._snapshot.devices.rows;
    const simple = this._isSimple();
    // The devices Device Sentinel found and does not watch, for a reason
    // other than an exclusion, with their reason (rule DASH-12); and how
    // many watched devices share each watched device's name (rule DEV-01).
    const classRows = (this._snapshot.classification && this._snapshot.classification.rows) || [];
    const asideAll = classRows.filter((row) => !row.watched && !String(row.set_aside || "").startsWith("excluded"));
    // An excluded device keeps the type Device Sentinel knows for it
    // (rule DEV-12).
    const knownType = Object.fromEntries(classRows.filter((row) => row.type).map((row) => [row.device_id, row.type]));
    const excludedAll = (this._snapshot.devices.excluded || []).map((row) => ({ ...row, type: row.type || knownType[row.device_id] || null }));
    const copies = Object.fromEntries(classRows.filter((row) => row.copies > 1).map((row) => [row.device_id, row.copies]));
    // A hub, and a device judged by its hub, said beside Watched (rule STACK-10).
    const judged = Object.fromEntries(classRows.filter((row) => row.judged).map((row) => [row.device_id, row.judged]));
    const at = this._snapshot.at.getTime();
    // The Set aside chip is Advanced's; Simple opens on the watched devices.
    if (simple && this._deviceFilter === "aside") this._chooseDeviceChip("all");
    const counts = {
      all: all.length,
      problem: all.filter((row) => row.problem).length,
      muted: all.filter((row) => row.muted).length,
      excluded: excludedAll.length,
      aside: asideAll.length,
    };
    // Search, Area and Label narrow every chip's rows (rule DASH-12). A
    // chosen area or label nothing carries any longer goes back to All.
    const listed = { excluded: excludedAll, aside: asideAll }[this._deviceFilter] || all;
    const areas = [...new Set(listed.map((row) => row.area).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    const labels = [...new Set(listed.flatMap((row) => row.labels || []))].sort((a, b) => a.localeCompare(b));
    if (this._deviceArea && this._deviceArea !== NO_AREA && !areas.includes(this._deviceArea)) this._deviceArea = "";
    if (this._deviceLabel && !labels.includes(this._deviceLabel)) this._deviceLabel = "";
    const wanted = this._deviceSearch.trim().toLocaleLowerCase();
    const narrow = (list) => list.filter((row) =>
      (!wanted || String(row.name || "").toLocaleLowerCase().includes(wanted))
      && (!this._deviceArea || (this._deviceArea === NO_AREA ? !row.area : row.area === this._deviceArea))
      && (simple || !this._deviceLabel || (row.labels || []).includes(this._deviceLabel)));
    const finders = this._deviceFinders(areas, labels, listed);
    // The tab opens on Watched; Excluded and Set aside are chips of their
    // own, so a device not watched shows only when asked for (rule DASH-12).
    const chips = el("div", { class: "chips" }, ...DEVICE_FILTERS.filter(([key]) => !(simple && key === "aside")).map(([key, label]) =>
      el("button", {
        class: "chip", type: "button", "aria-pressed": String(key === this._deviceFilter),
        onclick: () => {
          this._chooseDeviceChip(key);
          this._paintDevices();
        },
      }, `${label} ${counts[key]}`)));
    let rows = narrow(listed).filter({
      all: () => true,
      problem: (row) => row.problem,
      muted: (row) => row.muted,
      excluded: () => true,
      aside: () => true,
    }[this._deviceFilter] || (() => true));
    // The Type filter (rule DEV-12), beside the chips: every type a
    // device on the chip has, then the ones not set.
    // A device not watched with no type reads Not Watched, and the
    // filter offers it under those words (rule DEV-12).
    const NOT_KNOWN = this._deviceFilter === "excluded" || this._deviceFilter === "aside" ? NOT_WATCHED : NOT_SET;
    const typeOf = (row) => row.type || "";
    // Sorted as people read, so an owner's "lamp" sits with the L's.
    const types = [...new Set(listed.map(typeOf).filter(Boolean))]
      .sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }) || (a < b ? -1 : a > b ? 1 : 0));
    // A chosen type no device has any longer goes back to All types,
    // Not Set included once every device has a type.
    if (this._deviceType && (this._deviceType === NOT_KNOWN ? listed.every((row) => typeOf(row)) : !types.includes(this._deviceType))) {
      this._deviceType = "";
    }
    if (this._deviceType) {
      rows = rows.filter((row) => (this._deviceType === NOT_KNOWN ? !typeOf(row) : typeOf(row) === this._deviceType));
    }
    // A network's counts open this tab on its devices (rule DASH-17).
    // Only a watched device is on a network, so the Excluded and Set
    // aside chips leave a network's filter aside.
    const onChipWatched = this._deviceFilter !== "excluded" && this._deviceFilter !== "aside";
    if (onChipWatched && this._deviceNetwork) rows = rows.filter((row) => (row.networks || []).includes(this._deviceNetwork));
    if (onChipWatched && this._deviceGroup) rows = rows.filter((row) => (row.groups || []).includes(this._deviceGroup));
    const pickType = (type) => { this._deviceType = type; this._paintDevices(); };
    const pickArea = (area) => { this._deviceArea = area; this._paintDevices(); };
    // A sort on a column Simple leaves out does not order Simple's rows.
    const sort = simple && this._deviceSort && ["area", "last", "window"].includes(this._deviceSort.key)
      ? null : this._deviceSort;
    if (sort) {
      const value = {
        name: (row) => String(row.name || "").toLowerCase(),
        type: (row) => (typeOf(row) || "\uffff").toLowerCase(),
        integration: (row) => String(row.integration_name || row.integration || "").toLowerCase(),
        area: (row) => (row.area || "\uffff").toLowerCase(),
        last: (row) => (row.last_activity ? new Date(row.last_activity).getTime() : 0),
        window: (row) => row.window || 0,
      }[sort.key];
      if (value) rows = [...rows].sort((a, b) => (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0) * sort.dir);
    }
    const header = (label, key, cls) => {
      const direction = sort && sort.key === key ? sort.dir : null;
      return el("th", cls ? { class: cls } : {}, el("button", {
        class: "sort", type: "button",
        "aria-sort": direction === 1 ? "ascending" : direction === -1 ? "descending" : "none",
        onclick: () => {
          this._deviceSort = { key, dir: direction === 1 ? -1 : 1 };
          this._paintDevices();
        },
      }, label));
    };
    const watching = this._deviceFilter !== "excluded" && this._deviceFilter !== "aside";
    // Simple has no Set aside chip, so its count and total leave them out.
    const total = all.length + excludedAll.length + (simple ? 0 : asideAll.length);
    // Simple leaves out AREA, LAST REPORT and WINDOW, and the label
    // filter; TYPE and its filter show in both (rule DASH-04).
    const summary = el("p", { style: "margin:0;line-height:1.5" },
      `Watching ${all.length} of ${total} devices. ${counts.problem} ${counts.problem === 1 ? "has" : "have"} a problem, `
      + `${counts.muted} ${counts.muted === 1 ? "is" : "are"} muted. `
      + (simple ? `${counts.excluded} ${counts.excluded === 1 ? "is" : "are"} excluded.`
        : `${counts.excluded} ${counts.excluded === 1 ? "is" : "are"} excluded and ${counts.aside} ${counts.aside === 1 ? "is" : "are"} set aside.`)
      + (simple || !watching ? "" : " Each device's window is how long it may stay quiet before it is called frozen, learned from its own rhythm."));
    // STANDING: watched, muted, excluded with its way back, or set aside
    // with its reason; and how many watched devices share its name
    // (rule DASH-12).
    const standing = (row) => {
      if (this._deviceFilter === "excluded") {
        // Information only: the way back is the integration's page or
        // the device's own (rule DASH-12).
        if (row.how === "integration") {
          return ["Excluded by its ", this._link("integration", this._integrationPath(row.integration)), "."];
        }
        return [`Excluded by you, ${row.page ? "history kept until midnight" : "history deleted"}.`];
      }
      if (this._deviceFilter === "aside") return [`Set aside: ${row.set_aside}`];
      const more = [judged[row.device_id] === "hub" ? "a hub" : judged[row.device_id] || "",
        copies[row.device_id] ? `${copies[row.device_id]} copies` : ""].filter(Boolean).join(", ");
      // A mute's own list holds commas and semicolons, so what follows it
      // starts a sentence of its own.
      // A device's own Mute everything reads plain "Muted"; a mute from
      // an integration, a label or a family names its source (rule MUTE-10).
      if (row.muted === "Global (device)") return [`Muted${more ? `, ${more}` : ""}`];
      if (row.muted) return [`Muted: ${row.muted}${more ? `. ${more[0].toUpperCase()}${more.slice(1)}` : ""}`];
      return [`Watched${more ? `, ${more}` : ""}`];
    };
    // A device not watched has no Device Sentinel page once its history
    // has gone, so its name opens Home Assistant's own.
    const nameLink = (row) => (!watching && !row.page
      ? this._link(row.name, `/config/devices/device/${encodeURIComponent(row.device_id)}`)
      : this._nameLink(row.name, row.device_id));
    const typeCell = (row) => (watching ? this._typeLink(row.type, row.device_id, pickType)
      : row.type ? row.type : el("span", { class: "muted" }, NOT_WATCHED));
    const table = el("table", { "data-shares": "devices" },
      el("thead", {}, el("tr", {},
        header("DEVICE", "name"), header("TYPE", "type"), simple ? null : header("AREA", "area"),
        header("INTEGRATION", "integration"), el("th", {}, "STANDING"), el("th", {}, "PROBLEM"),
        // LAST REPORT and WINDOW are a watched device's; on the other
        // chips they are blank, so they do not sort.
        ...(simple ? [] : watching ? [header("LAST REPORT", "last"), header("WINDOW", "window", "num")]
          : [el("th", {}, "LAST REPORT"), el("th", { class: "num" }, "WINDOW")]))),
      el("tbody", {}, ...rows.map((row) => el("tr", {},
        el("td", {}, nameLink(row)),
        el("td", {}, typeCell(row)),
        simple ? null : el("td", {}, this._areaWords(row.area, row.device_id, pickArea)),
        el("td", {}, this._link(row.integration_name || row.integration, this._integrationPath(row.integration))),
        el("td", watching && !row.muted ? {} : { class: "muted" }, ...standing(row)),
        el("td", {}, row.problem ? `${row.problem}${row.acknowledged ? ", acknowledged" : ""}` : ""),
        ...(simple ? [] : [
          el("td", {}, watching ? ago(row.last_activity, at) : ""),
          el("td", { class: "num" }, !watching ? "" : row.judged_by ? this._judgedByWords(row.judged_by)
            : row.window ? span(row.window) : row.window_learning ? el("span", { class: "muted" }, "learning") : "")])))));
    // The order a device page's Previous and Next follow: the rows shown
    // that have a page here.
    this._keepList(TAB_SLUG.Devices, rows.filter((row) => watching || row.page).map((row) => row.device_id));
    const typeFilter = el("select", { class: "actinput", "aria-label": "Show one type",
      onchange: (ev) => { this._deviceType = ev.target.value; this._paintDevices(); } },
      el("option", { value: "", ...(!this._deviceType ? { selected: "" } : {}) }, "All types"),
      ...[...types, NOT_KNOWN].map((type) => el("option", { value: type, ...(this._deviceType === type ? { selected: "" } : {}) },
        `${type} ${type === NOT_KNOWN ? listed.filter((row) => !typeOf(row)).length : listed.filter((row) => typeOf(row) === type).length}`)));
    // The key to the reasons, the same words as classification.md's. An
    // excluded row says which exclusion in its own STANDING, so the
    // Excluded chip's key is the one line on its history.
    const meanings = ((this._snapshot.classification && this._snapshot.classification.set_aside_meanings) || [])
      .filter(([reason]) => reason !== "excluded");
    const key = this._deviceFilter === "aside" && meanings.length ? el("div", { class: "muted small", style: "line-height:1.5" },
      el("p", { style: "margin:0 0 4px" }, "Set aside, by reason:"),
      ...meanings.map(([reason, meaning]) => el("p", { style: "margin:0" }, el("strong", {}, reason), `: ${meaning}`)))
      : this._deviceFilter === "excluded" ? el("p", { class: "muted small", style: "margin:0;line-height:1.5" },
        "Device Sentinel does not watch an excluded device, and deletes its history at the midnight after it is excluded. "
        + "To take one back, open its integration's page, or for a device excluded on its own, its page or Exclusions and Muting in Device Sentinel's settings.") : null;
    this._pane.replaceChildren(...[summary, el("div", { class: "actrow" }, chips, typeFilter), finders,
      this._typeShowing(this._deviceType, pickType), watching ? this._networkShowing() : null,
      rows.length || !listed.length ? el("div", { class: "scroll" }, table)
        : el("p", { class: "muted", style: "margin:0" }, "No device matches."),
      key].filter((part) => part));
    this._keepSearchFocus();
  }

  // The Devices tab's search box and its Area and Label filters
  // (rule DASH-12), shared by the watched and excluded lists.
  _deviceFinders(areas, labels, listed) {
    const search = el("input", {
      class: "actinput devsearch", type: "search", placeholder: "Search by name", "aria-label": "Search by name",
      value: this._deviceSearch,
      oninput: (ev) => {
        this._deviceSearch = ev.target.value;
        this._searchFocus = { start: ev.target.selectionStart, end: ev.target.selectionEnd };
        this._paintDevices();
      },
    });
    search.value = this._deviceSearch;
    const count = (test) => listed.filter(test).length;
    const area = el("select", { class: "actinput", "aria-label": "Show one area",
      onchange: (ev) => { this._deviceArea = ev.target.value; this._paintDevices(); } },
      el("option", { value: "", ...(!this._deviceArea ? { selected: "" } : {}) }, "All areas"),
      ...areas.map((name) => el("option", { value: name, ...(this._deviceArea === name ? { selected: "" } : {}) },
        `${name} ${count((row) => row.area === name)}`)),
      el("option", { value: NO_AREA, ...(this._deviceArea === NO_AREA ? { selected: "" } : {}) },
        `${NOT_SET} ${count((row) => !row.area)}`));
    const label = el("select", { class: "actinput", "aria-label": "Show one label",
      onchange: (ev) => { this._deviceLabel = ev.target.value; this._paintDevices(); } },
      el("option", { value: "", ...(!this._deviceLabel ? { selected: "" } : {}) }, "All labels"),
      ...labels.map((name) => el("option", { value: name, ...(this._deviceLabel === name ? { selected: "" } : {}) },
        `${name} ${count((row) => (row.labels || []).includes(name))}`)));
    // Labels mute in Advanced only, so Simple has no label filter
    // (rule DASH-04).
    return el("div", { class: "actrow" }, search, area, this._isSimple() ? null : label);
  }

  // Typing repaints the tab, so the search box takes its focus and
  // cursor back each time (rule DASH-12).
  _keepSearchFocus() {
    if (!this._searchFocus) return;
    const box = this._pane.querySelector("input.devsearch");
    const { start, end } = this._searchFocus;
    this._searchFocus = null;
    if (!box) return;
    box.focus();
    try { box.setSelectionRange(start, end); } catch (err) { /* a search box that cannot take a range keeps its focus */ }
  }

  _paintReadings() {
    // Each group's current value, with when it changed (rule DASH-08): the
    // first of the device's sensors of that kind that Home Assistant
    // can read. Repainted the moment Home Assistant reports a change.
    const page = this._page;
    const cells = this._readingCells;
    if (!cells || !page || page.error) return;
    for (const [kind, cell] of Object.entries(cells)) {
      let shown = null;
      for (const reading of (page.readings || []).filter((r) => r.kind === kind)) {
        const state = this._hass && this._hass.states ? this._hass.states[reading.entity_id] : null;
        // A reading Home Assistant cannot give is not a reading
        // (rules BAT-02, SIG-04): the second signal entity of a ZHA device often
        // reads unknown.
        if (!state || state.state === "unknown" || state.state === "unavailable") continue;
        let value = state.state;
        if (kind === "battery" && reading.raw_scale && !Number.isNaN(Number(value))) {
          // A sensor on Zigbee's raw 0 to 200 scale (rule BAT-02): the
          // percentage Device Sentinel reads from it, because "182%"
          // reads as a broken cell and the raw number helps nobody.
          value = levelText(Number(value) / 2);
        } else if (state.attributes && state.attributes.unit_of_measurement && !Number.isNaN(Number(value))) {
          const unit = state.attributes.unit_of_measurement;
          // Zigbee2MQTT's "lqi" is link quality, the words the rest of
          // the dashboard uses (rule SIG-02).
          value = kind === "battery" && unit === "%"
            ? levelText(Number(value))
            : `${value}${unit === "%" ? "%" : ` ${String(unit).toLowerCase() === "lqi" ? "link quality" : unit}`}`;
        }
        if (kind === "last_seen" && !Number.isNaN(Date.parse(state.state))) {
          value = fmtWhen(new Date(state.state));
        }
        // Home Assistant stamps an entity as changed when a retained
        // message is replayed at a restart (rule WATCH-12), so a value is
        // dated from the device's own last report when that is older.
        const stampedAt = state.last_changed ? new Date(state.last_changed).getTime() : NaN;
        // A time Home Assistant gave that cannot be read: no "changed"
        // at all rather than one that says nothing.
        const stamped = Number.isFinite(stampedAt) ? stampedAt : null;
        const heard = page.status && page.status.last_activity ? new Date(page.status.last_activity).getTime() : null;
        const changed = stamped === null ? ""
          : heard !== null && heard < stamped - 1000
            ? `last heard ${ago(page.status.last_activity, Date.now())}`
            : `changed ${ago(state.last_changed, Date.now())}`;
        shown = [el("span", { class: "readingvalue" }, value), " ", el("span", { class: "small" }, changed)];
        break;
      }
      // A device with no Last seen sensor, or none Home Assistant can
      // read, shows when Device Sentinel last heard it (rule DASH-08):
      // most Matter, Z-Wave and ESPHome devices have no such sensor.
      if (!shown && kind === "last_seen" && page.status && page.status.last_activity
          && Number.isFinite(new Date(page.status.last_activity).getTime())) {
        shown = [el("span", { class: "readingvalue" },
          fmtWhen(new Date(page.status.last_activity))),
          " ", el("span", { class: "small" }, `heard by Device Sentinel ${ago(page.status.last_activity, Date.now())}`)];
      }
      cell.replaceChildren(...(shown || [el("span", { class: "muted" }, kind === "last_seen" ? "none" : "no reading")]));
    }
  }

  // An entity's own Home Assistant dialog, with its history and settings.
  _moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  // The list a device page steps through: the one it was opened
  // from, in the order it was shown, or the Devices tab's own order.
  _navList() {
    const rows = this._snapshot && this._snapshot.devices ? this._snapshot.devices.rows : [];
    // Every device the house still has, set aside and excluded ones
    // included: a list may name them, and only a removed one is skipped.
    const snap = this._snapshot || {};
    const known = new Set([...rows, ...((snap.devices && snap.devices.excluded) || []),
      ...((snap.classification && snap.classification.rows) || [])]
      .map((row) => row && row.device_id).filter(Boolean));
    const kept = this._lists && this._lists[this._from || ""];
    // A device removed since the list was drawn is stepped over, never
    // offered; the page itself stays in the list it came from.
    if (kept && this._view && kept.includes(this._view.id)) {
      return kept.filter((id) => id === this._view.id || known.has(id));
    }
    // Opened from another page whose list is gone, as after a reload,
    // it steps nowhere rather than into devices that page never showed.
    if (this._from && this._from !== TAB_SLUG.Devices && this._view) return [this._view.id];
    return rows.map((row) => row.device_id);
  }

  _prevNext() {
    if (!this._view || this._view.kind !== "device") return null;
    const ids = this._navList();
    const at = ids.indexOf(this._view.id);
    if (at < 0) return null;
    const names = {};
    for (const row of (this._snapshot && this._snapshot.devices ? this._snapshot.devices.rows : [])) names[row.device_id] = row.name;
    const own = this._from ? `?from=${encodeURIComponent(this._from)}` : "";
    const step = (id, text) => id
      ? el("a", { href: `${this._base}/device/${encodeURIComponent(id)}${own}`, title: names[id] || "",
        onclick: (ev) => { ev.preventDefault(); this._navigate(`${this._base}/device/${encodeURIComponent(id)}${own}`); } }, text)
      : el("span", { class: "muted" }, text);
    return el("span", { class: "prevnext" }, step(ids[at - 1], "\u2039 Previous"), el("span", { class: "muted" }, " \u00b7 "),
      step(ids[at + 1], "Next \u203a"));
  }


  // The device page's actions (rule DASH-09). One edit at a time, tied to its
  // device, so another device's page never shows a half-finished edit.
  _edit(device_id) {
    const e = this._devEdit;
    return e && e.device === device_id ? e : null;
  }

  _editMark(label, onclick) {
    const icon = svg("svg", { width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" });
    icon.append(svg("path", { d: "M4 20h4L19 9l-4-4L4 16z" }), svg("path", { d: "M13.5 6.5l4 4" }));
    return el("button", { class: "edit", type: "button", "aria-label": label, onclick }, icon);
  }

  // The Z-Wave status row (rule STACK-05): what Z-Wave says of the node,
  // or that its sensor is switched off, with its own Turn it on.
  // Simple says it is switched off and offers no button: the
  // Recommendations card turns it on (rule DASH-04).
  _nodeStatusCell(who, acts) {
    const WORDS = { alive: "alive", asleep: "asleep", awake: "awake", dead: "dead", unknown: "not known yet" };
    if (who.node_status === "off") {
      return el("div", { class: "actcol" },
        el("span", {}, "switched off"),
        acts && !this._isSimple() ? el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
          onclick: () => this._deviceAct({ type: "device_sentinel/device_turn_on", device_id: who.device_id, kind: "node_status" }, "nodestatus") },
          "Turn it on")) : null,
        this._actNote("nodestatus"));
    }
    // Any other reading, such as "unavailable" after a reload, is not a
    // status of the node (rule STACK-05).
    const word = WORDS[who.node_status] || "not known yet";
    return el("span", who.node_status === "dead" ? { style: "color:var(--error-color, #db4437)" } : {}, word);
  }

  // A Battery or Signal sensor switched off, with the button that
  // switches on this device's own sensor of that kind (rule DASH-09).
  // Simple says it is
  // switched off and offers no button: its Recommendations card turns
  // it on (rule DASH-04).
  _switchedOffCell(who, kind, row) {
    return el("div", { class: "actcol" },
      el("span", {}, "switched off"),
      this._isSimple() ? null : el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
        onclick: () => this._deviceAct({ type: "device_sentinel/device_turn_on", device_id: who.device_id, kind }, row) },
        "Turn it on")),
      this._actNote(row));
  }

  _actNote(row) {
    const e = this._edit(this._page && this._page.identity && this._page.identity.device_id);
    if (!e || e.errorRow !== row || !e.error) return null;
    return el("div", { class: "actnote refused", role: "alert" }, e.error);
  }

  // One action: on success the edit closes and the dashboard is fetched
  // afresh, the page and every tab with it, so a rename, a mute or a new
  // area shows on the Devices tab and the Problem List without pressing
  // Refresh (rule DASH-11); a refusal keeps the row's old value and
  // says why under it.
  async _deviceAct(message, row) {
    const device = message.device_id;
    // A sensor turned on, a power answer or a type set here says it
    // came from the device page; the Recommendations cards send their
    // own source, so the log says where each was done (rules BRIEF-07,
    // DEV-07).
    if (PAGE_SOURCED.has(message.type)) message = { ...message, source: "device_page" };
    try {
      await this._call(message);
      this._devEdit = null;
      await this._refresh();
    } catch (err) {
      const base = this._edit(device) || { device, row };
      if (err && err.code === "name_in_use") {
        // Kept, so "Move anyway" can send the same act with a yes
        // (rule DASH-10).
        this._devEdit = { ...base, row, clash: err.message, error: null, pending: message };
      } else {
        this._devEdit = { ...base, row, errorRow: row, clash: null,
          error: (err && err.message) || "Home Assistant refused the change." };
      }
    }
    this._paintDevicePage();
  }

  async _openPicker(who, row) {
    try {
      this._choices = await this._call({ type: "device_sentinel/device_choices" });
      this._devEdit = { device: who.device_id, row };
    } catch (err) {
      this._devEdit = { device: who.device_id, row: null, errorRow: row,
        error: (err && err.message) || "Home Assistant's list could not be read." };
    }
    this._paintDevicePage();
  }

  // The Firmware row (rule DEV-15): the version now and when it was
  // first seen. The version opens its history where there is more to
  // show: an earlier version, or an update of what it reports through.
  _firmwareCell(firmware) {
    const history = Array.isArray(firmware.history) ? firmware.history : [];
    const last = history[history.length - 1];
    const dated = last && last.version === firmware.current;
    const more = history.length > (dated ? 1 : 0) || (this._page.updates || []).length;
    return el("span", {},
      more ? el("button", { class: "linkbtn", type: "button", title: "Show the firmware history",
        onclick: () => this._openFirmware() }, firmware.current) : firmware.current,
      dated && last.since ? `, first seen ${moment(last.since)}` : "");
  }

  // The firmware history (rule DEV-15), newest first: each version the
  // device has run, and each update of its coordinator, hub or
  // Zigbee2MQTT in between. Outside the page's own part, so a refresh
  // while it is open leaves it.
  _openFirmware() {
    const who = this._page.identity;
    const own = ((who.firmware || {}).history || []).map((row, i, all) => ({
      own: true, at: row.since, what: "This device", from: i ? all[i - 1].version : null, to: row.version, first: !i }));
    const others = (this._page.updates || []).filter((u) => !u.own && !u.kind).map((u) => ({ ...u, what: u.name }));
    const rows = own.concat(others).sort((a, b) => String(b.at || "").localeCompare(String(a.at || "")));
    this._closeDialog();
    const close = el("button", { class: "chip", type: "button", onclick: () => this._closeDialog() }, "Close");
    const dialog = el("dialog", { class: "history", "aria-label": `Firmware history of ${who.name}`,
      // A click outside the box closes it.
      onclick: (ev) => { if (ev.target === dialog) this._closeDialog(); },
      onclose: () => this._closeDialog() },
    el("div", { class: "historybox" },
      el("h3", { style: "margin:0" }, `Firmware History: ${who.name}`),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, !own.length
        ? "This device does not give its own version. These are the updates of its coordinator, hub or Zigbee2MQTT."
        : others.length ? "The versions this device has run, and the updates of its coordinator, hub or Zigbee2MQTT."
          : "The versions this device has run."),
      el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {}, ...["DATE", "WHAT", "VERSION", "BEFORE"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map((row) => el("tr", {},
          el("td", {}, row.at ? `${row.first ? "First seen " : ""}${moment(row.at)}` : "Not known"),
          el("td", {}, row.what), el("td", {}, row.to), el("td", {}, row.from || "")))))),
      el("div", {}, close)));
    this._dialog = dialog;
    this.shadowRoot.append(dialog);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    close.focus();
  }

  _closeDialog() {
    const dialog = this._dialog;
    this._dialog = null;
    if (dialog) dialog.remove();
  }

  // The Low at row (rule BAT-03): the device's own low battery line, set
  // with the pencil, or its type's line from the Low Battery settings.
  _lowAtCell(who) {
    const view = who.low_at;
    const e = this._edit(who.device_id);
    if (!e || e.row !== "low_at") {
      return el("div", { class: "actcol" }, el("div", { class: "actrow" },
        el("span", {}, lowAtWords(view)),
        this._editMark("Set this device's low battery line", () => {
          this._devEdit = { device: who.device_id, row: "low_at", value: String(view.percent) };
          this._paintDevicePage();
          const box = this._pane.querySelector("input.lowatinput");
          if (box) box.focus();
        })), this._actNote("low_at"));
    }
    const input = el("input", { class: "actinput lowatinput", type: "number", min: "1", max: "99", step: "1",
      inputmode: "numeric", "aria-label": "Low at, percent", value: e.value || "" });
    input.addEventListener("input", () => { e.value = input.value; });
    const save = (percent) => this._deviceAct(
      { type: "device_sentinel/device_low_at", device_id: who.device_id, percent }, "low_at");
    const typed = () => {
      const n = Number(input.value);
      return input.value.trim() !== "" && Number.isInteger(n) ? n : -1;
    };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") save(typed()); });
    return el("div", { class: "actcol" },
      el("div", { class: "actrow" }, input, el("span", {}, "%"),
        el("button", { class: "chip", type: "button", onclick: () => save(typed()) }, "Save"),
        view.own ? el("button", { class: "chip", type: "button", onclick: () => save(null) },
          `Use the ${BATTERY_GROUP_WORDS[view.group] || "type's"} line, ${view.type_line}%`) : null,
        el("button", { class: "chip", type: "button", onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Cancel")),
      el("div", { class: "small" }, "Decides this device only. Its battery is judged again at once."),
      this._actNote("low_at"));
  }

  // The Notes row (rule DEV-19): the person's own line about the
  // device, empty until they write one. Device Sentinel says nothing
  // about what goes in it.
  _noteCell(who) {
    const e = this._edit(who.device_id);
    if (!e || e.row !== "note") {
      return el("div", { class: "actcol" }, el("div", { class: "actrow" },
        who.note ? el("span", { class: "note" }, who.note) : null,
        this._editMark(who.note ? "Edit the note" : "Write a note", () => {
          this._devEdit = { device: who.device_id, row: "note", value: who.note || "" };
          this._paintDevicePage();
          const box = this._pane.querySelector("input.noteinput");
          if (box) box.focus();
        })), this._actNote("note"));
    }
    const input = el("input", { class: "actinput noteinput", type: "text", "aria-label": "Notes", maxlength: "500",
      value: e.value || "" });
    input.addEventListener("input", () => { e.value = input.value; });
    const save = (note) => this._deviceAct({ type: "device_sentinel/device_note", device_id: who.device_id, note }, "note");
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") save(input.value); });
    return el("div", { class: "actcol" },
      el("div", { class: "actrow" }, input,
        el("button", { class: "chip", type: "button", onclick: () => save(input.value) }, "Save"),
        who.note ? el("button", { class: "chip", type: "button", onclick: () => save("") }, "Clear") : null,
        el("button", { class: "chip", type: "button", onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Cancel")),
      this._actNote("note"));
  }

  _nameCell(who) {
    const acts = who.actions;
    const e = this._edit(who.device_id);
    if (!e || e.row !== "name") {
      return el("div", { class: "actcol" }, el("div", { class: "actrow" }, el("span", {}, who.name),
        this._editMark("Rename", () => {
          this._devEdit = { device: who.device_id, row: "name", value: acts.name_by_user || acts.integration_name || who.name };
          this._paintDevicePage();
        })), this._actNote("name"));
    }
    const input = el("input", { class: "actinput", type: "text", "aria-label": "Name", value: e.value || "" });
    input.addEventListener("input", () => { e.value = input.value; });
    const save = (confirm) => this._deviceAct(
      { type: "device_sentinel/device_rename", device_id: who.device_id, name: input.value, confirm }, "name");
    const parts = [el("div", { class: "actrow" }, input,
      el("button", { class: "chip", type: "button", onclick: () => save(false) }, "Save"),
      el("button", { class: "chip", type: "button", onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Cancel"))];
    if (e.clash) {
      parts.push(el("div", { class: "actnote ask", role: "alert" }, e.clash),
        el("div", { class: "actrow" },
          el("button", { class: "chip", type: "button", onclick: () => {
            this._devEdit = { ...e, clash: null };
            this._paintDevicePage();
            const again = this._pane.querySelector("input.actinput");
            if (again) { again.focus(); again.select(); }
          } }, "Change name"),
          el("button", { class: "chip", type: "button", onclick: () => save(true) }, "Save anyway")));
    }
    if (acts.name_by_user) {
      parts.push(el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
        onclick: () => this._deviceAct({ type: "device_sentinel/device_rename", device_id: who.device_id, name: "" }, "name") },
        `Reset to ${acts.integration_name || "the integration's name"}`)));
    }
    parts.push(this._actNote("name"));
    return el("div", { class: "actcol" }, ...parts);
  }

  // What powers the device (rule DEV-07). The library's icon is Battery
  // Notes' own, redrawn small (MIT, credited in the integration's
  // data folder), and opens its repository; the owner's is Device
  // Sentinel's shield. Each has a version for the dark theme.
  _powerIcon(power, deviceId) {
    const dark = !!(this._hass && this._hass.themes && this._hass.themes.darkMode);
    const icon = svg("svg", { width: 20, height: 20, viewBox: "0 0 24 24", "aria-hidden": "true" });
    if (power.source === "library") {
      const c = dark
        ? { body: "#64B5F6", edge: "#90CAF9", note: "#FFF59D", ink: "#1C1C1C" }
        : { body: "#4CA8F2", edge: "#1E88E5", note: "#FFF176", ink: "#212121" };
      const note = svg("g", { transform: "rotate(-11 12 9.5)" });
      note.append(svg("rect", { x: 6.6, y: 5.9, width: 10.8, height: 7.2, rx: 0.6, fill: c.note }),
        svg("path", { d: "M8.6 8.6 H15.4 M8.6 10.6 H14.2", stroke: c.ink, "stroke-width": 1.15, "stroke-linecap": "round" }));
      icon.append(
        svg("rect", { x: 8.5, y: 0.75, width: 7, height: 3, rx: 1, fill: c.body, stroke: c.edge, "stroke-width": 0.75 }),
        svg("rect", { x: 4.75, y: 2.75, width: 14.5, height: 20.5, rx: 2.5, fill: c.body, stroke: c.edge, "stroke-width": 0.75 }),
        note);
      const title = "From the Battery Notes library";
      return el("a", { class: "powericon", href: power.library_home, target: "_blank", rel: "noopener noreferrer",
        title, "aria-label": `${title}, opens its repository` }, icon);
    }
    if (power.source === "reported") {
      // The battery a Matter device names for itself (rule DEV-06): a
      // cell, drawn small.
      const ink = dark ? "#B0C4DE" : "#224A5E";
      icon.append(
        svg("rect", { x: 7, y: 4, width: 10, height: 17, rx: 1.6, fill: "none", stroke: ink, "stroke-width": 1.8 }),
        svg("path", { d: "M10 2.2 H14 M10 11 H14 M12 9 V13", fill: "none", stroke: ink, "stroke-width": 1.8, "stroke-linecap": "round" }));
      const title = `Reported by the device through ${power.reported_by || "Matter"}`;
      return el("span", { class: "powericon", title, role: "img", "aria-label": title }, icon);
    }
    if (power.source === "stack") {
      // Mains as the device's own Zigbee coordinator reports it (rule
      // DEV-06): a plug, drawn small.
      const ink = dark ? "#B0C4DE" : "#224A5E";
      icon.append(svg("path", { d: "M9 2 V7 M15 2 V7 M6 7 H18 V11 C18 14.3 15.3 17 12 17 C8.7 17 6 14.3 6 11 Z M12 17 V22",
        fill: "none", stroke: ink, "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round" }));
      const title = `Reported by ${power.reported_by || "its Zigbee coordinator"}`;
      return el("span", { class: "powericon", title, role: "img", "aria-label": title }, icon);
    }
    const c = dark ? { shield: "#B0C4DE", trace: "#1F3A4D" } : { shield: "#224A5E", trace: "#FFFFFF" };
    icon.append(
      svg("path", { d: "M12 2 L20 5 V11 C20 16.5 16.6 20.7 12 22 C7.4 20.7 4 16.5 4 11 V5 Z", fill: c.shield }),
      svg("path", { d: "M6.5 12.5 H9.4 L10.9 9.2 L13.1 15.6 L14.6 12.5 H17.5", fill: "none", stroke: c.trace,
        "stroke-width": 1.6, "stroke-linecap": "round", "stroke-linejoin": "round" }));
    // An answer set on another device of its model names that device,
    // as the line under the row does (rule DEV-07).
    const title = power.set_on && power.set_on !== deviceId
      ? `Entered on ${power.set_on_name || "another device"}` : "Entered on this page";
    return el("span", { class: "powericon", title, role: "img", "aria-label": title }, icon);
  }

  // A day as the dashboard writes one: Oct 18, 2026.
  _dayWords(iso) {
    // A day that is missing or not a date reads as unknown, never an
    // error that stops the tab (rule REC-14).
    const day = typeof iso === "string" && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00`) : null;
    if (!day || Number.isNaN(day.getTime())) return "an unknown day";
    return fmtDay(day, { year: true, local: true });
  }

  _batteryReplacedCell(who) {
    const view = who.battery_replaced;
    const acts = who.actions;
    const after = async (error) => {
      if (error) {
        this._devEdit = { device: who.device_id, row: null, errorRow: "batteryreplaced", error };
      } else {
        this._devEdit = null;
        await this._refresh();
      }
      this._paintDevicePage();
    };
    const e = this._edit(who.device_id);
    // With no replacement on record, when the device was first seen
    // (rule BAT-07): "Device first detected {day}. No battery
    // replacement yet."
    const firstSeen = view.first_seen
      ? `Device first detected ${fmtDay(new Date(`${view.first_seen}T12:00:00`), { month: "long", year: true, local: true })}. ${view.words.none}.`
      : null;
    const words = view.day ? this._dayWords(view.day) : (firstSeen || view.words.none);
    const shown = el("div", { class: "actrow" }, el("span", {}, words),
      view.how === "entered" ? el("span", { class: "muted small" }, "set by you") : null,
      acts ? this._editMark(`Change the day the battery was ${view.words.done}`, () => {
        this._devEdit = { device: who.device_id, row: "batteryreplaced" };
        this._paintDevicePage();
      }) : null);
    if (!acts || !e || e.row !== "batteryreplaced") {
      return el("div", { class: "actcol" }, shown, this._actNote("batteryreplaced"));
    }
    const day = el("input", { class: "actinput", type: "date", "aria-label": "The day the battery was changed",
      max: houseDay(new Date()), value: view.day || "" });
    return el("div", { class: "actcol" }, shown,
      el("div", { class: "actrow" }, day,
        el("button", { class: "chip", type: "button", onclick: () => day.value && this._deviceAct(
          { type: "device_sentinel/device_battery", device_id: who.device_id, action: "date", day: day.value }, "batteryreplaced") }, "Save"),
        el("button", { class: "chip", type: "button", onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Cancel")),
      this._actNote("batteryreplaced"));
  }

  _powerCell(who) {
    const power = who.power || { words: NOT_SET, source: null };
    const acts = who.actions;
    const e = this._edit(who.device_id);
    const openPower = () => {
      const entry = power.entry;
      const wired = power.wired || [power.mains, power.usb];
      const pick = entry ? (power.battery_choices.includes(entry.type) || wired.includes(entry.type)
        ? entry.type : power.other) : "";
      this._devEdit = { device: who.device_id, row: "power", choice: pick,
        quantity: (entry && entry.quantity) || 1, other: entry && pick === power.other ? entry.type : "" };
      this._paintDevicePage();
    };
    // Nothing known reads "Not Set", which opens the pencil's choices;
    // the pencil stays beside it (rule DASH-04).
    const words = power.source ? el("span", {}, power.words)
      : acts ? el("button", { class: "linkbtn", type: "button", onclick: openPower }, NOT_SET)
        : el("span", { class: "muted" }, NOT_SET);
    const shown = el("div", { class: "actrow" }, words,
      power.source ? this._powerIcon(power, who.device_id) : null,
      acts ? this._editMark("Change what powers this device", openPower) : null);
  // Where an owner's entry was set, and how many it covers (rule DEV-07).
    const elsewhere = power.source === "owner" && power.set_on && power.set_on !== who.device_id;
    const covers = power.source === "owner" && power.covers > 1;
    const whence = elsewhere || covers ? el("div", { class: "muted small powerwhence" },
      [elsewhere ? `set on ${power.set_on_name || "another device"}` : "set here",
        covers ? `covers ${power.covers} devices of this model` : null].filter(Boolean).join(", ")) : null;
    // UPS or Battery Backup, for this one device, offered while its power
    // is wired (rule DEV-20). Recorded only; it changes no judgment yet.
    const wiredNow = ["mains", "usb", "poe"].includes(power.kind);
    let backup = null;
    if (wiredNow && acts) {
      const box = el("input", { type: "checkbox", "aria-label": "UPS or Battery Backup", ...(power.backup_power ? { checked: "" } : {}) });
      box.addEventListener("change", () => this._deviceAct(
        { type: "device_sentinel/device_backup_power", device_id: who.device_id, on: box.checked }, "power"));
      backup = el("label", { class: "small" }, box, " UPS or Battery Backup");
    } else if (power.backup_power) {
      backup = el("div", { class: "small" }, "UPS or Battery Backup");
    }
    if (!acts || !e || e.row !== "power") {
      return el("div", { class: "actcol" }, shown, whence, backup, this._powerReport(who, e), this._actNote("power"));
    }
    const [qmin, qmax] = power.quantity || [1, 8];
    const isBattery = (choice) => choice && !(power.wired || [power.mains, power.usb]).includes(choice);
    const select = el("select", { class: "actinput", "aria-label": "What powers this device" },
      el("option", { value: "" }, "Choose…"),
      ...power.choices.map((choice) => el("option", { value: choice, ...(e.choice === choice ? { selected: "" } : {}) }, choice)));
    const quantity = el("select", { class: "actinput", "aria-label": "How many" },
      ...Array.from({ length: qmax - qmin + 1 }, (_, i) => qmin + i).map((n) =>
        el("option", { value: String(n), ...(Number(e.quantity) === n ? { selected: "" } : {}) }, `× ${n}`)));
    const other = el("input", { class: "actinput", type: "text", maxlength: "40", "aria-label": "Battery or power source",
      placeholder: "Battery or power source", value: e.other || "" });
    // Words typed under Other are a battery or a wired source (rule DEV-08).
    const how = this._otherHow("", e.how || (e.choice === power.other && power.entry ? (power.entry.kind === "battery" ? "battery" : "wired") : ""));
    const repaint = () => {
      const typed = select.value === power.other;
      quantity.style.display = isBattery(select.value) && (!typed || how.value === "battery") ? "" : "none";
      other.style.display = typed ? "" : "none";
      how.style.display = typed ? "" : "none";
    };
    how.addEventListener("change", () => { e.how = how.value; repaint(); });
    select.addEventListener("change", () => { e.choice = select.value; repaint(); });
    quantity.addEventListener("change", () => { e.quantity = Number(quantity.value); });
    other.addEventListener("input", () => { e.other = other.value; });
    repaint();
    const save = () => {
      if (!select.value) return;
      const message = { type: "device_sentinel/device_power", device_id: who.device_id, choice: select.value };
      if (isBattery(select.value)) message.quantity = Number(quantity.value);
      if (select.value === power.other) {
        if (!how.value) { e.errorRow = "power"; e.error = "Choose battery or wired."; this._paintDevicePage(); return; }
        message.other = other.value;
        message.wired = how.value === "wired";
        if (message.wired) delete message.quantity;
      }
      this._powerAct(message);
    };
    const parts = [el("div", { class: "actrow" }, select, other, how, quantity,
      el("button", { class: "chip", type: "button", onclick: save }, "Save"),
      el("button", { class: "chip", type: "button", onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Cancel"))];
    if (power.entry) {
      parts.push(el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
        onclick: () => this._powerAct({ type: "device_sentinel/device_power", device_id: who.device_id, choice: null }) },
        power.model_answer ? `Use the model's answer (${power.model_answer})`
          : power.library ? `Use the library (${power.library})` : "Use the library")));
    }
    parts.push(this._actNote("power"));
    return el("div", { class: "actcol" }, ...parts);
  }

  // The other devices Home Assistant shows for this hardware (rule WATCH-06):
  // the one Device Sentinel watches it through first, then the rest,
  // each with its integration and why it is not watched.
  _sameHardwareCell(who) {
    const same = who.same_hardware || { devices: [] };
    // Worded from each row's own state, so a page never says another
    // device is watched when this one is too.
    const mine = same.devices.find((row) => row.device_id === who.device_id);
    const others = same.devices.filter((row) => row.device_id !== who.device_id && row.watched);
    const lead = mine && mine.watched
      ? (others.length ? "Device Sentinel watches this device, and another device for the same hardware too."
        : "Device Sentinel watches this hardware through this device.")
      : others.length ? "Device Sentinel watches this hardware through another device."
        : "Device Sentinel watches none of these devices.";
    const why = (row) => (row.watched ? "watched"
      : row.set_aside === "clone" ? "a clone, not judged on its own"
        : row.set_aside ? `set aside: ${row.set_aside}` : "not watched");
    return el("div", { class: "actcol" },
      el("div", {}, lead),
      ...same.devices.filter((row) => row.device_id !== who.device_id).map((row) => el("div", { class: "muted small" },
        row.has_page === false ? (row.name || row.device_id) : this._link(row.name || row.device_id, this._devicePath(row.device_id)),
        ` (${row.integration || "unknown"}), ${why(row)}`)));
  }

  // What the device is (rule DEV-10): the owner's answer, else Device
  // Sentinel's own (a known model, a network role, its entities), else
  // "Not Set", which opens the pencil's choices; the pencil stays beside
  // it (rule DASH-04). Like the Power row, an answer covers the whole
  // model.
  _typeCell(who) {
    const kind = who.type || { words: null, source: null, choices: [], other: "Other" };
    const acts = who.actions;
    const e = this._edit(who.device_id);
    const open = () => {
      // The type shown now is chosen to start with, whoever gave it.
      const pick = kind.source === "owner"
        ? (kind.choices.includes(kind.words) ? kind.words : kind.other)
        : (kind.choices.includes(kind.words) ? kind.words : "");
      this._devEdit = { device: who.device_id, row: "type", choice: pick,
        other: kind.source === "owner" && pick === kind.other ? kind.words : "" };
      this._paintDevicePage();
    };
    const words = kind.words
      ? el("span", {}, kind.words)
      : acts
        ? el("button", { class: "linkbtn", type: "button", onclick: open }, NOT_SET)
        : el("span", { class: "muted" }, NOT_SET);
    const shown = el("div", { class: "actrow" }, words,
      // The hover names where the answer was entered, as the Power
      // row's does (rule DEV-07).
      kind.source === "owner" ? this._powerIcon({ source: "owner", set_on: kind.set_on, set_on_name: kind.set_on_name }, who.device_id) : null,
      acts ? this._editMark("Change what this device is", open) : null);
    const elsewhere = kind.source === "owner" && kind.set_on && kind.set_on !== who.device_id;
    const covers = kind.source === "owner" && kind.covers > 1;
    const whence = elsewhere || covers ? el("div", { class: "muted small powerwhence" },
      [elsewhere ? `set on ${kind.set_on_name || "another device"}` : "set here",
        covers ? `covers ${kind.covers} devices of this model` : null].filter(Boolean).join(", ")) : null;
    if (!acts || !e || e.row !== "type") {
      return el("div", { class: "actcol" }, shown, whence, this._actNote("type"));
    }
    const select = el("select", { class: "actinput", "aria-label": "What this device is" },
      el("option", { value: "" }, "Choose…"),
      ...kind.choices.map((choice) => el("option", { value: choice, ...(e.choice === choice ? { selected: "" } : {}) }, choice)));
    const other = el("input", { class: "actinput", type: "text", maxlength: "40",
      "aria-label": "Your own words for what this device is", placeholder: "What this device is", value: e.other || "" });
    // Save waits for a choice, so pressing it never does nothing.
    const saveButton = el("button", { class: "chip", type: "button", onclick: () => save() }, "Save");
    const repaint = () => {
      other.style.display = select.value === kind.other ? "" : "none";
      saveButton.disabled = !select.value;
    };
    select.addEventListener("change", () => { e.choice = select.value; repaint(); });
    other.addEventListener("input", () => { e.other = other.value; });
    repaint();
    const save = () => {
      if (!select.value) return;
      const message = { type: "device_sentinel/device_type", device_id: who.device_id, choice: select.value };
      if (select.value === kind.other) message.other = other.value;
      this._deviceAct(message, "type");
    };
    const parts = [el("div", { class: "actrow" }, select, other, saveButton,
      el("button", { class: "chip", type: "button", onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Cancel"))];
    if (kind.source === "owner") {
      parts.push(el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
        onclick: () => this._deviceAct({ type: "device_sentinel/device_type", device_id: who.device_id, choice: null }, "type") },
        kind.model_answer ? `Use the model's answer (${kind.model_answer})`
          : kind.auto && kind.auto_source && kind.auto_source !== "entities"
            ? `Use Device Sentinel's answer (${kind.auto})`
            : kind.auto ? `Use what its entities say (${kind.auto})` : "Use what its entities say")));
    }
    parts.push(this._actNote("type"));
    return el("div", { class: "actcol" }, ...parts);
  }

  // After a save, the page offers to send the entry to Battery Notes'
  // library: its New Device form, filled in, in a new tab. The owner
  // presses Submit there; the library's author reviews every entry.
  _powerReport(who, e) {
    const power = who.power || {};
    if (!power.report_url || !e || !e.saved) return null;
    return el("div", { class: "actrow" },
      el("span", { class: "muted" }, "Saved. Battery Notes' library does not list this yet."),
      el("a", { class: "chip", href: power.report_url, target: "_blank", rel: "noopener noreferrer",
        style: "display:inline-flex;align-items:center;text-decoration:none" }, "Send to Battery Notes"));
  }

  async _powerAct(message) {
    await this._deviceAct(message, "power");
    const fresh = this._page && this._page.identity;
    if (!this._devEdit && fresh && fresh.device_id === message.device_id && fresh.power && fresh.power.report_url) {
      this._devEdit = { device: message.device_id, row: "power-saved", saved: true };
      this._paintDevicePage();
    }
  }

  _areaCell(who) {
    const acts = who.actions;
    const e = this._edit(who.device_id);
    if (!e || e.row !== "area" || !this._choices) {
      const openArea = () => { this._areaClearAsk = null; this._openPicker(who, "area"); };
      return el("div", { class: "actcol" }, el("div", { class: "actrow" },
        who.area ? el("span", {}, who.area) : el("button", { class: "linkbtn", type: "button", onclick: openArea }, NOT_SET),
        // A child device in its parent's area says so (rule DEV-18).
        who.area && acts.area_from && !acts.area_id ? el("span", { class: "muted" }, `, from ${acts.area_from}`) : null,
        this._editMark("Change area", openArea)), this._actNote("area"));
    }
    const choose = (area_id) => this._deviceAct(
      { type: "device_sentinel/device_area", device_id: who.device_id, area_id }, "area");
    // Taking a device out of its area changes Home Assistant's own
    // dashboards, voice and area automations at once, so "No area"
    // asks first; choosing another area does not (rule DASH-10).
    const asking = this._areaClearAsk === who.device_id;
    const option = (id, name) => el("label", { class: "pick" },
      el("input", { type: "radio", name: "ds-area",
        ...((asking ? id === null : (acts.area_id || null) === id) ? { checked: "" } : {}),
        onchange: () => {
          // A child device's first choice puts it in its parent's area,
          // which takes it out of no area, so it does not ask (rule DEV-18).
          if (id === null && acts.area_id && !acts.area_from) {
            this._areaClearAsk = who.device_id;
            this._paintDevicePage();
            return;
          }
          this._areaClearAsk = null;
          choose(id);
        } }), name);
    const ask = asking ? el("div", { class: "actcol" },
      el("div", {}, `Remove ${who.name || "this device"} from ${who.area || "its area"} in Home Assistant?`),
      el("div", { class: "actrow" },
        el("button", { class: "chip", type: "button",
          onclick: () => { this._areaClearAsk = null; choose(null); } }, "Remove from area"),
        el("button", { class: "chip", type: "button",
          onclick: () => { this._areaClearAsk = null; this._paintDevicePage(); } }, "Keep its area"))) : null;
    // A move that leaves the device beside one of the same name asks
    // first, as a rename does (rules REC-04, DASH-10).
    const clash = e.clash ? el("div", { class: "actcol" },
      el("div", { class: "actnote ask", role: "alert" }, e.clash),
      el("div", { class: "actrow" },
        el("button", { class: "chip", type: "button",
          onclick: () => { this._devEdit = { ...e, clash: null, pending: null }; this._paintDevicePage(); } }, "Choose another area"),
        el("button", { class: "chip", type: "button",
          onclick: () => this._deviceAct({ ...e.pending, confirm: true }, "area") }, "Move anyway"))) : null;
    // Typing narrows the list of areas, and Enter chooses the first one
    // left (rule DASH-09).
    const areaRows = this._choices.areas.map((a) => ({ name: a.name, node: option(a.id, a.name) }));
    return el("div", { class: "actcol" },
      clash,
      this._pickSearch("Search areas", areaRows, (row) => row.node.querySelector("input").click()),
      el("fieldset", { style: "border:none;margin:0;padding:0" },
        el("legend", { class: "muted", style: "padding:0 0 4px" }, "Area"),
        // A child device with no area of its own is in its parent's, so
        // its "No area" keeps that, and choosing an area gives it one of
        // its own (rule DEV-18).
        option(null, acts.area_from ? `Same as ${acts.area_from}${acts.area_from_area ? ` (${acts.area_from_area})` : ""}` : "No area"), ask,
        ...areaRows.map((row) => row.node)),
      this._newNameRow("New area", "Create and move here",
        (name) => this._deviceAct({ type: "device_sentinel/device_new_area", device_id: who.device_id, name }, "area")),
      el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
        onclick: () => { this._devEdit = null; this._areaClearAsk = null; this._paintDevicePage(); } }, "Cancel")),
      this._actNote("area"));
  }

  // A search box over a long list of choices on the device page: typing
  // hides the choices whose names do not hold what is typed, and Enter
  // takes the first one left. A short list needs none. On a computer the
  // box is ready to type in as the list opens; on a touch screen it waits
  // for a tap, so the keyboard does not cover the list (rule DASH-09).
  _pickSearch(label, rows, take) {
    if (rows.length < PICK_SEARCH_FROM) return null;
    const input = el("input", { class: "actinput", type: "search", "aria-label": label, placeholder: label });
    const left = () => rows.filter((row) => row.node.style.display !== "none");
    input.addEventListener("input", () => {
      const typed = input.value.trim().toLowerCase();
      for (const row of rows) row.node.style.display = !typed || row.name.toLowerCase().includes(typed) ? "" : "none";
    });
    input.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      const first = left()[0];
      if (input.value.trim() && first) take(first);
    });
    const fine = typeof window.matchMedia === "function" && window.matchMedia("(pointer: fine)").matches;
    if (fine && typeof requestAnimationFrame === "function") requestAnimationFrame(() => { if (input.isConnected) input.focus(); });
    return el("div", { class: "actrow" }, input);
  }

  // A new area or label made from Device Sentinel's own picker, so a
  // person need not leave for Home Assistant's settings and come back
  // (rule DASH-09). A name Home Assistant already holds is used
  // as it is.
  _newNameRow(label, action, save) {
    const input = el("input", { class: "actinput", type: "text", "aria-label": label, placeholder: label });
    const go = () => { if (input.value.trim()) save(input.value); };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") go(); });
    return el("div", { class: "actrow" }, input,
      el("button", { class: "chip", type: "button", onclick: go }, action));
  }

  _labelsCell(who) {
    const acts = who.actions;
    const e = this._edit(who.device_id);
    const cross = () => {
      const icon = svg("svg", { width: 12, height: 12, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
        "stroke-width": 2.4, "stroke-linecap": "round", "aria-hidden": "true" });
      icon.append(svg("path", { d: "M6 6l12 12" }), svg("path", { d: "M18 6L6 18" }));
      return icon;
    };
    // A label that mutes this device is drawn lit; its × takes it off
    // this device and so lifts the mute here (rule MUTE-09).
    // Matched by id, so a name holding a comma or any other mark still
    // lights.
    const muting = new Set(Object.values(acts.mutes || {}).flatMap((m) =>
      (m && Array.isArray(m.labels) ? m.labels : [])));
    const chips = acts.labels.map((label) => el("span", { class: muting.has(label.id) ? "labelchip on" : "labelchip" }, label.name,
      label.meaning ? el("span", { class: "meaning" }, label.meaning) : null,
      el("button", { type: "button", "aria-label": `Remove the label ${label.name} from this device`,
        title: "Removes the label from this device in Home Assistant.",
        onclick: () => this._deviceAct({ type: "device_sentinel/device_label", device_id: who.device_id,
          label_id: label.id, add: false }, "labels") }, cross())));
    const parts = [el("div", { class: "actrow" }, ...chips,
      el("button", { class: "chip", type: "button", onclick: () => this._openPicker(who, "labels") }, "Add label"))];
    if (e && e.row === "labels" && this._choices) {
      const have = new Set(acts.labels.map((l) => l.id));
      const offer = this._choices.labels.filter((l) => !have.has(l.id));
      // Typing narrows the labels on offer, and Enter adds the first one
      // left (rule DASH-09).
      const labelRows = offer.map((l) => ({ name: l.name, node: el("div", { class: "actrow" },
        el("button", { class: "chip", type: "button",
          onclick: () => this._deviceAct({ type: "device_sentinel/device_label", device_id: who.device_id,
            label_id: l.id, add: true }, "labels") }, "Add"),
        el("span", {}, l.name), l.meaning ? el("span", { class: "muted" }, l.meaning) : null) }));
      parts.push(el("div", { class: "actcol" },
        this._pickSearch("Search labels", labelRows, (row) => row.node.querySelector("button").click()),
        ...labelRows.map((row) => row.node),
        this._newNameRow("New label", "Create and add",
          (name) => this._deviceAct({ type: "device_sentinel/device_new_label", device_id: who.device_id, name }, "labels")),
        el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
          onclick: () => { this._devEdit = null; this._paintDevicePage(); } }, "Done"))));
    }
    parts.push(this._actNote("labels"));
    return el("div", { class: "actcol" }, ...parts);
  }

  _mutedCell(who, hub) {
    const mutes = who.actions.mutes;
    // The device's own Mute everything covers its single mutes.
    const everything = Boolean(mutes.everything && mutes.everything.here);
    const toggle = (kind, words) => {
      const m = mutes[kind] || { on: false, here: false };
      // A button shows only the device's own mute, so every lit button
      // lifts its mute when pressed; a mute from a label, an
      // integration or a hub lights none of them and is named below
      // (rule MUTE-09). Mute everything set here lights the single
      // mutes it covers, held. Freeze and unavailable are each their
      // own (rule MUTE-06).
      const covered = kind !== "everything" && everything;
      const own = Boolean(m.here);
      const lit = own || covered;
      return el("button", { class: lit ? "chip on" : "chip", type: "button", "aria-pressed": String(lit),
        ...(covered && !own ? { "aria-disabled": "true", title: "Muted by Mute everything." }
          : own ? { title: "Muted. Press to lift the mute." } : {}),
        onclick: () => {
          if (covered && !own) return;
          // One press, no confirm: a second press undoes it (rule MUTE-09).
          this._deviceAct({ type: "device_sentinel/device_mute", device_id: who.device_id, kind, on: !own }, "muted");
        } }, lit ? `\u2713 ${words}` : words);
    };
    // The buttons say what is muted, with no word for none (rule MUTE-09).
    const parts = [
      el("div", { class: "actrow" }, toggle("freeze", "Mute freeze"), toggle("unavailable", "Mute unavailable"),
        toggle("battery", "Mute battery"), toggle("signal", "Mute signal"), toggle("everything", "Mute everything"))];
    // A mute from a label, an integration or a hub says where it comes
    // from and where it is lifted (rule MUTE-09).
    for (const [kind, words, section] of MUTE_SOURCES) {
      const m = mutes[kind];
      if (!m || !m.on || !m.source || m.source === "device") continue;
      const source = String(m.source);
      if (source === "hub") {
        // A hub's mute covers the devices it controls and is lifted on
        // the hub's page (rule STACK-10).
        parts.push(el("div", { class: "actnote" }, `${words} is muted with its hub. Change it on `,
          hub ? this._link(`${hub.name}'s page`, this._devicePath(hub.device_id)) : "the hub's page", "."));
        continue;
      }
      if (source.startsWith("label: ")) {
        const from = `the label ${source.slice(7)}`;
        // The device's own mute as well: the button lifts that one, and
        // the label's stays until the label goes (rule MUTE-09).
        if (m.here) {
          parts.push(el("div", { class: "actnote" }, `${words} is also muted by ${from}, which stays when you lift your own.`));
          continue;
        }
        // Advanced: take the label off this device in the Labels row, or
        // change what it does in settings. Simple has no Labels row, and
        // says where (rule DASH-04).
        parts.push(this._isSimple()
          ? el("div", { class: "actnote" }, `${words} is muted by ${from}. Switch to `,
            el("button", { class: "linkbtn", type: "button", onclick: () => this._switchMode("advanced") }, "Advanced"),
            " to change it.")
          : el("div", { class: "actnote" }, `${words} is muted by ${from}. Remove the label above to lift it for this device, or change it in `,
            this._link("Device Sentinel's settings", SETTINGS_PATH), `, Configure, ${section}.`));
        continue;
      }
      const from = source.startsWith("integration: ")
        ? `the integration ${source.slice(13) === who.integration && who.integration_title ? who.integration_title : source.slice(13)}`
        : source;
      // An integration's mute is changed on the Integrations tab (rule MUTE-03).
      parts.push(source.startsWith("integration: ")
        ? el("div", { class: "actnote" }, `${words} is muted by ${from}. Change it on the `,
          this._link("Integrations tab", this._tabPath("Integrations")), ".")
        : el("div", { class: "actnote" }, `${words} is muted by ${from}. Change it in `,
          this._link("Device Sentinel's settings", SETTINGS_PATH), `, Configure, ${section}.`));
    }
    parts.push(this._actNote("muted"));
    return el("div", { class: "actcol" }, ...parts);
  }

  // Exclude one device (rule MUTE-03): the integration exclusion's
  // rules for this device alone, one press with no confirm. Only the
  // device's own exclusion is lifted here; an excluded integration is
  // changed on the Integrations tab.
  _excludedCell(who) {
    const ex = who.actions.excluded || { here: false, integration: false };
    const act = (on) => this._deviceAct({ type: "device_sentinel/device_exclude", device_id: who.device_id, on }, "excluded");
    const parts = [];
    // Another listing of the same hardware can take over the watching,
    // as it does when an integration is excluded (rule MUTE-03).
    const copies = who.same_hardware && Array.isArray(who.same_hardware.devices) && who.same_hardware.devices.length > 1;
    const takeover = copies ? " If another listing of the same hardware can be watched, Device Sentinel watches the hardware through it instead." : "";
    if (ex.here) {
      // Watching stops at once; the history goes at midnight, and until
      // then cancelling loses nothing (rule MUTE-03).
      parts.push(el("span", {}, "Excluded. Device Sentinel has stopped watching this device and deletes its history at midnight. "
        + `After that this page is gone, and the device is taken back in Device Sentinel's settings, Exclusions and Muting.${takeover}`),
        el("div", { class: "actrow" }, el("button", { class: "chip", type: "button", onclick: () => act(false) }, "Cancel the exclusion")));
    } else if (ex.integration) {
      parts.push(el("div", { class: "actnote" }, "Its integration is excluded. Change it on the ",
        this._link("Integrations tab", this._tabPath("Integrations")), "."));
    } else {
      // A watched device shows only the button (rule MUTE-03).
      parts.push(
        el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
          onclick: () => act(true) }, "Exclude this device")));
    }
    parts.push(this._actNote("excluded"));
    return el("div", { class: "actcol" }, ...parts);
  }

  // How the device's model is read after a restart (rule WATCH-12):
  // its integration's setting, or the model's own, the one in use
  // highlighted, with the sentence for it underneath.
  _restartCell(who) {
    const r = who.actions.restart;
    const act = (mode) => this._deviceAct({ type: "device_sentinel/device_restart", device_id: who.device_id, mode }, "restart");
    const current = r.mode || "same";
    const choice = (mode, words) => el("button", {
      class: current === mode ? "chip on" : "chip", type: "button",
      "aria-pressed": current === mode ? "true" : "false",
      ...(r.can_set ? {} : { "aria-disabled": "true", disabled: "" }),
      onclick: () => { if (r.can_set && current !== mode) act(mode); },
    }, words);
    return el("div", { class: "actcol" },
      el("div", { class: "actrow" },
        choice("same", r.same_label || `Same as ${r.integration}`),
        choice("live", "Reports live"),
        choice("cached", "Reports cached values")),
      el("span", { class: "small" }, r.words),
      this._actNote("restart"));
  }

  // The note for a device whose reading after a restart may be wrong,
  // with how often it has happened and what a person can do (rule
  // WATCH-12).
  _restartNoteCell(who) {
    const note = who.actions.restart.note;
    const act = (button) => {
      if (button.action === "cached") {
        return this._deviceAct({ type: "device_sentinel/device_restart", device_id: who.device_id, mode: "cached" }, "restartnote");
      }
      return this._deviceAct({ type: "device_sentinel/device_confirm_back", device_id: who.device_id, live: button.action === "back_live" }, "restartnote");
    };
    return el("div", { class: "actcol" },
      el("span", {}, note.text),
      el("span", { class: "small" }, note.count),
      ...note.buttons.map((button) => el("div", { class: "actcol" },
        el("div", { class: "actrow" }, el("button", { class: "chip", type: "button", onclick: () => act(button) }, button.label)),
        el("span", { class: "small muted" }, button.under))),
      this._actNote("restartnote"));
  }

  _paintDevicePage() {
    const page = this._page;
    this._pane.classList.add("devpage");
    const back = el("p", { style: "margin:0;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap" },
      // Previous and Next beside the way back (rule DASH-07).
      el("span", { class: "actrow" }, this._backLink(), this._prevNext()),
      // Shown once, here at the top, never a second time in the header.
      this._page && this._page.identity
        ? this._link("Open in Home Assistant", `/config/devices/device/${encodeURIComponent(this._page.identity.device_id)}`)
        : null);
    this._readingCells = null;
    if (!page) {
      this._pane.replaceChildren(back, el("p", { class: "muted" }, "Loading."));
      return;
    }
    if (page.error) {
      this._pane.replaceChildren(back, el("p", {}, page.error));
      return;
    }
    const who = page.identity;
    const now = Date.now();
    const status = page.status;
    let [word, colour] = STATUS_WORDS[status.category] || [status.category, "var(--disabled-text-color, #888)"];
    if (status.flap) word = `${word}, ${status.flap}`;
    // Muted: the verdict is true and nobody asked to hear it, so the
    // word stays and the alarm color goes (rules MUTE-07, SIG-17).
    // Only when a mute covers the word shown: a device muted for freeze
    // alone is still listed with short drop-outs (rule SIG-17). A reply
    // without the field greys any muted device, as before.
    const mutedShown = status.muted_shown === undefined ? Boolean(page.identity && page.identity.muted) : status.muted_shown;
    if (mutedShown && status.category !== "set_aside") {
      // A device muted for everything is not judged, so one that went
      // quiet long ago has no verdict: the page says how long, and never
      // that it is reporting (rule DASH-08).
      const silent = status.category === "reporting" && status.window && status.last_activity
        ? (now - new Date(status.last_activity).getTime()) / 1000 : 0;
      if (silent > status.window) word = `Silent for ${span(silent)}`;
      word = `${word}, muted`;
      colour = "var(--disabled-text-color, #888)";
    }
    const quiet = status.last_activity ? (now - new Date(status.last_activity).getTime()) / 1000 : null;
    // Unavailable or unknown: the bar stops where it stood when the
    // device went, since a freeze window means nothing once Home
    // Assistant has said so (rule DASH-08).
    // A time that cannot be read is treated as none, so the bar never
    // reads NaN.
    const wentAt = ["unavailable", "unknown"].includes(status.category) && status.since ? new Date(status.since).getTime() : NaN;
    const went = Number.isFinite(wentAt) ? wentAt : null;
    // Today's time alone; an earlier day's with its date.
    const wentClock = went === null ? ""
      : houseDay(new Date(went)) === houseDay(new Date(now))
        ? fmtTime(new Date(went))
        : moment(new Date(went).toISOString());
    const counted = went !== null && status.last_activity
      ? Math.max(0, (went - new Date(status.last_activity).getTime()) / 1000) : quiet;
    const fill = status.window && counted !== null ? Math.min(1, counted / status.window) : 0;
    const standing = who.watched ? watchedWords(who.muted) : `Set aside: ${who.set_aside}`;
    // Judged by its hub (rule STACK-10): a hub reads up
    // or down from its connection, and a device it controls is judged by it.
    const hub = page.hub || null;
    const hubSelf = page.hub_self || null;
    const clock = (iso) => (iso ? fmtTime(new Date(iso)) : "an unknown time");
    // A verdict of its own, or a mute, is shown as on any page: the hub's
    // words take the place of the plain "reporting" only.
    const ownVerdict = ["frozen", "unavailable", "unknown", "never_reported", "short_drop_outs"].includes(status.category);
    // The hub's words, greyed and said muted when a mute covers what the
    // page shows, as on any page (rules STACK-10, SIG-17).
    // A hub with short drop-outs reads them (rule SIG-17).
    if ((hub && !ownVerdict) || (hubSelf && status.category !== "short_drop_outs")) {
      const up = hubSelf ? hubSelf.up : hub.up !== false;
      word = hubSelf ? (up ? "Up" : "Down") : (up ? "Judged by its hub" : "Its hub is down");
      colour = up ? "var(--success-color, #43a047)" : "var(--error-color, #db4437)";
      if (mutedShown) {
        word = `${word}, muted`;
        colour = "var(--disabled-text-color, #888)";
      }
    }
    const head = el("div", { class: "pagehead" },
      el("div", {},
        el("h2", {}, who.name),
        el("div", { class: "muted" },
          [who.manufacturer, who.model].filter(Boolean).join(" ") || "Device",
          who.integration ? [" on ", this._link(who.integration_name || who.integration, this._integrationPath(who.integration))] : "",
          `. ${standing}.`),
        // A router's entry for a Wi-Fi client says what it is, since the
        // device it stands for is watched elsewhere (rule WATCH-03).
        who.set_aside === "router client"
          ? el("div", { class: "muted small" }, "A router's entry for a Wi-Fi client. The device itself is watched through its own integration, if it has one.")
          // A Tado room, hot water or home says what it is, since its
          // devices are watched one by one (rule WATCH-03).
          : who.set_aside === "a grouping of devices, not hardware"
            ? el("div", { class: "muted small" }, "Tado's grouping of the devices in a room, its hot water or the home. Each device in it is watched by its own Connection State sensor.")
            : ""),
      el("div", { class: "links" },
        el("span", { class: "small" }, "Live, updates every minute")));
    // Simple shows the freeze window and the rhythm only for a device
    // that is frozen or never reported (rule DASH-04).
    const simple = this._isSimple();
    const rhythmShown = !simple || ["frozen", "never_reported"].includes(status.category);
    // By its hub or by its connection: never judged for freezing.
    const judged = status.judged_by || null;
    // Green within its rhythm, yellow past it until it is called frozen,
    // then the status's own colour (rule DASH-08). A muted device keeps
    // its gray.
    const overdue = status.category === "reporting" && !(who && who.muted)
      && status.rhythm && quiet !== null && quiet > status.rhythm;
    const barColour = overdue ? OVERDUE_COLOUR : colour;
    const statusBox = el("div", { class: "devstatus" },
      el("div", { class: "statusline" },
        el("div", { style: "font-size:18px;font-weight:500;display:flex;align-items:center;gap:8px" },
          el("span", { class: "dot", style: `background:${colour}` }), word),
        el("div", { class: "muted" }, status.connection
          // Judged by its connection alone (rule STACK-07).
          ? `Judged by its connection: ${status.connection}.`
          // Never judged for freezing: one sentence in place of the
          // window and the learning line.
          : judged
            ? this._judgedByWords(judged, ".")
          // A Matter device of a type that reports only on use (rule STACK-06).
          : status.available_rule
            ? `Last report ${ago(status.last_activity, now)}. Not called frozen while Home Assistant shows it available.`
          // Unavailable or unknown: since when, not the freeze window.
          : went !== null
            ? `${status.category === "unknown" ? "Unknown" : "Unavailable"} since ${wentClock}, ${ago(status.since, now)}.`
          : status.window
            ? `Last report ${ago(status.last_activity, now)}. Called frozen after ${span(status.window)} of silence.`
            : `Last report ${ago(status.last_activity, now)}. Still learning its rhythm, so it is not yet judged for freezing.`)),
      rhythmShown && status.window && !status.connection && !judged && !status.available_rule ? el("div", { class: "bar", role: "img", "aria-label": `${Math.round(fill * 100)} percent of its window used` },
        el("div", { style: `width:${(fill * 100).toFixed(1)}%;background:${barColour}` })) : null,
      rhythmShown && status.window && !status.connection && !judged && !status.available_rule ? el("div", { class: "statusline small" },
        el("span", {}, "0"), el("span", {}, `rhythm ${span(status.rhythm)}`), el("span", {}, `window ${span(status.window)}`)) : null);

    // The Identity section (rule DASH-08): who the device is first, then
    // three groups, Power, Signal and Last seen, each holding its current
    // value with when it changed, its sensor as a link that opens Home
    // Assistant's own dialog, and the details that belong with it. The
    // values are repainted the moment Home Assistant reports a change.
    // Its addresses, one row per kind, named by the kind (rule DEV-13).
    const ADDRESS_LABELS = ["MAC Address", "Zigbee Address", "Bluetooth Address", "UPnP ID", "Z-Wave Node", "Serial Number"];
    const addressRows = (Array.isArray(who.addresses) ? who.addresses : [])
      .filter((row) => row && ADDRESS_LABELS.includes(row.label) && typeof row.value === "string" && row.value)
      .map((row) => [row.label, row.value]);
    // The address its router gave it and the access point it is joined
    // to, each with when it last changed (rule UP-19). Simple shows the
    // address only while another device holds it too (rule DASH-04).
    const net = who.address || null;
    const sinceCell = (value, since, warn) => el("div", { class: "actcol" },
      el("span", {}, value),
      ...(since ? [el("span", { class: "small muted" }, `since ${moment(since)}`)] : []),
      ...(warn ? [el("span", { class: "recommended" }, warn)] : []));
    const netRows = net ? [
      ...(net.ip && (!simple || net.shared) ? [["IP Address", sinceCell(net.ip, net.ip_since,
        net.shared ? "Another device holds this address too. Reserve an address for each one in your router." : null)]] : []),
      ...(net.ap && !simple ? [["Access Point", sinceCell(net.ap, net.ap_since, null)]] : []),
    ] : [];
    const acts = who.actions;
    this._readingCells = {};
    const byKind = (kind) => (page.readings || []).filter((r) => r.kind === kind);
    const sensorLinks = (kind) => {
      const list = byKind(kind);
      if (!list.length) return null;
      return el("div", { class: "actcol" }, ...list.map((r) => el("a", {
        class: "entitylink", href: "#", title: "Open in Home Assistant",
        onclick: (ev) => { ev.preventDefault(); this._moreInfo(r.entity_id); },
      }, r.entity_id)));
    };
    const valueCell = (kind) => {
      const cell = el("span", {}, "");
      this._readingCells[kind] = cell;
      return cell;
    };
    const heartbeat = who.clock === "last_seen";
    const lastSeenSensor = sensorLinks("last_seen")
      ? el("div", { class: "actrow" }, sensorLinks("last_seen"), heartbeat ? el("span", { class: "hbtag" }, "used to tell it's alive") : null)
      : acts && acts.last_seen_off ? el("div", { class: "actcol" },
        el("span", {}, "switched off"),
        // No button in Simple: the Recommendations card turns it on
        // (rule DASH-04).
        simple ? null : el("div", { class: "actrow" }, el("button", { class: "chip", type: "button",
          onclick: () => this._deviceAct({ type: "device_sentinel/device_turn_on", device_id: who.device_id, kind: "last_seen" }, "heartbeat") },
          'Turn on its "Last seen"')),
        this._actNote("heartbeat"))
        // ZHA keeps its own Last Seen for every device (rule STACK-04).
        : who.clock === "zha" ? el("div", { class: "actrow" }, el("span", {}, "ZHA's own"),
          el("span", { class: "hbtag" }, "when ZHA last heard it, used to tell it's alive"))
        : el("div", { class: "actrow" }, el("span", { class: "muted" }, "none"),
          el("span", { class: "hbtag" }, "its entities' updates tell it's alive"));
    // The button beside the wait rule (rule FRZ-05): starts the Log-Normal
    // Percentile's count again by hand, as a firmware update does, for
    // a change Device Sentinel cannot see.
    // Only while the Log-Normal Percentile is in use, because with the
    // Trimmed Maximum in use it changes nothing to be seen and would hide
    // the 42-day chart for 28 days. Never in Simple, which asks
    // for nothing it does not need (rule DASH-04).
    const lognormalInUse = Boolean(page.rhythm && page.rhythm.rules && page.rhythm.rules.in_use === "lognormal");
    const useTrimmed = status.rule && lognormalInUse && !simple ? el("button", { class: "chip", type: "button", style: "margin-top:6px;align-self:flex-start",
      onclick: async () => {
        try {
          await this._call({ type: "device_sentinel/use_trimmed_maximum", device_id: who.device_id });
          await this._refresh();
        } catch (err) { /* the next refresh shows the rule as it stands */ }
      } }, "Use the 14-Day Trimmed Maximum") : null;
    const group = (title) => ["__group__", title];
    // Simple (rule DASH-04): the value when set, in grey, with nothing to
    // press; "Not Set" when not, which opens the way to set it in place
    // (rules DEV-07, DEV-10).
    const plain = (text, kind) => (text ? el("span", { class: "muted" }, text)
      : acts ? this._notSet(kind, who.device_id, { source: "device_page", name: who.name })
        : el("span", { class: "muted" }, NOT_SET));
    const signalTrouble = (() => {
      const rail = (page.signal && page.signal.railed_days) || [];
      const last = [...rail].reverse().find((v) => v !== null && v !== undefined);
      return Boolean(last);
    })();
    // Simple also shows it while the device keeps dropping out, for
    // the Short drop-outs row (rules DASH-04, SIG-16).
    const showSignal = !simple || signalTrouble || Boolean(who.short_drops && who.dropping_out);
    const nodeTrouble = who.node_status === "dead" || who.node_status === "off";
    // The newest restart, then the earlier ones folded away (rule DEV-17).
    const restartCell = (restarts) => {
      const line = (r) => `${r.value}, ${moment(r.at)}`;
      const earlier = restarts.slice(1);
      return earlier.length
        ? el("div", {}, line(restarts[0]),
          el("details", { class: "small" }, el("summary", {}, `${earlier.length} earlier`),
            ...earlier.map((r) => el("div", { class: "muted" }, line(r)))))
        : line(restarts[0]);
    };
    const identity = [
      // No Rename in Simple (rule DASH-04).
      ["Name", acts && !simple ? this._nameCell(who) : who.name],
      // What it is (rule DEV-10).
      ["Type", simple ? plain(who.type && who.type.words, "type") : this._typeCell(who)],
      ["Device ID", who.device_id],
      ["Area", simple ? plain(who.area, "area") : acts ? this._areaCell(who) : (who.area || NOT_SET)],
      // Labels, each with what Device Sentinel does with it, in Advanced
      // only: Simple says when a label mutes the device (rule DASH-04).
      ...(acts && !simple ? [["Labels", this._labelsCell(who)]] : []),
      // A row with nothing to show is left out (rule DASH-08); a row with
      // an action, such as Area or Power, always stays. The server
      // sends nothing for a field that is empty or only zeros.
      ...(who.manufacturer ? [["Manufacturer", who.manufacturer]] : []),
      ...(who.model ? [["Model", who.model]] : []),
      // Advanced only, with the addresses; Simple keeps the Device ID
      // (rule DASH-04).
      ...(who.model_id && !simple ? [["Model ID", who.model_id]] : []),
      ...(who.hw_version ? [["Hardware version", who.hw_version]] : []),
      // What it runs, with what it ran before, in Advanced only (rule
      // DEV-15).
      // A device that gives no version of its own still has the updates
      // of its coordinator to open.
      ...((who.firmware || (page.updates || []).length) && !simple
        ? [["Firmware", this._firmwareCell(who.firmware || { current: "Not known", history: [] })]] : []),
      ...(who.integration_name || who.integration ? [["Integration", who.integration_name || who.integration]] : []),
      // How it connects, from its integration's declaration, for a
      // device that does not report on the local network as changes
      // happen (rule DEV-13).
      ...(who.connects ? [["Connects", who.connects]] : []),
      // One piece of hardware shown as several devices (rule WATCH-06).
      ...(who.same_hardware ? [["Same hardware", this._sameHardwareCell(who)]] : []),
      ...(simple ? [] : addressRows),
      ...netRows,
      // The channel its radio uses and where that was learned, with a
      // warning where a strong network overlaps it. Advanced only
      // (rule SIG-19).
      ...(who.radio && !simple ? [["Radio Channel", el("span", {}, who.radio.words,
        who.radio.warn ? el("div", { class: "recommended" }, who.radio.warn) : null)]] : []),
      // Its Thread role and best link, from the Matter server's own map,
      // with a link to Home Assistant's. Advanced only (rule STACK-18).
      ...(who.thread && !simple ? this._threadRows(who.thread) : []),
      // The person's own note, last in the first group, in Simple and
      // Advanced alike (rule DEV-19).
      ...(acts ? [["Notes", this._noteCell(who)]] : who.note ? [["Notes", who.note]] : []),
      group("Power"),
      ...(byKind("battery").length ? [["Battery level", valueCell("battery")]] : []),
      // The low battery line it is judged by, its own or its type's,
      // with a pencil in Advanced; Simple shows it only when it is the
      // device's own (rule BAT-03).
      ...(who.low_at && !simple ? [["Low at", acts ? this._lowAtCell(who) : lowAtWords(who.low_at)]]
        : who.low_at && who.low_at.own ? [["Low at", lowAtWords(who.low_at)]] : []),
      ...(byKind("battery").length ? [["Battery sensor", sensorLinks("battery")]]
        : acts && acts.battery_off ? [["Battery sensor", this._switchedOffCell(who, "battery", "batterysensor")]] : []),
      // What powers it (rule DEV-07): words, where they came from, pencil.
      ["Powered by", simple ? el("div", { class: "actcol" }, plain(who.power && who.power.source ? who.power.words : null, "power"),
        this._powerReport(who, this._edit(who.device_id))) : this._powerCell(who)],
      // Battery Last Replaced, in both modes (rule BAT-07): the day, or
      // the day it was found, with a pencil to set it.
      ...(who.battery_replaced ? [[who.battery_replaced.words.row, this._batteryReplacedCell(who)]] : []),
      ...(who.battery_steps && !simple ? [["Battery reports in", BATTERY_STEP_WORDS[who.battery_steps] || who.battery_steps]] : []),
      // Simple shows the signal only when it is the trouble (rule DASH-04).
      ...(showSignal ? [
        group("Signal"),
        ...(byKind("signal").length ? [["Signal", valueCell("signal")]] : []),
        ...(byKind("signal").length ? [["Signal sensor", sensorLinks("signal")]]
          : acts && acts.signal_off ? [["Signal sensor", this._switchedOffCell(who, "signal", "signalsensor")]] : []),
        // Each time it went unavailable and came back within its freeze
        // window, over the last 12 hours (rule SIG-16).
        // Simple: only while it keeps dropping out (rule DASH-04).
        ...(who.short_drops && (!simple || who.dropping_out) ? [["Short drop-outs", shortDropWords(who.short_drops)]] : []),
      ] : []),
      // Not on a hub's page (rule DASH-08): a Lutron hub's only entity
      // changes at a restart, so its Last seen would read as a fault
      // while it is up. Its status line and outages say it.
      ...(hubSelf ? [] : [
        group("Reporting"),
        ["Last seen", valueCell("last_seen")],
        // Simple: only when its sensor is switched off (rule DASH-04).
        ...(!simple || (acts && acts.last_seen_off && !byKind("last_seen").length)
          ? [["Last seen sensor", lastSeenSensor]] : []),
        // Z-Wave's own word on the device (rule STACK-05): it is what tells
        // Device Sentinel a Z-Wave device has become unavailable. Simple:
        // only when the node is dead or its sensor is off (rule DASH-04).
        ...(who.node_status && (!simple || nodeTrouble) ? [["Z-Wave status", this._nodeStatusCell(who, acts)]] : []),
        // Another integration's connectivity sensor, not proven to mean
        // the device can be reached, so shown and never judged by, in
        // Advanced only (rule STACK-21).
        ...(simple ? [] : (who.other_connectivity || []).map((row) => [row.name,
          el("span", {}, row.reads, el("span", { class: "hbtag", style: "margin-left:8px" }, "information only, not used to judge it"))])),
        // A Z-Wave controller's own Status, with when it began (rule
        // STACK-15). Simple: only when it is not Ready (rule DASH-04).
        ...(who.controller_status && (!simple || who.controller_status.value !== "ready")
          ? [["Controller status", `${CONTROLLER_STATUS_WORDS[who.controller_status.value] || who.controller_status.value}, ${who.controller_status.first ? "first read" : "since"} ${moment(who.controller_status.since)}`]] : []),
        // A Tasmota device's last restart and why, with the earlier ones
        // folded under it, in Advanced only (rules DEV-17, DASH-04).
        ...(who.restarts && who.restarts.length && !simple ? [["Last restart", restartCell(who.restarts)]] : []),
        ...(who.first_observed ? [["First seen", moment(who.first_observed)]] : []),
        ["Events seen", who.event_count != null ? countText(who.event_count) : "0"],
      ]),
      // The freeze rule in use today and its wait (rule FRZ-05): the
      // shorter of the Trimmed Maximum and the Log-Normal Percentile.
      // What is muted and why, with the toggles (rule MUTE-09), under a
      // heading of their own (rule DASH-08).
      ...(acts ? [group("Actions"), ["Muted", this._mutedCell(who, hub)]] : []),
      // Excluded, with its button, in Simple and Advanced (rule MUTE-03).
      ...(acts ? [["Excluded", this._excludedCell(who)]] : []),
      // How its model is read after a restart, and the note when that
      // reading may be wrong, in Simple too (rule WATCH-12).
      ...(acts && acts.restart && acts.restart.note ? [[acts.restart.note.name, this._restartNoteCell(who)]] : []),
      ...(acts && acts.restart ? [[acts.restart.name, this._restartCell(who)]] : []),
    ];
    // A group left with no rows under it is not drawn either.
    const ungrouped = new Set();
    const shownRows = identity.filter(([k], i) =>
      k !== "__group__" || (identity[i + 1] && identity[i + 1][0] !== "__group__" && !ungrouped.has(identity[i + 1][0])));
    let inGroup = false;
    const idTable = el("table", { class: "kv" }, el("tbody", {}, ...shownRows.map(([k, v]) => {
      if (k === "__group__") {
        inGroup = true;
        return el("tr", { class: "kvgroup" }, el("td", { colspan: "2" }, v));
      }
      if (ungrouped.has(k)) inGroup = false;
      return el("tr", inGroup ? { class: "kvsub" } : {}, el("td", {}, k), el("td", {}, v));
    })));

    // Its rhythm (rule FRZ-22): both rules, each with its own chart and its
    // result as a red line, the one in use tagged, and a short word on
    // why there are two.
    // In a block of its own: page.rhythm's "trimmed" and
    // "lognormal" are the History chart's series, not these figures.
    const rhythmBox = (page.rhythm && page.rhythm.rules) || {};
    // A finished day can be removed from both rules by hand, and counted
    // again, by pressing its bar: Advanced only, for a person who may act,
    // and only after the warning beneath the chart (rule FRZ-25).
    const pressDays = Boolean(acts) && !simple;
    const dayLabel = (day) => fmtDay(new Date(`${day}T12:00:00`), { local: true });
    const dayAsk = (chart) => {
      const ask = this._dayAsk;
      if (!ask || ask.device !== who.device_id || ask.chart !== chart) return null;
      const send = () => {
        this._dayAsk = null;
        this._deviceAct({ type: "device_sentinel/device_day", device_id: who.device_id, day: ask.day, removed: ask.remove }, "day");
      };
      const cancel = () => { this._dayAsk = null; this._paintDevicePage(); };
      return ask.remove
        ? el("div", { class: "dayask", role: "alertdialog" },
          el("strong", {}, `Remove ${dayLabel(ask.day)} from this device's rhythm?`),
          el("p", { class: "small", style: "margin:4px 0 8px" },
            "Do this only if you know what you are doing. Remove this day only when you know why the device was quiet longer than normal, and that the cause will not come back."),
          el("div", { class: "actrow" },
            el("button", { class: "chip", type: "button", onclick: send }, "Remove this day"),
            el("button", { class: "chip", type: "button", onclick: cancel }, "Keep it")))
        : el("div", { class: "dayask", role: "alertdialog" },
          el("strong", {}, `Count ${dayLabel(ask.day)} again?`),
          el("p", { class: "small", style: "margin:4px 0 8px" }, "Both rules count it again, and the wait changes at once."),
          el("div", { class: "actrow" },
            el("button", { class: "chip", type: "button", onclick: send }, "Count it again"),
            el("button", { class: "chip", type: "button", onclick: cancel }, "Cancel")));
    };
    const ruleChart = (title, inUse, note, gaps, aside, asideClass, rawLine, from, days, removed, chart) => {
      // Only a real number draws the line; anything else draws none,
      // so a wrong value can never blank the bars.
      const line = typeof rawLine === "number" && Number.isFinite(rawLine) ? rawLine : null;
      gaps = (gaps || []).map((g) => (typeof g === "number" && Number.isFinite(g) ? g : 0));
      if (!gaps.length) return null;
      days = Array.isArray(days) && days.length === gaps.length ? days : null;
      removed = Array.isArray(removed) ? removed : [];
      // A removed day is drawn in its own colour and, like a set-aside
      // day, does not set the chart's scale (rule FRZ-25).
      const top = Math.max(...gaps.filter((g, i) => !aside.includes(i) && !removed.includes(i)), line || 0, 1) * 1.15;
      const pressable = pressDays && days !== null;
      const press = (i) => {
        this._dayAsk = { device: who.device_id, chart, day: days[i], remove: !removed.includes(i) };
        this._paintDevicePage();
      };
      const bars = el("div", { class: "gaps rulechart", role: pressable ? "group" : "img",
        "aria-label": `${title}: longest gap each day${line ? `, line at ${span(line)}` : ""}` },
        ...gaps.map((g, i) => {
          const gone = removed.includes(i);
          const what = gone ? ", removed by hand, not counted" : aside.includes(i) ? ", set aside" : "";
          return el("div", {
            class: [gone ? "removed" : aside.includes(i) ? asideClass : "", pressable ? "pressable" : ""].filter(Boolean).join(" "),
            style: `height:${Math.max(2, Math.min(100, (g / top) * 100)).toFixed(1)}%`,
            title: `${days ? `${dayLabel(days[i])}: ` : ""}${span(g)}${what}${pressable ? (gone ? ". Press to count it again" : ". Press to remove this day") : ""}`,
            ...(pressable ? { role: "button", tabindex: "0",
              "aria-label": `${dayLabel(days[i])}, ${span(g)}${what}`,
              onclick: () => press(i),
              onkeydown: (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); press(i); } } } : {}),
          });
        }),
        line ? el("div", { class: "ruleline", style: `bottom:${Math.min(100, (line / top) * 100).toFixed(1)}%` },
          el("span", {}, span(line))) : null);
      const removedNote = removed.length ? " Orange days were removed by hand and are not counted." : "";
      const pressNote = pressable ? " Press a bar to remove its day from the count." : "";
      return el("div", { class: "rulebox" },
        el("div", { class: "ruletitle" }, title, inUse ? el("span", { class: "inuse" }, "in use") : null),
        el("p", { class: "small", style: "margin:0 0 6px;line-height:1.5" }, note + removedNote + pressNote),
        bars,
        el("div", { class: "statusline small" }, el("span", {}, from), el("span", {}, "yesterday")),
        dayAsk(chart));
    };
    const trimmedDays = rhythmBox.trimmed_days || (page.rhythm.gaps || []).length;
    const charts = [
      ruleChart(`${trimmedDays}-Day Trimmed Maximum`, rhythmBox.in_use === "trimmed",
        "Each bar is one day's longest gap. The hatched day is set aside as a possible fluke; the red line is the longest of the rest.",
        page.rhythm.gaps || [], page.rhythm.set_aside || [], "aside", rhythmBox.trimmed, daysAgo((page.rhythm.gaps || []).length),
        page.rhythm.gap_days, page.rhythm.gaps_removed, "trimmed"),
      rhythmBox.lognormal_days ? ruleChart(`${rhythmBox.lognormal_days}-Day Log-Normal Percentile`, rhythmBox.in_use === "lognormal",
        "Each bar is one day's longest gap. Gray days sit too far from the device's usual to count; the red line is the gap it stays under on nine days out of ten.",
        rhythmBox.lognormal_gaps || [], rhythmBox.lognormal_set_aside || [], "grey", rhythmBox.lognormal, daysAgo(rhythmBox.lognormal_days),
        rhythmBox.lognormal_dates, rhythmBox.lognormal_removed, "lognormal") : null,
    ].filter(Boolean);
    // Where the 42-day chart stood while it counts again (rule FRZ-22).
    const again = !rhythmBox.lognormal_days && rhythmBox.counting_again;
    if (again && charts.length && !status.connection && !judged) {
      const since = fmtDay(new Date(`${again.since}T12:00:00`), { local: true });
      charts.push(el("div", { class: "rulebox" },
        el("div", { class: "ruletitle" }, "Log-Normal Percentile"),
        el("p", { class: "small", style: "margin:0;line-height:1.5" },
          (RESTART_WORDS[again.reason]
            ? `The 42-Day Log-Normal Percentile statistics were restarted on ${since}, ${RESTART_WORDS[again.reason]}. `
            : `The 42-Day Log-Normal Percentile statistics were restarted on ${since} because of one of the following 5 reasons: `
              + "A battery change, re-pair, firmware update, three days in a row of slower reporting, or you manually restarted it. ")
          + "This is done so that this device is not falsely reported frozen while the 42-Day Log-Normal Percentile is re-learned. "
          + "Until then, the 14-Day Trimmed Maximum rule is used to calculate the freeze interval.")));
    }
    // Headings in Title Case, book-title style (rule GEN-06).
    // The rule in use and its wait, under its rhythm (rule DASH-08).
    const waitRule = status.rule && rhythmShown && !status.available_rule && !judged
      ? el("div", { class: "actcol", style: "margin:4px 0 16px;padding-bottom:16px;border-bottom:1px solid var(--divider-color)" }, el("span", {}, `Wait rule: ${status.rule}, ${span(status.window)}`), useTrimmed) : null;
    const rhythm = el("div", {}, el("h3", { class: "section" }, "Its Rhythm"), waitRule,
      // A device judged by its connection reports nothing to learn a
      // rhythm from (rule STACK-07).
      ...(status.connection ? [el("p", { style: "margin:0;line-height:1.5" }, "Judged by its connection: no rhythm to learn.")]
        : judged ? [el("p", { style: "margin:0;line-height:1.5" }, this._judgedByWords(judged, "."))]
        : charts.length ? [...charts, this._actNote("day")] : [el("p", { style: "margin:0;line-height:1.5" }, "Not enough days yet to learn its rhythm.")]),
      charts.length > 1 && !again && !judged ? el("p", { class: "small", style: "margin:8px 0 0;line-height:1.6" },
        `Device Sentinel uses whichever of the two is shorter. The ${trimmedDays}-day rule adjusts to a change within days, and the ${rhythmBox.lognormal_days}-day rule within weeks. A change to the device or the mesh around it, such as a firmware update, a new battery, a re-pair or a new router nearby, can leave the ${rhythmBox.lognormal_days}-day rule out of date.${
          // The button is not offered in Simple, so nor is the advice
          // to press it (rule DASH-04).
          lognormalInUse && !simple ? " If it does, press Use the 14-Day Trimmed Maximum." : ""}`) : null);

    const silences = page.silences.length
      ? el("div", { class: "scroll" }, el("table", {},
        el("thead", {}, el("tr", {}, ...["GAP STARTED", "GAP", "WINDOW THEN", "ENDED", "LEARNED"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...page.silences.map((row) => el("tr", {},
          el("td", {}, row.since ? moment(row.since) : ""),
          el("td", {}, row.still_silent && row.silence_total
            ? span(row.silence_total)
            : row.silence ? span(row.silence) : ""),
          el("td", {}, row.window ? span(row.window) : ""),
          el("td", {}, `${row.ended || ""}${row.at ? ` at ${fmtTime(new Date(row.at))}` : ""}`),
          // Truncated by an intervention and still waiting on the
          // device's first word since, which a blank cell would leave
          // unsaid.
          el("td", {}, row.still_silent
            ? `still no report, ${ago(row.at, Date.now())} since the intervention`
            : learnedWords(row.learned)))))))
      : el("p", { class: "muted", style: "margin:0" }, "No gap longer than its rhythm in the last 14 days.");

    const mkHubLink = () => (hub ? this._nameLink(hub.name, hub.device_id) : null);
    const hubBox = hub || hubSelf ? el("div", { class: "devstatus" },
      el("div", { class: "statusline" },
        el("div", { style: "font-size:18px;font-weight:500;display:flex;align-items:center;gap:8px" },
          el("span", { class: "dot", style: `background:${colour}` }), word),
        el("div", { class: "muted" }, hub
          ? (hub.up === null
            ? el("span", {}, "Device Sentinel cannot read ", mkHubLink(), `'s connection right now. Lutron reports this ${hub.kind} only when someone uses it, so its silence cannot be judged.`)
            : hub.up
            ? el("span", {}, mkHubLink(), ` is up, connected since ${clock(hub.since)}. Lutron reports this ${hub.kind} only when someone uses it, so its silence cannot be judged.`)
            : el("span", {}, mkHubLink(), ` went down at ${clock(hub.since)}. Until it is back, this ${hub.kind} is listed on the hub's page, not on the Problem List.`))
          : (hubSelf.up
            ? `Connected since ${clock(hubSelf.since)}.${hubSelf.note ? "" : ` Home Assistant's ${hubSelf.integration || "Lutron"} integration checks the hub once a minute.`}`
            : `Down since ${clock(hubSelf.since)}. ${hubSelf.behind.length === 1 ? "The device it controls is" : `The ${hubSelf.behind.length} devices it controls are`} listed on this page, not on the Problem List, until it is back.`)),
        // Why a device's alert waits behind a hub whose integration can
        // mark it down first (rule STACK-22).
        hubSelf && hubSelf.note ? el("p", { class: "muted", style: "margin:8px 0 0;line-height:1.5" }, hubSelf.note) : null)) : null;
    const judgedBlock = hub ? el("div", {}, el("h3", { class: "section" }, "How It Is Judged"),
      el("p", { style: "margin:0 0 10px;line-height:1.6" }, "By its hub. Lutron tells Home Assistant whether ", mkHubLink(),
        " is connected, and nothing about a single " + hub.kind + (hub.battery ? ": not when it last spoke, not when it loses power. " : ": not when it last spoke, not its battery, not when it loses power. ")
        + "When the hub goes down, this " + hub.kind + " is listed on the hub's page, not on its own."),
      ...(hub.kind === "remote" ? [el("p", { style: "margin:0 0 10px;line-height:1.6" },
        "Each press of one of its buttons counts as the remote reporting, and shows as Last seen.")] : []),
      el("p", { class: "small", style: "margin:0;line-height:1.6" },
        "A " + hub.kind + " that loses power on its own while its hub stays up cannot be seen. Lutron does not report it."))
      // A hub with its own connection sensor, as Tado's and Lightwave's,
      // is judged by that sensor, never by Lutron's check (rule STACK-22).
      : hubSelf && hubSelf.note ? el("div", {}, el("h3", { class: "section" }, "How It Is Judged"),
        el("p", { style: "margin:0;line-height:1.6" }, `By its connection sensor. When ${hubSelf.integration || "its integration"} says it is disconnected, `
          + "Device Sentinel reports it down and lists the devices it controls on this page."))
      : hubSelf ? el("div", {}, el("h3", { class: "section" }, "How It Is Judged"),
        el("p", { style: "margin:0 0 10px;line-height:1.6" }, "By its connection. Home Assistant's Lutron integration checks the hub once a minute. "
          + "When a check fails, Device Sentinel reports the hub down within about two minutes and lists the devices it controls on this page."),
        el("p", { class: "small", style: "margin:0;line-height:1.6" },
          "Its own switch, Smart Away, changes only when Home Assistant restarts, so its silence cannot be judged.")) : null;
    const behindTable = hubSelf ? el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["DEVICE", "TYPE", "STANDING", "LAST SEEN", "PROBLEM"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...hubSelf.behind.map((d) => el("tr", {},
        el("td", {}, this._nameLink(d.name, d.device_id)),
        el("td", {}, d.type), el("td", {}, d.standing), el("td", {}, d.last_seen ? ago(d.last_seen, now) : "never"),
        el("td", {}, d.problem || "")))))) : null;
    const hubOutages = hubSelf ? el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["WENT DOWN", "BACK", "DOWN FOR", "DEVICES IT CONTROLS"].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...hubSelf.outages.map((o) => el("tr", {},
        el("td", {}, moment(o.start)), el("td", {}, o.end ? clock(o.end) : "still down"),
        el("td", {}, o.end ? span((new Date(o.end) - new Date(o.start)) / 1000) : ""), el("td", {}, String(hubSelf.behind.length))))))) : null;
    if (hub || hubSelf) {
      this._pane.replaceChildren(back, head, hubBox,
        el("div", { class: "twocol" }, el("div", {}, el("h3", { class: "section" }, "Identity"), idTable), judgedBlock),
        ...(hubSelf ? [el("h3", { class: "section" }, "Devices This Hub Controls ", el("span", { class: "small" }, `${hubSelf.behind.length}`)), behindTable,
          el("h3", { class: "section" }, "Outages, Last 14 Days"), hubOutages] : []));
      this._paintReadings();
      return;
    }
    // Its Way Home stands beside Identity, under the rhythm (rule DEV-21).
    const wayHome = this._wayHome(page.route);
    const beside = (...first) => el("div", { class: "sidecol" }, ...first, ...wayHome);
    if (simple) {
      // Simple's page (rule DASH-04): the rhythm and its silences only
      // for a device frozen or never reported, and the battery as one
      // chart with its expected fall (rule BAT-17).
      const b = page.battery || {};
      const batteryChart = (b.history || b.daily || []).some((v) => typeof v === "number") && b.readable !== false
        ? el("div", { class: "chart" },
          el("div", { class: "statusline" }, el("strong", {}, "Battery"),
            el("span", { class: "small" }, b.now != null ? `${levelText(b.now)} now${todayRange(b.today) ? `, ${todayRange(b.today)}` : ""}` : "")),
          this._deviceQuestion(page),
          // The time left whenever there is one (rule DASH-04): the chart
          // draws and words the fall ahead only when it is soon.
          // The reading, its pace, its swing and its time left, in one
          // sentence (rule BAT-12).
          b.sentence ? el("p", { class: "small", style: "margin:0;line-height:1.5" }, b.sentence) : null,
          b.lithium && !b.reading ? el("p", { class: "small", style: "margin:0;line-height:1.5" }, lithiumWords(b.lithium)) : null,
          this._batteryFutureChart(b, { future: "simple" }))
        : null;
      this._pane.replaceChildren(...[back, head, statusBox,
        rhythmShown
          ? el("div", { class: "twocol" }, el("div", {}, el("h3", { class: "section" }, "Identity"), idTable), beside(rhythm))
          : wayHome.length ? el("div", { class: "twocol" }, el("div", {}, el("h3", { class: "section" }, "Identity"), idTable), beside())
            : el("div", {}, el("h3", { class: "section" }, "Identity"), idTable),
        // No gaps for a device never judged for freezing, as Advanced.
        ...(rhythmShown && !judged ? [el("h3", { class: "section" }, "Gaps, Last 14 Days"), silences] : []),
        ...(batteryChart ? [el("h3", { class: "section" }, "Battery"), batteryChart] : []),
        // The same card as Advanced, without its last two parts (rule SIG-30).
        ...(page.response ? [this._responseCard(page.response, { updates: page.updates || [], changes: page.battery.changes || [], paint: () => this._paintDevicePage() })] : []),
        ...this._notSetUp(page.setup), ...this._onNetwork(page.on_network), ...this._failedCommands(page.failures)]);
      this._paintReadings();
      return;
    }
    this._pane.replaceChildren(back, head, statusBox,
      el("div", { class: "twocol" }, el("div", {}, el("h3", { class: "section" }, "Identity"), idTable), beside(rhythm)),
      // No silences for a device judged by its connection (rule STACK-07).
      ...(status.connection || judged ? [] : [el("h3", { class: "section" }, "Gaps, Last 14 Days"), silences]),
      ...this._notSetUp(page.setup), ...this._onNetwork(page.on_network), ...this._failedCommands(page.failures), this._graphs(page));
    this._paintReadings();
  }

  // The battery chart with its future (rule BAT-17): every kept
  // day as a light dot under a smoothed line, the expected fall as a
  // shaded range between two lines from today, and the low battery line
  // only where the history or the range reaches it. Simple draws the
  // future only when the near end is inside Days Till Low; the
  // Advanced "Future" view draws it up to half the days kept or Days
  // Till Low, whichever is longer, and says "empty after N days" past
  // that.
  _batteryFutureChart(battery, { future, updates = [] }) {
    // The battery before this one is drawn too, and read by nothing here
    // but the drawing (rules BAT-06, BAT-17).
    const daily = battery.history || battery.daily || [];
    const n = daily.length;
    const proj = battery.projection;
    const level = typeof battery.now === "number" ? battery.now : null;
    let ahead = 0;
    let beyond = null;
    if (proj && level !== null) {
      const far = proj.far != null ? proj.far : proj.near * 1.5;
      if (future === "simple") {
        // To the far end, or twice the near end when the far end is a
        // long way off, so the history keeps its room.
        if (battery.left_soon) ahead = Math.ceil(Math.min(far, Math.max(proj.near * 2, battery.days_setting || 0)));
      } else {
        const limit = Math.max(Math.ceil(n / 2), battery.days_setting || 0);
        if (proj.near > limit) beyond = limit;
        else {
          // On to the far end's empty day when it is near enough to
          // show, so both dates can be said under the axis (rule BAT-17).
          ahead = Math.min(Math.ceil(far), 2 * limit);
          if (far > 2 * limit) beyond = 2 * limit;
        }
      }
    }
    ahead = Math.min(ahead, 3 * 365);
    // A little room after the last day drawn, so the far end's empty
    // day is not drawn on the chart's edge.
    // Today sits at slot n, one past the last kept day, so the slots
    // run to n even when no fall is drawn: otherwise today's line, its
    // dot and its label fall past the right edge (rule BAT-17).
    const total = Math.max(1, n + 1 + ahead + (ahead > 0 ? Math.max(2, Math.round(ahead / 20)) : 2));
    const left = 44;
    const wide = this._chartWide();
    const right = wide - 10;
    const x = (i) => left + (i / Math.max(1, total - 1)) * (right - left);
    // The scale fits what is drawn (rule BAT-17): from empty to the
    // highest kept day, today's reading, the start of the fall or the
    // low line, rounded up to the next 20% so its four steps read as
    // whole numbers, and a battery between 30% and empty fills the
    // chart rather than its bottom third.
    const tallest = Math.max(
      ...daily.filter((v) => typeof v === "number" && Number.isFinite(v)),
      level !== null ? level : 0,
      battery.today && typeof battery.today.high === "number" ? battery.today.high : 0,
      proj && typeof proj.start === "number" ? proj.start : 0,
      typeof battery.threshold === "number" ? battery.threshold : 0,
    );
    const top = Math.min(100, Math.max(20, Math.ceil(tallest / 20) * 20));
    const y = (v) => 190 - (Math.max(0, Math.min(top, v)) / top) * 170;
    const g = svg("svg", { viewBox: `0 0 ${wide} 220`, role: "img", "aria-label": "Battery level, with its expected fall" });
    const marks = [];
    for (const v of [0, top / 4, top / 2, (3 * top) / 4, top]) {
      g.append(svg("line", { x1: left, y1: y(v), x2: right, y2: y(v), stroke: "var(--divider-color)" }),
        svg("text", { x: 38, y: y(v) + 4, class: "axis", "text-anchor": "end" }, `${levelNumber(v)}%`));
    }
    // Month ticks across history and future, today at slot n.
    const today = new Date(`${houseDay(new Date())}T12:00:00`);
    const dayAt = (i) => new Date(today.getTime() + (i - n) * 86400000);
    for (let i = 1; i < total - 1; i += 1) {
      const d = dayAt(i);
      if (d.getDate() !== 1) continue;
      g.append(svg("line", { x1: x(i), y1: 20, x2: x(i), y2: 190, stroke: "var(--divider-color)", "stroke-opacity": 0.5 }),
        svg("text", { x: x(i), y: 210, class: "axis", "text-anchor": "middle" },
          clockParts(d, "short", false).month));
    }
    // The kept days, and a local fit through them (each point weighted
    // by its distance, fifteen days either side).
    const points = daily.map((v, i) => [i, v]).filter(([, v]) => typeof v === "number");
    for (const [i, v] of points) {
      g.append(svg("circle", { cx: x(i), cy: y(v), r: 2.2, fill: "var(--primary-color, #03a9f4)", "fill-opacity": 0.28 }));
    }
    // One smoothed line for each stretch, so it never runs across a new
    // battery or a gap in the readings (rule BAT-17).
    const changes = (battery.changes || []).map((change) =>
      ({ change, slot: Math.round((new Date(`${change.day}T12:00:00`) - dayAt(0)) / 86400000) }))
      .filter(({ slot }) => slot >= 0 && slot <= n);
    const cut = changes.length ? changes[changes.length - 1].slot : null;
    const lines = batteryStretches(points, cut).map((stretch) => smoothBattery(stretch));
    // Where the expected fall begins: the fit's value today when there is
    // a range, since the time left starts there (rule BAT-13), or else
    // today's reading. The newest stretch runs into it, and today's
    // reading is a dot of its own (rule BAT-17).
    const from = proj && typeof proj.start === "number" ? proj.start : level;
    // The fall starts where the orange line ends, on its newest heard day,
    // not at today's reading, which can sit far above or below it (rule
    // BAT-17). A server before this one gives no day: it starts today.
    const startAt = proj && typeof proj.from_ago === "number" ? Math.max(0, n - proj.from_ago) : n;
    if (from !== null && n > 0 && startAt === n) {
      // Joined to today only where the newest stretch reaches it: not
      // across days with no reading, nor up to a battery put in today
      // (rule BAT-17).
      const newest = lines.length ? lines[lines.length - 1] : null;
      const last = newest ? newest[newest.length - 1] : null;
      const joins = last && n - last[0] <= 4 && from - last[1] < 15 && (cut === null || last[0] >= cut);
      if (joins) newest.push([n, from]);
    }
    for (const smooth of lines) {
      if (smooth.length < 2) continue;
      g.append(svg("polyline", { fill: "none", stroke: "var(--primary-color, #03a9f4)", "stroke-width": 2.4,
        points: smooth.map(([i, v]) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ") }));
      marks.push({ line: smooth.map(([i, v]) => [x(i), y(v)]), words: SMOOTH_TOLD });
    }
    // Today's highest level so far is a dot like every kept day's; its
    // high, its low and the reading now are said at its line (rules
    // BAT-17, DASH-24).
    const todays = battery.today && typeof battery.today.high === "number" ? battery.today : null;
    if (todays && n > 0) {
      g.append(svg("circle", { class: "todayhigh", cx: x(n), cy: y(todays.high), r: 2.2, fill: "var(--primary-color, #03a9f4)", "fill-opacity": 0.28 }));
    }
    // The updates, as on the other charts (rule DEV-15).
    const bySlot = new Map();
    for (const update of updates) {
      const slot = Math.round((new Date(`${update.day}T12:00:00`) - dayAt(0)) / 86400000);
      if (!(slot >= 0 && slot <= n)) continue;
      if (!bySlot.has(slot)) bySlot.set(slot, []);
      bySlot.get(slot).push(update);
    }
    for (const [slot, list] of bySlot) marks.push(updateMark(list, x(slot)));
    for (const { change, slot } of changes) marks.push(changeMark(change, Math.max(left, x(slot - 0.5))));
    marks.push({ x: x(n), words: todayTold(todays, level), node: svg("line", { class: "nowline", x1: x(n), y1: 20, x2: x(n), y2: 190,
      stroke: "var(--secondary-text-color)", "stroke-opacity": 0.6 }) });
    g.append(...marks.map(({ node }) => node).filter(Boolean),
      svg("text", { class: "axis nowdate", x: Math.min(right - 18, x(n)), y: 210, "text-anchor": "middle" }, "today"));
    let lowest = points.length ? Math.min(...points.map(([, v]) => v)) : 100;
    // Each zero falls on its own day, said under the axis (rule BAT-17).
    const zeroes = [];
    // Where the fall is drawn to: the low threshold, the level the time
    // left reaches (rule BAT-13), or empty for a cell already under it.
    const floor = proj && typeof proj.target === "number" && proj.target > 0 ? proj.target : 0;
    if (ahead > 0) {
      const path = (p) => (d) => from + p[0] * d + p[1] * d * d;
      // Each end drawn until it reaches its floor, and no further: the two
      // lines never run together along it (rule BAT-17).
      const run = (fn) => {
        const line = [[startAt, from]];
        for (let d = 1; d <= ahead + n - startAt; d += 1) {
          const v = fn(d);
          if (v <= floor) {
            const before = fn(d - 1);
            const at = d - 1 + (before <= floor ? 0 : (before - floor) / (before - v));
            line.push([startAt + at, floor]);
            return { line, zero: startAt + at };
          }
          line.push([startAt + d, v]);
        }
        return { line, zero: null };
      };
      const near = run(path(proj.near_path));
      const far = proj.far_path ? run(path(proj.far_path)) : near;
      lowest = Math.min(lowest, ...near.line.map(([, v]) => v));
      // The lighter red between the two lines, closed along empty where
      // one has ended before the other.
      // A far line that never empties in view closes the band along
      // empty below its last point.
      const floorUnderFar = near.zero !== null && far.zero === null ? [[far.line[far.line.length - 1][0], floor]] : [];
      const band = near.line.concat(floorUnderFar, far.line.slice().reverse())
        .map(([i, v]) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
      g.append(svg("polygon", { class: "futureband", points: band, fill: "var(--error-color, #db4437)", "fill-opacity": 0.16 }));
      for (const line of far === near ? [near] : [near, far]) {
        g.append(svg("polyline", { class: "futureline", fill: "none", stroke: "var(--error-color, #db4437)", "stroke-width": 2.6,
          "stroke-linecap": "round", points: line.line.map(([i, v]) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ") }));
        if (line.zero !== null) zeroes.push(line.zero);
        const when = line.zero === null ? "" : `, about ${fmtDay(dayAt(Math.round(line.zero)), { local: true })}`;
        const reach = floor > 0 ? `reaches ${floor}%` : "is empty";
        marks.push({ line: line.line.map(([i, v]) => [x(i), y(v)]), words: { title: `Expected fall${when}.`,
          text: near === far ? `When this battery ${reach}, by how it has fallen so far.`
            : `The ${line === near ? "soonest" : "latest"} this battery ${reach}, by how it has fallen so far.` } });
      }
    }
    const zeroText = (i) => fmtDay(dayAt(Math.round(i)), { local: true });
    const zeroX = zeroes.map(x);
    for (const zx of zeroX) {
      g.append(svg("line", { class: "zerotick", x1: zx, y1: 190, x2: zx, y2: 196, stroke: "var(--error-color, #db4437)", "stroke-width": 2 }));
    }
    if (zeroX.length) {
      // Two dates too close to read apart are said as one range.
      const apart = zeroX.length === 2 && Math.abs(zeroX[1] - zeroX[0]) >= 70;
      const labels = apart ? zeroes.map((i, k) => [zeroX[k], zeroText(i)])
        : [[(Math.min(...zeroX) + Math.max(...zeroX)) / 2, zeroes.length === 2 && zeroText(zeroes[0]) !== zeroText(zeroes[1])
          ? `${zeroText(zeroes[0])} to ${zeroText(zeroes[1])}` : zeroText(zeroes[0])]];
      for (const [lx, words] of labels) {
        g.append(svg("text", { class: "axis zerodate", x: Math.min(right - 30, Math.max(left + 30, lx)), y: 210,
          "text-anchor": "middle", fill: "var(--error-color, #db4437)" }, words));
      }
    }
    // A month's name gives way to "today", and both to an expected date.
    const under = [...g.querySelectorAll("text.axis")].filter((label) => label.getAttribute("y") === "210");
    const rank = (label) => (label.classList.contains("zerodate") ? 2 : label.classList.contains("nowdate") ? 1 : 0);
    for (const label of under) {
      const mx = Number(label.getAttribute("x"));
      if (under.some((other) => rank(other) > rank(label) && Math.abs(Number(other.getAttribute("x")) - mx) < 60)) label.remove();
    }
    // The low battery line, only where something reaches it.
    const threshold = battery.threshold;
    if (typeof threshold === "number" && lowest <= threshold) {
      g.append(svg("line", { x1: left, y1: y(threshold), x2: right, y2: y(threshold),
        class: "thresholdline", stroke: "var(--error-color, #db4437)", "stroke-dasharray": "4 4" }));
      marks.push({ line: [[left, y(threshold)], [right, y(threshold)]], words: lowLineTold(threshold) });
    }
    // Simple says why the fall stops at the threshold (rule BAT-13); Advanced
    // says it in the sentence above its table.
    const why = future === "simple" && floor > 0 ? " Many devices stop working before their battery reaches 0%." : "";
    const words = ahead > 0 && battery.left
      ? (floor > 0 ? `Expected to reach ${floor}% in ${battery.left}.${why}` : `Expected empty in ${battery.left}.`)
      : beyond !== null ? (floor > 0 ? `Reaches ${floor}% after ${beyond} days.` : `Empty after ${beyond} days.`) : "";
    return el("div", { class: "futurechart" }, chartWithTips(g, marks, wide), words ? el("p", { class: "small", style: "margin:4px 0 0" }, words) : null,
      // What each point is (rule BAT-17).
      el("p", { class: "small batteryhelp", style: "margin:4px 0 0" },
        todays ? "Each point is the day's highest reading. Today's point is its highest so far." : "Each point is the day's highest reading."));
  }

  // How wide a chart is drawn, in its own units: narrower on a phone or a
  // tablet, so its words, bars and lines can be read there (rule DASH-24).
  _chartWide() {
    return this.clientWidth ? Math.max(340, Math.min(1100, this.clientWidth - 90)) : 1100;
  }

  // The Response card, a device's or a network's (rules SIG-30, SIG-31):
  // its figures, the week in a sentence, the day under the pointer, and a
  // bar a day of the commands missed and slow. The chart begins at the
  // first recorded day and ends today, so its days are its own rather than
  // the other charts'.
  // `layout` is the other charts' on a device's page, so its days stand
  // under theirs; without one it has the range chips itself, and `paint`
  // draws the page again when one is pressed.
  _responseCard(r, { layout = null, updates = [], changes = [], network = null, onPick = null, paint = null, simple = this._isSimple() }) {
    const all = r.commands || [];
    const recorded = Math.max(0, all.length - 1);
    const days = layout ? layout.days : typeof this._range === "number" ? Math.min(this._range, recorded) : recorded;
    // Below zero are the days before the first one timed.
    const from = all.length ? all.length - 1 - days : 0;
    const count = all.length - from;
    const first = r.first ? new Date(`${r.first}T12:00:00`) : null;
    const dayAt = (i) => new Date(first.getFullYear(), first.getMonth(), first.getDate() + i);
    const last = all.length - 1;
    const name = (i) => (i === last ? "today" : fmtDay(dayAt(i), { local: true }));
    const others = r.others || null;
    const row = (i) => ({ commands: all[i], missed: r.missed[i], slow: r.slowed[i] });
    const week = r.window;
    const span7 = `last ${r.window_days} days`;
    const rate = (one) => { const words = rateWords(one); return words.startsWith("1 in ") ? words.replace("1 in", "1 command in") : words; };
    // ------------------------------------------------ figures and words
    const cells = [
      [`MISSED, ${span7.toUpperCase()}`, `${week.missed} of ${countText(week.commands)}`, week.missed > 0],
      [`SLOW, ${span7.toUpperCase()}`, `${week.slow} of ${countText(week.commands)}`],
      [network ? "THIS NETWORK FAILS" : "THIS DEVICE FAILS", rate(week)],
      ...(network ? [...(r.before_days >= 3 ? [[`${r.before_days} DAYS BEFORE`, rate(r.before)]] : []), ["DEVICES MEASURED", String(r.measured)]]
        : [...(others ? [[`OTHER ${others.network.toUpperCase()} DEVICES`, rate(others.window)]] : []),
          ["USUAL SPEED", r.learning ? `Learning: ${r.learned} of ${r.learn_needed} commands` : speedText(r.usual_ms)]]),
    ];
    const shown = ([, words, bad]) => el("td", { style: bad ? `color:${MISSED_COLOUR}` : "" }, words);
    // Side by side, and one under another on a phone (rule DASH-04).
    const figures = [el("div", { class: "scroll figwide" }, el("table", { class: "figures", "data-shares": "even" },
      el("thead", {}, el("tr", {}, ...cells.map(([h]) => el("th", {}, h)))),
      el("tbody", {}, el("tr", {}, ...cells.map(shown))))),
    el("div", { class: "scroll fignarrow" }, el("table", { class: "figures figrows" },
      el("tbody", {}, ...cells.map((cell) => el("tr", {}, el("th", {}, cell[0]), shown(cell))))))];
    const failed = failedOf(week);
    const said = [];
    const share = rateWords(week);
    if (!week.commands) said.push(`Home Assistant sent ${network ? "its devices" : "it"} no commands in the ${span7}.`);
    else if (!failed) said.push(`No command was missed or slow in the ${span7}.`);
    else if (share.startsWith("1 in ")) said.push(`About 1 command in ${share.slice(5)} was missed or slow in the ${span7}.`);
    else said.push(`${failed} of ${week.commands} ${week.commands === 1 ? "command" : "commands"} ${failed === 1 ? "was" : "were"} missed or slow in the ${span7}.`);
    if (failed && others && others.window.commands >= 20) {
      const theirs = rateWords(others.window);
      said.push(failedOf(others.window) ? `For your other ${others.network} devices it was ${theirs}.` : `Your other ${others.network} devices had none.`);
    }
    const entities = r.entities || [];
    if (!network && entities.length > 1) {
      const whole = entities.reduce((sum, one) => sum + failedOf(one), 0);
      if (failedOf(entities[0]) >= 3 && failedOf(entities[0]) > whole * 0.6) said.push(`Most were for ${entities[0].name}.`);
    }
    if (network && failed >= 10) {
      // The fewest devices that had four in five of them, where that is
      // fewer than half of the devices.
      let sum = 0;
      let these = 0;
      for (const one of r.worst || []) {
        if (sum >= failed * 0.8) break;
        sum += failedOf(one);
        these += 1;
      }
      if (sum >= failed * 0.8 && these < r.measured / 2) said.push(`${these} of its ${r.measured} measured devices had ${sum} of the ${failed}.`);
    }
    if (!network && r.learning) said.push("Slow commands are counted once Device Sentinel has learned how fast this device usually is.");
    // --------------------------------------------------------- the chart
    const drawn = [];
    let anOutage = false;
    let anyNeedless = false;
    const info = el("p", { class: "responseday", style: "margin:0;line-height:1.5", "aria-live": "polite" });
    let chart = null;
    if (count > 0) {
      const across = layout ? layout.wide : this._chartWide();
      const right = layout ? layout.right : across - 10;
      const step = layout ? layout.step : (right - 44) / count;
      const x = (i, hour = 12) => (layout ? layout.x(last - i - 1) + (hour / 24 - 0.5) * step : 44 + (i - from + hour / 24) * step);
      const expected = (others && others.expected) || [];
      const needless = r.needless || [];
      const most = Math.max(1, ...all.map((_n, i) => (i < from ? 0 : Math.max(r.missed[i] + r.slowed[i] + (needless[i] || 0), expected[i] || 0))));
      const tick = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000, 20000, 100000].find((t) => most / t <= 4) || Math.ceil(most / 4);
      const high = Math.max(tick * 2, Math.ceil(most / tick) * tick);
      const y = (v) => 190 - (v / high) * 168;
      // A date and a count under each day where they fit.
      const each = step >= 46;
      const g = svg("svg", { viewBox: `0 0 ${across} ${each ? 240 : 220}`, role: "img", class: "responsechart",
        "aria-label": `Commands missed and slow each day for ${count} ${count === 1 ? "day" : "days"}` });
      const lit = svg("rect", { class: "dayband", x: 44, y: 16, width: step, height: 174, fill: "var(--primary-text-color)", "fill-opacity": 0.08, opacity: 0 });
      g.append(lit);
      for (let v = 0; v <= high; v += tick) {
        g.append(svg("line", { x1: 44, y1: y(v), x2: right, y2: y(v), stroke: "var(--divider-color)" }),
          svg("text", { x: 38, y: y(v) + 4, class: "axis", "text-anchor": "end" }, countText(v)));
      }
      if (!each && layout) {
        for (const [back, , ] of layout.ticks) {
          g.append(svg("line", { x1: layout.x(back), x2: layout.x(back), y1: 20, y2: 190, stroke: "var(--divider-color)", "stroke-opacity": 0.5 }));
        }
      }
      // The days before Device Sentinel timed its commands: not a day
      // without a fault, so they are shaded and say so.
      if (from < 0) {
        const edge = x(0, 0);
        g.append(svg("rect", { class: "untimed", x: 44, y: 20, width: Math.max(0, edge - 44), height: 170, fill: "var(--secondary-text-color)", "fill-opacity": 0.1 }));
        if (edge - 44 >= 130) g.append(svg("text", { x: (44 + edge) / 2, y: 109, class: "axis", "text-anchor": "middle" }, "not measured yet"));
      }
      // Updates and battery changes at their hour, explained when pointed at.
      const marks = [];
      const slotOf = (day) => (first ? Math.round((new Date(`${day}T12:00:00`) - first) / 86400e3) : -1);
      const byDay = new Map();
      for (const update of updates) {
        const slot = slotOf(update.day);
        if (slot < from || slot > last) continue;
        if (!byDay.has(slot)) byDay.set(slot, []);
        byDay.get(slot).push(update);
        drawn.push(update);
      }
      for (const [slot, list] of byDay) {
        const at = clockParts(new Date(list[0].at));
        marks.push(updateMark(list, x(slot, Number(at.hour) + Number(at.minute) / 60), Boolean(network)));
      }
      for (const change of changes) {
        const slot = slotOf(change.day);
        if (slot >= from && slot <= last) marks.push(changeMark(change, x(slot, 0)));
      }
      // The network's own outages, at their hour, as on a device's charts.
      for (const o of (network && r.outages) || []) {
        const start = new Date(o.start);
        const slot = slotOf(houseDay(start));
        if (slot < from || slot > last) continue;
        const at = clockParts(start);
        const left = x(slot, Number(at.hour) + Number(at.minute) / 60);
        // A short one is a line, drawn plainly enough to be seen; a long
        // one is a band the bars show through.
        const wideOne = (o.minutes / 1440) * step;
        const thin = wideOne < 6;
        const w = Math.min(right - left, Math.max(3, wideOne));
        marks.push({ x: left + w / 2, w, words: { title: `${moment(o.start)}: ${o.what.replace(/^[A-Z][a-z]+: /, "")} was down for ${o.minutes < 90 ? `${o.minutes}m` : span(o.minutes * 60)}.`,
          text: o.worst != null ? `${o.worst} of ${o.devices} ${o.devices === 1 ? "device" : "devices"} went down.` : "" },
        node: svg("rect", { class: thin ? "outageband thin" : "outageband", x: left, y: 20, width: w, height: 170, fill: OUTAGE_COLOUR, "fill-opacity": thin ? 0.85 : 0.3 }) });
        anOutage = true;
      }
      g.append(...marks.map(({ node }) => node));
      const wide = Math.min(28, Math.max(1.5, step * 0.62));
      // A bar with its top corners rounded.
      const bar = (at, bottom, tall, colour, top, kind) => {
        const round = top ? Math.min(4, tall / 2, wide / 2) : 0;
        return svg("path", { class: kind, fill: colour,
          d: `M${at.toFixed(1)},${bottom.toFixed(1)} v${(-(tall - round)).toFixed(1)} q0,${-round} ${round},${-round} h${(wide - 2 * round).toFixed(1)} q${round},0 ${round},${round} v${(tall - round).toFixed(1)} z` });
      };
      const columns = [];
      for (let i = Math.min(from, 0); i < 0; i += 1) {
        columns.push(svg("rect", { class: "daycolumn", x: x(i, 0), y: 16, width: step, height: 178, fill: "transparent",
          onmouseenter: () => pick(i), onclick: () => pick(i) }));
        if (each) g.append(svg("text", { x: x(i), y: 210, class: "axis", "text-anchor": "middle" }, name(i)));
      }
      for (let i = Math.max(from, 0); i <= last; i += 1) {
        const one = row(i);
        const left = x(i) - wide / 2;
        const down = 190 - y(one.missed);
        const late = 190 - y(one.slow);
        const gap = one.missed && one.slow && late > 4 ? 2 : 0;
        const avg = expected[i];
        const line = avg === null || avg === undefined ? null : y(avg);
        if (one.missed) {
          g.append(bar(left, 190, down, MISSED_COLOUR, !one.slow && !needless[i], "missedbar"));
          // The count inside, clear of the average's line; the day's own
          // line gives it where the bar is too small.
          if (wide >= 14 && down >= 20) {
            let at = 190 - down / 2;
            if (line !== null && Math.abs(line - at) < 11) at = line + 14 <= 184 ? line + 14 : line - 14;
            if (at - 7 > 190 - down && at + 6 < 190) {
              g.append(svg("text", { x: x(i), y: at + 5, class: "barcount", "text-anchor": "middle" }, String(one.missed)));
            }
          }
        }
        const idle = needless[i] ? 190 - y(needless[i]) : 0;
        if (one.slow) g.append(bar(left, 190 - down - gap, late - gap, SLOW_COLOUR, !idle, "slowbar"));
        if (idle) {
          const apart = (one.missed || one.slow) && idle > 4 ? 2 : 0;
          anyNeedless = true;
          g.append(bar(left, 190 - down - late - apart, idle - apart, NEEDLESS_COLOUR, true, "needlessbar"));
        }
        if (line !== null) {
          const reach = Math.min(step * 0.44, wide / 2 + 9);
          const node = svg("line", { class: "averageline", x1: x(i) - reach, x2: x(i) + reach, y1: line, y2: line, stroke: "var(--primary-text-color)", "stroke-width": 2.5 });
          g.append(svg("line", { x1: x(i) - reach, x2: x(i) + reach, y1: line, y2: line, stroke: "var(--card-background-color, #fff)", "stroke-width": 6.5 }), node);
          marks.push({ line: [[x(i) - reach, line], [x(i) + reach, line]], node, words: { title: `Average of your other ${others.network} devices.`,
            text: `They missed or were slow on ${others.failed[i]} of ${countText(others.commands[i])} commands that day. At that rate, ${Math.round(avg) ? `about ${Math.round(avg)}` : "none"} of this device's ${countText(one.commands)} would have been.` } });
        }
        if (each) {
          g.append(svg("text", { x: x(i), y: 210, class: "axis", "text-anchor": "middle" }, name(i)),
            svg("text", { x: x(i), y: 230, class: "axis faint", "text-anchor": "middle" }, countText(one.commands)));
        }
        columns.push(svg("rect", { class: "daycolumn", x: x(i, 0), y: 16, width: step, height: 178, fill: "transparent",
          onmouseenter: () => pick(i), onclick: () => pick(i) }));
      }
      if (each) g.append(svg("text", { x: 38, y: 230, class: "axis faint", "text-anchor": "end" }, "sent"));
      else if (layout) {
        for (const [back, words, anchor] of layout.ticks) g.append(svg("text", { x: layout.x(back), y: 210, class: "axis", "text-anchor": anchor }, words));
      } else {
        // One date in so many, counted back from today.
        const every = Math.ceil(76 / step);
        for (let i = last; i >= from; i -= every) g.append(svg("text", { x: Math.max(62, Math.min(right - 18, x(i))), y: 210, class: "axis", "text-anchor": "middle" }, name(i)));
      }
      const tell = (i) => {
        lit.setAttribute("x", x(i, 0));
        lit.setAttribute("opacity", 1);
        if (i < 0) { info.textContent = `${name(i)}: Device Sentinel had not begun to time ${network ? "these devices'" : "this device's"} commands.`; return; }
        const one = row(i);
        const when = i === last ? "Today so far" : name(i);
        const idle = needless[i] ? `${needless[i] === 1 ? "1 more" : `${countText(needless[i])} more`} got no answer, but ${network ? "the device" : "it"} was already as asked.` : "";
        if (!one.commands) { info.textContent = `${when}: no commands ${idle ? "timed" : "sent"}. ${idle}`.trim(); return; }
        const parts = [`${when}: ${countText(one.commands)} ${one.commands === 1 ? "command" : "commands"} sent, ${one.missed || "none"} missed, ${one.slow || "none"} slow.`, idle];
        if (network) parts.push(failedOf(one) ? `${Math.round((failedOf(one) / one.commands) * 100) || "Under 1"}% failed.` : "");
        else {
          if ((r.usual || [])[i] != null) parts.push(`Usual speed ${speedText(r.usual[i])}.`);
          if (expected[i] != null) parts.push(`Your other ${others.network} devices would have had ${Math.round(expected[i]) || "none"}.`);
        }
        info.textContent = parts.filter(Boolean).join(" ");
      };
      const pick = (i) => {
        this._responseDay = last - i;
        tell(i);
        // The other charts end yesterday.
        if (onPick) onPick(last - i - 1);
      };
      g.append(...columns);
      // The marks hold their place as the page paints itself again; at
      // first, the newest day with a command.
      const held = this._responseDay;
      let rest = last;
      while (rest > Math.max(from, 0) && !all[rest]) rest -= 1;
      tell(held !== null && held !== undefined && last - held >= from ? last - held : rest);
      if (held === null || held === undefined) lit.setAttribute("opacity", 0);
      if (!network) {
        this._responsePick = (back) => {
          const i = last - back - 1;
          if (i >= from && i <= last) { this._responseDay = last - i; tell(i); }
        };
      }
      chart = chartWithTips(g, marks, across);
    }
    const swatch = (style, words) => el("span", {}, el("span", { class: "swatch", style }), words);
    const legend = chart ? el("div", { class: "legend" },
      swatch(`width:11px;height:11px;border:none;background:${MISSED_COLOUR}`, "missed"),
      swatch(`width:11px;height:11px;border:none;background:${SLOW_COLOUR}`, network || r.slow_line_ms == null ? "slow" : `slow, over ${speedText(r.slow_line_ms)}`),
      anyNeedless ? swatch(`width:11px;height:11px;border:none;background:${NEEDLESS_COLOUR}`, "no answer, but already as asked") : null,
      others && (others.expected || []).some((v) => v !== null) ? swatch("border-top:3px solid var(--primary-text-color)", `average of your other ${others.network} devices`) : null,
      // The page's own legend says so in Advanced.
      (network || simple) && drawn.some((u) => !u.own)
        ? swatch(`border-top:2px dashed ${UPDATE_COLOUR}`, network && drawn.some((u) => u.kind) ? "a change to this network" : throughLegend(drawn.filter((u) => !u.own))) : null,
      anOutage ? swatch(`width:10px;height:10px;border:none;background:${OUTAGE_COLOUR}`, "an outage of this network") : null,
      simple && !network && drawn.some((u) => u.own) ? swatch(`border-top:2px solid ${UPDATE_COLOUR}`, "this device's firmware was updated") : null) : null;
    const meaning = el("p", { class: "small", style: "margin:0;line-height:1.5" },
      "Missed: the device did not carry out the command, or had not by the time it was sent again. Slow: more than three times its usual, and at least a second over it."
      + (anyNeedless ? " No answer, but already as asked: Zigbee2MQTT could not reach the device, and nothing was lost because it was already on or off as the command asked. These are not counted as missed." : ""));
    // ------------------------------------------------ Advanced: which one
    const parts = [];
    if (!network && !simple) {
      if (entities.length > 1) {
        const top = Math.max(...entities.map((one) => failedOf(one) / one.commands), 0.01);
        parts.push(el("div", {}, el("h4", {}, `Which One, Last ${r.window_days} Days`), ...entities.slice(0, 8).map((one) => {
          const of = (n) => `${((n / one.commands / top) * 100).toFixed(1)}%`;
          const share7 = rateWords(one);
          return el("div", { class: "whichrow" }, el("span", {}, one.name), el("div", { class: "whichbar" }, el("div", { class: "whichtrack" },
            one.missed ? el("i", { style: `width:${of(one.missed)};background:${MISSED_COLOUR}` }) : null,
            one.slow ? el("i", { style: `width:${of(one.slow)};background:${SLOW_COLOUR}` }) : null),
          el("span", {}, share7.startsWith("1 in ") ? `${failedOf(one)} of ${countText(one.commands)}, about ${share7}` : share7)));
        }), entities.length > 8 ? el("p", { class: "small", style: "margin:4px 0 0" }, `And ${entities.length - 8} more.`) : null,
        // Kept from the update that began it: fewer than the week's own.
        r.entities_from && entities.reduce((sum, one) => sum + one.commands, 0) < week.commands
          ? el("p", { class: "small", style: "margin:4px 0 0" }, `Counted since ${fmtDay(new Date(`${r.entities_from}T12:00:00`), { local: true })}.`) : null));
      }
      if ((r.last || []).length) {
        const which = entities.length > 1 || new Set(r.last.map((one) => one.name)).size > 1;
        const ended = (one) => (one.outcome === "slow" ? `slow, ${speedText(one.ms)}` : one.outcome === "sent_again" ? "missed, then sent again" : "missed");
        parts.push(el("div", {}, el("h4", {}, "Latest Missed or Slow"), el("div", { class: "scroll" }, el("table", { class: "latest", "data-shares": "even" },
          el("thead", {}, el("tr", {}, ...["TIME", "WHAT HAPPENED", ...(which ? ["WHICH ONE"] : []), "COMMAND"].map((h) => el("th", {}, h)))),
          el("tbody", {}, ...r.last.map((one) => el("tr", {}, el("td", {}, moment(one.at)),
            el("td", { style: one.outcome === "slow" ? "" : `color:${MISSED_COLOUR}` }, ended(one)),
            which ? el("td", {}, one.name || "") : null, el("td", {}, String(one.service).replace(/_/g, " ")))))))));
      }
    }
    return el("div", { class: "chart responsecard" },
      el("div", { class: "statusline" }, el("strong", {}, "Response"), el("span", { class: "small" },
        network ? "commands from Home Assistant its devices missed or were slow to carry out" : RESPONSE_NOTE_DEVICE)),
      network ? this._responseHelp(network) : null,
      ...figures, el("p", { style: "margin:0;line-height:1.5" }, said.join(" ")),
      chart && !layout && paint ? this._responseChips(recorded, paint) : null, chart ? info : null, chart, legend, meaning,
      parts.length ? el("div", { class: "whichtwo" }, ...parts) : null, network ? this._aroundChanges(r) : null, network ? this._aroundEvents(r, network) : null);
  }

  // What the chart is for and how to read it, in the author's words
  // (rule SIG-31). Shut until the person opens it.
  _responseHelp(key) {
    const node = el("details", { class: "devlist responsehelp" }, el("summary", {}, "What this chart shows and how to use it"),
      ...responseHelp(key).map(([lead, words]) => el("p", { style: "margin:4px 0 8px;line-height:1.5" }, el("strong", {}, lead), " ", words)));
    if (this._responseHelpOpen === true) node.setAttribute("open", "");
    node.addEventListener("toggle", () => { this._responseHelpOpen = node.open; });
    return node;
  }

  // The range chips for a chart with no other charts beside it. The
  // range is the one the device pages use, so it holds from page to page.
  _responseChips(recorded, paint) {
    const dayCount = (n) => `${n} ${n === 1 ? "day" : "days"}`;
    return el("div", { class: "chips", role: "group", "aria-label": "Time range for the graph" },
      el("span", { class: "muted", style: "align-self:center" }, "Show"),
      ...RANGES.map(([key, label]) => {
        const disabled = key !== "all" && key > recorded;
        // A range longer than what is recorded shows all of it.
        const on = key === "all" ? !(typeof this._range === "number" && this._range <= recorded) : key === this._range && !disabled;
        return el("button", { class: "chip", type: "button", "aria-pressed": String(on), "aria-disabled": String(disabled),
          title: disabled ? `Only ${dayCount(recorded)} recorded so far` : "",
          onclick: () => {
            if (disabled) return;
            this._range = key;
            this._hover = null;
            this._responseDay = null;
            paint();
          } }, key === "all" ? `All (${dayCount(recorded)})` : label);
      }));
  }

  // Each change to the network, with how often commands failed on the
  // days before it and after it (rule SIG-31).
  _aroundChanges(r) {
    const rows = (r.around || []).slice(0, 8);
    if (!rows.length) return null;
    const side = (one) => (one.commands ? `${rateWords({ commands: one.commands, missed: one.failed, slow: 0 })}, ${one.days} ${one.days === 1 ? "day" : "days"}` : "none sent");
    const result = (words) => el("td", { style: words === "more" ? `color:${MISSED_COLOUR}` : words === "fewer" ? "color:var(--success-color, #43a047)" : "" },
      { fewer: "Fewer failures", more: "More failures", same: "About the same" }[words] || "Too few days to compare");
    // The coordinator's own messages, where they were counted on both
    // sides: every device's, not only those that take commands.
    const messages = (one) => (one.messages ? el("tr", { class: "messages" }, el("td", {}),
      el("td", {}, "Messages that got no answer, sensors included"), result(one.messages.result),
      el("td", {}, side(one.messages.before)), el("td", {}, side(one.messages.after))) : null);
    // Its bad hours, where they were counted on both sides (rule STACK-30).
    const hours = (one) => `${one.failed} of ${countText(one.commands)}, ${one.days} ${one.days === 1 ? "day" : "days"}`;
    const badHours = (one) => (one.bad_hours ? el("tr", { class: "messages" }, el("td", {}), el("td", {}, "Bad hours on the network"),
      el("td", { style: { more: `color:${MISSED_COLOUR}`, fewer: "color:var(--success-color, #43a047)" }[one.bad_hours.result] || "" },
        { fewer: "Fewer bad hours", more: "More bad hours", same: "About the same" }[one.bad_hours.result] || "Too few days to compare"),
      el("td", {}, hours(one.bad_hours.before)), el("td", {}, hours(one.bad_hours.after))) : null);
    return el("div", {}, el("h4", {}, "Before and After Each Change"),
      el("p", { class: "small", style: "margin:0 0 6px;line-height:1.5" },
        "How often commands were missed or slow on up to 14 days before a change and 14 days after it. The day of the change is left out. "
        + "It shows what came after a change, not what caused it."),
      el("div", { class: "scroll" }, el("table", { class: "around", "data-shares": "around" },
        el("thead", {}, el("tr", {}, ...["DATE", "WHAT CHANGED", "RESULT", "BEFORE", "AFTER"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.flatMap((one) => [el("tr", { class: one.messages || one.bad_hours ? "hasmessages" : "" },
          el("td", {}, fmtDay(new Date(`${one.day}T12:00:00`), { local: true })),
          el("td", {}, one.changes.map((u) => { const words = updateWords(u).replace(" updated ", " changed "); return words[0].toUpperCase() + words.slice(1); }).join("; ")),
          result(one.result),
          el("td", {}, side(one.before)), el("td", {}, side(one.after))), messages(one), badHours(one)]).filter(Boolean)))));
  }

  // What else happened around the network, newest first (rule SIG-32):
  // what is not drawn on the chart. Shut until the person opens it.
  _aroundEvents(r, key) {
    const rows = r.events || [];
    if (!rows.length) return null;
    const node = el("details", { class: "devlist aroundevents" }, el("summary", {}, `What else happened around this network (${rows.length})`),
      el("p", { class: "small", style: "margin:4px 0 6px;line-height:1.5" },
        key === "wifi" ? "These are not drawn on the chart."
          : "These are not drawn on the chart. A Wi-Fi network is drawn only when it begins or stops covering this network's Zigbee channel."),
      this._eventTable(rows));
    if (this._aroundEventsOpen === true) node.setAttribute("open", "");
    node.addEventListener("toggle", () => { this._aroundEventsOpen = node.open; });
    return node;
  }

  _eventTable(rows) {
    return el("div", { class: "scroll" }, el("table", { class: "around", "data-shares": "around" },
      el("thead", {}, el("tr", {}, el("th", {}, "WHEN"), el("th", {}, "WHAT HAPPENED"))),
      el("tbody", {}, ...rows.map((one) => el("tr", {}, el("td", {}, moment(one.at)), el("td", {}, one.said[0].toUpperCase() + one.said.slice(1)))))));
  }

  // The devices on a network with the most missed or slow commands (rule
  // SIG-31). By how many rather than by share: a plug that failed one of
  // its two commands would come first by share.
  _worstOffenders(r) {
    const rows = r.worst || [];
    const before = r.before_days >= 3;
    const heads = ["DEVICE", "MISSED", "SLOW", "SENT", "FAILS", ...(before ? [`${r.before_days} DAYS BEFORE`] : []), "LATEST"];
    return [el("h3", { class: "section" }, `Worst Offenders${rows.length ? ` (${rows.length})` : ""}`),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, `Devices with ${r.worst_min} or more missed or slow commands in the last ${r.window_days} days.`),
      rows.length ? el("div", { class: "scroll" }, el("table", { class: "worst" },
        el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map((one) => el("tr", {},
          el("td", {}, this._nameLink(one.name, one.device_id)),
          el("td", { style: one.missed ? `color:${MISSED_COLOUR};font-weight:600` : "" }, String(one.missed)),
          el("td", {}, String(one.slow)), el("td", {}, countText(one.commands)), el("td", {}, rateWords(one)),
          before ? el("td", {}, one.before.commands ? rateWords(one.before) : "\u2013") : null,
          el("td", {}, one.at ? moment(one.at) : one.day ? fmtDay(new Date(`${one.day}T12:00:00`), { local: true }) : ""))))))
        : el("p", { class: "muted", style: "margin:0" }, "None.")];
  }

  // ------------------------------------------------- Network Health

  // An hour or a day in words, on the house's clock.
  _spellWhen(start, end) {
    const [from, to] = [new Date(start), new Date(end)];
    const clock = (at) => { const p = clockParts(at); return Number(p.minute) ? fmtTime(at) : { 0: "midnight", 12: "noon" }[Number(p.hour) % 24] || fmtTime(at); };
    const next = houseDay(new Date(to.getTime() - 1000)) !== houseDay(from);
    return `${fmtDay(from)}, ${clock(from)} to ${next ? `${fmtDay(to)}, ` : ""}${clock(to)}`;
  }

  // Names with how often, each a link: "Plug Hall 3 times and Door once".
  _namedTimes(rows, verb, more = 0) {
    if (!rows.length) return [];
    const out = [];
    rows.forEach((one, i) => {
      if (i) out.push(i === rows.length - 1 && !more ? " and " : ", ");
      out.push(one.device_id ? this._nameLink(one.name, one.device_id) : one.name, i ? "" : ` ${verb}`,
        one.times === 1 ? " once" : one.times === 2 ? " twice" : ` ${countText(one.times)} times`);
    });
    if (more) out.push(` and ${more} more`);
    out.push(". ");
    return out;
  }

  // Squares, one for each hour with a row for each day, or one for each
  // day with a column for each week. Each says its numbers when pointed at
  // or pressed, and has a border where the network changed.
  // An hour without a count is told for what it is: still to come, not
  // counted yet, or before the counting began.
  _squares({ daily, updates, days, rows, colour, of, cell, day, hour, label, from, latest }) {
    const hourKey = (date) => { const at = clockParts(new Date(date), "2-digit"); return `${at.year}-${at.month}-${at.day.padStart(2, "0")} ${at.hour.padStart(2, "0")}`; };
    const [present, began, counted] = [hourKey(Date.now()), from ? hourKey(from) : "", latest ? hourKey(latest) : "~"];
    const unfilled = (key) => (key > present ? "not yet." : key >= counted ? "not counted yet." : key < began ? "before Device Sentinel began to count." : null);
    const told = el("p", { class: "small squaretold", style: "margin:0;line-height:1.5;min-height:20px", "aria-live": "polite" }, `Point at ${daily ? "a day" : "an hour"}, or press it, for its numbers.`);
    const changed = new Map();
    for (const u of updates || []) {
      const at = clockParts(new Date(u.at));
      const key = daily ? u.day : `${u.day} ${Number(at.hour)}`;
      changed.set(key, [...(changed.get(key) || []), u]);
    }
    let marked = false;
    const square = (key, value, words, later = false) => {
      const change = changed.get(key);
      if (change) marked = true;
      const say = `${words}${change ? ` ${change.map(updateTold).join(" ")}` : ""}`;
      const show = () => { told.textContent = say; };
      return el("div", { class: `square${later ? " later" : value === null || value === undefined ? " none" : ""}${change ? " changed" : ""}`, title: say, style: `background:${colour(value)}`, onmouseenter: show, onclick: show });
    };
    if (!daily) {
      const grid = el("div", { class: "squares", role: "img", "aria-label": `${label} in each hour, a row for each day.` },
        ...rows.flatMap((d) => [el("div", { class: "squareday" }, squareDay(d.day)), el("div", { class: "hours" }, ...d.cells.map((v, at) =>
        {
          const value = cell(v), key = `${d.day} ${String(at).padStart(2, "0")}`;
          const none = value === null || value === undefined ? unfilled(key) : null;
          return square(`${d.day} ${at}`, value, `${squareDay(d.day)}, ${hourText(at)}: ${none || hour(v)}`, none === "not yet.");
        }))]),
        el("div", {}), el("div", { class: "hourmarks" }, ...[0, 3, 6, 9, 12, 15, 18, 21].map((h) => el("div", {}, hourText(h).replace(":00", "")))));
      return { grid, told, marked };
    }
    const shown = typeof this._range === "number" ? days.slice(-this._range) : days;
    const first = new Date(`${shown[0].day}T12:00:00`);
    const lead = (first.getDay() + 6) % 7;
    const cells = [...Array.from({ length: lead }, () => el("div")), ...shown.map((d) => square(d.day, of(d), `${squareDay(d.day)}: ${day(d)}`))];
    const weeks = Math.ceil(cells.length / 7);
    const months = [];
    for (let w = 0; w < weeks; w += 1) {
      const monday = new Date(first.getFullYear(), first.getMonth(), first.getDate() - lead + 7 * w, 12);
      const name = monday.toLocaleDateString("en-US", { month: "short" });
      months.push(el("div", {}, w === 0 || monday.getDate() <= 7 ? name : ""));
    }
    const wide = `grid-template-columns:repeat(${weeks},minmax(0,1fr))`;
    const grid = el("div", { class: "squares daily", role: "img", "aria-label": `${label} on each day, a column for each week.`, style: `max-width:${weeks * 30 + 44}px` },
      el("div", { class: "weekdays" }, ...["Mon", "", "Wed", "", "Fri", "", "Sun"].map((n) => el("div", {}, n))),
      el("div", { class: "weeks", style: wide }, ...cells),
      el("div", {}), el("div", { class: "months", style: wide }, ...months));
    return { grid, told, marked };
  }

  // When the network was in trouble (rule STACK-30): one sentence, each
  // hour or day as a square, what keeps turning up, each bad spell with
  // what else happened in it, and this week against the last.
  _badSpells(s, updates, paint) {
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const percent = (v) => { const p = 100 * v; return p > 0 && p < 1 ? "under 1%" : `${Math.round(p)}%`; };
    const count = (n, one, many = `${one}s`) => `${countText(n)} ${n === 1 ? one : many}`;
    const spells = s.spells || [];
    const learning = s.limit === null || s.limit === undefined;
    const latest = new Date(s.latest);
    const stale = Date.now() - latest.getTime() > 3 * 3600e3 ? ` Nothing has been counted since ${moment(s.latest)}.` : "";
    const usual = learning ? "" : `In a usual hour it is ${percent(s.middle)}.`;
    const newest = spells[0];
    const [title, under] = learning
      ? ["Learning what is normal here", `Device Sentinel needs ${s.needed} hours of messages before it can call an hour bad. It has ${s.judged}.`]
      : s.open ? [`In trouble since ${moment(newest.start)}`, `${percent(newest.share)} of the coordinator's messages have got no answer since then. ${usual}`]
        : newest ? [`Quiet since ${moment(newest.end)}`, `The last bad spell was ${this._spellWhen(newest.start, newest.end)}, when ${percent(newest.share)} of the coordinator's messages got no answer. ${usual}`]
          : [`Quiet since ${moment(s.from)}`, `That is when Device Sentinel began to count. In a usual hour, ${percent(s.middle)} of the coordinator's messages get no answer.`];

    // The squares: an hour each for two weeks, a day each beyond them.
    const daily = s.days.length > 15 && !(typeof this._range === "number" && this._range <= 14);
    const very = learning ? Infinity : Math.max(0.2, 2 * s.limit);
    // An hour is a usual one up to the house's middle hour, and up to 1%
    // whatever that is: half of all hours are over the middle, however
    // quiet the network. Compared as the words round it, so an hour that
    // reads "1%" is never past "1% or less".
    const whole = (v) => Math.round(100 * v);
    const calm = Math.max(0.01, s.middle || 0);
    const colour = (v) => (v === null || v === undefined ? "transparent" : learning ? SPELL_COLOURS[0]
      : v >= very ? SPELL_COLOURS[3] : v >= s.limit ? SPELL_COLOURS[2] : whole(v) > whole(calm) ? SPELL_COLOURS[1] : SPELL_COLOURS[0]);
    const rows = typeof this._range === "number" && this._range < s.hours.length ? s.hours.slice(-this._range) : s.hours;
    const { grid, told, marked } = this._squares({
      daily, updates, days: s.days, rows, colour, of: (d) => d.share, cell: (v) => v, label: "Messages with no answer", from: s.from, latest: s.latest,
      day: (d) => (d.share === null ? "too few messages to tell."
        : `${percent(d.share)} got no answer. ${d.bad ? `${d.bad} of ${count(d.judged, "hour was", "hours were")} bad.` : "No hour was bad."}${d.rejoins ? ` Devices rejoined ${d.rejoins === 1 ? "once" : `${countText(d.rejoins)} times`}.` : ""}`),
      hour: (v) => (v === null ? "too few messages to tell." : `${percent(v)} got no answer.`),
    });
    const swatch = (style, words) => el("span", {}, el("span", { class: "squarekey", style }), words);
    const legend = el("div", { class: "legend" },
      ...(learning ? [] : [swatch(`background:${SPELL_COLOURS[0]}`, `${percent(calm)} or less, a usual hour`), swatch(`background:${SPELL_COLOURS[1]}`, `up to ${percent(s.limit)}`),
        swatch(`background:${SPELL_COLOURS[2]}`, `bad, ${percent(s.limit)} to ${percent(very)}`), swatch(`background:${SPELL_COLOURS[3]}`, `very bad, over ${percent(very)}`)]),
      marked ? swatch(`border:2px solid ${UPDATE_COLOUR}`, "a change to this network") : null, swatch("border:1px solid var(--divider-color)", "too few messages to tell"));
    const hour = (n) => (n === 0 || n === 24 ? "midnight" : n === 12 ? "noon" : hourText(n));
    const parts = [el("div", { class: "chart spellcard" },
      el("div", { class: "statusline" }, el("strong", {}, "Network Health"), el("span", { class: "small" }, "what the network says about itself, sensors included")),
      el("p", { class: "spelltitle" }, title), el("p", { style: "margin:0;line-height:1.5" }, under + stale),
      s.days.length > 15 && paint ? this._responseChips(s.days.length - 1, paint) : null,
      el("h4", { class: "spellhead" }, daily ? "Each Day" : `Each Hour Since ${squareDay(rows[0].day)}`), grid, told, legend,
      (s.busiest || []).length ? el("p", { style: "margin:0;line-height:1.5" }, `Most bad hours are from ${listWords(s.busiest.map(([a, b]) => `${hour(a)} to ${hour(b)}`))}.`) : null)];

    if (spells.length) {
      const all = this._spellsAll === true;
      const list = el("div", { class: "spells" }, ...(all ? spells : spells.slice(0, 6)).map((one) => {
        const also = [...this._namedTimes(one.offline || [], "was unavailable"), ...this._namedTimes(one.rejoined || [], "rejoined", one.rejoined_more)];
        return el("div", { class: "spell" }, el("div", {}, el("strong", {}, this._spellWhen(one.start, one.end)),
          el("div", { class: "small" }, `${count(one.hours, "hour")}, ${one.share === null ? "" : `${percent(one.share)} got no answer, `}${count(one.failed, "failed command")}`)),
        el("div", also.length ? {} : { class: "muted" }, ...(also.length ? also : ["Nothing else was seen."])));
      }));
      parts.push(el("h3", { class: "section" }, `Bad Spells (${spells.length})`),
        small(`An hour is bad when ${percent(s.limit)} or more of the messages got no answer. That is ${s.limit > 0.0501 ? "three times what is usual in this house" : "far above what is usual in this house"}.`), list,
        spells.length > 6 ? el("button", { class: "chip", type: "button", style: "align-self:flex-start", onclick: () => { this._spellsAll = !all; paint(); } }, all ? "Show the Newest 6" : `Show All ${spells.length}`) : null);
    }
    if ((s.turning || []).length) {
      parts.push(el("h3", { class: "section" }, "What Keeps Turning Up"),
        small(`${percent(s.share_inside)} of the hours in the last four weeks were in a bad spell. These turned up in bad spells more often than chance would give. BY CHANCE is about how many there would be by luck alone. That doesn't show which causes the other.`),
        el("div", { class: "scroll" }, el("table", { class: "turning", "data-shares": "even" },
          el("thead", {}, el("tr", {}, ...["WHAT HAPPENED", "HOURS", "IN A BAD SPELL", "BY CHANCE"].map((h) => el("th", {}, h)))),
          el("tbody", {}, ...s.turning.map((one) => el("tr", {}, el("td", {}, one.device_id ? this._nameLink(one.name, one.device_id) : one.name, one.what === "rejoined" ? " rejoined" : " was unavailable"),
            el("td", {}, String(one.hours)), el("td", { style: "font-weight:600" }, String(one.inside)), el("td", {}, String(Math.round(one.chance)))))))));
    }
    const [now, before] = s.weeks || [];
    if (now && now.answered + now.unanswered) {
      const share = (w) => (w.answered + w.unanswered ? percent(w.unanswered / (w.answered + w.unanswered)) : "Not counted yet");
      parts.push(...this._weekTable(now, before, [["Messages with no answer", share],
        ...(learning ? [] : [["Bad hours", (w) => (w.judged ? `${percent(w.bad / w.judged)}, ${w.bad} of ${w.judged}` : "Not counted yet")]]),
        ["Failed commands a day", (w) => aDay(w, "failed", w.counted)],
        ...(now.rejoined === null ? [] : [["Rejoins a day", (w) => aDay(w, "rejoined", w.rejoin_hours)]])]));
    }
    parts.push(...this._rejoined(s.rejoins));
    return parts.filter(Boolean);
  }

  _weekTable(now, before, rows) {
    const both = now.enough && before.enough;
    return [el("h3", { class: "section" }, "This Week and Last Week"),
      both ? null : el("p", { class: "small", style: "margin:0;line-height:1.5" }, "The week before is shown once three days of it have been counted."),
      el("div", { class: "scroll" }, el("table", { class: "weeks", "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...["", "LAST 7 DAYS", ...(both ? ["7 DAYS BEFORE"] : [])].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map(([name, of]) => el("tr", {}, el("td", {}, name), el("td", {}, of(now)), both ? el("td", {}, of(before)) : null)))))].filter(Boolean);
  }

  // A device's link, or what stands in its place in words of its own.
  _whoLink(one) {
    return one.device_id ? this._nameLink(one.name, one.device_id) : one.name[0].toUpperCase() + one.name.slice(1);
  }

  _rejoined(list) {
    if (!(list || []).length) return [];
    const compared = list.some((one) => one.before !== null);
    const words = { new: "New", more: "More often", fewer: "Less often" };
    const rate = (v) => (v > 0 && v < 1 ? "under 1" : String(Math.round(v)));
    return [el("h3", { class: "section" }, "Devices That Rejoined"),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, "A device that rejoins many times a day keeps losing its way to the network. One that has just begun to is the one to look at first. A device also rejoins when you change its battery or its power comes back."),
      el("div", { class: "scroll" }, el("table", { class: "rejoins", "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...["DEVICE", "TIMES A DAY", ...(compared ? ["THE WEEK BEFORE", "CHANGE"] : [])].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...list.map((one) => el("tr", {}, el("td", {}, this._whoLink(one)), el("td", {}, rate(one.a_day)),
          compared ? el("td", {}, one.before === null ? "" : rate(one.before)) : null,
          compared ? el("td", { style: one.change === "fewer" ? "color:var(--success-color, #43a047)" : one.change ? `color:${MISSED_COLOUR}` : "" }, words[one.change] || "About the same") : null)))))];
  }

  // What went wrong in each hour, for a coordinator that does not say how
  // many of its messages got no answer (rule STACK-31).
  _wrongSquares(e, updates, paint) {
    const count = (n, one, many = `${one}s`) => `${countText(n)} ${n === 1 ? one : many}`;
    const all = (cell) => (cell ? cell.reduce((sum, n) => sum + n, 0) : null);
    const list = (cell) => WRONG_WORDS.map(([one, many], at) => (cell[at] ? count(cell[at], one, many) : null)).filter(Boolean);
    const say = (cell) => (!cell ? "nothing was counted." : all(cell) ? `${listWords(list(cell))}.` : "nothing went wrong.");
    const daily = e.days.length > 15 && !(typeof this._range === "number" && this._range <= 14);
    const steps = daily ? [1, 10, 50] : [1, 3, 10];
    const colour = (v) => (v === null || v === undefined ? "transparent" : SPELL_COLOURS[steps.filter((n) => v >= n).length]);
    const rows = typeof this._range === "number" && this._range < e.squares.length ? e.squares.slice(-this._range) : e.squares;
    const { grid, told, marked } = this._squares({
      daily, updates, rows, days: e.days, colour, of: (d) => all(d.wrong), cell: all, day: (d) => say(d.wrong), hour: (v) => say(v), label: "What went wrong",
    });
    const swatch = (style, words) => el("span", {}, el("span", { class: "squarekey", style }), words);
    const [now] = e.weeks;
    const week = [now.failed, now.rejoined, now.offline, now.coordinator];
    return el("div", { class: "chart spellcard" },
      el("div", { class: "statusline" }, el("strong", {}, "Network Health"), el("span", { class: "small" }, "what the network says about itself, sensors included")),
      el("p", { class: "spelltitle" }, all(week) ? `${listWords(list(week))} in the last 7 days` : "Nothing went wrong in the last 7 days"),
      el("p", { style: "margin:0;line-height:1.5" }, "This coordinator doesn't say how many of its messages got no answer. Each square counts what Zigbee2MQTT saw go wrong: failed commands, rejoins, routers that went offline, and faults of the coordinator."),
      e.days.length > 15 && paint ? this._responseChips(e.days.length - 1, paint) : null,
      el("h4", { class: "spellhead" }, daily ? "Each Day" : `Each Hour Since ${squareDay(rows[0].day)}`), grid, told,
      el("div", { class: "legend" }, swatch(`background:${SPELL_COLOURS[0]}`, "nothing went wrong"), swatch(`background:${SPELL_COLOURS[1]}`, `under ${steps[1]}`),
        swatch(`background:${SPELL_COLOURS[2]}`, `${steps[1]} to ${steps[2] - 1}`), swatch(`background:${SPELL_COLOURS[3]}`, `${steps[2]} or more`),
        marked ? swatch(`border:2px solid ${UPDATE_COLOUR}`, "a change to this network") : null, swatch("border:1px solid var(--divider-color)", "nothing was counted")));
  }

  // What Zigbee2MQTT saw happen, whatever coordinator it has (rule
  // STACK-31). `spells` is whether the bad spells above have told the week
  // and the rejoins.
  _networkEvents(e, spells, paint) {
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const who = (one) => this._whoLink(one);
    const table = (kind, shares, heads, rows) => el("div", { class: "scroll" }, el("table", { class: kind, "data-shares": shares },
      el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((cells) => el("tr", {}, ...cells.map((cell) => el("td", {}, cell)))))));
    const value = (v) => (v === null ? "Not counted yet" : countText(v));
    const meant = (name, means) => el("span", {}, name, el("span", { class: "small", style: "display:block;line-height:1.4" }, means));
    const parts = [];
    const [now, before] = e.weeks;
    if (!spells) {
      if (now.counted) {
        parts.push(...this._weekTable(now, before, [["Failed commands a day", (w) => aDay(w, "failed", w.counted)], ["Rejoins a day", (w) => aDay(w, "rejoined", w.rejoin_hours)],
          ["Times a router went offline", (w) => value(w.offline)], ["Faults of the coordinator", (w) => value(w.coordinator)]]));
      }
      parts.push(...this._rejoined(e.rejoins));
    }
    if (e.availability === false || e.offline.length) {
      parts.push(el("h3", { class: "section" }, "Routers That Went Offline"), e.availability === false
        ? small("Zigbee2MQTT says when a router goes offline only while its Availability is on. Turn it on in Zigbee2MQTT, Settings, Availability.")
        : small("A router passes on the messages of other devices. When you unplug one, or switch off its power at the wall, those devices have to find another way."));
      if (e.offline.length) {
        parts.push(table("offline", "even", ["ROUTER", "LAST 7 DAYS", ...(before.enough ? ["7 DAYS BEFORE"] : []), "LAST TIME"],
          e.offline.map((one) => [who(one), countText(one.times), ...(before.enough ? [countText(one.before)] : []), moment(one.last)])));
      }
    }
    if (e.reasons.length) {
      parts.push(el("h3", { class: "section" }, "Why Commands Failed"), small("In the last 14 days, by the reason Zigbee2MQTT gave."),
        table("reasons", "happened", ["REASON", "TIMES", "DEVICES", "LATEST"], e.reasons.map((one) => [
          meant(one.why[0].toUpperCase() + one.why.slice(1), FAILURE_WORDS[one.why] || FAILURE_WORDS.other), countText(one.times), countText(one.devices), moment(one.last)])));
    }
    if (e.roles.length) {
      parts.push(el("h3", { class: "section" }, "Routers and Other Devices"),
        small("The last 7 days. Trouble at the routers reaches the devices that connect through them. Trouble at the other devices is often their own signal or battery."),
        table("roles", "even", ["", "DEVICES", "MESSAGES A DAY", "FAILED COMMANDS", "REJOINS"], e.roles.map((one) => [
          one.role === "routers" ? "Routers" : "Other devices", ...[one.devices, one.a_day, one.failed, one.rejoined].map(countText)])));
    }
    if (e.talkers.length) {
      const share = (v) => (v < 0.01 ? "under 1%" : `${Math.round(100 * v)}%`);
      parts.push(el("h3", { class: "section" }, "Busiest Devices"),
        small("The devices that sent the most messages in the last 7 days. One that sends far more than the rest can slow the others down, and uses up its battery if it has one."),
        table("talkers", "even", ["DEVICE", "MESSAGES A DAY", "SHARE OF ALL"], e.talkers.map((one) => [who(one), countText(one.a_day), share(one.share)])));
    }
    if (e.latest.length) {
      // A row for each device and each reason, however often it came.
      const words = (one) => `${HAPPENED_WORDS[one.what] || one.why}${HAPPENED_WHY.includes(one.what) ? `: ${one.why}` : ""}${timesSince(one)}`;
      parts.push(...this._latestEvents(e.latest, words, paint));
    }
    const own = OWN_FIGURES.filter(([key]) => (e.figures.rows[key] || []).some(Boolean));
    if (own.length) {
      const both = e.figures.enough;
      const figure = (key, v) => (v !== null && key === "memory" ? `${countText(v)} MB` : value(v));
      parts.push(el("h3", { class: "section" }, "Zigbee2MQTT and Its Coordinator"),
        table("ownfigures", "happened", ["WHAT", "LAST 7 DAYS", ...(both ? ["7 DAYS BEFORE"] : [])], own.map(([key, name, means]) => {
          const [new7, old7] = e.figures.rows[key];
          return [meant(name, means), figure(key, new7), ...(both ? [figure(key, old7)] : [])];
        })));
    }
    return parts.filter(Boolean);
  }

  // The events of a network, a row for each device and each reason, the
  // newest first (rules STACK-31, STACK-32).
  _latestEvents(rows, words, paint) {
    const all = this._eventsAll === true;
    return [el("h3", { class: "section" }, "Latest Events"),
      el("div", { class: "scroll" }, el("table", { class: "latest", "data-shares": "happened" },
        el("thead", {}, el("tr", {}, ...["LATEST", "DEVICE", "WHAT HAPPENED"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...(all ? rows : rows.slice(0, 10)).map((one) => el("tr", {}, el("td", {}, moment(one.at)), el("td", {}, this._whoLink(one)), el("td", {}, words(one))))))),
      rows.length > 10 ? el("button", { class: "chip", type: "button", style: "align-self:flex-start", onclick: () => { this._eventsAll = !all; paint(); } }, all ? "Show the Newest 10" : `Show All ${rows.length}`) : null].filter(Boolean);
  }

  // Why some of ZHA's devices have no route (rule STACK-27).
  _unplacedWords(u) {
    const devices = (n) => `${n} ${n === 1 ? "device" : "devices"}`;
    const all = u.heard + u.silent;
    const parts = [`${devices(all)} ${all === 1 ? "has" : "have"} no known route.`];
    if (u.heard) {
      const these = u.battery === u.heard ? `${u.heard === 1 ? "" : "all "}on batteries` : u.battery ? `${u.battery} of them on batteries` : "";
      parts.push(`${u.heard} ${u.heard === 1 ? "was" : "were"} heard in the last day${these ? `, ${these}` : ""}.`,
        u.deconz ? "They are working. A ConBee or RaspBee coordinator does not tell ZHA which battery devices connect straight to it, so these most likely do."
          : "They are working, but no router named them when ZHA last asked.");
    }
    if (u.silent) parts.push(`${u.silent} ${u.silent === 1 ? "has" : "have"} been silent for more than a day.`);
    return parts.join(" ");
  }

  // What happened on a ZHA network (rule STACK-33).
  _zhaHappened(z, paint) {
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const table = (kind, list, head) => {
      const compared = list.some((one) => one.before !== null);
      return el("div", { class: "scroll" }, el("table", { class: kind, "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...[head, "LAST 7 DAYS", ...(compared ? ["7 DAYS BEFORE"] : []), "LAST TIME"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...list.map((one) => el("tr", {}, el("td", {}, this._whoLink(one)), el("td", {}, countText(one.times)),
          compared ? el("td", {}, countText(one.before || 0)) : null, el("td", {}, one.last ? moment(one.last) : ""))))));
    };
    const parts = [el("div", { class: "chart zhahealth" },
      el("div", { class: "statusline" }, el("strong", {}, "Network Health"), el("span", { class: "small" }, "what happened on the network, sensors included")),
      el("p", { style: "margin:0;line-height:1.5" }, z.latest.length ? `Recorded since ${moment(z.since)}.` : `No device has rejoined and no router has gone offline since ${moment(z.since)}, when Device Sentinel began to record.`))];
    if (z.rejoins.length) {
      parts.push(el("h3", { class: "section" }, "Devices That Rejoined"),
        small("A device that rejoins again and again keeps losing its way to the network. ZHA says so only when the device comes back under a new network address, so there can be more rejoins than are shown here."),
        table("rejoins", z.rejoins, "DEVICE"));
    }
    if (z.offline.length) {
      parts.push(el("h3", { class: "section" }, "Routers That Went Offline"),
        small("A router passes on the messages of other devices. ZHA calls one offline once it has been silent for about two hours and does not answer. When you unplug one, or switch off its power at the wall, the devices that connect through it have to find another way."),
        table("offline", z.offline, "ROUTER"));
    }
    if (z.latest.length) parts.push(...this._latestEvents(z.latest, (one) => `${ZHA_WORDS[one.what] || one.what}${timesSince(one)}`, paint));
    return parts;
  }

  // Network Health for Wi-Fi: who dropped off, when, and which access
  // point each device uses (rule STACK-36).
  _wifiHealth(w, paint) {
    const count = (n, one, many = `${one}s`) => `${countText(n)} ${n === 1 ? one : many}`;
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const table = (kind, shares, heads, rows) => el("div", { class: "scroll" }, el("table", { class: kind, "data-shares": shares },
      el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((cells) => el("tr", {}, ...cells.map((cell) => el("td", {}, cell)))))));
    const more = (n) => (n ? [small(`And ${count(n, "more device")}.`)] : []);
    const dbm = (v) => `${Math.round(v)} dBm`;
    const [now, before] = w.weeks;
    const away = (seconds) => (seconds ? span(seconds) : "None");
    const down = new Set(w.down);
    const downDays = new Set(w.down.map((h) => h.slice(0, 10)));
    const steps = [1, 3, 10];
    const DOWN = 1000;
    // A cell holds its hour's key beside its count, for the names.
    const hours = w.squares.map((d) => ({ day: d.day, cells: d.cells.map((n, at) => ({ n, key: `${d.day} ${String(at).padStart(2, "0")}` })) }));
    const colour = (v) => (v === null || v === undefined ? "transparent" : SPELL_COLOURS[steps.filter((n) => v >= n).length]);
    const value = (n, lost) => (lost ? DOWN + (n || 0) : n);
    const say = (n, lost, names) => `${lost ? "Wi-Fi was down. " : ""}${n === null ? "Home Assistant was not running." : n
      ? `${count(n, "device")} dropped off${names ? `: ${listWords([...names.names, ...(names.more ? [`${names.more} more`] : [])])}` : ""}.` : lost ? "No other device dropped off." : "no device dropped off."}`;
    const drawn = (daily) => this._squares({
      daily, updates: [], rows: hours, days: w.days, colour, of: (d) => value(d.devices, downDays.has(d.day)), cell: (c) => value(c.n, down.has(c.key)),
      day: (d) => say(d.devices, downDays.has(d.day)), hour: (c) => say(c.n, down.has(c.key), w.names[c.key]), label: "Devices that dropped off", from: w.since,
    });
    const hourly = drawn(false), each = w.days.length > WIFI_DAYS_LEAST ? drawn(true) : null;
    const swatch = (style, words) => el("span", {}, el("span", { class: "squarekey", style }), words);
    const title = w.recent.length ? `${count(w.recent.length, "device")} dropped off in the last hour`
      : now.dropped > 1 && now.drops === now.dropped ? `${count(now.dropped, "device")} each dropped off once in the last 7 days`
      : now.drops ? `${count(now.dropped, "device")} dropped off ${now.drops === 1 ? "once" : now.drops === 2 ? "twice" : `${countText(now.drops)} times`} in the last 7 days` : "No device dropped off in the last 7 days";
    const parts = [el("div", { class: "chart spellcard wifihealth" },
      el("div", { class: "statusline" }, el("strong", {}, "Network Health"), el("span", { class: "small" }, `of its ${count(w.devices, "device")}`)),
      el("p", { class: "spelltitle" }, title),
      el("p", { style: "margin:0;line-height:1.5" }, "A device has dropped off when it is unavailable for three minutes or longer. Each square is the number of devices that dropped off."),
      el("h4", { class: "spellhead" }, `Each Hour Since ${squareDay(hours[0].day)}`), hourly.grid, hourly.told,
      ...(each ? [el("h4", { class: "spellhead" }, "Each Day"), w.days.length > 15 && paint ? this._responseChips(w.days.length - 1, paint) : null, each.grid, each.told] : []),
      el("div", { class: "legend" }, swatch(`background:${SPELL_COLOURS[0]}`, "none dropped off"), swatch(`background:${SPELL_COLOURS[1]}`, "1 or 2"),
        swatch(`background:${SPELL_COLOURS[2]}`, "3 to 9"), swatch(`background:${SPELL_COLOURS[3]}`, w.down.length ? "10 or more, or Wi-Fi was down" : "10 or more"),
        swatch("border:1px solid var(--divider-color)", "nothing was counted")))];
    if (w.lost.length) {
      parts.push(el("h3", { class: "section" }, "Dropped Off Together"),
        small("When several devices drop off within two minutes of each other, look at the router or the access point first, and not at the devices."),
        table("together", "together", ["WHEN", "HOW LONG", "DEVICES"], w.lost.map((one) => [moment(one.at),
          one.now === one.count ? "Away now" : one.now ? `${one.now} away now` : one.shortest === one.longest || span(one.shortest) === span(one.longest) ? span(one.longest) : `${span(one.shortest)} to ${span(one.longest)}`,
          el("span", {}, el("strong", {}, count(one.count, "device")), one.point ? (one.on_point === one.count ? `, all on ${one.point}: ` : `, ${one.on_point} of them on ${one.point}: `) : ": ",
            ...one.devices.flatMap((d, at) => [at ? ", " : "", this._nameLink(d.name, d.device_id)]), one.more ? `, and ${one.more} more` : "")])));
    }
    if (w.drops.rows.length) {
      const compared = before.enough, signals = w.drops.rows.some((one) => one.signal);
      parts.push(el("h3", { class: "section" }, "Devices That Dropped Off"),
        small(signals ? "A device whose signal was well below its usual one as it dropped off most likely has trouble reaching the access point. If its signal was as strong as usual, check its power and its firmware first. One that is always weak can drop off at any time." : "One device that drops off alone, again and again, has a weak signal or a problem of its own."),
        table("dropped", "dropped", ["DEVICE", "LAST 7 DAYS", ...(compared ? ["7 DAYS BEFORE"] : []), "TIME AWAY", ...(signals ? ["SIGNAL AS IT DROPPED"] : []), "LAST TIME"],
          w.drops.rows.map((one) => [this._nameLink(one.name, one.device_id), countText(one.times), ...(compared ? [countText(one.before || 0)] : []), away(one.away),
            ...(signals ? [one.signal ? `${dbm(one.signal[0])}, usually ${dbm(one.signal[1])}` : ""] : []), one.now ? `Away now, since ${moment(one.last)}` : one.last ? moment(one.last) : ""])),
        ...more(w.drops.more));
    }
    const moves = (week) => (week.moves === null ? "Not kept" : `${week.moves_least ? "At least " : ""}${countText(week.moves)}`);
    parts.push(...this._weekTable({ ...now, enough: true }, before, [["Devices that dropped off", (x) => countText(x.dropped)], ["Times a device dropped off", (x) => countText(x.drops)],
      ["Time away, all devices together", (x) => away(x.away)], ["Wi-Fi outages", (x) => countText(x.outages)],
      ...(now.moves === null ? [] : [["Moves between access points", moves]]),
      ...(now.signal === null ? [] : [["Signal of the middle device", (x) => (x.signal === null ? "Not counted yet" : dbm(x.signal))]])]));
    const p = w.points;
    if (p) {
      parts.push(el("h3", { class: "section" }, "Access Points"),
        small(`The access point each device uses, as your router reports it.${p.unnamed ? ` It does not say so for ${count(p.unnamed, "device")}.` : ""}`),
        table("points", "even", ["ACCESS POINT", "DEVICES ON IT", "TIMES A DEVICE LEFT IT, LAST 7 DAYS"], p.points.map((one) => [one.name, countText(one.devices), countText(one.left)])));
      if (p.emptied.length) {
        parts.push(el("h3", { class: "section" }, "Access Points That Lost Most of Their Devices"),
          small("Most of its devices moved to another access point within a few minutes. The access point restarted, or its own connection failed."),
          table("emptied", "even", ["WHEN", "ACCESS POINT", "DEVICES THAT LEFT"], p.emptied.map((one) => [moment(one.at), one.point, `${one.devices} of ${one.of}`])));
      }
      if (p.movers.length) {
        const compared = p.movers.some((one) => one.before !== null);
        const times = (n, least) => (n === null ? "Not kept" : `${least ? "At least " : ""}${countText(n)}`);
        parts.push(el("h3", { class: "section" }, "Devices That Changed Access Point"),
          small("A device that stays in one place has little reason to change. One that keeps changing is about as far from one access point as from the other, and can be unreachable for a moment at each change. If your router can lock a device to an access point, do that for the ones at the top."),
          table("movers", "even", ["DEVICE", "LAST 7 DAYS", ...(compared ? ["7 DAYS BEFORE"] : []), "MOSTLY BETWEEN", "LAST TIME"], p.movers.map((one) => [
            this._nameLink(one.name, one.device_id), times(one.times, one.least), ...(compared ? [times(one.before, one.before_least)] : []), one.between ? one.between.join(" and ") : "Several", moment(one.last)])),
          ...(p.more ? [small(`${count(p.more, "other device")} changed less often.`)] : []));
      }
    }
    if (w.signals.length) {
      const compared = w.signals.some((one) => one.before !== null);
      const change = (one) => { const by = Math.round(one.now) - Math.round(one.before); return by <= -6 ? el("span", { style: `color:${MISSED_COLOUR}` }, "Weaker") : by >= 6 ? el("span", { style: "color:var(--success-color, #43a047)" }, "Stronger") : "About the same"; };
      parts.push(el("h3", { class: "section" }, "Weakest Signals"),
        table("signals", "even", ["DEVICE", "LAST 7 DAYS", ...(compared ? ["7 DAYS BEFORE", "CHANGE"] : [])], w.signals.slice(0, 10).map((one) => [
          this._nameLink(one.name, one.device_id), dbm(one.now), ...(compared ? (one.before === null ? ["", ""] : [dbm(one.before), change(one)]) : [])])));
    }
    return parts.filter(Boolean);
  }

  // The middle signal of a network's devices by the day, and the range
  // half of them were in (rule STACK-33).
  _signalByDay(s, wifi) {
    const shown = typeof this._range === "number" && this._range < s.days.length ? s.days.slice(-this._range) : s.days;
    const skipped = s.days.length - shown.length;
    const first = new Date(`${s.first}T12:00:00`);
    const day = (i) => fmtDay(new Date(first.getFullYear(), first.getMonth(), first.getDate() + skipped + i), { local: true });
    const there = shown.filter(Boolean);
    if (there.length < 2) return [];
    const at = (value) => `${Math.round(value)} dBm`;
    const last = shown.length - 1;
    const { g, x, y } = this._dayLines(shown.length, there.flatMap((d) => [d[1], d[2]]), day, "The network's middle signal each day");
    g.classList.add("signaldays");
    // A day without enough devices is a gap, never a line drawn across it.
    let run = [];
    const draw = () => {
      if (run.length > 1) {
        g.append(svg("path", { class: "signalband", fill: NEEDLESS_COLOUR, "fill-opacity": 0.25,
          d: `M${run.map((i) => `${x(i).toFixed(1)},${y(shown[i][2]).toFixed(1)}`).join(" L")} L${[...run].reverse().map((i) => `${x(i).toFixed(1)},${y(shown[i][1]).toFixed(1)}`).join(" L")} Z` }),
        svg("path", { class: "signalline", fill: "none", stroke: NEEDLESS_COLOUR, "stroke-width": 2, "stroke-linejoin": "round", d: `M${run.map((i) => `${x(i).toFixed(1)},${y(shown[i][0]).toFixed(1)}`).join(" L")}` }));
      } else if (run.length) g.append(svg("circle", { cx: x(run[0]), cy: y(shown[run[0]][0]), r: 3, fill: NEEDLESS_COLOUR }));
      run = [];
    };
    shown.forEach((d, i) => { if (d) run.push(i); else draw(); });
    draw();
    if (shown[last]) g.append(svg("circle", { cx: x(last), cy: y(shown[last][0]), r: 4.5, fill: NEEDLESS_COLOUR }), svg("text", { x: x(last) + 9, y: y(shown[last][0]) + 4, class: "axis" }, at(shown[last][0])));
    const info = el("p", { class: "signalday", style: "margin:0;line-height:1.5", "aria-live": "polite" });
    const tell = (i) => {
      const d = shown[i];
      info.textContent = d ? `${day(i)}: the middle device was at ${at(d[0])}, and half of the ${d[3]} devices were between ${at(d[1])} and ${at(d[2])}.` : `${day(i)}: too few devices were heard.`;
    };
    this._dayColumns(g, x, shown.length, tell);
    tell(last);
    return [el("div", { class: "chart signalbyday" },
      el("div", { class: "statusline" }, el("strong", {}, "Signal by Day"), el("span", { class: "small" }, `of its ${s.devices} devices with a signal sensor`)),
      el("p", { style: "margin:0;line-height:1.5" }, `The line is the middle device's signal. Half of the devices are in the shaded band. Higher is stronger. A line that falls for the whole network points to ${wifi ? "the router, an access point or new interference" : "the coordinator, its antenna or new interference near it"}, and not to one device.`),
      info, g,
      wifi ? null : el("p", { class: "small", style: "margin:0;line-height:1.5" }, "For a device that goes through a router, its signal is that of the last step, from that router to the coordinator."))];
  }

  // What happened on a Z-Wave network, as Z-Wave JS said it (rule
  // STACK-32): listened to from when Measure Network Health came on.
  _zwaveHappened(z, paint) {
    const words = (one) => {
      if (one.what === "route_failed") return el("span", {}, "A message did not get through between ", ...one.between.flatMap((each, at) => [at ? " and " : "", each.device_id ? this._nameLink(each.name, each.device_id) : each.name]), timesSince(one));
      const said = `${ZWAVE_WORDS[one.what] || one.what}${timesSince(one)}`;
      if (!ZWAVE_LASTED.includes(one.what)) return said;
      const [least, most] = one.lasted.map((seconds) => (seconds < 1 ? "under a second" : span(seconds)));
      const lasted = one.lasted.length ? ` ${one.what === "went_dead" ? "It was dead for" : "It lasted"} ${least === most ? least : `${least} to ${most}`}.` : "";
      return `${said}.${lasted}${one.now ? one.what === "went_dead" ? " It is dead now." : " It is not over." : ""}`;
    };
    return [el("div", { class: "chart zwavehealth" },
      el("div", { class: "statusline" }, el("strong", {}, "Network Health"), el("span", { class: "small" }, "what the network says about itself, sensors included")),
      el("p", { style: "margin:0;line-height:1.5" }, z.latest.length ? `Recorded since ${moment(z.since)}.` : `No device has gone dead and the controller has had no trouble since ${moment(z.since)}, when Device Sentinel began to record.`),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, "Z-Wave calls a device dead when it doesn't confirm a command. One that goes dead and comes back within seconds often has a weak connection.")),
    ...this._zwaveWeek(z.devices, paint), ...this._zwaveWeeks(z.weeks),
    ...(z.latest.length ? this._latestEvents(z.latest, words, paint) : []), ...this._noiseByDay(z.noise)];
  }

  // Each Z-Wave device's last seven days, the ones with the most trouble
  // first (rule STACK-34).
  _zwaveWeek(list, paint) {
    if (!(list || []).length) return [];
    const trouble = (one) => one.dead + (one.missed || 0) + one.no_reply + one.dropped + one.unread;
    const some = list.filter((one) => trouble(one) || one.now);
    const all = this._zwaveAll === true;
    const shown = all ? list : some;
    const red = (n) => el("td", { style: n ? `color:${MISSED_COLOUR}` : "" }, n ? countText(n) : "0");
    const parts = [el("h3", { class: "section" }, "Your Devices, Last 7 Days"),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, "Look first at a device that went dead or missed commands. Z-Wave doesn't count a command as lost when the device wasn't there, so a device can go dead with a 0 under No Reply.")];
    if (!shown.length) parts.push(el("p", { style: "margin:0;line-height:1.5" }, `No trouble with any of your ${list.length} devices.`));
    else {
      parts.push(el("div", { class: "scroll" }, el("table", { class: "zwaveweek", "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...["DEVICE", "WENT DEAD", "MISSED COMMANDS", "NO REPLY", "NOT READABLE", "SLOWEST REPLY"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...shown.map((one) => el("tr", {}, el("td", {}, this._whoLink(one), one.now ? el("span", { class: "small" }, " dead now") : null), red(one.dead),
          one.missed === null ? el("td", { class: "muted" }, "Not timed") : red(one.missed), red(one.no_reply + one.dropped), red(one.unread),
          el("td", {}, one.slowest_ms ? speedText(one.slowest_ms) : "\u2013")))))),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, "No reply: the device took the command and didn't send the answer, or the command could not be sent. Not readable: a message from the device arrived damaged. Both point to a weak connection."));
    }
    if (list.length > some.length) {
      parts.push(el("button", { class: "chip", type: "button", style: "align-self:flex-start", onclick: () => { this._zwaveAll = !all; paint(); } },
        all ? "Show Only Those With Trouble" : `Show All ${list.length}`));
    }
    return parts;
  }

  // The network's week beside the one before (rule STACK-34).
  _zwaveWeeks(weeks) {
    if (!weeks) return [];
    const rows = ZWAVE_WEEK.filter(([name]) => weeks[name] && (weeks[name][0] || weeks[name][1] || ["dead", "received"].includes(name)));
    if (!rows.length) return [];
    const compared = rows.some(([name]) => weeks[name][1] !== null);
    const meant = (name, means) => el("span", {}, name, el("span", { class: "small", style: "display:block;line-height:1.4" }, means));
    return [el("h3", { class: "section" }, compared ? "This Week and Last Week" : "This Week"),
      compared ? null : el("p", { class: "small", style: "margin:0;line-height:1.5" }, "The week before is added once Device Sentinel has counted two whole weeks."),
      el("div", { class: "scroll" }, el("table", { class: "zwaveweeks", "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...["", "LAST 7 DAYS", ...(compared ? ["7 DAYS BEFORE"] : [])].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map(([name, words, help]) => el("tr", {}, el("td", {}, meant(words, help)), el("td", {}, countText(weeks[name][0])),
          compared ? el("td", {}, weeks[name][1] === null ? "Not counted yet" : countText(weeks[name][1])) : null)))))].filter(Boolean);
  }

  // The radio noise the controller hears, a line for each channel (rule
  // STACK-34).
  _noiseByDay(noise) {
    if (!noise || !noise.channels.some((one) => one.days.filter(Boolean).length > 1)) return [];
    const range = (days) => (typeof this._range === "number" && this._range < days.length ? days.slice(-this._range) : days);
    const length = range(noise.channels[0].days).length;
    const skipped = noise.channels[0].days.length - length;
    const first = new Date(`${noise.first}T12:00:00`);
    const day = (i) => fmtDay(new Date(first.getFullYear(), first.getMonth(), first.getDate() + skipped + i), { local: true });
    const lines = noise.channels.map((one, at) => ({ ...one, days: range(one.days), colour: CHANNEL_COLOURS[at] }));
    const { g, x, y } = this._dayLines(length, lines.flatMap((one) => one.days.filter(Boolean).map((d) => d[0])), day, "The radio noise on each channel by day");
    // Two channels with the same noise: the one on top is dashed, so the one
    // it covers shows between.
    const covers = (one, under) => {
      const both = one.days.flatMap((d, i) => (d && under.days[i] ? [Math.abs(y(d[0]) - y(under.days[i][0]))] : []));
      return both.length > 1 && both.filter((gap) => gap < 2.5).length * 2 >= both.length;
    };
    for (const [at, one] of lines.entries()) {
      const dash = lines.slice(0, at).some((under) => covers(one, under)) ? "9 9" : null;
      let run = [];
      const draw = () => {
        if (run.length > 1) g.append(svg("path", { class: "noiseline", "stroke-dasharray": dash, fill: "none", stroke: one.colour, "stroke-width": 2, "stroke-linejoin": "round", d: `M${run.map((i) => `${x(i).toFixed(1)},${y(one.days[i][0]).toFixed(1)}`).join(" L")}` }));
        else if (run.length) g.append(svg("circle", { cx: x(run[0]), cy: y(one.days[run[0]][0]), r: 3, fill: one.colour }));
        run = [];
      };
      one.days.forEach((d, i) => { if (d) run.push(i); else draw(); });
      draw();
    }
    const info = el("p", { class: "noiseday", style: "margin:0;line-height:1.5", "aria-live": "polite" });
    const tell = (i) => {
      const said = lines.filter((one) => one.days[i]).map((one) => `channel ${one.channel} ${Math.round(one.days[i][0])} dBm (loudest ${Math.round(one.days[i][1])})`);
      info.textContent = said.length ? `${day(i)}: ${said.join(", ")}.` : `${day(i)}: not measured.`;
    };
    this._dayColumns(g, x, length, tell);
    tell(length - 1);
    return [el("div", { class: "chart noisebyday" },
      el("div", { class: "statusline" }, el("strong", {}, "Radio Noise by Day"), el("span", { class: "small" }, "what your controller hears when nobody is talking")),
      el("p", { style: "margin:0;line-height:1.5" }, "Lower is quieter, and quieter is better. About -90 dBm is quiet for a 500 series stick, -100 dBm for a 700 and -110 dBm for an 800. If a line goes up and stays up, something new near the controller is the likely cause, such as a USB 3 drive or a power supply."),
      info, g, lines.length > 1 ? el("div", { class: "legend" }, ...lines.map((one) => el("span", {}, el("span", { class: "swatch", style: `border-top:3px solid ${one.colour}` }), `channel ${one.channel}`))) : null)];
  }

  // The frame of a line chart in dBm with a day at each step: its lines
  // across, its dates and where each value goes.
  _dayLines(length, values, day, label) {
    const wide = this._chartWide();
    const right = wide - 74;
    const step = (right - 62) / Math.max(1, length - 1);
    const x = (i) => 62 + i * step;
    const least = Math.floor(Math.min(...values) / 10) * 10;
    const most = Math.max(least + 20, Math.ceil(Math.max(...values) / 10) * 10);
    const y = (v) => 190 - ((v - least) / (most - least)) * 164;
    const g = svg("svg", { viewBox: `0 0 ${wide} 220`, role: "img", class: "daylines", "aria-label": `${label}, ${length} days` });
    for (let v = least; v <= most; v += 10) {
      g.append(svg("line", { x1: 62, y1: y(v), x2: right, y2: y(v), stroke: "var(--divider-color)" }), svg("text", { x: 56, y: y(v) + 4, class: "axis", "text-anchor": "end" }, `${v} dBm`));
    }
    const every = Math.max(1, Math.ceil(80 / step));
    for (let i = length - 1; i >= 0; i -= every) g.append(svg("text", { x: Math.max(80, Math.min(right, x(i))), y: 210, class: "axis", "text-anchor": "middle" }, day(i)));
    return { g, x, y };
  }

  // A column for each day of such a chart, which tells the day pointed at.
  _dayColumns(g, x, length, tell) {
    const step = length > 1 ? x(1) - x(0) : 40;
    const lit = svg("line", { y1: 20, y2: 190, x1: 0, x2: 0, stroke: "var(--primary-text-color)", "stroke-opacity": 0.4, opacity: 0 });
    g.append(lit);
    for (let i = 0; i < length; i += 1) {
      const pick = () => { lit.setAttribute("x1", x(i)); lit.setAttribute("x2", x(i)); lit.setAttribute("opacity", 1); tell(i); };
      g.append(svg("rect", { class: "daycolumn", x: x(i) - step / 2, y: 16, width: Math.max(1, step), height: 178, fill: "transparent", onmouseenter: pick, onclick: pick }));
    }
  }

  // What a Zigbee2MQTT network says about itself (rule STACK-28): the
  // share of the coordinator's messages that got no answer, the messages
  // lost on the way, and the devices that lost the most.
  // `response` is the page's Response card: these charts show the same
  // days, so that a day stands under the same day above it.
  _networkHealth(h, response = null, paint = null) {
    const counted = h.days || [];
    const recorded = Math.max(counted.length, response ? (response.commands || []).length : 0) - 1;
    const count = (typeof this._range === "number" ? Math.min(this._range, recorded) : recorded) + 1;
    const days = counted.slice(-count);
    // The days before it began to count are shaded, and say so.
    const untimed = counted.length ? count - days.length : 0;
    for (let i = 0; i < untimed; i += 1) {
      const next = new Date(`${days[0].day}T12:00:00`);
      const day = new Date(next.getFullYear(), next.getMonth(), next.getDate() - 1);
      days.unshift({ day: `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`, before: true });
    }
    const last = days.length - 1;
    const name = (i) => (i === last ? "today" : fmtDay(new Date(`${days[i].day}T12:00:00`), { local: true }));
    const share = (d) => (d.answered + d.unanswered ? (100 * d.unanswered) / (d.answered + d.unanswered) : null);
    // For every 100 messages, so that a busy day and a quiet one compare.
    const hundred = (of) => (d) => (d.answered + d.unanswered ? (100 * (d[of] || 0)) / (d.answered + d.unanswered) : null);
    const [again, busy] = [hundred("sent_again"), hundred("air_busy")];
    const percent = (v) => (v > 0 && v < 1 ? "under 1%" : `${Math.round(v)}%`);
    const plain = (v) => (v > 0 && v < 1 ? "under 1" : countText(Math.round(v)));
    const times = (n) => (n === 1 ? "once" : `${countText(n)} times`);
    const info = el("p", { class: "healthday", style: "margin:0;line-height:1.5", "aria-live": "polite" });
    const lights = [];
    const drawn = new Set();
    const tell = (i) => {
      const d = days[i];
      const when = i === last ? "Today so far" : name(i);
      const parts = [];
      if (d.before) parts.push("Network Health had not begun to count.");
      else if (!d.heard) parts.push("nothing was heard from Zigbee2MQTT.");
      else {
        const missed = share(d);
        if (missed !== null) {
          parts.push(`${percent(missed)} of the coordinator's messages got no answer.`);
          if (d.sent_again) parts.push(`It sent a message again ${times(d.sent_again)}, ${plain(again(d))} for every 100.`);
          if (d.air_busy) parts.push(`The air was busy ${times(d.air_busy)}.`);
        }
        const lost = [[d.lost_from, "from a device"], [d.lost_to, "to a device"]].filter(([n]) => n);
        parts.push(lost.length ? `${lost.map(([n, way], at) => `${countText(n)}${at ? "" : n === 1 ? " message" : " messages"} ${way}`).join(" and ")} ${d.lost_from + d.lost_to === 1 ? "was" : "were"} lost on the way.` : "No message was lost on the way.");
        if (d.not_collected) parts.push(`${countText(d.not_collected)} ${d.not_collected === 1 ? "message was" : "messages were"} never collected.`);
      }
      info.textContent = `${when}: ${parts.join(" ")}`;
    };
    const pick = (i) => {
      this._healthDay = last - i;
      lights.forEach((light) => light(i));
      tell(i);
    };
    // A bar a day, of one or more parts, from the bottom up.
    const chart = (label, parts, unit, inside) => {
      const wide = this._chartWide();
      const right = wide - 10;
      const step = (right - 44) / days.length;
      const x = (i, hour = 12) => 44 + (i + hour / 24) * step;
      const most = Math.max(...days.map((d) => parts.reduce((sum, [of]) => sum + (of(d) || 0), 0)), 0);
      const tick = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 20000, 100000, 1000000].find((t) => most / t <= 4) || Math.ceil(most / 4);
      const high = Math.max(tick * 2, Math.ceil(most / tick) * tick);
      const y = (v) => 190 - (v / high) * 168;
      const g = svg("svg", { viewBox: `0 0 ${wide} 220`, role: "img", "aria-label": label });
      const lit = svg("rect", { class: "dayband", x: 44, y: 16, width: step, height: 174, fill: "var(--primary-text-color)", "fill-opacity": 0.08, opacity: 0 });
      lights.push((i) => { lit.setAttribute("x", x(i, 0)); lit.setAttribute("opacity", 1); });
      g.append(lit);
      for (let v = 0; v <= high; v += tick) {
        g.append(svg("line", { x1: 44, y1: y(v), x2: right, y2: y(v), stroke: "var(--divider-color)" }),
          svg("text", { x: 38, y: y(v) + 4, class: "axis", "text-anchor": "end" }, `${countText(v)}${unit}`));
      }
      if (untimed) {
        const edge = x(untimed, 0);
        g.append(svg("rect", { class: "untimed", x: 44, y: 20, width: edge - 44, height: 170, fill: "var(--secondary-text-color)", "fill-opacity": 0.1 }));
        if (edge - 44 >= 130) g.append(svg("text", { x: (44 + edge) / 2, y: 109, class: "axis", "text-anchor": "middle" }, "not counted yet"));
      }
      const byDay = new Map();
      for (const update of h.updates || []) {
        const slot = days.findIndex((d) => d.day === update.day);
        if (slot < 0) continue;
        if (!byDay.has(slot)) byDay.set(slot, []);
        byDay.get(slot).push(update);
        drawn.add(update);
      }
      const marks = [...byDay].map(([slot, list]) => {
        const at = clockParts(new Date(list[0].at));
        return updateMark(list, x(slot, Number(at.hour) + Number(at.minute) / 60), true);
      });
      g.append(...marks.map(({ node }) => node));
      const width = Math.min(44, Math.max(3, step * 0.62));
      days.forEach((d, i) => {
        let bottom = 190;
        for (const [of, colour, kind] of parts) {
          const v = of(d) || 0;
          if (!v) continue;
          const tall = 190 - y(v);
          const gap = bottom < 190 && tall > 4 ? 2 : 0;
          g.append(svg("rect", { class: kind, x: x(i) - width / 2, y: bottom - tall, width, height: Math.max(1, tall - gap), rx: Math.min(2, tall / 2), fill: colour }));
          const words = inside(v);
          if (tall >= 20 && width >= words.length * 8 + 4) {
            g.append(svg("text", { x: x(i), y: bottom - gap - (tall - gap) / 2 + 5, class: "barcount", "text-anchor": "middle" }, words));
          }
          bottom -= tall;
        }
      });
      const each = Math.max(1, Math.ceil(62 / step));
      for (let i = last; i >= 0; i -= each) g.append(svg("text", { x: Math.max(62, Math.min(right - 18, x(i))), y: 210, class: "axis", "text-anchor": "middle" }, name(i)));
      days.forEach((_d, i) => g.append(svg("rect", { class: "daycolumn", x: x(i, 0), y: 16, width: step, height: 178, fill: "transparent",
        onmouseenter: () => pick(i), onclick: () => pick(i) })));
      return chartWithTips(g, marks, wide);
    };
    const head = (words) => el("h4", { style: "margin:8px 0 0;font-size:14px;font-weight:600" }, words);
    const line = (words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, words);
    const swatch = (style, words) => el("span", {}, el("span", { class: "swatch", style }), words);
    const body = [];
    if (!counted.length) {
      body.push(line("Nothing is counted yet. The first numbers show within an hour."));
    } else {
      if (!response && counted.length > 14 && paint) body.push(this._responseChips(recorded, paint));
      body.push(info);
      if (h.radio) {
        body.push(head("Messages the Coordinator Sent That Got No Answer"),
          line("The router or device that the coordinator speaks to confirms each message. No answer means that the message or its confirmation was lost on this first step. What happens further along the way is not counted here."),
          chart("The share of the coordinator's messages that got no answer, by day", [[share, MISSED_COLOUR, "unansweredbar"]], "%", (v) => percent(v)));
        if (counted.some((d) => d.sent_again)) {
          body.push(head("Messages Sent Again, for Every 100"),
            line("The coordinator tries again when it gets no answer. The number goes up with interference or a weak signal."),
            chart("How many times the coordinator sent a message again for every 100 messages, by day", [[again, SLOW_COLOUR, "againbar"]], "", plain));
        }
        // A few times in a day is nothing to look at: the sentence says it.
        if (counted.some((d) => busy(d) >= 1)) {
          body.push(head("Times the Air Was Busy, for Every 100 Messages"),
            line("The coordinator listens before it sends. This is how often something else, such as Wi-Fi, was using the channel."),
            chart("How often the air was busy for every 100 messages, by day", [[busy, SLOW_COLOUR, "busybar"]], "", plain));
        }
      } else if (!h.log_level) {
        body.push(line("The coordinator has not said how many of its messages got no answer. A Silicon Labs coordinator says it once an hour, and others do not."));
      }
      if (h.routes) {
        body.push(head("Messages Lost on the Way"),
          line("These were lost between a device and the coordinator, in either direction. Zigbee2MQTT passes on a line of its log only once when it repeats, so the real number can be higher."),
          chart("How many messages were lost on the way, by day", [[(d) => d.lost_from, MISSED_COLOUR, "frombar"], [(d) => d.lost_to, LOST_TO_COLOUR, "tobar"], [(d) => d.not_collected, SLOW_COLOUR, "heldbar"]], "", countText),
          el("div", { class: "legend" },
            swatch(`width:11px;height:11px;border:none;background:${MISSED_COLOUR}`, "from a device to the coordinator"),
            swatch(`width:11px;height:11px;border:none;background:${LOST_TO_COLOUR}`, "from the coordinator to a device"),
            swatch(`width:11px;height:11px;border:none;background:${SLOW_COLOUR}`, "a sleeping device did not collect its message")));
      }
      if (drawn.size) {
        body.push(el("div", { class: "legend" }, swatch(`border-top:2px dashed ${UPDATE_COLOUR}`,
          [...drawn].some((u) => u.kind) ? "a change to this network" : "its coordinator or Zigbee2MQTT was updated")));
      }
      const held = this._healthDay;
      const at = held !== null && held !== undefined && last - held >= 0 ? last - held : last;
      if (held !== null && held !== undefined) lights.forEach((light) => light(at));
      tell(at);
      if (h.since && counted.length < 14) body.push(line(`Counted since ${moment(h.since)}.`));
    }
    // Under the bad spells the charts by day are shut until asked for.
    const card = h.spells ? el("details", { class: "devlist healthcard numbers" }, el("summary", {}, "The Numbers by Day"), el("div", { class: "chart" }, ...body))
      : el("div", { class: "chart healthcard" },
        el("div", { class: "statusline" }, el("strong", {}, "Network Health"), el("span", { class: "small" }, "what the network says about itself, sensors included")), ...body);
    if (h.spells) {
      if (this._numbersOpen === true) card.setAttribute("open", "");
      card.addEventListener("toggle", () => { this._numbersOpen = card.open; });
    }
    const draw = paint || (() => this._paintNetworkPage());
    const e = h.events;
    const top = h.spells ? this._badSpells(h.spells, h.updates, draw) : e && e.squares ? [this._wrongSquares(e, h.updates, draw)] : [];
    // What its log leaves out comes before the numbers that lack it
    // (rule STACK-28), and not inside the charts by day, which are shut.
    if (h.log_level) {
      top.unshift(el("div", { class: "chart lognote" }, el("strong", {}, `Zigbee2MQTT's log level is "${h.log_level}"`),
        el("p", { style: "margin:0;line-height:1.5" }, `${h.log_words} Set it to "info", its default, in Zigbee2MQTT: Settings, Advanced, Log level.`)));
    }
    const seen = e ? this._networkEvents(e, Boolean(h.spells), draw) : [];
    // With squares of its own, the card would only say what this
    // coordinator does not tell.
    const cards = e && e.squares && !h.spells && !h.routes && !h.log_level ? [] : [card];
    if (h.spells) top.push(...seen, ...cards);
    else top.push(...cards, ...seen);
    // A router that did not answer is told above where that is all there is.
    top.push(...this._gaveUp(h.failed));
    const rows = e && !h.routes ? [] : h.hardest || [];
    if (!rows.length) return top;
    const heads = [["DEVICE", null], ["LOST FROM IT", "lost_from"], ["LOST TO IT", "lost_to"], ["NOT COLLECTED", "not_collected"], ["DID NOT ANSWER", "no_ping"], ["COMMANDS FAILED", "commands_failed"]]
      .filter(([, field]) => !field || rows.some((r) => r[field]));
    return [...top, el("h3", { class: "section" }, `Most Messages Lost (${rows.length})`),
      el("p", { class: "small", style: "margin:0;line-height:1.5" }, `The devices with the most messages lost in the last ${h.hardest_days} days: those they sent, those sent to them, and those they did not collect. Weak signal, a router that was unplugged, or a sleeping device that wakes too seldom can each be the reason.`),
      el("div", { class: "scroll" }, el("table", { class: "hardest", "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...heads.map(([h4]) => el("th", {}, h4)))),
        el("tbody", {}, ...rows.map((r) => el("tr", {}, ...heads.map(([, field]) => el("td", {}, field ? countText(r[field]) : this._nameLink(r.name, r.device_id))))))))];
  }

  // The messages the coordinator gave up on, and the device they go with
  // (rule STACK-35).
  _gaveUp(f) {
    if (!f) return [];
    const line = (...words) => el("p", { style: "margin:0;line-height:1.5" }, ...words);
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const [now, before] = f.a_day;
    const parts = [el("h3", { class: "section" }, "Messages It Gave Up On"),
      small("Your coordinator tries a message several times, then gives up. It counts these and doesn't say which device they were for. So Device Sentinel compares them, hour by hour, with the messages each device sent."),
      line(now ? `About ${countText(now)} a day in the last 7 days${before === null ? "" : `, and ${before ? `about ${countText(before)}` : "none"} a day in the 7 before`}.` : `None in the last 7 days${before ? `, and about ${countText(before)} a day in the 7 before` : ""}.`)];
    if (now && f.latest.length) parts.push(line(`The last hours: ${f.latest.map(([at, count]) => `${countText(count)} at ${hourText(Number(clockParts(new Date(at)).hour))}`).join(", ")}.`));
    if (f.device) {
      parts.push(line("They go with one device: ", this._whoLink(f.device), `. In the hours it sent the most, ${countText(f.device.busy)} an hour failed. In the hours it sent the least, ${f.device.quiet ? countText(f.device.quiet) : "none"}.`),
        small("This doesn't prove that it is the cause. To find out, take its battery out, or unplug it, for two hours and see if the last hours drop. If they do, pair the device again, or move it closer to a router."));
    } else if (now && f.hours < f.hours_needed) {
      parts.push(small(`To see if they go with one device, Device Sentinel needs ${f.hours_needed} hours of both. It has ${f.hours}.`));
    } else if (now && f.enough) parts.push(small("They don't go with any one device."));
    return parts;
  }

  // A route in words, the device first: each router, and how strong the
  // hop to it is (rule DEV-21).
  _routeWords(path, unit) {
    const said = [];
    for (const hop of path) {
      const strength = strengthText(hop, unit);
      if (strength) said.push(strength);
      said.push(hop.device_id ? this._nameLink(hop.name, hop.device_id) : hop.name);
    }
    if (path.length && !path[path.length - 1].home) said.push("not known");
    return said.flatMap((one, at) => (at ? [" \u2192 ", one] : [one]));
  }

  // Each device's way to the coordinator, on its network's page (rule
  // STACK-27): the button that reads Zigbee2MQTT's map, the weakest
  // routes, the routers, and the routers that changed.
  _networkRoutes(key, name, r) {
    clearTimeout(this._mapTimer);
    if (r.asking) {
      // The answer comes minutes later: the page asks for itself again.
      this._mapTimer = setTimeout(async () => {
        if (!this._view || this._view.kind !== "network" || this._view.id !== key) return;
        const page = await this._fetchView();
        if (!this._view || this._view.kind !== "network" || this._view.id !== key) return;
        this._page = page;
        this._paintPane();
      }, 10000);
    }
    const line = (...words) => el("p", { style: "margin:0;line-height:1.5" }, ...words);
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const sections = [el("h3", { class: "section" }, "Routes")];
    if (r.ask) {
      const refused = el("span", { class: "actnote refused", hidden: "" });
      const waiting = !r.asking && r.again && new Date(r.again) > new Date();
      const button = el("button", { class: "chip mapbutton", type: "button", ...(r.asking || waiting ? { disabled: "" } : {}), onclick: async () => {
        button.disabled = true;
        refused.hidden = true;
        try {
          const routes = await this._call({ type: "device_sentinel/network_map", key });
          if (this._page && this._page.key === key) { this._page.routes = routes; this._paintPane(); }
        } catch (err) {
          button.disabled = false;
          refused.textContent = err.message || "The map could not be asked for.";
          refused.hidden = false;
        }
      } }, r.asking ? "Reading the Network Map" : "Read the Network Map");
      sections.push(small(`${name} knows which router each device uses only from its network map. Reading it asks every router, which keeps your network busy for a few minutes. Device Sentinel reads it only when you press the button.`),
        el("div", { class: "actrow" }, button, refused),
        r.asking ? line(`Asked for at ${fmtTime(new Date(r.asking))}. The answer can take several minutes, and shows here by itself.`) : null,
        waiting ? small(`You can read it again at ${fmtTime(new Date(r.again))}.`) : null,
        r.failed ? el("p", { class: "refused", style: "margin:0;line-height:1.5" }, r.failed) : null);
    }
    if (r.read) {
      const from = r.ask ? "The map was read" : "Last read";
      sections.push(small(`${from} ${moment(r.read)}.${r.ask ? "" : key === "zha" ? " ZHA reads its routers every four hours." : ""}`
        + (r.unanswered ? ` ${r.unanswered} ${r.unanswered === 1 ? "router" : "routers"} did not answer, so the devices that connect through ${r.unanswered === 1 ? "it" : "them"} keep their last known route.` : "")));
    }
    if (!r.placed) return sections.filter(Boolean);
    const through = r.placed - r.direct;
    sections.push(line(`Device Sentinel knows the route of ${r.placed} of its ${r.devices} devices. ${r.direct} ${r.direct === 1 ? "connects" : "connect"} straight to the coordinator`
      + (through ? `, and ${through} through ${r.routers.length} ${r.routers.length === 1 ? "router" : "routers"}.` : ".")));
    if (r.unplaced) sections.push(small(this._unplacedWords(r.unplaced)));
    // On a phone each row is a few lines, a column's heading in front of
    // each, since a route needs the whole width.
    const table = (kind, heads, rows) => el("div", { class: "scroll" }, el("table", { class: `routed ${kind}` },
      el("thead", {}, el("tr", {}, ...heads.map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((cells) => el("tr", {}, ...cells.map((cell, at) => el("td", {
        "data-head": at ? `${heads[at][0]}${heads[at].slice(1).toLowerCase()}: ` : null }, ...(Array.isArray(cell) ? cell : [cell]))))))));
    if (r.changes.length) {
      sections.push(el("h3", { class: "section" }, `Routers That Changed (${r.changes.length})`),
        small("A device that keeps changing its router has a weak link, or a router near it comes and goes."),
        table("changes", ["DEVICE", "SEEN", "FROM", "TO"], r.changes.map((c) => [
          this._nameLink(c.name, c.device_id), moment(c.at), ...[c.from, c.to].map((who) => (who.device_id ? this._nameLink(who.name, who.device_id) : who.name))])));
    }
    if (r.weakest.length) {
      sections.push(el("h3", { class: "section" }, "Weakest Routes"),
        small(r.unit === "dBm" ? "By the weakest hop between the device and the controller. Below -83 dBm is weak, and above -73 dBm is strong."
          : "By the weakest hop between the device and the coordinator, from 1 to 255. 100 or less is weak, and above 200 is strong."),
        table("weakest", ["DEVICE", "WEAKEST HOP", "ROUTE"], r.weakest.map((w) => {
          const hop = w.path[w.weak_hop];
          const from = w.weak_hop ? w.path[w.weak_hop - 1].name : "it";
          return [this._nameLink(w.name, w.device_id), [strengthText(hop, r.unit), ` between ${from} and ${hop.name}`], this._routeWords(w.path, r.unit)];
        })));
    }
    if (r.routers.length && !this._isSimple()) {
      sections.push(el("h3", { class: "section" }, `Routers (${r.routers.length})`),
        table("routers", ["ROUTER", "DEVICES THROUGH IT", "ITS OWN ROUTE"], r.routers.map((one) => [
          one.device_id ? this._nameLink(one.name, one.device_id) : one.name, String(one.devices),
          one.path.length ? this._routeWords(one.path, r.unit) : "Not known"])));
    }
    return sections.filter(Boolean);
  }

  // Whose signal a Zigbee link quality is: that of the last step into the
  // coordinator, which is a router's where a device connects through one
  // (rule SIG-34).
  _lastHopWords(route) {
    const path = (route && route.path) || [];
    const home = path.length && path[path.length - 1].home;
    if (home && path.length === 1) return ["This device connects straight to the coordinator, so this is its own signal."];
    const last = home ? path[path.length - 2] : null;
    const about = "Link quality is the signal of the last step into the coordinator. ";
    if (!last) return [about, "Where a device connects through a router, that is the router's signal and not its own."];
    return [about, "This device connects through a router, so it is the signal of ", last.device_id ? this._nameLink(last.name, last.device_id) : last.name, " and not its own."];
  }

  // That Zigbee2MQTT could not set the device up (rule DEV-23).
  _notSetUp(s) {
    if (!s) return [];
    return [el("h3", { class: "section" }, `${s.network_name} Could Not Set It Up`),
      el("p", { class: "notsetup", style: "margin:0;line-height:1.5" },
        `${s.network_name} last tried ${moment(s.at)}. Until it can, the device may not report everything it should, such as its battery. `
        + `Wake the device, by pressing its button or moving it, and press Reconfigure on its page in ${s.network_name}.`)];
  }

  // What Zigbee2MQTT counted of the device (rule DEV-24).
  _onNetwork(n) {
    if (!n) return [];
    const rows = DEVICE_FIGURES.map(([key, name]) => [name, key === "messages" ? n.a_day : n.rows[key]]).filter(([, both]) => both && both.some(Boolean));
    if (!rows.length) return [];
    const value = (v) => (v === null ? "Not counted yet" : countText(v));
    return [el("h3", { class: "section" }, `What ${n.network_name} Counted`),
      el("div", { class: "scroll" }, el("table", { class: "onnetwork", "data-shares": "even" },
        el("thead", {}, el("tr", {}, ...["", "LAST 7 DAYS", ...(n.enough ? ["7 DAYS BEFORE"] : [])].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map(([name, [now, before]]) => el("tr", {}, el("td", {}, name), el("td", {}, value(now)), n.enough ? el("td", {}, value(before)) : null)))))];
  }

  // Why its commands failed, in Zigbee2MQTT's own reasons (rule DEV-22).
  _failedCommands(f) {
    if (!f) return [];
    const sent = `${countText(f.failed)} ${f.failed === 1 ? "command" : "commands"}`;
    const newer = f.since && (Date.now() - new Date(f.since)) / 86400e3 < f.days - 1;
    return [el("h3", { class: "section" }, "Why Its Commands Failed"),
      el("p", { style: "margin:0;line-height:1.5" }, `${f.network_name} reported ${sent} to this device as failed ${newer ? `since ${moment(f.since)}` : `in the last ${f.days} days`}.`),
      f.reasons.length ? el("div", { class: "scroll" }, el("table", { class: "failures", "data-shares": "failures" },
        el("thead", {}, el("tr", {}, ...["REASON", "TIMES", "WHAT IT MEANS", "LATEST"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...f.reasons.map((one) => el("tr", {}, el("td", {}, one.why[0].toUpperCase() + one.why.slice(1)), el("td", {}, countText(one.times)),
          el("td", {}, FAILURE_WORDS[one.why] || FAILURE_WORDS.other), el("td", {}, moment(one.last))))))) : null].filter(Boolean);
  }

  // The route drawn: each device with its picture, its type, its name and
  // what went wrong with it, and an arrow with the signal to the next.
  _wayPicture(route) {
    const times = (n, one, many) => (n === 1 ? one : `${countText(n)} ${many}`);
    const wrong = (f) => {
      const now = f.now || [];
      // The one that is still going on is said as now, not counted again.
      const stopped = Math.max(0, f.stopped - (now.includes("frozen") ? 1 : 0));
      const said = [
        now.includes("unavailable") ? "Unavailable now" : null,
        now.includes("frozen") ? "Frozen now" : null,
        now.includes("never_reported") ? "Never reported" : null,
        f.drops ? times(f.drops, "1 drop-out", "drop-outs") : null,
        stopped ? (stopped === 1 ? "Stopped reporting once" : `Stopped reporting ${countText(stopped)} times`) : null,
      ].filter(Boolean);
      // A device rejoins now and then with nothing wrong.
      return [...(said.length ? said.map((words) => el("div", { class: "wrong" }, words)) : [el("div", { class: "small" }, "No drop-outs")]),
        f.rejoined ? el("div", { class: f.rejoined >= REJOINED_OFTEN ? "wrong" : "small" }, f.rejoined === 1 ? "Rejoined once" : `Rejoined ${countText(f.rejoined)} times`) : null];
    };
    const stop = (type, name, picture, about, me) => el("li", { class: `stop${me ? " me" : ""}` },
      el("span", { class: "pic" }, svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: picture }))),
      el("div", { class: "said" }, el("div", { class: "kind" }, type), name ? el("div", {}, name) : null, ...about));
    const step = (hop) => {
      const heard = hop.strength !== null && hop.strength !== undefined;
      return el("li", { class: `step ${hop.word || "unheard"}` }, el("span", { class: "line", "aria-hidden": "true" }),
        el("span", { class: "word" }, heard ? `${hop.word[0].toUpperCase()}${hop.word.slice(1)}, ${hop.strength}${route.unit === "dBm" ? " dBm" : ""}` : "No reading"));
    };
    const parts = [stop(route.self.type || "Type not set", route.self.name, typePicture(route.self.type), wrong(route.self), true)];
    for (const hop of route.path) {
      parts.push(step(hop));
      if (hop.home) parts.push(stop(route.unit === "dBm" ? "Z-Wave Controller" : "Zigbee Coordinator", this._link(route.network_name, this._networkPath(route.network)), TYPE_PICTURES.home, []));
      else if (hop.device_id) parts.push(stop(hop.type || "Type not set", this._nameLink(hop.name, hop.device_id), typePicture(hop.type), wrong(hop)));
      else parts.push(stop("Not in Home Assistant", null, TYPE_PICTURES.none, []));
    }
    if (!route.path[route.path.length - 1].home) parts.push(step({}), stop("Not known", null, TYPE_PICTURES.none, []));
    // Each stop takes a column. The first is up, the next down, and so on;
    // two stops stay level. A line goes from one picture to the next.
    const stops = parts.filter((part) => part.classList.contains("stop")), level = stops.length < 3;
    const middle = (i) => (100 * (i + 0.5)) / stops.length, row = (i) => (level ? 22 : i % 2 ? 128 : 22);
    stops.forEach((one, i) => {
      if (i && i < stops.length - 1) one.classList.add("mid");
      one.setAttribute("style", `--col:${i + 1};--picrow:${i % 2 ? 4 : 2};--sayrow:${i % 2 ? 5 : 1};--sayat:${i % 2 ? "start" : "end"}`);
    });
    parts.filter((part) => part.classList.contains("step")).forEach((one, i) => {
      const id = `wayhead${i}`;
      one.setAttribute("style", `--at:${(middle(i) + middle(i + 1)) / 2}%`);
      one.prepend(svg("svg", { "aria-hidden": "true" },
        svg("defs", {}, svg("marker", { id, markerWidth: 12, markerHeight: 12, refX: level ? 34 : 37, refY: 6, orient: "auto", markerUnits: "userSpaceOnUse" }, svg("path", { class: "head", d: "M0,0 L12,6 L0,12 Z" }))),
        svg("line", { x1: `${middle(i)}%`, y1: row(i), x2: `${middle(i + 1)}%`, y2: row(i + 1), "marker-end": `url(#${id})` })));
    });
    return el("div", { class: "waybox" }, el("ol", { class: `way w${stops.length}` }, ...parts));
  }

  // Its Way Home, on a device's page (rule DEV-21).
  _wayHome(route) {
    if (!route) return [];
    const line = (...words) => el("p", { style: "margin:0;line-height:1.6" }, ...words);
    const small = (...words) => el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...words);
    const parts = [el("h3", { class: "section" }, "Its Way Home")];
    if (route.path.length) {
      parts.push(this._wayPicture(route),
        small(`${route.unit === "dBm" ? "Signal in dBm: closer to 0 is better." : "Link quality is from 1, the worst, to 255, the best."} `
        + "Each number is one reading, not an average, and it can be different an hour later. "
        + `Drop-outs are from the last ${route.days} days. `,
          route.ask ? `From the network map read ${moment(route.at)}. ` : `Read ${moment(route.at)}${route.network === "zha" ? ", when ZHA last asked its routers" : ""}. `,
          this._link(`Open ${route.network_name}'s page`, this._networkPath(route.network)),
          route.ask ? " to read a new one." : ""));
    } else if (route.ask) {
      parts.push(small(route.map_read ? `The network map read ${moment(route.map_read)} does not show this device. ` : `${route.network_name} knows its route only from its network map, which has not been read. `,
        this._link(`Open ${route.network_name}'s page`, this._networkPath(route.network)), route.map_read ? " to read a new one." : " to read it."));
    }
    if (route.changes.length) {
      parts.push(small(`Its router changed ${route.changes.length === 1 ? "once" : `${route.changes.length} times`} between readings:`),
        el("ul", { class: "offlist moves" }, ...route.changes.slice(0, 6).map((move) => el("li", {},
          `${moment(move.at)}: from `, move.from.device_id ? this._nameLink(move.from.name, move.from.device_id) : move.from.name,
          " to ", move.to.device_id ? this._nameLink(move.to.name, move.to.device_id) : move.to.name))));
    }
    if (route.through.length) {
      parts.push(line(`${route.through.length} ${route.through.length === 1 ? "device connects" : "devices connect"} through it: `,
        ...route.through.flatMap((one, i) => {
          const strength = strengthText(one, route.unit);
          return [i ? ", " : "", this._nameLink(one.name, one.device_id), ...(strength ? [" (", strength, ")"] : [])];
        }), "."));
    }
    return parts;
  }

  _graphs(page) {
    // Drawn with the battery before this one; the weekly averages are this
    // battery's alone (rules BAT-06, BAT-17).
    const battery = page.battery.history || page.battery.daily;
    const thisBattery = page.battery.daily;
    const p5 = page.signal.p5;
    const p50 = page.signal.p50;
    const rail = page.signal.railed_days;
    const judged = page.signal.judged || [];
    const gaps = page.rhythm.daily || [];
    // A device judged by its connection or its hub has no wait of its own
    // (rules STACK-07, STACK-10).
    const unjudged = Boolean(page.status && (page.status.connection || page.status.judged_by));
    const wins = unjudged ? [] : page.rhythm.windows || [];
    const outages = page.outages || [];
    const timed = page.response && page.response.first ? page.response.commands.length - 1 : 0;
    const recorded = Math.max(battery.length, p50.length, gaps.length, timed, 1);
    // The Future view (rule BAT-17) shows every kept day in the other
    // graphs and the battery with its expected fall.
    const future = this._range === "future";
    const days = this._range === "all" || future ? recorded : Math.min(this._range, recorded);
    const end = new Date(`${page.series_end}T12:00:00`);
    const dayOf = (back) => new Date(end.getFullYear(), end.getMonth(), end.getDate() - back);
    const fmt = (d) => fmtDay(d, { local: true });
    // One more slot at the right edge for today when the battery chart
    // has today's high to draw there (rule BAT-17); every chart keeps
    // the same days under the same places.
    const todayBattery = page.battery && page.battery.readable !== false && page.battery.today
      && typeof page.battery.today.high === "number" && !future ? page.battery.today : null;
    // The Response chart is bars, today's among them (rule SIG-30): with
    // one on the page each day has a slot of its own on every chart, half
    // a slot clear of each edge, and today has one too.
    const bars = timed > 0 || Boolean(page.response && page.response.first);
    const todaySlot = bars || Boolean(todayBattery);
    const slots = days - 1 + (todaySlot ? 1 : 0);
    const wide = this._chartWide();
    const right = wide - 10;
    const room = right - 44;
    const step = bars ? room / (slots + 1) : slots <= 0 ? room : room / slots;
    const x = (back) => (bars ? 44 + (days - 0.5 - back) * step : 44 + (slots <= 0 ? 0 : ((days - 1 - back) * room) / slots));
    const at = (arr, back) => {
      const i = arr.length - 1 - back;
      return i >= 0 && i < arr.length ? arr[i] : null;
    };
    // Minutes while a span is short: a camera reporting every four
    // minutes reads "4m", not "0.1h".
    // A gap in the one style the dashboard uses (rule GEN-09).
    const gapText = (s) => (s == null ? "" : span(s));
    const hours = gapText;
    // Ticks: the first reads from the left edge and the last from the
    // right, so neither is cut off.
    const ticks = [[days - 1, dayOf(days - 1), "start"]];
    for (let b = days - 2; b > 0; b -= 1) {
      const d = dayOf(b);
      // Clear of the first and last dates, which take more of a phone's.
      const clear = wide < 1100 ? Math.min(x(b) - 44, right - x(b)) >= 64 : b > 3 && b < days - 4;
      if (d.getDate() === 1 && clear) ticks.push([b, d, "middle"]);
    }
    ticks.push(todaySlot ? [-1, dayOf(-1), "end"] : [0, end, "end"]);
    // Where the battery was changed, by how many days back its new
    // battery's first day is; today's only where today has a slot.
    const changes = (page.battery.changes || [])
      .map((change) => ({ change, back: Math.round((end - new Date(`${change.day}T12:00:00`)) / 86400000) }))
      .filter(({ back }) => back >= (todaySlot ? -1 : 0) && back < days)
      .map((row) => ({ ...row, at: Math.max(44, x(row.back) - step / 2) }));
    // The new battery's first slot in the history, or null.
    const cut = changes.length ? battery.length - 1 - changes[changes.length - 1].back : null;
    // Updates of this device and of what it reports through, a line a day,
    // at the hour of the first (rule DEV-15).
    const byDay = new Map();
    for (const update of page.updates || []) {
      const back = Math.round((end - new Date(`${update.day}T12:00:00`)) / 86400000);
      if (!(back >= (todaySlot ? -1 : 0) && back < days)) continue;
      if (!byDay.has(back)) byDay.set(back, []);
      byDay.get(back).push(update);
    }
    const updates = [...byDay].sort(([a], [b]) => b - a).map(([back, list]) => {
      const at = clockParts(new Date(list[0].at));
      const where = x(back) + ((Number(at.hour) + Number(at.minute) / 60) / 24 - 0.5) * step;
      return { updates: list, own: list.some((u) => u.own), at: Math.min(right, Math.max(44, where)) };
    });
    // Where another router began to pass its messages on (rule DEV-21).
    const moves = ((page.route && page.route.changes) || []).map((move) => {
      const back = Math.round((end - new Date(`${move.day}T12:00:00`)) / 86400000);
      if (!(back >= (todaySlot ? -1 : 0) && back < days)) return null;
      const at = clockParts(new Date(move.at));
      return { move, at: Math.min(right, Math.max(44, x(back) + ((Number(at.hour) + Number(at.minute) / 60) / 24 - 0.5) * step)) };
    }).filter(Boolean);
    const updatesOn = (back) => (byDay.get(back) || []).map(updateWords);
    // Outages on this device's path, placed at their hour of the day.
    const bands = outages.map((o) => {
      const start = new Date(o.start);
      const at = clockParts(start);
      const noon = new Date(`${houseDay(start)}T12:00:00`);
      const back = Math.round((end - noon) / 86400000);
      if (back < 0 || back >= days) return null;
      const centre = x(back) + ((Number(at.hour) + Number(at.minute) / 60) / 24 - 0.5) * step;
      // At least 1.5 wide so a short outage still shows, and no wider,
      // so a month of restarts does not bar the chart (rule BAT-17).
      return { back, o, x: centre, w: Math.max(1.5, (o.minutes / 1440) * step) };
    }).filter(Boolean);
    const outageTold = (o) => ({ title: `${moment(o.start)}: ${o.what} was down for ${o.minutes < 90 ? `${o.minutes}m` : span(o.minutes * 60)}.`,
      text: `${o.worst != null ? `${o.worst} of ${o.devices} ${o.devices === 1 ? "device" : "devices"} went down. ` : ""}This device reports through it.${o.maintenance ? " This was during Maintenance Mode." : ""}` });
    const outagesOn = (back) => bands.filter((b) => b.back === back).map((b) =>
      `${b.o.what} down ${b.o.minutes < 90 ? `${b.o.minutes}m` : span(b.o.minutes * 60)}${b.o.worst != null ? `, ${b.o.worst} of ${b.o.devices} devices went down` : ""}${b.o.maintenance ? " (during maintenance)" : ""}`);

    // "1 day", never "1 days".
    const dayCount = (n) => `${n} ${n === 1 ? "day" : "days"}`;
    const buttons = el("div", { class: "chips", role: "group", "aria-label": "Time range for the graphs" },
      el("span", { class: "muted", style: "align-self:center" }, "Show"),
      ...RANGES.map(([key, label]) => {
        const disabled = key !== "all" && key > recorded;
        return el("button", {
          class: "chip", type: "button",
          "aria-pressed": String(key === this._range), "aria-disabled": String(disabled),
          title: disabled ? `Only ${dayCount(recorded)} recorded so far` : "",
          onclick: () => {
            if (disabled) return;
            this._range = key;
            this._hover = null;
            this._responseDay = null;
            this._paintDevicePage();
          },
        }, key === "all" ? `All (${dayCount(recorded)})` : label);
      }),
      // Future (rule BAT-17): only a falling battery has one to draw.
      ...(page.battery.projection ? [el("button", {
        class: "chip", type: "button", "aria-pressed": String(future),
        onclick: () => {
          this._range = "future";
          this._hover = null;
          this._responseDay = null;
          this._paintDevicePage();
        },
      }, "Future")] : []),
      el("span", { class: "small", style: "align-self:center" },
        `${dayCount(recorded)} recorded; your history setting keeps up to ${page.history_days}.`));
    const readout = el("div", { class: "readout", "aria-live": "polite" }, "Point at a day for its values, or at a line to see what it is.");
    const lines = [];
    const setHover = (back, picked = false) => {
      this._hover = back;
      for (const line of lines) {
        line.setAttribute("x1", x(back));
        line.setAttribute("x2", x(back));
        line.setAttribute("opacity", "0.8");
      }
      const parts = [];
      const bat = at(battery, back);
      parts.push(bat != null ? `battery ${bat}%` : "battery not recorded");
      const med = at(p50, back);
      parts.push(med != null ? `signal median ${Math.round(med)}, low ${Math.round(at(p5, back))}` : "signal not recorded");
      const day = at(judged, back);
      if (day && day.bad) parts.push("a bad day");
      if ((at(rail, back) || 0) > 0) parts.push("railed readings");
      const gap = at(gaps, back);
      if (gap != null) parts.push(`longest gap ${hours(gap)}${at(wins, back) ? `, window ${hours(at(wins, back))}` : ""}`);
      readout.textContent = `${fmt(dayOf(back))}: ${parts.concat(updatesOn(back), outagesOn(back)).join("; ")}`;
      if (this._rhythmMarks) this._rhythmMarks(back);
      if (!picked && this._responsePick) this._responsePick(back);
    };
    const frame = (low, high, labels, label) => {
      const y = (v) => 190 - ((v - low) / (high - low)) * 170;
      const g = svg("svg", { viewBox: `0 0 ${wide} 220`, role: "img", "aria-label": label });
      const marks = bands.map((b) => ({ x: b.x + b.w / 2, w: b.w, words: outageTold(b.o),
        node: svg("rect", { class: "outageband", x: b.x, y: 20, width: b.w, height: 170,
          fill: OUTAGE_COLOUR, "fill-opacity": b.o.maintenance ? 0.15 : 0.3 }) }));
      g.append(...marks.map(({ node }) => node));
      for (const [v, text] of labels) {
        g.append(svg("line", { x1: 44, y1: y(v), x2: right, y2: y(v), stroke: "var(--divider-color)" }),
          svg("text", { x: 38, y: y(v) + 4, class: "axis", "text-anchor": "end" }, text));
      }
      for (const [b, d, anchor] of ticks) {
        g.append(svg("line", { x1: x(b), y1: 20, x2: x(b), y2: 190, stroke: "var(--divider-color)", "stroke-opacity": 0.5 }),
          svg("text", { x: x(b), y: 210, class: "axis", "text-anchor": anchor }, fmt(d)));
      }
      return { g, y, marks };
    };
    // One line across for each run of measured days, each point with its
    // own words (rule DASH-24).
    const across = (chart, values, words) => {
      let run = [];
      const flush = () => { if (run.length) chart.marks.push({ line: run }); run = []; };
      values.forEach((v, i) => {
        const back = values.length - 1 - i;
        if (back >= days || v === null || v === undefined) flush();
        else run.push([x(back), chart.y(v), words(v, back, i)]);
      });
      flush();
    };
    const level = (chart, v, words) => chart.marks.push({ line: [[44, chart.y(v)], [right, chart.y(v)]], words });
    // The histories are laid out one slot a day (rule STOR-16): a day with no
    // measurement is empty, and a line breaks there rather than joining
    // across it. Each run of measured days is its own stretch of path.
    // `split` breaks it at a slot too, as between two batteries.
    const runsOf = (arr, y, split = null) => {
      const runs = [];
      let run = [];
      arr.forEach((v, i) => {
        const back = arr.length - 1 - i;
        if (back >= days) return;
        if (i === split && run.length) {
          runs.push(run);
          run = [];
        }
        if (v === null || v === undefined) {
          if (run.length) runs.push(run);
          run = [];
        } else {
          run.push(`${x(back).toFixed(1)},${y(v).toFixed(1)}`);
        }
      });
      if (run.length) runs.push(run);
      return runs;
    };
    const pathOf = (arr, y, split = null) => runsOf(arr, y, split)
      .map((r) => `M${r[0]}${r.length > 1 ? ` L${r.slice(1).join(" L")}` : ""}`)
      .join(" ");
    const addHover = ({ g, marks }) => {
      const own = [...updates.map(({ updates: list, at: where }) => updateMark(list, where)),
        ...changes.map(({ change, at: where }) => changeMark(change, where)),
        ...moves.map(({ move, at: where }) => moveMark(move, where))];
      marks.push(...own);
      g.append(...own.map(({ node }) => node));
      const line = svg("line", { x1: 44, y1: 16, x2: 44, y2: 194, stroke: "var(--primary-text-color)", opacity: 0 });
      lines.push(line);
      g.append(line);
      for (let b = days - 1; b >= 0; b -= 1) {
        g.append(svg("rect", { x: x(b) - step / 2, y: 16, width: step, height: 178, fill: "transparent",
          onmouseenter: () => setHover(b), onclick: () => setHover(b) }));
      }
      return chartWithTips(g, marks, wide);
    };
    const LOGNORMAL_COLOUR = "#2a78d6";
    const key = (colour, text, dashed, dot, ring, band) => el("span", {},
      band ? el("span", { class: "swatch", style: `height:10px;background:${band};border-top:1.5px solid ${colour}` })
        : ring ? el("span", { class: "swatch", style: `width:8px;height:8px;border-radius:5px;border:1px solid ${colour};background:none` })
        : dot ? el("span", { class: "swatch", style: `width:10px;height:10px;border-radius:5px;background:${colour}` })
        : el("span", { class: "swatch", style: `border-top:2px ${dashed ? "dashed" : "solid"} ${colour}` }), text);
    const card = (title, note, ...body) => el("div", { class: "chart" },
      el("div", { class: "statusline" }, el("strong", {}, title), el("span", { class: "small" }, note)), ...body);

    // ---------------------------------------------------------------- battery
    const b = page.battery;
    let batteryCard;
    if (!battery.length) {
      batteryCard = el("p", { class: "muted", style: "margin:0" }, "No battery history for this device.");
    } else {
      const percent = b.readable !== false;
      // Above three times the threshold a cell is not judged, nor with
      // under four weeks of readings in the last six (rule BAT-10).
      const above = (typeof b.ceiling === "number" && typeof b.now === "number" && b.now > b.ceiling)
        || b.short === true;
      const unit = percent ? "%" : "";
      // Today's high is drawn too, so the scale holds it (rule BAT-17).
      const inView = battery.filter((v, i) => battery.length - 1 - i < days && v != null)
        .concat(todayBattery ? [todayBattery.high] : []);
      // No reading in the days shown: the scale is the whole history's.
      const shown = inView.length ? inView : battery.filter((v) => v != null).concat(typeof b.now === "number" ? [b.now] : []);
      const lowB = Math.max(0, Math.floor(Math.min(...shown)) - 1);
      const highB = percent ? Math.min(100, Math.ceil(Math.max(...shown)) + 1)
        : Math.ceil(Math.max(...shown)) + 1;
      // The threshold is drawn once the battery comes within ten points of it.
      // Your threshold is a percentage, so it means nothing against a
      // reading that is not one, such as a raw lux of 186.
      const showThreshold = percent && lowB <= b.threshold + 10;
      const lowAxis = showThreshold ? Math.max(0, Math.min(lowB, Math.floor(b.threshold) - 1)) : lowB;
      const mid = Math.round((lowAxis + highB) / 2);
      const bat = frame(lowAxis, highB, [[highB, `${highB}${unit}`], [mid, `${mid}${unit}`], [lowAxis, `${lowAxis}${unit}`]],
        `Battery level for ${days} days, between ${lowAxis} and ${highB}${percent ? " percent" : ""}`);
      if (showThreshold) {
        bat.g.append(svg("line", { class: "thresholdline", x1: 44, y1: bat.y(b.threshold), x2: right, y2: bat.y(b.threshold),
          stroke: "var(--error-color, #db4437)", "stroke-dasharray": "4 4" }));
        level(bat, b.threshold, lowLineTold(b.threshold));
      }
      // At 90 days and longer, the usual bounce as a shaded band, under
      // the daily level, around the smoothed line Simple draws, so the
      // trend reads through the day-to-day swing (rule BAT-17).
      let smoothed = null;
      if (days >= 90) {
        const kept = battery.map((v, i) => [i, v])
          .filter(([i, v]) => typeof v === "number" && Number.isFinite(v) && battery.length - 1 - i < days);
        const at = (i) => x(battery.length - 1 - i);
        const inside = (v) => bat.y(Math.max(lowAxis, Math.min(highB, v)));
        smoothed = [];
        for (const stretch of batteryStretches(kept, cut)) {
          if (stretch.length < 3) continue;
          const smooth = smoothBattery(stretch);
          const band = bounceBand(stretch, smooth);
          bat.g.append(svg("polygon", { class: "bounceband", fill: "var(--primary-text-color)", "fill-opacity": 0.12,
            points: band.map(([i, lo]) => `${at(i).toFixed(1)},${inside(lo).toFixed(1)}`)
              .concat(band.slice().reverse().map(([i, , hi]) => `${at(i).toFixed(1)},${inside(hi).toFixed(1)}`)).join(" ") }));
          smoothed.push(smooth.map(([i, v]) => `${at(i).toFixed(1)},${inside(v).toFixed(1)}`).join(" "));
          bat.marks.push({ line: smooth.map(([i, v]) => [at(i), inside(v)]), words: SMOOTH_TOLD });
        }
        if (!smoothed.length) smoothed = null;
      }
      bat.g.append(svg("path", { d: pathOf(battery, bat.y, cut), fill: "none", stroke: "var(--primary-color)", "stroke-width": 1.5, "stroke-linejoin": "round" }));
      across(bat, battery, (v, back) => ({ title: `Daily level, ${percent ? levelText(v) : v}.`, text: `The highest reading on ${fmt(dayOf(back))}.` }));
      // Today's highest level so far, the daily line's last point; its
      // high, its low and the reading now are said there (rules BAT-17,
      // DASH-24).
      if (todayBattery) {
        const inside = (v) => bat.y(Math.max(lowAxis, Math.min(highB, v)));
        const last = battery.length ? battery[battery.length - 1] : null;
        if (typeof last === "number" && cut !== battery.length) {
          bat.g.append(svg("line", { class: "todayline", x1: x(0), y1: inside(last), x2: x(-1), y2: inside(todayBattery.high),
            stroke: "var(--primary-color)", "stroke-width": 1.5 }));
        }
        bat.g.append(svg("circle", { class: "todayhigh", cx: x(-1), cy: inside(todayBattery.high), r: 2.2, fill: "var(--primary-color)" }));
        bat.marks.push({ x: x(-1), y: inside(todayBattery.high), words: todayTold(todayBattery, b.now) });
      }
      for (const points of smoothed || []) {
        bat.g.append(svg("polyline", { class: "smoothline", points, fill: "none",
          stroke: "var(--primary-text-color)", "stroke-opacity": 0.9, "stroke-width": 1.2 }));
      }
      // The last five weeks' average levels, in orange over the daily
      // line, and the fitted line on a falling cell, drawn only at 30
      // and 14 days: those are the weeks the table and the falling rule
      // read, and at 90 days and longer they only crowd the history.
      // Counted back from the newest day, as the rules count them; a
      // week partly off the left edge is cut there (rule BAT-11).
      const legend = [key("var(--primary-color)", "Daily level")];
      if (smoothed) {
        legend.push(key("var(--primary-text-color)", "Smoothed"),
          key("var(--primary-text-color)", "Usual bounce", false, false, false, "rgba(127, 127, 127, 0.25)"));
      }
      const WEEK = "#E8A33D";
      if (days <= 30) {
        let drawn = 0;
        for (let k = 0; k < 5; k += 1) {
          const endAgo = 7 * k;
          if (endAgo >= days) break;
          const week = thisBattery.slice(Math.max(0, thisBattery.length - 7 * (k + 1)), Math.max(0, thisBattery.length - 7 * k)).filter((v) => v != null);
          if (week.length !== 7) break;
          const avg = week.reduce((a, v) => a + v, 0) / 7;
          const startAgo = Math.min(endAgo + 6, days - 1);
          bat.g.append(svg("line", { x1: x(startAgo), y1: bat.y(avg), x2: x(endAgo), y2: bat.y(avg),
            stroke: WEEK, "stroke-width": 3, "stroke-linecap": "butt" }),
          svg("text", { x: (x(startAgo) + x(endAgo)) / 2, y: bat.y(avg) - 7, class: "axis", "text-anchor": "middle",
            fill: WEEK, "font-weight": 600, "paint-order": "stroke", stroke: "var(--card-background-color, #fff)", "stroke-width": 3 },
          avg.toFixed(1)));
          bat.marks.push({ line: [[x(startAgo), bat.y(avg)], [x(endAgo), bat.y(avg)]], words: { title: `Weekly average, ${avg.toFixed(1)}${unit}.`,
            text: `${fmt(dayOf(endAgo + 6))} to ${fmt(dayOf(endAgo))}.` } });
          drawn += 1;
        }
        if (drawn) legend.push(key(WEEK, "Weekly average (bars).", false));
        // The fitted line of a cell falling at an even pace, cut to the
        // range shown. An accelerating cell has none: its curve is drawn
        // as the time left (rule BAT-12).
        const fit = b.fit;
        if (fit && Array.isArray(fit.line) && fit.line.length >= 2) {
          const colour = "var(--secondary-text-color)";
          const edge = days - 1;
          const points = [];
          for (let i = 0; i < fit.line.length - 1; i += 1) {
            const [a0, v0] = fit.line[i];
            const [a1, v1] = fit.line[i + 1];
            if (a1 > edge) continue;
            if (a0 > edge) points.push([edge, v0 + ((v1 - v0) * (a0 - edge)) / (a0 - a1)]);
            else if (!points.length) points.push([a0, v0]);
            points.push([a1, v1]);
          }
          if (points.length >= 2) {
            bat.g.append(svg("polyline", { points: points.map(([ago, v]) => `${x(ago)},${bat.y(v)}`).join(" "),
              fill: "none", stroke: colour, "stroke-width": 1.3, "stroke-dasharray": "6 5" }));
            legend.push(key(colour, "Charge falling at a steady pace.", true));
            bat.marks.push({ line: points.map(([ago, v]) => [x(ago), bat.y(v)]), words: { title: "Charge falling at a steady pace.",
              text: "The straight line that fits this battery's readings best." } });
          }
        }
      }
      if (!showThreshold && percent) legend.push(el("span", {}, `Your threshold, ${b.threshold}%, is far below this range, so it is not drawn.`));
      // A reading that is not a percentage is a raw sensor value, and
      // your threshold has nothing to say about it (rule BAT-03).
      if (!percent) legend.push(el("span", {}, "This is a raw reading rather than a percentage, so it is not judged against your threshold."));
      const batteryChart = addHover(bat);
      // The last five weekly averages, with what each week lost beneath
      // it, in place of a rate per day (rule BAT-18).
      let figures = null;
      const weeks = b.weeks || [];
      if (weeks.length) {
        const agoWords = ["THIS WEEK", "7 DAYS AGO", "14 DAYS AGO", "21 DAYS AGO", "28 DAYS AGO"];
        const back = (i) => weeks.length - 1 - i;
        // A battery gains charge only when it is changed or charged, which
        // starts its weeks again, so a week above the one before reads
        // "stable", as a week the same does (rule BAT-18).
        const change = (i) => {
          if (i === 0 || typeof weeks[i] !== "number" || typeof weeks[i - 1] !== "number") return "";
          const d = weeks[i - 1] - weeks[i];
          return d >= 0.05 ? `down ${d.toFixed(1)}` : "stable";
        };
        const weekText = (w) => (typeof w === "number" ? `${w.toFixed(1)}${unit}` : "\u2013");
        const reading = b.coarse ? "coarse" : (b.words || "");
        const left = () => el("span", b.left_soon ? { style: "color:var(--error-color, #db4437)" } : {}, b.left || "\u2013");
        // Each week's dates under its name (rule BAT-18).
        const head = [el("th", {}, "LEVEL"),
          ...weeks.map((_, i) => el("th", {}, agoWords[back(i)], el("span", { class: "weekdates" }, weekSpan(back(i))))),
          el("th", {}, "READING"), el("th", {}, "LEFT")];
        const cells = [
          el("td", {}, ...(percent ? levelWithToday(b.now, b.today) : [`${b.now}`])),
          ...weeks.map((w, i) => el("td", {}, weekText(w), el("div", { class: "small" }, change(i)))),
          el("td", {}, reading),
          el("td", {}, left()),
        ];
        const wide = el("div", { class: "scroll figwide" }, el("table", { class: "figures" },
          el("thead", {}, el("tr", {}, ...head)),
          el("tbody", {}, el("tr", {}, ...cells))));
        // On a phone the weeks are rows, newest first, with READING and
        // LEFT above them, so no column runs off the edge; the level is
        // in the card's heading (rule BAT-18).
        const order = weeks.map((_, i) => i).reverse();
        const narrow = el("div", { class: "fignarrow" },
          el("div", { class: "figkv" },
            el("span", { class: "k" }, "READING"), el("span", {}, reading || "\u2013"),
            el("span", { class: "k" }, "LEFT"), left()),
          el("div", { class: "scroll" }, el("table", { class: "figures figrows" },
            el("thead", {}, el("tr", {}, el("th", {}, "WEEK"), el("th", {}, "AVERAGE"), el("th", {}, "CHANGE"))),
            el("tbody", {}, ...order.map((i) => el("tr", {},
              el("td", {}, agoWords[back(i)].charAt(0) + agoWords[back(i)].slice(1).toLowerCase(),
                el("div", { class: "small weekdates" }, weekSpan(back(i)))),
              el("td", {}, weekText(weeks[i])),
              el("td", {}, change(i))))))));
        figures = el("div", {}, wide, narrow);
      }
      // The time left ends at the threshold (rule BAT-13), said once with why.
      const reaches = b.sentence && b.left && typeof b.target === "number" && b.target > 0
        ? " Many devices stop working before their battery reaches 0%." : "";
      // A coarse cell is judged by the low threshold alone (rule BAT-10).
      const meaning = el("p", { class: "small", style: "margin:0;line-height:1.5" },
        b.coarse ? "Coarse: this battery reports its level in large steps, so only your low threshold is judged and no time left is offered."
        // Down two days or more: the battery is taken as empty (rule BAT-15).
        : b.stopped ? "Stopped reporting for two days or more, so the battery is taken as empty and no time left is offered."
        : b.sentence ? `${b.sentence}${reaches}` : (above
          // Judged only near the threshold, and with four weeks of
          // readings (rule BAT-10): nothing is said.
          ? ""
          : b.words === "Stable"
          ? "Stable: the smoothed line is falling less than half a point a week, so no time left is offered."
          : "Not judged yet: four weeks of readings in the last six are needed before a fall can be judged."));
      // Earlier Forecasts (rule BAT-15): what was said, and what happened.
      const forecasts = Array.isArray(b.forecasts) ? b.forecasts : [];
      const shortDay = (iso) => fmtDay(new Date(`${iso}T12:00:00`), { local: true });
      // A forecast to empty (rule BAT-15) closes when the device stops
      // reporting or its battery is replaced, never on a reading of 0: the
      // battery ended that day.
      const reached = (f) => f.target > 0 ? `Reached ${f.target}%` : "Ended";
      const pastRange = (f) => typeof f.far === "number"
        && (new Date() - new Date(`${f.day}T12:00:00`)) / 86400000 > f.far;
      const outcomeWords = (f) => f.outcome === "inside" ? `${reached(f)} on ${shortDay(f.arrived)}, inside the range.`
        : f.outcome === "earlier" ? `${reached(f)} on ${shortDay(f.arrived)}, earlier than the range.`
        : f.outcome === "later" ? (f.arrived ? `${reached(f)} on ${shortDay(f.arrived)}, later than the range.`
          : f.target > 0 ? `Still above ${f.target}% when the range ended.` : "Still working when the range ended.")
        : f.outcome === "replaced" ? (f.arrived && !(f.target > 0)
          ? `Changed early, on ${shortDay(f.arrived)}, before the range.` : "The battery was replaced first.")
        : !(f.target > 0) && pastRange(f) ? "Still working past the range."
        : "Not there yet.";
      const said = (f) => f.target > 0 ? `reaches ${f.target}% in ${f.left}` : `empty in ${f.left}`;
      const earlier = forecasts.length ? el("details", { class: "forecasts" },
        el("summary", {}, `Earlier Forecasts (${forecasts.length})`),
        el("ul", { class: "small", style: "margin:4px 0 0;padding-left:18px;line-height:1.5" }, ...forecasts.map((f) =>
          el("li", {}, `${shortDay(f.day)}, at ${levelText(f.level)}: ${said(f)}. ${outcomeWords(f)}`)))) : null;
      const lithiumNote = b.lithium && !b.reading
        ? el("p", { class: "small", style: "margin:4px 0 0;line-height:1.5" }, lithiumWords(b.lithium)) : null;
      // Kept each day for a later forecast, and read by nothing yet (rule BAT-16).
      const ev = b.evidence;
      const evParts = ev ? [
        typeof ev.volts === "number" ? `${ev.volts} V` : null,
        typeof ev.messages === "number" ? `${ev.messages} ${ev.messages === 1 ? "message" : "messages"}` : null,
        typeof ev.temperature === "number" ? `${ev.temperature} \u00b0C` : null,
      ].filter((part) => part) : [];
      const evidenceNote = evParts.length && !this._isSimple()
        ? el("p", { class: "small muted", style: "margin:4px 0 0;line-height:1.5" },
          `Saved for future battery forecasts: ${evParts.length > 1 ? `${evParts.slice(0, -1).join(", ")} and ${evParts[evParts.length - 1]}` : evParts.join("")} on ${fmtDay(new Date(`${ev.day}T12:00:00`), { local: true })}.`)
        : null;
      // The resting voltage: a coin cell's, whose voltage is falling under
      // 2.9 V, or 2.8 V where the device reports only tenths of a volt, always;
      // an AA or AAA pack's only when it is cold. Below 10 °C it is
      // shown as it would read at 20 °C, beside the reading, and a coin
      // cell is judged by that (rule BAT-03). The temperature in the
      // house's own unit.
      const rest = b.resting;
      const cold = rest && typeof rest.corrected === "number" && typeof rest.celsius === "number";
      // Millivolts where the device reports them, so 2.965 V is not shown
      // as 2.96 V next to the 2.9 V line.
      const fine = (v) => (Math.round(v * 1000) % 10 ? v.toFixed(3) : v.toFixed(2));
      const volts = (v) => (b.volts_coarse ? v.toFixed(1) : fine(v));
      const restingNote = rest && typeof rest.volts === "number" && (rest.judged || cold)
        ? el("p", { class: "small", style: "margin:4px 0 0;line-height:1.5" }, `Resting voltage ${volts(rest.volts)} V`
          + (cold ? ` (${fine(rest.corrected)} V corrected for ${this._temperatureWords(rest.celsius)})` : "")
          + "."
          + (rest.judged && b.volts_coarse ? " This device reports its voltage in tenths of a volt, so its voltage is judged falling at 2.8 V." : "")
          + (b.volts_falling ? " Battery voltage is falling: the cell is near its end." : ""))
        : null;
      const modelNote = modelPaceWords(b.model_pace)
        ? el("p", { class: "small", style: "margin:4px 0 0;line-height:1.5" }, modelPaceWords(b.model_pace)) : null;
      batteryCard = card("Battery", b.now != null ? `${percent ? levelText(b.now) : b.now} now${percent && todayRange(b.today) ? `, ${todayRange(b.today)}` : ""}` : "", this._deviceQuestion(page), figures, meaning, lithiumNote, restingNote, modelNote, evidenceNote, earlier,
        future && b.projection ? this._batteryFutureChart(b, { future: "advanced", updates: page.updates || [] }) : batteryChart,
        future && b.projection ? null : el("div", { class: "legend" }, ...legend),
        // What each point is (rule BAT-17).
        future && b.projection ? null : el("p", { class: "small batteryhelp", style: "margin:4px 0 0" },
          todayBattery ? "Each point is the day's highest reading. Today's point is its highest so far." : "Each point is the day's highest reading."));
    }

    // ----------------------------------------------------------------- signal
    let signalCard;
    if (!p50.length) {
      signalCard = el("p", { class: "muted", style: "margin:0" }, "No signal history for this device.");
    } else {
      const values = [];
      p5.forEach((v, i) => { if (p5.length - 1 - i < days) values.push(v, p50[i]); });
      const clean = values.filter((v) => v != null);
      let lowS = Math.min(...clean);
      let highS = Math.max(...clean);
      const pad = Math.max(4, (highS - lowS) * 0.15);
      lowS = Math.floor(lowS - pad);
      highS = Math.ceil(highS + pad);
      // Link quality is a number from 0 to 255.
      if (page.signal.scale === "lqi") {
        lowS = Math.max(0, lowS);
        highS = Math.min(255, highS);
      }
      const midS = Math.round((lowS + highS) / 2);
      const sig = frame(lowS, highS, [[highS, String(highS)], [midS, String(midS)], [lowS, String(lowS)]],
        `Daily ${page.signal.scale || "signal"} for ${days} days: median, low end, normal low and bad-day threshold`);
      // The band between median and low end, one shape per run of
      // measured days (rule STOR-16).
      const medRuns = runsOf(p50, sig.y);
      const lowRuns = runsOf(p5, sig.y);
      medRuns.forEach((m, k) => {
        const l = lowRuns[k];
        if (l && l.length === m.length && m.length > 1) {
          sig.g.append(svg("polygon", { points: m.concat(l.slice().reverse()).join(" "), fill: "var(--primary-color)", "fill-opacity": 0.16 }));
        }
      });
      sig.g.append(
        svg("path", { d: pathOf(p50, sig.y), fill: "none", stroke: "var(--primary-color)", "stroke-width": 2.2 }),
        svg("path", { d: pathOf(p5, sig.y), fill: "none", stroke: "var(--primary-color)", "stroke-width": 1.2, "stroke-dasharray": "3 3" }));
      const normal = judged.map((j) => (j ? j.normal : null));
      sig.g.append(svg("path", { d: pathOf(normal, sig.y), fill: "none", stroke: "var(--secondary-text-color)", "stroke-width": 1.4 }));
      // The bad-day threshold only where it falls inside the chart.
      let run = [];
      const flush = () => {
        if (run.length > 1) sig.g.append(svg("polyline", { points: run.join(" "), fill: "none", stroke: "var(--error-color, #db4437)", "stroke-width": 1.4, "stroke-dasharray": "5 4" }));
        run = [];
      };
      judged.forEach((j, i) => {
        const back = judged.length - 1 - i;
        if (j && back < days && j.line >= lowS) run.push(`${x(back).toFixed(1)},${sig.y(j.line).toFixed(1)}`);
        else flush();
      });
      flush();
      const badDays = [];
      judged.forEach((j, i) => {
        const back = judged.length - 1 - i;
        if (j && j.bad && back < days) {
          badDays.push({ back, low: p5[i], line: j.line });
          sig.g.append(svg("circle", { cx: x(back), cy: sig.y(p5[i]), r: 5, fill: "var(--error-color, #db4437)" }));
          sig.marks.push({ x: x(back), y: sig.y(p5[i]), words: { title: `A bad day, ${fmt(dayOf(back))}.`,
            text: `Its low end dropped to ${Math.round(p5[i])}, below that day's threshold of ${Math.round(j.line)}.` } });
        }
      });
      let railed = 0;
      rail.forEach((n, i) => {
        const back = rail.length - 1 - i;
        if (n > 0 && back < days) {
          railed += 1;
          sig.g.append(svg("circle", { cx: x(back), cy: 30, r: 4, fill: "none", stroke: "var(--error-color, #db4437)" }));
          sig.marks.push({ x: x(back), y: 30, words: { title: `Stuck readings, ${fmt(dayOf(back))}.`,
            text: "Some readings were at the very end of the scale, so they say little about the signal." } });
        }
      });
      // Where a signal kept for fewer days than are shown begins.
      if (p50.length < days) {
        const first = x(p50.length - 1);
        const node = svg("line", { class: "beganline", x1: first, y1: 20, x2: first, y2: 190,
          stroke: "var(--secondary-text-color)", "stroke-width": 1, "stroke-dasharray": "1 3" });
        sig.g.append(node);
        sig.marks.push({ x: first, node, words: { title: `Signal recording began, ${fmt(dayOf(p50.length - 1))}.`,
          text: "Device Sentinel has no signal readings from before this day." } });
      }
      // The day its comparison started again (rule SIG-21): a dashed
      // line, and a sentence under the figures saying why.
      const restart = page.signal.restarted;
      const restartDay = restart && restart.since ? new Date(`${restart.since}T12:00:00`) : null;
      if (restartDay && !Number.isNaN(restartDay.getTime())) {
        const back = Math.round((new Date(end.getFullYear(), end.getMonth(), end.getDate(), 12) - restartDay) / 86400e3);
        if (back >= 0 && back < days) {
          const node = svg("line", { x1: x(back), x2: x(back), y1: 20, y2: sig.y(lowS), class: "restartline",
            stroke: "var(--secondary-text-color)", "stroke-width": 1, "stroke-dasharray": "4 3" });
          sig.g.append(node);
          sig.marks.push({ x: x(back), node, words: { title: `${fmt(restartDay)}: ${restart.reason === "channel" && restart.after
            ? `its Zigbee network moved to channel ${restart.after}` : "this device was re-paired"}.`,
          text: "Its signal is compared only with the days since this line." } });
        }
      }
      const restartWords = restartDay && !Number.isNaN(restartDay.getTime())
        ? ` Signal compared from ${fmt(restartDay)}, when ${restart.reason === "channel" && restart.after
          ? `its Zigbee network moved to channel ${restart.after}` : "it was re-paired"}.`
        : "";
      across(sig, p50, (v, back) => ({ title: `Daily median, ${Math.round(v)}.`, text: `The middle of its signal readings on ${fmt(dayOf(back))}.` }));
      across(sig, p5, (v, back) => ({ title: `Low end, ${Math.round(v)}.`, text: `Its weakest readings on ${fmt(dayOf(back))}: 1 in 20 was lower.` }));
      across(sig, normal, (v) => ({ title: `Normal low, ${Math.round(v)}.`, text: "Where the low end of this device's days usually is." }));
      across(sig, judged.map((j) => (j && j.line >= lowS ? j.line : null)), (v) => ({ title: `Bad-day threshold, ${Math.round(v)}.`,
        text: "A day whose low end drops below this line is a bad day for its signal." }));
      const signalChart = addHover(sig);
      const lastJudged = [...judged].reverse().find(Boolean);
      const inRange = p5.map((v, i) => ({ v, back: p5.length - 1 - i })).filter((o) => o.back < days && o.v != null);
      const lowest = inRange.reduce((a, o) => (a === null || o.v < a.v ? o : a), null);
      const figures = el("div", { class: "scroll" }, el("table", { class: "figures" },
        el("thead", {}, el("tr", {}, ...["NOW", "NORMAL LOW", "BAD-DAY THRESHOLD", "BAD DAYS", "LOWEST DAY", "READINGS A DAY"].map((h) => el("th", {}, h)))),
        el("tbody", {}, el("tr", {},
          el("td", {}, page.signal.now != null ? String(Math.round(page.signal.now)) : "\u2013"),
          el("td", {}, lastJudged ? String(Math.round(lastJudged.normal)) : "\u2013"),
          el("td", { style: badDays.length ? "color:var(--error-color, #db4437)" : "" }, lastJudged ? String(Math.round(lastJudged.line)) : "\u2013"),
          el("td", {}, badDays.length ? `${badDays.length} in this range` : "none in this range"),
          el("td", {}, lowest ? `${Math.round(lowest.v)}, ${fmt(dayOf(lowest.back))}` : "\u2013"),
          el("td", {}, page.signal.readings_a_day != null ? `about ${page.signal.readings_a_day}` : "\u2013")))));
      const words = badDays.length
        ? `Bad days in this range: ${badDays.slice().reverse().map((d) => `${fmt(dayOf(d.back))}, when its low end fell to ${Math.round(d.low)}, below that day's line of ${Math.round(d.line)}`).join("; ")}.`
        : "No bad day in this range: its low end stayed above its bad-day threshold.";
      const scaleWords = { lqi: "link quality", rssi: "RSSI" };
      signalCard = card("Signal", scaleWords[page.signal.scale] || "signal", figures,
        el("p", { class: "small", style: "margin:0;line-height:1.5" }, words + restartWords),
        page.signal.scale === "lqi" ? el("p", { class: "small lasthop", style: "margin:0;line-height:1.5" }, ...this._lastHopWords(page.route)) : null, signalChart,
        el("div", { class: "legend" },
          key("var(--primary-color)", "Daily median"), key("var(--primary-color)", "low end of each day", true),
          key("var(--secondary-text-color)", "normal low"), key("var(--error-color, #db4437)", "bad-day threshold", true),
          key("var(--error-color, #db4437)", "a bad day", false, true),
          // The rings along the top (rule SIG-07): a day with readings stuck
          // at the end of the scale.
          railed ? key("var(--error-color, #db4437)", "readings stuck at the end of the scale that day", false, false, true) : null));
    }

    // --------------------------------------------------------------- response
    // The commands it missed or was slow to carry out (rule SIG-30): only
    // for a device whose commands are measured.
    let responseCard = null;
    this._responsePick = null;
    if (page.response) {
      responseCard = this._responseCard(page.response, {
        layout: { days, x, step, right, wide, ticks: ticks.map(([b, d, anchor]) => [b, fmt(d), anchor]) },
        updates: page.updates || [], changes: page.battery.changes || [],
        onPick: (back) => { if (back >= 0 && back < days) setHover(back, true); } });
    } else if (page.response_note) {
      // A device whose commands are not timed says why (rule SIG-28).
      responseCard = card("Response", RESPONSE_NOTE_DEVICE,
        el("p", { class: "small", style: "margin:0;line-height:1.5" }, ...responseNoteParts(page.response_note, false)));
    }

    // ----------------------------------------------------------------- rhythm
    let rhythmCard;
    // Set only when this page draws a rhythm chart, so the shared
    // pointer never moves a previous page's marks.
    this._rhythmMarks = null;
    if (!gaps.length) {
      rhythmCard = el("p", { class: "muted", style: "margin:0" }, "No reporting history for this device.");
    } else {
      // The axis fits what can be read, not the device's worst ever
      // day: a vibration sensor away for six weeks would get an axis of
      // 1032 hours against a rhythm of 1.6, and every ordinary day would
      // lie flat on the floor. The scale is the
      // larger of the device's window and its largest day the trim
      // did not set aside; a day above it is drawn at the top, marked
      // as being off the scale.
      const inHours = [];
      gaps.forEach((g, i) => { if (gaps.length - 1 - i < days && g != null) { inHours.push(g / 3600); if (wins[i]) inHours.push(wins[i] / 3600); } });
      const scale = page.rhythm.scale ? page.rhythm.scale / 3600 : null;
      const top = scale && scale > 0 ? scale : Math.max(...inHours);
      const clipped = Math.max(...inHours) > top;
      const inMinutes = top < 1.5;
      // A little headroom, so the window line is never drawn on the
      // chart's own top edge.
      const highG = inMinutes ? Math.ceil((top * 60 + 5) / 5) * 5 / 60 : Math.ceil(top + 1);
      const mark = (h) => (inMinutes ? `${Math.round(h * 60)}m` : `${Number(h.toFixed(1))}h`);
      const rhy = frame(0, highG, [[highG, mark(highG)], [highG / 2, mark(highG / 2)], [0, inMinutes ? "0m" : "0h"]],
        `Longest gap between reports each day for ${days} days, with its window`);
      const cap = (hours) => (hours == null ? null : Math.min(hours, highG));
      // Both rules' waits (rule FRZ-05): the Trimmed Maximum in red, the
      // Log-Normal Percentile in blue; the shorter is the one in use.
      const trimmedWins = unjudged ? [] : page.rhythm.trimmed || wins;
      const lognormalWins = unjudged ? [] : page.rhythm.lognormal || [];
      rhy.g.append(svg("path", { d: pathOf(trimmedWins.map((w) => (w ? cap(w / 3600) : null)), rhy.y), fill: "none",
        stroke: "var(--error-color, #db4437)", "stroke-width": 1.4, "stroke-dasharray": "5 4" }),
      svg("path", { d: pathOf(lognormalWins.map((w) => (w ? cap(w / 3600) : null)), rhy.y), fill: "none",
        stroke: LOGNORMAL_COLOUR, "stroke-width": 1.4, "stroke-dasharray": "2 3" }),
      svg("path", { d: pathOf(gaps.map((g) => (g == null ? null : cap(g / 3600))), rhy.y), fill: "none", stroke: "var(--primary-color)", "stroke-width": 1.4 }));
      let over = 0;
      gaps.forEach((g, i) => {
        const back = gaps.length - 1 - i;
        // A day with no report has no gap to draw.
        if (back >= days || g == null) return;
        const late = wins[i] && g > wins[i];
        if (late) over += 1;
        const beyond = g / 3600 > highG;
        rhy.g.append(svg("circle", { cx: x(back), cy: rhy.y(cap(g / 3600)), r: 3,
          fill: late ? "var(--error-color, #db4437)" : "var(--primary-color)" }));
        // Off the scale: drawn at the top with a caret, and named in
        // the legend, so an absence is visible without flattening the
        // days around it.
        if (beyond) {
          rhy.g.append(svg("text", { x: x(back), y: rhy.y(highG) - 6, class: "axis",
            "text-anchor": "middle", fill: "var(--error-color, #db4437)" }, "\u25B2"));
        }
      });
      // The day that set the Trimmed Maximum's wait (a ring) and the
      // day it set aside (a cross), for the day under the pointer,
      // resting on today; and a line naming that day's rule in use.
      const ring = svg("circle", { r: 8, fill: "none", stroke: "var(--primary-text-color)", "stroke-width": 2, opacity: 0 });
      const cross = svg("text", { class: "axis", "text-anchor": "middle", fill: "var(--primary-text-color)", opacity: 0 }, "\u2715");
      rhy.g.append(ring, cross);
      const ruleLine = el("p", { class: "small rule-line", style: "margin:0;line-height:1.5" }, "");
      const deciding = page.rhythm.deciding || [];
      const asideAt = page.rhythm.aside || [];
      const rules = unjudged ? [] : page.rhythm.rule || [];
      const place = (node, index, dy) => {
        const back = index == null ? null : gaps.length - 1 - index;
        if (back == null || back < 0 || back >= days || gaps[index] == null) { node.setAttribute("opacity", 0); return; }
        node.setAttribute(node.tagName === "circle" ? "cx" : "x", x(back));
        node.setAttribute(node.tagName === "circle" ? "cy" : "y", rhy.y(cap(gaps[index] / 3600)) + dy);
        node.setAttribute("opacity", 1);
      };
      this._rhythmMarks = (back) => {
        const i = gaps.length - 1 - back;
        if (i < 0 || !rules[i]) {
          place(ring, null, 0);
          place(cross, null, 0);
          ruleLine.textContent = unjudged ? "" : `${fmt(dayOf(back))}: ${gaps[i] == null ? "no report ended a gap that day" : "too few days for a wait yet"}.`;
          return;
        }
        place(ring, deciding[i], 0);
        place(cross, (asideAt[i] || [])[0], 5);
        const other = lognormalWins[i] && trimmedWins[i]
          ? `; Trimmed Maximum ${hours(trimmedWins[i])}, Log-Normal Percentile ${hours(lognormalWins[i])}` : "";
        const by = deciding[i] != null ? `; the trimmed wait set by ${fmt(dayOf(gaps.length - 1 - deciding[i]))}` : "";
        const off = (asideAt[i] || []).length ? `, ${fmt(dayOf(gaps.length - 1 - asideAt[i][0]))} set aside` : "";
        ruleLine.textContent = `${fmt(dayOf(back))}: waiting ${hours(wins[i])} on the ${rules[i]}${other}${by}${off}.`;
      };
      this._rhythmMarks(0);
      across(rhy, gaps.map((g) => (g == null ? null : cap(g / 3600))), (_v, back, i) => ({ title: `Longest gap, ${hours(gaps[i])}.`,
        text: `The longest this device went between two reports on ${fmt(dayOf(back))}${wins[i] && gaps[i] > wins[i] ? `, longer than its wait of ${hours(wins[i])}` : ""}.` }));
      across(rhy, trimmedWins.map((w) => (w ? cap(w / 3600) : null)), (_v, _back, i) => ({ title: `Trimmed Maximum wait, ${hours(trimmedWins[i])}.`,
        text: "How long Device Sentinel waits for a report, from the longest gaps of the 14 days before." }));
      across(rhy, lognormalWins.map((w) => (w ? cap(w / 3600) : null)), (_v, _back, i) => ({ title: `Log-Normal Percentile wait, ${hours(lognormalWins[i])}.`,
        text: "How long Device Sentinel waits for a report, from its pattern of the last 42 days." }));
      const rhythmChart = addHover(rhy);
      rhythmCard = card("Rhythm", `longest gap between reports each day, in ${inMinutes ? "minutes" : "hours"}`,
        ruleLine,
        el("p", { class: "small", style: "margin:0;line-height:1.5" }, unjudged
          ? "This device is never called frozen, so its gaps are shown and not judged."
          : over ? `${over} ${over === 1 ? "day" : "days"} in this range had a gap longer than its window.`
            : "No day in this range had a gap longer than its window."),
        rhythmChart,
        el("div", { class: "legend" }, key("var(--primary-color)", "Longest gap each day", false, true),
          ...(unjudged ? [] : [
            key("var(--error-color, #db4437)", "Trimmed Maximum wait", true),
            key(LOGNORMAL_COLOUR, "Log-Normal Percentile wait", true),
            el("span", {}, el("span", { class: "swatch", style: "width:10px;height:10px;border-radius:6px;border:2px solid var(--primary-text-color)" }), "the day that set the trimmed wait"),
            el("span", {}, el("span", { class: "swatch", style: "border:none;width:auto" }, "\u2715"), "set aside"),
            key("var(--error-color, #db4437)", "a gap longer than its window", false, true)]),
          clipped ? el("span", {}, "\u25B2 a day beyond the scale, drawn at the top.") : null));
    }

    // ------------------------------------------------------------------ table
    const tableOpen = Boolean(this._tableOpen);
    const toggle = el("button", { class: "chip", type: "button", "aria-expanded": String(tableOpen), style: "align-self:flex-start",
      onclick: () => {
        this._tableOpen = !tableOpen;
        this._paintDevicePage();
      } }, tableOpen ? "Hide table" : "Show as table");
    let table = null;
    if (tableOpen) {
      const rows = [];
      for (let back = 0; back < days; back += 1) {
        const day = at(judged, back);
        rows.push(el("tr", {},
          el("td", {}, fmt(dayOf(back))),
          el("td", { class: "num" }, at(battery, back) != null ? `${at(battery, back)}%` : ""),
          el("td", { class: "num" }, at(p50, back) != null ? String(Math.round(at(p50, back))) : ""),
          el("td", { class: "num", style: day && day.bad ? "color:var(--error-color, #db4437)" : "" },
            at(p5, back) != null ? String(Math.round(at(p5, back))) : ""),
          el("td", { class: "num" }, hours(at(gaps, back))),
          el("td", { class: "num" }, hours(at(wins, back))),
          ...(byDay.size ? [el("td", {}, updatesOn(back).join("; "))] : []),
          el("td", {}, outagesOn(back).join("; "))));
      }
      table = el("div", { class: "scroll" }, el("table", { class: "days" },
        el("thead", {}, el("tr", {}, ...["DATE", "BATTERY", "SIGNAL MEDIAN", "LOW END", "LONGEST GAP", "WINDOW", ...(byDay.size ? ["UPDATES"] : []), "OUTAGES"].map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows)));
    }
    if (this._hover !== null && this._hover < days) setHover(this._hover);
    return el("div", { style: "display:flex;flex-direction:column;gap:16px" },
      el("h3", { class: "section" }, "History"), buttons, readout, batteryCard, signalCard, responseCard, rhythmCard,
      el("div", { class: "legend" },
        updates.some(({ own }) => own) ? key(UPDATE_COLOUR, "this device's firmware was updated") : null,
        updates.some(({ own }) => !own) ? key(UPDATE_COLOUR, throughLegend((page.updates || []).filter((u) => !u.own)), true) : null,
        moves.length ? el("span", {}, el("span", { class: "swatch", style: `border-top:3px dotted ${MOVE_COLOUR}` }), "its router changed") : null,
        el("span", {}, el("span", { class: "swatch", style: "height:12px;background:var(--info-color, #4f7cac);opacity:0.3" }),
          "an outage on this device's path (its bridge, broker or integration), not caused by a restart"),
        el("span", {}, el("span", { class: "swatch", style: "height:12px;background:var(--info-color, #4f7cac);opacity:0.15" }),
          "the same, during maintenance")),
      toggle, table);
  }

  _toggleMore(open) {
    if (!this._moreMenu) return;
    const show = open === undefined ? this._moreMenu.hidden : open;
    this._moreMenu.hidden = !show;
    this._moreButton.setAttribute("aria-expanded", show ? "true" : "false");
  }

  // The clock in the person's Home Assistant profile, as Home Assistant
  // itself reads it: 12 or 24 as chosen, or what their language, or this
  // browser, uses (rule BRIEF-18).
  _hour12() {
    return clockHour12();
  }

  // One menu choice: says what is happening, then what happened, beside
  // the menu (rule DASH-20).
  async _menuAction(action) {
    this._toggleMore(false);
    const send = action === "send_brief";
    this._moreNote.textContent = send ? "Sending the brief…" : "Regenerating the reports…";
    try {
      const call = { type: "device_sentinel/action", action };
      if (send) call.hour12 = this._hour12();
      const result = await this._call(call);
      if (send) {
        const sent = result && Number(result.sent) || 0;
        const targets = result && Number(result.targets) || 0;
        this._moreNote.textContent = targets === 0
          ? "Not sent: no Daily Brief target is set."
          : sent === 0 ? "Not sent: no target took it. See Settings, System, Logs."
          : sent === targets ? `Sent to ${sent} ${sent === 1 ? "target" : "targets"}.`
          : `Sent to ${sent} of ${targets} targets.`;
      } else {
        this._moreNote.textContent = "Reports regenerated.";
      }
    } catch (err) {
      this._moreNote.textContent = `That did not work: ${err.message || err.code || err}`;
    }
    // The note says what happened, then makes way.
    clearTimeout(this._moreNoteTimer);
    // A note too long for the top bar shows the rest on hover.
    this._moreNote.title = this._moreNote.textContent;
    this._moreNoteTimer = setTimeout(() => { if (this._moreNote) { this._moreNote.textContent = ""; this._moreNote.title = ""; } }, 30000);
    await this._refresh();
  }

  async _maintenance() {
    const stale = this._snapshot && this._snapshot.status.maintenance.open && !this._maintOpen();
    // A window that ran out while the page was open: read it again
    // first, so a press never opens what the button said it would end.
    if (stale) {
      await this._refresh();
      return;
    }
    const open = this._maintOpen();
    const message = { type: "device_sentinel/action", action: "maintenance" };
    if (!open) message.minutes = Number(this._minutes.value);
    await this._call(message);
    await this._refresh();
  }
}

// Registered once per tab (rule DASH-14). A second copy, loaded into a tab
// already running one after an update, registers nothing and tells the
// running page, which offers a reload.
if (!customElements.get(PANEL_ELEMENT)) {
  customElements.define(PANEL_ELEMENT, DeviceSentinelPanel);
} else {
  window.dispatchEvent(new CustomEvent(UPDATED_EVENT, { detail: { file: PANEL_FILE } }));
}
