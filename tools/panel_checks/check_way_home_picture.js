// File: tools/panel_checks/check_way_home_picture.js, Version: 0.33.17 (2027-01-01)
// Panel checks: Its Way Home drawn, each device with its picture, type,
// name and what went wrong, and the signal between each two (rule DEV-21);
// and the devices that keep rejoining, in the Daily Brief (rule BRIEF-20).
// Run with: LC_ALL=en_US.UTF-8 node check_way_home_picture.js [path/to/panel.js]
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

const text = (root) => root.querySelector(".pane").textContent;
const DEVICE = payloads._ids.bravo;

const FACTS = { type: null, now: [], drops: 0, stopped: 0, rejoined: 0 };
const hop = (name, type, strength, word, more = {}) => ({ device_id: `id-${name}`, name, strength, word, ...FACTS, type, ...more });
const HOME = (strength, word) => ({ device_id: null, name: "the coordinator", home: true, strength, word });
const ROUTE = { network: "zha", network_name: "ZHA", unit: "link quality", ask: false, map_read: null, at: new Date().toISOString(), days: 7,
  self: { name: "Basement Leak Sensor", ...FACTS, type: "Leak Sensor" }, path: [HOME(209, "strong")], changes: [], through: [] };
const device = async (route) => {
  const one = await open(`${PREFIX}/device/${DEVICE}`, { status: (st) => ({ ...st, dashboard: "simple" }), device: (page) => ({ ...page, route: { ...ROUTE, ...route } }) });
  return { ...one, parts: [...one.root.querySelectorAll("ol.way > li")] };
};
const said = (part) => [...part.querySelectorAll(".said > *")].map((n) => n.textContent);
const shape = (part) => part.querySelector(".pic path").getAttribute("d");

(async () => {
  {
    const { root, parts } = await device({ path: [hop("Stairs Light", "Switch", 132, "medium"), hop("Counter Plug", "Plug", 68, "weak", { drops: 3 }), HOME(209, "strong")] });
    check("each device, and an arrow between each two", parts.map((p) => p.className).join("|") === "stop me|step medium|stop mid|step weak|stop mid|step strong|stop", parts.map((p) => p.className));
    check("the type, the name, and what went wrong", said(parts[4]).join("|") === "Plug|Counter Plug|3 drop-outs" && parts[4].querySelector(".wrong"), said(parts[4]));
    check("nothing wrong is said, not in red", said(parts[2]).join("|") === "Switch|Stairs Light|No drop-outs" && !parts[2].querySelector(".wrong"));
    check("the signal, in a word and a number", parts[1].textContent === "Medium, 132" && parts[3].textContent === "Weak, 68");
    check("a different picture for each type", new Set([0, 2, 4, 6].map((i) => shape(parts[i]))).size === 4);
    check("the coordinator, with its network", said(parts[6]).join("|") === "Zigbee Coordinator|ZHA" && parts[6].querySelector("a[href*='/network/zha']"));
    check("the device itself is no link, the others are", !parts[0].querySelector("a") && parts[2].querySelector("a[href*='/device/']"));
    check("across where four fit", root.querySelector("ol.way").classList.contains("w4"));
    check("the pictures are not read out", parts.every((p) => [...p.querySelectorAll("svg, .line")].every((n) => n.getAttribute("aria-hidden") === "true")));
    check("no stray words", !/undefined|NaN|null/.test(root.querySelector(".waybox").textContent));
    check("its picture is beside Identity, in the second column", root.querySelector(".twocol > .sidecol .waybox"));
    const ids = [...root.querySelectorAll(".waybox marker")].map((m) => m.id);
    check("each line ends in an arrow of its own", ids.length === 3 && new Set(ids).size === 3, ids);
  }
  {
    const { parts, root } = await device({});
    check("one link runs level, with nothing in the middle", root.querySelector("ol.way").className === "way w2" && !root.querySelector(".stop.mid") && parts.length === 3);
    const full = await open(`${PREFIX}/device/${DEVICE}`, { status: (st) => ({ ...st, dashboard: "advanced" }), device: (page) => ({ ...page, route: ROUTE }) });
    check("and beside Identity in Advanced", full.root.querySelector(".twocol > .sidecol .waybox") && full.root.querySelectorAll(".waybox").length === 1);
  }
  {
    const { parts } = await device({ self: { ...ROUTE.self, now: ["unavailable", "signal"], drops: 1, stopped: 2, rejoined: 1500 } });
    check("each thing that went wrong on its own line", said(parts[0]).slice(2).join("|") === "Unavailable now|1 drop-out|Stopped reporting 2 times|Rejoined 1,500 times", said(parts[0]));
    check("rejoining often is in red", parts[0].querySelectorAll(".wrong").length === 4);
  }
  {
    const { parts } = await device({ self: { ...ROUTE.self, now: ["frozen"], stopped: 1, rejoined: 2 } });
    check("frozen now is not counted twice", said(parts[0]).slice(2).join("|") === "Frozen now|Rejoined 2 times", said(parts[0]));
    check("rejoining now and then is not in red", parts[0].querySelectorAll(".wrong").length === 1);
    const never = await device({ self: { ...ROUTE.self, now: ["never_reported"] } });
    check("never reported", said(never.parts[0])[2] === "Never reported");
  }
  {
    const { parts } = await device({ self: { ...ROUTE.self, type: null }, path: [hop("Old Thing", "Aquarium pump", null, null), { device_id: null, name: "a device not in Home Assistant", strength: 90, word: "weak" }] });
    check("a type nobody set", said(parts[0])[0] === "Type not set");
    check("a type in the owner's own words has a picture of its own", said(parts[2])[0] === "Aquarium pump" && shape(parts[2]) !== shape(parts[0]));
    check("a signal nobody measured", parts[1].textContent === "No reading" && parts[1].classList.contains("unheard"));
    check("a router Home Assistant does not have", said(parts[4]).join("|") === "Not in Home Assistant", said(parts[4]));
    check("a way that ends before the coordinator says so", said(parts[6]).join("|") === "Not known" && parts.length === 7);
  }
  {
    const { parts, root } = await device({ network: "zwave_js", network_name: "Z-Wave", unit: "dBm", path: [HOME(-91, "weak")] });
    check("Z-Wave has a controller, and dBm", parts[1].textContent === "Weak, -91 dBm" && said(parts[2]).join("|") === "Z-Wave Controller|Z-Wave" && root.querySelector(".waybox + p").textContent.startsWith("Signal in dBm: closer to 0 is better. Each number is one reading, not an average"));
  }
  {
    const long = Array.from({ length: 9 }, (_, i) => hop(`Router ${i}`, "Plug", 150, "medium"));
    const { root, parts } = await device({ path: [...long, HOME(200, "medium")] });
    check("a long way runs down the page at any width", parts.length === 21 && root.querySelector("ol.way").className === "way w11");
  }
  {
    const evil = "<img src=x onerror=alert(1)>";
    const { root } = await device({ self: { ...ROUTE.self, name: evil, type: evil }, path: [hop(evil, evil, 50, "weak"), HOME(200, "medium")] });
    check("a name is only ever text", !root.querySelector(".waybox img") && root.querySelector(".waybox").textContent.includes(evil));
  }
  const brief = (rejoins, today = true) => open(`${PREFIX}/brief`, { status: (st) => ({ ...st, dashboard: "simple" }), brief: (b) => ({ ...b, is_today: today, rejoins }) });
  {
    const rows = [{ device_id: DEVICE, name: "Switch Porch", network: "Zigbee2MQTT", times: 17, before: 1200 }];
    const { root } = await brief({ rows, help: "Check its wiring." });
    const table = [...root.querySelectorAll("table")].find((t) => t.textContent.includes("YESTERDAY"));
    check("the devices that keep rejoining, in the brief", table && [...table.querySelectorAll("tbody td")].map((c) => c.textContent).join("|") === "Switch Porch|Zigbee2MQTT|1,200|17", table && table.textContent);
    check("with what to check", root.textContent !== null && root.querySelector(".pane").textContent.includes("Check its wiring."));
    const past = await brief({ rows, help: "" }, false);
    check("a day gone by names its days", past.root.querySelector(".pane").textContent.includes("THE DAY BEFORETHIS DAY"));
    const none = await brief({ rows: [], help: "Check its wiring." });
    check("nothing on a day with none", !none.root.querySelector(".pane").textContent.includes("Rejoining"));
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
