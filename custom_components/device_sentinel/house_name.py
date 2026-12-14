# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/house_name.py, Version: 0.31.9 (2026-12-14)

"""House Name: the name alerts and the Daily Brief use (rule NOTE-14).

Set under Notifications, so a person who runs more than one Home
Assistant can tell their alerts apart. Left alone it reads Device
Sentinel.
"""

from __future__ import annotations

from typing import Any

from .const import CONF_HOUSE_NAME, DEFAULT_HOUSE_NAME, HOUSE_NAME_MAX_LENGTH


def clean_house_name(value: Any) -> str:
    """The name as alerts use it: one line, its spaces closed up, at
    most 40 characters, or Device Sentinel when empty or not text."""
    if not isinstance(value, str):
        return DEFAULT_HOUSE_NAME
    name = " ".join(value.split())[:HOUSE_NAME_MAX_LENGTH].strip()
    return name or DEFAULT_HOUSE_NAME


def house_name_of(owner: Any) -> str:
    """The house name from whatever holds the entry."""
    options = getattr(getattr(owner, "entry", None), "options", None) or {}
    return clean_house_name(options.get(CONF_HOUSE_NAME, DEFAULT_HOUSE_NAME))
