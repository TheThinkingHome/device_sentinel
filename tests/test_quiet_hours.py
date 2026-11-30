# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_quiet_hours.py, Version: 0.30.15 (2026-11-29)

"""Quiet Hours begin on their start second and end on their end second
(rules NOTE-02, NOTE-07).

The window is half open: its start is quiet and its end is not, both
for a window inside one day and for one that wraps past midnight. A
window whose start and end are the same is never quiet.
"""

from __future__ import annotations

import pytest

from custom_components.device_sentinel.const import (
    CONF_QUIET_ENABLED,
    CONF_QUIET_END,
    CONF_QUIET_START,
)
from custom_components.device_sentinel.notifier import _in_quiet_hours


def _window(start, end, enabled=True):
    return {CONF_QUIET_ENABLED: enabled, CONF_QUIET_START: start, CONF_QUIET_END: end}


@pytest.mark.parametrize(
    ("now", "quiet"),
    [
        ("12:59:59", False),
        ("13:00:00", True),
        ("14:59:59", True),
        ("15:00:00", False),
    ],
)
def test_a_window_inside_one_day(now, quiet):
    assert _in_quiet_hours(_window("13:00:00", "15:00:00"), now) is quiet


@pytest.mark.parametrize(
    ("now", "quiet"),
    [
        ("21:59:59", False),
        ("22:00:00", True),
        ("00:00:00", True),
        ("07:59:59", True),
        ("08:00:00", False),
    ],
)
def test_a_window_past_midnight(now, quiet):
    assert _in_quiet_hours(_window("22:00:00", "08:00:00"), now) is quiet


def test_the_same_start_and_end_is_never_quiet():
    assert _in_quiet_hours(_window("22:00:00", "22:00:00"), "22:00:00") is False


def test_quiet_hours_off_is_never_quiet():
    assert _in_quiet_hours(_window("00:00:00", "23:59:59", enabled=False), "12:00:00") is False
