# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_trusted_devices.py, Version: 0.32.7 (2026-12-22)

"""A Wi-Fi device that reports starts the outage's wait again (rule UP-21).

A scan can go on missing a network that is up, for longer than any count
of scans. A device on that network that reports says it is up. Each
report here is a real state change, read by the coordinator's own
listener, never a time written into the record.
"""

from __future__ import annotations

import json

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel.const import (
    CONF_WIFI_CONFIRM_SECONDS,
    CONF_WIFI_NETWORKS,
    DATA_DEVICES,
    DATA_WIFI_MEDIUM,
    DEV_LAST_ACTIVITY,
    DEV_SIGNAL_SCALE,
    WIFI_BURST_HOLD_SECONDS,
    WIFI_DEVICES_OVERRULED_SECONDS,
    WIFI_KEY,
)
from custom_components.device_sentinel.coordinator import DeviceSentinelCoordinator
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

from .helpers import setup_coordinator
from .test_wifi_row import _judge
from .test_wifi_scan import (  # noqa: F401
    HOUSE,
    IOT,
    NEAR,
    OTHER,
    FakeSupervisor,
    _next_wifi_scan,
    supervisor_fixture,
)

CLASSES = {"shelly": "local_push", "aurora": "cloud_push", "wifi_hub": "local_push", "switchbot": "local_push"}


@pytest.fixture(name="classes", autouse=True)
def classes_fixture(monkeypatch):
    monkeypatch.setattr(DeviceSentinelCoordinator, "iot_class_of", lambda self, domain: CLASSES.get(domain))


class House:
    """Devices of several integrations, each with one sensor."""

    def __init__(self, hass) -> None:
        self.hass = hass
        self.sources: dict = {}
        self.sensors: dict = {}
        self.said = 0

    def add(self, domain, uid, signal="rssi", ssid=None):
        if domain not in self.sources:
            self.sources[domain] = MockConfigEntry(domain=domain, title=domain)
            self.sources[domain].add_to_hass(self.hass)
        source = self.sources[domain]
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=source.entry_id, identifiers={(domain, uid)}, name=uid)
        made = er.async_get(self.hass).async_get_or_create(
            "sensor", domain, uid, device_id=device.id, config_entry=source)
        self.sensors[device.id] = made.entity_id
        if ssid is not None:
            named = er.async_get(self.hass).async_get_or_create(
                "sensor", domain, f"{uid}_ssid", suggested_object_id=f"{uid}_ssid",
                device_id=device.id, config_entry=source)
            self.hass.states.async_set(named.entity_id, ssid)
        self.signals = {**getattr(self, "signals", {}), device.id: signal}
        return device

    async def start(self, networks=(IOT,), confirm=120):
        self.coord = await setup_coordinator(self.hass, {
            CONF_WIFI_NETWORKS: list(networks), CONF_WIFI_CONFIRM_SECONDS: confirm})
        self.coord._grace_until = 0.0
        self.coord._rebuild_registry_view()
        for device_id, scale in self.signals.items():
            if scale is not None:
                self.coord.data[DATA_DEVICES][device_id][DEV_SIGNAL_SCALE] = scale
        await self.coord.async_sweep_wifi()
        return self.coord

    async def speak(self, device):
        self.said += 1
        self.hass.states.async_set(self.sensors[device.id], str(self.said))
        await self.hass.async_block_till_done()
        heard = self.coord.data[DATA_DEVICES][device.id][DEV_LAST_ACTIVITY]
        assert heard == pytest.approx(dt_util.utcnow().timestamp(), abs=1.0)

    async def die(self, device):
        self.hass.states.async_set(self.sensors[device.id], "unavailable")
        await self.hass.async_block_till_done()


# ------------------------------------------------------- the timer


async def test_a_reporting_device_holds_the_outage_off(hass, supervisor, freezer):
    """Twenty minutes of scans that miss the network, with one device on
    it reporting each minute: no outage. Then it goes quiet."""
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    supervisor.points = [OTHER]
    for _ in range(20):
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
        await house.speak(plug)
    last = dt_util.utcnow().timestamp()
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None, "declared one minute after the last report"
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == pytest.approx(last, abs=1.0), "dated from the last report"
    assert coord._wifi_down_at == coord.wifi_scan_down_at


async def test_a_report_before_the_first_miss_changes_nothing(hass, supervisor, freezer):
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    await house.speak(plug)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == first


async def test_becoming_unavailable_is_not_a_report(hass, supervisor, freezer):
    """In a real outage each device's state changes to unavailable, one
    after another, and none of those changes holds the outage off."""
    house = House(hass)
    plugs = [house.add("shelly", f"plug{i}") for i in range(4)]
    coord = await house.start()
    for plug in plugs:
        await house.speak(plug)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    for plug in plugs[:2]:
        await house.die(plug)
    await _next_wifi_scan(coord, freezer)
    for plug in plugs[2:]:
        await house.die(plug)
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == first


async def test_the_scans_are_believed_after_half_an_hour(hass, supervisor, freezer):
    """A device wrongly trusted cannot hide an outage for good."""
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    for _ in range(int(WIFI_DEVICES_OVERRULED_SECONDS // 60) - 1):
        await house.speak(plug)
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
    await house.speak(plug)
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == first


async def test_the_network_heard_again_clears_the_timer(hass, supervisor, freezer):
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    await house.speak(plug)
    await _next_wifi_scan(coord, freezer)
    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    state = coord.wifi_scan_diagnostics["ssid_states"][IOT]
    assert (state["first_missing"], state["last_device_report"], state["consecutive_missing_scans"]) == (None, None, 0)


async def test_a_longer_delay_waits_longer(hass, supervisor, freezer):
    coord = await _start_empty(hass, 300)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    for _ in range(4):
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is not None


async def _start_empty(hass, confirm):
    house = House(hass)
    house.signals = {}
    return await house.start(confirm=confirm)


@pytest.mark.parametrize("saved, read", [(30, 120), (45, 120), (60, 120), (120, 120), (240, 240), (300, 300)])
async def test_a_shorter_delay_from_an_earlier_release_is_two_minutes(hass, supervisor, saved, read):
    coord = await _start_empty(hass, saved)
    assert coord.wifi_confirm_seconds == read
    assert coord.entry.options[CONF_WIFI_CONFIRM_SECONDS] == saved, "the saved value is left as it was"


# -------------------------------------------------- who is trusted


async def test_only_a_device_that_must_use_the_houses_wifi_is_trusted(hass, supervisor):
    house = House(hass)
    plug = house.add("shelly", "plug")
    no_signal = house.add("shelly", "wired_or_silent", signal=None)
    cloud = house.add("aurora", "cloud")
    bluetooth = house.add("switchbot", "bluetooth")
    coord = await house.start()
    assert set(coord.trusted_wifi_devices()) == {plug.id}
    for device in (no_signal, cloud, bluetooth):
        assert device.id not in coord.trusted_wifi_devices()


@pytest.mark.parametrize("medium, trusted", [("wireless", True), ("wired", False), (None, False)])
async def test_the_router_says_whether_a_device_is_wireless(hass, supervisor, medium, trusted):
    house = House(hass)
    device = house.add("wifi_hub", "speaker", signal=None)
    coord = await house.start()
    coord._wifi_ties[device.id] = "device_tracker.speaker"
    if medium:
        coord.data[DATA_WIFI_MEDIUM] = {"device_tracker.speaker": {"wired": 0, "wireless": 0, medium: 9}}
    assert (device.id in coord.trusted_wifi_devices()) is trusted


async def test_a_router_that_says_wired_is_believed_over_the_signal(hass, supervisor):
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    coord._wifi_ties[plug.id] = "device_tracker.plug"
    coord.data[DATA_WIFI_MEDIUM] = {"device_tracker.plug": {"wired": 9, "wireless": 0}}
    assert plug.id not in coord.trusted_wifi_devices()


async def test_a_radio_device_and_a_poller_are_not_trusted(hass, supervisor, monkeypatch):
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    coord._radio_owned = {plug.id}
    assert not coord.trusted_wifi_devices()
    coord._radio_owned = set()
    assert plug.id in coord.trusted_wifi_devices()
    monkeypatch.setattr(coord, "is_known_poller", lambda domain: domain == "shelly")
    assert not coord.trusted_wifi_devices()


@pytest.mark.parametrize("ssid, holds", [(IOT, True), (None, True), (HOUSE, False)])
async def test_a_device_speaks_only_for_its_own_network(hass, supervisor, freezer, ssid, holds):
    """One known to be on another network says nothing of this one; one
    that names none is taken as on it."""
    house = House(hass)
    plug = house.add("shelly", "plug", ssid=ssid)
    coord = await house.start()
    assert coord.trusted_wifi_devices() == {plug.id: ssid}
    supervisor.points = [OTHER]
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
        await house.speak(plug)
    assert (coord.wifi_scan_down_at is None) is holds


@pytest.mark.parametrize("damaged", ["soon", None, True, float("nan"), 9e18, -5])
async def test_a_damaged_report_time_holds_nothing(hass, supervisor, freezer, damaged):
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    coord.data[DATA_DEVICES][plug.id][DEV_LAST_ACTIVITY] = damaged
    assert coord.wifi_last_word(IOT, first, first + 60) is None


# ----------------------------------------- the network it is connected to


@pytest.mark.parametrize("points", [[OTHER], []])
async def test_the_network_the_adapter_is_connected_to_is_up(hass, supervisor, freezer, points):
    supervisor.joined = IOT
    coord = await _start_empty(hass, 120)
    supervisor.points = points
    for _ in range(4):
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
        assert coord.wifi_missing_since is None
    assert coord.wifi_scan_diagnostics["adapter_joined_to_chosen"] is True


async def test_connected_to_one_network_the_other_is_still_watched(hass, supervisor, freezer):
    supervisor.joined = HOUSE
    house = House(hass)
    house.signals = {}
    coord = await house.start(networks=(IOT, HOUSE))
    supervisor.points = [OTHER]
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
    assert coord._wifi_confirmed_ssids().keys() == {IOT}


async def test_the_connection_lost_is_an_outage(hass, supervisor, freezer):
    """The network goes: the adapter loses its connection and hears only
    the neighbours."""
    supervisor.joined = IOT
    coord = await _start_empty(hass, 120)
    supervisor.enabled, supervisor.hears_unconnected = False, True
    supervisor.points = [OTHER]
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is not None


# --------------------------------------- the devices' own rows (rule UP-15)


def _listed(coord):
    return {row["device_id"] for row in coord.reportable_down_rows}


async def test_rows_wait_while_the_network_is_missing(hass, supervisor, freezer):
    """Devices that fail with the network are not listed one by one
    before the outage is declared, and are claimed by it when it is,
    with no router integration."""
    house = House(hass)
    plugs = [house.add("shelly", f"plug{i}") for i in range(2)]
    coord = await house.start()
    assert not coord._wifi_ties
    failed = dt_util.utcnow().timestamp()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer, 30)
    _judge(coord, plugs, failed)
    assert not _listed(coord)
    await _next_wifi_scan(coord, freezer)
    assert not _listed(coord)
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_down_at == pytest.approx(failed, abs=1.0), "dated from the devices, which noticed first"
    assert not _listed(coord)
    assert all(coord.upstream_down_since(plug.id)[0] == WIFI_KEY for plug in plugs)


async def test_a_row_does_not_wait_for_good(hass, supervisor, freezer):
    """One plug failed and another reports: no outage, so the failed one
    is listed once its wait is over."""
    house = House(hass)
    plug, other = house.add("shelly", "plug"), house.add("shelly", "other")
    coord = await house.start()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    await house.speak(plug)
    await house.die(plug)
    failed = dt_util.utcnow().timestamp()
    _judge(coord, [plug], failed)
    while dt_util.utcnow().timestamp() - failed <= WIFI_BURST_HOLD_SECONDS - 60:
        assert not _listed(coord)
        await house.speak(other)
        await _next_wifi_scan(coord, freezer)
    await house.speak(other)
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_down_at is None
    assert _listed(coord) == {plug.id}


async def test_a_row_is_listed_as_soon_as_the_network_is_heard(hass, supervisor, freezer):
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    _judge(coord, [plug], dt_util.utcnow().timestamp())
    assert not _listed(coord)
    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert _listed(coord) == {plug.id}


async def test_one_device_gone_earlier_keeps_its_own_row(hass, supervisor, freezer):
    """Unplugged a few minutes before an outage: it does not date it."""
    house = House(hass)
    plug = house.add("shelly", "plug")
    coord = await house.start()
    _judge(coord, [plug], dt_util.utcnow().timestamp())
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer, 200)
    first = dt_util.utcnow().timestamp()
    for _ in range(2):
        await _next_wifi_scan(coord, freezer)
    assert coord.wifi_down_at == first


async def test_two_that_failed_while_another_reported_do_not_date_it(hass, supervisor, freezer):
    house = House(hass)
    plugs = [house.add("shelly", f"plug{i}") for i in range(2)]
    other = house.add("shelly", "other")
    coord = await house.start()
    _judge(coord, plugs, dt_util.utcnow().timestamp())
    freezer.tick(100)
    await house.speak(other)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    for _ in range(2):
        await _next_wifi_scan(coord, freezer)
    assert coord.wifi_down_at == first


# ----------------------------------------------------- diagnostics


async def test_the_download_counts_the_trusted_devices_without_names(hass, supervisor, freezer):
    house = House(hass)
    plug = house.add("shelly", "plug", ssid=IOT)
    house.add("shelly", "second")
    house.add("aurora", "cloud")
    coord = await house.start()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    freezer.tick(5)
    await house.speak(plug)
    await _next_wifi_scan(coord, freezer)
    scan = (await async_get_config_entry_diagnostics(hass, coord.entry))["classification"]["wifi_scan"]
    assert scan["trusted_devices"] == {"shelly": 2}
    assert scan["trusted_naming_network"] == 1
    assert next(iter(scan["ssid_states"].values()))["last_device_report"] is not None
    assert scan["adapter_joined_to_chosen"] is False
    assert IOT not in json.dumps(scan)
