# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_paths.py, Version: 0.33.15 (2027-01-01)

"""The way each device's messages reach the coordinator: through which
routers, how strong each hop is, and when its router changed (rules
STACK-27, DEV-21).

- **Zigbee2MQTT** knows no path by itself. Its network map asks every
  router for its tables, which takes minutes, so it is asked for only
  when a person presses the button on the network's page. A map someone
  loads in Zigbee2MQTT itself is kept too.
- **ZHA** reads the same tables every four hours by itself and holds
  them in memory.
- **Z-Wave JS** holds the route of the last message to each device.

A map is a hint with an age. Nothing here judges a device.

The Zigbee rule: a battery device's router is the one that lists it as
its child. A router's next hop is its own route to the coordinator, or
the coordinator itself where the two hear each other.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from homeassistant.components import mqtt
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    DATA_NETWORK_PATHS,
    LOGGER,
    MAP_AGAIN_SECONDS,
    MAP_WAIT_MOST,
    MAP_WAIT_LEAST,
    NETWORK_STUDY_DEVICES,
    PATH_CHANGES_KEEP,
    PATH_HOPS_MOST,
    PATH_WEAKEST,
    STACK_ZHA,
    STACK_ZWAVE,
    Z2M_TOPIC_MAP_REQUEST,
)
from .device_fields import device_field
from .normalise import MOMENT_HIGHEST, MOMENT_LOWEST
from .stack_z2m import is_instance
from .study_stacks import _listed, _plain, _read, zha_is_router
from .way_home import WAY_DAYS

# The coordinator, in a kept path: it is the end of each, and its address
# is of no use to anybody.
HOME = ""
_COORDINATOR_SHORT = 0
_CHILD, _PREVIOUS_CHILD = 1, 4
_END_DEVICE = 2
# What a radio sends for a neighbor it cannot name.
_NOBODY = frozenset({"0x0000000000000000", "0xffffffffffffffff"})
# Z-Wave's words for no reading: not available, saturated, no signal.
_NO_RSSI = frozenset({125, 126, 127})
_ZWAVE_DEAD = 3
# A router of ZHA's not heard for this long is unplugged. ZHA asks each
# router for its table every four hours, and an answer is hearing it.
ZHA_ROUTER_GONE_SECONDS = 86_400
UNIT_ZIGBEE, UNIT_ZWAVE = "link quality", "dBm"


def strength_word(value: float | None, unit: str) -> str | None:
    """How strong a hop is, in a word.

    Zigbee's lines are those of Home Assistant's own Zigbee map, so the
    two never disagree. Z-Wave's leave 17 dB over the noise of an older
    and of a newer controller, which is what Z-Wave JS asks of a link.
    """
    if value is None:
        return None
    strong, medium = (200, 100) if unit == UNIT_ZIGBEE else (-73, -83)
    return "strong" if value > strong else "medium" if value > medium else "weak"


def _whole(value: Any, lowest: int, highest: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return int(value) if lowest <= value <= highest else None


def _address(end: Any) -> str | None:
    """The address at one end of a link, or None."""
    address = end.get("ieeeAddr") if isinstance(end, dict) else None
    return address if isinstance(address, str) else None


def _quality(value: Any) -> int | None:
    """A link quality. 0 is not heard at all, so it is no reading."""
    return _whole(value, 1, 255)


# ----------------------------------------------------- the Zigbee rule


class ZigbeeTables:
    """The tables of a network's routers: who each hears, and its routes."""

    def __init__(self, coordinator: str) -> None:
        self.coordinator = coordinator
        # Who each router hears: relation, whether it is an end device,
        # and how well.
        self.heard: dict[str, dict[str, tuple[int | None, bool | None, int | None]]] = {}
        # Each router's next hop to the coordinator, by its own route.
        self.next: dict[str, str] = {}
        self.routers: set[str] = set()
        self.end_devices: set[str] = set()
        # Routers the network lists and has not heard for a day.
        self.gone: set[str] = set()
        # Whether the routes were asked for: without them a router's next
        # hop is not known, and is not guessed at.
        self.routed = True

    def quality(self, near: str, far: str) -> int | None:
        """How strong the hop between two nodes is: as the one nearer the
        coordinator hears the other, since that is the way a report goes,
        else the other way round."""
        for hearer, node in ((near, far), (far, near)):
            row = self.heard.get(hearer, {}).get(node)
            if row is not None and row[0] != _PREVIOUS_CHILD and row[2] is not None:
                return row[2]
        return None

    def parents(self) -> dict[str, str]:
        """Each battery device's router: the one that lists it as its
        child, the strongest where an old router still does."""
        found: dict[str, tuple[int, str]] = {}
        for router, rows in self.heard.items():
            for node, (relation, end_device, quality) in rows.items():
                if relation != _CHILD or not (end_device or node in self.end_devices) or node in self.routers:
                    continue
                if node not in found or (quality or 0) > found[node][0]:
                    found[node] = (quality or 0, router)
        return {node: router for node, (_quality_, router) in found.items()}

    def hears(self, one: str, other: str) -> bool:
        row = self.heard.get(one, {}).get(other)
        return row is not None and row[0] != _PREVIOUS_CHILD

    def next_hop(self, router: str) -> str | None:
        if router in self.next:
            return self.next[router]
        if self.routed and (self.hears(router, self.coordinator) or self.hears(self.coordinator, router)):
            return self.coordinator
        return None

    def paths(self) -> dict[str, list[list[Any]]]:
        """Each device's hops: the node, and how strong the hop to it is."""
        parents = self.parents()
        found: dict[str, list[list[Any]]] = {}
        for node in {*self.routers, *parents} - {self.coordinator}:
            hops: list[list[Any]] = []
            at, seen = node, {node}
            while len(hops) < PATH_HOPS_MOST:
                step = parents.get(at) if at not in self.routers else self.next_hop(at)
                # A route that turns back on itself says nothing past there.
                if step is None or step in seen:
                    break
                hops.append([HOME if step == self.coordinator else step, self.quality(step, at)])
                if step == self.coordinator:
                    break
                seen.add(step)
                at = step
            if hops:
                found[node] = hops
        return found


def read_map(value: Any, routed: bool) -> tuple[ZigbeeTables, int] | None:
    """Zigbee2MQTT's network map as tables, and how many routers did not
    answer, or None for an answer that is no map."""
    nodes = value.get("nodes") if isinstance(value, dict) else None
    links = value.get("links") if isinstance(value, dict) else None
    if not isinstance(nodes, list) or not isinstance(links, list):
        return None
    kinds: dict[str, Any] = {}
    by_short: dict[int, str] = {}
    unanswered = 0
    for node in nodes:
        address = node.get("ieeeAddr") if isinstance(node, dict) else None
        if not isinstance(address, str):
            continue
        kind = node.get("type")
        kinds[address] = kind if isinstance(kind, str) else None
        short = _whole(node.get("networkAddress"), 0, 0xFFFF)
        if short is not None:
            by_short[short] = address
        if node.get("failed"):
            unanswered += 1
    coordinator = next((address for address, kind in kinds.items() if kind == "Coordinator"), None)
    if coordinator is None:
        return None
    tables = ZigbeeTables(coordinator)
    tables.routed = routed
    tables.routers = {address for address, kind in kinds.items() if kind == "Router"}
    tables.end_devices = {address for address, kind in kinds.items() if kind == "EndDevice"}
    for link in links:
        if not isinstance(link, dict):
            continue
        source, target = link.get("source"), link.get("target")
        node = _address(source)
        router = _address(target)
        if node in _NOBODY and isinstance(source, dict):
            short = _whole(source.get("networkAddress"), 0, 0xFFFF)
            node = by_short.get(short) if short is not None else None
        # A node of another network, heard by a router, is no device here.
        if node not in kinds or router not in kinds:
            continue
        kind = _whole(link.get("deviceType"), 0, 3)
        tables.heard.setdefault(router, {})[node] = (
            _whole(link.get("relationship"), 0, 9),
            None if kind is None else kind == _END_DEVICE,
            _quality(link.get("lqi", link.get("linkquality"))),
        )
        routes = link.get("routes")
        for route in routes if isinstance(routes, list) else ():
            if (
                isinstance(route, dict) and route.get("status") == "ACTIVE"
                and _whole(route.get("destinationAddress"), 0, 0xFFFF) == _COORDINATOR_SHORT
            ):
                tables.next[router] = node
    return tables, unanswered


def read_zha(app: Any, now: float) -> tuple[ZigbeeTables, tuple[Any, ...]] | None:
    """ZHA's tables, as its last scan left them, and which lists they are:
    a router that was scanned again has a new one.

    ZHA keeps the last table of a router that stopped answering for as
    long as it knows the router, and across restarts. So a router not
    heard for a day is left out, with who it heard and its route: it is
    unplugged, and its devices have gone to another.
    """
    topology = _read(app, "topology")
    neighbors, routes = _read(topology, "neighbors"), _read(topology, "routes")
    if not hasattr(neighbors, "items") or not hasattr(routes, "items"):
        return None
    by_short: dict[int, str] = {}
    devices = {}
    for device in _listed(_read(app, "devices")):
        address = str(_read(device, "ieee"))
        devices[address] = device
        short = _whole(_number(_read(device, "nwk")), 0, 0xFFFF)
        if short is not None:
            by_short[short] = address
    coordinator = by_short.get(_COORDINATOR_SHORT)
    if coordinator is None:
        return None
    tables = ZigbeeTables(coordinator)
    gone = tables.gone
    for address, device in devices.items():
        if address != coordinator and zha_is_router(device):
            heard = _read(device, "last_seen")
            alive = isinstance(heard, (int, float)) and now - heard < ZHA_ROUTER_GONE_SECONDS
            (tables.routers if alive else gone).add(address)
    mark: list[Any] = []
    # Walked, never asked for by address: zigpy makes a table that is.
    for router, rows in list(neighbors.items()):
        mark.append(("heard", str(router), id(rows), len(rows)))
        if str(router) in gone:
            continue
        for row in rows:
            node = str(_read(row, "ieee"))
            if node not in devices or node in gone:
                continue
            kind = _name(_read(row, "device_type"))
            tables.heard.setdefault(str(router), {})[node] = (
                {"Child": _CHILD, "PreviousChild": _PREVIOUS_CHILD}.get(_name(_read(row, "relationship"))),
                None if kind is None else kind == "EndDevice",
                _quality(_number(_read(row, "lqi"))),
            )
    for router, rows in list(routes.items()):
        mark.append(("routes", str(router), id(rows), len(rows)))
        if str(router) in gone:
            continue
        for row in rows:
            if (
                _whole(_number(_read(row, "DstNWK")), 0, 0xFFFF) == _COORDINATOR_SHORT
                and _name(_read(row, "RouteStatus")) == "Active"
            ):
                short = _whole(_number(_read(row, "NextHop")), 0, 0xFFFF)
                step = by_short.get(short) if short is not None else None
                if step is not None:
                    tables.next[str(router)] = step
    return tables, tuple(mark)


def _number(value: Any) -> Any:
    """A library's number type as a plain number."""
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _name(value: Any) -> str | None:
    name = _read(value, "name")
    return name if isinstance(name, str) else None


def zwave_hops(route: Any) -> list[list[Any]] | None:
    """The hops of a Z-Wave route, from the device to the controller.

    Its repeaters are counted from the controller out. The controller
    says how it heard the first, and each repeater how it heard the one
    after it, the last one the device.
    """
    if not isinstance(route, dict) or not route:
        return None
    repeaters = route.get("repeaters") or []
    heard = route.get("repeaterRSSI")
    heard = heard if isinstance(heard, list) else []
    if not isinstance(repeaters, list) or not all(isinstance(each, int) and not isinstance(each, bool) for each in repeaters):
        return None

    def rssi(value: Any) -> int | None:
        return None if value in _NO_RSSI else _whole(value, -150, 0)

    hops: list[list[Any]] = [
        [str(node), rssi(heard[place]) if place < len(heard) else None]
        for place, node in reversed(list(enumerate(repeaters)))
    ]
    return [*hops, [HOME, rssi(route.get("rssi"))]][:PATH_HOPS_MOST]


# ------------------------------------------------------------ the store


def _moment(value: Any) -> int | None:
    return _whole(value, int(MOMENT_LOWEST), int(MOMENT_HIGHEST))


def _clean_hops(raw: Any) -> list[list[Any]]:
    return [
        [hop[0], _whole(hop[1], -150, 255)] for hop in raw[:PATH_HOPS_MOST]
        if isinstance(hop, list) and len(hop) == 2 and isinstance(hop[0], str)
    ] if isinstance(raw, list) else []


def clean_network_paths(raw: Any) -> dict[str, Any]:
    """The stored paths, each part read with care (rule STOR-07)."""
    found: dict[str, Any] = {}
    for key, part in raw.items() if isinstance(raw, dict) else ():
        if not isinstance(key, str) or not isinstance(part, dict):
            continue
        devices = {}
        rows = part.get("devices") if isinstance(part.get("devices"), dict) else {}
        for node, row in list(rows.items())[:NETWORK_STUDY_DEVICES]:
            if not isinstance(node, str) or not isinstance(row, dict) or _moment(row.get("at")) is None:
                continue
            hops = _clean_hops(row.get("hops"))
            if not hops:
                continue
            changes = row.get("changes") if isinstance(row.get("changes"), list) else []
            devices[node] = {"at": _moment(row["at"]), "hops": hops, "changes": [
                [_moment(each[0]), _moment(each[1]), each[2], each[3]] for each in changes
                if isinstance(each, list) and len(each) == 4 and _moment(each[0]) is not None
                and _moment(each[1]) is not None and isinstance(each[2], str) and isinstance(each[3], str)
            ][-PATH_CHANGES_KEEP:]}
        found[key] = {
            "read": _moment(part.get("read")),
            "unanswered": _whole(part.get("unanswered"), 0, 1000) or 0,
            "devices": devices,
        }
    return found


class MapRefused(Exception):
    """A map was not asked for, with words for the person who pressed."""


class NetworkPathsMixin:
    """The coordinator's side of the paths."""

    def _paths_state(self) -> dict[str, Any]:
        """Held for this run only: maps being waited for, why the last
        one failed, and ZHA's tables as last read."""
        if "_paths_run" not in self.__dict__:
            self._paths_run: dict[str, Any] = {"asking": {}, "failed": {}, "zha": None, "zwave": {}}
        return self._paths_run

    def _paths_record(self) -> dict[str, Any]:
        raw = self.data.get(DATA_NETWORK_PATHS)  # type: ignore[attr-defined]
        if isinstance(raw, dict) and id(raw) == self.__dict__.get("_paths_checked"):
            return raw
        record = clean_network_paths(raw)
        self.data[DATA_NETWORK_PATHS] = record  # type: ignore[attr-defined]
        self._paths_checked = id(record)
        return record

    def _paths_keep(self, key: str, now: float, paths: dict[str, list[list[Any]]], unanswered: int = 0, whole: bool = True) -> None:
        """Keep a reading: each device's path, and its router's change.

        A device the reading does not place keeps its last path, with its
        own age: a battery device is missing while its router did not
        answer. `whole` is false for one device's route.
        """
        part = self._paths_record().setdefault(key, {"read": None, "unanswered": 0, "devices": {}})
        at = round(now)
        if whole:
            part["read"], part["unanswered"] = at, unanswered
        devices = part["devices"]
        for node, hops in paths.items():
            held = devices.get(node)
            if held is None:
                if len(devices) < NETWORK_STUDY_DEVICES:
                    devices[node] = {"at": at, "hops": hops, "changes": []}
                continue
            if held["hops"][0][0] != hops[0][0]:
                held["changes"].append([at, held["at"], held["hops"][0][0], hops[0][0]])
                del held["changes"][:-PATH_CHANGES_KEEP]
            held["at"], held["hops"] = at, hops
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _paths_drop(self, key: str, gone: set[str]) -> None:
        """Let go of the last known path of a router that is gone, and of
        each path that goes through one: a device keeps its last path
        while its router did not answer, not once the router is unplugged.
        """
        devices = (self._paths_record().get(key) or {}).get("devices") or {}
        lost = [node for node, row in devices.items() if node in gone or any(hop in gone for hop, _strength in row["hops"])]
        for node in lost:
            del devices[node]
        if lost:
            self._mark_cold_dirty()  # type: ignore[attr-defined]

    # ------------------------------------------------ Zigbee2MQTT's map

    async def network_map_ask(self, key: str) -> None:
        """A person pressed the button: ask Zigbee2MQTT for its map.

        The one message Device Sentinel sends to a network, and only on
        a press (rule STACK-13). One at a time, and none for half an hour
        after the last.
        """
        state = self._paths_state()
        if not self.network_health_on() or not is_instance(key):  # type: ignore[attr-defined]
            raise MapRefused("Measure Network Health is switched off in Settings, Advanced.")
        reader = (getattr(self, "_bridge_readers", None) or {}).get(key)
        base = _read(reader, "base_topic")
        if not base or key not in self._netstudy_state()["unsubs"]:  # type: ignore[attr-defined]
            raise MapRefused("Device Sentinel is not listening to Zigbee2MQTT yet. Try again in a minute.")
        now = dt_util.utcnow().timestamp()
        if key in state["asking"]:
            raise MapRefused("Zigbee2MQTT is reading its network map.")
        again = self._map_again(key, now)
        if again is not None:
            raise MapRefused("The map was read less than half an hour ago.")
        ticket = uuid4().hex
        minutes = min(MAP_WAIT_MOST, max(MAP_WAIT_LEAST, len(self._netstudy_devices(key)) // 2))  # type: ignore[attr-defined]
        state["asking"][key] = {"ticket": ticket, "since": now, "minutes": minutes, "stop": None}
        state["failed"].pop(key, None)
        try:
            await mqtt.async_publish(
                self.hass, f"{base}/{Z2M_TOPIC_MAP_REQUEST}",  # type: ignore[attr-defined]
                json.dumps({"type": "raw", "routes": True, "transaction": ticket}), 0, False,
            )
        except Exception as err:
            state["asking"].pop(key, None)
            LOGGER.debug("device_sentinel: the network map was not asked for: %s", err)
            raise MapRefused("The request could not be sent: Home Assistant is not connected to the MQTT broker.") from err
        asking = state["asking"].get(key)
        if asking is not None and asking["ticket"] == ticket:
            asking["stop"] = async_call_later(self.hass, minutes * 60, self._map_late(key, ticket))  # type: ignore[attr-defined]

    def _map_late(self, key: str, ticket: str) -> Callable[[Any], None]:
        @callback
        def late(_now: Any) -> None:
            asking = self._paths_state()["asking"].get(key)
            if asking is not None and asking["ticket"] == ticket:
                self._map_ended(key, f"Zigbee2MQTT did not send its map within {asking['minutes']} minutes.")

        return late

    def _map_ended(self, key: str, why: str | None) -> None:
        state = self._paths_state()
        asking = state["asking"].pop(key, None)
        if asking is not None and asking["stop"] is not None:
            asking["stop"]()
        if why is None:
            state["failed"].pop(key, None)
        else:
            state["failed"][key] = why
        self._mark_changed()  # type: ignore[attr-defined]

    def _map_again(self, key: str, now: float) -> float | None:
        """When the map can be asked for again, or None for now."""
        read = (self._paths_record().get(key) or {}).get("read")
        again = read + MAP_AGAIN_SECONDS if read is not None else None
        return again if again is not None and now < again <= now + MAP_AGAIN_SECONDS + 60 else None

    def _map_heard(self, key: str, _reader: Any, msg: Any) -> None:
        """Zigbee2MQTT sent a map: the one asked for here, or one someone
        loaded in Zigbee2MQTT itself."""
        if getattr(msg, "retain", False):
            return
        data = json.loads(self._netstudy_text(msg))  # type: ignore[attr-defined]
        if not isinstance(data, dict):
            return
        asking = self._paths_state()["asking"].get(key)
        ours = asking is not None and data.get("transaction") == asking["ticket"]
        answer = data.get("data") if isinstance(data.get("data"), dict) else {}
        if data.get("status") != "ok":
            if ours:
                self._map_ended(key, "Zigbee2MQTT could not read its network map.")
            return
        read = read_map(answer.get("value"), bool(answer.get("routes"))) if answer.get("type") == "raw" else None
        if read is None:
            if ours:
                self._map_ended(key, "Zigbee2MQTT sent a map Device Sentinel could not read.")
            return
        tables, unanswered = read
        paths = tables.paths()
        if not tables.routed:
            # Loaded without routes: a router's next hop is not in it.
            paths = {node: hops for node, hops in paths.items() if node not in tables.routers}
            held = (self._paths_record().get(key) or {}).get("devices", {})
            paths = {node: [*hops, *((held.get(hops[0][0]) or {}).get("hops") or [])][:PATH_HOPS_MOST] for node, hops in paths.items()}
        self._paths_keep(key, dt_util.utcnow().timestamp(), paths, unanswered, whole=tables.routed)
        if ours or asking is None:
            self._map_ended(key, None)

    # -------------------------------------------------- ZHA and Z-Wave

    def _paths_read_zha(self, app: Any, now: float) -> None:
        """ZHA's tables, once for each scan it makes."""
        read = read_zha(app, now)
        if read is None:
            return
        tables, mark = read
        state = self._paths_state()
        if state["zha"] == mark:
            return
        first = state["zha"] is None
        state["zha"] = mark
        paths = tables.paths()
        held = (self._paths_record().get(STACK_ZHA) or {}).get("devices", {})
        # The first reading of a run holds the tables from before the
        # restart: nothing new where the paths are the same.
        same = first and all(node in held and held[node]["hops"] == hops for node, hops in paths.items())
        if paths and not same:
            self._paths_keep(STACK_ZHA, now, paths)
        # Not at a start: after two days without power no router has been
        # heard for a day, and each is there.
        if not first:
            self._paths_drop(STACK_ZHA, tables.gone)

    def _paths_read_zwave(self, key: str, node: str, dead: bool, route: Any, now: float) -> None:
        """One device's last route, kept when it is another than before."""
        hops = zwave_hops(route)
        seen = self._paths_state()["zwave"]
        if hops is None or dead or seen.get((key, node)) == hops:
            return
        first = (key, node) not in seen
        seen[(key, node)] = hops
        part = self._paths_record().get(key) or {}
        held = part.get("devices", {}).get(node)
        if first and held is not None and held["hops"] == hops:
            return
        self._paths_keep(key, now, {node: hops}, whole=False)

    def _paths_clear(self) -> None:
        """Network Health was switched off, or the entry unloads."""
        state = self._paths_state()
        for asking in state["asking"].values():
            if asking["stop"] is not None:
                asking["stop"]()
        state["asking"].clear()
        state["failed"].clear()
        state["zha"] = None
        state["zwave"].clear()

    # ----------------------------------------------------------- views

    def _paths_nodes(self, key: str) -> dict[str, dict[str, Any]]:
        return {
            node: {"device_id": device_id, "name": self._device_name(device_id) or name}  # type: ignore[attr-defined]
            for node, (device_id, name) in self._netstudy_devices(key).items()  # type: ignore[attr-defined]
        }

    def _paths_homes(self, nodes: dict[str, dict[str, Any]], placed: Any) -> set[str]:
        """The coordinator's own node, which ZHA and Z-Wave JS list with
        their devices: the one the others are registered as connected
        through. It has no route, so it is not one still to be found."""
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        through = {
            device_field(device, "via_device_id") for row in nodes.values()
            if (device := registry.async_get(row["device_id"])) is not None
        }
        return {node for node, row in nodes.items() if row["device_id"] in through and node not in placed}

    @staticmethod
    def _paths_unit(key: str) -> str:
        return UNIT_ZWAVE if key.startswith(STACK_ZWAVE) else UNIT_ZIGBEE

    @staticmethod
    def _paths_iso(at: float | None) -> str | None:
        return dt_util.utc_from_timestamp(at).isoformat() if at is not None else None

    @staticmethod
    def _paths_who(nodes: dict[str, dict[str, Any]], node: str) -> dict[str, Any]:
        """A node as the page names it: the coordinator, its device, or a
        router Home Assistant has no device for."""
        if node == HOME:
            return {"device_id": None, "name": "the coordinator", "home": True}
        return nodes.get(node) or {"device_id": None, "name": "a device not in Home Assistant"}

    def _path_shown(self, key: str, nodes: dict[str, dict[str, Any]], hops: list[list[Any]]) -> list[dict[str, Any]]:
        unit = self._paths_unit(key)
        return [
            {**self._paths_who(nodes, node), "strength": strength, "word": strength_word(strength, unit)}
            for node, strength in hops
        ]

    def _changes_shown(self, nodes: dict[str, dict[str, Any]], changes: list[list[Any]]) -> list[dict[str, Any]]:
        return [
            {"at": self._paths_iso(at), "after": self._paths_iso(before),
             "day": dt_util.as_local(dt_util.utc_from_timestamp(at)).date().isoformat(),
             "from": self._paths_who(nodes, old), "to": self._paths_who(nodes, new)}
            for at, before, old, new in reversed(changes)
        ]

    def network_routes(self, key: str) -> dict[str, Any] | None:
        """The Routes section of a network's page (rule STACK-27), or
        None where Network Health is off or the network has no paths."""
        z2m = is_instance(key)
        if not self.network_health_on() or not (z2m or key == STACK_ZHA or key.startswith(STACK_ZWAVE)):  # type: ignore[attr-defined]
            return None
        part = self._paths_record().get(key) or {}
        if not z2m and not part.get("devices"):
            return None
        state = self._paths_state()
        asking = state["asking"].get(key)
        nodes = self._paths_nodes(key)
        devices = {node: row for node, row in (part.get("devices") or {}).items() if node in nodes}
        leaning: dict[str, int] = {}
        weakest = []
        changes = []
        for node, row in devices.items():
            path = self._path_shown(key, nodes, row["hops"])
            router = row["hops"][0][0]
            if router != HOME:
                leaning[router] = leaning.get(router, 0) + 1
            measured = [hop["strength"] for hop in path if hop["strength"] is not None]
            if measured:
                low = min(range(len(path)), key=lambda i, path=path: math.inf if path[i]["strength"] is None else path[i]["strength"])
                weakest.append({**nodes[node], "path": path, "weak_hop": low, "at": self._paths_iso(row["at"]),
                                "strength": path[low]["strength"], "word": path[low]["word"]})
            changes += [{**nodes[node], **change} for change in self._changes_shown(nodes, row["changes"])]
        weakest.sort(key=lambda row: (row["strength"], str(row["name"]).casefold()))
        changes.sort(key=lambda row: row["at"], reverse=True)
        routers = [
            {**self._paths_who(nodes, router), "devices": count,
             "path": self._path_shown(key, nodes, devices[router]["hops"]) if router in devices else []}
            for router, count in leaning.items()
        ]
        routers.sort(key=lambda row: (-row["devices"], str(row["name"]).casefold()))
        return {
            "unit": self._paths_unit(key),
            "ask": z2m,
            "asking": self._paths_iso(asking["since"]) if asking is not None else None,
            "again": self._paths_iso(self._map_again(key, dt_util.utcnow().timestamp())) if z2m else None,
            "failed": state["failed"].get(key),
            "read": self._paths_iso(part.get("read")),
            "unanswered": part.get("unanswered") or 0,
            "unplaced": self.zha_unplaced([row["device_id"] for node, row in nodes.items() if node not in devices and node not in self._paths_homes(nodes, devices)]) if key == STACK_ZHA else None,  # type: ignore[attr-defined]
            "placed": len(devices),
            "devices": len(nodes) - len(self._paths_homes(nodes, devices)),
            "direct": sum(1 for row in devices.values() if row["hops"][0][0] == HOME),
            "routers": routers,
            "weakest": weakest[:PATH_WEAKEST],
            "changes": changes[:PATH_CHANGES_KEEP],
        }

    def device_route(self, device_id: str) -> dict[str, Any] | None:
        """Its Way Home, on a device's page (rule DEV-21), or None where
        Network Health is off or its network gives no paths."""
        if not self.network_health_on():  # type: ignore[attr-defined]
            return None
        for key in self.device_networks(device_id):  # type: ignore[attr-defined]
            z2m = is_instance(key)
            if not (z2m or key == STACK_ZHA or key.startswith(STACK_ZWAVE)):
                continue
            nodes = self._paths_nodes(key)
            node = next((node for node, row in nodes.items() if row["device_id"] == device_id), None)
            part = self._paths_record().get(key) or {}
            devices = part.get("devices") or {}
            row = devices.get(node) if node is not None else None
            through = sorted((
                {**nodes[other], "strength": held["hops"][0][1],
                 "word": strength_word(held["hops"][0][1], self._paths_unit(key))}
                for other, held in devices.items() if other in nodes and node is not None and held["hops"][0][0] == node
            ), key=lambda each: str(each["name"]).casefold())
            if row is None and not through and not z2m:
                continue
            path = self._path_shown(key, nodes, row["hops"]) if row is not None else []
            facts = self.way_facts(key, [device_id, *(hop["device_id"] for hop in path if hop["device_id"])])  # type: ignore[attr-defined]
            return {
                "network": key, "network_name": self.network_name(key), "unit": self._paths_unit(key),  # type: ignore[attr-defined]
                # The device itself, the first of the picture.
                "self": {"name": self._device_name(device_id), **facts[device_id]},  # type: ignore[attr-defined]
                "days": WAY_DAYS,
                "ask": z2m, "map_read": self._paths_iso(part.get("read")),
                "at": self._paths_iso(row["at"]) if row is not None else None,
                "path": [{**hop, **facts.get(hop["device_id"], {})} for hop in path],
                "changes": self._changes_shown(nodes, row["changes"]) if row is not None else [],
                "through": through,
            }
        return None

    def paths_download(self, key: str, shown: Callable[[str], dict[str, Any]]) -> dict[str, Any] | None:
        """A network's paths for the diagnostics download: names, never
        an address (rule STACK-26)."""
        part = self._paths_record().get(key)
        if not part:
            return None

        def named(node: str) -> str:
            return "the coordinator" if node == HOME else str(shown(node)["name"])

        return {
            "read": self._paths_iso(part["read"]), "unanswered": part["unanswered"],
            "devices": [
                {**shown(node), "at": self._paths_iso(row["at"]),
                 "path": [named(hop) for hop, _strength in row["hops"]],
                 "strengths": [strength for _hop, strength in row["hops"]],
                 "router_changes": [
                     {"at": self._paths_iso(at), "after": self._paths_iso(before), "path": [named(old), named(new)]}
                     for at, before, old, new in row["changes"]
                 ]}
                for node, row in part["devices"].items()
            ],
        }


def read_node_dead(node: Any) -> bool:
    """Whether Z-Wave JS takes a device for dead: its last route did not
    carry a message."""
    return _plain(_read(node, "status")) in (_ZWAVE_DEAD, "dead")

