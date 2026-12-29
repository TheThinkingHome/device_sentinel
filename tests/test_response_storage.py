# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_response_storage.py, Version: 0.33.5 (2026-12-29)

"""A device's response figures: the day in progress, the day rows, the
normal and slow, and the storage check (rules SIG-24, STOR-07)."""

from __future__ import annotations

import copy
from datetime import date, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    DATA_DEVICES,
    DATA_RESPONSE_OLDER,
    DEV_RESPONSE,
    RESPONSE_DAYS_KEEP,
    RESPONSE_LEARN_COMMANDS,
)
from custom_components.device_sentinel.history_file import check_payload, join, split
from custom_components.device_sentinel.normalise import check_records, check_storage
from custom_components.device_sentinel.psquare import psquare_feed, psquare_new
from custom_components.device_sentinel.records import _new_device_record
from custom_components.device_sentinel.response_days import (
    block_ok,
    fold_block,
    is_slow,
    learning_progress,
    new_block,
    older_ok,
    slow_day,
    usual_ms,
)
from custom_components.device_sentinel.trim import trim_devices

from .helpers import register_device, setup_coordinator


def _day(n: int) -> str:
    return f"2026-11-{n:02d}"


def _rows(count: int, usual: float = 400.0, confirmed: int = 5) -> list[list]:
    return [[_day(i + 1), usual, usual * 2, confirmed, confirmed, 0, 0] for i in range(count)]


def _block(rows: list[list], day: str = "2026-12-01") -> dict:
    block = new_block(day)
    block["days"] = rows
    return block


def test_a_day_folds_into_a_row():
    block = new_block("2026-12-11")
    today = block["today"]
    today["p50"] = psquare_new()
    for ms in (300.0, 420.0, 380.0, 410.0, 5800.0):
        psquare_feed(today["p50"], 0.5, ms)
    today.update(max=5800.0, n=6, ok=5, slow=1, none=1)
    assert fold_block(block, "2026-12-12")
    row = block["days"][-1]
    assert row[0] == "2026-12-11"
    assert row[1] == 410.0
    assert row[2:] == [5800.0, 6, 5, 1, 1]
    assert block["today"] == new_block("2026-12-12")["today"]
    assert block_ok(block)
    # Folding the same day again changes nothing.
    assert not fold_block(block, "2026-12-12")


def test_a_day_without_commands_leaves_no_row():
    block = new_block("2026-12-11")
    assert fold_block(block, "2026-12-12")
    assert block["days"] == []


def test_only_thirty_days_are_kept():
    block = _block(_rows(RESPONSE_DAYS_KEEP), day="2026-12-01")
    block["today"]["n"] = 1
    block["today"]["ok"] = 1
    block["today"]["p50"] = psquare_new()
    psquare_feed(block["today"]["p50"], 0.5, 500.0)
    fold_block(block, "2026-12-02")
    assert len(block["days"]) == RESPONSE_DAYS_KEEP
    assert block["days"][-1][0] == "2026-12-01"
    assert block["days"][0][0] == _day(2)


def test_learning_lasts_twenty_commands_over_three_days():
    assert usual_ms(_block(_rows(2, confirmed=50))) is None  # two days only
    assert usual_ms(_block(_rows(3, confirmed=6))) is None  # eighteen commands
    assert usual_ms(_block(_rows(4, confirmed=5))) == 400.0
    assert learning_progress(_block(_rows(3, confirmed=6))) == (18, RESPONSE_LEARN_COMMANDS)
    assert learning_progress(None) == (0, RESPONSE_LEARN_COMMANDS)


def test_the_normal_is_the_median_of_the_last_fourteen_counted_days():
    rows = _rows(20)
    for index, row in enumerate(rows):
        row[1] = 100.0 + index * 10  # 100 to 290
    rows[-1][4] = 2  # too few confirmed to count
    # The last fourteen rows hold 160..290; the last one is left out: 160..280.
    assert usual_ms(_block(rows)) == 220.0


@pytest.mark.parametrize(
    ("ms", "usual", "slow"),
    [(1500.0, 400.0, True), (1300.0, 400.0, False), (1101.0, 100.0, True), (1100.0, 100.0, False), (99999.0, None, False)],
)
def test_slow_is_three_times_and_a_second_over(ms, usual, slow):
    assert is_slow(ms, usual) is slow


def test_a_slow_day_is_three_slow_or_any_no_response():
    assert slow_day(["2026-12-01", 1, 1, 9, 9, 3, 0])
    assert slow_day(["2026-12-01", 1, 1, 9, 8, 0, 1])
    assert not slow_day(["2026-12-01", 1, 1, 9, 9, 2, 0])


@pytest.mark.parametrize(
    "damage",
    [
        "not a dict",
        {"today": {}, "days": []},
        {"days": []},
        lambda b: b["days"].append(["2026-13-40", 1, 1, 1, 1, 0, 0]),
        lambda b: b["days"].append([_day(9), -5, 1, 1, 1, 0, 0]),
        lambda b: b["days"].append([_day(9), float("nan"), 1, 1, 1, 0, 0]),
        lambda b: b["days"].append([_day(9), 1, 1, True, 1, 0, 0]),
        lambda b: b["days"].append([_day(9), 1, 1, 1, 1, 0]),
        lambda b: b["days"].insert(0, [_day(28), 1, 1, 1, 1, 0, 0]),  # out of order
        lambda b: b["days"].append(b["days"][-1]),  # a day twice
        lambda b: b["today"].update(n=-1),
        lambda b: b["today"].update(p50=[1, 2, 3]),
        lambda b: b["today"].update(extra=1),
        lambda b: b["days"].extend(_rows(RESPONSE_DAYS_KEEP)),
    ],
)
def test_a_damaged_block_is_caught_by_the_record_check(damage):
    record = _new_device_record("2026-12-12T00:00:00+00:00", None)
    if callable(damage):
        block = _block(_rows(3))
        damage(block)
    else:
        block = copy.deepcopy(damage)
    record[DEV_RESPONSE] = block
    faults = check_records({"d": record})
    assert [f for f in faults if f[1] == DEV_RESPONSE], faults
    assert not block_ok(block)


def test_a_sound_block_and_none_pass_the_record_check():
    record = _new_device_record("2026-12-12T00:00:00+00:00", None)
    assert record[DEV_RESPONSE] is None
    assert not check_records({"d": record})
    record[DEV_RESPONSE] = _block(_rows(5))
    assert not check_records({"d": record})


async def test_the_midnight_fold_closes_the_day(hass: HomeAssistant, freezer):
    freezer.move_to("2026-12-11 23:59:30-05:00")
    device, _ = register_device(hass, "lamp", "Lamp")
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]
    block = new_block("2026-12-11")
    block["today"].update(n=2, ok=2, max=500.0, p50=psquare_new())
    for ms in (400.0, 500.0):
        psquare_feed(block["today"]["p50"], 0.5, ms)
    record[DEV_RESPONSE] = block
    freezer.move_to("2026-12-12 00:00:00-05:00")
    await coord._on_midnight(None)
    assert record[DEV_RESPONSE]["days"][-1][0] == "2026-12-11"
    assert record[DEV_RESPONSE]["today"]["day"] == "2026-12-12"


async def test_a_damaged_block_at_the_fold_is_dropped(hass: HomeAssistant, freezer):
    freezer.move_to("2026-12-12 00:00:00-05:00")
    device, _ = register_device(hass, "lamp", "Lamp")
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]
    record[DEV_RESPONSE] = {"today": "x", "days": []}
    coord.response_fold(record, "2026-12-11")
    assert record[DEV_RESPONSE] is None


async def test_the_view_reads_the_block(hass: HomeAssistant):
    device, _ = register_device(hass, "lamp", "Lamp")
    coord = await setup_coordinator(hass)
    record = coord.data[DATA_DEVICES][device.id]
    assert coord.response_view(device.id) is None
    rows = _rows(10)
    rows[-1][5] = 4  # yesterday: four slow
    record[DEV_RESPONSE] = _block(rows, day="2026-11-11")
    view = coord.response_view(device.id)
    assert view["usual_ms"] == 400.0
    assert view["learning"] is False
    assert view["slow_line_ms"] == 1400.0
    assert len(view["days"]) == 10
    assert coord.response_yesterday(device.id, _day(10)) == rows[-1]
    assert coord.response_yesterday(device.id, _day(9)) is None


# ------------------------------------------------- the days older than thirty


def _dates(count: int, last: date) -> list[str]:
    return [(last - timedelta(days=count - 1 - n)).isoformat() for n in range(count)]


async def _with_days(hass, count: int):
    """A device whose block holds `count` days, ended yesterday."""
    coord = await setup_coordinator(hass)
    device, _entities = register_device(hass, "Switch Hall")
    record = _new_device_record("2026-12-01T00:00:00+00:00", 1.0)
    today = dt_util.now().date()
    record[DEV_RESPONSE] = {
        "today": {**new_block(today.isoformat())["today"], "n": 4, "slow": 1, "none": 1},
        "days": [[day, 200.0, 400.0, 10, 9, 1, 1] for day in _dates(count, today - timedelta(days=1))],
    }
    coord.data[DATA_DEVICES][device.id] = record
    return coord, device, record, today


async def test_a_day_that_leaves_the_block_is_kept_with_the_older_ones(hass: HomeAssistant):
    coord, device, record, today = await _with_days(hass, RESPONSE_DAYS_KEEP)
    first = record[DEV_RESPONSE]["days"][0][0]
    coord.response_fold(record, today.isoformat(), device.id)
    block = record[DEV_RESPONSE]
    assert len(block["days"]) == RESPONSE_DAYS_KEEP and block_ok(block), "an older release still reads it"
    assert coord.data[DATA_RESPONSE_OLDER] == {device.id: [[first, 200.0, 10, 1, 1]]}
    # Folded again, nothing is written twice.
    coord.response_fold(record, today.isoformat(), device.id)
    assert len(coord.data[DATA_RESPONSE_OLDER][device.id]) == 1
    assert check_storage({DATA_RESPONSE_OLDER: coord.data[DATA_RESPONSE_OLDER]}) == []


async def test_the_card_shows_every_kept_day(hass: HomeAssistant, freezer):
    coord, device, record, today = await _with_days(hass, RESPONSE_DAYS_KEEP)
    older = _dates(100, today - timedelta(days=RESPONSE_DAYS_KEEP + 1))
    coord.data[DATA_RESPONSE_OLDER] = {device.id: [[day, 300.0, 20, 0, 2] for day in older]}
    page = coord.response_page(device.id)
    assert page["first"] == older[0]
    assert len(page["commands"]) == 100 + RESPONSE_DAYS_KEEP + 1
    assert page["commands"][:2] == [20, 20] and page["missed"][99] == 2 and page["usual"][0] == 300.0
    assert page["commands"][-2:] == [10, 4]
    assert page["window"]["commands"] == 64, "the seven days are the last seven"
    network = coord.network_response("z2m", [device.id])
    assert network["first"] == older[0]


async def test_older_days_are_held_to_the_history_setting_and_leave_with_the_device(hass: HomeAssistant):
    coord, device, record, today = await _with_days(hass, 3)
    keep = int(coord.retention_days)
    rows = [[day, None, 1, 0, 0] for day in _dates(keep + 20, today)]
    coord.data[DATA_RESPONSE_OLDER] = {device.id: rows, "gone": rows[-3:]}
    coord.response_older_fold()
    held = coord.data[DATA_RESPONSE_OLDER]
    assert list(held) == [device.id]
    assert held[device.id][0][0] == (today - timedelta(days=keep)).isoformat()
    assert coord.response_page(device.id)["first"] >= held[device.id][0][0]
    trim_devices(coord.data, {device.id})
    assert coord.data[DATA_RESPONSE_OLDER] == {}


async def test_older_days_go_to_the_history_file_and_come_back(hass: HomeAssistant):
    coord, device, record, today = await _with_days(hass, 3)
    older = {device.id: [["2026-06-01", 210.5, 12, 1, 0]]}
    coord.data[DATA_RESPONSE_OLDER] = older
    view, part = split(coord.data)
    assert DATA_RESPONSE_OLDER not in view, "the main file, written all day, never holds them"
    assert part[DATA_RESPONSE_OLDER] == older
    assert check_payload({"generation": 1, **part}) is None
    loaded = copy.deepcopy(view)
    join(loaded, {"generation": 1, **copy.deepcopy(part)})
    assert loaded[DATA_RESPONSE_OLDER] == older


@pytest.mark.parametrize("junk", [
    [], "x", {"d": None}, {"d": [["2026-06-01"]]}, {"d": [["June", 1.0, 1, 0, 0]]}, {"d": [["2026-06-01", float("nan"), 1, 0, 0]]},
    {"d": [["2026-06-01", 1.0, -1, 0, 0]]}, {"d": [["2026-06-01", 1.0, True, 0, 0]]},
])
async def test_damaged_older_days_are_found_and_never_stop_a_page(hass: HomeAssistant, junk):
    assert not older_ok(junk) and check_storage({DATA_RESPONSE_OLDER: junk})
    coord, device, record, today = await _with_days(hass, RESPONSE_DAYS_KEEP)
    coord.data[DATA_RESPONSE_OLDER] = {device.id: junk["d"]} if isinstance(junk, dict) else junk
    assert coord.response_page(device.id)["commands"][-1] == 4
    coord.response_fold(record, today.isoformat(), device.id)
    assert older_ok(coord.data[DATA_RESPONSE_OLDER])
    coord.data[DATA_RESPONSE_OLDER] = junk
    coord.response_older_fold()
