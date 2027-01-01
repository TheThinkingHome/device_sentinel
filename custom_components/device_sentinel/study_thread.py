# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/study_thread.py, Version: 0.33.15 (2027-01-01)

"""The Thread study: what a Thread device tells Home Assistant about
itself, and how fresh it is (rule STACK-25).

Part of the Matter study. For each Thread node paired to Home
Assistant, Device Sentinel listens on Home Assistant's own Matter
connection for ten values: its role, neighbour table, route table and
addresses, its detach, partition and parent change counters, its
reboot count, uptime and boot reason. It counts, a day at a time, how
often each arrives as an update of its own and how often it changes
with no update (as when the server rebuilds a node), and when each last
arrived. A reboot count that rises is a restart, kept with the boot
reason and the other nodes that restarted within five minutes.

At each download, each node now: its role, the role on the server's
map beside it, its parent and the link both ways, and how old each
value is.

Listening only. Nothing is read from a device and nothing is sent: no
read, no ping, no refresh of the map, and never the server's own
Thread diagnostics, which query every node over the radio. No Thread
address, short address, partition or prefix is written to the
download. Counts are kept fourteen days across restarts and dropped
whole once the Matter study is taken off.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .const import (
    DATA_THREAD_STUDY,
    LOGGER,
    STACK_MATTER,
    THREAD_RESTARTS_KEPT,
    THREAD_STUDY_DAYS,
    THREAD_STUDY_PATHS,
    THREAD_TOGETHER_SECONDS,
)
from .matter_mesh import matter_client

# The Thread interface's type in General Diagnostics' interface list.
_THREAD_INTERFACE = 4
# Thread Network Diagnostics' role numbers.
_ROLES = {0: "unspecified", 1: "unassigned", 2: "sleepy_end_device", 3: "end_device",
          4: "reed", 5: "router", 6: "leader"}
# General Diagnostics' boot reasons.
_BOOT_REASONS = {0: "unspecified", 1: "power_on", 2: "brown_out", 3: "software_watchdog",
                 4: "hardware_watchdog", 5: "software_update", 6: "software_reset"}
# An extended address carried through a float loses its last bits.
_FUZZY = 4096
# The most nodes and days one stored count may hold: more is a damaged
# file, not a house.
_NODES_MOST = 256
# A node's link is kept each time it is another than before, this many
# times a day at most, and for this many days: the tables come about once a
# day, so a fault takes weeks to see.
_LINKS_A_DAY = 12
_LINK_DAYS = 90
_ROLE_PATH, _NEIGHBOURS, _ADDRESSES, _REBOOTS, _BOOT_REASON = "0/53/1", "0/53/7", "0/51/0", "0/51/1", "0/51/4"


def _attributes(node: Any) -> dict[str, Any]:
    holder = getattr(node, "node_data", None)
    table = getattr(holder, "attributes", None)
    if not isinstance(table, dict):
        table = getattr(node, "attributes", None)
    return table if isinstance(table, dict) else {}


def _whole(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _bytes(value: Any) -> bytes | None:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, str):
        try:
            return base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            return None
    return None


def _field(entry: Any, number: int) -> Any:
    if not isinstance(entry, dict):
        return None
    return entry.get(str(number), entry.get(number))


def is_thread(attributes: dict[str, Any]) -> bool:
    """A node with a Thread interface or Thread diagnostics."""
    if attributes.get(_ROLE_PATH) is not None:
        return True
    interfaces = attributes.get(_ADDRESSES)
    return isinstance(interfaces, list) and any(
        _whole(_field(i, 7)) == _THREAD_INTERFACE for i in interfaces
    )


def own_address(attributes: dict[str, Any]) -> int | None:
    """The node's Thread extended address, from its interface list."""
    for interface in attributes.get(_ADDRESSES) or ():
        if _whole(_field(interface, 7)) != _THREAD_INTERFACE:
            continue
        raw = _bytes(_field(interface, 4))
        if raw is not None and len(raw) == 8:
            return int.from_bytes(raw, "big")
    return None


def short_address(attributes: dict[str, Any]) -> int | None:
    """The node's short address, from its mesh-local locator address
    (an address ending 0:ff:fe00:xxxx). With several, the one that
    matches its role: a router's has no child bits."""
    found: list[int] = []
    for interface in attributes.get(_ADDRESSES) or ():
        if _whole(_field(interface, 7)) != _THREAD_INTERFACE:
            continue
        for address in _field(interface, 6) or ():
            raw = _bytes(address)
            if raw is not None and len(raw) == 16 and raw[8:14] == b"\x00\x00\x00\xff\xfe\x00":
                value = int.from_bytes(raw[14:16], "big")
                if value < 0xFC00 and value not in found:
                    found.append(value)
    if not found:
        return None
    role = _whole(attributes.get(_ROLE_PATH))
    if role in (2, 3, 4, 5, 6):
        router = role in (5, 6)
        for value in found:
            if router == (not value & 0x3FF):
                return value
    return found[0]


def _same_address(a: Any, b: int | None) -> bool:
    if b is None or isinstance(a, bool) or not isinstance(a, (int, float)):
        return False
    return int(a) == b or (isinstance(a, float) and abs(int(a) - b) <= _FUZZY)


def _link(entry: Any) -> dict[str, Any] | None:
    """One direction of a link: its link quality, 0 to 3, and RSSI. The
    average RSSI, or the last where a firmware gives an average above
    -30 dBm, which no Thread link reaches."""
    if not isinstance(entry, dict):
        return None
    average, last = _whole(_field(entry, 6)), _whole(_field(entry, 7))
    rssi = average if average is not None and average <= -30 else (last if last is not None and last <= -30 else None)
    return {"lqi": _whole(_field(entry, 5)), "rssi": rssi}


def parent_of(node_id: int, tables: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    """A child's parent and the link both ways (rule STACK-25).

    A child's short address is its parent router's with a child number
    in its low ten bits, so the parent is the router whose short address
    is the child's with those bits cleared. A router has no parent. The
    child's side is the parent's entry in the child's neighbour table;
    the parent's side, the child's entry in the parent's, where the
    parent is a Matter node whose table Home Assistant holds. A parent
    that is no Matter node is a border router or another router outside
    the fabric.
    """
    attributes = tables.get(node_id) or {}
    mine = short_address(attributes)
    if mine is None or not mine & 0x3FF:
        return None
    wanted = mine & 0xFC00
    child_side = next(
        (_link(e) for e in attributes.get(_NEIGHBOURS) or () if _whole(_field(e, 2)) == wanted), None
    )
    parent = next((other for other, table in tables.items() if other != node_id and short_address(table) == wanted), None)
    parent_side = None
    if parent is not None:
        me = own_address(attributes)
        parent_side = next(
            (_link(e) for e in tables[parent].get(_NEIGHBOURS) or () if _same_address(_field(e, 0), me)), None
        )
    return {
        "parent_node": parent,
        "outside_the_fabric": parent is None,
        "child_hears": child_side,
        "parent_hears": parent_side,
    }


def _value_mark(value: Any) -> str:
    """A short mark of a value, so a change with no update can be told."""
    return repr(value)[:4096]


def clean_thread_study(raw: Any) -> dict[str, Any]:
    """The stored study, each part read with care (rule STOR-07)."""
    part = raw if isinstance(raw, dict) else {}
    days: dict[str, Any] = {}
    stored = part.get("days") if isinstance(part.get("days"), dict) else {}
    for day, table in stored.items():
        if not _day_ok(day) or not isinstance(table, dict):
            continue
        nodes: dict[str, Any] = {}
        for node, paths in list(table.items())[:_NODES_MOST]:
            if not isinstance(node, str) or not isinstance(paths, dict):
                continue
            counts = {}
            for name, row in paths.items():
                if name in THREAD_STUDY_PATHS.values() and isinstance(row, dict):
                    counts[name] = {
                        key: row[key] for key in ("events", "unannounced")
                        if _whole(row.get(key)) is not None and row[key] >= 0
                    }
            nodes[node] = counts
        days[day] = nodes
    last = part.get("last") if isinstance(part.get("last"), dict) else {}
    last = {
        node: {name: at for name, at in paths.items() if name in THREAD_STUDY_PATHS.values() and isinstance(at, str)}
        for node, paths in list(last.items())[:_NODES_MOST]
        if isinstance(node, str) and isinstance(paths, dict)
    }
    restarts = [
        row for row in (part.get("restarts") if isinstance(part.get("restarts"), list) else [])
        if isinstance(row, dict) and isinstance(row.get("at"), str) and _whole(row.get("node_id")) is not None
    ][-THREAD_RESTARTS_KEPT:]
    return {"days": days, "last": last, "restarts": restarts, "links": _clean_links(part.get("links"))}


def _clean_links(raw: Any) -> dict[str, dict[str, list[list[Any]]]]:
    """Each day's links, read with care (rule STOR-07)."""
    found: dict[str, dict[str, list[list[Any]]]] = {}
    for day, nodes in raw.items() if isinstance(raw, dict) else ():
        if not _day_ok(day) or not isinstance(nodes, dict):
            continue
        kept = {
            node: good for node, rows in list(nodes.items())[:_NODES_MOST]
            if isinstance(node, str) and isinstance(rows, list) and (good := [row for row in rows if _link_row_ok(row)][:_LINKS_A_DAY])
        }
        if kept:
            found[day] = kept
    return found


def _link_row_ok(row: Any) -> bool:
    return (
        isinstance(row, list) and len(row) == 6 and isinstance(row[0], str) and isinstance(row[1], str)
        and all(each is None or (isinstance(each, int) and not isinstance(each, bool) and -200 <= each <= 255) for each in row[2:])
    )


def _day_ok(day: Any) -> bool:
    if not isinstance(day, str):
        return False
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return False
    return True


class ThreadStudyMixin:
    """The coordinator's side of the Thread study."""

    def _thread_study_state(self) -> dict[str, Any]:
        if "_thread_study" not in self.__dict__:
            self._thread_study = {"client": None, "unsubs": {}, "since": None, "marks": {}, "reboots": {}, "moved": True}
        return self._thread_study

    def _thread_record(self) -> dict[str, Any]:
        raw = self.data.get(DATA_THREAD_STUDY)  # type: ignore[attr-defined]
        if isinstance(raw, dict) and id(raw) == self.__dict__.get("_thread_record_checked"):
            return raw
        record = clean_thread_study(raw)
        self.data[DATA_THREAD_STUDY] = record  # type: ignore[attr-defined]
        self._thread_record_checked = id(record)
        return record

    @staticmethod
    def _thread_today() -> str:
        return dt_util.as_local(dt_util.utcnow()).date().isoformat()

    def _thread_count(self, node_id: int, path: str, kind: str) -> None:
        name = THREAD_STUDY_PATHS[path]
        record = self._thread_record()
        today = record["days"].setdefault(self._thread_today(), {})
        if str(node_id) not in today and len(today) >= _NODES_MOST:
            return
        row = today.setdefault(str(node_id), {}).setdefault(name, {})
        row[kind] = row.get(kind, 0) + 1
        if kind == "events":
            record["last"].setdefault(str(node_id), {})[name] = dt_util.utcnow().isoformat()
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    @callback
    def _thread_study_tick(self, now: float) -> None:
        """Listen to each Thread node not yet listened to, and note each
        value that changed with no update and each restart. Safe every
        minute; nothing here reaches a device."""
        state = self._thread_study_state()
        client = matter_client(self.hass)  # type: ignore[attr-defined]
        if client is None or not callable(getattr(client, "subscribe_events", None)):
            self._thread_study_clear()
            return
        if client is not state["client"]:
            self._thread_study_clear()
            state["client"] = client
            state["since"] = now
        try:
            nodes = list(client.get_nodes() or [])
        except Exception as err:  # noqa: BLE001 - another integration's client
            LOGGER.debug("device_sentinel: Matter nodes not read for the Thread study: %s", err)
            return
        for node in nodes:
            number = _whole(getattr(node, "node_id", None))
            attributes = _attributes(node)
            if number is None or not is_thread(attributes):
                continue
            self._thread_watch_node(client, number, attributes, now)
        if state["moved"]:
            state["moved"] = False
            self._thread_links(nodes)

    def _thread_watch_node(self, client: Any, number: int, attributes: dict[str, Any], now: float) -> None:
        state = self._thread_study_state()
        marks = state["marks"].setdefault(number, {})
        for path in THREAD_STUDY_PATHS:
            key = (number, path)
            value = attributes.get(path)
            if key not in state["unsubs"]:
                try:
                    state["unsubs"][key] = client.subscribe_events(
                        self._thread_heard(number, path), node_filter=number, attr_path_filter=path
                    )
                except Exception as err:  # noqa: BLE001
                    LOGGER.debug("device_sentinel: Thread value %s of node %s not listened to: %s", path, number, err)
                    continue
                marks[path] = _value_mark(value)
                continue
            mark = _value_mark(value)
            if marks.get(path) != mark:
                # Changed with no update of its own, as when the server
                # rebuilds a node after it comes back.
                marks[path] = mark
                state["moved"] = True
                self._thread_count(number, path, "unannounced")
        self._thread_check_restart(number, attributes, now, "tick")

    def _thread_links(self, nodes: list[Any]) -> None:
        """Keep each child's router and the strength of the link between
        them, both ways, where they are other than the last kept today."""
        tables = {
            number: attributes for node in nodes
            if (number := _whole(getattr(node, "node_id", None))) is not None and is_thread(attributes := _attributes(node))
        }
        today = self._thread_record()["links"].setdefault(self._thread_today(), {})
        at = dt_util.utcnow().isoformat(timespec="seconds")
        for number in tables:
            link = parent_of(number, tables)
            if link is None or (str(number) not in today and len(today) >= _NODES_MOST):
                continue
            # A border router is told by the address it has on this network.
            router = str(link["parent_node"]) if link["parent_node"] is not None else f"border {(short_address(tables[number]) or 0) >> 10}"
            hears, heard = link["child_hears"] or {}, link["parent_hears"] or {}
            row = [at, router, hears.get("lqi"), hears.get("rssi"), heard.get("lqi"), heard.get("rssi")]
            rows = today.setdefault(str(number), [])
            if _link_row_ok(row) and len(rows) < _LINKS_A_DAY and (not rows or rows[-1][1:] != row[1:]):
                rows.append(row)
                self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _thread_heard(self, number: int, path: str):
        """The listener for one value of one node: cheap, never raises."""

        def heard(_event: Any, value: Any) -> None:
            try:
                state = self._thread_study_state()
                state["marks"].setdefault(number, {})[path] = _value_mark(value)
                self._thread_count(number, path, "events")
                state["moved"] = True
                if path == _REBOOTS:
                    attributes = {}
                    client = state["client"]
                    if client is not None:
                        try:
                            attributes = _attributes(client.get_node(number))
                        except Exception:  # noqa: BLE001 - the boot reason is a nicety
                            attributes = {}
                    self._thread_check_restart(number, {**attributes, _REBOOTS: value}, dt_util.utcnow().timestamp(), "event")
            except Exception as err:  # noqa: BLE001 - a listener on another integration's client never raises
                LOGGER.debug("device_sentinel: a Thread value was not counted: %s", err)

        return heard

    def _thread_check_restart(self, number: int, attributes: dict[str, Any], now: float, how: str) -> None:
        """A reboot count higher than the one held is a restart."""
        state = self._thread_study_state()
        count = _whole(attributes.get(_REBOOTS))
        if count is None:
            return
        held = state["reboots"].get(number)
        state["reboots"][number] = count
        if held is None or count <= held:
            return
        record = self._thread_record()
        at = dt_util.utc_from_timestamp(now)
        together = []
        for row in record["restarts"]:
            when = dt_util.parse_datetime(row["at"])
            if when is not None and abs((at - when).total_seconds()) <= THREAD_TOGETHER_SECONDS and row["node_id"] != number:
                together.append(row["node_id"])
                row.setdefault("together", [])
                if number not in row["together"]:
                    row["together"].append(number)
        reason = _whole(attributes.get(_BOOT_REASON))
        record["restarts"].append({
            "at": at.isoformat(),
            "node_id": number,
            "device_id": self._thread_device_of(number),
            "restarts": count - held,
            "boot_reason": _BOOT_REASONS.get(reason, reason) if reason is not None else None,
            "power": self._thread_power(number),
            "heard_by": how,
            "together": together,
        })
        del record["restarts"][:-THREAD_RESTARTS_KEPT]
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _thread_device_of(self, number: int) -> str | None:
        try:
            return self._mesh_devices().get(number)  # type: ignore[attr-defined, no-any-return]
        except Exception:  # noqa: BLE001 - a name is a nicety
            return None

    def _thread_power(self, number: int) -> str | None:
        device_id = self._thread_device_of(number)
        if device_id is None:
            return None
        try:
            power = self.power_of(device_id)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            return None
        kind = power.get("kind") if isinstance(power, dict) else None
        return kind if isinstance(kind, str) else None

    @callback
    def _thread_study_clear(self) -> None:
        """Stop listening. The counts kept stay until the fold."""
        state = self._thread_study_state()
        for unsub in list(state["unsubs"].values()):
            try:
                unsub()
            except Exception as err:  # noqa: BLE001 - the client may already be gone
                LOGGER.debug("device_sentinel: a Thread listener was already gone: %s", err)
        state["unsubs"].clear()
        state["marks"].clear()
        state["reboots"].clear()
        state["client"] = None
        state["since"] = None

    def thread_study_fold(self) -> None:
        """Fourteen days, or nothing once the Matter study is taken off."""
        if STACK_MATTER not in self.studied:  # type: ignore[attr-defined]
            if DATA_THREAD_STUDY in self.data:  # type: ignore[attr-defined]
                self.data.pop(DATA_THREAD_STUDY, None)  # type: ignore[attr-defined]
                self._mark_cold_dirty()  # type: ignore[attr-defined]
            return
        record = self._thread_record()
        first = (dt_util.as_local(dt_util.utcnow()).date().toordinal() - (THREAD_STUDY_DAYS - 1))
        for day in list(record["days"]):
            if datetime.strptime(day, "%Y-%m-%d").date().toordinal() < first:
                del record["days"][day]
                self._mark_cold_dirty()  # type: ignore[attr-defined]
        oldest = dt_util.as_local(dt_util.utcnow()).date().toordinal() - _LINK_DAYS
        for day in [day for day, rows in record["links"].items() if not rows or datetime.strptime(day, "%Y-%m-%d").date().toordinal() <= oldest]:
            del record["links"][day]
            self._mark_cold_dirty()  # type: ignore[attr-defined]

    def thread_study_download(self) -> dict[str, Any]:
        """The study for the diagnostics download (rule STACK-25)."""
        state = self._thread_study_state()
        record = self._thread_record()
        client = state["client"] or matter_client(self.hass)  # type: ignore[attr-defined]
        info = getattr(client, "server_info", None)
        nodes: list[Any] = []
        try:
            nodes = list(client.get_nodes() or []) if client is not None else []
        except Exception as err:  # noqa: BLE001
            LOGGER.debug("device_sentinel: Matter nodes not read for the Thread download: %s", err)
        tables = {}
        for node in nodes:
            number = _whole(getattr(node, "node_id", None))
            attributes = _attributes(node)
            if number is not None and is_thread(attributes):
                tables[number] = attributes
        since = state["since"]
        now = dt_util.utcnow()
        map_roles, map_age = self._thread_map_roles()
        rows = []
        for number, attributes in sorted(tables.items()):
            last = record["last"].get(str(number)) or {}
            ages = {}
            for name in THREAD_STUDY_PATHS.values():
                at = dt_util.parse_datetime(last[name]) if name in last else None
                if at is not None and since is not None and at.timestamp() >= since:
                    ages[name] = round((now - at).total_seconds())
                elif at is not None:
                    ages[name] = f"before this start, {round((now - at).total_seconds())} s"
                else:
                    ages[name] = "before listening"
            role = _whole(attributes.get(_ROLE_PATH))
            reason = _whole(attributes.get(_BOOT_REASON))
            rows.append({
                "node_id": number,
                "device_id": self._thread_device_of(number),
                "role": _ROLES.get(role, role) if role is not None else None,
                "map_role": map_roles.get(number),
                "parent": parent_of(number, tables),
                "detached": _whole(attributes.get("0/53/14")),
                "partition_changes": _whole(attributes.get("0/53/19")),
                "parent_changes": _whole(attributes.get("0/53/21")),
                "reboot_count": _whole(attributes.get(_REBOOTS)),
                "boot_reason": _BOOT_REASONS.get(reason, reason) if reason is not None else None,
                "uptime_s": _whole(attributes.get("0/51/2")),
                "age_s": ages,
            })
        return {
            "server": {
                "sdk_version": getattr(info, "sdk_version", None),
                "schema": getattr(info, "schema_version", None),
            },
            "listening": bool(state["unsubs"]),
            "listening_since": dt_util.utc_from_timestamp(since).isoformat() if since else None,
            "map_age_s": map_age,
            "nodes": rows,
            "arrivals": {day: record["days"][day] for day in sorted(record["days"])},
            "restarts": list(record["restarts"]),
            # Each child's router and link by day: when, the router, then the
            # quality (0 to 3) and RSSI the child hears, and the router hears.
            "links": {day: record["links"][day] for day in sorted(record["links"])},
        }

    def _thread_map_roles(self) -> tuple[dict[int, str], int | None]:
        """Each node's role on the server's map, and the map's age."""
        try:
            graph = self._mesh_state().get("graph")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            return {}, None
        if not isinstance(graph, dict):
            return {}, None
        roles = {}
        for node in graph.get("nodes") or ():
            if isinstance(node, dict) and _whole(node.get("node_id")) is not None and isinstance(node.get("role"), str):
                roles[_whole(node["node_id"])] = node["role"]
        collected = graph.get("collected_at")
        age = None
        if isinstance(collected, (int, float)) and not isinstance(collected, bool):
            # The server dates its map in milliseconds.
            age = round(dt_util.utcnow().timestamp() - collected / 1000)
        return roles, age
