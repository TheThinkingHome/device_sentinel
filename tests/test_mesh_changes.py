# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_mesh_changes.py, Version: 0.33.13 (2026-12-31)

"""Wi-Fi channels, routers, restarts and transmit power, noted as they
change around a mesh (rules SIG-32, SIG-33)."""

from __future__ import annotations

import json
import random
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_INCIDENTS,
    DATA_NETWORK_CHANGES,
    DATA_NETWORK_KNOWN,
    DATA_ZIGBEE_CHANNELS,
    NC_POWER,
    NC_RESTARTED,
    NC_ROUTER_ADDED,
    NC_ROUTER_REMOVED,
    NC_WIFI_NEIGHBOR,
    NC_WIFI_OWN,
    WIFI_KEY,
)
from custom_components.device_sentinel.mesh_changes import (
    LEARN_HOURS,
    ROUTER_HOLD_SECONDS,
    TALLY_SECONDS,
    WifiTally,
)
from custom_components.device_sentinel.normalise import check_storage
from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

from .helpers import register_device, setup_coordinator

# Noon, on the hour.
START = 1798477200.0
MHZ = {channel: 2407 + 5 * channel for channel in range(1, 14)}


def _air(*heard) -> list[dict]:
    """A scan: (name, channel, signal)."""
    return [
        {"ssid": name, "mhz": MHZ[channel], "channel": channel, "band": "2.4 GHz", "signal": signal,
         "bssid": f"AA:BB:CC:00:{channel:02X}:{sum(map(ord, name)) % 200:02X}"}
        for name, channel, signal in heard
    ]


class House:
    """A house whose Wi-Fi is scanned every five minutes."""

    def __init__(self, coord) -> None:
        self.coord, self.now = coord, START
        coord._own_names = lambda: {"Home"}
        coord._bridge_readers = {}

    def run(self, hours: float, scan) -> None:
        for step in range(round(hours * 12)):
            self.coord._air = _air(*(scan(step) if callable(scan) else scan))
            self.coord.note_wifi_scan(self.now)
            self.now += TALLY_SECONDS

    @property
    def rows(self) -> list[tuple]:
        return [(row["kind"], row.get("ssid"), row["was"], row["now"]) for row in self.coord.data.get(DATA_NETWORK_CHANGES) or []]


HOME, FAR = ("Home", 5, 92), ("Edificio", 11, 60)


@pytest.fixture
async def house(hass: HomeAssistant) -> House:
    return House(await setup_coordinator(hass))


async def _settled(house: House) -> None:
    house.run(LEARN_HOURS + 1.1, [HOME, FAR])
    assert house.coord.data[DATA_NETWORK_KNOWN][WIFI_KEY] == {"hours": LEARN_HOURS, "own": [5], "neighbors": {"Edificio": [11]}}
    assert house.rows == [], "what is there at first is no change"


async def test_the_houses_wifi_moves_channel(house: House):
    await _settled(house)
    # In the middle of an hour, from one scan to the next.
    house.run(0.6, [HOME, FAR])
    moved = house.now
    house.run(3, [("Home", 4, 88), FAR])
    assert house.rows == [], "not before it has held for hours"
    house.run(2, [("Home", 4, 88), FAR])
    assert house.rows == [(NC_WIFI_OWN, None, "5", "4")]
    assert house.coord.data[DATA_NETWORK_CHANGES][0]["when"] == moved, "dated from when it moved"
    assert check_storage({k: house.coord.data[k] for k in (DATA_NETWORK_CHANGES, DATA_NETWORK_KNOWN)}) == []


@pytest.mark.parametrize("part", [n / 12 for n in range(0, 12)])
async def test_a_move_at_any_minute_is_one_change(house: House, part):
    await _settled(house)
    house.run(part, [HOME, FAR])
    house.run(12, [("Home", 11, 88), ("Edificio", 1, 55)])
    assert sorted(house.rows, key=str) == [(NC_WIFI_NEIGHBOR, "Edificio", "11", "1"), (NC_WIFI_OWN, None, "5", "11")]


async def test_a_move_that_does_not_hold_is_none(house: House):
    await _settled(house)
    for _ in range(6):
        house.run(2, [("Home", 1, 88), FAR])
        house.run(3, [HOME, FAR])
    assert house.rows == []


async def test_a_neighbor_heard_faintly_or_about_half_is_not_a_change_each_day(house: House):
    await _settled(house)
    dealt = random.Random(3)
    # Days of a neighbor wavering about 50%, as a real one does, and of
    # faint ones that come and go.
    house.run(24 * 10, lambda _step: [
        HOME, ("Edificio", 11, dealt.randint(44, 56)),
        *([("Faint", 6, dealt.randint(30, 47))] if dealt.random() < 0.6 else []),
    ])
    assert house.rows == []


async def test_a_neighbor_that_comes_and_goes_for_good(house: House):
    await _settled(house)
    house.run(8, [HOME, FAR, ("Cafe", 8, 70)])
    house.run(12, [HOME, ("Cafe", 8, 71)])
    assert house.rows == [(NC_WIFI_NEIGHBOR, "Cafe", None, "8"), (NC_WIFI_NEIGHBOR, "Edificio", "11", None)]


async def test_a_guest_for_the_evening_is_not_a_neighbor(house: House):
    await _settled(house)
    house.run(4, [HOME, FAR, ("iPhone", 6, 80)])
    house.run(12, [HOME, FAR])
    assert house.rows == []


async def test_a_mesh_with_several_access_points(house: House):
    three = [("Home", 1, 80), ("Home", 6, 40), ("Home", 11, 22)]
    house.run(LEARN_HOURS + 1, three)
    # The far one is heard now and then.
    dealt = random.Random(4)
    house.run(72, lambda _step: three[: 3 if dealt.random() < 0.4 else 2])
    assert house.rows == []
    house.run(9, [("Home", 1, 80), ("Home", 6, 40), ("Home", 9, 22)])
    assert house.rows == [(NC_WIFI_OWN, None, "1, 6, 11", "1, 6, 9")]


async def test_a_restart_goes_on_from_what_was_known(house: House):
    await _settled(house)
    house.coord._wifi_tally = None
    house.run(6, [("Home", 1, 88), FAR])
    assert house.rows == [(NC_WIFI_OWN, None, "5", "1")]


async def test_a_restart_does_not_move_the_date_of_a_change(house: House):
    """The router moves at 03:01 and Home Assistant restarts at 03:41, each
    night: the change is dated from when the new channel was first heard
    (rule SIG-33)."""
    await _settled(house)
    moved = house.now
    house.run(40 / 60, [("Home", 4, 88), FAR])
    # Only what was saved is there after a restart.
    house.coord.data[DATA_NETWORK_KNOWN] = json.loads(json.dumps(house.coord.data[DATA_NETWORK_KNOWN]))
    house.coord._wifi_tally, house.now = None, house.now + 90
    house.run(6, [("Home", 4, 88), FAR])
    [row] = house.coord.data[DATA_NETWORK_CHANGES]
    assert (row["was"], row["now"], row["when"]) == ("5", "4", pytest.approx(moved))
    assert "pending" not in house.coord.data[DATA_NETWORK_KNOWN][WIFI_KEY], "nothing is waiting any more"


async def test_a_long_stop_begins_the_date_again(house: House):
    """Nobody listened for hours, so when it was first heard is not known."""
    await _settled(house)
    house.run(0.5, [("Home", 4, 88), FAR])
    house.coord._wifi_tally, house.now = None, house.now + 4 * 3600
    back = house.now
    house.run(6, [("Home", 4, 88), FAR])
    [row] = house.coord.data[DATA_NETWORK_CHANGES]
    assert row["when"] == pytest.approx(back)


async def test_an_access_point_that_went_is_dated_from_when_last_heard(house: House):
    house.run(LEARN_HOURS + 1.1, [HOME, ("Home", 11, 70)])
    last = house.now - TALLY_SECONDS
    house.run(0.5, [HOME])
    house.coord._wifi_tally = None
    house.run(6, [HOME])
    [row] = house.coord.data[DATA_NETWORK_CHANGES]
    assert (row["was"], row["now"], row["when"]) == ("5, 11", "5", pytest.approx(last))


@pytest.mark.parametrize("pending", ["x", [1], [["Home"]], [[None, 4, "x", 5]], [[None, 99, 5, 5]], [[5, 4, 5, 5]], [[None, 4, True, 5]], [[None, [], 5, 5]], {"a": 1}])
async def test_a_damaged_wait_is_left_out(house: House, pending):
    await _settled(house)
    house.coord.data[DATA_NETWORK_KNOWN][WIFI_KEY]["pending"] = pending
    house.coord._wifi_tally = None
    house.run(6, [("Home", 4, 88), FAR])
    assert house.rows == [(NC_WIFI_OWN, None, "5", "4")]


async def test_a_restart_in_the_first_hours_begins_them_again(house: House):
    house.run(LEARN_HOURS - 1, [HOME, FAR])
    house.coord._wifi_tally = None
    house.run(LEARN_HOURS + 3, [HOME, FAR])
    assert house.rows == []


async def test_an_hourly_scan_is_enough(hass: HomeAssistant, house: House):
    coord = house.coord
    for hour in range(LEARN_HOURS + 12):
        coord._air = _air(HOME if hour < LEARN_HOURS + 3 else ("Home", 9, 90), FAR)
        coord._air_at = house.now
        for _ in range(12):
            coord.around_tick(house.now)
            house.now += TALLY_SECONDS
    assert house.rows == [(NC_WIFI_OWN, None, "5", "9")]
    # A scan gone stale is not counted again.
    tally = coord._wifi_tally.scans
    house.now += 7200
    coord.around_tick(house.now)
    assert coord._wifi_tally.scans == tally


async def test_a_neighbor_the_house_takes_for_its_own_is_dropped(house: House):
    await _settled(house)
    house.coord._own_names = lambda: {"Home", "Edificio"}
    house.run(8, [HOME, FAR])
    assert house.rows == [(NC_WIFI_OWN, None, "5", "5, 11")]
    assert house.coord.data[DATA_NETWORK_KNOWN][WIFI_KEY]["neighbors"] == {}


async def test_networks_with_no_name(house: House):
    # One beside a named network on its channel is most often that router's.
    house.run(LEARN_HOURS + 1, [HOME, ("", 5, 90)])
    house.run(8, [HOME, ("", 5, 90), ("", 9, 75)])
    assert house.rows == [(NC_WIFI_NEIGHBOR, "", None, "9")]
    assert "with no name appeared on channel 9" in house.coord.network_events("z2m", [])[0]["said"]


# ------------------------------------------------------- where it is drawn


async def test_wifi_is_drawn_where_it_reaches_the_zigbee_channel(house: House):
    coord = house.coord
    coord.data[DATA_ZIGBEE_CHANNELS] = {"z2m": 20, "zha": 25}
    for was, now in ((5, 4), (4, 8), (8, 5)):
        coord.note_network_change(WIFI_KEY, NC_WIFI_OWN, was, now)
    coord.note_network_change(WIFI_KEY, NC_WIFI_NEIGHBOR, None, 13, ssid="Cafe")
    drawn = [row["said"] for row in coord.network_changes("z2m")]
    # Zigbee 20 is at 2450 MHz, Wi-Fi 8 at 2447.
    assert drawn == ["your Wi-Fi moved from channel 4 to 8, over Zigbee channel 20", "your Wi-Fi moved from channel 8 to 5, clear of Zigbee channel 20"]
    assert [row["said"] for row in coord.network_events("z2m", [])] == ["a neighbor's Wi-Fi, Cafe, appeared on channel 13", "your Wi-Fi moved from channel 5 to 4"]
    assert [row["said"] for row in coord.network_changes("zha")] == ["a neighbor's Wi-Fi, Cafe, appeared on channel 13, over Zigbee channel 25"]
    # On the Wi-Fi's own page each of its channels is drawn.
    assert len(coord.network_changes(WIFI_KEY)) == 3 and len(coord.network_events(WIFI_KEY, [])) == 1
    assert coord.network_changes("zwave_js") == [] == coord.network_events("zwave_js", [])
    assert coord.network_changes("hub:x") == []


async def test_the_zigbee_channel_is_the_one_it_was_then(house: House):
    coord = house.coord
    coord.data[DATA_ZIGBEE_CHANNELS] = {"z2m": 25}
    now = dt_util.utcnow().timestamp()
    coord.note_network_change(WIFI_KEY, NC_WIFI_OWN, 1, 8, when=now - 9000)
    coord.note_network_change("z2m", "zigbee_channel", 20, 25, when=now - 5000)
    coord.note_network_change(WIFI_KEY, NC_WIFI_OWN, 8, 1, when=now - 1000)
    assert [row["said"] for row in coord.network_changes("z2m")] == [
        "your Wi-Fi moved from channel 1 to 8, over Zigbee channel 20", "the Zigbee channel changed from 20 to 25"]
    assert [row["said"] for row in coord.network_events("z2m", [])] == ["your Wi-Fi moved from channel 8 to 1"]


# ---------------------------------------------------- routers and the bridge


def _reader(**more):
    return SimpleNamespace(routers={"0x1": "Plug Hall", "0x2": "Plug Kitchen"}, transmit_power=20, went_offline_at=None, came_online_at=None,
                           async_stop=lambda: None, **more)


async def test_a_router_that_joins_or_leaves(house: House):
    coord, reader = house.coord, _reader()
    coord._bridge_readers = {"z2m": reader}
    now = START

    def ticks(count):
        nonlocal now
        for _ in range(count):
            now += TALLY_SECONDS
            coord.around_tick(now)

    ticks(3)
    assert house.rows == []
    # Off the list for a moment, as when it is paired again.
    reader.routers = {"0x2": "Plug Kitchen"}
    ticks(1)
    reader.routers = {"0x1": "Plug Hall", "0x2": "Plug Kitchen"}
    ticks(5)
    assert house.rows == [] and coord._router_waits == {}
    reader.routers = {"0x2": "Plug Kitchen Left", "0x3": "Plug Attic"}
    left = now + TALLY_SECONDS
    ticks(int(ROUTER_HOLD_SECONDS // TALLY_SECONDS) + 2)
    rows = coord.data[DATA_NETWORK_CHANGES]
    assert sorted((row["kind"], row["name"], row["when"]) for row in rows) == [(NC_ROUTER_ADDED, "Plug Attic", left), (NC_ROUTER_REMOVED, "Plug Hall", left)]
    assert {row["said"] for row in coord.network_changes("z2m")} == {"a router joined: Plug Attic", "a router left: Plug Hall"}
    assert coord.data[DATA_NETWORK_KNOWN]["z2m"]["routers"] == {"0x2": "Plug Kitchen Left", "0x3": "Plug Attic"}
    # A list not read yet, as at a start, is not a house without routers.
    reader.routers = None
    ticks(int(ROUTER_HOLD_SECONDS // TALLY_SECONDS) + 8)
    assert len(coord.data[DATA_NETWORK_CHANGES]) == 2


def _zigpy(ieee: str, nwk: int, router: bool | None) -> SimpleNamespace:
    """A device as ZHA's radio library holds it: its node descriptor says
    whether it is a router, and one just joined may have none yet."""
    return SimpleNamespace(ieee=ieee, nwk=nwk, node_desc=None if router is None else SimpleNamespace(is_router=router))


@pytest.mark.parametrize("network", ["z2m", "zha"])
async def test_the_first_router_and_the_last(hass: HomeAssistant, house: House, network):
    """A network read and found to have no router: the first one to join
    is told, and so is the last one to leave."""
    coord, reader = house.coord, _reader()
    reader.routers = {}
    devices = {"c": _zigpy("c", 0, False), "e": _zigpy("e", 6, False)}
    if network == "zha":
        hass.data["zha"] = SimpleNamespace(gateway_proxy=SimpleNamespace(gateway=SimpleNamespace(application_controller=SimpleNamespace(devices=devices))))
        coord._netstudy_devices = lambda _key: {"r": ("id", "Plug Den")}
    else:
        coord._bridge_readers = {"z2m": reader}
    now = START

    def ticks():
        nonlocal now
        for _ in range(int(ROUTER_HOLD_SECONDS // TALLY_SECONDS) + 3):
            now += TALLY_SECONDS
            coord.around_tick(now)

    ticks()
    assert coord.data[DATA_NETWORK_KNOWN][network]["routers"] == {} and house.rows == []
    reader.routers = {"r": "Plug Den"}
    devices["r"] = _zigpy("r", 5, True)
    ticks()
    reader.routers = {}
    del devices["r"]
    ticks()
    assert [(row["kind"], row["name"]) for row in coord.data[DATA_NETWORK_CHANGES]] == [(NC_ROUTER_ADDED, "Plug Den"), (NC_ROUTER_REMOVED, "Plug Den")]


async def test_transmit_power_and_restarts(house: House):
    coord, reader = house.coord, _reader()
    coord._bridge_readers = {"z2m": reader}
    coord.around_tick(START)
    reader.transmit_power = 10
    reader.came_online_at = START
    coord.around_tick(START + 60)
    assert house.rows == [(NC_POWER, None, "20", "10")], "a first word at a start is no restart"
    reader.went_offline_at, reader.came_online_at = START + 100, None
    coord.around_tick(START + 120)
    reader.came_online_at = START + 130
    coord.around_tick(START + 180)
    coord.around_tick(START + 240)
    assert house.rows[1:] == [(NC_RESTARTED, None, None, None)]
    reader.transmit_power = "default"
    coord.around_tick(START + 300)
    assert [row["said"] for row in coord.network_changes("z2m")] == [
        "the coordinator's transmit power changed from 20 dBm to 10 dBm", "the coordinator's transmit power changed from 10 dBm to the default"]
    assert [row["said"] for row in coord.network_events("z2m", [])] == ["Zigbee2MQTT restarted"]
    # Told as the outage it was, where that is on record.
    coord.network_outages = lambda _key, _days=None: [{"went_down": dt_util.utc_from_timestamp(START + 90).isoformat(), "duration": 45.0}]
    assert coord.network_events("z2m", []) == []


async def test_zhas_routers(hass: HomeAssistant, house: House):
    devices = {"c": _zigpy("c", 0, False), "r": _zigpy("r", 5, True), "e": _zigpy("e", 6, False), "u": _zigpy("u", 7, None)}
    hass.data["zha"] = SimpleNamespace(gateway_proxy=SimpleNamespace(gateway=SimpleNamespace(application_controller=SimpleNamespace(devices=devices))))
    house.coord._netstudy_devices = lambda _key: {"r": ("id", "Plug Den")}
    assert house.coord._zigbee_routers() == {"zha": {"r": "Plug Den"}}


async def test_the_routers_an_older_release_did_not_recognize_did_not_join_now(hass: HomeAssistant, house: House):
    """An older record holds an empty list for ZHA. The list is read for the
    first time, and no line says that ten routers joined."""
    coord = house.coord
    devices = {"c": _zigpy("c", 0, False), **{f"r{n}": _zigpy(f"r{n}", n, True) for n in range(1, 11)}}
    hass.data["zha"] = SimpleNamespace(gateway_proxy=SimpleNamespace(gateway=SimpleNamespace(application_controller=SimpleNamespace(devices=devices))))
    coord._netstudy_devices = lambda _key: {}
    coord.data[DATA_NETWORK_KNOWN] = {"zha": {"routers": {}}}
    now = START

    def ticks():
        nonlocal now
        for _ in range(int(ROUTER_HOLD_SECONDS // TALLY_SECONDS) + 3):
            now += TALLY_SECONDS
            coord.around_tick(now)

    ticks()
    assert len(coord.data[DATA_NETWORK_KNOWN]["zha"]["routers"]) == 10 and house.rows == []
    # From then on, one that leaves or joins is told.
    del devices["r3"]
    devices["r11"] = _zigpy("r11", 11, True)
    ticks()
    assert sorted((row[0], row[1]) for row in [(r["kind"], r["name"]) for r in coord.data[DATA_NETWORK_CHANGES]]) == sorted(
        [(NC_ROUTER_REMOVED, "r3"), (NC_ROUTER_ADDED, "r11")])


async def test_a_router_away_for_hours(hass: HomeAssistant, house: House):
    coord = house.coord
    router, _ = register_device(hass, "r1", "Plug Den")
    sensor, _ = register_device(hass, "s1", "Door Den")
    coord._mesh_role = lambda _key, device: "Router" if device.id == router.id else "End device"
    now = dt_util.utcnow().timestamp()

    def row(device, event, when, **more):
        return {"device_id": device.id, "name": "x", "kind": "unavailable", "event": event, "when": when, "cause": None, "duration": None, **more}

    coord.data[DATA_INCIDENTS] = [
        row(router, "opened", now - 90000), row(router, "resolved", now - 86000, duration=4000.0),
        row(router, "opened", now - 70000), row(router, "resolved", now - 50000, duration=20000.0),
        row(sensor, "opened", now - 70000), row(sensor, "resolved", now - 50000, duration=20000.0),
        row(router, "opened", now - 14000, since=now - 14400), "junk", {"kind": "frozen"},
    ]
    said = [one["said"] for one in coord.network_events("z2m", [router.id, sensor.id])]
    assert said == ["the router Plug Den has been away for 4h", "the router Plug Den was away for 6h"]


# --------------------------------------------------------------- the bridge


def _info(reader: Z2MBridgeReader, config) -> None:
    reader._on_info(SimpleNamespace(payload=json.dumps({"config": config}), retain=False))


async def test_the_bridge_gives_its_transmit_power(hass: HomeAssistant):
    reader = Z2MBridgeReader(hass)
    assert reader.transmit_power is None
    _info(reader, {})
    assert reader.transmit_power is None
    _info(reader, {"advanced": {"transmit_power": 20}})
    assert reader.transmit_power == 20
    for junk in ("20", True, 900, [1]):
        _info(reader, {"advanced": {"transmit_power": junk}})
        assert reader.transmit_power == 20
    _info(reader, {"advanced": {}})
    assert reader.transmit_power == "default"
    reader._devices_by_name = {"Plug": {"ieee_address": "0x1", "type": "Router"}, "Door": {"ieee_address": "0x2", "type": "EndDevice"}}
    assert reader.routers == {"0x1": "Plug"}


# ------------------------------------------------------------------- damage


@pytest.mark.parametrize("junk", [None, "x", 5, [], {WIFI_KEY: "x", "z2m": 3}, {WIFI_KEY: {"own": "5", "neighbors": [1], "hours": "x"}, "z2m": {"routers": "x", "power": [1]}},
                                  {WIFI_KEY: {"own": [True, "a", 99], "neighbors": {"a": 5, "b": [None]}, "hours": -1}, "z2m": {"routers": []}}])
async def test_damage_is_read_with_care(house: House, junk):
    coord = house.coord
    coord.data[DATA_NETWORK_KNOWN] = junk
    coord.network_known_diagnostics()
    coord._bridge_readers = {"z2m": _reader()}
    coord._air_at = START + 1
    for hour in range(3):
        coord._air = _air(HOME, FAR)
        coord.around_tick(START + hour * 3600)
    assert coord.data[DATA_NETWORK_KNOWN]["z2m"]["routers"] and not coord.data.get(DATA_NETWORK_CHANGES)


async def test_the_download_names_a_neighbor_where_it_is_hidden(house: House):
    await _settled(house)
    shown = house.coord.network_known_diagnostics()
    assert shown[WIFI_KEY]["neighbors"] == [{"ssid": "Edificio", "channels": [11]}]
    from custom_components.device_sentinel.diagnostics import _redact_addresses

    house.coord.note_network_change(WIFI_KEY, NC_WIFI_NEIGHBOR, None, 11, ssid="Edificio")
    whole = json.dumps(_redact_addresses({"known": shown, "changes": house.coord.data[DATA_NETWORK_CHANGES]}))
    assert "Edificio" not in whole and whole.count("SSID-01") == 2


def test_an_hour_without_a_scan_says_nothing():
    tally = WifiTally()
    assert tally.close({None: [5]}, START) == []
    assert tally.runs == {}


async def test_the_page_has_them(hass: HomeAssistant, house: House):
    coord = house.coord
    assert DATA_DEVICES in coord.data
    coord.response_enabled = lambda: True
    coord._response_days = lambda _id: {dt_util.now().date().isoformat(): {"commands": 5, "slow": 0, "missed": 1}}
    coord._response_detail = lambda _id, _today: {"last": []}
    coord.note_network_change(WIFI_KEY, NC_WIFI_OWN, 5, 4)
    coord.network_outages = lambda _key, _days=None: [
        {"went_down": "2026-12-26T13:49:00+00:00", "duration": 600.0, "what": "Zigbee2MQTT", "devices": 70, "worst": 68, "open": False},
        {"went_down": "2026-12-27T13:49:00+00:00", "duration": None, "what": "Zigbee2MQTT", "devices": 70, "worst": None, "open": True},
    ]
    coord.network_outages, outages = None, coord.network_outages
    coord.network_outages = lambda key, days=None: [*outages(key, days), {**outages(key, days)[0], "went_down": "2026-12-28T08:40:30+00:00"}]
    # One in the minutes of a restart was the restart's.
    coord.data["system_events"] = [{"kind": "restart", "when": dt_util.as_timestamp("2026-12-28T08:40:00+00:00"), "duration": 60.0, "scope": None, "detail": None}]
    page = coord.network_response("z2m", ["a"])
    assert [one["said"] for one in page["events"]] == ["your Wi-Fi moved from channel 5 to 4"] and "when" not in page["events"][0]
    assert page["outages"] == [{"start": "2026-12-26T13:49:00+00:00", "minutes": 10, "what": "Zigbee2MQTT", "worst": 68, "devices": 70}]
    # On the Wi-Fi's page a move is drawn, with nothing to compare.
    today = dt_util.now().date()
    coord._response_days = lambda _id: {(today - timedelta(days=n)).isoformat(): {"commands": 5, "slow": 0, "missed": 1} for n in range(9)}
    wifi = coord.network_response(WIFI_KEY, ["a"])
    assert [one["kind"] for one in wifi["updates"]] == [NC_WIFI_OWN] and wifi["around"] == []
    # A network with no command timed lists them, its updates included.
    coord._network_updates = lambda _key, _id: [{"when": 1.0, "at": "x", "name": "Bridge", "from": None, "to": "2"}, *coord.network_changes("z2m")]
    assert [one["said"] for one in coord.network_list("z2m", ["a"])] == ["your Wi-Fi moved from channel 5 to 4", "Bridge changed to 2"]
    del coord._network_updates
    coord._routers_away = lambda *_a: 1 / 0
    assert coord.network_response("z2m", ["a"])["events"] == [], "a fault leaves the card without them"
