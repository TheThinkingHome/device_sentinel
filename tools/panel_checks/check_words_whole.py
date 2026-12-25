# File: tools/panel_checks/check_words_whole.py, Version: 0.32.10 (2026-12-24)
"""Words stay whole in the dashboard's tables and the device page's
label chips on a phone (rule DASH-04).

jsdom lays nothing out, so this check runs the panel in a real browser
(Chrome through Playwright) at phone widths, answering its calls with
the captured test houses. In every table on show, each word of each
heading and cell must fit inside its column, and no word in a label
chip may be split over two lines: Walter's "Lutron" read "Lutr" and
"on" on his iPhone. Every table counts, in a scrolling box or not: the
battery weeks had their own table on a phone, outside a box, and read
"AVERA GE". A phone turned on its side and back is read too.

The Settings page is opened out at the same widths and must be no wider
than the screen: a list to add a device from was as wide as the longest
name in it, and pushed the page off a phone's edge.

Run with: python3 check_words_whole.py [path/to/panel.js]
Needs Playwright and Google Chrome (or Chromium) on this machine.
"""

from __future__ import annotations

import functools
import http.server
import json
import pathlib
import shutil
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PANEL = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[1] / "custom_components" / "device_sentinel" / "frontend" / "panel.js"
WIDTHS = (360, 390)
CHROME = next((p for p in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser") if pathlib.Path(p).exists()), None)

COUNTS = {"frozen": 0, "unavailable": 0, "never_reported": 0, "battery": 0, "signal": 0, "drops": 0}
# Networks as a house with four of them shows them, with the longest
# words each column can hold.
NETWORKS = {"rows": [
    {"key": "z2m", "name": "Zigbee2MQTT", "kind": "z2m", "status": {"state": "ok", "words": "Running", "since": None},
     "watched": 18, "with_problem": 2, "counts": {**COUNTS, "unavailable": 1, "battery": 2},
     "last_outage": None, "outages": 0},
    {"key": "zwave", "name": "Z-Wave", "kind": "zwave", "status": {"state": "ok", "words": "Running", "since": None},
     "watched": 17, "with_problem": 0, "counts": dict(COUNTS),
     "last_outage": {"went_down": "2026-12-06T21:09:00+00:00", "what": "Z-Wave JS", "duration": 120, "devices": 17, "open": False},
     "outages": 1},
    {"key": "mqtt", "name": "MQTT Broker", "kind": "mqtt", "status": {"state": "ok", "words": "Running", "since": None},
     "watched": 0, "with_problem": 0, "counts": dict(COUNTS), "last_outage": None, "outages": 0},
    {"key": "wifi", "name": "Wi-Fi", "kind": "wifi", "status": {"state": "ok", "words": "Connected", "since": None},
     "watched": 5, "with_problem": 0, "counts": dict(COUNTS), "last_outage": None, "outages": 0},
]}

# Labels on the device page, as long as a house gives them, with what
# each one mutes.
ACTIONS = {
    "area_id": None, "name_by_user": None, "integration_name": None, "last_seen_off": False,
    "labels": [
        {"id": "lutron", "name": "Lutron Caseta Smart Bridge", "meaning": "mutes freeze and unavailable"},
        {"id": "quiet", "name": "Quiet", "meaning": "mutes battery and signal"},
        {"id": "seasonal", "name": "Seasonal Decorations", "meaning": "mutes everything"},
    ],
    "mutes": {
        "everything": {"on": True, "source": "label: Seasonal Decorations", "here": False, "labels": ["seasonal"]},
        "freeze": {"on": True, "source": "label: Lutron Caseta Smart Bridge", "here": False, "labels": ["lutron"]},
        "battery": {"on": True, "source": "label: Quiet", "here": False, "labels": ["quiet"]},
        "signal": {"on": True, "source": "label: Quiet", "here": False, "labels": ["quiet"]},
    },
}

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>html,body{margin:0;background:#111;color:#e1e1e1;font-family:Roboto,Arial,sans-serif}
:root{--card-background-color:#1c1c1c;--primary-text-color:#e1e1e1;--secondary-text-color:#9b9b9b;--divider-color:#3a3a3a;--primary-color:#03a9f4}</style>
</head><body><script>customElements.define("ha-menu-button", class extends HTMLElement {});</script>
<script src="panel.js"></script><script>
(async () => {
  const payloads = await (await fetch("payloads.json")).json();
  const query = new URLSearchParams(location.search);
  const panel = document.createElement("device-sentinel-panel");
  document.body.append(panel);
  panel.route = { prefix: "/device-sentinel", path: query.get("p") };
  panel.hass = {
    callWS: async (message) => {
      const kind = message.type.replace("device_sentinel/", "");
      if (kind === "status") { const s = JSON.parse(JSON.stringify(payloads.status)); s.dashboard = query.get("m"); return s; }
      if (!(kind in payloads)) throw new Error("no payload for " + kind);
      return JSON.parse(JSON.stringify(payloads[kind]));
    },
    fetchWithAuth: async () => ({ ok: true, blob: async () => new Blob(["{}"]) }),
    connection: { subscribeMessage: async () => () => {} },
    user: { is_admin: true }, states: {}, themes: { darkMode: true },
  };
})();
</script></body></html>"""

MEASURE = """() => {
  const root = document.querySelector("device-sentinel-panel").shadowRoot;
  const probe = document.createElement("span");
  root.append(probe);
  const broken = [];
  const shown = [...root.querySelectorAll(".pane table")].filter((table) => table.getClientRects().length);
  for (const table of shown) {
    for (const cell of table.querySelectorAll("th, td")) {
      if (cell.querySelector("table") || !cell.getClientRects().length) continue;
      const style = getComputedStyle(cell);
      const room = cell.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      probe.style.cssText = `position:absolute;visibility:hidden;white-space:nowrap;font:${style.font};letter-spacing:${style.letterSpacing};text-transform:${style.textTransform}`;
      for (const word of cell.innerText.split(/\\s+/)) {
        if (!word || word.length > 24) continue;
        probe.textContent = word;
        const need = probe.getBoundingClientRect().width;
        if (need > room + 0.5) broken.push(`${word} (${Math.round(need)} > ${Math.round(room)})`);
      }
    }
  }
  probe.remove();
  // A word in a label chip is split when its letters sit on two lines.
  const range = document.createRange();
  for (const chip of root.querySelectorAll(".labelchip")) {
    const walker = document.createTreeWalker(chip, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      for (const match of node.data.matchAll(/\\S+/g)) {
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const tops = new Set([...range.getClientRects()].filter((r) => r.width > 0).map((r) => Math.round(r.top)));
        if (tops.size > 1) broken.push(`chip: ${match[0]}`);
      }
    }
  }
  return [shown.length, broken, shown.some((table) => table.classList.contains("figrows"))];
}"""


OPEN_SETTINGS = """() => {
  const boxes = [...document.querySelector("device-sentinel-panel").shadowRoot.querySelectorAll("details")];
  for (const box of boxes) box.open = true;
  return [boxes.length, document.documentElement.scrollWidth];
}"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    """Serves the page without a line for each request."""

    def log_message(self, *args: object) -> None:
        """Say nothing."""


def main() -> int:
    if CHROME is None:
        print("  SKIP  no Chrome or Chromium on this machine")
        return 0
    payloads = json.loads((HERE / "payloads.json").read_text())
    # The other captured house's device has the battery weeks.
    weeks = json.loads((HERE / "payloads_fleet.json").read_text())["device"]["battery"]
    payloads["device"]["battery"] = {**weeks, "weeks": [93.9, 93.0, 94.0, 100.0], "now": 100}
    payloads["networks"] = NETWORKS
    # A Problem List and short drop-outs to lay out (rules LIST-15, BRIEF-19).
    device_id = payloads["_ids"]["bravo"]
    payloads["problem_list"] = {"rows": [
        {"uid": f"u{i}", "device_id": device_id, "name": name, "integration": "mqtt", "integration_name": "Zigbee2MQTT",
         "reason": reason, "tone": tone, "rank": i, "details": details, "since": "2026-09-24T12:00:00+00:00",
         "acknowledged": False, "mutes": mutes, "never_reported": False}
        for i, (name, reason, tone, details, mutes) in enumerate((
            ("Temperature Refrigerator Downstairs", "Stopped reporting", "bad", "It normally reports within 1h 20m.", ["freeze"]),
            ("Door Laundry", "Dead battery", "bad", "Stopped reporting with its battery at 8%. Replace or recharge 2× AAA.", ["freeze", "battery"]),
            ("Leak Bathroom", "Never reported", "bad", "It has never reported since Device Sentinel first saw it.", ["freeze"]),
        ))
    ]}
    payloads["brief"]["drops"] = {"help": "A short drop-out is a device that lost its connection.", "rows": [
        {"device_id": device_id, "name": "Plug Terrace Twinkle Lights", "network": "Zigbee2MQTT", "times": 12, "longest": "28m",
         "last": "2026-09-25T09:00:00+00:00", "with": "Plug Master Router, Switch Master Entryway"},
    ]}
    payloads["device"]["identity"]["actions"] = ACTIONS
    # Settings with a device name as long as a house gives one.
    settings = json.loads((HERE / "settings_page.json").read_text())
    for heading in settings["headings"]:
        for group in heading["groups"]:
            for field in group["fields"]:
                if field["selector"].get("multiple"):
                    field["selector"]["options"] = [
                        {"value": "long", "label": "Temperature and Humidity Sensor, Upstairs Bathroom Cabinet (zigbee2mqtt)"}]
    payloads["settings"] = settings
    device = payloads["_ids"]["bravo"]
    paths = ["", "/integrations", "/networks", "/devices", "/battery-trends", "/signal-trends",
             "/recommendations", "/whats-new", f"/device/{device}?from=devices"]
    passed = failed = 0
    with tempfile.TemporaryDirectory() as folder:
        site = pathlib.Path(folder)
        shutil.copy(PANEL, site / "panel.js")
        (site / "payloads.json").write_text(json.dumps(payloads))
        (site / "page.html").write_text(PAGE)
        handler = functools.partial(Quiet, directory=folder)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        with sync_playwright() as play:
            browser = play.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
            for width, before in [*((w, w) for w in WIDTHS), (390, 844)]:
                for mode in ("simple", "advanced"):
                    for path in paths:
                        page = browser.new_page(viewport={"width": before, "height": 800})
                        page.goto(f"http://127.0.0.1:{port}/page.html?p={path}&m={mode}")
                        page.wait_for_timeout(900)
                        if before != width:
                            page.set_viewport_size({"width": width, "height": 800})
                            page.wait_for_timeout(300)
                        tables, broken, week_rows = page.evaluate(MEASURE)
                        page.close()
                        where = f"{width}px" if before == width else f"{before}px turned to {width}px"
                        label = f"{where} {mode} {path.split('?')[0] or '/'}: {tables} tables, every word whole"
                        # Simple leaves the weeks out of the device page.
                        if mode == "advanced" and path.startswith("/device/") and not week_rows:
                            broken = [*broken, "the battery weeks were not drawn, so not read"]
                        if broken:
                            failed += 1
                            print(f"  FAIL  {label}\n        broken: {broken[:8]}")
                        else:
                            passed += 1
                            print(f"  ok    {label}")
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": width, "height": 800})
                page.goto(f"http://127.0.0.1:{port}/page.html?p=/settings&m=simple")
                page.wait_for_timeout(900)
                opened, wide = page.evaluate(OPEN_SETTINGS)
                page.close()
                if opened and wide <= width:
                    passed += 1
                    print(f"  ok    {width}px settings: {opened} headings open, no wider than the screen")
                else:
                    failed += 1
                    print(f"  FAIL  {width}px settings: {opened} headings open, the page is {wide} pixels wide")
            browser.close()
        server.shutdown()
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
