# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_report_spans_in_words.py, Version: 0.30.13 (2026-11-28)

"""The maintainer reports' gap cells read in the dashboard's one style,
days and hours under a week and weeks in halves past it (rule GEN-09); a
gap held at the history length still reads "more than" it."""

from homeassistant.core import HomeAssistant

from .helpers import setup_coordinator

DAY = 86400.0


async def test_a_gap_reads_as_the_dashboard_does(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    assert coord._fmt_gap(5.5 * DAY) == "5 days 12h"
    assert coord._fmt_gap(3 * 3600.0) == "3h"
    assert coord._fmt_gap(10.6 * DAY) == "a week and a half"
    assert coord._fmt_gap(None) == "-"
    cap = coord.gap_cap()
    if cap is not None:
        assert coord._fmt_gap(cap + DAY).startswith("more than")
