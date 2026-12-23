# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_scan.py, Version: 0.32.7 (2026-12-22)

"""WiFi detection read from the host's own radio (rule UP-12).

The numbers are measured: a full night of scans on a two-satellite
mesh, roughly two hundred sweeps at three-minute intervals, missed the
near satellite in one sweep, the far one in fifty-nine, and both in
none. The one real event was the nightly router reboot, thirty
seconds, confirmed by the host's own association dropping and
returning.

That is why the rule is "any access point broadcasting the name"
rather than a signal threshold, and why the confirmation delay
defaults to sixty seconds.
"""

from __future__ import annotations

from datetime import timedelta
import json
from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.core import Event, HomeAssistant, State
from homeassistant.util import dt as dt_util

from custom_components.device_sentinel.const import (
    CONF_WIFI_CONFIRM_SECONDS,
    CONF_WIFI_NETWORKS,
)
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

from tests.helpers import setup_coordinator
from tests.supervisor_helpers import use_supervisor

IOT = "Harbor-IoT"
HOUSE = "Harbor"

# The two satellites of the reference mesh, near and far, with the
# signal figures the host actually read.
NEAR = {"mac": "5E:E9:31:5C:CE:3E", "ssid": IOT, "signal": 77,
        "frequency": 2422, "mode": "infrastructure"}
FAR = {"mac": "5E:E9:31:5C:CE:56", "ssid": IOT, "signal": 37,
       "frequency": 2422, "mode": "infrastructure"}
OTHER = {"mac": "5E:E9:31:2C:CE:3E", "ssid": HOUSE, "signal": 75,
         "frequency": 2422, "mode": "infrastructure"}


class FakeSupervisor:
    """The Supervisor, answering the two endpoints this reads.

    A fake rather than a mock: the shapes are copied from real
    captures, including that an interface carries no `wifi` block
    while it is disconnected.
    """

    connected: bool | None = None
    # The network the adapter is connected to. Not the one watched: a
    # network the adapter is connected to is never missing (rule UP-12).
    joined = HOUSE

    def __init__(self, wireless: bool = True) -> None:
        self.points: list[dict[str, Any]] = [NEAR, FAR, OTHER]
        self.wireless = wireless
        # False is what the Supervisor says of an adapter not connected
        # to a network, for whatever reason. A radio really switched off
        # hears nothing; one that only lost its network hears the rest.
        self.enabled = True
        self.hears_unconnected = False
        self.scan_fails = False
        self.fail = False
        self.scans = 0

    async def send_command(self, path: str, method: str = "get") -> dict:
        if self.fail:
            raise RuntimeError("supervisor is not answering")
        if path == "/network/info":
            rows = [
                {"interface": "enp2s0", "type": "ethernet",
                 "connected": True, "wifi": None},
            ]
            if self.wireless:
                connected = self.enabled if self.connected is None else self.connected
                rows.append({
                    "interface": "wlo1", "type": "wireless",
                    "enabled": self.enabled,
                    "connected": connected,
                    "wifi": {"ssid": self.joined, "signal": 77} if connected else None,
                })
            return {"data": {"interfaces": rows}}
        if path.endswith("/accesspoints"):
            self.scans += 1
            if self.scan_fails:
                raise RuntimeError("the scan was refused")
            if not self.enabled and not self.hears_unconnected:
                return {"data": {"accesspoints": []}}
            return {"data": {"accesspoints": list(self.points)}}
        raise AssertionError(f"unexpected path {path}")


@pytest.fixture(name="supervisor")
def supervisor_fixture(hass: HomeAssistant) -> FakeSupervisor:
    fake = FakeSupervisor()
    use_supervisor(hass, fake)
    return fake


async def _coord(hass, networks=(IOT,), confirm=120):
    return await setup_coordinator(hass, {
        CONF_WIFI_NETWORKS: list(networks),
        CONF_WIFI_CONFIRM_SECONDS: confirm,
    })


async def _next_wifi_scan(coord, freezer, seconds=60):
    freezer.tick(timedelta(seconds=seconds))
    await coord.async_sweep_wifi()


async def _past_the_delay(coord, freezer):
    """The two sweeps after a network's first miss: at the second, three
    scans have missed it and two minutes have gone (rule UP-12)."""
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None, "declared at the second scan"
    await _next_wifi_scan(coord, freezer)


@pytest.mark.parametrize("count", [3, 5, 10])
@pytest.mark.parametrize("enabled", [True, False])
async def test_radio_silence_is_not_an_outage_with_neighbours(
    hass, supervisor, freezer, count, enabled
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.enabled = enabled
    supervisor.points = []
    scans = supervisor.scans
    for _ in range(count):
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
        assert coord._wifi_down_at is None
        assert coord.wifi_scan_diagnostics["gone_at"] is None
    reason = "empty_with_other_networks" if enabled else "adapter_disabled"
    assert coord.wifi_scan_diagnostics["scan_result"] == reason
    assert supervisor.scans - scans == count

    supervisor.enabled = True
    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord._wifi_down_at is None
    assert coord.wifi_scan_diagnostics["scan_result"] == "valid"
    assert coord.wifi_scan_diagnostics["last_no_answer_reason"] == reason


async def test_real_outage_with_neighbours_is_reported_at_the_third_scan(
    hass, supervisor, freezer
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _past_the_delay(coord, freezer)
    assert coord.wifi_scan_down_at == first
    assert coord._wifi_down_at == first


async def test_empty_scans_can_confirm_outage_in_a_house_without_neighbours(
    hass, supervisor, freezer
):
    supervisor.points = [NEAR, FAR]
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _past_the_delay(coord, freezer)
    assert coord.wifi_scan_diagnostics["scan_result"] == "empty_chosen_only"
    assert coord.wifi_scan_down_at == first


async def test_disabled_adapter_is_not_evidence_even_in_a_house_without_neighbours(
    hass, supervisor, freezer
):
    supervisor.points = [NEAR]
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.enabled = False
    supervisor.points = [OTHER]
    scans = supervisor.scans
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
    assert supervisor.scans - scans == 3
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None
    assert coord.wifi_scan_diagnostics["scan_result"] == "adapter_disabled"


# --------------- an adapter that is not connected (rule UP-12)


async def test_the_servers_own_network_going_down_is_an_outage(hass, supervisor, freezer):
    """The network the server is joined to stops: the adapter loses its
    connection in the same moment, so the Supervisor calls it disabled,
    while it hears the neighbours. That is the outage to catch."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_diagnostics["scan_result"] == "valid"
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_configured, "the scan gave up in the outage"
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == first
    assert coord._wifi_down_at == first
    supervisor.enabled = True
    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None


@pytest.mark.parametrize("problem", ["empty", "refused"])
async def test_one_failed_scan_does_not_hand_that_outage_over(hass, supervisor, freezer, problem):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    supervisor.scan_fails = problem == "refused"
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_configured
    assert coord.wifi_scan_down_at is None
    supervisor.scan_fails = False
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == first


@pytest.mark.parametrize("enabled", [False, True])
async def test_two_partial_scans_on_ethernet_do_not_declare_an_outage(hass, supervisor, freezer, enabled):
    supervisor.enabled = enabled
    supervisor.connected = False
    supervisor.hears_unconnected = True
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    for _ in range(2):
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
        assert coord._wifi_down_at is None

    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    scan = data["classification"]["wifi_scan"]
    assert IOT not in json.dumps(scan) and HOUSE not in json.dumps(scan)
    assert scan["adapter_connected"] is False
    assert scan["minimum_missing_scans"] == 3
    pending = scan["ssid_states"][scan["networks"][0]]
    # The coordinator's own minute can come round while the file is made,
    # so a third scan at the same moment is counted too.
    assert pending["consecutive_missing_scans"] in (2, 3)
    assert pending["confirmation_pending"] is True

    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    state = coord.wifi_scan_diagnostics["ssid_states"][IOT]
    assert state["consecutive_missing_scans"] == 0
    assert state["confirmation_pending"] is False
    assert coord._wifi_down_at is None


@pytest.mark.parametrize("delay, interval, scans", [(120, 60, 3), (120, 40, 4), (300, 60, 6)])
async def test_unconnected_needs_both_count_and_delay(hass, supervisor, freezer, delay, interval, scans):
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    coord = await _coord(hass, confirm=delay)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer, interval)
    first = dt_util.utcnow().timestamp()
    for _ in range(scans - 1):
        assert coord.wifi_scan_down_at is None
        await _next_wifi_scan(coord, freezer, interval)
    assert coord.wifi_scan_down_at == coord._wifi_down_at == first
    state = coord.wifi_scan_diagnostics["ssid_states"][IOT]
    assert state["consecutive_missing_scans"] == scans
    assert state["confirmation_pending"] is False


async def test_an_unconnected_adapter_that_hears_is_used_from_the_start(hass, supervisor, freezer):
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_configured
    assert coord.wifi_scan_diagnostics["scan_result"] == "valid"
    assert coord.wifi_scan_diagnostics["adapter_usable"] is True


@pytest.mark.parametrize("problem", ["empty", "unnamed", "refused"])
async def test_an_unconnected_adapter_never_heard_hands_over_at_once(hass, supervisor, freezer, problem):
    """No name heard since it lost its connection: it may be switched
    off, so the router decides at the same sweep, and an empty scan is
    never an outage, neighbours or not."""
    supervisor.points = [NEAR]
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    supervisor.points = [{**OTHER, "ssid": ""}] if problem == "unnamed" else []
    supervisor.scan_fails = problem == "refused"
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
        assert not coord.wifi_scan_configured
        assert coord.wifi_scan_diagnostics["scan_result"] == "adapter_disabled"
        assert coord.wifi_scan_down_at is None


async def test_an_unconnected_adapter_that_falls_silent_hands_over_after_five_minutes(
    hass, supervisor, freezer
):
    coord = await _coord(hass)
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    await coord.async_sweep_wifi()
    supervisor.hears_unconnected = False
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_configured
    for _ in range(5):
        await _next_wifi_scan(coord, freezer)
    assert not coord.wifi_scan_configured
    assert coord.wifi_scan_down_at is None


async def test_a_connection_made_again_forgets_what_was_heard_without_one(hass, supervisor, freezer):
    """Heard unconnected, connected, then switched off: the earlier
    hearing says nothing about the adapter now."""
    supervisor.enabled = False
    supervisor.hears_unconnected = True
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.enabled = True
    await _next_wifi_scan(coord, freezer)
    supervisor.enabled = supervisor.hears_unconnected = False
    await _next_wifi_scan(coord, freezer)
    assert not coord.wifi_scan_configured


@pytest.mark.parametrize("problem", ["empty", "disabled", "scan_error"])
async def test_no_answer_preserves_pending_and_confirmed_outage(
    hass, supervisor, freezer, problem
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()

    async def no_answer():
        supervisor.points = []
        supervisor.enabled = problem != "disabled"
        if problem == "scan_error":
            with patch("custom_components.device_sentinel.wifi.scan_networks", return_value=None):
                await _next_wifi_scan(coord, freezer)
        else:
            await _next_wifi_scan(coord, freezer)
        supervisor.enabled = True

    await no_answer()
    assert coord.wifi_scan_diagnostics["gone_at"] == first
    assert coord.wifi_scan_down_at is None
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None, "a sweep with no evidence was counted"
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at == first
    await no_answer()
    assert coord.wifi_scan_down_at == first
    assert coord._wifi_down_at == first

    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None
    assert coord._wifi_down_at is None


@pytest.mark.parametrize("enabled", [True, False])
async def test_alternating_missing_ssids_do_not_share_confirmation(hass, supervisor, freezer, enabled):
    supervisor.enabled = enabled
    supervisor.hears_unconnected = not enabled
    supervisor.joined = "Somewhere-Else"
    coord = await _coord(hass, networks=(IOT, HOUSE))
    await coord.async_sweep_wifi()
    for point in (NEAR, OTHER, NEAR, OTHER):
        supervisor.points = [point]
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None
        states = coord.wifi_scan_diagnostics["ssid_states"]
        assert sorted(s["consecutive_missing_scans"] for s in states.values()) == [0, 1]


async def test_empty_scan_without_baseline_is_not_evidence(hass, supervisor, freezer):
    supervisor.points = []
    coord = await _coord(hass)
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None
    assert coord.wifi_scan_diagnostics["scan_result"] == "empty_without_baseline"


async def test_old_neighbour_observation_expires(hass, supervisor, freezer):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [NEAR]
    await _next_wifi_scan(coord, freezer, seconds=24 * 3600 + 1)
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _past_the_delay(coord, freezer)
    assert coord.wifi_scan_down_at == first


async def test_scan_diagnostics_explain_radio_silence_without_network_names(
    hass, supervisor, freezer
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    data = await async_get_config_entry_diagnostics(hass, coord.entry)
    encoded = json.dumps(data, default=str)
    assert IOT not in encoded
    assert HOUSE not in encoded
    assert '"scan_result": "empty_with_other_networks"' in encoded


def _heard(coord):
    return coord.wifi_scan_diagnostics["heard"]


def _tie_four(coord) -> None:
    """Four watched devices tied to four router trackers."""
    coord._wifi_ties = {f"dev{i}": f"device_tracker.t{i}" for i in range(4)}
    coord._wifi_device_of = {v: k for k, v in coord._wifi_ties.items()}


def _tracker_left(hass, coord, index: int) -> None:
    """Drive one tracker from home to not_home through the listener.

    Through the listener rather than by setting the state it keeps,
    because the decision about which source may trigger lives there
    and a test that writes the state directly proves nothing about
    it.
    """
    entity_id = f"device_tracker.t{index}"
    attrs = {"source_type": "router", "connection": "IoT"}
    hass.states.async_set(entity_id, "home", attrs)
    coord._on_wifi_tracker_change(
        Event(
            "state_changed",
            {
                "entity_id": entity_id,
                "old_state": State(entity_id, "home", attrs),
                "new_state": State(entity_id, "not_home", attrs),
            },
        )
    )


# ------------------------------------------------------ what it hears


async def test_a_configured_house_hears_its_networks(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """The first sweep finds the adapter and reads the radio."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_configured
    assert coord.wifi_scan_diagnostics["interface"] == "wlo1"
    assert set(_heard(coord)) == {IOT, HOUSE}
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_missing_networks == []


async def test_a_house_with_no_adapter_does_nothing(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """Most systems are in this state, and the router ties keep their own
    trigger there (rule UP-12)."""
    supervisor.wireless = False
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert not coord.wifi_scan_configured
    assert supervisor.scans == 0
    assert coord.wifi_scan_down_at is None


async def test_no_supervisor_is_absent_rather_than_broken(
    hass: HomeAssistant
):
    """A Core or Container install has no Supervisor at all."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert not coord.wifi_scan_configured
    assert coord.wifi_scan_down_at is None


async def test_choosing_nothing_costs_nothing(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """No network chosen means the sweep returns on its first line."""
    coord = await _coord(hass, networks=())
    await coord.async_sweep_wifi()
    assert supervisor.scans == 0
    assert not coord.wifi_scan_configured


# ------------------------------------------------- any means up (rule UP-12)


async def test_one_satellite_is_enough(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """The far satellite was missing from fifty nine sweeps of two
    hundred and it never mattered, because the near one was there.

    The rule is not a signal threshold: a weak reading means the host
    is far from that access point, not that the access point is
    failing.
    """
    coord = await _coord(hass)
    supervisor.points = [NEAR, OTHER]
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None

    # And the other way round: only the far one, at signal 37.
    supervisor.points = [FAR, OTHER]
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is None


async def test_every_satellite_gone_starts_the_hold(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """Nothing is reported until the delay passes."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is not None
    assert coord.wifi_missing_networks == [IOT]


async def test_the_outage_is_dated_from_when_it_went(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Not from when the delay expired, so the reported length is the
    real one."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()

    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    gone_at = coord.wifi_scan_diagnostics["gone_at"]


    await _past_the_delay(coord, freezer)
    assert coord.wifi_scan_down_at is not None
    assert abs(coord.wifi_scan_down_at - gone_at) < 1.0


async def test_the_nightly_reboot_is_absorbed(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """The one real event a full night contained: the router rebooted
    and the near satellite was missing from a single sweep, thirty
    seconds. The delay covers it."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()

    from datetime import timedelta

    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    freezer.tick(timedelta(seconds=30))
    supervisor.points = [NEAR, FAR, OTHER]
    await coord.async_sweep_wifi()

    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None


async def test_a_network_back_inside_the_wait_says_so_in_the_log(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer, caplog
):
    """The log's "holding" line is never left without its ending: a
    network heard again inside the wait says how long it was gone and
    that no outage was reported."""
    import logging
    from datetime import timedelta

    caplog.set_level(logging.DEBUG, logger="custom_components.device_sentinel")
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    freezer.tick(timedelta(seconds=20))
    supervisor.points = [NEAR, FAR, OTHER]
    await coord.async_sweep_wifi()
    assert f"{IOT} not heard, holding 120s before reporting" in caplog.text
    assert f"{IOT} heard again after 20s, no outage" in caplog.text


async def test_a_scan_cut_off_with_no_words_names_the_kind_of_error(
    hass: HomeAssistant, supervisor: FakeSupervisor, caplog
):
    """As Home Assistant stops, a scan can be cut off by an error with no
    words at all; the log names its kind rather than ending in a colon."""
    import asyncio
    import logging

    from custom_components.device_sentinel.wifi import scan_networks

    caplog.set_level(logging.DEBUG, logger="custom_components.device_sentinel")

    async def cut_off(path, method="get"):
        raise asyncio.TimeoutError()

    supervisor.send_command = cut_off
    assert await scan_networks(hass, "wlo1") is None
    assert "wifi scan failed: TimeoutError" in caplog.text


async def test_the_delay_holds_across_repeated_sweeps(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Missing across several sweeps, but for less than the delay.

    A network that goes missing sets its clock on the first sweep and can
    only be declared on a later one, and the reboot case recovers before
    the third sweep arrives. So the other tests prove only that three
    sweeps are needed; this one proves the delay.
    """
    from datetime import timedelta

    coord = await _coord(hass)
    await coord.async_sweep_wifi()

    supervisor.points = [OTHER]
    for _ in range(4):
        await coord.async_sweep_wifi()
        freezer.tick(timedelta(seconds=10))
        assert coord.wifi_scan_down_at is None, (
            "declared before the delay had passed"
        )

    # Now past it.
    freezer.tick(timedelta(seconds=80))
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is not None


async def test_recovery_closes_the_outage(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()

    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    await _past_the_delay(coord, freezer)
    assert coord.wifi_scan_down_at is not None

    supervisor.points = [NEAR, OTHER]
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_missing_networks == []


# --------------------------------------------------------- two networks


async def test_any_chosen_network_missing_is_an_outage(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Any chosen network missing is an outage, because Device Sentinel
    cannot tell which network a device is on, so it cannot tell whose
    devices are affected; the settings screen says so."""
    supervisor.joined = IOT
    coord = await _coord(hass, networks=(IOT, HOUSE))
    await coord.async_sweep_wifi()

    supervisor.points = [NEAR, FAR]
    await coord.async_sweep_wifi()
    await _past_the_delay(coord, freezer)
    assert coord.wifi_scan_down_at is not None
    assert coord.wifi_missing_networks == [HOUSE]


# ------------------------------------------------------- not answering


async def test_a_silent_supervisor_is_not_an_outage(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """An unanswered question is not a missing network.

    Home Assistant shutting down stops the Supervisor answering, and
    treating that as an outage would declare one on every restart.
    """
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    from datetime import timedelta

    supervisor.fail = True
    for _ in range(5):
        freezer.tick(timedelta(seconds=65))
        await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None


async def test_a_chosen_network_that_is_never_heard_is_named(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """A network renamed at the router and one that is down look the
    same from a picker, so the status sensor names it and the
    settings screen keeps it selected."""
    coord = await _coord(hass, networks=("Typo-Network",))
    await coord.async_sweep_wifi()
    assert coord.wifi_missing_networks == ["Typo-Network"]


# ------------------------------------------- which source triggers
# (rule UP-12)


async def test_the_scan_triggers_and_the_ties_stand_down(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Where the scan is configured it is primary, and the router
    ties no longer declare an outage of their own. They confirm and
    they count, which is what turns twenty individual reports into
    one line naming a cause.
    """

    from custom_components.device_sentinel.const import (
        WIFI_BURST_FLOOR,
        WIFI_HOLD_SECONDS,
    )

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_configured

    # Enough tracker movement to trigger the tracker source, driven through
    # the listener that owns the decision rather than by setting the state
    # it produces.
    coord._grace_until = 0.0
    _tie_four(coord)
    for index in range(WIFI_BURST_FLOOR + 1):
        _tracker_left(hass, coord, index)
    assert coord._wifi_hold_since is None, "the ties started a hold"
    coord._sample_wifi(dt_util.utcnow().timestamp() + WIFI_HOLD_SECONDS + 5)
    assert coord._wifi_down_at is None

    # The scan declares it, and the ties supply the count.
    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    await _past_the_delay(coord, freezer)
    assert coord._wifi_down_at is not None
    assert coord.wifi_confirmation()["tied"] == 4
    assert coord.wifi_confirmation()["away"] == WIFI_BURST_FLOOR + 1


async def test_the_ties_still_trigger_without_a_scan(
    hass: HomeAssistant, supervisor: FakeSupervisor
):
    """A house with a supported router and no wireless adapter keeps
    exactly the detection it had before any of this existed. Most
    people are in that position."""
    from custom_components.device_sentinel.const import (
        WIFI_BURST_FLOOR,
        WIFI_HOLD_SECONDS,
    )

    supervisor.wireless = False
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert not coord.wifi_scan_configured

    coord._grace_until = 0.0
    _tie_four(coord)
    for index in range(WIFI_BURST_FLOOR):
        _tracker_left(hass, coord, index)
    assert coord._wifi_hold_since is not None, "the ties did not trigger"
    coord._sample_wifi(
        coord._wifi_hold_since + WIFI_HOLD_SECONDS + 5
    )
    assert coord._wifi_down_at is not None


# ------------------------------------- an adapter that cannot listen

@pytest.mark.parametrize("problem", ["switched_off", "missing"])
async def test_an_adapter_that_cannot_listen_leaves_outages_to_the_trackers(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer, problem
):
    """A server whose only adapter is switched off, or gone, hears
    nothing, so its scan is no evidence. The router trackers then decide
    alone, as on a server with no adapter at all: before, the scan stood
    them down and a real outage went unseen (rule UP-12)."""
    from custom_components.device_sentinel.const import (
        WIFI_BURST_FLOOR,
        WIFI_HOLD_SECONDS,
    )

    if problem == "switched_off":
        supervisor.enabled = False
    else:
        supervisor.wireless = False
    supervisor.points = []
    coord = await _coord(hass)
    for _ in range(3):
        await _next_wifi_scan(coord, freezer)
    assert not coord.wifi_scan_configured

    coord._grace_until = 0.0
    _tie_four(coord)
    for index in range(WIFI_BURST_FLOOR):
        _tracker_left(hass, coord, index)
    assert coord._wifi_hold_since is not None, "the ties did not trigger"
    coord._sample_wifi(coord._wifi_hold_since + WIFI_HOLD_SECONDS + 5)
    assert coord._wifi_down_at is not None, "a real outage went unseen"


async def test_an_adapter_switched_on_again_takes_the_scan_back(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Switched on again, the adapter is heard from at the next sweep and
    the scan leads once more, with the trackers standing down."""
    from custom_components.device_sentinel.const import WIFI_BURST_FLOOR

    supervisor.enabled = False
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert not coord.wifi_scan_configured
    supervisor.enabled = True
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_configured
    assert coord.wifi_scan_diagnostics["scan_result"] == "valid"

    coord._grace_until = 0.0
    _tie_four(coord)
    for index in range(WIFI_BURST_FLOOR + 1):
        _tracker_left(hass, coord, index)
    assert coord._wifi_hold_since is None, "the ties started a hold"


async def test_a_supervisor_that_does_not_answer_keeps_the_scan_in_charge(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """An unanswered question says nothing about the adapter, so one
    unanswered sweep hands nothing to the trackers: a shutdown or a
    Supervisor restart would otherwise flip the source every time."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_configured
    supervisor.fail = True
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_diagnostics["scan_result"] == "interface_read_failed"
    assert coord.wifi_scan_configured


async def test_an_adapter_switched_off_during_an_outage_never_holds_it_open(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """An outage the scan declared, then the adapter switched off: the
    scan can no longer end it, so the trackers judge it, and with none of
    them away it ends rather than standing open for good (rule UP-12)."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    coord._grace_until = 0.0
    _tie_four(coord)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    await _past_the_delay(coord, freezer)
    assert coord._wifi_down_at is not None
    supervisor.enabled = False
    await _next_wifi_scan(coord, freezer)
    assert not coord.wifi_scan_configured
    assert coord._wifi_down_at is not None, "a switch flipped for a minute ended it"
    for _ in range(6):
        await _next_wifi_scan(coord, freezer)
        coord._sample_wifi(dt_util.utcnow().timestamp())
        await hass.async_block_till_done()
    assert coord._wifi_down_at is None, "the outage stayed open with nothing to end it"


# -------------------------------------------- kept across a restart

async def _restart(hass, coord):
    """Save, then load the entry again, as a restart does."""
    entry = coord.entry
    await coord._save_now()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def test_what_the_radio_heard_survives_a_restart(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """A neighbour heard before a restart still counts after it: an
    empty scan just after the restart is the radio not listening, as it
    was before, never the network gone (rule UP-12)."""
    from custom_components.device_sentinel.const import DATA_WIFI_SCAN_STATE

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    stored = coord.data[DATA_WIFI_SCAN_STATE]
    assert stored["chosen_heard"] is not None and stored["other_heard"] is not None
    coord = await _restart(hass, coord)
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_diagnostics["scan_result"] == "empty_with_other_networks"


async def test_heard_times_for_other_networks_are_not_used(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Kept for a different choice of networks, the heard times say
    nothing about this one, so the first empty scan has no baseline."""
    from custom_components.device_sentinel.const import DATA_WIFI_SCAN_STATE

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    coord.data[DATA_WIFI_SCAN_STATE]["networks"] = ["Somewhere-Else"]
    coord = await _restart(hass, coord)
    coord.data[DATA_WIFI_SCAN_STATE]["networks"] = ["Somewhere-Else"]
    coord._wifi_scan_settings = None
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_diagnostics["scan_result"] == "empty_without_baseline"


async def test_an_open_outage_keeps_the_shape_older_releases_read(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """The stored outage keeps exactly the fields an older release checks,
    so going back during an outage keeps it; the networks confirmed
    missing are kept beside it, a key an older release skips (rule
    UP-12)."""
    from custom_components.device_sentinel.const import (
        DATA_WIFI_OUTAGE,
        DATA_WIFI_SCAN_STATE,
    )

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    coord._grace_until = 0.0
    _tie_four(coord)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _past_the_delay(coord, freezer)
    assert coord._wifi_down_at == first
    assert set(coord.data[DATA_WIFI_OUTAGE]) == {
        "since", "declared", "fallen", "worst", "devices", "told", "pushed", "scan_down", "recovering",
    }
    assert coord.data[DATA_WIFI_SCAN_STATE]["ssids"] == {IOT: first}


async def test_a_restart_during_an_outage_keeps_its_confirmed_network(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """Resumed, the outage still knows which network went and when, and
    ends when that network is heard again."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    coord._grace_until = 0.0
    _tie_four(coord)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _past_the_delay(coord, freezer)
    coord = await _restart(hass, coord)
    assert coord._wifi_down_at == first
    assert coord._wifi_confirmed_ssids() == {IOT: first}
    coord._grace_until = 0.0
    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    coord._sample_wifi(dt_util.utcnow().timestamp())
    await hass.async_block_till_done()
    assert coord._wifi_down_at is None


async def test_an_outage_stored_with_its_networks_inside_still_resumes(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer, hass_storage
):
    """Reifircax's own house ran an early build of the per-network check,
    which kept the confirmed networks inside the outage: read from there
    when the key beside it is missing."""
    from custom_components.device_sentinel.const import (
        DATA_WIFI_OUTAGE,
        DATA_WIFI_SCAN_STATE,
        STORAGE_KEY,
    )

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    coord._grace_until = 0.0
    _tie_four(coord)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    await _past_the_delay(coord, freezer)
    entry = coord.entry
    await coord._save_now()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    data = hass_storage[STORAGE_KEY]["data"]
    data[DATA_WIFI_OUTAGE]["scan_ssids"] = {IOT: first}
    data.pop(DATA_WIFI_SCAN_STATE)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data._wifi_confirmed_ssids() == {IOT: first}


async def test_a_radio_that_hears_nothing_for_five_minutes_hands_over_to_the_trackers(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """An adapter switched on but deaf, every scan empty while neighbours
    were heard before, proves nothing. For five minutes the scan keeps
    what it had; past that the trackers decide, so a real outage is
    still seen (rule UP-12)."""
    from custom_components.device_sentinel.const import (
        WIFI_BURST_FLOOR,
        WIFI_HOLD_SECONDS,
    )

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = []
    for _ in range(5):
        await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_diagnostics["scan_result"] == "empty_with_other_networks"
    assert coord.wifi_scan_configured, "four minutes from the first empty scan is still a blip"
    await _next_wifi_scan(coord, freezer)
    assert not coord.wifi_scan_configured

    coord._grace_until = 0.0
    _tie_four(coord)
    for index in range(WIFI_BURST_FLOOR):
        _tracker_left(hass, coord, index)
    assert coord._wifi_hold_since is not None
    coord._sample_wifi(coord._wifi_hold_since + WIFI_HOLD_SECONDS + 5)
    assert coord._wifi_down_at is not None

    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_configured, "heard again, the scan leads once more"


async def test_a_supervisor_silent_for_five_minutes_hands_an_outage_over(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """An outage the scan declared, then the Supervisor stops answering:
    nothing can end it from the radio, so after five minutes the trackers
    judge it, and with none away it ends."""
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    coord._grace_until = 0.0
    _tie_four(coord)
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    await _past_the_delay(coord, freezer)
    assert coord._wifi_down_at is not None
    supervisor.fail = True
    for _ in range(4):
        await _next_wifi_scan(coord, freezer)
    assert coord._wifi_down_at is not None, "a Supervisor restart ended it"
    for _ in range(2):
        await _next_wifi_scan(coord, freezer)
        coord._sample_wifi(dt_util.utcnow().timestamp())
        await hass.async_block_till_done()
    assert coord._wifi_down_at is None


@pytest.mark.parametrize("damaged", [
    [1, 2],
    {"networks": "Harbor-IoT", "chosen_heard": "soon", "other_heard": -5, "ssids": ["Harbor-IoT"]},
    {"networks": [IOT], "chosen_heard": float("nan"), "other_heard": 9e18, "ssids": {IOT: True, "": 5.0, 7: 5.0}},
])
async def test_a_damaged_radio_record_is_read_as_nothing_kept(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer, hass_storage, damaged
):
    """A hand-edited or damaged record never stops a start or a sweep:
    each field is read with care, and what cannot be read is not used
    (rules UP-12, STOR-07)."""
    from custom_components.device_sentinel.const import DATA_WIFI_SCAN_STATE, STORAGE_KEY

    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    entry = coord.entry
    await coord._save_now()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    hass_storage[STORAGE_KEY]["data"][DATA_WIFI_SCAN_STATE] = damaged
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coord = entry.runtime_data
    assert coord.wifi_stored_ssids(dt_util.utcnow().timestamp()) == {}
    supervisor.points = []
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_diagnostics["scan_result"] in ("empty_without_baseline", "empty_with_other_networks")
    assert coord._wifi_last_chosen_heard is None
