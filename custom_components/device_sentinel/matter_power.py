# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/matter_power.py, Version: 0.30.17 (2026-12-01)

"""The battery a Matter device says it takes (rule DEV-06).

A Matter device describes its own power in its Power Source cluster
(47): whether it is wired or runs on a battery, and for a battery its
common designation (an enum: 1 is AAA, 29 is CR123A), its ANSI and IEC
designations, a sentence on how to replace it, and how many cells it
takes. The attribute numbers are the Matter specification's: 19 the
replacement words, 20 the common designation, 21 ANSI, 22 IEC, 25 the
quantity.

Read from the node Home Assistant's Matter client already holds, never
by asking the device. It fills the Power row only where neither the
owner's answer nor Battery Notes' library names the battery. A count of
0, or none, is taken as 1: no battery device takes none, and the pencil
is there to correct it. A replacement sentence ("Remove the back cover
and replace the battery.") names no battery and fills nothing. A device
that reports no battery fills nothing: a plug or lamp that says nothing
is not thereby mains powered.
"""

from __future__ import annotations

import re
from typing import Any

POWER_CLUSTER = 47
FEATURE_MAP = 65532
FEATURE_BATTERY = 2
ATTR_REPLACEMENT = 19
ATTR_COMMON = 20
ATTR_ANSI = 21
ATTR_IEC = 22
ATTR_QUANTITY = 25

# The common designations by their Matter number, in the words a person
# and Battery Notes' library use. The rest name sizes too rare to list.
COMMON_DESIGNATIONS: dict[int, str] = {
    1: "AAA", 2: "AA", 3: "C", 4: "D", 7: "9V", 9: "AAAA", 10: "A", 11: "B", 13: "N",
    16: "A23", 17: "A27", 29: "CR123A", 30: "CR2", 31: "2CR5", 32: "CR-P2", 33: "CR-V3",
    34: "SR41", 35: "SR43", 36: "SR44", 37: "SR45", 38: "SR48", 39: "SR54", 40: "SR55",
    41: "SR57", 42: "SR58", 43: "SR59", 44: "SR60", 45: "SR63", 46: "SR64", 47: "SR65",
    48: "SR66", 49: "SR67", 50: "SR68", 51: "SR69", 52: "SR516", 53: "SR731", 54: "SR712",
    55: "LR932", 71: "RCR123A", 74: "18350", 76: "18650", 79: "26650",
}
# A designation written alone: letters and digits, as "LR03", "CR2032",
# "AAA" or "CR123A". A sentence is never one.
_DESIGNATION = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,11}$")
QUANTITY_MAX = 8
# Sizes named by letters alone.
_SIZES = frozenset({"AAA", "AA", "AAAA", "C", "D", "N"})


def _attribute(attributes: dict[Any, Any], endpoint: str, attribute: int) -> Any:
    return attributes.get(f"{endpoint}/{POWER_CLUSTER}/{attribute}")


def _designation(value: Any) -> str | None:
    """A battery's designation written alone, upper-case, or None."""
    if not isinstance(value, str):
        return None
    word = value.strip().upper()
    if not _DESIGNATION.match(word):
        return None
    if not any(ch.isdigit() for ch in word) and word not in _SIZES:
        return None
    return word


def reported_battery(node: Any) -> tuple[str, int] | None:
    """The battery type and count the device reports, or None.

    The first Power Source with the battery feature that names its
    battery: by its common designation, then its IEC, then its ANSI
    designation, then its replacement words when those are a designation
    alone ("AAA", "CR123A").
    """
    attributes = getattr(getattr(node, "node_data", None), "attributes", None)
    if not isinstance(attributes, dict):
        return None
    endpoints: list[str] = []
    for path, value in attributes.items():
        parts = str(path).split("/")
        if len(parts) != 3 or parts[1] != str(POWER_CLUSTER) or parts[2] != str(FEATURE_MAP):
            continue
        if isinstance(value, int) and not isinstance(value, bool) and value & FEATURE_BATTERY:
            endpoints.append(parts[0])
    for endpoint in sorted(endpoints, key=lambda e: int(e) if e.isdigit() else 0):
        common = _attribute(attributes, endpoint, ATTR_COMMON)
        kind = (
            COMMON_DESIGNATIONS.get(common) if isinstance(common, int) and not isinstance(common, bool) else None
        )
        kind = (
            kind
            or _designation(_attribute(attributes, endpoint, ATTR_IEC))
            or _designation(_attribute(attributes, endpoint, ATTR_ANSI))
            or _designation(_attribute(attributes, endpoint, ATTR_REPLACEMENT))
        )
        if kind is None:
            continue
        count = _attribute(attributes, endpoint, ATTR_QUANTITY)
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= QUANTITY_MAX:
            count = 1
        return kind, count
    return None
