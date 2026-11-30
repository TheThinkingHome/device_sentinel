# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tado.py, Version: 0.30.15 (2026-11-30)

"""Tado: each device's own Connection State sensor (rules STACK-16,
STACK-17).

Tado is a cloud integration that polls, not a radio stack, so like
Lightwave it adds only link sensors, which the stack-neutral files
read as they read Z-Wave's node status.

Home Assistant's Tado integration gives each physical device, the
thermostats, radiator valves, the Extension Kit that drives the boiler
and the Internet Bridge, a Connection State binary sensor, class
connectivity, unique id `connection state <serial> <home id>`. It reads
off once Tado's cloud has lost the device: about 5 minutes while a room
is heating, longer while none is, as the integration then asks the
cloud less often. It reads on again when the device is back.

A Tado device is never called frozen or never reported by its clock
(JUDGED_BY_CLOCK): Tado's cloud sends every device's news together on
its own schedule, so a device has no rhythm of its own to learn, and a
valve in a cold room says nothing between updates. One whose sensor
reads off is unavailable, by name; one whose sensor reads unavailable,
or is switched off, gives no word, and the Connection Sensor Switched
Off card asks for it. Tado itself going quiet is one outage for the
integration (rule UP-17).

The Internet Bridge (IB01, IB02) is the hub (rule STACK-17), and every
device registered via it connects through it. While its sensor reads
off, each room reads disconnected while some devices go on reading
connected, so none of those devices is judged until the bridge is
back; then each is judged again by its own sensor (MEMBERS_KEEP_OWN).

Rooms, hot water and the home are Tado's own groupings, not hardware:
each room's Connectivity sensor reads off whenever any device in it
does, so judging them would list one dead valve twice. They are set
aside (rule WATCH-03).
"""

from __future__ import annotations

from typing import Any

DOMAIN = "tado"

# Nothing is registered via a Tado device but the devices that connect
# through the bridge, and those are judged by their own sensors.
FOLLOWERS = False
# A device whose sensor reads on is never newly called frozen.
SPARES_WHILE_UP = True
# The device page's Z-Wave status row is Z-Wave's alone.
SHOWS_STATUS_ROW = False
# Never called frozen or never reported by its clock: judged by its
# Connection State sensor alone.
JUDGED_BY_CLOCK = False
# How often Tado's cloud is asked while no room is heating, measured on
# a tester's house: Tado as a whole is never judged against a shorter
# gap than this, whatever a cold spell's 5-minute updates show (rule
# UP-20).
POLL_GAP_FLOOR_SECONDS = 1800.0
# What the integration page says about Tado's devices, above their list.
DEVICES_WORDS = (
    "Each Tado device is judged by its own Connection State sensor. When the sensor reads "
    "Disconnected, the device is listed as unavailable. When the Internet Bridge's sensor "
    "reads Disconnected, the bridge is listed as unavailable and its devices cannot be "
    "reached. The devices that connect through the Tado bridge are not listed while it is "
    "down, and once it is back, each will be judged again by its own sensor."
)
# The integration sends its updates from a cloud.
FROM_CLOUD = True
# The bridge's devices keep their own judgment while it is up.
MEMBERS_KEEP_OWN = True

LINK_ON = "on"
LINK_OFF = "off"

# Home Assistant's own key for the sensor, the first words of its
# unique id, and the models it registers as the Internet Bridge.
CONNECTION_KEY = "connection state "
BRIDGE_PREFIXES = ("IB",)
# The models Home Assistant gives Tado's rooms, hot water and home.
GROUPINGS = frozenset({"Zone", "Home"})


def owns_domain(domain: str) -> bool:
    """Whether a device of this integration domain is Tado's."""
    return domain == DOMAIN


def _serial(ent: object) -> str | None:
    """The device serial in a Connection State sensor's unique id."""
    if getattr(ent, "platform", None) != DOMAIN:
        return None
    if not str(getattr(ent, "entity_id", "")).startswith("binary_sensor."):
        return None
    unique = str(getattr(ent, "unique_id", "") or "")
    if not unique.startswith(CONNECTION_KEY):
        return None
    parts = unique[len(CONNECTION_KEY):].split()
    return parts[0] if parts else None


def is_node_status(ent: object) -> bool:
    """Recognize a device's Connection State sensor, never the bridge's."""
    serial = _serial(ent)
    return serial is not None and not serial.upper().startswith(BRIDGE_PREFIXES)


def node_dead(state: str) -> bool:
    """Off: Tado's cloud has lost the device."""
    return state == LINK_OFF


def node_heard(state: str) -> bool:
    """On after off: Tado's cloud has the device again."""
    return state == LINK_ON


def node_up(state: str) -> bool:
    """On: Tado's cloud has the device."""
    return state == LINK_ON


def is_hub_link(ent: object) -> bool:
    """Recognize the Internet Bridge's Connection State sensor (rule STACK-17)."""
    serial = _serial(ent)
    return serial is not None and serial.upper().startswith(BRIDGE_PREFIXES)


def hub_link_up(state: str | None) -> bool | None:
    """On is up, off is down; anything else is no opinion."""
    if state == LINK_ON:
        return True
    if state == LINK_OFF:
        return False
    return None


def is_grouping(device: Any) -> bool:
    """A Tado room, hot water or home: a grouping, not hardware."""
    return str(getattr(device, "model", "") or "") in GROUPINGS
