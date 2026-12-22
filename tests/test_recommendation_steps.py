# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_recommendation_steps.py, Version: 0.32.5 (2026-12-21)

"""A new install's recommendations in steps (rule REC-16).

A new house gets its setup recommendations a step at a time over its
first two weeks: switched-off sensors on day 1, exclusions from day 3,
power from day 7 and the rest on day 14, each step waiting for the ones
before it to be finished or skipped. Acknowledging a step skips it.
"Show all recommendations" opens them all. A problem is never held back,
and a house that ran before the steps existed sees everything.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import DATA_DEVICES, DATA_RECOMMENDATION_STEPS, STORAGE_KEY
from custom_components.device_sentinel.recommendation_steps import step_of_card, step_of_line

from .helpers import register_device, setup_entry

INTEGRATION = er.RegistryEntryDisabler.INTEGRATION


def _battery_off(hass: HomeAssistant, uid: str, name: str):
    device, (entity_id,) = register_device(hass, uid, name=name)
    registry = er.async_get(hass)
    registry.async_update_entity(entity_id, original_device_class="battery", disabled_by=INTEGRATION)
    registry.async_update_entity(entity_id, unit_of_measurement="%")
    return device


async def _house(hass: HomeAssistant):
    for index in range(2):
        _battery_off(hass, f"door{index}", f"Door {index}")
    register_device(hass, "lamp", name="Lamp Hall")
    entry = await setup_entry(hass)
    coord = entry.runtime_data
    coord._rebuild_registry_view()
    return coord


def _tab(coord, day: int = 1):
    """The tab as on a given day of the steps."""
    lines = coord.recommendation_lines()
    cards = coord.device_recommendations()
    now = dt_util.utcnow() + timedelta(days=day - 1)
    steps = coord.mark_held(lines, cards, now)
    return steps, lines, cards


def _held(lines, cards) -> set[str]:
    return {card["kind"] for card in cards if card["held"]} | {line["key"] for line in lines if line["held"]}


def _shown(lines, cards) -> set[str]:
    return {card["kind"] for card in cards if not card["held"]} | {line["key"] for line in lines if not line["held"]}


def test_each_card_and_line_has_its_step():
    assert step_of_card("battery_off") == 1 and step_of_card("signal_off") == 1
    # Step 2 asks on the Networks tab, with no line of its own (rule DASH-23).
    assert step_of_line("wifi_network") is None
    assert step_of_line("offer:alexa_media") == 3 and step_of_line("router:fritz") == 3
    assert step_of_card("power") == 4 and step_of_card("other_power") == 4
    assert {step_of_card(kind) for kind in ("type", "mixed_types", "area", "names")} == {5}
    # A problem is never held back.
    for kind in ("shared_address", "restart_cached", "restart_live", "firmware",
                 "never_reported", "slow"):
        assert step_of_card(kind) is None, kind
    for key in ("target:notify.phone", "no_target", "links", "muted:freeze"):
        assert step_of_line(key) is None, key


@pytest.mark.recommendation_steps
async def test_a_new_house_starts_on_step_one(hass: HomeAssistant):
    coord = await _house(hass)
    assert coord.data[DATA_RECOMMENDATION_STEPS]["from"] is not None
    steps, lines, cards = _tab(coord)
    assert steps["day"] == 1 and steps["shown"] is True
    assert "battery_off" in _shown(lines, cards)
    held = _held(lines, cards)
    assert held and held <= {"power", "other_power", "type", "mixed_types", "area", "names"}
    # Step 2 opens on day 1 too, once step 1 is done.
    assert [step["open"] for step in steps["steps"]] == [True, False, False, False, False]
    assert steps["steps"][0]["current"] is True and steps["steps"][0]["left"] == 1


@pytest.mark.recommendation_steps
async def test_a_problem_is_shown_on_day_one(hass: HomeAssistant):
    coord = await _house(hass)
    steps, lines, cards = _tab(coord)
    for line in lines:
        if step_of_line(line["key"]) is None:
            assert line["held"] is False, line["key"]
    for card in cards:
        if step_of_card(card["kind"]) is None:
            assert card["held"] is False, card["kind"]


@pytest.mark.recommendation_steps
async def test_a_step_waits_for_the_ones_before_it(hass: HomeAssistant):
    coord = await _house(hass)
    # Day 7, step 1 not done: power still waits.
    steps, lines, cards = _tab(coord, day=7)
    assert "power" in _held(lines, cards)
    assert [step["open"] for step in steps["steps"]][:4] == [True, False, False, False]
    # Step 1 done by acknowledging its card's rows: step 4 opens on day 7.
    for card in cards:
        if card["kind"] == "battery_off":
            for row in card["devices"]:
                coord.set_recommendation_ack(True, kind="battery_off", device_id=row["device_id"])
    steps, lines, cards = _tab(coord, day=7)
    assert "power" in _shown(lines, cards)
    assert steps["steps"][0]["finished"] is True and steps["steps"][0]["skipped"] is False
    # Step 5 waits for day 14.
    assert {"type", "area"} & _held(lines, cards)


@pytest.mark.recommendation_steps
async def test_every_step_opens_on_the_last_day(hass: HomeAssistant):
    coord = await _house(hass)
    steps, lines, cards = _tab(coord, day=14)
    assert _held(lines, cards) == set()
    assert all(step["open"] for step in steps["steps"])
    steps, _lines, _cards = _tab(coord, day=15)
    assert steps["shown"] is False


@pytest.mark.recommendation_steps
async def test_skipping_a_step_acknowledges_its_cards(hass: HomeAssistant):
    coord = await _house(hass)
    coord.set_recommendation_step_ack(1, True)
    steps, lines, cards = _tab(coord)
    battery = next(card for card in cards if card["kind"] == "battery_off")
    assert battery["card_acknowledged"] is True and battery["held"] is False
    assert steps["steps"][0]["skipped"] is True and steps["steps"][0]["finished"] is True
    assert coord.data[DATA_RECOMMENDATION_STEPS]["skipped"] == [1]
    # Unticking takes them back.
    coord.set_recommendation_step_ack(1, False)
    steps, lines, cards = _tab(coord)
    battery = next(card for card in cards if card["kind"] == "battery_off")
    assert battery["card_acknowledged"] is False
    assert steps["steps"][0]["skipped"] is False and steps["steps"][0]["finished"] is False


@pytest.mark.recommendation_steps
async def test_a_step_once_open_stays_open(hass: HomeAssistant):
    coord = await _house(hass)
    coord.set_recommendation_step_ack(1, True)
    lines, cards = coord.recommendation_lines(), coord.device_recommendations()
    coord.advance_recommendation_steps(lines, cards)
    await hass.async_block_till_done()
    assert coord.data[DATA_RECOMMENDATION_STEPS]["reached"] == 2
    # Taking the skip back leaves step 2 open.
    coord.set_recommendation_step_ack(1, False)
    steps, _lines, _cards = _tab(coord)
    assert steps["steps"][1]["open"] is True


@pytest.mark.recommendation_steps
async def test_show_all_opens_every_step(hass: HomeAssistant):
    coord = await _house(hass)
    coord.set_recommendation_steps_all(True)
    steps, lines, cards = _tab(coord)
    assert _held(lines, cards) == set()
    assert steps["all"] is True and steps["shown"] is False
    coord.set_recommendation_steps_all(False)
    steps, lines, cards = _tab(coord)
    assert _held(lines, cards)


@pytest.mark.recommendation_steps
async def test_the_brief_waits_for_the_step_too(hass: HomeAssistant):
    coord = await _house(hass)
    words = "\n".join(coord._recommendations_section())
    assert "Power Not Set" not in words
    assert "Battery" in words
    coord.set_recommendation_steps_all(True)
    words = "\n".join(coord._recommendations_section())
    assert "Power Not Set" in words


async def test_a_house_from_before_the_steps_sees_everything(hass: HomeAssistant):
    coord = await _house(hass)
    assert coord.data[DATA_RECOMMENDATION_STEPS]["from"] is None
    steps, lines, cards = _tab(coord)
    assert steps is None
    assert _held(lines, cards) == set()
    with pytest.raises(ValueError):
        coord.set_recommendation_steps_all(True)


@pytest.mark.recommendation_steps
async def test_a_house_that_ran_before_gets_no_steps(hass: HomeAssistant, hass_storage):
    """A house already running, upgraded, starts with no steps even as
    a new install would get them."""
    hass_storage[STORAGE_KEY] = {"version": 1, "key": STORAGE_KEY,
                                 "data": {DATA_DEVICES: {}, "setup_count": 40}}
    coord = await _house(hass)
    assert coord.data[DATA_RECOMMENDATION_STEPS]["from"] is None
    steps, lines, cards = _tab(coord)
    assert steps is None and _held(lines, cards) == set()


@pytest.mark.recommendation_steps
async def test_a_damaged_record_means_no_steps(hass: HomeAssistant):
    coord = await _house(hass)
    coord.data[DATA_RECOMMENDATION_STEPS] = {"from": 12, "all": "yes", "skipped": "1", "reached": True}
    steps, lines, cards = _tab(coord)
    assert steps is None and _held(lines, cards) == set()
    coord.data[DATA_RECOMMENDATION_STEPS] = ["not", "a", "record"]
    assert _tab(coord)[0] is None


@pytest.mark.recommendation_steps
async def test_the_tab_carries_the_steps(hass: HomeAssistant, hass_ws_client):
    await _house(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "device_sentinel/recommendations"})
    reply = await client.receive_json()
    assert reply["success"], reply
    result = reply["result"]
    assert result["steps"]["day"] == 1 and len(result["steps"]["steps"]) == 5
    assert any(card["held"] for card in result["devices"])
    await client.send_json({"id": 2, "type": "device_sentinel/recommendation_ack", "on": True, "step": 1})
    assert (await client.receive_json())["success"]
    await client.send_json({"id": 3, "type": "device_sentinel/recommendation_steps", "all": True})
    assert (await client.receive_json())["success"]
    await client.send_json({"id": 4, "type": "device_sentinel/recommendations"})
    result = (await client.receive_json())["result"]
    assert result["steps"]["all"] is True
    assert not any(card["held"] for card in result["devices"])
