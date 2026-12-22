# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_adapter_card.py, Version: 0.32.6 (2026-12-22)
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
from custom_components.device_sentinel.wifi_adapter_card import ADAPTER_CARD_SECONDS, adapter_case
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
    assert adapter_case(None, False) == (None, None)
    assert adapter_case([ETHERNET], False) == ("no_adapter", None)
    assert adapter_case([ETHERNET], True) == ("no_adapter", None)
    assert adapter_case([ETHERNET, BUILT_IN_OFF], False, scan_heard=False) == ("off", "wlo1")
    assert adapter_case([USB_ON], False) == ("not_connected", "wlx00c0ca123456")
    assert adapter_case([USB_CONNECTED], False) == ("no_network", "wlx00c0ca123456")
    assert adapter_case([USB_CONNECTED], True) == (None, "wlx00c0ca123456")
    assert adapter_case([USB_ON], True) == (None, "wlx00c0ca123456")
    # On but joined to nothing, its scan hearing nothing it can trust.
    assert adapter_case([USB_ON], True, scan_heard=False) == ("not_connected", "wlx00c0ca123456")
    assert adapter_case([USB_CONNECTED], True, scan_heard=False) == (None, "wlx00c0ca123456")


def test_walters_server_is_asked():
    """Networks chosen and the adapter not set up: the old line never
    asked."""
    assert adapter_case([ETHERNET, BUILT_IN_OFF], True, scan_heard=False) == ("off", "wlo1")


def test_an_unconnected_adapter_that_hears_is_in_use():
    """The Supervisor's word for it is the same when the server's own
    network is down: nobody is asked to set up a working adapter."""
    assert adapter_case([ETHERNET, BUILT_IN_OFF], True, scan_heard=True) == (None, "wlo1")
    assert adapter_case([ETHERNET, BUILT_IN_OFF], False, scan_heard=True) == ("no_network", "wlo1")


def test_nothing_is_asked_before_the_scan_is_known():
    assert adapter_case([ETHERNET, BUILT_IN_OFF], True, scan_heard=None) == (None, "wlo1")
    assert adapter_case([ETHERNET, BUILT_IN_OFF], False, scan_heard=None) == (None, "wlo1")
    assert adapter_case([USB_ON], True, scan_heard=None) == (None, "wlx00c0ca123456")


def test_an_enabled_field_left_out_is_not_off():
    row = {"interface": "wlan0", "type": "wireless", "connected": True}
    assert adapter_case([row], True) == (None, "wlan0")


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
    assert reply["success"] and reply["result"] == {"folded": True}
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
    assert reply["success"] and reply["result"] == {"folded": True}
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
