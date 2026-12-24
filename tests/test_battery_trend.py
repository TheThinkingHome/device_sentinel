# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_trend.py, Version: 0.32.9 (2026-12-24)

"""The battery trend by the week, and the reading from the orange line
(rules BAT-10, BAT-11, BAT-12).

A battery is falling when its orange line, the smoothed line the device
page draws, falls at least half a point a week at the faster of its
14-day and 28-day paces; speeding up when the 14-day pace is at least
1.5 times the 28-day one; level otherwise. The weekly averages are still
shown beside it.

Every series here comes from a real house, unless it says otherwise.
"""

from __future__ import annotations

from custom_components.device_sentinel.battery_projection import accelerating_pace
from custom_components.device_sentinel.report_battery import (
    battery_month_drop,
    battery_sentence,
    battery_trend,
    battery_weeks,
    battery_words,
)

from .battery_histories import DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW

# S63: steady for two weeks, then down 2.5, 5.2, 6.4 a week.
S63 = [73.5, 74.0, 74.0, 74.0, 74.5, 74.5, 75.0, 74.5, 74.5, 74.5, 74.5, 74.5,
       74.0, 74.0, 74.0, 74.0, 72.5, 73.0, 72.5, 72.5, 72.5, 72.0, 70.5, 70.0,
       68.5, 67.0, 67.5, 67.5, 65.0, 65.5, 65.0, 64.5, 63.0, 61.5, 60.5, 59.5,
       58.0, 57.5, 57.5]
# S71: about four points a week throughout, with one pause.
S71 = [81.5, 82.0, 81.0, 80.5, 81.0, 80.0, 79.0, 78.5, 77.0, 76.5, 76.0, 75.5,
       75.0, 75.0, 73.5, 73.0, 72.5, 71.5, 72.0, 72.5, 73.0, 72.0, 72.5, 72.5,
       71.5, 70.0, 69.0, 68.0, 66.0, 64.5, 65.5, 66.0, 66.5, 66.5, 66.5, 64.0,
       62.5, 61.5, 61.0]
# S91: one point a week, as even as a cell gets.
S91 = [96.0, 96.0, 96.0, 95.0, 95.0, 95.0, 95.0, 95.0, 95.0, 95.0, 95.0, 94.0,
       94.0, 94.0, 94.0, 94.0, 94.0, 94.0, 94.0, 93.0, 93.0, 93.0, 93.0, 93.0,
       92.0, 92.0, 92.0, 92.0, 92.0, 92.0, 92.0, 92.0, 91.0, 91.0, 91.0, 91.0,
       90.0, 90.0, 90.0]
# Door Master Shower, which a slope would call "just started falling"
# while its weekly averages rose.
DOOR_MASTER_SHOWER = [76.5, 75.0, 76.0, 76.0, 76.0, 77.5, 76.0, 74.5, 76.0,
                      75.5, 77.0, 76.5, 77.0, 77.0, 77.0, 77.0, 77.0, 75.5,
                      75.0, 74.0, 75.0, 75.5, 75.0, 75.5, 75.0, 77.0, 76.5,
                      76.5, 76.5, 76.0, 76.5, 76.5, 76.5, 76.0, 77.5, 77.0,
                      77.5, 77.5, 77.5, 77.0, 77.0, 76.5]
# Temperature Master Shower, which a slope would call accelerating.
TEMPERATURE_MASTER_SHOWER = [99.5, 99.5, 99.0, 99.0, 98.5, 99.0, 99.5, 98.0,
                             98.0, 98.0, 99.0, 98.5, 97.0, 97.5, 98.5, 98.5,
                             98.0, 97.0, 98.0, 98.0, 98.0, 97.5, 97.0, 96.0,
                             97.5, 98.0, 98.0, 97.0, 98.0, 97.0, 97.0, 97.0,
                             96.5, 97.0, 97.0, 97.5, 97.0, 96.5, 95.0, 96.0,
                             96.0, 96.5]


def test_weeks_are_whole_and_counted_back_from_the_newest_day():
    series = [float(i) for i in range(20)]
    # 20 days: two whole weeks, days 6 to 12 and 13 to 19.
    assert battery_weeks(series) == [9.0, 16.0]
    assert battery_weeks(list(range(50)), 5)[-1] == 46.0
    assert len(battery_weeks([50.0] * 60)) == 5
    assert battery_weeks([50.0] * 6) == []


def test_a_wobbling_cell_is_level():
    """A cell that wobbles by tenths, its weekly averages rising, is stable
    (rule BAT-11)."""
    trend = battery_trend(DOOR_MASTER_SHOWER, 76.0, True)
    assert trend["reading"] == "" and trend["pace"] is None and trend["level"] is True
    assert battery_words(trend, False) == "Stable"


def test_a_cell_above_its_ceiling_is_not_judged():
    """At 96 percent a cell slowly losing 0.6 points a week is over three
    times its threshold, and nothing is said (rule BAT-10)."""
    trend = battery_trend(TEMPERATURE_MASTER_SHOWER, 96.0, True, 30.0)
    assert trend["reading"] == "" and trend["level"] is False
    assert battery_words(trend, False) == ""


def test_half_a_point_a_week_is_falling():
    """Made up: 0.08 points a day is 0.56 a week, falling; 0.07 is 0.49,
    level (rule BAT-11)."""
    falling = [round(80.0 - 0.08 * day, 2) for day in range(28)]
    assert battery_trend(falling, falling[-1], True)["reading"] == "falling"
    nearly = [round(80.0 - 0.07 * day, 2) for day in range(28)]
    assert battery_trend(nearly, nearly[-1], True)["level"] is True


def test_a_history_under_four_weeks_is_not_judged():
    """27 heard days of the last 42 is too few, 28 is enough; the weeks
    are shown either way (rule BAT-10)."""
    falling = [round(80.0 - 0.3 * day, 2) for day in range(28)]
    short = battery_trend(falling[1:], falling[-1], True)
    assert short["reading"] == "" and short["pace"] is None and len(short["weeks"]) == 3
    assert battery_trend(falling, falling[-1], True)["reading"] == "falling"
    # An unheard day counts against it: 28 slots, one empty.
    gap = falling[:10] + [None] + falling[11:]
    assert battery_trend(gap, falling[-1], True)["reading"] == ""


def test_the_door_sped_up_and_swings_wider_as_it_ran_down():
    """Door 2nd Bedroom at 6.5 percent: 2.1 points a week over two weeks
    against 1.2 over four, and its readings swing 2.9 points from the
    line, up from 1.2 eight weeks before (rule BAT-12)."""
    trend = battery_trend(DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW, True, 30.0)
    assert trend["reading"] == "accelerating" and round(trend["pace"], 1) == 2.1
    assert trend["swing"] is True
    assert round(trend["bounce"], 1) == 2.9 and round(trend["bounce_before"], 1) == 1.2
    assert battery_words(trend, True) == "Below the threshold, falling and speeding up"
    assert battery_words(trend, True, False) == "Crossed the threshold, falling and speeding up"
    assert accelerating_pace(DOOR_2ND_BEDROOM) == trend["pace"]


def test_s63_sped_up_then_fell_fast():
    """S63: steady, then down 2.5, 5.2 and 6.4 points a week. It reads
    speeding up while the fall gathers pace, then falling once the last
    four weeks are all fast (rules BAT-11, BAT-12)."""
    days = [battery_trend(S63[:end], S63[end - 1], True)["reading"] for end in range(28, len(S63) + 1)]
    assert days[:7] == ["accelerating"] * 7 and days[7:] == ["falling"] * 5
    trend = battery_trend(S63, 57.5, True)
    assert round(trend["pace"], 1) == 5.9 and battery_words(trend, False) == "Falling"


def test_an_even_fall_is_falling():
    for series, level, pace in ((S71, 61.0, 3.9), (S91, 90.0, 1.3)):
        trend = battery_trend(series, level, True)
        assert trend["reading"] == "falling" and round(trend["pace"], 1) == pace
        assert accelerating_pace(series) is None


def test_the_reading_words():
    """Every part found, said together (rule BAT-12)."""
    level = {"reading": "", "level": True}
    falling = {"reading": "falling"}
    speeding = {"reading": "accelerating"}
    assert [battery_words(t, False) for t in (falling, speeding, level)] == [
        "Falling", "Falling, speeding up", "Stable"]
    assert [battery_words(t, True) for t in (falling, speeding, level)] == [
        "Below the threshold and falling", "Below the threshold, falling and speeding up",
        "Below the threshold but stable"]
    assert battery_words({"reading": ""}, True) == "Below the threshold"
    assert battery_words({"reading": ""}, False) == ""


def test_a_coarse_cell_is_not_judged_and_a_reading_of_nought_is():
    """Coarse steps are judged against the low threshold alone (rule
    BAT-09). A reading of 0 is judged as every other reading is: a sag under
    load, and the battery is empty only when its device stops reporting
    (rule BAT-15)."""
    assert battery_trend(S63, 57.0, False)["reading"] == ""
    assert battery_trend([5.0] * 7 + [0.0] * 7, 0.0, True)["reading"] == ""  # under four weeks
    trend = battery_trend(DOOR_2ND_BEDROOM + [0.0], 0.0, True, 30.0)
    assert trend["reading"] == "accelerating" and trend["swing"] is True
    assert battery_words(trend, True) == "Below the threshold, falling and speeding up"


def test_under_two_weeks_nothing_is_said():
    assert battery_trend([90.0] * 7 + [80.0] * 6, 80.0, True)["reading"] == ""


def test_the_month_drop_and_the_sentence():
    # Weekly averages 73.71, 71.21, 66.0, 59.64: 14.07 points in four weeks.
    assert round(battery_month_drop(S63), 2) == 14.07
    assert battery_month_drop([90.0] * 20) is None
    assert battery_sentence(battery_trend(S71, 61.0, True)) == "Battery charge is falling, about 3.9 points a week."
    assert battery_sentence(battery_trend(DOOR_MASTER_SHOWER, 76.0, True)) == ""
    # Below the threshold and level: said, with no pace.
    assert battery_sentence({"reading": "", "level": True, "now": 8.0}, None, 10, True) == (
        "Battery charge is below the 10% threshold but stable.")
    # A low battery back over the line crossed it.
    assert battery_sentence({"reading": "falling", "pace": 1.2, "now": 12.0}, None, 10, True) == (
        "Battery charge crossed the 10% threshold and is falling, about 1.2 points a week.")


# ------------------------------------------------ through the coordinator

from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.device_sentinel.const import (  # noqa: E402
    CONF_BATTERY_DAYS,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_VALUE,
)
from custom_components.device_sentinel.diagnostics import (  # noqa: E402
    async_get_config_entry_diagnostics,
)

from .helpers import registry_settled, register_device, setup_coordinator, thresholds  # noqa: E402

# Door 2nd Bedroom's history 15 points higher: falling and speeding up,
# ending at 21.5 percent over a threshold of 15, inside a month of it.
SPEEDING = [round(level + 15.0, 1) for level in DOOR_2ND_BEDROOM]


def _seed(coord, device_id, series, level=None):
    record = coord.data["devices"][device_id]
    record[DEV_BATTERY_DAILY] = list(series)
    record[DEV_BATTERY_VALUE] = series[-1] if level is None else level
    return record


async def test_every_surface_reads_the_same_trend(hass: HomeAssistant):
    coord = await setup_coordinator(hass, {**thresholds(15), CONF_BATTERY_DAYS: 30})
    fast, _ = register_device(hass, "bw1", "Garage Door")
    even, _ = register_device(hass, "bw2", "Radar Presence")
    wobble, _ = register_device(hass, "bw3", "Door Master Shower")
    await registry_settled(hass)
    _seed(coord, fast.id, SPEEDING, 21.5)
    _seed(coord, even.id, S91)
    _seed(coord, wobble.id, DOOR_MASTER_SHOWER)

    # Radar Presence, at 90 percent, is above three times the threshold of 15
    # and not judged; Garage Door, at 21.5, is (rule BAT-10).
    rows = {row["name"]: row for row in coord._battery_rows()["falling"]}
    assert set(rows) == {"Garage Door"}
    assert rows["Garage Door"]["reading"] == "accelerating"
    above = coord._page_battery(coord.data["devices"][even.id])
    assert above["reading"] == "" and above["left"] is None and above["ceiling"] == 45.0, "three times 15"
    hass.config_entries.async_update_entry(
        coord.entry, options={**coord.entry.options, **thresholds(45)}
    )
    rows = {row["name"]: row for row in coord._battery_rows()["falling"]}
    assert set(rows) == {"Garage Door", "Radar Presence"}
    assert rows["Radar Presence"]["reading"] == "falling"
    hass.config_entries.async_update_entry(
        coord.entry, options={**coord.entry.options, **thresholds(15)}
    )

    # The device page: the words and the sentence; no straight line is
    # drawn any more (rule BAT-17); a level cell says nothing.
    page = coord._page_battery(coord.data["devices"][fast.id])
    assert page["reading"] == "accelerating" and "fit" not in page
    assert page["words"] == "Falling, speeding up"
    assert page["sentence"].startswith("Battery charge is falling, about 2.1 points a week and speeding up.")
    assert page["sentence"].endswith(" Expected to reach 15% in about 1 to 3 weeks.")
    steady = coord._page_battery(coord.data["devices"][wobble.id])
    assert steady["sentence"] == "" and len(steady["weeks"]) == 5

    # Battery Trends: the falling rows carry the weeks, the pace and the
    # words; a cell not judged carries the four weeks' drop in points.
    trends = coord.battery_trends()
    falling = {row["name"]: row for row in trends["falling"]}
    assert len(falling["Garage Door"]["weeks"]) == 5
    assert round(falling["Garage Door"]["pace"], 1) == 2.1
    assert falling["Garage Door"]["words"] == "Falling, speeding up"
    problem = next(row for row in trends["problems"] if row["name"] == "Garage Door")
    assert problem["state"] == "accelerating"
    steady_row = next(row for row in trends["steady"] if row["name"] == "Door Master Shower")
    assert steady_row["month_drop"] < 0, "its weekly averages rose"

    # The Battery: falling sensor names the cell speeding up inside the
    # horizon, and the Problem List carries it (rule BAT-14).
    assert [row["name"] for row in coord.battery_falling_list] == ["Garage Door"]
    coord._sync_problem_list()
    item = next(item for item in coord.todo_items if item["device_id"] == fast.id)
    assert item["summary"] == "Garage Door: Battery falling"
    assert item["description"].startswith("Battery 21.5%, falling and speeding up. Reaches 15% in about 1 to 3 weeks."), item["description"]


async def test_a_low_items_description_says_its_reading(hass: HomeAssistant):
    """A battery below its threshold: its Problem List item says the
    reading words after its level, and that its readings swing widely
    (rule BAT-14)."""
    from .test_falling_surfaces import _battery_device

    device, entity_id = _battery_device(hass, "Door 2nd Bedroom", DOOR_2ND_BEDROOM_NOW)
    coord = await setup_coordinator(hass, {**thresholds(10), CONF_BATTERY_DAYS: 30})
    coord._grace_until = 0.0
    _seed(coord, device.id, DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW)
    hass.states.async_set(entity_id, "6.5", {"device_class": "battery", "unit_of_measurement": "%"})
    await hass.async_block_till_done()
    coord._sync_problem_list()
    item = next(i for i in coord.data["todo_items"] if i["device_id"] == device.id)
    assert item["description"].startswith("Battery 6.5%, falling and speeding up. It crossed the threshold on "), item["description"]
    assert " Its readings swing widely. Replace or recharge " in item["description"], item["description"]


async def test_the_diagnostics_carry_each_cells_weeks(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    fast, _ = register_device(hass, "bw4", "Garage Door")
    await registry_settled(hass)
    _seed(coord, fast.id, SPEEDING, 21.5)
    diagnostics = await async_get_config_entry_diagnostics(hass, coord.entry)
    trend = diagnostics["devices"][fast.id]["battery_trend"]
    assert trend["reading"] == "accelerating" and round(trend["pace_per_week"], 1) == 2.1
    assert [round(week, 1) for week in trend["weeks"]] == [25.0, 27.9, 26.4, 26.0, 22.4]


async def test_the_diagnostics_download_carries_a_week_with_no_average(hass: HomeAssistant):
    # A week the device was never heard has no average, so rounding it
    # must not fail the whole download (rule STOR-21).
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.device_sentinel.daily_dates import FAMILY_BATTERY, set_dates

    coord = await setup_coordinator(hass)
    cell, _ = register_device(hass, "bw5", "Back Door")
    await registry_settled(hass)
    yesterday = dt_util.as_local(dt_util.utcnow() - timedelta(days=1)).date()
    record = _seed(coord, cell.id, [90, 89, 88, 87, 86, 85, 84, 75, 74, 73, 72, 71, 70, 69])
    # A week measured, two weeks not heard, then the week to yesterday.
    set_dates(
        record,
        FAMILY_BATTERY,
        [yesterday - timedelta(days=27 - i) for i in range(7)]
        + [yesterday - timedelta(days=6 - i) for i in range(7)],
    )
    diagnostics = await async_get_config_entry_diagnostics(hass, coord.entry)
    weeks = diagnostics["devices"][cell.id]["battery_trend"]["weeks"]
    assert None in weeks, "the unheard week was not carried as empty"
    assert weeks == [87.0, None, None, 72.0]
