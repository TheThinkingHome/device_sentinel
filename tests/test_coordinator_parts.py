# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_coordinator_parts.py, Version: 0.33.2 (2026-12-28)

"""The coordinator's parts fit together (rule CODE-11)."""

from __future__ import annotations

from custom_components.device_sentinel.coordinator import DeviceSentinelCoordinator


def test_no_two_parts_of_the_coordinator_share_a_name():
    """The coordinator is made of many parts, each its own class. Two
    that define one name leave a single one, silently: the other part
    then calls a function that is not its own. The exceptions are meant:
    a part that hands over, or one that calls the other's."""
    meant = {"_on_hass_stop", "on_wifi_scan_down", "on_wifi_scan_restored"}
    owner: dict[str, str] = {}
    shared = []
    for part in DeviceSentinelCoordinator.__mro__:
        if not part.__module__.startswith("custom_components.device_sentinel"):
            continue
        for name in vars(part):
            if name.startswith("__"):
                continue
            if name in owner and name not in meant:
                shared.append(f"{name}: {owner[name]} and {part.__name__}")
            owner.setdefault(name, part.__name__)
    assert not shared, shared
