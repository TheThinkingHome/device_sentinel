# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: test_low_battery_clear.py, Version: 0.30.16 (2026-12-01)

"""A low battery stays low until it is replaced or recharged, and says
when it crossed (rule BAT-03). A tired cell at rest climbs back a few
points and falls again: at a threshold of 15 it still reads low at 18
and at 40, and clears only past 40, the rise a new cell gives, or when a
replacement is dated on its device page. The brief and the push read
"battery crossed the threshold on Oct 24. Its current level is 17%."
"""

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DEV_BATTERY_LOW,
    DEV_BATTERY_SINCE,
    DEV_BATTERY_VALUE,
)

from .helpers import setup_coordinator, thresholds
from .test_battery import _battery_device


async def _low(hass, uid):
    source = MockConfigEntry(domain="test")
    source.add_to_hass(hass)
    device, eids = _battery_device(hass, source, uid)
    coord = await setup_coordinator(hass, {**thresholds(15)})
    coord._grace_until = 0.0
    hass.states.async_set(eids["pct"], "15")
    await hass.async_block_till_done()
    record = coord.data[DATA_DEVICES][device.id]
    assert record[DEV_BATTERY_LOW] is True
    return coord, device, eids, record


async def test_a_tired_cell_climbing_back_still_reads_low(hass: HomeAssistant):
    coord, _device, eids, record = await _low(hass, 3)
    for level in ("17", "18", "19", "25", "40"):
        hass.states.async_set(eids["pct"], level)
        await hass.async_block_till_done()
        assert record[DEV_BATTERY_LOW] is True, level


async def test_a_bounce_like_door_2nd_bedroom_stays_low(hass: HomeAssistant):
    """Low at 10, down to 7.5, back up to 13.5: the same tired cell."""
    coord, _device, eids, record = await _low(hass, 8)
    for level in ("10", "9.5", "9", "7.5", "8", "9.5", "12.5", "13", "13.5"):
        hass.states.async_set(eids["pct"], level)
        await hass.async_block_till_done()
        assert record[DEV_BATTERY_LOW] is True, level


async def test_a_new_or_recharged_cell_clears_it(hass: HomeAssistant):
    coord, _device, eids, record = await _low(hass, 4)
    hass.states.async_set(eids["pct"], "41")
    await hass.async_block_till_done()
    assert record[DEV_BATTERY_LOW] is False


async def test_a_replacement_dated_on_its_page_clears_it(hass: HomeAssistant):
    from homeassistant.util import dt as dt_util

    coord, device, eids, record = await _low(hass, 9)
    hass.states.async_set(eids["pct"], "30")
    await hass.async_block_till_done()
    assert record[DEV_BATTERY_LOW] is True
    coord.battery_answer(device.id, "date", dt_util.now().date().isoformat())
    await hass.async_block_till_done()
    assert record[DEV_BATTERY_LOW] is False
    assert record[DEV_BATTERY_SINCE] is None


async def test_a_replacement_dated_before_it_went_low_leaves_it_low(hass: HomeAssistant):
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    coord, device, eids, record = await _low(hass, 10)
    coord.battery_answer(device.id, "date", (dt_util.now().date() - timedelta(days=30)).isoformat())
    await hass.async_block_till_done()
    assert record[DEV_BATTERY_LOW] is True


async def test_the_words_say_when_it_crossed_and_where_it_stands(hass: HomeAssistant):
    coord, device, _eids, record = await _low(hass, 5)
    record[DEV_BATTERY_SINCE] = "2026-10-24T15:00:00+00:00"
    record[DEV_BATTERY_VALUE] = 17.0
    said = coord._battery_phrase(device.id, False)
    assert said == "battery crossed the threshold on Oct 24. Its current level is 17%"
    assert "fell" not in said


async def test_back_above_the_line_no_number_is_given(hass: HomeAssistant):
    coord, device, _eids, record = await _low(hass, 6)
    record[DEV_BATTERY_VALUE] = 60.0
    assert coord._battery_phrase(device.id, False) == "battery read low, since replaced or recharged"
    record[DEV_BATTERY_VALUE] = 40.0
    assert coord._battery_phrase(device.id, False).startswith("battery crossed the threshold")


async def test_a_row_of_history_is_told_by_its_own_time(hass: HomeAssistant):
    """The brief's sentence puts the row's time before the current level,
    and a table row keeps its own crossing day, not the device's latest.
    """
    from custom_components.device_sentinel.const import DATA_INCIDENTS, INC_KIND, TODO_KIND_LOW_BATTERY

    coord, _device, _eids, record = await _low(hass, 7)
    row = [r for r in coord.data[DATA_INCIDENTS] if r.get(INC_KIND) == TODO_KIND_LOW_BATTERY][-1]
    record[DEV_BATTERY_SINCE] = "2026-10-24T15:00:00+00:00"
    record[DEV_BATTERY_VALUE] = 17.0
    sentence = coord._compose_event(row)
    assert "battery crossed the threshold at " in sentence
    assert sentence.endswith("Its current level is 17%.") or sentence.endswith("Its current level is 17%"), sentence
    # The table's cell names the row's own day, not the latest crossing.
    assert "Oct 24" not in coord._brief_phrase(row)
