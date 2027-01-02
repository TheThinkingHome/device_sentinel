# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_burst_hold.py, Version: 0.33.18 (2027-01-01)

"""A burst of tied devices waits for the router (rule UP-15).

The devices' own integrations notice within the first minute and their
verdicts land three and a half minutes in, while the router marks its
first client away at four and a half minutes and the outage is
declared later still. Without a wait, dozens of device rows stand on
the list in between, long enough for most of their notification holds
to mature.

When enough tied devices to declare an outage fail within one burst
window, their rows wait for the router: the outage claims them if it
is declared, and they appear, dated from their own failure, if it is
not. The wait is the router's detection time, the outage's own hold
and one tick.
"""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_INCIDENTS,
    DATA_TODO_ITEMS,
    DEV_EVENT_COUNT,
    DEV_FIRST_OBSERVED,
    DEV_FROZEN_CATEGORY,
    DEV_FROZEN_SINCE,
    DEV_LAST_ACTIVITY,
    FREEZE_CATEGORY_NEVER_REPORTED,
    INC_DEVICE_ID,
    INC_EVENT,
    INCIDENT_RESOLVED,
    TODO_KIND_NEVER_REPORTED,
    TODO_KINDS,
    WIFI_BURST_HOLD_SECONDS,
    WIFI_BURST_WINDOW_SECONDS,
    WIFI_HOLD_SECONDS,
    WIFI_LOOKBACK_SECONDS,
)
from tests.helpers import register_device, setup_coordinator
from tests.test_wifi_outage import _declared, _house
from tests.test_wifi_row import _judge


def _listed(coord):
    return {row["device_id"] for row in coord.reportable_down_rows}


def test_the_wait_covers_the_measured_outage():
    """5 min 35 s from the first failure to the declaration."""
    assert WIFI_BURST_HOLD_SECONDS == (
        WIFI_LOOKBACK_SECONDS + WIFI_HOLD_SECONDS + 60
    )
    assert WIFI_BURST_HOLD_SECONDS > 335


async def test_a_burst_waits_for_the_router(hass: HomeAssistant, freezer):
    coord, _trackers, devices, _untied = await _house(hass, 14)
    now = dt_util.utcnow().timestamp()
    _judge(coord, devices[:4], now)
    assert coord._wifi_burst_needed() == 3
    assert not _listed(coord) & {device.id for device in devices[:4]}
    assert coord.suppressed_down_counts == {}


async def test_the_outage_takes_them_when_it_is_declared(
    hass: HomeAssistant, freezer
):
    coord, trackers, devices, _untied = await _house(hass, 14)
    lost = dt_util.utcnow().timestamp()
    freezer.tick(timedelta(seconds=200))
    await _declared(hass, coord, trackers[:4], freezer, count=4)
    _judge(coord, devices[:4], lost)
    coord._wifi_backdate()
    assert not _listed(coord) & {device.id for device in devices[:4]}
    assert coord.wifi_down_at == lost


async def test_they_appear_if_no_outage_comes(hass: HomeAssistant, freezer):
    coord, _trackers, devices, _untied = await _house(hass, 14)
    failed = dt_util.utcnow().timestamp()
    _judge(coord, devices[:4], failed)
    freezer.tick(timedelta(seconds=WIFI_BURST_HOLD_SECONDS + 1))
    assert {device.id for device in devices[:4]} <= _listed(coord)
    # Dated from the failure, not from the end of the wait.
    record = coord.data[DATA_DEVICES][devices[0].id]
    assert record[DEV_FROZEN_SINCE] == failed


async def test_too_few_to_be_an_outage_appear_at_once(
    hass: HomeAssistant, freezer
):
    coord, _trackers, devices, _untied = await _house(hass, 14)
    _judge(coord, devices[:2], dt_util.utcnow().timestamp())
    assert {device.id for device in devices[:2]} <= _listed(coord)


async def test_failures_spread_out_are_not_a_burst(
    hass: HomeAssistant, freezer
):
    coord, _trackers, devices, _untied = await _house(hass, 14)
    start = dt_util.utcnow().timestamp()
    for index, device in enumerate(devices[:4]):
        _judge(coord, [device], start + index * (WIFI_BURST_WINDOW_SECONDS + 5))
    freezer.tick(timedelta(seconds=3 * (WIFI_BURST_WINDOW_SECONDS + 5)))
    assert {device.id for device in devices[:4]} <= _listed(coord)


async def test_the_first_to_return_does_not_announce_the_others(
    hass: HomeAssistant, freezer
):
    """Three wait for the router and one comes back: the two left are too
    few for an outage, and wait out their own hold all the same."""
    coord, _trackers, devices, _untied = await _house(hass, 14)
    failed = dt_util.utcnow().timestamp()
    _judge(coord, devices[:3], failed)
    assert not _listed(coord) & {device.id for device in devices[:3]}
    freezer.tick(timedelta(seconds=240))
    coord.data[DATA_DEVICES][devices[0].id][DEV_FROZEN_CATEGORY] = None
    coord.data[DATA_DEVICES][devices[0].id][DEV_FROZEN_SINCE] = None
    assert not _listed(coord) & {device.id for device in devices[:3]}
    # One that fails on its own later has no wait to keep.
    _judge(coord, devices[5:6], dt_util.utcnow().timestamp())
    assert devices[5].id in _listed(coord)
    # One of the two back and gone again is a new failure.
    _judge(coord, devices[1:2], dt_util.utcnow().timestamp())
    assert devices[1].id in _listed(coord) and devices[2].id not in _listed(coord)
    freezer.tick(timedelta(seconds=WIFI_BURST_HOLD_SECONDS - 239))
    assert devices[2].id in _listed(coord)


async def test_an_untied_device_is_never_held(hass: HomeAssistant, freezer):
    coord, _trackers, devices, untied = await _house(hass, 14)
    now = dt_util.utcnow().timestamp()
    _judge(coord, devices[:4] + [untied], now)
    assert untied.id in _listed(coord)
    assert not _listed(coord) & {device.id for device in devices[:4]}


async def test_the_sync_writes_no_row_while_they_wait(
    hass: HomeAssistant, freezer
):
    """What a person sees: nothing, until the router has had its say."""
    from custom_components.device_sentinel.const import DATA_TODO_ITEMS

    coord, _trackers, devices, _untied = await _house(hass, 14)
    _judge(coord, devices[:4], dt_util.utcnow().timestamp())
    coord._sync_problem_list()
    rows = {item.get("device_id") for item in coord.data[DATA_TODO_ITEMS]}
    assert not rows & {device.id for device in devices[:4]}


async def test_a_late_tracker_still_waits_after_the_declaration(
    hass: HomeAssistant, freezer
):
    """A device that failed with the first wave, a little before the
    devices whose trackers left first, and whose own tracker left in the
    second wave. Neither the tie nor the window reaches it.
    """
    coord, trackers, devices, _untied = await _house(hass, 14)
    lost = dt_util.utcnow().timestamp()
    freezer.tick(timedelta(seconds=30))
    await _declared(hass, coord, trackers[:4], freezer, count=4)
    _judge(coord, devices[:4], lost)
    _judge(coord, devices[4:5], lost - 20)
    coord._wifi_backdate()
    assert coord.wifi_down_at == lost
    assert coord.upstream_down_since(devices[4].id) is None

    # Well past its own hold, and still waiting while the outage stands.
    freezer.tick(timedelta(seconds=WIFI_BURST_HOLD_SECONDS + 60))
    assert devices[4].id not in _listed(coord)

    # The outage ends without its tracker leaving: its own problem now.
    coord._wifi_restore(dt_util.utcnow().timestamp())
    assert devices[4].id in _listed(coord)


# A device held in a Wi-Fi burst keeps its problem.


async def _never_reported(hass):
    device, _ = register_device(hass, "aqara", name="0x00158d000806884c")
    coord = await setup_coordinator(hass)
    # Past the startup grace, so the problem is raised (rule WATCH-10).
    coord._grace_until = 0.0
    record = coord.data["devices"][device.id]
    record[DEV_EVENT_COUNT] = 0
    record[DEV_LAST_ACTIVITY] = None
    record[DEV_FIRST_OBSERVED] = "2026-09-17T23:55:26+00:00"
    record[DEV_FROZEN_CATEGORY] = FREEZE_CATEGORY_NEVER_REPORTED
    record[DEV_FROZEN_SINCE] = dt_util.utcnow().timestamp() - 2 * 86400
    coord._sync_problem_list()
    items = coord.data[DATA_TODO_ITEMS]
    assert len(items) == 1 and TODO_KIND_NEVER_REPORTED in items[0][TODO_KINDS]
    return coord, device

def _resolved(coord, device_id):
    return [
        row for row in coord.data.get(DATA_INCIDENTS) or []
        if row.get(INC_DEVICE_ID) == device_id and row.get(INC_EVENT) == INCIDENT_RESOLVED
    ]

async def test_a_device_held_in_a_wifi_burst_keeps_its_problem(hass: HomeAssistant, monkeypatch):
    coord, device = await _never_reported(hass)
    monkeypatch.setattr(coord, "wifi_burst_held", lambda: {device.id})
    coord._sync_problem_list()
    assert len(coord.data[DATA_TODO_ITEMS]) == 1
    assert _resolved(coord, device.id) == []
