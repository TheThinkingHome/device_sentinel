# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_manifest_dependencies.py, Version: 0.30.23 (2026-12-06)

"""The manifest depends on frontend, http, panel_custom and websocket_api,
loads after esphome, hassio, lutron_caseta, mqtt, recorder and zha, and
names nothing else (rules STACK-03, STACK-08, DASH-01, DASH-18, UP-12).

Extended Diagnostics may read another integration's private state, and
nothing goes in the manifest for it, so a reader of the manifest never
sees integrations Device Sentinel does not use. Home Assistant's own
validator, hassfest, refuses an undeclared import, so this test holds
both halves and the gate catches what hassfest would.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent / "custom_components" / "device_sentinel"

# The only other integrations the code may import: the entity platforms
# Device Sentinel provides and the core services it uses, which
# hassfest accepts.
ALLOWED = {"button", "diagnostics", "frontend", "http", "panel_custom", "repairs", "sensor", "todo", "websocket_api",
           # Home Assistant's own statistics, read for a Z-Wave
           # controller's radio noise, and named in after_dependencies
           # (rule DASH-18).
           "recorder",
           # The Supervisor's own client, which Home Assistant offers
           # integrations, for the Wi-Fi adapters, the scan and the
           # hardware, and named in after_dependencies (rule UP-12).
           "hassio",
           # Home Assistant's core: its settings for what Assist and the
           # voice assistants see, to hide the Problem List from them
           # (rule LIST-14). It is not an integration a manifest names;
           # hassfest counts it as core.
           "homeassistant"}


def test_the_manifest_declares_nothing_new():
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    # esphome: its deep-sleep and connection flags, read by detection, named
    # so a reader of the manifest sees it, and loaded first so the flags are
    # there at the first read. after_dependencies only, so Device Sentinel
    # starts without it (rule STACK-08).
    # mqtt: a soft dependency, so a house without it still loads
    # (rule STACK-03).
    # zha: the time ZHA last heard each device, read the same way
    # (rule STACK-04).
    # lutron_caseta: its hub's session, read to judge the hub up or down
    # (rule STACK-09).
    # recorder: Home Assistant's long-term statistics, read for a Z-Wave
    # controller's typical radio noise; Device Sentinel starts without
    # it (rule DASH-18).
    # hassio: the Supervisor's client, for the Wi-Fi adapters, the scan
    # and the hardware, loaded first so it is ready at the first scan.
    # after_dependencies only, so a house without the Supervisor starts
    # as before (rule UP-12).
    # frontend and panel_custom: the dashboard is registered through
    # panel_custom, so both are set up first (rule DASH-01).
    assert manifest.get("after_dependencies") == ["esphome", "hassio", "lutron_caseta", "mqtt", "recorder", "zha"]
    assert manifest.get("dependencies") == ["frontend", "http", "panel_custom", "websocket_api"]
    assert "requirements" not in manifest


def test_no_integration_is_imported():
    found = set()
    for path in ROOT.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        found |= set(re.findall(r"homeassistant\.components\.([a-z_]+)", text))
    assert found <= ALLOWED, sorted(found - ALLOWED)
