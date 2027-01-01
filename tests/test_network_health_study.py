# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_network_health_study.py, Version: 0.33.14 (2026-12-31)

"""What each Zigbee and Z-Wave network says about itself, counted (rule STACK-26).

The lines are in the shapes Zigbee2MQTT writes, with invented
device names. They arrive through Home Assistant's real MQTT
integration.
"""

from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_mqtt_message

from custom_components.device_sentinel.const import (
    CONF_EXTENDED_DIAGNOSTICS,
    CONF_SHARE_NAMES,
    DATA_NETWORK_STUDY,
    NETWORK_STUDY_EVENTS,
    STACK_Z2M,
)
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics
from custom_components.device_sentinel.study_network import (
    FIELDS,
    clean_network_study,
    line_writer,
    read_line,
)

from .response_house import response_house

pytestmark = pytest.mark.parametrize("expected_lingering_timers", [True])

STUDY = {CONF_EXTENDED_DIAGNOSTICS: True}
OFF = {**STUDY, "measure_network_health": False}
ZCL = (
    '{"timeout":10000,"disableResponse":false,"disableRecovery":false,"disableDefaultResponse":false,"direction":0,'
    '"reservedBits":0,"writeUndiv":false}'
)
TIMED_OUT = (
    ' failed ({"target":59217,"apsFrame":{"profileId":260,"clusterId":6,"sourceEndpoint":1,"destinationEndpoint":1,'
    '"options":4416,"groupId":0,"sequence":161},"zclFrameType":0,"zclSequence":25,"commandIdentifier":11} timed out after 10000ms)'
)
FAILED = f"z2m: Publish 'set' 'state' to 'Hall Light' failed: 'Error: ZCL command 0x00bb/1 genOnOff.off({{}}, {ZCL}){TIMED_OUT}'"
PING = 'z2m: Failed to ping \'Hall Light\' (attempt N/2, ZCL command 0x00bb/1 genBasic.read(["zclVersion"], ' + ZCL + ")" + TIMED_OUT + ")"
ROUTE = 'zh:ember:ezsp: Received network/route error ROUTE_ERROR_MANY_TO_ONE_ROUTE_FAILURE for "52853".'
NCP = "zh:ember: [NCP COUNTERS] 2406,549,45735,683,140,10,4,1,863,443,0,5,77,7,0,54,0,2" + ",0" * 24
ASH = "zh:ember: [ASH COUNTERS] 12310,2864,482,2381,0,3,0,0,69561,2381,2380,0,0,0,0,0,1,2,0,0,0,0,0,0,0,0,4"


def _log(hass: HomeAssistant, message: str, level: str = "error", base: str = "zigbee2mqtt") -> None:
    namespace = message.split(": ")[0]
    async_fire_mqtt_message(
        hass, f"{base}/bridge/logging", json.dumps({"message": message, "level": level, "namespace": namespace})
    )


def _health(hass: HomeAssistant, at: float, uptime: int, devices: dict, retain: bool = False, queued: int = 0) -> None:
    async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/health", json.dumps({
        "response_time": round(at * 1000), "process": {"uptime_sec": uptime},
        "mqtt": {"connected": True, "queued": queued, "published": 674, "received": 704},
        "devices": {
            address: {"messages": m, "messages_per_sec": 0.01, "leave_count": left, "network_address_changes": changed}
            for address, (m, left, changed) in devices.items()
        },
    }), retain=retain)


async def _house(hass: HomeAssistant, freezer, options: dict | None = None) -> SimpleNamespace:
    house = await response_house(hass, STUDY if options is None else options)
    reader = house.coord._bridge_readers[STACK_Z2M]
    async_fire_mqtt_message(hass, "zigbee2mqtt/bridge/health", "{}")
    reader._on_devices(SimpleNamespace(payload=json.dumps([
        {"friendly_name": "Coordinator", "ieee_address": "0x0001", "type": "Coordinator", "network_address": 0},
        {"friendly_name": "Hall Light", "ieee_address": "0x00bb", "type": "Router", "network_address": 52853},
    ])))
    house.coord._netstudy_tick(1000.0)
    await hass.async_block_till_done()
    return house


def _z2m(coord) -> dict:
    return coord.netstudy_download()["networks"]["z2m"]


def _hours(part: dict) -> dict[str, int]:
    total: dict[str, int] = {}
    for row in part["hours"].values():
        for field, count in row.items():
            total[field] = total.get(field, 0) + count
    return total


def _device(part: dict, name: str) -> dict[str, int]:
    row = next(row for row in part["devices"] if row["name"] == name)
    total: dict[str, int] = {}
    for day in row["days"].values():
        for field, count in day.items():
            total[field] = total.get(field, 0) + count
    return total


# ------------------------------------------------------------- the lines


@pytest.mark.parametrize(("message", "found"), [
    (FAILED, {"add": {"commands_failed": 1}, "name": "Hall Light", "event": "no answer in time"}),
    (FAILED.replace("'set'", "'get'"), {"add": {"reads_failed": 1}, "name": "Hall Light", "event": "no answer in time"}),
    # An older version, with nothing before the words.
    (FAILED.removeprefix("z2m: "), {"add": {"commands_failed": 1}, "name": "Hall Light", "event": "no answer in time"}),
    # A name with an apostrophe, and one that says "failed".
    (FAILED.replace("Hall Light", "Randy's 'failed' Lamp"),
     {"add": {"commands_failed": 1}, "name": "Randy's 'failed' Lamp", "event": "no answer in time"}),
    ("z2m: Publish 'set' 'state' to 'Lamp' failed: 'Error: ZCL command 0x1/1 failed (Data request failed with error: "
     "'No network route' (205))'", {"add": {"commands_failed": 1}, "name": "Lamp", "event": "no route"}),
    ("z2m: Publish 'set' 'state' to 'Lamp' failed: 'Error: something new'",
     {"add": {"commands_failed": 1}, "name": "Lamp", "event": "other"}),
    (PING.replace("attempt N", "attempt 1"), {"add": {"pings_failed": 1}, "name": "Hall Light"}),
    (PING.replace("attempt N", "attempt 2"), {"add": {"pings_failed": 1, "not_answering": 1}, "name": "Hall Light", "event": "did not answer"}),
    ("z2m: Failed to read state of 'Hall Light' after reconnect (ZCL command 0x00bb/1 genOnOff.read",
     {"add": {"reads_after_reconnect_failed": 1}, "name": "Hall Light"}),
    ("z2m: Failed to configure 'Hall Light', attempt 2 (Error: ZCL command 0x00bb/1",
     {"add": {"setup_failed": 1}, "name": "Hall Light", "event": "could not be set up"}),
    ("z2m: Successfully configured 'Hall Light' (definition v0.0.0)", {"add": {"set_up": 1}, "name": "Hall Light", "event": "was set up"}),
    ("z2m: Adapter disconnected, stopping", {"add": {"coordinator_lost": 1}, "who": "the coordinator", "event": "was lost"}),
    ("zhc:tuya: Failed to sync time with 'Hall Light' (Error: ZCL command 0x00bb/1", {"add": {"time_not_given": 1}, "name": "Hall Light"}),
    # What Zigbee2MQTT would not send.
    ("z2m: Entity 'Hall Lamp' is unknown", {"add": {"commands_refused": 1}, "name": "Hall Lamp", "event": "no such device"}),
    ("z2m: Cannot publish to unsupported device 'Hall Light'",
     {"add": {"commands_refused": 1}, "name": "Hall Light", "event": "device not supported"}),
    ("z2m: Device 'Hall Light' has no endpoint 'l3'",
     {"add": {"commands_refused": 1}, "name": "Hall Light", "event": "no such part of the device"}),
    ("z2m: No converter available for 'color' on 'Hall Light': ({\"x\":1})",
     {"add": {"commands_refused": 1}, "name": "Hall Light", "event": "nothing the device can do"}),
    ("z2m: Failed to interview 'Hall Light', device has not successfully been paired",
     {"add": {"interviews_failed": 1}, "name": "Hall Light", "event": "could not be paired"}),
    ("z2m: Request 'zigbee2mqtt/bridge/request/device/ota_update/update' failed with error: 'OTA update of 'Hall Light' failed (Timeout)'",
     {"add": {"updates_failed": 1}, "name": "Hall Light", "event": "could not be updated"}),
    ("z2m: Request 'zigbee2mqtt/bridge/request/device/ota_update/update' failed with error: "
     "'Update of 'Hall Light' failed (No image currently available)'",
     {"add": {"updates_failed": 1}, "name": "Hall Light", "event": "could not be updated"}),
    # The coordinator's own trouble.
    ("zh:ember:ezsp: An ID conflict was detected for network address '52853'. Corresponding devices kicked from the network.",
     {"add": {"address_conflicts": 1}, "address": 52853, "event": "shared an address"}),
    ("zh:ember:uart:ash: NOT READY - Signaling adapter", {"add": {"coordinator_busy": 1}, "who": "the coordinator"}),
    ("zh:ember:ezsp: Adapter queue full (counter: 3). [FRAME: ID=52", {"add": {"coordinator_busy": 1}, "who": "the coordinator"}),
    ("zh:ember:uart:ash: ASH disconnected | Adapter status: ASH_NCP_FATAL_ERROR",
     {"add": {"coordinator_errors": 1}, "who": "the coordinator", "event": "failed"}),
    ("z2m: Device 'Hall Light' left the network",
     {"add": {"left_the_network": 1}, "name": "Hall Light", "event": "left the network"}),
    (ROUTE, {"add": {"route_failed_many_to_one": 1}, "address": 52853}),
    (ROUTE.replace("MANY_TO_ONE_ROUTE_FAILURE", "SOURCE_ROUTE_FAILURE"), {"add": {"route_failed_source": 1}, "address": 52853}),
    (ROUTE.replace("MANY_TO_ONE_ROUTE_FAILURE", "INDIRECT_TRANSACTION_EXPIRY"),
     {"add": {"route_held_message_expired": 1}, "address": 52853}),
    (ROUTE.replace("MANY_TO_ONE_ROUTE_FAILURE", "NON_TREE_LINK_FAILURE"), {"add": {"route_failed_other": 1}, "address": 52853}),
])
def test_each_line_counts_as_what_it_says(message, found):
    assert read_line(message) == found


@pytest.mark.parametrize(("error", "why"), [
    # A Texas Instruments coordinator.
    ("Data request failed with error: 'MAC_NO_ACK' (0xe9)", "not acknowledged"),
    ("Data request failed with error: 'NWK_NO_ACK' (0xd1)", "not acknowledged"),
    ("Data request failed with error: 'APS_NO_ACK' (0xb7)", "not acknowledged"),
    ("Data request failed with error: 'NWK_NO_ROUTE' (0xcd)", "no route"),
    ("Data request failed with error: 'MAC_CHANNEL_ACCESS_FAILURE' (0xe1)", "air busy"),
    ("Data request failed with error: 'MAC_TRANSACTION_EXPIRED' (0xf0)", "not collected"),
    ("Data request failed with error: 'BUFFER_FULL' (0x11)", "coordinator full"),
    ("Data request failed with error: 'NWK_TABLE_FULL' (0xc7)", "coordinator full"),
    ("Data request failed with error: 'MEM_ERROR' (0x10)", "coordinator full"),
    ("Data request failed with error: 'TIMEOUT' (0x270f)", "no answer in time"),
    # deCONZ and an older Silicon Labs driver.
    ("Timeout for APS-DATA.request", "no answer in time"),
    ("Delivery failed for '52853'.", "delivery failed"),
    ("something new", "other"),
])
def test_why_a_command_failed_in_each_coordinators_words(error, why):
    """Its own settings say timeout and disableResponse, and are no
    reason."""
    line = f"z2m: Publish 'set' 'state' to 'Lamp' failed: 'Error: ZCL command 0x1/1 genOnOff.on({{}}, {ZCL}) failed ({error})'"
    assert read_line(line)["event"] == why


def test_the_coordinators_counters_are_read_by_their_place():
    counted = read_line(NCP)["add"]
    assert (counted["radio_delivered"], counted["radio_retries"], counted["radio_not_acknowledged"]) == (683, 140, 10)
    assert (counted["messages_delivered"], counted["messages_failed"], counted["children_removed"]) == (443, 5, 2)
    # The devices that joined through the coordinator itself.
    assert read_line(NCP.replace("0,54,0,2", "0,54,9,2"))["add"]["joined_at_coordinator"] == 9
    values = NCP.split("] ")[1].split(",")
    values[21], values[25] = "7", "8"
    counted = read_line("zh:ember: [NCP COUNTERS] " + ",".join(values))["add"]
    assert (counted["repeats_dropped"], counted["messages_unreadable"]) == (7, 8)
    assert read_line(ASH)["add"] == {"link_resent": 3, "link_errors": 3, "link_timeouts": 4}


@pytest.mark.parametrize("message", [
    "", "z2m", "z2m: ", "z2m: Publish 'set'", "z2m: Publish 'set' 'state' to '", "zh:ember: [NCP COUNTERS] 1,2,3",
    "zh:ember: [NCP COUNTERS] ,,,", "zh:ember: [STACK STATUS] Network up.", "z2m: Failed to ping 'x'",
    "zh:ember:ezsp: Received network/route error", "zh:ember:ezsp: An ID conflict", "z2m: Entity 'x'",
    # Said beside the line that is counted, where the log level is "debug".
    "z2m: OTA update of 'x' failed (Error: Timeout)", "z2m: OTA update available for 'x'", "z2m: Zigbee2MQTT started!", "\x00" * 5000, "z2m: Device 'x' joined",
])
def test_any_other_line_counts_as_nothing(message):
    assert read_line(message) is None


def test_a_line_not_known_keeps_its_writer_and_never_its_words():
    assert line_writer("zhc:tuya: Failed to sync time with '0xa4' (Error: james@example.com)") == "zhc:tuya"
    assert line_writer("no writer at all, james@example.com") == "z2m"
    assert len(line_writer("zh:" + "a" * 500 + ": x")) <= 40


# ------------------------------------------------------------ Zigbee2MQTT


async def test_a_day_of_the_log_is_counted_by_hour_and_by_device(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    # Late in the hour, so that the counters belong to it too.
    freezer.move_to("2026-12-20T20:50:00+00:00")
    _log(hass, "z2m:mqtt: MQTT publish: topic 'zigbee2mqtt/Hall Light', payload '{}'", "info")
    _log(hass, FAILED)
    _log(hass, PING.replace("attempt N", "attempt 1"), "warning")
    _log(hass, PING.replace("attempt N", "attempt 2"), "warning")
    _log(hass, ROUTE, "info")
    _log(hass, ROUTE.replace("52853", "7"), "info")
    _log(hass, NCP, "info")
    _log(hass, ASH, "info")
    _log(hass, FAILED.replace("Hall Light", "All Lights"))
    _log(hass, "zhc:tuya: Something new about '0xa4' (Error: james@example.com)")
    freezer.tick(timedelta(hours=1))
    _log(hass, FAILED)
    await hass.async_block_till_done()

    part = _z2m(house.coord)
    assert part["listening"] is True and len(part["hours"]) == 2
    hours = _hours(part)
    assert (hours["commands_failed"], hours["pings_failed"], hours["not_answering"]) == (3, 2, 1)
    assert (hours["route_failed_many_to_one"], hours["radio_not_acknowledged"], hours["link_timeouts"]) == (2, 10, 4)
    assert (hours["log_lines"], hours["log_warnings"], hours["log_errors"]) == (11, 2, 4)
    assert _device(part, "Hall Light") == {
        "commands_failed": 2, "pings_failed": 2, "not_answering": 1, "route_failed_many_to_one": 1,
    }
    # A group is no device, and an address nobody has is not known.
    assert _device(part, "not a device") == {"commands_failed": 1}
    assert _device(part, "not known") == {"route_failed_many_to_one": 1}
    assert [(row["what"], row["name"], row["why"]) for row in part["events"]] == [
        ("commands_failed", "Hall Light", "no answer in time"), ("not_answering", "Hall Light", "did not answer"),
        ("commands_failed", "not a device", "no answer in time"), ("commands_failed", "Hall Light", "no answer in time"),
    ]
    assert part["other_lines"] == {"error zhc:tuya": 1}
    assert part["devices"][0]["device_id"] == house.hall.id


async def test_each_try_of_one_message_is_one_message(hass: HomeAssistant, mqtt_mock, freezer):
    """Each failed try writes its own line, up to three for one message."""
    house = await _house(hass, freezer)
    freezer.tick(timedelta(minutes=5))
    other = ROUTE.replace("52853", "7")
    for line, wait in ((ROUTE, 0), (other, 0.5), (ROUTE, 0.6), (ROUTE, 1.3), (ROUTE, 0.2), (ROUTE.replace("MANY_TO_ONE", "SOURCE"), 0)):
        freezer.tick(timedelta(seconds=wait))
        _log(hass, line, "info")
    await hass.async_block_till_done()
    hours = _hours(_z2m(house.coord))
    # Two of the first device 2.6 seconds apart, and one of the other.
    assert (hours["route_failed_many_to_one"], hours["log_lines"]) == (3, 6)


async def test_one_breakdown_is_one_error_and_what_repeats_is_one_event_an_hour(hass: HomeAssistant, mqtt_mock, freezer):
    """A coordinator that fails writes several lines at once, of any
    driver, and an automation that names no device asks all day."""
    house = await _house(hass, freezer)
    for line in ("zh:ember:uart:ash: Received ERROR from adapter, with code=ERROR_X.", "zh:ember:uart:ash: ASH disconnected | x",
                 "zh:ember:ezsp: Fatal error, status=ASH_NCP_FATAL_ERROR.", "zh:zstack:znp: Error while parsing to ZpiObject 'x'"):
        _log(hass, line)
    for _again in range(40):
        _log(hass, "z2m: Entity 'Hall Lamp' is unknown")
        freezer.tick(timedelta(minutes=2))
    _log(hass, "zh:zstack:znp: Error while parsing to ZpiObject 'x'")
    # A warning, a message not delivered and the controller's own words are
    # not the coordinator's fault.
    freezer.tick(timedelta(minutes=2))
    _log(hass, "zh:zstack: Something odd", "warning")
    _log(hass, "zh:ember: Delivery of BROADCAST failed for '65533'.")
    _log(hass, "zh:controller: Interview failed for 'x'")
    await hass.async_block_till_done()
    part = _z2m(house.coord)
    hours = _hours(part)
    assert (hours["coordinator_errors"], hours["commands_refused"]) == (2, 40)
    assert [(row["what"], row["name"], row["why"]) for row in part["events"]] == [
        ("coordinator_errors", "the coordinator", "failed"), ("commands_refused", "not a device", "no such device"),
        ("commands_refused", "not a device", "no such device"), ("coordinator_errors", "the coordinator", "reported an error")]


async def test_the_minute_after_zigbee2mqtt_starts_is_left_out(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    reader = house.coord._bridge_readers[STACK_Z2M]
    for state in ("online", "offline", "online"):
        reader._on_state(SimpleNamespace(payload=state))
    freezer.tick(timedelta(seconds=50))
    _log(hass, ROUTE, "info")
    _log(hass, FAILED)
    await hass.async_block_till_done()
    hours = _hours(_z2m(house.coord))
    assert "route_failed_many_to_one" not in hours and hours["commands_failed"] == 1
    freezer.tick(timedelta(seconds=11))
    _log(hass, ROUTE, "info")
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["route_failed_many_to_one"] == 1


async def test_home_assistants_own_start_leaves_nothing_out(hass: HomeAssistant, mqtt_mock, freezer):
    """The broker says a Zigbee2MQTT is online to each that asks. That is
    no start of its own."""
    house = await _house(hass, freezer)
    house.coord._bridge_readers[STACK_Z2M]._on_state(SimpleNamespace(payload="online", retain=True))
    freezer.tick(timedelta(seconds=5))
    _log(hass, ROUTE, "info")
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["route_failed_many_to_one"] == 1


async def test_it_listens_as_soon_as_home_assistant_has_started(hass: HomeAssistant, mqtt_mock, freezer):
    """Not from the first minute after it."""
    house = await response_house(hass, STUDY)
    coord = house.coord
    coord._netstudy_clear()
    await coord._start_bridge_readers()
    await hass.async_block_till_done()
    assert list(coord._netstudy_state()["unsubs"]) == [STACK_Z2M]


async def test_the_coordinators_counters_are_put_in_the_hour_they_count(hass: HomeAssistant, mqtt_mock, freezer):
    """They are written once an hour, for the hour before."""
    house = await _house(hass, freezer)
    freezer.move_to("2026-12-20T20:12:00+00:00")
    _log(hass, NCP, "info")
    _log(hass, ASH, "info")
    _log(hass, FAILED)
    await hass.async_block_till_done()
    freezer.move_to("2026-12-20T21:42:00+00:00")
    _log(hass, NCP, "info")
    await hass.async_block_till_done()
    hours = _z2m(house.coord)["hours"]
    assert {hour[11:16]: (row.get("radio_delivered"), row.get("link_resent"), row.get("commands_failed")) for hour, row in hours.items()} == {
        "19:00": (683, 3, None), "20:00": (None, None, 1), "21:00": (683, None, None)}


async def test_the_download_says_how_much_zigbee2mqtt_writes(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _z2m(house.coord)["log_level"] is None
    for level in ("warning", 5):
        house.coord._bridge_readers[STACK_Z2M]._on_info(SimpleNamespace(payload=json.dumps({"log_level": level}), retain=True))
    assert _z2m(house.coord)["log_level"] == "warning"


async def test_nothing_is_sent(hass: HomeAssistant, mqtt_mock, freezer):
    mqtt_mock.async_publish.reset_mock()
    house = await _house(hass, freezer)
    _log(hass, FAILED)
    for minute in range(5):
        house.coord._netstudy_tick(1000.0 + 60 * minute)
    await hass.async_block_till_done()
    mqtt_mock.async_publish.assert_not_called()


async def test_the_health_report_counts_what_came_since_the_last(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    now = 1_798_000_000.0
    _health(hass, now, 600, {"0x00bb": (50, 1, 0)}, retain=True)
    _health(hass, now + 600, 1200, {"0x00bb": (80, 1, 0)}, queued=3)
    _health(hass, now + 1200, 1800, {"0x00bb": (95, 2, 1), "0x00cc": (4, 0, 0)})
    # Zigbee2MQTT started again: its counts are since then.
    _health(hass, now + 2400, 600, {"0x00bb": (99, 0, 0)})
    await hass.async_block_till_done()

    part = _z2m(house.coord)
    assert _device(part, "Hall Light") == {"device_messages": 30 + 15 + 99, "device_left": 1, "address_changed": 1}
    hours = _hours(part)
    assert (hours["zigbee2mqtt_starts"], hours["mqtt_waiting_max"]) == (1, 3)


async def test_a_health_report_that_starts_again_each_time_is_counted_whole(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    house.coord._bridge_readers[STACK_Z2M]._on_info(SimpleNamespace(
        payload=json.dumps({"config": {"health": {"interval": 10, "reset_on_check": True}}}), retain=True))
    now = 1_798_000_000.0
    for number, messages in enumerate((50, 60, 70)):
        _health(hass, now + 600 * number, 600 * (number + 1), {"0x00bb": (messages, 0, 0)})
    await hass.async_block_till_done()
    assert _device(_z2m(house.coord), "Hall Light") == {"device_messages": 60 + 70}


@pytest.mark.parametrize("payload", ["", "{", "[]", "null", "7", '{"message": 4}', '{"message": null, "level": []}', "{}" * 9])
async def test_a_damaged_message_is_nothing(hass: HomeAssistant, mqtt_mock, freezer, payload, caplog):
    house = await _house(hass, freezer)
    for topic in ("logging", "health"):
        async_fire_mqtt_message(hass, f"zigbee2mqtt/bridge/{topic}", payload)
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["commands_failed"] == 1
    assert "Exception" not in caplog.text


# -------------------------------------------------------- ZHA and Z-Wave


class _Counters(dict):
    """zigpy's counters: a group asked for by name is made."""

    def __missing__(self, name):
        raise AssertionError("the study made a group in another integration's memory")


def _zha(hass: HomeAssistant, failed: int, path) -> None:
    group = {"MAC_TX_UNICAST_FAILED": SimpleNamespace(value=failed), "MAC_TX_UNICAST_SUCCESS": SimpleNamespace(value=failed * 10)}
    hass.data["zha"] = SimpleNamespace(gateway_proxy=SimpleNamespace(gateway=SimpleNamespace(
        application_controller=SimpleNamespace(
            state=SimpleNamespace(counters=_Counters(ezsp_counters=group)),
            devices={
                1: SimpleNamespace(nwk=0x1234, ieee="00:11:22:33:44:55:66:77", relays=path),
                2: SimpleNamespace(nwk=0x0042, ieee="aa:aa:aa:aa:aa:aa:aa:aa", relays=None),
            },
        ))))


async def test_zhas_counters_and_paths(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    now = 1_798_000_000.0
    _zha(hass, 100, [])
    house.coord._netstudy_tick(now)
    _zha(hass, 107, [0x0042])
    house.coord._netstudy_tick(now + 60)
    _zha(hass, 107, [0x0042, 0x9999])
    house.coord._netstudy_tick(now + 120)
    # ZHA was reloaded: its counters began again.
    _zha(hass, 2, [0x0042, 0x9999])
    house.coord._netstudy_tick(now + 180)

    part = house.coord.netstudy_download()["networks"]["zha"]
    assert _hours(part) == {"radio_delivered": 90, "radio_not_acknowledged": 9, "path_changed": 2}
    row = part["devices"][0]
    assert (row["name"], row["path"]) == ("Porch Light", ["a device no longer here", "not known"])


def _zwave(hass: HomeAssistant, house, sent: int, timeouts: int, hops: list[int], nak: int = 0) -> None:
    source = hass.config_entries.async_entries("zwave_js")[0]
    route = SimpleNamespace(data={"protocolDataRate": 3, "repeaters": hops})
    source.runtime_data = SimpleNamespace(client=SimpleNamespace(driver=SimpleNamespace(controller=SimpleNamespace(
        statistics=SimpleNamespace(messages_tx=sent, nak=nak, data={}),
        nodes={
            1: SimpleNamespace(node_id=1, is_controller_node=True),
            12: SimpleNamespace(node_id=12, is_controller_node=False, statistics=SimpleNamespace(
                commands_tx=sent, commands_rx=sent, commands_dropped_tx=0, commands_dropped_rx=0,
                timeout_response=timeouts, rtt=31.4, lwr=route)),
        },
    ))))


async def test_zwaves_counters_and_routes(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    now = 1_798_000_000.0
    _zwave(hass, house, 40, 2, [])
    house.coord._netstudy_tick(now)
    _zwave(hass, house, 45, 3, [20], nak=1)
    house.coord._netstudy_tick(now + 60)
    house.coord._netstudy_tick(now + 120)

    part = house.coord.netstudy_download()["networks"]["zwave_js"]
    assert _device(part, "Den Dimmer") == {
        "commands_sent": 5, "commands_received": 5, "response_timeouts": 1, "round_trip_ms_max": 31, "path_changed": 1,
    }
    assert _hours(part)["controller_sent"] == 5 and _hours(part)["controller_nak"] == 1
    assert next(row for row in part["devices"] if row["name"] == "Den Dimmer")["path"] == ["Garage Door"]


def _noise(at, *channels):
    return SimpleNamespace(timestamp=at, **{f"channel_{i}": SimpleNamespace(average=one, current=0) if one is not None else None for i, one in enumerate(channels)})


async def test_the_noise_a_zwave_controller_hears(hass: HomeAssistant, mqtt_mock, freezer):
    """Each reading once, by the time Z-Wave JS gives it; as decibels
    above -128, with the highest beside the sum (rule STACK-26)."""
    house = await _house(hass, freezer)
    controller = SimpleNamespace(statistics=None, nodes={})
    hass.config_entries.async_entries("zwave_js")[0].runtime_data = SimpleNamespace(
        client=SimpleNamespace(driver=SimpleNamespace(controller=controller)))
    readings = [
        _noise(1, -105, -100, None, None), _noise(1, -105, -100, None, None), _noise(2, -95, -101.4, None, None),
        # 127 is the radio's word for no reading, and nothing is a strength;
        # neither is 0, for a channel the controller's region does not use.
        _noise(3, 127, -90, None, None), _noise(4, 127, None, None, 0), _noise(5, True, float("nan"), "x", None), None,
    ]
    for minute, noise in enumerate(readings):
        controller.statistics = SimpleNamespace(messages_tx=1, background_rssi=noise)
        house.coord._netstudy_tick(1_798_000_000.0 + 60 * minute)
    part = house.coord.netstudy_download()["networks"]["zwave_js"]
    assert _hours(part) == {
        "noise_readings": 3, "noise_channel_0": 23 + 33, "noise_channel_1": 28 + 27 + 38,
        "noise_channel_0_max": 33, "noise_channel_1_max": 38,
    }


async def test_a_library_that_moved_costs_only_its_own_network(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)

    class Moved:
        def __getattr__(self, name):
            raise RuntimeError("moved")

    hass.data["zha"] = SimpleNamespace(gateway_proxy=SimpleNamespace(gateway=SimpleNamespace(
        application_controller=SimpleNamespace(state=None, devices=[SimpleNamespace(nwk=1, ieee="x", relays=7)]))))
    hass.config_entries.async_entries("zwave_js")[0].runtime_data = Moved()
    house.coord._netstudy_tick(1_798_000_000.0)
    _log(hass, FAILED)
    await hass.async_block_till_done()
    download = house.coord.netstudy_download()
    assert "ZHA" in download["unreadable"]
    assert _hours(download["networks"]["z2m"])["commands_failed"] == 1


# ------------------------------------------------- the choice, the store


async def test_nothing_is_heard_once_it_is_switched_off(hass: HomeAssistant, mqtt_mock, freezer):
    house = await response_house(hass, OFF)
    house.coord.probe_tick(1000.0)
    await hass.async_block_till_done()
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert DATA_NETWORK_STUDY not in house.coord.data
    assert "network_health" not in house.coord.study_diagnostics


async def test_a_house_that_chose_nothing_is_counted_and_has_none_of_it_in_its_download(hass: HomeAssistant, mqtt_mock, freezer):
    """On by default (rule STACK-26): the page has it, and the
    download only with Enable Extended Diagnostics on."""
    house = await _house(hass, freezer, {})
    assert house.coord.studied == set() and house.coord.network_health_on()
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["commands_failed"] == 1
    assert house.coord.network_health(STACK_Z2M)["since"] and "network_health" not in house.coord.study_diagnostics


async def test_the_choice_of_before_does_nothing_and_goes_from_the_list(hass: HomeAssistant, mqtt_mock):
    """A house that ticked Network Health in Hardware to Study."""
    from custom_components.device_sentinel.study import hardware_choices, studied_domains

    was = {CONF_EXTENDED_DIAGNOSTICS: True, "study_hardware": ["Matter", "Network Health"]}
    assert hardware_choices(was) == ["Matter"] and "network_health" not in studied_domains(was)
    house = await response_house(hass, {**was, "measure_network_health": False})
    assert not house.coord.network_health_on()


async def test_switching_it_on_listens_at_once_and_off_stops_at_once(hass: HomeAssistant, mqtt_mock, freezer):
    house = await response_house(hass, OFF)
    reader = house.coord._bridge_readers[STACK_Z2M]
    hass.config_entries.async_update_entry(house.entry, options=STUDY)
    await house.coord.async_options_updated()
    await hass.async_block_till_done()
    house.coord._bridge_readers[STACK_Z2M] = reader
    house.coord._netstudy_tick(1000.0)
    await hass.async_block_till_done()
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["commands_failed"] == 1

    hass.config_entries.async_update_entry(house.entry, options=OFF)
    await house.coord.async_options_updated()
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["commands_failed"] == 1, "still listening"
    house.coord.netstudy_fold()
    assert DATA_NETWORK_STUDY not in house.coord.data


async def test_unticking_while_it_subscribes_leaves_nothing_listening(hass: HomeAssistant, mqtt_mock, freezer):
    house = await response_house(hass, STUDY)
    house.coord._netstudy_tick(1000.0)
    house.coord._netstudy_clear()
    await hass.async_block_till_done()
    assert house.coord._netstudy_state()["unsubs"] == {}
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert not house.coord._netstudy_record()


async def test_a_reader_made_again_is_listened_to_once(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

    house.coord._bridge_readers[STACK_Z2M] = Z2MBridgeReader(hass, "zigbee2mqtt")
    house.coord._netstudy_tick(1060.0)
    await hass.async_block_till_done()
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["commands_failed"] == 1


async def test_two_zigbee2mqtts_are_counted_apart(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    from custom_components.device_sentinel.stack_z2m import Z2MBridgeReader

    house.coord._bridge_readers["z2m:upstairs"] = Z2MBridgeReader(hass, "upstairs")
    house.coord._netstudy_tick(1060.0)
    await hass.async_block_till_done()
    _log(hass, FAILED)
    _log(hass, FAILED, base="upstairs")
    _log(hass, PING.replace("attempt N", "attempt 1"), "warning", base="upstairs")
    await hass.async_block_till_done()
    networks = house.coord.netstudy_download()["networks"]
    assert _hours(networks["z2m"])["log_lines"] == 1 and _hours(networks["z2m:upstairs"])["log_lines"] == 2


async def test_fourteen_days_and_the_newest_events_are_kept(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer)
    for _ in range(20):
        _log(hass, FAILED)
        await hass.async_block_till_done()
        house.coord.netstudy_fold()
        freezer.tick(timedelta(days=1))
    house.coord.netstudy_fold()
    part = _z2m(house.coord)
    assert 13 <= len(part["hours"]) <= 14 and 13 <= len(part["devices"][0]["days"]) <= 14
    for _ in range(NETWORK_STUDY_EVENTS + 20):
        _log(hass, FAILED)
    await hass.async_block_till_done()
    assert len(_z2m(house.coord)["events"]) == NETWORK_STUDY_EVENTS


@pytest.mark.parametrize("damaged", [
    None, 5, [], "x", {"z2m": 5}, {5: {}}, {"z2m": {"hours": 4, "days": [], "events": {}, "other": 1, "paths": "p", "since": "s"}},
    {"z2m": {"hours": {"x": {"1": 2}, "10": {"999": 1, "0": -1, "1": True, "2": "3"}}, "days": {"2026-99-99": {}, "2026-12-27": {"a": 1}},
             "events": [[1], [1, 2, 3, 4], ["a", "b", "c", "d"]], "other": {"a": "b"}, "paths": {"a": [1], "b": ["x", []], "c": [5, "no"]}}},
    {"z2m": {"since": 10**30, "hours": {"²": {"²": 1}, "99999999999": {"1": 1}}, "events": [[10**30, "a", "b", "c"]], "paths": {"a": [10**30, []]}}},
])
async def test_a_damaged_record_is_read_with_care(hass: HomeAssistant, mqtt_mock, freezer, damaged):
    house = await _house(hass, freezer)
    house.coord.data[DATA_NETWORK_STUDY] = damaged
    assert json.dumps(clean_network_study(damaged))
    _log(hass, FAILED)
    await hass.async_block_till_done()
    assert _hours(_z2m(house.coord))["commands_failed"] == 1
    house.coord.netstudy_fold()


def test_the_numbers_counts_are_stored_under_never_move():
    """A stored count is read back by its number: a field may only be
    added at the end."""
    assert len(set(FIELDS)) == len(FIELDS)
    assert (FIELDS[0], FIELDS[14], FIELDS[31], FIELDS[34], FIELDS[39], FIELDS[40], FIELDS[54]) == (
        "commands_failed", "radio_received", "link_resent", "device_messages", "path_changed", "commands_sent",
        "controller_callback_timeouts",
    )


async def test_the_download_hides_names_and_never_shows_an_address(hass: HomeAssistant, mqtt_mock, freezer):
    house = await _house(hass, freezer, {**STUDY, CONF_SHARE_NAMES: False})
    _log(hass, FAILED)
    _log(hass, ROUTE, "info")
    _zha(hass, 1, [0x1234])
    house.coord._netstudy_tick(1_798_000_000.0)
    await hass.async_block_till_done()
    assert house.coord.netstudy_download()["networks"]["zha"]["devices"][0]["path"] == ["Porch Light"]

    # A device's route and its router's changes name routers too.
    (one,), other = house.coord._netstudy_devices("zha"), "aa:aa:aa:aa:aa:aa:aa:aa"
    house.coord._paths_keep("zha", 1_798_000_000.0, {one: [[other, 90], ["", 120]]})
    house.coord._paths_keep("zha", 1_798_000_600.0, {one: [["", 80]], other: [[one, 70], ["", 80]]})
    assert "Porch Light" in json.dumps(house.coord.netstudy_download()["networks"]["zha"]["paths"]["devices"])
    text = json.dumps((await async_get_config_entry_diagnostics(hass, house.entry))["classification"]["study"]["network_health"], default=str)
    assert "commands_failed" in text and "router_changes" in text and "the coordinator" in text
    for hidden in ("aa:aa", "Hall Light", "Porch Light", "0x00bb", "52853", "00:11:22"):
        assert hidden not in text, hidden


async def test_it_is_no_longer_hardware_to_study(hass: HomeAssistant, mqtt_mock):
    from custom_components.device_sentinel.config_flow import _studiable

    await response_house(hass)
    assert "Network Health" not in _studiable(hass)


async def test_a_number_too_big_to_store_is_not_counted(hass: HomeAssistant, mqtt_mock, freezer):
    """Home Assistant cannot save a whole number past 64 bits: one would
    stop the storage file from being written (rule STOR-07)."""
    house = await _house(hass, freezer)
    now = 1_798_000_000.0
    big = 10**25
    _log(hass, NCP.replace("45735", str(big)), "info")
    _health(hass, now, 600, {"0x00bb": (1, 0, 0)})
    _health(hass, now + 600, 1200, {"0x00bb": (big, 0, 0)}, queued=big)
    for _ in range(3):
        house.coord._netstudy_add("z2m", now, {"relayed": 2**62})
    await hass.async_block_till_done()
    assert all(
        count < 2**63 for part in house.coord.data[DATA_NETWORK_STUDY].values()
        for rows in (part["hours"].values(), *(day.values() for day in part["days"].values()))
        for row in rows for count in row.values()
    )
    assert "radio_received" not in _hours(_z2m(house.coord))
