# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_upstream_device_ids.py, Version: 0.31.11 (2026-12-15)

"""The devices an outage covers, on both its bus events (rule NOTE-12).

A device behind a downed broker, bridge, integration or Wi-Fi network
gets no event of its own (rule UP-05), so a listener learns which
devices the outage covers only from `device_ids`: the devices its count
counts, the same list on the down and on the restored.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    BRIDGE_SEEN_STATE,
    BROKER_RUNNING,
    DATA_BROKER_SEEN,
    INTEGRATION_DOWN_DWELL_SECONDS,
)

from tests.helpers import record_events, register_device, setup_coordinator
from tests.test_broker import _stub
from tests.test_entry_outages import _entry, _past_grace
from tests.test_wifi_outage import _declared, _heard, _house, _rise


async def test_a_broker_outage_names_the_devices_that_ride_it(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    rider, _ = register_device(hass, "rider", "Rider")
    other, _ = register_device(hass, "other", "Other")
    coord._watched[rider.id] = "mqtt"
    coord._watched[other.id] = "zwave_js"
    coord._grace_until = 0.0
    now = dt_util.utcnow().timestamp()
    coord.data[DATA_BROKER_SEEN] = {BRIDGE_SEEN_STATE: BROKER_RUNNING, "started": 1.0}
    downs = record_events(hass, "device_sentinel_upstream_down")
    ups = record_events(hass, "device_sentinel_upstream_restored")
    coord._broker_reader = _stub(BROKER_RUNNING, now - 540, regressed=True, stopped_at=now - 600)
    coord._sample_broker(now)
    await hass.async_block_till_done()
    assert downs[0]["device_ids"] == ups[0]["device_ids"] == [rider.id]
    assert downs[0]["devices"] == len(downs[0]["device_ids"])


async def test_an_integration_outage_names_its_entry_devices(hass: HomeAssistant, freezer):
    source, devices = _entry(hass, "h", "Hub", devices=3)
    other, _ = _entry(hass, "x", "Elsewhere")
    source.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    coord = await setup_coordinator(hass)
    downs = record_events(hass, "device_sentinel_upstream_down")
    ups = record_events(hass, "device_sentinel_upstream_restored")
    await _past_grace(coord, freezer)
    await hass.async_block_till_done()
    (down,) = downs
    assert down["kind"] == "integration"
    assert down["device_ids"] == sorted(d.id for d in devices)
    assert down["devices"] == 3
    source.mock_state(hass, ConfigEntryState.LOADED)
    freezer.tick(INTEGRATION_DOWN_DWELL_SECONDS + 5)
    coord._sample_integrations(dt_util.utcnow().timestamp())
    await hass.async_block_till_done()
    (up,) = ups
    assert up["device_ids"] == down["device_ids"]


async def test_a_wifi_outage_names_its_tied_devices_and_keeps_the_list(
    hass: HomeAssistant, freezer
):
    """A device tied while the network is down is not added to the
    restored: the pair names the same devices, as it gives one count."""
    coord, trackers, devices, _untied = await _house(hass, 4)
    heard = _heard(hass)
    await _declared(hass, coord, trackers, freezer, count=3)
    named = sorted(d.id for d in devices)
    downs = [data for label, data in heard if label == "down"]
    assert downs[0]["device_ids"] == named == sorted(coord._wifi_ties)
    for tracker in trackers[:3]:
        await _rise(hass, tracker)
    coord._sample_wifi(dt_util.utcnow().timestamp())
    await hass.async_block_till_done()
    ups = [data for label, data in heard if label == "restored"]
    assert ups[0]["device_ids"] == named


async def test_an_outage_closed_after_a_restart_names_its_devices_as_found(
    hass: HomeAssistant, freezer
):
    """Owed after a restart, the restored names the devices the outage
    covers as this run sees them."""
    source, devices = _entry(hass, "h", "Hub", devices=2)
    source.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    coord = await setup_coordinator(hass)
    ups = record_events(hass, "device_sentinel_upstream_restored")
    await _past_grace(coord, freezer)
    key = next(iter(coord._upstream_ids))
    # As a restart leaves it: told, owed, the list not carried over.
    coord._upstream_ids.clear()
    coord._upstream_owed.add(key)
    source.mock_state(hass, ConfigEntryState.LOADED)
    freezer.tick(INTEGRATION_DOWN_DWELL_SECONDS + 5)
    coord._sample_integrations(dt_util.utcnow().timestamp())
    await hass.async_block_till_done()
    (up,) = ups
    assert up["device_ids"] == sorted(d.id for d in devices)
