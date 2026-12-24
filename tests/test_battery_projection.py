# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_battery_projection.py, Version: 0.32.9 (2026-12-24)

"""When a falling battery reaches its target, as a range read from the
orange line (rule BAT-13), and the sentence that says it (rule BAT-12).

The pace is the faster of the line's 14-day and 28-day falls. To the
threshold, the far end is the line reaching it at that pace, and the near
end the line's low side. To empty, both ends are read from the dips, an
ordinary one and a deep one, since a device stops when a dip reaches the
end. The near end is never more than half the far end, and the range
starts where the line ends. Every days-left figure reads it in words.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.device_sentinel.battery_projection import (
    battery_projection,
    battery_reading,
    last_stretch,
    orange_at,
    time_left_range,
)
from custom_components.device_sentinel.report_battery import battery_sentence, battery_trend
from custom_components.device_sentinel.const import (
    CONF_BATTERY_DAYS,
    DATA_DEVICES,
    DEV_BATTERY_DAILY,
    DEV_BATTERY_VALUE,
)

from tests.battery_histories import DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW
from tests.helpers import register_device, setup_coordinator, thresholds

# A real door sensor's last 63 kept days: flat near 25 for weeks, then
# bending down. The straight pace read about 91 days left.
DOOR = [
    24.5, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 24.5, 24.0, 24.5, 24.5, 24.0, 24.5,
    24.5, 24.5, 24.0, 24.0, 24.0, 24.5, 24.0, 23.5, 23.0, 23.0, 23.0, 22.5, 23.0, 23.5, 23.0,
    23.0, 23.0, 22.0, 23.0, 22.0, 23.5, 22.5, 23.5, 23.0, 22.0, 22.5, 23.0, 21.0, 21.5, 22.5,
    21.5, 21.0, 21.0, 20.5, 20.5, 20.0, 19.5, 19.0, 19.0, 17.0, 19.5, 19.0, 17.0, 17.5, 15.0,
    15.0, 18.0, 18.0, 17.5, 16.5,
]




# A straight fall of 0.2 points a day from 30, for 60 days.
STRAIGHT = [30.0 - 0.2 * i for i in range(60)]


def test_door_2nd_bedroom_reads_under_a_week_to_two():
    """The battery read "about 1 to 3 weeks" three days before its device
    stopped, with its usual level at 7%: its readings dipped to 0% on busy
    days, and one of those dips was the end. Read from its dips it says
    "under a week to about 2 weeks" (rule BAT-13)."""
    found = battery_projection(DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW, 0.0)
    assert found is not None
    assert time_left_range(found["near"], found["far"]) == "under a week to about 2 weeks"
    assert 1.0 <= found["near"] <= 3.0 and 10.0 <= found["far"] <= 13.0
    assert found["pace"] == 2.1 and found["bounce"] == 2.9


def test_the_range_starts_at_the_end_of_the_orange_line():
    """Not at today's reading, and not at a straight line's value today:
    the end of the smoothed line on the newest day heard, one day before
    today (rules BAT-13, BAT-17)."""
    found = battery_projection(DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW, 0.0)
    points = last_stretch([(float(i), v) for i, v in enumerate(DOOR_2ND_BEDROOM)])
    assert found["start"] == round(orange_at(points, points[-1][0]), 2) == 6.72
    assert found["from_ago"] == 1.0
    # The near end's path reaches empty on the near day counted from the
    # line's end, so the chart draws what was worked out.
    assert round(found["start"] / -found["near_path"][0] - found["from_ago"], 1) == found["near"]


def test_the_faster_pace_is_used():
    """A fall that slowed over the last two weeks is still read at its
    28-day pace, so the time left errs early (rule BAT-11)."""
    slowing = [40.0 - 0.4 * i for i in range(46)]
    slowing += [slowing[-1] - 0.1 * (i + 1) for i in range(14)]
    read = battery_reading(slowing)
    assert read["short"] < read["long"]
    assert read["faster"] == read["long"] and not read["speeding"]


def test_a_wider_bounce_brings_the_near_end_in():
    """The same fall with readings swinging wider each day: the near end
    comes in, a wild battery gets an early near end (rule BAT-13)."""
    calm = battery_projection(STRAIGHT, STRAIGHT[-1], 10.0)
    wild = [v + ((-1) ** i) * (0.2 + 0.05 * i) for i, v in enumerate(STRAIGHT)]
    rough = battery_projection(wild, wild[-1], 10.0)
    assert calm["far"] == 40.0 and calm["near"] == 20.0
    assert rough["near"] < rough["far"] / 2


def test_the_near_end_is_never_more_than_half_the_far_end():
    """A battery falling evenly has almost no bounce, so its low side is
    the line itself: the range would be one day wide, and the batteries
    that got there sooner would all be missed (rule BAT-13)."""
    for target in (10.0, 5.0, 0.0):
        found = battery_projection(STRAIGHT, STRAIGHT[-1], target)
        assert 0 < found["near"] <= found["far"] / 2 + 0.1


# Door 2nd Bedroom's last three days heard, after the history above. Its
# device stopped reporting on the third.
LAST_DAYS = [6.0, 8.5, 8.0]


def test_the_forecasts_before_the_end_hold_the_end():
    """The forecast written two days before the device stopped said 6 to
    18 days, and the one the day before said 9 to 23. Read from the dips,
    both ranges hold the day it stopped (rules BAT-13, BAT-15)."""
    for heard, left in ((1, 2), (2, 1)):
        series = DOOR_2ND_BEDROOM + LAST_DAYS[:heard]
        found = battery_projection(series, series[-1], 0.0)
        assert found["near"] - 0.5 <= left <= found["far"], (found["near"], found["far"], left)
        assert found["far"] < 13


def test_only_a_forecast_to_empty_is_read_from_the_dips():
    """To the threshold the far end is the line itself: half the batteries
    replayed lasted past it, so it is not brought in (rule BAT-13)."""
    wild = [v + ((-1) ** i) * 2.0 for i, v in enumerate(STRAIGHT)]
    read = battery_reading(wild)
    to_low = battery_projection(wild, wild[-1], 10.0)
    assert round((read["level"] - 10.0) / read["faster"] - to_low["from_ago"], 1) == to_low["far"] + 0.0
    to_empty = battery_projection(wild, wild[-1], 0.0)
    assert to_empty["far"] < read["level"] / read["faster"] - 1


def test_the_chart_draws_each_end_where_it_was_worked_out():
    """Each line on the Future chart reaches empty on its own day."""
    for series, target in ((DOOR_2ND_BEDROOM, 0.0), (STRAIGHT, 10.0), (STRAIGHT, 0.0)):
        found = battery_projection(series, series[-1], target)
        for end, path in (("near", "near_path"), ("far", "far_path")):
            day = (found["start"] - target) / -found[path][0] - found["from_ago"]
            assert abs(day - found[end]) < 0.2, (end, day, found[end])


def test_a_level_or_rising_battery_has_no_range():
    assert battery_projection([20.0] * 60, 20.0, 10.0) is None
    assert battery_projection([10.0 + 0.1 * i for i in range(60)], 15.9, 10.0) is None


def test_too_few_days_heard_gives_no_range():
    assert battery_projection(STRAIGHT[-27:], STRAIGHT[-1], 10.0) is None


def test_a_gap_of_more_than_four_days_starts_the_line_again():
    """The orange line breaks across more than four days unheard; under
    14 days after the gap there is no 14-day pace yet (rule BAT-17)."""
    gap = STRAIGHT[:40] + [None] * 6 + STRAIGHT[46:]
    assert battery_reading(gap) is None
    longer = STRAIGHT[:30] + [None] * 6 + STRAIGHT[36:]
    assert battery_reading(longer) is not None


def test_the_sentence_as_james_wrote_it():
    """Every part found, said together: below the threshold, falling,
    speeding up, the swing wide and widening, and the time left
    (rule BAT-12)."""
    trend = battery_trend(DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW, True, 30.0)
    found = battery_projection(DOOR_2ND_BEDROOM, DOOR_2ND_BEDROOM_NOW, 0.0)
    assert battery_sentence(trend, found, 10, True) == (
        "Battery charge is below the 10% threshold and falling, about 2.1 points a week and speeding up. "
        "Its readings swing about 3 points from average, up from about 1 point eight weeks ago. "
        "A battery near its end does this: it holds its charge at rest but sags each time the device is active. "
        "Expected empty in under a week to about 2 weeks."
    )


def test_a_steady_battery_says_its_pace_and_where_it_reaches():
    trend = battery_trend(STRAIGHT, STRAIGHT[-1], True, 30.0)
    found = battery_projection(STRAIGHT, STRAIGHT[-1], 10.0)
    assert battery_sentence(trend, found, 10, False) == (
        "Battery charge is falling, about 1.4 points a week. Expected to reach 10% in about 3 to 6 weeks."
    )
    assert battery_sentence(trend) == "Battery charge is falling, about 1.4 points a week."


def test_the_words_take_a_range():
    assert time_left_range(3, 5) == "under a week"
    assert time_left_range(26.9, 35.2) == "about 4 to 5 weeks"
    assert time_left_range(91, 113) == "about 3 to 4 months"
    assert time_left_range(300, 500) == "about 10 months to over a year"
    assert time_left_range(400, None) == "over a year"


# Door 2nd Bedroom's history 15 points higher: falling and speeding up,
# its line ending near 21.7% over a threshold of 15.
SPEEDING = [level + 15.0 for level in DOOR_2ND_BEDROOM]


async def test_the_near_end_decides_the_falling_forecast(hass: HomeAssistant):
    """A battery falling and speeding up at 21.5 percent with the threshold
    at 15 and Days Till Low Warning at 30: its time left runs to the
    threshold and the near end puts it on the Problem List (rules BAT-13,
    BAT-14)."""
    device, (entity_id,) = register_device(hass, "door", name="Door 2nd Bedroom")
    coord = await setup_coordinator(hass, {**thresholds(15), CONF_BATTERY_DAYS: 30})
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_BATTERY_DAILY] = list(SPEEDING)
    record[DEV_BATTERY_VALUE] = 21.5
    falling = coord.battery_falling_list
    row = next(r for r in falling if r["device_id"] == device.id)
    assert row["left"] == "about 1 to 3 weeks"
    assert row["until"] == "reaches 15% in about 1 to 3 weeks"
    assert row["words"] == "falling and speeding up, reaches 15% in about 1 to 3 weeks"
    page = coord._page_battery(record)
    assert page["left"] == "about 1 to 3 weeks" and page["left_soon"] is True
    assert page["projection"]["target"] == 15.0 and page["days_setting"] == 30.0
    assert page["words"] == "Falling, speeding up"


async def test_a_battery_falling_evenly_is_watched_not_warned(hass: HomeAssistant):
    """The door sensor's November history falls 1.6 points a week over
    two weeks and 1.5 over four: falling, not speeding up, so it is a
    battery to watch with no Problem List item (rule BAT-14)."""
    device, _ = register_device(hass, "door", name="Door 2nd Bedroom")
    coord = await setup_coordinator(hass, {**thresholds(15), CONF_BATTERY_DAYS: 30})
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_BATTERY_DAILY] = list(DOOR)
    record[DEV_BATTERY_VALUE] = 16.5
    assert not [r for r in coord.battery_falling_list if r["device_id"] == device.id]
    assert [r["device_id"] for r in coord.battery_watch_rows()] == [device.id]
    assert coord._page_battery(record)["words"] == "Falling"


def test_both_ends_of_a_range_are_said_in_one_unit():
    """Weeks under 13 weeks, months from there on; the far end decides
    (rule BAT-13)."""
    assert time_left_range(56, 122) == "about 2 to 4 months"
    assert time_left_range(84, 180) == "about 3 to 6 months"
    assert time_left_range(56, 75) == "about 8 to 11 weeks"
    assert time_left_range(84, 90) == "about 12 to 13 weeks"
    assert time_left_range(60, 120) == "about 2 to 4 months"
    assert time_left_range(50, 100) == "about 2 to 3 months"
    assert time_left_range(91, 113) == "about 3 to 4 months"
    assert time_left_range(300, 500) == "about 10 months to over a year"
    assert time_left_range(350, 400) == "about a year or more"
    assert time_left_range(365, 400) == "about a year or more"


def test_a_battery_that_could_be_empty_soon_never_reads_as_months_away():
    """A near end under six weeks keeps both ends in weeks."""
    assert time_left_range(21, 122) == "about 3 to 17 weeks"
    assert time_left_range(41, 200) == "about 6 to 29 weeks"
    assert time_left_range(42, 200) == "about 1 to 7 months"
    assert time_left_range(3, 75) == "under a week to about 11 weeks"
    assert time_left_range(3, 120) == "under a week to about 17 weeks"
    assert time_left_range(13, 72) == "about 2 to 10 weeks"
    assert time_left_range(30, 500) == "about 4 weeks to over a year"
    assert time_left_range(0, None) == "under a week to over a year"


def test_no_range_mixes_units_or_runs_backwards():
    for near in range(0, 420, 3):
        for far in range(near, 460, 7):
            words = time_left_range(near, far)
            assert not ("week" in words and "month" in words), words
            numbers = [int(part) for part in words.split() if part.isdigit()]
            assert numbers == sorted(numbers) and len(set(numbers)) == len(numbers), words


def test_the_range_edges_found_by_review():
    assert time_left_range(60, 72) == "about 9 to 10 weeks"
    assert time_left_range(3, 9) == "about 1 week"
    assert time_left_range(69, 72) == "about 10 weeks"
    assert time_left_range(66, 75) == "about 9 to 11 weeks"


async def test_a_forecast_alone_is_not_counted_among_listed_faults(hass: HomeAssistant):
    """The maintainer report counts the devices it lists; a falling
    forecast has no line there. The Problem List's own set keeps it
    (rule BAT-14)."""
    device, _ = register_device(hass, "door", name="Door 2nd Bedroom")
    coord = await setup_coordinator(hass, {**thresholds(15), CONF_BATTERY_DAYS: 30})
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_BATTERY_DAILY] = list(SPEEDING)
    record[DEV_BATTERY_VALUE] = 21.5
    assert device.id in coord._problem_device_ids()
    assert "## Devices With a Fault (0)" in "\n".join(coord._reporting_lines())


def test_a_reading_of_nought_keeps_its_range():
    """Door 2nd Bedroom read 0% the afternoon after its line ended near
    6.7%: a sag, so the range and the sentence stay (rule BAT-15)."""
    series = DOOR_2ND_BEDROOM + [0.0]
    found = battery_projection(series, 0.0, 0.0)
    assert found is not None and found["start"] > 0
    trend = battery_trend(series, 0.0, True, 30.0)
    assert trend["reading"] == "accelerating"
    assert battery_sentence(trend, found, 10, True).startswith(
        "Battery charge is below the 10% threshold and falling, about")


def test_the_line_never_starts_under_nought():
    """Reading 0 for days, the smoothed line's end runs under 0: the fall
    starts at 0, said as under a week (rule BAT-13)."""
    series = DOOR_2ND_BEDROOM + [6.0, 0.0, 5.0, 4.0, 0.0, 3.5, 0.0, 2.0, 0.0, 0.0, 0.0]
    found = battery_projection(series, 0.0, 0.0)
    assert found["start"] == 0.0 and found["near"] == found["far"] == 0.0
    assert time_left_range(found["near"], found["far"]) == "under a week"
