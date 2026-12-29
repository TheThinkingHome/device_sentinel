# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_changes.py, Version: 0.33.6 (2026-12-29)

"""What changed around a network, and how its devices answered before and
after (rules SIG-31, SIG-32)."""

from __future__ import annotations

import random
from datetime import date, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_NETWORK_CHANGES,
    DATA_ZIGBEE_CHANNELS,
    NC_ZIGBEE_CHANNEL,
    NETWORK_CHANGES_KEEP,
)
from custom_components.device_sentinel.network_changes import around_changes, compared
from custom_components.device_sentinel.normalise import check_storage

from .helpers import setup_coordinator

TODAY = date(2026, 12, 29)
# A house's network, by day of the month: sent, and missed or slow.
HOUSE = {
    13: (251, 1), 14: (178, 0), 15: (207, 4), 16: (141, 3), 17: (161, 0), 18: (189, 6), 19: (129, 8),
    20: (181, 20), 21: (196, 14), 22: (188, 20), 23: (199, 20), 24: (220, 3), 25: (337, 24), 26: (175, 0),
    27: (169, 10), 28: (117, 7), 29: (25, 1),
}
DAYS = {f"2026-12-{day}": {"commands": sent, "slow": 0, "missed": bad} for day, (sent, bad) in HOUSE.items()}


def _change(day: date) -> dict:
    return {"day": day.isoformat(), "name": "SLZB-06M"}


def _on(day: int) -> dict:
    return _change(date(2026, 12, day))


def test_each_change_has_its_days_before_and_after():
    rows = around_changes(DAYS, [_on(8), _on(15), _on(26)], TODAY)
    assert [row["day"] for row in rows] == ["2026-12-26", "2026-12-15"], "newest first, none from before the first day"
    back, core = rows
    # The day of the change is on neither side, and a side stops at the next change.
    assert core["before"] == {"days": 2, "commands": 429, "failed": 1}
    assert core["after"] == {"days": 10, "commands": 1941, "failed": 118}
    assert core["result"] == "too_few", "two days are not enough"
    assert back["before"] == core["after"]
    assert back["after"] == {"days": 3, "commands": 311, "failed": 18}
    assert back["result"] == "same"


def test_a_side_is_two_weeks_at_most():
    days = {(TODAY - timedelta(days=n)).isoformat(): {"commands": 10, "slow": 1, "missed": 0} for n in range(60)}
    row = around_changes(days, [_change(TODAY - timedelta(days=30))], TODAY)[0]
    assert row["before"]["days"] == row["after"]["days"] == 14


def test_two_changes_on_one_day_are_one_row_and_today_has_nothing_after():
    rows = around_changes(DAYS, [_on(20), _on(20), _on(29)], TODAY)
    assert [(row["day"], len(row["changes"])) for row in rows] == [("2026-12-29", 1), ("2026-12-20", 2)]
    assert rows[0]["after"] == {"days": 0, "commands": 0, "failed": 0} and rows[0]["result"] == "too_few"


def test_a_router_does_not_cut_short_the_days_of_an_update():
    def of(day, kind):
        return {**_on(day), "kind": kind}

    rows = around_changes(DAYS, [_on(15), of(20, "router_removed"), of(23, "transmit_power"), of(25, "wifi_own")], TODAY)
    days = {row["day"][-2:]: (row["before"]["days"], row["after"]["days"]) for row in rows}
    # The update's days run to the new power; the router's stop at both, and
    # at the Wi-Fi's.
    assert days == {"15": (2, 7), "20": (4, 2), "23": (7, 6), "25": (1, 4)}


def test_nothing_measured_or_nothing_changed():
    assert around_changes({}, [_on(20)], TODAY) == []
    assert around_changes(DAYS, [], TODAY) == []


def test_a_clear_difference_is_said_and_a_small_one_is_not():
    bad, good = [(200, 16)] * 10, [(200, 4)] * 10
    assert compared(bad, good) == "fewer"
    assert compared(good, bad) == "more"
    assert compared(bad, [(200, 13)] * 10) == "same"
    assert compared([(200, 0)] * 5, [(200, 0)] * 5) == "same"
    assert compared([(200, 200)] * 5, [(200, 200)] * 5) == "same"
    assert compared(bad, [(10, 0)] * 9) == "too_few", "ninety commands"
    # One bad day in ten is not a worse network.
    assert compared([(200, 2)] * 10, [(200, 2)] * 9 + [(200, 60)]) == "same"


def test_days_as_uneven_as_a_house_seldom_read_as_a_change():
    """A real house's days dealt out at random, where nothing changed."""
    dealt = random.Random(5)
    real = [HOUSE[day] for day in range(15, 29)]
    said = 0
    for _ in range(2000):
        days = [dealt.choice(real) for _ in range(20)]
        said += compared(days[:10], days[10:]) != "same"
    assert said / 2000 < 0.06, said / 2000


async def test_a_new_zigbee_channel_is_a_change_on_the_network(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    seen = [{"key": "z2m", "name": "Zigbee2MQTT", "channel": 11}]
    coord.zigbee_networks = lambda: seen
    coord.note_zigbee_channels()
    assert not coord.data.get(DATA_NETWORK_CHANGES), "first seen is no change"
    seen[0]["channel"] = 20
    coord.note_zigbee_channels()
    coord.note_zigbee_channels()
    assert coord.data[DATA_ZIGBEE_CHANNELS]["z2m"] == 20
    row, = coord.network_changes("z2m")
    assert (row["said"], row["kind"], row["from"], row["to"], row["own"]) == ("the Zigbee channel changed from 11 to 20", NC_ZIGBEE_CHANNEL, "11", "20", False)
    assert row["day"] == dt_util.now().date().isoformat()
    assert coord.network_changes("zha") == []
    assert row in coord._network_updates("z2m", None), "it is drawn with the updates"
    assert check_storage({DATA_NETWORK_CHANGES: coord.data[DATA_NETWORK_CHANGES]}) == []


async def test_the_changes_are_held_to_the_history_setting_and_to_a_number(hass: HomeAssistant):
    coord = await setup_coordinator(hass)
    for n in range(NETWORK_CHANGES_KEEP + 20):
        coord.note_network_change("z2m", NC_ZIGBEE_CHANNEL, n, n + 1)
    rows = coord.data[DATA_NETWORK_CHANGES]
    assert len(rows) == NETWORK_CHANGES_KEEP and rows[-1]["now"] == str(NETWORK_CHANGES_KEEP + 20)
    now = dt_util.utcnow().timestamp()
    rows[0]["when"] = now - (coord.retention_days + 1) * 86400
    coord.network_changes_fold(now)
    assert len(coord.data[DATA_NETWORK_CHANGES]) == NETWORK_CHANGES_KEEP - 1


@pytest.mark.parametrize("junk", [
    None, "x", 5, {}, [None], [{"when": "soon", "network": "z2m", "kind": NC_ZIGBEE_CHANNEL, "was": None, "now": None}],
    [{"when": True, "network": "z2m", "kind": NC_ZIGBEE_CHANNEL}], [{"network": "z2m"}],
    [{"when": 1.8e9, "network": "z2m", "kind": "from_a_newer_release", "was": "a", "now": "b"}],
])
async def test_damage_draws_nothing(hass: HomeAssistant, junk):
    coord = await setup_coordinator(hass)
    coord.data[DATA_NETWORK_CHANGES] = junk
    assert coord.network_changes("z2m") == []
    coord.network_changes_fold(dt_util.utcnow().timestamp())
    coord.note_network_change("z2m", NC_ZIGBEE_CHANNEL, 11, 20)
    assert len(coord.network_changes("z2m")) == 1
