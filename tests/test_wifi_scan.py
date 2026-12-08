# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_wifi_scan.py, Version: 0.30.23 (2026-12-06)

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

    def __init__(self, wireless: bool = True) -> None:
        self.points: list[dict[str, Any]] = [NEAR, FAR, OTHER]
        self.wireless = wireless
        self.enabled = True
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
                rows.append({
                    "interface": "wlo1", "type": "wireless",
                    "enabled": self.enabled,
                    "connected": self.enabled,
                    "wifi": {"ssid": IOT, "signal": 77} if self.enabled else None,
                })
            return {"data": {"interfaces": rows}}
        if path.endswith("/accesspoints"):
            self.scans += 1
            return {"data": {"accesspoints": list(self.points)}}
        raise AssertionError(f"unexpected path {path}")


@pytest.fixture(name="supervisor")
def supervisor_fixture(hass: HomeAssistant) -> FakeSupervisor:
    fake = FakeSupervisor()
    use_supervisor(hass, fake)
    return fake


async def _coord(hass, networks=(IOT,), confirm=60):
    return await setup_coordinator(hass, {
        CONF_WIFI_NETWORKS: list(networks),
        CONF_WIFI_CONFIRM_SECONDS: confirm,
    })


async def _next_wifi_scan(coord, freezer, seconds=60):
    freezer.tick(timedelta(seconds=seconds))
    await coord.async_sweep_wifi()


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
    assert supervisor.scans - scans == (count if enabled else 0)

    supervisor.enabled = True
    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord._wifi_down_at is None
    assert coord.wifi_scan_diagnostics["scan_result"] == "valid"
    assert coord.wifi_scan_diagnostics["last_no_answer_reason"] == reason


async def test_real_outage_with_neighbours_is_reported_at_the_second_scan(
    hass, supervisor, freezer
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    supervisor.points = [OTHER]
    await _next_wifi_scan(coord, freezer)
    first = dt_util.utcnow().timestamp()
    assert coord.wifi_scan_down_at is None
    await _next_wifi_scan(coord, freezer)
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
    assert coord.wifi_scan_down_at is None
    await _next_wifi_scan(coord, freezer)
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
    assert supervisor.scans == scans
    assert coord.wifi_scan_down_at is None
    assert coord.wifi_scan_diagnostics["gone_at"] is None
    assert coord.wifi_scan_diagnostics["scan_result"] == "adapter_disabled"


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
    assert coord.wifi_scan_down_at == first
    await no_answer()
    assert coord.wifi_scan_down_at == first
    assert coord._wifi_down_at == first

    supervisor.points = [NEAR, OTHER]
    await _next_wifi_scan(coord, freezer)
    assert coord.wifi_scan_down_at is None
    assert coord._wifi_down_at is None


async def test_alternating_missing_ssids_do_not_share_confirmation(hass, supervisor, freezer):
    coord = await _coord(hass, networks=(IOT, HOUSE))
    await coord.async_sweep_wifi()
    for point in (NEAR, OTHER, NEAR, OTHER):
        supervisor.points = [point]
        await _next_wifi_scan(coord, freezer)
        assert coord.wifi_scan_down_at is None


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
    await _next_wifi_scan(coord, freezer)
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

    from datetime import timedelta

    freezer.tick(timedelta(seconds=65))
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is not None
    assert abs(coord.wifi_scan_down_at - gone_at) < 1.0


async def test_the_nightly_reboot_is_absorbed(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    """The one real event a full night contained: the router rebooted
    and the near satellite was missing from a single sweep, thirty
    seconds. A sixty second delay covers it twice over."""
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
    assert f"{IOT} not heard, holding 60s before reporting" in caplog.text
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
    that second sweep arrives. So the other tests prove only that two
    sweeps are needed; this one proves the delay.

    Sweeps every sixty seconds against a delay of sixty make this shape
    whenever a sweep lands early in the window.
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
    freezer.tick(timedelta(seconds=30))
    await coord.async_sweep_wifi()
    assert coord.wifi_scan_down_at is not None


async def test_recovery_closes_the_outage(
    hass: HomeAssistant, supervisor: FakeSupervisor, freezer
):
    coord = await _coord(hass)
    await coord.async_sweep_wifi()
    from datetime import timedelta

    supervisor.points = [OTHER]
    await coord.async_sweep_wifi()
    freezer.tick(timedelta(seconds=65))
    await coord.async_sweep_wifi()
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
    coord = await _coord(hass, networks=(IOT, HOUSE))
    await coord.async_sweep_wifi()
    from datetime import timedelta

    supervisor.points = [NEAR, FAR]
    await coord.async_sweep_wifi()
    freezer.tick(timedelta(seconds=65))
    await coord.async_sweep_wifi()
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
    from datetime import timedelta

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
    freezer.tick(timedelta(seconds=65))
    await coord.async_sweep_wifi()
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
