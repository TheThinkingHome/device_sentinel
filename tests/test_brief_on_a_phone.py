# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_brief_on_a_phone.py, Version: 0.32.10 (2026-12-24)

"""The brief's page fits a phone (rule BRIEF-12).

The Now table has five columns. On a phone DETAILS was a word or two
wide and FOR was off the edge, so a wide table is a block for each row
there.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .helpers import setup_coordinator

WIDE = "\n".join((
    "# Device Sentinel Daily Brief", "", "## Now", "",
    "| DEVICE | REASON | DETAILS | SINCE | FOR |",
    "|---|---|---|---|---|",
    "| Hall Lamp | Unavailable |  | Dec 19, 2:46 AM | 5 days |",
    "| Leak <b> | Never reported | Check it. | discovered Aug 18, 9:28 PM | 17 weeks |",
    "", "## Last 24 Hours", "",
    "| TIME | DEVICE | WHAT HAPPENED |",
    "|---|---|---|",
    "| 9:00 AM | Hall Lamp | recovered |",
))


async def test_a_wide_table_names_its_figures_for_a_phone(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    page = coord._render_brief_html(WIDE)
    assert "<table class='blocks'>" in page and "<tr class='head'>" in page
    assert "<td class='who'>Hall Lamp</td>" in page
    # Hidden in the markup itself, so a mail program that drops the
    # styles shows the table alone.
    assert "<td><span class='col' style='display:none'>Since: </span>Dec 19, 2:46 AM</td>" in page
    assert "<span class='col' style='display:none'>For: </span>5 days" in page
    # An empty cell is no line on a phone, and what says for itself has
    # no name before it.
    assert "<td class='none'></td>" in page
    assert "<td>Check it.</td>" in page and "<td>discovered Aug 18, 9:28 PM</td>" in page
    assert "Leak &lt;b&gt;" in page
    assert "@media (max-width: 640px)" in page


async def test_a_table_that_fits_stays_a_table(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    page = coord._render_brief_html(WIDE)
    assert "<table>\n<tr><th>TIME</th><th>DEVICE</th><th>WHAT HAPPENED</th></tr>" in page
    assert "<td>recovered</td>" in page
