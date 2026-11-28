# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_long_durations.py, Version: 0.30.13 (2026-11-28)

"""Figures a person can read: long spans, a running silence, a scale
(rules GEN-09, FRZ-13).

Hours carried past the point of meaning are unreadable: 1485.3h in one
report and 61.9d in another for the same flat battery, a silence cut
by a restart shown as two pieces and never as its whole, a rhythm
chart with an axis of 1032 hours against a rhythm of 1.6, so every
ordinary day lies flat on the floor.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_EPISODES,
    DEV_DAILY_MAX,
    EP_AT,
    EP_DEVICE_ID,
    EP_ENDED,
    EP_LAG,
    EP_NAME,
    EP_SINCE,
)
from custom_components.device_sentinel.durations import long_span

from .helpers import register_device, setup_coordinator

PANEL = (
    Path(__file__).parents[1]
    / "custom_components" / "device_sentinel" / "frontend" / "panel.js"
)
HOUR = 3600.0
DAY = 86400.0


@pytest.mark.parametrize(
    ("hours", "said"),
    [
        (48, "2 days"),
        (60, "2 and a half days"),
        (72, "3 days"),
        (240, "10 days"),
        (252, "a week and a half"),  # ten and a half days, where weeks begin
        (264, "a week and a half"),  # rounded down (rule GEN-09)
        (336, "2 weeks"),
        (432, "2 and a half weeks"),
        (1032, "6 weeks"),           # a long absence
        (1485.3, "8 and a half weeks"),  # a battery flat for months
    ],
)
def test_a_long_span_reads_in_days_then_weeks(hours: float, said: str):
    assert long_span(hours * HOUR) == said


def test_the_panel_says_the_same_words():
    """The dashboard and the reports word a duration the same way."""
    text = PANEL.read_text(encoding="utf-8")
    assert "halves(Math.max(s / (7 * 86400), 1), \"week\")" in text
    assert "a ${noun} and a half" in text
    assert "and a half ${noun}s" in text


async def test_a_report_reads_a_long_duration_in_words(hass: HomeAssistant):
    device, _entities = register_device(hass, "d1", name="Watering Kit")
    coord = await setup_coordinator(hass)
    assert coord._human_span(62 * DAY) == "8 and a half weeks"
    assert coord._human_span(17.4 * HOUR) == "17h"
    assert coord._episode_duration(43 * DAY) == "6 weeks"
    assert coord._episode_duration(9 * HOUR) == "9h"


async def test_a_running_silence_shows_the_whole_silence(hass: HomeAssistant):
    """A running silence shows its whole length, not a truncated lower
    bound."""
    device, _entities = register_device(hass, "d2", name="Watering Kit")
    coord = await setup_coordinator(hass)
    now = dt_util.utcnow().timestamp()
    coord.data[DATA_EPISODES] = [{
        EP_DEVICE_ID: device.id, EP_NAME: "Watering Kit",
        EP_SINCE: now - 19.3 * HOUR, "basis": 540.0, "window": 2290.0,
        EP_ENDED: "intervention (reboot)", EP_AT: now - 11.13 * HOUR,
        EP_LAG: None, "learned": None, "taint_seconds": None, "signal": None,
    }]
    await hass.async_add_executor_job(coord._write_reports, "test")
    text = Path(
        hass.config.path("device_sentinel", "silence_episodes.md")
    ).read_text(encoding="utf-8")
    row = [line for line in text.splitlines() if "Watering Kit" in line][0]
    assert "| 19h |" in row, row
    assert "not yet, 11h since the reboot" in row, row
    assert "8.17h" not in row, "the truncated lower bound is gone"

    page = coord.dashboard_device(device.id)
    assert round(page["silences"][0]["silence_total"] / HOUR, 1) == 19.3


async def test_a_resumed_silence_keeps_its_own_length(hass: HomeAssistant):
    device, _entities = register_device(hass, "d3", name="Door Entryway")
    coord = await setup_coordinator(hass)
    now = dt_util.utcnow().timestamp()
    coord.data[DATA_EPISODES] = [{
        EP_DEVICE_ID: device.id, EP_NAME: "Door Entryway",
        EP_SINCE: now - 5 * HOUR, "basis": 540.0, "window": 2290.0,
        EP_ENDED: "resumed", EP_AT: now - 3 * HOUR,
        EP_LAG: None, "learned": "yes", "taint_seconds": None, "signal": None,
    }]
    await hass.async_add_executor_job(coord._write_reports, "test")
    row = [
        line
        for line in Path(
            hass.config.path("device_sentinel", "silence_episodes.md")
        ).read_text(encoding="utf-8").splitlines()
        if "Door Entryway" in line
    ][0]
    assert "| 2h |" in row, row
    assert "still silent" not in row


async def test_a_rhythm_chart_is_scaled_to_what_can_be_read(hass: HomeAssistant):
    """The absence stays in the history and out of the scale."""
    device, _entities = register_device(hass, "d4", name="Vibration FJ40")
    coord = await setup_coordinator(hass)
    record = coord.data["devices"][device.id]
    ordinary = [1.4 * HOUR] * 20
    record[DEV_DAILY_MAX] = [*ordinary[:10], 43 * DAY, *ordinary[10:]]
    page = coord.dashboard_device(device.id)
    scale = page["rhythm"]["scale"]
    window = page["status"]["window"]
    assert scale is not None and scale < 4 * HOUR, scale
    assert scale >= window, (scale, window)
    assert 43 * DAY in page["rhythm"]["daily"], "the absence is still recorded"


async def test_a_long_day_neither_rule_reads_leaves_the_scale(hass: HomeAssistant):
    """A day of 238.6 hours, older than both rules read, must not draw every
    rhythm chart 240 hours high. The scale is taken from the days the two
    rules read, less the days they set aside (rule FRZ-22).
    """
    device, _entities = register_device(hass, "slzb", name="SLZB-06")
    coord = await setup_coordinator(hass)
    record = coord.data["devices"][device.id]
    ordinary = [(1.0 + 0.05 * (index % 5)) * HOUR for index in range(70)]
    ordinary[8] = 238.6 * HOUR
    record[DEV_DAILY_MAX] = ordinary
    page = coord.dashboard_device(device.id)
    scale = page["rhythm"]["scale"]
    assert scale is not None and scale < 4 * HOUR, scale
    assert scale >= page["status"]["window"]
    assert 238.6 * HOUR in page["rhythm"]["daily"], "the long day is still recorded"


def test_the_chart_draws_a_day_beyond_the_scale_at_the_top():
    text = PANEL.read_text(encoding="utf-8")
    assert "page.rhythm.scale" in text
    assert "a day beyond the scale, drawn at the top." in text


def test_the_compact_format_at_every_boundary():
    """Seconds below ninety, minutes below ninety, hours below two days,
    days below two weeks, then weeks (rule GEN-09).
    """
    from custom_components.device_sentinel.durations import compact_span

    assert compact_span(0) == "0s"
    assert compact_span(45) == "45s"
    assert compact_span(89) == "89s"
    assert compact_span(90) == "2m"
    assert compact_span(1062) == "18m"
    assert compact_span(90 * 60) == "2h"
    assert compact_span(2 * 86400) == "2 days"
    assert compact_span(14 * 86400) == "2 weeks"
    assert compact_span(30 * 86400, cap=30 * 86400) == "more than 30 days"
    assert compact_span(float("nan")) == "?"


def test_the_one_compact_format_at_its_boundaries():
    """Seconds below ninety, then minutes below an hour, whole hours below
    a day, days and hours below a week, then weeks in halves; no decimals;
    a half rounds up, as on the dashboard; "more than" at a cap; unknown
    for what is not a number (rule GEN-09).
    """
    from custom_components.device_sentinel.durations import compact_span

    cases = {
        0: "0s", 22: "22s", 89: "89s", 90: "2m", 1062: "18m",
        59 * 60: "59m", 59.5 * 60: "1h", 89 * 60: "1h", 90 * 60: "2h",
        2.5 * 3600: "3h", 4 * 3600: "4h", 23.4 * 3600: "23h",
        23.5 * 3600: "1 day", 2 * 86400: "2 days", 5.5 * 86400: "5 days 12h",
        25 * 3600: "1 day 1h", 6.99 * 86400: "1 week", 14 * 86400: "2 weeks",
        10.6 * 86400: "a week and a half", 167.6 * 3600: "1 week", 42.9 * 86400: "6 weeks", -5: "0s",
    }
    for seconds, shown in cases.items():
        assert compact_span(seconds) == shown, (seconds, compact_span(seconds))
    assert compact_span(200 * 86400, cap=180 * 86400) == "more than 180 days"
    assert compact_span(float("nan")) == "?"
