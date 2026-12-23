# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_adapter_card.py, Version: 0.32.7 (2026-12-23)
"""The Wi-Fi adapter card at the top of the Networks tab (rule DASH-23).

Walter MacVane's house: his server's adapter not connected to
a network and his networks chosen, a power cut took 15 of his 17 Wi-Fi
devices off his router together, and Device Sentinel, judging from the
router alone, called it a Wi-Fi outage. Nothing had told him the
adapter was not set up: the old line asked only where no network was
chosen.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    CONF_WIFI_NETWORKS,
    DATA_RECOMMENDATION_STEPS,
    DATA_WIFI_ADAPTER_CARD,
)
from custom_components.device_sentinel.normalise import SCALARS
from custom_components.device_sentinel.recommendation_steps import new_steps_record
from custom_components.device_sentinel.wifi_adapter_card import (
    ADAPTER_CARD_SECONDS,
    UNCONNECTED_ASK_SECONDS,
    adapter_cases,
    joined_network,
    server_connections,
)
from tests.helpers import setup_coordinator
from tests.supervisor_helpers import no_supervisor, use_supervisor
from tests.test_wifi_adapters import BUILT_IN_OFF, ETHERNET, IOT, USB_CONNECTED, FakeSupervisor

USB_ON = {**USB_CONNECTED, "connected": False, "wifi": None}


async def _swept(coord) -> None:
    """The minute's Wi-Fi sweep and the hourly channel scan, as a minute
    after a restart: before them the card asks nothing."""
    await coord.async_sweep_wifi()
    coord._air_next = 0.0
    await coord.async_sweep_air(now=dt_util.utcnow().timestamp())
    coord._adapter_card_read_at = None


def test_each_case_from_the_interfaces():
    usb, wlo = "wlx00c0ca123456", "wlo1"
    assert adapter_cases(None, []) == ([], None)
    assert adapter_cases([ETHERNET], []) == (["no_adapter"], None)
    assert adapter_cases([ETHERNET], [IOT]) == (["no_adapter"], None)
    # Not connected and hearing nothing: connecting is the one question.
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [], scan_heard=False) == (["off"], wlo)
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [IOT], scan_heard=False) == (["off"], wlo)
    assert adapter_cases([USB_ON], [IOT], scan_heard=False) == (["not_connected"], usb)
    # Connected: a network is chosen, or asked for, and it is the same one.
    assert adapter_cases([USB_CONNECTED], []) == (["no_network"], usb)
    assert adapter_cases([USB_CONNECTED], [IOT]) == ([], usb)
    assert adapter_cases([USB_CONNECTED], [IOT], scan_heard=False) == ([], usb)
    assert adapter_cases([USB_CONNECTED], ["Other"]) == (["other_network"], usb)


def test_a_new_house_is_asked_to_connect_then_to_choose():
    """Most new servers: an adapter with no connection that hears
    networks. Asked only to choose one, a person never learns to connect
    it."""
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [], scan_heard=True) == (["unconnected", "no_network"], "wlo1")


def test_with_networks_chosen_a_lost_connection_is_asked_about_after_an_hour():
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [IOT], scan_heard=True) == ([], "wlo1")
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [IOT], scan_heard=True, long_unconnected=True) == (["unconnected"], "wlo1")


def test_nothing_is_asked_before_the_scan_is_known():
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [IOT], scan_heard=None, long_unconnected=True) == ([], "wlo1")
    assert adapter_cases([ETHERNET, BUILT_IN_OFF], [], scan_heard=None) == ([], "wlo1")
    assert adapter_cases([USB_ON], [IOT], scan_heard=None) == ([], "wlx00c0ca123456")


def test_a_field_left_out_is_not_a_lost_connection():
    assert adapter_cases([{"interface": "wlan0", "type": "wireless", "connected": True}], [IOT]) == ([], "wlan0")
    assert adapter_cases([{"interface": "wlan0", "type": "wireless"}], [IOT]) == ([], "wlan0")


async def test_the_card_on_a_house_with_networks_chosen(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    card = await coord.async_adapter_card()
    assert card["case"] == "off" and card["adapter"] == "wlo1" and card["declined"] is False
    assert card["wiki"].endswith("/wiki/WiFi#no-wi-fi-adapter")
    assert coord.adapter_card_open is True


async def test_no_card_without_a_supervisor(hass: HomeAssistant):
    no_supervisor(hass)
    coord = await setup_coordinator(hass)
    assert await coord.async_adapter_card() is None
    assert coord.adapter_card_open is False


async def test_no_card_when_the_supervisor_does_not_answer(hass: HomeAssistant):
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    fake.fail = True
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass)
    assert await coord.async_adapter_card() is None


async def test_no_card_once_the_adapter_is_in_use(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, USB_CONNECTED]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    assert await coord.async_adapter_card() is None


async def test_no_folds_the_card_and_is_kept(hass: HomeAssistant):
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass)
    await _swept(coord)
    await coord.async_adapter_card()
    assert coord.adapter_card_no() is True
    assert coord.adapter_card_open is False
    assert coord.data[DATA_WIFI_ADAPTER_CARD]["case"] == "off"
    # As after a restart: read again from storage, the No still holds.
    coord._adapter_card_seen = None
    coord._adapter_card_read_at = None
    card = await coord.async_adapter_card()
    assert card["declined"] is True and coord.adapter_card_open is False


async def test_the_no_ends_when_the_adapter_is_used_and_a_later_stop_asks_again(hass: HomeAssistant):
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    await coord.async_adapter_card()
    coord.adapter_card_no()
    fake.rows = [ETHERNET, USB_CONNECTED]
    await coord.async_sweep_wifi()
    coord._adapter_card_read_at = None
    assert await coord.async_adapter_card() is None
    assert DATA_WIFI_ADAPTER_CARD not in coord.data
    fake.rows = [ETHERNET, BUILT_IN_OFF]
    await coord.async_sweep_wifi()
    coord._adapter_card_read_at = None
    card = await coord.async_adapter_card()
    assert card["case"] == "off" and card["declined"] is False


async def test_no_without_a_question_does_nothing(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, USB_CONNECTED]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await coord.async_adapter_card()
    assert coord.adapter_card_no() is False
    assert DATA_WIFI_ADAPTER_CARD not in coord.data


async def test_the_supervisor_is_asked_at_most_every_30_seconds(hass: HomeAssistant):
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass)
    first = await coord.async_adapter_card(now=1_800_000_000.0)
    fake.rows = [ETHERNET, USB_CONNECTED]
    again = await coord.async_adapter_card(now=1_800_000_000.0 + ADAPTER_CARD_SECONDS - 1)
    assert again == first
    later = await coord.async_adapter_card(now=1_800_000_000.0 + ADAPTER_CARD_SECONDS)
    assert later["case"] == "no_network"


async def test_a_new_house_goes_from_connect_to_choose_to_done(hass: HomeAssistant, hass_ws_client):
    """The whole path as a person takes it, on an adapter that hears
    networks before it is connected."""
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass)
    coord._air_why = "ok"
    card = await _card(coord)
    assert (card["case"], card["step"]) == ("unconnected", 1)
    fake.rows = [ETHERNET, {**USB_CONNECTED, "interface": "wlo1"}]
    card = await _card(coord)
    assert (card["case"], card["step"]) == ("no_network", 2)
    hass.config_entries.async_update_entry(coord.entry, options={**coord.entry.options, CONF_WIFI_NETWORKS: [IOT]})
    await hass.async_block_till_done()
    coord = coord.entry.runtime_data
    assert await _card(coord) is None


async def test_a_no_to_connecting_goes_on_to_choosing(hass: HomeAssistant, hass_ws_client):
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass)
    coord._air_why = "ok"
    client = await hass_ws_client(hass)
    await _card(coord)
    await client.send_json({"id": 1, "type": "device_sentinel/wifi_adapter_no"})
    said = (await client.receive_json())["result"]
    assert said["card"]["case"] == "no_network" and said["card"]["declined"] is False
    await client.send_json({"id": 2, "type": "device_sentinel/wifi_adapter_no"})
    said = (await client.receive_json())["result"]
    assert said["card"]["declined"] is True and coord.adapter_card_open is False
    assert set(coord.data[DATA_WIFI_ADAPTER_CARD]["noes"]) == {"connect", "choose"}


async def test_a_lost_connection_is_asked_about_after_an_hour_of_sweeps(hass: HomeAssistant, freezer):
    """A router's restart is a minute or two; Walter's was hours."""
    fake = FakeSupervisor([ETHERNET, USB_CONNECTED])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await coord.async_sweep_wifi()
    assert coord._wifi_unconnected_since is None
    fake.rows = [ETHERNET, {**USB_CONNECTED, "connected": False, "enabled": False, "wifi": None}]
    await coord.async_sweep_wifi()
    coord._wifi_unusable_since = None
    coord._wifi_scan_interface = "wlx00c0ca123456"
    type(coord).wifi_scan_configured, kept = property(lambda self: True), type(coord).wifi_scan_configured
    try:
        freezer.tick(UNCONNECTED_ASK_SECONDS - 60)
        assert await _card(coord) is None
        freezer.tick(60)
        assert (await _card(coord))["case"] == "unconnected"
    finally:
        type(coord).wifi_scan_configured = kept
    fake.rows = [ETHERNET, USB_CONNECTED]
    await coord.async_sweep_wifi()
    assert coord._wifi_unconnected_since is None and await _card(coord) is None


async def test_a_no_kept_by_an_earlier_release_still_answers(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass)
    await _swept(coord)
    coord.data[DATA_WIFI_ADAPTER_CARD] = {"case": "off", "no_at": "2026-12-22T10:00:00+00:00"}
    assert (await _card(coord))["declined"] is True
    # And what this release keeps can be read by the one before.
    coord._keep_adapter_card_noes({"connect": "2026-12-23T10:00:00+00:00"}, "unconnected")
    record = coord.data[DATA_WIFI_ADAPTER_CARD]
    assert record["case"] == "unconnected" and record["no_at"] == "2026-12-23T10:00:00+00:00"


async def test_a_damaged_no_is_no_answer(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass)
    await _swept(coord)
    for damaged in ([], "x", {}, {"case": 7, "no_at": 5}, {"case": "off", "no_at": None}, {"noes": {"connect": 4, 9: "x"}},
                    {"noes": [1]}, {"case": ["off"], "no_at": "x"}):
        coord.data[DATA_WIFI_ADAPTER_CARD] = damaged
        assert (await _card(coord))["declined"] is False, damaged


def test_the_kept_no_is_a_known_storage_key():
    assert DATA_WIFI_ADAPTER_CARD in SCALARS


async def test_the_networks_tab_carries_the_card_and_no_folds_it(hass: HomeAssistant, hass_ws_client):
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "device_sentinel/networks"})
    reply = await client.receive_json()
    assert reply["success"], reply
    assert reply["result"]["adapter_card"]["case"] == "off"
    await client.send_json({"id": 2, "type": "device_sentinel/wifi_adapter_no"})
    reply = await client.receive_json()
    assert reply["success"] and reply["result"]["folded"] is True
    await client.send_json({"id": 3, "type": "device_sentinel/networks"})
    reply = await client.receive_json()
    assert reply["result"]["adapter_card"]["declined"] is True


async def test_the_second_step_waits_on_the_card(hass: HomeAssistant):
    """A new install's step 2 is left while the card asks, and a No
    answers it (rule REC-16)."""
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass)
    coord.data[DATA_RECOMMENDATION_STEPS] = new_steps_record(dt_util.utcnow())
    await _swept(coord)
    await coord.async_adapter_card()
    state = coord._steps_state([], [])
    assert state["members"][2] == 1 and state["left"][2] == 1
    coord.adapter_card_no()
    state = coord._steps_state([], [])
    assert state["left"][2] == 0


async def test_a_no_pressed_after_a_restart_is_kept(hass: HomeAssistant, hass_ws_client):
    """The page was drawn before Home Assistant restarted: the card is
    read again before the No is kept."""
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass)
    await _swept(coord)
    # As in a fresh run of Home Assistant: the card not read yet.
    coord._adapter_card_seen = None
    coord._adapter_card_read_at = None
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "device_sentinel/wifi_adapter_no"})
    reply = await client.receive_json()
    assert reply["success"] and reply["result"]["folded"] is True
    assert coord.data[DATA_WIFI_ADAPTER_CARD]["case"] == "off"


async def test_an_adapter_on_is_not_asked_before_the_first_sweep(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, USB_ON]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    coord._wifi_scan_interface = None
    coord._wifi_unusable_since = None
    assert await coord.async_adapter_card() is None
    # A sweep that could not hear anything it can judge: now it asks.
    coord._wifi_scan_interface = "wlx00c0ca123456"
    coord._wifi_unusable_since = 1_800_000_000.0
    coord._wifi_adapter_usable = False
    coord._adapter_card_read_at = None
    card = await coord.async_adapter_card()
    assert card["case"] == "not_connected"


async def test_a_supervisor_that_hangs_is_not_waited_on(hass: HomeAssistant, monkeypatch):
    """The reports and the midnight fold read the card first: a hung
    Supervisor costs them the time limit, never more."""
    import asyncio

    from custom_components.device_sentinel import wifi_adapter_card as card_module

    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass)
    before = await coord.async_adapter_card()

    async def _hang(*_args, **_kwargs):
        await asyncio.sleep(60)

    monkeypatch.setattr(card_module, "ADAPTER_CARD_TIMEOUT", 0.05)
    monkeypatch.setattr(card_module, "read_interfaces_why", _hang)
    coord._adapter_card_read_at = None
    assert await coord.async_adapter_card() == before


async def test_the_download_says_what_the_card_asked(hass: HomeAssistant):
    from custom_components.device_sentinel.diagnostics import _adapter_card

    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    await coord.async_adapter_card()
    coord.adapter_card_no()
    found = _adapter_card(coord)
    assert found["case"] == "off" and found["adapter"] == "wlo1" and found["declined"] is True
    assert found["kept"]["case"] == "off"
    assert IOT not in str(found)


async def test_a_no_is_kept_through_the_minute_after_a_restart(hass: HomeAssistant):
    """Before the first sweep nothing is known: the card asks nothing,
    and a No given before the restart is not wiped."""
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    await coord.async_adapter_card()
    assert coord.adapter_card_no() is True
    # As after a restart: the sweep's state is gone, the No is stored.
    coord._wifi_scan_interface = None
    coord._wifi_unusable_since = None
    coord._adapter_card_seen = None
    coord._adapter_card_read_at = None
    assert await coord.async_adapter_card() is None
    assert coord.data[DATA_WIFI_ADAPTER_CARD]["case"] == "off"
    await coord.async_sweep_wifi()
    coord._adapter_card_read_at = None
    card = await coord.async_adapter_card()
    assert card["case"] == "off" and card["declined"] is True


async def test_the_servers_own_network_going_down_asks_nothing(hass: HomeAssistant):
    """The adapter loses its connection with the network it was joined
    to, and hears the neighbours: no question, and a No is not needed."""
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    fake.hears_unconnected = True
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    assert await coord.async_adapter_card() is None
    assert coord.adapter_card_open is False


# ------------------- connected to a network that is not chosen

HOUSE = "House-Main"
ON_HOUSE = {**USB_CONNECTED, "wifi": {"ssid": HOUSE, "signal": 70}}


async def _card(coord):
    coord._adapter_card_read_at = None
    return await coord.async_adapter_card()


async def test_connected_to_a_network_that_is_not_chosen_is_asked(hass: HomeAssistant):
    """Walter's server was connected to his main network while his IoT
    network was the one his devices use, and nothing said so."""
    use_supervisor(hass, FakeSupervisor([ETHERNET, ON_HOUSE]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    card = await _card(coord)
    assert card["case"] == "other_network" and card["declined"] is False
    assert (card["joined"], card["chosen"]) == (HOUSE, [IOT])
    assert coord.adapter_card_open is True


async def test_any_chosen_network_is_a_match(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, ON_HOUSE]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT, HOUSE]})
    assert await _card(coord) is None


async def test_no_network_chosen_is_asked_first(hass: HomeAssistant):
    use_supervisor(hass, FakeSupervisor([ETHERNET, ON_HOUSE]))
    coord = await setup_coordinator(hass)
    assert (await _card(coord))["case"] == "no_network"


async def test_a_no_to_the_match_outlasts_a_router_restart(hass: HomeAssistant):
    """The adapter is off its network for a minute each night: the No
    stays, and ends only once the two match."""
    fake = FakeSupervisor([ETHERNET, ON_HOUSE])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    await _card(coord)
    assert coord.adapter_card_no() is True
    fake.rows = [ETHERNET, {**ON_HOUSE, "connected": False, "wifi": None}]
    assert (await _card(coord) or {}).get("case") != "other_network"
    fake.rows = [ETHERNET, ON_HOUSE]
    card = await _card(coord)
    assert card["case"] == "other_network" and card["declined"] is True
    fake.rows = [ETHERNET, USB_CONNECTED]
    assert await _card(coord) is None
    assert DATA_WIFI_ADAPTER_CARD not in coord.data
    fake.rows = [ETHERNET, ON_HOUSE]
    assert (await _card(coord))["declined"] is False


async def test_a_no_to_one_question_does_not_answer_the_other(hass: HomeAssistant):
    """A No to setting the adapter up, then set up on another network:
    asked. A No to that, then the adapter hears nothing: asked."""
    fake = FakeSupervisor([ETHERNET, BUILT_IN_OFF])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    assert (await _card(coord))["case"] == "off"
    coord.adapter_card_no()
    fake.rows = [ETHERNET, {**ON_HOUSE, "interface": "wlo1"}]
    card = await _card(coord)
    assert card["case"] == "other_network" and card["declined"] is False
    coord.adapter_card_no()
    fake.rows = [ETHERNET, BUILT_IN_OFF]
    await _swept(coord)
    card = await _card(coord)
    assert card["case"] == "off" and card["declined"] is False


async def test_the_download_never_names_the_networks_of_the_card(hass: HomeAssistant):
    import json

    from custom_components.device_sentinel.diagnostics import _adapter_card

    use_supervisor(hass, FakeSupervisor([ETHERNET, ON_HOUSE]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _card(coord)
    said = _adapter_card(coord)
    assert said["case"] == "other_network"
    assert HOUSE not in json.dumps(said) and IOT not in json.dumps(said)


def test_a_damaged_row_names_no_network():
    for wifi in (None, "x", {}, {"ssid": None}, {"ssid": ""}, {"ssid": 7}):
        assert joined_network([{**ON_HOUSE, "wifi": wifi}], ON_HOUSE["interface"]) is None
    assert joined_network(["x", None, ETHERNET], "enp2s0") is None
    assert joined_network(None, "wlo1") is None


async def test_the_wifi_page_says_the_two_match(hass: HomeAssistant):
    """Setup's last word: the server is connected to a chosen network.
    Nothing is said while it is on another, or on none."""
    fake = FakeSupervisor([ETHERNET, USB_CONNECTED])
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await coord.async_sweep_wifi()
    assert coord._network_wifi([])["joined"] == IOT
    for row in (ON_HOUSE, {**USB_CONNECTED, "connected": False, "enabled": False, "wifi": None}):
        fake.rows = [ETHERNET, row]
        await coord.async_sweep_wifi()
        assert coord._network_wifi([])["joined"] is None


async def test_the_wifi_page_lists_each_adapter_and_each_chosen_network(hass: HomeAssistant, hass_ws_client):
    wired = {**ETHERNET, "ipv4": {"address": ["192.168.1.5/24"]}}
    use_supervisor(hass, FakeSupervisor([wired, BUILT_IN_OFF, {**USB_CONNECTED, "ipv4": {"address": ["192.168.1.6/24"]}}]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT, "Never-Heard"]})
    await coord.async_sweep_wifi()
    chosen = coord._chosen_networks()
    assert [(row["name"], row["joined"], row["heard"]) for row in chosen] == [(IOT, True, True), ("Never-Heard", False, False)]
    assert chosen[1]["missing_since"] is not None and chosen[1]["signal"] is None and chosen[1]["access_points"] == 0
    links = await coord.async_server_connections()
    assert [(row["adapter"], row["type"], row["connected"], row["network"], row["signal"], row["addresses"]) for row in links] == [
        ("enp2s0", "Wired", True, None, None, ["192.168.1.5"]),
        ("wlo1", "Wi-Fi", False, None, None, []),
        ("wlx00c0ca123456", "Wi-Fi", True, IOT, 80, ["192.168.1.6"]),
    ]


def test_damaged_adapters_are_skipped_or_left_blank():
    rows = [None, "x", {}, {"interface": 5}, {"interface": "a", "type": ["x"], "connected": True, "wifi": "x", "ipv4": {"address": "x"}},
            {"interface": "b", "type": "wireless", "connected": True, "wifi": {"ssid": 5, "signal": True}, "ipv4": {"address": [None]}}]
    found = server_connections(rows)
    assert [(row["adapter"], row["type"], row["network"], row["signal"]) for row in found] == [
        ("a", "Other", None, None), ("b", "Wi-Fi", None, None)]
    assert server_connections(None) == []


async def test_no_answer_from_the_supervisor_leaves_the_page(hass: HomeAssistant):
    fake = FakeSupervisor([ETHERNET])
    fake.fail = True
    use_supervisor(hass, fake)
    coord = await setup_coordinator(hass)
    assert await coord.async_server_connections() == []
    assert coord._chosen_networks() == []


async def test_no_step_is_named_on_a_house_already_set_up(hass: HomeAssistant):
    """With its network chosen, connecting again is one thing to do."""
    use_supervisor(hass, FakeSupervisor([ETHERNET, BUILT_IN_OFF]))
    coord = await setup_coordinator(hass, {CONF_WIFI_NETWORKS: [IOT]})
    await _swept(coord)
    card = await _card(coord)
    assert (card["case"], card["step"]) == ("off", None)
    use_supervisor(hass, FakeSupervisor([ETHERNET, ON_HOUSE]))
    assert (await _card(coord))["step"] is None
