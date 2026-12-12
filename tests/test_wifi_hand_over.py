# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_hand_over.py, Version: 0.31.5 (2026-12-11)

"""The router's trackers take over from a scan that stopped counting
(rule UP-12).

For five minutes after the scan stops counting it keeps what it had,
and the trackers stand down. A router that dies inside those minutes
sent its trackers away while they stood down, so their burst was over
when they took over and the outage went unseen. Now the trackers that
left since the scan stopped counting are looked at once, at the
hand-over, and a burst among them starts the hold as one heard live
does.
"""

from __future__ import annotations

from datetime import timedelta

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.device_sentinel.const import CONF_WIFI_CONFIRM_SECONDS, CONF_WIFI_NETWORKS

from .helpers import setup_coordinator
from .test_wifi_outage import _fall, _rise, _tracker, _wifi_device
from .test_wifi_scan import IOT, FakeSupervisor, supervisor_fixture  # noqa: F401


async def _house(hass, count=4):
    source = MockConfigEntry(domain="wifi_hub", title="wifi hub")
    source.add_to_hass(hass)
    trackers = []
    for index in range(count):
        mac = f"AA-BB-CC-00-00-{index:02X}"
        trackers.append(_tracker(hass, f"t{index}", mac))
        _wifi_device(hass, source, f"d{index}", f"WiFi Device {index}", mac.lower().replace("-", ":"))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT], CONF_WIFI_CONFIRM_SECONDS: 60})
    coord._grace_until = 0.0
    coord._rebuild_registry_view()
    return coord, trackers


async def _minutes(hass, freezer, count):
    for _ in range(count):
        freezer.tick(timedelta(seconds=60))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


async def test_a_router_down_while_the_scan_still_holds_is_seen(hass, supervisor, freezer):
    coord, trackers = await _house(hass)
    await _minutes(hass, freezer, 3)
    assert coord.wifi_scan_configured
    supervisor.fail = True
    await _minutes(hass, freezer, 1)
    fell = dt_util.utcnow().timestamp()
    for tracker in trackers:
        await _fall(hass, tracker)
    await _minutes(hass, freezer, 10)
    assert not coord.wifi_scan_configured
    assert coord._wifi_down_at is not None, "the outage went unseen"
    assert abs(coord._wifi_down_at - fell) < 2.0, "dated from the first tracker to fall"
    for tracker in trackers:
        await _rise(hass, tracker)
    await _minutes(hass, freezer, 6)
    assert coord._wifi_down_at is None


async def test_one_tracker_leaving_while_the_scan_holds_is_nothing(hass, supervisor, freezer):
    coord, trackers = await _house(hass)
    await _minutes(hass, freezer, 3)
    supervisor.fail = True
    await _minutes(hass, freezer, 1)
    await _fall(hass, trackers[0])
    await _minutes(hass, freezer, 10)
    assert coord._wifi_down_at is None
    assert coord._wifi_hold_since is None


async def test_trackers_away_before_the_scan_stopped_counting_are_not_a_burst(hass, supervisor, freezer):
    """Devices switched off earlier are not casualties of anything new."""
    coord, trackers = await _house(hass)
    await _minutes(hass, freezer, 3)
    for tracker in trackers[:3]:
        await _fall(hass, tracker)
    await _minutes(hass, freezer, 10)
    supervisor.fail = True
    await _minutes(hass, freezer, 10)
    assert coord._wifi_down_at is None
