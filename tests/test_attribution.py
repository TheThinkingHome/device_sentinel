# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_attribution.py, Version: 0.32.12 (2026-12-26)

"""What explains an incident, and what a flood reads as
(rules BRIEF-05, UP-17, UP-06, BRIEF-04).

The shape replayed here is a sixteen-minute broker outage that took 74
devices, which recovered inside 8.5 seconds. Borrowing each device's
cause from its most recent silence episode, whenever that was, gives
four explanations for one event, with devices resolving in the same
millisecond disagreeing.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_sentinel import attribution
from custom_components.device_sentinel.const import (
    DATA_INCIDENTS,
    DATA_SYSTEM_EVENTS,
    INC_CAUSE,
    INC_DEVICE_ID,
    INC_EVENT,
    INC_KIND,
    INC_NAME,
    INC_SINCE,
    INC_WHEN,
    INCIDENT_OPENED,
    INCIDENT_RESOLVED,
    SYS_BRIDGE_DOWN,
    SYS_BRIDGE_UP,
    SYS_INTEGRATION_DOWN,
    SYS_INTEGRATION_UP,
    SYS_WIFI_DOWN,
    SYS_WIFI_UP,
    SYS_BROKER_DOWN,
    SYS_BROKER_UP,
    SYS_DEVICES,
    SYS_DURATION,
    SYS_KIND,
    SYS_PAIRING_CLOSED,
    SYS_PAIRING_OPEN,
    SYS_RESTART,
    SYS_SCOPE,
    SYS_STORM_CLOSED,
    SYS_STORM_OPEN,
    SYS_WHEN,
)
from tests.helpers import setup_coordinator

T0 = 1786000000.0


def _event(kind, scope, when, duration=None, devices=None):
    """Return one system event row."""
    row = {SYS_KIND: kind, SYS_SCOPE: scope, SYS_WHEN: when}
    if duration is not None:
        row[SYS_DURATION] = duration
    if devices is not None:
        row[SYS_DEVICES] = devices
    return row


def _row(kind: str, scope: str, when: float, devices: int | None = None):
    """Return one system event row, for the closing-window tests."""
    row: dict[str, Any] = {SYS_KIND: kind, SYS_SCOPE: scope, SYS_WHEN: when}
    if devices is not None:
        row[SYS_DEVICES] = devices
    return row

def _incident(device_id, name, when, event=INCIDENT_OPENED, cause=None):
    """Return one incident row."""
    return {
        INC_DEVICE_ID: device_id,
        INC_NAME: name,
        INC_KIND: "unavailable",
        INC_EVENT: event,
        INC_WHEN: when,
        INC_CAUSE: cause,
    }


# The outage as it happened: down at 01:47, back at 02:04.
BROKER_OUTAGE = [
    _event(SYS_BROKER_DOWN, "mqtt", T0),
    _event(SYS_BROKER_UP, "mqtt", T0 + 1020, duration=1020.0),
]


def test_a_pair_becomes_one_window():
    """A down and an up are one thing, not two moments."""
    spans = attribution.windows(BROKER_OUTAGE)
    assert len(spans) == 1
    assert spans[0].start == T0
    assert spans[0].end == T0 + 1020


def test_an_unclosed_opening_stays_open():
    """A bridge still down is still down."""
    spans = attribution.windows([_event(SYS_BRIDGE_DOWN, "z2m", T0)])
    assert len(spans) == 1
    assert spans[0].end is None
    assert spans[0].in_effect_at(T0 + 5000)


def test_the_broker_reaches_mqtt_devices_and_nothing_else():
    """Scope is the half that matters."""
    span = attribution.windows(BROKER_OUTAGE)[0]
    assert span.covers("mqtt", "z2m") is True
    assert span.covers("mqtt", None) is True
    assert span.covers("homekit_controller", None) is False
    assert span.covers("zha", "zha") is False


def test_a_bridge_cannot_revive_a_homekit_accessory():
    """The fault this file exists to prevent."""
    span = attribution.windows([_event(SYS_BRIDGE_DOWN, "z2m", T0)])[0]
    assert span.covers("mqtt", "z2m") is True
    assert span.covers("homekit_controller", None) is False


def test_a_storm_reaches_only_its_own_integration():
    """An integration reload explains its devices and no others."""
    span = attribution.windows(
        [_event(SYS_STORM_OPEN, "reolink", T0)]
    )[0]
    assert span.covers("reolink", None) is True
    assert span.covers("mqtt", "z2m") is False


def test_a_restart_reaches_everything():
    """Whatever the stack, a reboot took it down."""
    span = attribution.windows(
        [_event(SYS_RESTART, "system", T0, duration=107.0)]
    )[0]
    for domain in ("mqtt", "zha", "homekit_controller", "reolink"):
        assert span.covers(domain, None) is True


def test_the_earliest_thing_under_way_wins():
    """Where two were in effect, the outer one is the cause.

    An outage produces the burst that follows it, so the narrower
    record is the consequence (rule BRIEF-05).
    """
    spans = attribution.windows(
        [
            _event(SYS_STORM_OPEN, "mqtt", T0 + 10),
            _event(SYS_STORM_CLOSED, "mqtt", T0 + 20, duration=10.0),
            _event(SYS_RESTART, "system", T0 + 60, duration=120.0),
        ]
    )
    # The restart's window opens at T0 - 60, before the storm.
    found = attribution.attribute(spans, "mqtt", "z2m", T0 + 12, T0 + 18)
    assert found.kind == SYS_RESTART


def test_an_unexplained_recovery_gets_nothing():
    """A device that came back on its own is not credited a lever."""
    spans = attribution.windows(BROKER_OUTAGE)
    # Days later, same device, nothing happening.
    assert attribution.attribute(
        spans, "mqtt", "z2m", T0 + 400000, T0 + 400100
    ) is None
    # Right time, wrong integration.
    assert attribution.attribute(
        spans, "homekit_controller", None, T0 + 100, T0 + 200
    ) is None


def test_the_phrase_names_the_scope():
    """One wording table, so no surface can invent a second."""
    spans = attribution.windows(
        BROKER_OUTAGE + [_event(SYS_STORM_OPEN, "reolink", T0)]
    )
    said = {attribution.phrase(span) for span in spans}
    assert "the MQTT broker going down and coming back" in said
    assert "reolink updating its devices all at once" in said


async def test_the_flood_collapses_to_one_sentence(hass: HomeAssistant):
    """74 devices, one event, one line.

    The live brief carried a single paragraph of 7,375 characters and
    74 sentences for this. Each device's stored cause is deliberately
    different here, reproducing the fault, so the test also proves
    the reader ignores the stored cause and works it out afresh.
    """
    coord = await setup_coordinator(hass)
    stale = ["bridge reconnect", "reboot", "no intervention recorded", None]
    pairs = []
    for index in range(74):
        device_id = f"d{index}"
        coord._watched[device_id] = "mqtt"
        opened = _incident(device_id, f"Device {index}", T0 + 180)
        closed = _incident(
            device_id,
            f"Device {index}",
            T0 + 1024 + index * 0.1,
            event=INCIDENT_RESOLVED,
            cause=stale[index % 4],
        )
        pairs.append((opened, closed))

    told = coord._tell_episodes(pairs, BROKER_OUTAGE)
    assert len(told) == 1
    assert told[0].startswith("74 devices became unavailable at ")
    # An outage revives nothing; the group is told as recovering
    # during it, never as revived by it (rule BRIEF-05).
    assert told[0].endswith(
        "during the MQTT broker going down and coming back, and recovered."
    )
    assert "revived by" not in told[0]
    for wrong in ("bridge reconnect", "reboot", "no intervention recorded"):
        assert wrong not in told[0]


async def test_openings_collapse_too(hass: HomeAssistant):
    """The same event fills the list going in as well as coming out."""
    coord = await setup_coordinator(hass)
    pairs = []
    for index in range(74):
        device_id = f"d{index}"
        coord._watched[device_id] = "mqtt"
        pairs.append((_incident(device_id, f"Device {index}", T0 + 180), None))
    told = coord._tell_episodes(pairs, BROKER_OUTAGE)
    assert len(told) == 1
    assert told[0].startswith("74 devices became unavailable at ")


async def test_one_device_keeps_its_own_sentence(hass: HomeAssistant):
    """A flood of one is not a flood.

    It keeps its time and its duration and gains only the corrected
    cause, because collapsing it would throw away detail to solve a
    problem it does not have.
    """
    coord = await setup_coordinator(hass)
    coord._watched["d1"] = "mqtt"
    opened = _incident("d1", "Door 2nd Bedroom", T0 + 180)
    closed = _incident(
        "d1", "Door 2nd Bedroom", T0 + 1024,
        event=INCIDENT_RESOLVED, cause="reboot",
    )
    closed["duration"] = 844.0
    told = coord._tell_episodes([(opened, closed)], BROKER_OUTAGE)
    assert len(told) == 1
    assert told[0].startswith("Door 2nd Bedroom became unavailable at ")
    # One device matched to an outage recovers plainly (rule BRIEF-05).
    assert "revived by" not in told[0]
    assert "reboot" not in told[0]


async def test_unrelated_devices_are_not_swept_in(hass: HomeAssistant):
    """A hundred in a minute is not a flood; two on one event is."""
    coord = await setup_coordinator(hass)
    coord._watched["m1"] = "mqtt"
    coord._watched["m2"] = "mqtt"
    coord._watched["h1"] = "homekit_controller"
    pairs = [
        (_incident("m1", "MQTT One", T0 + 180), None),
        (_incident("m2", "MQTT Two", T0 + 181), None),
        (_incident("h1", "HomeKit One", T0 + 182), None),
    ]
    told = coord._tell_episodes(pairs, BROKER_OUTAGE)
    assert len(told) == 2
    assert any(line.startswith("2 devices became unavailable") for line in told)
    assert any(line.startswith("HomeKit One") for line in told)


async def test_devices_that_only_came_back_during_one_window_keep_their_own_sentences(
    hass: HomeAssistant,
):
    """Two windows that stopped reporting separately, at 10:36 and 10:43,
    and both came back while Zigbee2MQTT was pairing. The
    window explains the returns, not the failures, so each keeps its
    own sentence and times (rule BRIEF-05)."""
    coord = await setup_coordinator(hass)
    for device_id in ("left", "right"):
        coord._watched[device_id] = "mqtt"
        coord._stack_keys[device_id] = ("z2m", device_id)
    pairing = [
        _event(SYS_PAIRING_OPEN, "z2m", T0 + 3600),
        _event(SYS_PAIRING_CLOSED, "z2m", T0 + 3840, duration=240.0),
    ]
    pairs = [
        (
            _incident("left", "Window Left", T0),
            _incident("left", "Window Left", T0 + 3650, event=INCIDENT_RESOLVED),
        ),
        (
            _incident("right", "Window Right", T0 + 420),
            _incident("right", "Window Right", T0 + 3660, event=INCIDENT_RESOLVED),
        ),
    ]
    told = coord._tell_episodes(pairs, pairing)
    assert len(told) == 2, told
    assert told[0].startswith("Window Left ") and told[1].startswith("Window Right "), told
    assert all("revived by a Zigbee2MQTT pairing window" in line for line in told), told
    assert not any(line.startswith("2 devices") for line in told)


async def test_devices_that_went_during_one_outage_still_group(hass: HomeAssistant):
    """The grouping stays where the event explains the failure: two
    devices that went while the broker was down."""
    coord = await setup_coordinator(hass)
    for device_id in ("a", "b"):
        coord._watched[device_id] = "mqtt"
    pairs = [
        (
            _incident(device_id, f"Device {device_id}", T0 + 60),
            _incident(device_id, f"Device {device_id}", T0 + 1030, event=INCIDENT_RESOLVED),
        )
        for device_id in ("a", "b")
    ]
    told = coord._tell_episodes(pairs, BROKER_OUTAGE)
    assert len(told) == 1 and told[0].startswith("2 devices"), told


async def test_the_pairing_window_is_named_alike_when_it_opens_and_closes(hass: HomeAssistant):
    """Both sentences name the integration, never its short id: the
    brief once read "A z2m pairing window opened" (rule
    GEN-07)."""
    coord = await setup_coordinator(hass)
    opened = coord._system_event_sentence(_event(SYS_PAIRING_OPEN, "z2m", T0))
    closed = coord._system_event_sentence(
        _event(SYS_PAIRING_CLOSED, "z2m", T0 + 240, duration=240.0)
    )
    assert opened.startswith("A Zigbee2MQTT pairing window opened at "), opened
    assert closed.startswith("The Zigbee2MQTT pairing window closed at "), closed
    assert "z2m" not in opened + closed


async def test_an_outage_is_matched_to_when_the_device_went_not_when_it_was_listed(
    hass: HomeAssistant,
):
    """An unavailable device is listed up to three minutes after it went.
    Two devices that went during a short broker outage, and were listed
    after it ended, are still told as the outage's, together (rules
    BRIEF-05, UNAV-07)."""
    coord = await setup_coordinator(hass)
    pairs = []
    for device_id in ("a", "b"):
        coord._watched[device_id] = "mqtt"
        opened = _incident(device_id, f"Device {device_id}", T0 + 1020 + 150)
        opened[INC_SINCE] = T0 + 900
        closed = _incident(device_id, f"Device {device_id}", T0 + 3000, event=INCIDENT_RESOLVED)
        pairs.append((opened, closed))
    told = coord._tell_episodes(pairs, BROKER_OUTAGE)
    assert len(told) == 1 and told[0].startswith("2 devices"), told
    assert "MQTT broker" in told[0], told


async def test_the_stored_cause_matches_when_the_device_went_as_the_brief_does(
    hass: HomeAssistant, monkeypatch
):
    """The recovery's stored cause, and the automation event built from
    it, ask attribution about when the device went, as the brief does,
    so the two cannot disagree (rule BRIEF-05)."""
    coord = await setup_coordinator(hass)
    coord._watched["a"] = "mqtt"
    opened = _incident("a", "Device a", T0 + 1170)
    opened[INC_SINCE] = T0 + 900
    coord.data[DATA_INCIDENTS] = [opened]
    asked: list[float] = []

    def spy(spans, stack, own, began, *rest):
        asked.append(began)

    monkeypatch.setattr(attribution, "attribute", spy)
    coord._recovery_cause("a", T0 + 1170)
    assert asked == [T0 + 900]
    # An opening with no "went" is dated when it was written.
    coord.data[DATA_INCIDENTS] = [_incident("a", "Device a", T0 + 1170)]
    coord._recovery_cause("a", T0 + 1170)
    assert asked[-1] == T0 + 1170


async def test_an_outage_row_is_named_by_its_integration(hass: HomeAssistant):
    """A brief once read "matter acknowledged at 9:30 AM": an outage's
    own row names the integration as Home Assistant does (rule GEN-07)."""
    coord = await setup_coordinator(hass)
    row = {
        INC_DEVICE_ID: "upstream:z2m",
        INC_NAME: "z2m",
        INC_KIND: "upstream",
        INC_EVENT: "action",
        INC_WHEN: T0,
        INC_CAUSE: "acknowledged",
    }
    told = coord._compose_event(row)
    assert told.startswith("Zigbee2MQTT acknowledged at "), told


# The two shapes a house produces every night (rule BRIEF-05).
STORM_AFTER_BROKER = BROKER_OUTAGE + [
    _event(SYS_STORM_OPEN, "mqtt", T0 + 1024),
    _event(SYS_STORM_CLOSED, "mqtt", T0 + 1032, duration=8.0),
]
REBOOT_WITH_BURST = [
    _event(SYS_RESTART, "system", T0 + 104, duration=104.0),
    _event(SYS_STORM_OPEN, "mqtt", T0 + 110),
    _event(SYS_STORM_CLOSED, "mqtt", T0 + 118, duration=8.0),
]


def test_a_symptom_never_masks_its_cause():
    """The burst of devices returning is not why they left.

    Both windows cover the device and both overlap the incident.
    Only the broker was under way when the device went quiet, and
    ranking by narrowness named the consequence instead.
    """
    spans = attribution.windows(STORM_AFTER_BROKER)
    found = attribution.attribute(spans, "mqtt", "z2m", T0 + 180, T0 + 1024)
    assert attribution.phrase(found) == (
        "the MQTT broker going down and coming back"
    )


def test_a_reboot_is_not_an_integration_reloading():
    """The burst inside startup grace is the restart itself."""
    spans = attribution.windows(REBOOT_WITH_BURST)
    found = attribution.attribute(spans, "mqtt", "z2m", T0 + 20, T0 + 112)
    assert attribution.phrase(found) == "a restart"


def test_a_device_already_silent_is_not_blamed_on_the_outage():
    """Nothing was under way when it went quiet, so nothing caused it.

    It is still credited with the revival, because the outage ending
    is plausibly what brought it back, and that is more useful than
    saying nothing.
    """
    spans = attribution.windows(BROKER_OUTAGE)
    found = attribution.attribute(
        spans, "mqtt", "z2m", T0 - 40000, T0 + 1024
    )
    assert attribution.phrase(found) == (
        "the MQTT broker going down and coming back"
    )


def test_an_outage_older_than_the_brief_window_still_explains():
    """The attributor reads every event, not only today's."""
    spans = attribution.windows(BROKER_OUTAGE)
    assert attribution.attribute(
        spans, "mqtt", "z2m", T0 + 180, None
    ) is not None


async def test_a_grace_storm_writes_no_event(hass: HomeAssistant):
    """A burst during startup grace is the restart, already recorded.

    Driven through the detector rather than the recorder, because
    the guard is in the detector and testing the recorder would
    prove only that it records.
    """
    from custom_components.device_sentinel.const import (
        DATA_STORMS,
        STORM_DEVICE_THRESHOLD,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id

    coord._grace_until = T0 + 1000
    for index in range(STORM_DEVICE_THRESHOLD + 2):
        coord._storm_feed(entry_id, f"g{index}", T0)
    assert coord.data.get(DATA_STORMS) == []

    # The same burst after grace is a storm and is recorded.
    coord._storm_active.clear()
    coord._storm_feed_q.clear()
    after = T0 + 2000
    for index in range(STORM_DEVICE_THRESHOLD + 2):
        coord._storm_feed(entry_id, f"d{index}", after)
    assert len(coord.data[DATA_STORMS]) == 1


async def test_a_grace_storm_records_neither_half(hass: HomeAssistant):
    """The closing is not told without its opening.

    An opening held back inside the startup grace while its closing
    is written leaves a sentence saying an integration settled when
    nothing was ever said to have started (rule BRIEF-04).
    """
    from custom_components.device_sentinel.const import (
        DATA_STORMS,
        DATA_SYSTEM_EVENTS,
        STORM_DEVICE_THRESHOLD,
        SYS_STORM_CLOSED,
        SYS_STORM_OPEN,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = T0 + 1000
    for index in range(STORM_DEVICE_THRESHOLD + 2):
        coord._storm_feed(entry_id, f"g{index}", T0)
    coord._sweep_storms(T0 + 60)

    kinds = [row[SYS_KIND] for row in coord.data[DATA_SYSTEM_EVENTS]]
    assert SYS_STORM_OPEN not in kinds
    assert SYS_STORM_CLOSED not in kinds
    assert coord.data.get(DATA_STORMS) == []


async def test_an_exempted_storm_is_closed_not_abandoned(
    hass: HomeAssistant,
):
    """The row is not left open by the early return.

    Once an integration is read as a poller, its feed is never
    sampled again, so nothing would ever finish the storm that was
    open when the verdict landed, and the exemption would go on
    counting rows it could no longer update (rule UP-17).
    """
    from custom_components.device_sentinel.const import (
        DATA_STORMS,
        STORM_DEVICE_THRESHOLD,
        STORM_DURATION,
        STORM_EXEMPT_PER_HOUR,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = 0.0

    at = T0
    for _cycle in range(STORM_EXEMPT_PER_HOUR + 2):
        coord._storm_active.clear()
        coord._storm_feed_q.clear()
        for index in range(STORM_DEVICE_THRESHOLD + 2):
            coord._storm_feed(entry_id, f"d{index}", at)
        coord._sweep_storms(at + 30)
        at += 60

    rows = coord.data[DATA_STORMS]
    assert rows
    assert all(row[STORM_DURATION] is not None for row in rows), (
        "a storm row was left open"
    )
    assert coord._is_polling_integration(entry_id, at)


async def test_the_exemption_ignores_an_unfinished_storm(
    hass: HomeAssistant,
):
    """A row a crash left open cannot be updated, so it cannot count."""
    from custom_components.device_sentinel.const import (
        DATA_STORMS,
        STORM_AT,
        STORM_DOMAIN,
        STORM_DURATION,
        STORM_ENTRY,
        STORM_EXEMPT_PER_HOUR,
    )

    coord = await setup_coordinator(hass)
    coord.data[DATA_STORMS] = [
        {
            STORM_AT: T0 + index,
            STORM_ENTRY: "e1",
            STORM_DOMAIN: "poller",
            STORM_DURATION: None,
        }
        for index in range(STORM_EXEMPT_PER_HOUR + 5)
    ]
    assert not coord._is_polling_integration("e1", T0 + 100)
    for row in coord.data[DATA_STORMS]:
        row[STORM_DURATION] = 5.0
    assert coord._is_polling_integration("e1", T0 + 100)


async def test_a_repeated_storm_reads_as_one_line(hass: HomeAssistant):
    """Twenty reloads in an hour are one sentence, not forty."""
    from custom_components.device_sentinel.const import (
        SYS_DEVICES,
        SYS_STORM_CLOSED,
        SYS_STORM_OPEN,
    )

    coord = await setup_coordinator(hass)
    rows = []
    for index in range(20):
        when = T0 + index * 36
        rows.append(_event(SYS_STORM_OPEN, "tplink_router", when))
        rows.append(
            _event(
                SYS_STORM_CLOSED, "tplink_router", when + 5, duration=5.0
            )
        )
        rows[-1][SYS_DEVICES] = 5
    said = coord._house_sentences(rows)
    assert len(said) == 1
    assert said[0].startswith("tplink_router updated its devices all at once 20 times")
    assert "as many as 5 at a time" in said[0]


async def test_one_storm_is_one_sentence_with_its_size(hass: HomeAssistant):
    """A single burst is one sentence, sized by its own end, and never
    called a reload (rule UP-17)."""
    from custom_components.device_sentinel.const import (
        SYS_DEVICES,
        SYS_STORM_CLOSED,
        SYS_STORM_OPEN,
    )

    coord = await setup_coordinator(hass)
    closed = _event(SYS_STORM_CLOSED, "reolink", T0 + 5, duration=5.0)
    closed[SYS_DEVICES] = 4
    said = coord._house_sentences(
        [_event(SYS_STORM_OPEN, "reolink", T0), closed]
    )
    assert len(said) == 1
    assert said[0].startswith("reolink updated 4 devices at once at ")
    assert "reload" not in said[0] and "settled" not in said[0]


async def test_an_orphan_closing_is_never_spoken(hass: HomeAssistant):
    """Even beside a real storm on the same integration.

    Counting openings per scope is not enough: a genuine mqtt storm and
    an orphan mqtt closing can share a window, and the orphan must still
    not be spoken (rule BRIEF-04).
    """
    from custom_components.device_sentinel.const import (
        SYS_DEVICES,
        SYS_STORM_CLOSED,
        SYS_STORM_OPEN,
    )

    coord = await setup_coordinator(hass)
    good_close = _event(SYS_STORM_CLOSED, "mqtt", T0 + 6, duration=6.0)
    good_close[SYS_DEVICES] = 50
    orphan = _event(SYS_STORM_CLOSED, "mqtt", T0 + 2600, duration=7.0)
    orphan[SYS_DEVICES] = 47
    said = coord._house_sentences(
        [_event(SYS_STORM_OPEN, "mqtt", T0), good_close, orphan]
    )
    assert len(said) == 1
    assert "47 devices" not in " ".join(said)
    assert "50 devices" in " ".join(said)


async def test_a_corrupt_storm_row_cannot_break_the_listener(
    hass: HomeAssistant,
):
    """One malformed row does not stop event processing.

    The exemption is read inside the event listener, so an
    AttributeError there breaks the device that triggered it. The
    restore path beside it checks shape too.
    """
    from custom_components.device_sentinel.const import DATA_STORMS

    coord = await setup_coordinator(hass)
    coord.data[DATA_STORMS] = [
        None,
        "not a row",
        {},
        {"entry_id": "e1", "at": "yesterday"},
        {"entry_id": "e1", "at": T0, "duration": 5.0},
    ]
    assert coord._is_polling_integration("e1", T0 + 10) is False
    assert coord._close_storm_row("nobody", T0, 1.0, 1) is False
    coord._trim_storms(T0 + 10)
    assert coord.data[DATA_STORMS] == [
        {"entry_id": "e1", "at": T0, "duration": 5.0}
    ]


def test_an_absurd_uptime_is_refused():
    """An infinity would put the broker's start before the epoch."""
    from custom_components.device_sentinel import transport_mqtt

    read = transport_mqtt._uptime_seconds
    assert read("12355 seconds") == 12355.0
    assert read("0 seconds") == 0.0
    assert read("1e400 seconds") is None
    assert read("nan seconds") is None
    assert read("-1 seconds") is None
    assert read("999999999999999 seconds") is None


async def test_a_poller_is_recognized_once_and_stays_recognized(
    hass: HomeAssistant,
):
    """A poller stays a poller while it keeps storming (rule UP-17).

    An integration read as a poller and never fed again stops
    accruing history, its rows age out of the hour, the verdict
    lapses, and it storms ten more times: exactly ten storms an hour,
    which is the exemption threshold rather than anything the
    integration is doing.

    Four hours of a burst every 36 seconds, the integration's own
    cadence.
    """
    from custom_components.device_sentinel.const import (
        DATA_STORMS,
        DATA_SYSTEM_EVENTS,
        STORM_DEVICE_THRESHOLD,
        STORM_EXEMPT_PER_HOUR,
        SYS_STORM_OPEN,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = 0.0
    before = len(coord.data.get(DATA_SYSTEM_EVENTS) or [])

    at = T0
    for _cycle in range(400):
        coord._storm_active.clear()
        coord._storm_feed_q.clear()
        for index in range(STORM_DEVICE_THRESHOLD + 2):
            coord._storm_feed(entry_id, f"d{index}", at)
        coord._sweep_storms(at + 30)
        at += 36

    events = [
        row
        for row in coord.data[DATA_SYSTEM_EVENTS][before:]
        if row[SYS_KIND] == SYS_STORM_OPEN
    ]
    # Announced while it was still an unknown integration, and never
    # again once it was read as a poller.
    assert len(events) == STORM_EXEMPT_PER_HOUR, (
        f"a poller announced {len(events)} storms over four hours"
    )
    assert coord._is_polling_integration(entry_id, at)
    # Counting continued, which is what makes the verdict hold.
    assert len(coord.data[DATA_STORMS]) > STORM_EXEMPT_PER_HOUR * 4


async def test_an_integration_that_settles_stops_being_a_poller(
    hass: HomeAssistant,
):
    """The recompute still does its job in the other direction."""
    from custom_components.device_sentinel.const import (
        STORM_DEVICE_THRESHOLD,
        STORM_EXEMPT_PER_HOUR,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = 0.0

    at = T0
    for _cycle in range(STORM_EXEMPT_PER_HOUR + 4):
        coord._storm_active.clear()
        coord._storm_feed_q.clear()
        for index in range(STORM_DEVICE_THRESHOLD + 2):
            coord._storm_feed(entry_id, f"d{index}", at)
        coord._sweep_storms(at + 30)
        at += 60
    assert coord._is_polling_integration(entry_id, at)

    # It stops storming. An hour later the verdict lapses on its own.
    assert not coord._is_polling_integration(entry_id, at + 3700)


async def test_a_poller_stamps_no_episode(hass: HomeAssistant):
    """Its devices learn their poll cadence as rhythm.

    That is the point of recognizing a poller, and the half that must
    survive (rule UP-17).
    """
    from custom_components.device_sentinel.const import (
        STORM_DEVICE_THRESHOLD,
        STORM_EXEMPT_PER_HOUR,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = 0.0
    stamped: list[str] = []
    coord._stamp_intervention = lambda *a, **k: stamped.append(a[0])

    at = T0
    for _cycle in range(STORM_EXEMPT_PER_HOUR + 6):
        coord._storm_active.clear()
        coord._storm_feed_q.clear()
        for index in range(STORM_DEVICE_THRESHOLD + 2):
            coord._storm_feed(entry_id, f"d{index}", at)
        coord._sweep_storms(at + 30)
        at += 60

    assert len(stamped) == STORM_EXEMPT_PER_HOUR, (
        "a poller kept stamping interventions after being recognised"
    )


async def test_a_poller_says_nothing_in_the_log(
    hass: HomeAssistant, caplog
):
    """The debug line is the fourth surface a poller is silent on
    (rule UP-17).

    The opening event, the closing event and the episode stamp are
    the other three. A poller can write hundreds of debug lines in a
    few hours, in a log a person reads to find out what is wrong. An
    integration whose bursts are its own polling cadence is behaving
    normally, and normal behavior is not information.
    """
    from custom_components.device_sentinel.const import (
        STORM_DEVICE_THRESHOLD,
        STORM_EXEMPT_PER_HOUR,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = 0.0

    at = T0
    for _cycle in range(STORM_EXEMPT_PER_HOUR):
        coord._storm_active.clear()
        coord._storm_feed_q.clear()
        for index in range(STORM_DEVICE_THRESHOLD + 2):
            coord._storm_feed(entry_id, f"d{index}", at)
            storm = coord._storm_active.get(entry_id)
            if storm is not None:
                storm["stamps"] += 1
        coord._sweep_storms(at + 30)
        at += 60
    assert coord._is_polling_integration(entry_id, at)

    # Now it is a known poller. Everything after this is its cadence.
    with caplog.at_level(logging.DEBUG, logger="custom_components.device_sentinel"):
        caplog.clear()
        for _cycle in range(4):
            coord._storm_active.clear()
            coord._storm_feed_q.clear()
            for index in range(STORM_DEVICE_THRESHOLD + 2):
                coord._storm_feed(entry_id, f"d{index}", at)
                storm = coord._storm_active.get(entry_id)
                if storm is not None:
                    storm["stamps"] += 1
            coord._sweep_storms(at + 30)
            at += 60
    assert "Storm on" not in caplog.text, (
        "a reclassified poller went on announcing every burst"
    )


async def test_a_real_storm_still_says_so_and_no_longer_claims_an_exclusion(
    hass: HomeAssistant, caplog
):
    """The half that must survive the gate.

    A hub reconnecting is not normal and stays in the log. A storm
    excludes nothing from learning, since taint is the only exclusion
    left, so the count is named for what it is (rule FRZ-12).
    """
    from custom_components.device_sentinel.const import (
        STORM_DEVICE_THRESHOLD,
    )

    coord = await setup_coordinator(hass)
    entry_id = coord.entry.entry_id
    coord._grace_until = 0.0

    with caplog.at_level(logging.DEBUG, logger="custom_components.device_sentinel"):
        for index in range(STORM_DEVICE_THRESHOLD + 2):
            coord._storm_feed(entry_id, f"d{index}", T0)
            storm = coord._storm_active.get(entry_id)
            if storm is not None:
                storm["stamps"] += 1
        coord._sweep_storms(T0 + 30)

    assert "Storm on" in caplog.text
    assert "report(s) inside the burst" in caplog.text
    assert "excluded from learning" not in caplog.text


async def test_storm_rows_are_trimmed_at_one_hour(hass: HomeAssistant):
    """Nothing reads them past an hour, so nothing keeps them past
    one. The daily record is the storm tally (rule UP-17)."""
    from custom_components.device_sentinel.const import (
        DATA_STORMS,
        STORM_KEEP_SECONDS,
    )

    coord = await setup_coordinator(hass)
    coord.data[DATA_STORMS] = [
        {"at": T0 - STORM_KEEP_SECONDS - 60, "entry_id": "e", "duration": 5.0},
        {"at": T0 - 600, "entry_id": "e", "duration": 5.0},
    ]
    coord._trim_storms(T0)
    assert len(coord.data[DATA_STORMS]) == 1
    assert STORM_KEEP_SECONDS == 3600.0


def test_an_unclosed_window_does_not_stay_open_forever():
    """A bridge outage from weeks ago does not explain today's
    recoveries (rule STOR-18).

    An opening whose closing was never written would stay open with no
    upper bound, and attribute() prefers the earliest window, so an
    ancient orphan would beat every real candidate.
    """
    events = [
        {SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m", SYS_WHEN: T0},
        {SYS_KIND: SYS_RESTART, SYS_SCOPE: "system",
         SYS_WHEN: T0 + 100, SYS_DURATION: 30.0},
    ]
    wins = [w for w in attribution.windows(events)
            if w.kind == SYS_BRIDGE_DOWN]
    assert len(wins) == 1
    assert wins[0].end == T0 + 100, "the restart did not bound it"
    assert wins[0].inferred_end is True
    # A recovery a day later is not explained by it.
    assert attribution.attribute(
        attribution.windows(events), "mqtt", "z2m",
        T0 + 86400, T0 + 86500,
    ) is None


def test_the_same_thing_opening_again_bounds_the_last_one():
    """A bridge cannot go down twice without coming up in between,
    so the second opening is proof the first ended."""
    events = [
        {SYS_KIND: SYS_STORM_OPEN, SYS_SCOPE: "tplink_router",
         SYS_WHEN: T0},
        {SYS_KIND: SYS_STORM_OPEN, SYS_SCOPE: "tplink_router",
         SYS_WHEN: T0 + 36},
    ]
    wins = attribution.windows(events)
    first, second = wins[0], wins[1]
    assert first.end == T0 + 36 and first.inferred_end is True
    assert second.end is None and second.inferred_end is False


def test_a_window_with_nothing_after_it_stays_open():
    """A bridge that is down right now is in effect, and bounding it
    would lose the true attribution this file exists for."""
    events = [{SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m", SYS_WHEN: T0}]
    win = attribution.windows(events)[0]
    assert win.end is None and win.inferred_end is False
    assert win.in_effect_at(T0 + 86400) is True


def test_an_observed_pair_is_not_marked_inferred():
    """The ordinary case has to stay ordinary."""
    events = [
        {SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m", SYS_WHEN: T0},
        {SYS_KIND: SYS_BRIDGE_UP, SYS_SCOPE: "z2m",
         SYS_WHEN: T0 + 175, SYS_DURATION: 175.0},
    ]
    win = attribution.windows(events)[0]
    assert win.end == T0 + 175
    assert win.inferred_end is False
    assert attribution.phrase(win) == (
        "the z2m bridge going down and coming back"
    )


def test_an_inferred_end_never_claims_a_recovery():
    """Device Sentinel knows it ended, not that it came back
    (rule STOR-18)."""
    events = [
        {SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m", SYS_WHEN: T0},
        {SYS_KIND: SYS_RESTART, SYS_SCOPE: "system",
         SYS_WHEN: T0 + 100, SYS_DURATION: 30.0},
    ]
    win = attribution.windows(events)[0]
    assert attribution.phrase(win) == "the z2m bridge going down"
    assert "coming back" not in attribution.phrase(win)


def test_a_device_silenced_at_the_moment_it_opened_keeps_its_cause():
    """Bounding rather than discarding, so a true attribution
    survives. The orphan still explains what it really caused."""
    events = [
        {SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m", SYS_WHEN: T0},
        {SYS_KIND: SYS_RESTART, SYS_SCOPE: "system",
         SYS_WHEN: T0 + 100, SYS_DURATION: 30.0},
    ]
    win = attribution.attribute(
        attribution.windows(events), "mqtt", "z2m", T0 + 5, T0 + 60
    )
    assert win is not None and win.kind == SYS_BRIDGE_DOWN


# ------------------------- a closing lands on the window it closes

def test_a_closing_count_lands_on_the_window_it_closes() -> None:
    """A closing's count goes to the window it closes.

    A bridge goes down with no count, comes back carrying one, and a
    second bridge goes down afterwards. The count belongs to the
    window that closed, not to whichever window happens to be the
    most recently opened one when the closing arrives.
    """
    # The second window opens before the closing arrives, which is
    # what separates the popped window from the most recently opened
    # one. With them in the other order the fault is invisible, and
    # that ordering is how the first draft of this test passed
    # against the fault it exists for.
    found = attribution.windows(
        [
            _row(SYS_BRIDGE_DOWN, "z2m", T0),
            _row(SYS_BRIDGE_DOWN, "zha", T0 + 300.0),
            _row(SYS_BRIDGE_UP, "z2m", T0 + 600.0, devices=74),
        ]
    )
    by_scope = {(w.kind, w.scope): w for w in found}
    closed = by_scope[(SYS_BRIDGE_DOWN, "z2m")]
    still_open = by_scope[(SYS_BRIDGE_DOWN, "zha")]

    assert closed.end == T0 + 600.0
    assert closed.devices == 74
    # The window still open when the closing arrived must not have
    # taken the count that belonged to the one that closed.
    assert still_open.devices is None
    assert still_open.end is None


def test_a_closing_count_does_not_overwrite_an_opening_count() -> None:
    """An opening that carried its own count keeps it.

    The closing count fills a gap; it does not correct a figure the
    opening already recorded.
    """
    found = attribution.windows(
        [
            _row(SYS_BRIDGE_DOWN, "z2m", T0, devices=12),
            _row(SYS_BRIDGE_UP, "z2m", T0 + 600.0, devices=74),
        ]
    )
    opening = next(w for w in found if w.kind == SYS_BRIDGE_DOWN)
    assert opening.devices == 12


def test_a_closing_with_no_open_window_changes_nothing() -> None:
    """A bridge that comes back without ever being seen to go down.

    Nothing is popped, so nothing is written, and the walk does not
    reach for the last window it happens to hold.
    """
    found = attribution.windows(
        [
            _row(SYS_BRIDGE_DOWN, "zha", T0),
            _row(SYS_BRIDGE_UP, "z2m", T0 + 600.0, devices=74),
        ]
    )
    orphan = next(w for w in found if w.scope == "zha")
    assert orphan.devices is None
    assert orphan.end is None


# ---------------------------------------------- corrupted rows are skipped


def test_a_type_corrupted_row_is_skipped_not_fatal() -> None:
    """A log row that storage damage gave the wrong types.

    Three shapes: a string timestamp crashes the sort, a string
    duration crashes the restart arithmetic, and a list kind crashes
    the pairing lookup. Storage repairs such damage where it is found
    (rule STOR-09); a row that reaches the builder anyway is skipped,
    one attribution is lost, and everything readable still builds.
    """
    log = [
        _row(SYS_BRIDGE_DOWN, "z2m", T0),
        {SYS_KIND: SYS_BRIDGE_UP, SYS_SCOPE: "z2m", SYS_WHEN: "later"},
        {SYS_KIND: ["bridge_down"], SYS_SCOPE: "zha", SYS_WHEN: T0},
        {SYS_KIND: SYS_RESTART, SYS_SCOPE: "", SYS_WHEN: T0 + 60.0,
         SYS_DURATION: "x"},
        "not a row at all",
    ]
    found = attribution.windows(log)
    kinds = sorted(w.kind for w in found)
    assert kinds == [SYS_BRIDGE_DOWN, SYS_RESTART]
    restart = next(w for w in found if w.kind == SYS_RESTART)
    assert restart.start == T0 + 60.0


def test_a_timestamp_that_is_not_a_moment_is_skipped() -> None:
    """The same real-moment test the outage onset uses: a number,
    not a bool, greater than zero."""
    for stamp in (True, False, 0, -5.0, None, "yesterday", [T0]):
        found = attribution.windows(
            [{SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m",
              SYS_WHEN: stamp}]
        )
        assert found == []


def test_a_wrong_typed_duration_reads_as_zero() -> None:
    """The restart window then covers the restart moment itself,
    exactly as a missing duration does."""
    with_junk = attribution.windows(
        [{SYS_KIND: SYS_RESTART, SYS_SCOPE: "", SYS_WHEN: T0,
          SYS_DURATION: {"deep": 1}}]
    )
    with_none = attribution.windows(
        [{SYS_KIND: SYS_RESTART, SYS_SCOPE: "", SYS_WHEN: T0}]
    )
    assert with_junk[0].start == with_none[0].start == T0


# Whole-stack outages, on the coordinators that report their own
# liveness. Both cases assert the same thing from opposite ends: an
# opening a stack outage explains is not a mystery, and never reaches
# the repeat-offender table (rule BRIEF-09).


def _stack_fleet(hass, count, prefix, domain, z2m=False):
    """Register a fleet under one integration.

    With z2m, the identifiers carry the shape Zigbee2MQTT publishes
    through MQTT discovery, which is what makes the stack own the
    device. A plain mqtt identifier is not Z2M's and must not be read
    as one.
    """
    source = MockConfigEntry(domain=domain, title=f"{domain} source")
    source.add_to_hass(hass)
    registry = dr.async_get(hass)
    entities = er.async_get(hass)
    made = []
    for index in range(count):
        uid = (
            f"zigbee2mqtt_0x{index:016x}" if z2m else f"{prefix}{index}"
        )
        device = registry.async_get_or_create(
            config_entry_id=source.entry_id,
            identifiers={(domain, uid)},
            name=f"{prefix.upper()} {index}",
        )
        entities.async_get_or_create(
            "sensor", domain, uid,
            device_id=device.id, config_entry=source,
        )
        made.append(device)
    return made


async def test_a_coordinator_outage_explains_every_device_behind_it(
    hass: HomeAssistant,
):
    """Thirty ZHA devices drop across three restarts.

    None may reach the repeat table. An explained opening is not a
    mystery, however many times it repeats.
    """
    devices = _stack_fleet(hass, 30, "zha", "zha")
    coord = await setup_coordinator(hass)
    coord._rebuild_registry_view()

    now = dt_util.utcnow().timestamp()
    events = []
    incidents = []
    for round_index in range(3):
        at = now - 300000.0 + round_index * 90000.0
        events.append(
            {SYS_WHEN: at, SYS_KIND: SYS_RESTART, SYS_SCOPE: "system"}
        )
        for device in devices:
            incidents.append(
                _incident(device.id, device.name, at + 5.0)
            )
    coord.data[DATA_INCIDENTS] = incidents
    coord.data[DATA_SYSTEM_EVENTS] = events

    assert coord._repeat_offender_rows(now) == []


async def test_a_bridge_flapping_all_night_explains_its_devices(
    hass: HomeAssistant,
):
    """Twelve bridge cycles, forty devices going with each.

    480 openings, every one caused. The repeat table stays empty and
    the brief carries no Repeat Offenders section at all.
    """
    devices = _stack_fleet(hass, 40, "z2m", "mqtt", z2m=True)
    coord = await setup_coordinator(hass)
    coord._rebuild_registry_view()

    now = dt_util.utcnow().timestamp()
    events = []
    incidents = []
    for cycle in range(12):
        down = now - 80000.0 + cycle * 6000.0
        up = down + 1200.0
        events.append(
            {SYS_WHEN: down, SYS_KIND: SYS_BRIDGE_DOWN, SYS_SCOPE: "z2m"}
        )
        events.append(
            {
                SYS_WHEN: up,
                SYS_KIND: SYS_BRIDGE_UP,
                SYS_SCOPE: "z2m",
                SYS_DURATION: 1200.0,
            }
        )
        for device in devices:
            incidents.append(
                _incident(device.id, device.name, down + 10.0)
            )
            incidents.append(
                _incident(
                    device.id, device.name, up + 10.0,
                    event=INCIDENT_RESOLVED,
                )
            )
    coord.data[DATA_INCIDENTS] = incidents
    coord.data[DATA_SYSTEM_EVENTS] = events

    assert coord._repeat_offender_rows(now) == []


# ------------------------------- outages this file had never heard of


async def test_a_wifi_outage_explains_the_devices_it_took_down(
    hass: HomeAssistant,
):
    """A Wi-Fi outage explains the devices it took down (rule BRIEF-05).

    An outage that is recorded but not matched explains nothing, so a
    Repeat Offenders table can list three presence sensors that failed
    during it, each correlated with the other two, four lines below
    the outage itself.

    A network outage reaches every integration, because what failed
    is the transport under all of them rather than any one stack.
    """
    devices = _stack_fleet(hass, 3, "hk", "homekit_controller")
    coord = await setup_coordinator(hass)
    coord._rebuild_registry_view()

    now = dt_util.utcnow().timestamp()
    events, incidents = [], []
    for round_index in range(3):
        at = now - 300000.0 + round_index * 90000.0
        events.append({SYS_WHEN: at, SYS_KIND: SYS_WIFI_DOWN,
                       SYS_SCOPE: "wifi"})
        events.append({SYS_WHEN: at + 480.0, SYS_KIND: SYS_WIFI_UP,
                       SYS_SCOPE: "wifi"})
        for device in devices:
            incidents.append(_incident(device.id, device.name, at + 5.0))
    coord.data[DATA_INCIDENTS] = incidents
    coord.data[DATA_SYSTEM_EVENTS] = events

    assert coord._repeat_offender_rows(now) == []


async def test_an_integration_outage_explains_its_own_devices_only(
    hass: HomeAssistant,
):
    """An integration outage explains its own devices (rule BRIEF-05).

    Scoped to its own domain, unlike the network: an integration
    falling says nothing about a device belonging to another one, and
    excusing those would hide real faults behind an unrelated outage.
    """
    mine = _stack_fleet(hass, 3, "zw", "zwave_js")
    theirs = _stack_fleet(hass, 3, "mq", "mqtt")
    coord = await setup_coordinator(hass)
    coord._rebuild_registry_view()

    now = dt_util.utcnow().timestamp()
    events, incidents = [], []
    for round_index in range(3):
        at = now - 300000.0 + round_index * 90000.0
        events.append({SYS_WHEN: at, SYS_KIND: SYS_INTEGRATION_DOWN,
                       SYS_SCOPE: "zwave_js"})
        events.append({SYS_WHEN: at + 600.0, SYS_KIND: SYS_INTEGRATION_UP,
                       SYS_SCOPE: "zwave_js"})
        for device in mine + theirs:
            incidents.append(_incident(device.id, device.name, at + 5.0))
    coord.data[DATA_INCIDENTS] = incidents
    coord.data[DATA_SYSTEM_EVENTS] = events

    rows = coord._repeat_offender_rows(now)
    named = {row["name"] for row in rows}
    for device in mine:
        assert device.name not in named, device.name
    for device in theirs:
        assert device.name in named, device.name


def test_both_outages_build_a_window() -> None:
    """The unit beneath both cases: a pair that is not in the map
    builds nothing at all, so an outage missing from it explains
    nothing (rule BRIEF-05)."""
    for down, up, scope in (
        (SYS_WIFI_DOWN, SYS_WIFI_UP, "wifi"),
        (SYS_INTEGRATION_DOWN, SYS_INTEGRATION_UP, "zwave_js"),
    ):
        wins = attribution.windows([
            {SYS_KIND: down, SYS_SCOPE: scope, SYS_WHEN: 1_000_000.0},
            {SYS_KIND: up, SYS_SCOPE: scope, SYS_WHEN: 1_000_480.0},
        ])
        assert len(wins) == 1, down
        assert wins[0].in_effect_at(1_000_120.0), down
        assert wins[0].covers(scope, scope), down


async def test_a_frozen_device_is_matched_from_its_last_report_not_its_listing(
    hass: HomeAssistant, freezer, monkeypatch
):
    """A frozen device is listed when its wait runs out, hours after its
    last report. Matched from the listing, a restart 48 seconds later
    read as what silenced it, and the pairing window a person opened to
    bring it back was never asked. Matched from its last report, nothing
    was under way then, so the pairing window around its return is
    credited, as it is for devices re-paired before it (rules BRIEF-05,
    FRZ-16)."""
    from datetime import datetime, timezone

    from custom_components.device_sentinel.const import (
        DATA_DEVICES,
        DEV_LAST_ACTIVITY,
        FREEZE_CATEGORY_FROZEN,
        RECOVERY_CAUSE_PAIRING,
    )

    coord = await setup_coordinator(hass)
    coord._watched["door"] = "mqtt"
    # Behind the house's Zigbee2MQTT bridge, as Door Entryway is.
    monkeypatch.setattr(coord, "_stack_for_device", lambda device_id: "z2m")
    last_report = T0
    listed = T0 + 7582.0  # 08:11:02 to 10:17:24
    restart_end = listed + 77.0  # down 10:18:12 to 10:18:41
    pair_open = listed + 84305.0  # 09:42:29 the next day
    back = pair_open + 138.0  # 09:44:47
    coord.data[DATA_DEVICES]["door"] = {DEV_LAST_ACTIVITY: last_report}
    # The record is trimmed by the real clock, so the test runs at its day.
    freezer.move_to(datetime.fromtimestamp(listed, timezone.utc))
    coord.data[DATA_SYSTEM_EVENTS] = [
        _event(SYS_RESTART, "system", restart_end, duration=29.0),
        _event(SYS_PAIRING_OPEN, "z2m", pair_open),
        _event(SYS_PAIRING_CLOSED, "z2m", pair_open + 254.0, duration=254.0),
    ]
    coord._record_incident(
        "door", "Door Entryway", FREEZE_CATEGORY_FROZEN, INCIDENT_OPENED,
        since=listed, at=listed,
    )
    freezer.move_to(datetime.fromtimestamp(back, timezone.utc))
    assert coord._recovery_cause("door", listed) == RECOVERY_CAUSE_PAIRING
    # The brief asks the same question of the same row and agrees.
    opened = coord.data[DATA_INCIDENTS][-1]
    closed = _incident("door", "Door Entryway", back, event=INCIDENT_RESOLVED)
    closed[INC_KIND] = FREEZE_CATEGORY_FROZEN
    spans = attribution.windows(coord.data[DATA_SYSTEM_EVENTS])
    window = attribution.attribute(
        spans, "mqtt", coord._stack_for_device("door"),
        coord._quiet_from(opened), back, "door",
    )
    assert window is not None and window.kind == SYS_PAIRING_OPEN


async def test_a_frozen_opening_keeps_its_last_report_only_when_it_makes_sense(
    hass: HomeAssistant, freezer
):
    """The last report is kept on a frozen opening only when it is a real
    moment before the opening; an unavailable opening, or a device with
    no report, carries none, and a row without it is matched from when
    it was written, as before (rule BRIEF-05)."""
    from custom_components.device_sentinel.const import (
        DATA_DEVICES,
        DEV_LAST_ACTIVITY,
        FREEZE_CATEGORY_FROZEN,
        INC_QUIET_FROM,
    )

    from datetime import datetime, timezone

    coord = await setup_coordinator(hass)
    coord._watched["a"] = "mqtt"
    freezer.move_to(datetime.fromtimestamp(T0, timezone.utc))
    for last, kept in ((T0 - 600, True), (None, False), (T0 + 60, False), ("x", False)):
        coord.data[DATA_DEVICES]["a"] = {DEV_LAST_ACTIVITY: last}
        coord.data[DATA_INCIDENTS] = []
        coord._record_incident(
            "a", "A", FREEZE_CATEGORY_FROZEN, INCIDENT_OPENED, since=T0, at=T0,
        )
        row = coord.data[DATA_INCIDENTS][-1]
        assert (INC_QUIET_FROM in row) is kept, (last, row)
        assert coord._quiet_from(row) == (last if kept else T0)
    coord.data[DATA_INCIDENTS] = []
    coord._record_incident("a", "A", "unavailable", INCIDENT_OPENED, at=T0)
    assert INC_QUIET_FROM not in coord.data[DATA_INCIDENTS][-1]


async def test_a_past_day_counts_nothing_that_came_after_it(hass: HomeAssistant):
    """Friday's page counted a freeze from Saturday's early hours and read
    "Dec 19 to Dec 26" (rule BRIEF-09). A past day asks as of its end."""
    [device] = _stack_fleet(hass, 1, "zw", "zwave_js")
    coord = await setup_coordinator(hass)
    coord._rebuild_registry_view()
    end = dt_util.utcnow().timestamp() - 86400.0
    times = [end - 200000.0, end - 100000.0, end - 10.0, end + 3600.0]
    coord.data[DATA_INCIDENTS] = [_incident(device.id, device.name, at) for at in times]
    coord.data[DATA_SYSTEM_EVENTS] = []
    [row] = coord._repeat_offender_rows(end)
    assert row["n"] == 3 and max(row["whens"]) <= end
    [today] = coord._repeat_offender_rows(end + 86400.0)
    assert today["n"] == 4
