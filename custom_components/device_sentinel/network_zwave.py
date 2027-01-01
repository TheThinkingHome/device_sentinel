# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_zwave.py, Version: 0.33.16 (2027-01-01)

"""What happens on a Z-Wave network, as Z-Wave JS says it (rule STACK-32).

Z-Wave JS calls a device dead when it does not confirm a command, and
alive the moment it answers. A device can be dead for a second, which a
look once a minute misses, and Z-Wave JS's own count of dropped commands
does not count it. So its words are listened to as they come: a device
dead and back, the controller silent or unable to send, a device added,
removed or not set up, and the routes rebuilt. Between which two devices
a message last failed is read with the route once a minute.

Listening only. Nothing is sent to the network, nothing here judges a
device, and nothing alerts: a dead device is reported by its status
sensor (rule STACK-05).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .const import LOGGER, NETWORK_STUDY_DEVICES, STACK_ZWAVE
from .study_stacks import _listed, _plain, _read

THE_CONTROLLER = "the controller"
# A device's status and the controller's, as Z-Wave JS numbers them.
_DEAD = (3, "dead")
_UP = (1, 2, 4, "asleep", "awake", "alive")
_CONTROLLER = {0: None, 1: "controller_unresponsive", 2: "controller_jammed"}
_CONTROLLER_READY = "controller_ready"
# A device that goes dead all day would push every other event out: this
# many of one device's are kept, and its hours keep the count.
DEVICE_EVENTS_MOST = 100
EVENTS_SHOWN = 100
# The speed of a route by Z-Wave JS's number for it, in kbps. The last is
# Long Range.
_SPEEDS = {1: 9.6, 2: 40, 3: 100, 4: 100}
_PAIR = ">"


def clean_zwave_part(part: dict[str, Any], moment_ok: Callable[[Any], bool]) -> dict[str, Any]:
    """What is kept of a Z-Wave network beside its counts, read with care
    (rule STOR-07)."""
    dead = part.get("dead") if isinstance(part.get("dead"), dict) else {}
    gone = part.get("gone") if isinstance(part.get("gone"), dict) else {}
    trouble = part.get("trouble")
    return {
        # Since when Z-Wave JS's words are listened to.
        "heard": part.get("heard") if moment_ok(part.get("heard")) else None,
        # Each device dead now, and since when: 0 where it was dead before
        # Device Sentinel began to listen.
        "dead": {
            node: since for node, since in list(dead.items())[:NETWORK_STUDY_DEVICES]
            if isinstance(node, str) and not isinstance(since, bool) and (since == 0 or moment_ok(since))
        },
        # The controller's trouble now, and since when.
        "trouble": trouble if (
            isinstance(trouble, list) and len(trouble) == 2 and trouble[0] in _CONTROLLER.values()
            and trouble[0] is not None and moment_ok(trouble[1])
        ) else None,
        # The names of the devices removed.
        "gone": {
            node: name[:120] for node, name in list(gone.items())[-NETWORK_STUDY_DEVICES:]
            if isinstance(node, str) and isinstance(name, str)
        },
    }


def _seconds(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


class NetworkZwaveMixin:
    """The coordinator's side of what happens on a Z-Wave network."""

    # ------------------------------------------------------- listening

    def _zwave_follow(self, key: str, controller: Any, now: float) -> set[Any]:
        """Listen to one network's controller and devices, and put right
        what was missed while nobody listened. What is listened to is told,
        so the rest can be let go."""
        part = self._netstudy_part(key, now)  # type: ignore[attr-defined]
        first = part["heard"] is None
        if first:
            part["heard"] = round(now)
        heard = {self._zwave_hear(key, "", controller, {
            "status changed": lambda data: self._zwave_controller(key, _plain(_read_data(data, "status")), _now()),
            "node added": lambda data: self._zwave_added(key, _node_id(data), _now()),
            "node removed": lambda data: self._zwave_removed(key, _node_id(data), _now()),
            "rebuild routes done": lambda _data: self._zwave_note(key, "routes_rebuilt", THE_CONTROLLER, "", _now()),
        })}
        self._zwave_controller(key, _plain(_read(controller, "status")), now)
        nodes = _listed(_read(controller, "nodes"))
        there = set()
        for node in nodes:
            if _read(node, "is_controller_node"):
                continue
            name = str(_plain(_read(node, "node_id")))
            there.add(name)
            heard.add(self._zwave_hear(key, name, node, {
                "dead": lambda _data, name=name: self._zwave_dead(key, name, _now()),
                "alive": lambda _data, name=name: self._zwave_back(key, name, _now()),
                # The first tries of a set-up are followed by another.
                "interview failed": lambda data, name=name: (
                    self._zwave_note(key, "interviews_failed", name, "", _now())
                    if (_read_data(data, "args") or {}).get("isFinal", True) else None
                ),
            }))
            status = _plain(_read(node, "status"))
            if status in _DEAD:
                if first:
                    part["dead"].setdefault(name, 0)
                self._zwave_dead(key, name, now)
            elif status in _UP:
                self._zwave_back(key, name, now)
        if there:
            for name in [name for name in part["dead"] if name not in there]:
                del part["dead"][name]
            # A device's name is gone from Home Assistant by the time
            # Z-Wave JS's word that it was removed is read.
            self._netstudy_state()["names"][key] = {  # type: ignore[attr-defined]
                node: row[1] for node, row in self._netstudy_devices(key).items()  # type: ignore[attr-defined]
            }
        return heard

    def _zwave_hear(self, key: str, node: str, source: Any, handlers: dict[str, Callable[[Any], None]]) -> Any:
        """Subscribe to one object's words, once. The object is held, so
        that another is never taken for it."""
        held = self._netstudy_state()["zwave"]  # type: ignore[attr-defined]
        mark = (id(source), key, node)
        if mark in held:
            return mark
        unsubs: list[Callable[[], None]] = []
        on = getattr(source, "on", None)
        if callable(on):
            for event, handler in handlers.items():
                try:
                    unsub = on(event, self._zwave_hearing(handler))
                    if callable(unsub):
                        unsubs.append(unsub)
                except Exception as err:  # noqa: BLE001 - a library behaving oddly
                    LOGGER.debug("device_sentinel: Z-Wave's %s is not listened to: %s", event, err)
        held[mark] = (source, unsubs)
        return mark

    def _zwave_hearing(self, handler: Callable[[Any], None]) -> Callable[..., None]:
        """One listener: it never raises into the library."""

        @callback
        def hearing(data: Any = None) -> None:
            try:
                if self.network_health_on():  # type: ignore[attr-defined]
                    handler(data)
            except Exception as err:  # noqa: BLE001 - recording never stops the library
                LOGGER.debug("device_sentinel: a Z-Wave event was not counted: %s", err)

        return hearing

    def _zwave_unhear(self, still: set[Any]) -> None:
        """Let go of every object but these."""
        held = self._netstudy_state()["zwave"]  # type: ignore[attr-defined]
        for mark in [mark for mark in held if mark not in still]:
            self._netstudy_drop(held.pop(mark)[1])  # type: ignore[attr-defined]

    # -------------------------------------------------- what happened

    def _zwave_note(self, key: str, what: str, node: str, why: str, now: float, count: bool = True) -> None:
        """Count one thing that happened, and keep it as an event."""
        if count:
            self._netstudy_add(key, now, {what: 1}, None if node == THE_CONTROLLER else node)  # type: ignore[attr-defined]
        events = self._netstudy_part(key, now)["events"]  # type: ignore[attr-defined]
        mine = [row for row in events if row[2] == node]
        if len(mine) >= DEVICE_EVENTS_MOST:
            events.remove(mine[0])
        self._netstudy_event(key, now, what, node, why)  # type: ignore[attr-defined]
        self._netstudy_state()["unsaved"] = True  # type: ignore[attr-defined]

    def _zwave_dead(self, key: str, node: str, now: float) -> None:
        """A device was called dead. One that was dead before Z-Wave JS or
        Home Assistant restarted is called dead again, and is the same."""
        dead = self._netstudy_part(key, now)["dead"]  # type: ignore[attr-defined]
        if node in dead or len(dead) >= NETWORK_STUDY_DEVICES:
            return
        dead[node] = round(now, 1)
        self._zwave_note(key, "went_dead", node, "", now)
        self.network_hours_seen(key, now, node, "went_dead")  # type: ignore[attr-defined]

    def _zwave_back(self, key: str, node: str, now: float) -> None:
        """A dead device answered."""
        since = self._netstudy_part(key, now)["dead"].pop(node, None)  # type: ignore[attr-defined]
        if since is None:
            return
        self._zwave_note(key, "came_back", node, str(round(max(0.0, now - since), 1)) if since else "", now)
        self.network_hours_seen(key, now, node, "came_back")  # type: ignore[attr-defined]

    def _zwave_controller(self, key: str, status: Any, now: float) -> None:
        """The controller stopped answering or could not send, or is ready
        again."""
        if status not in _CONTROLLER or isinstance(status, bool):
            return
        part = self._netstudy_part(key, now)  # type: ignore[attr-defined]
        trouble, held = _CONTROLLER[status], part["trouble"]
        if (held[0] if held else None) == trouble:
            return
        if held:
            self._zwave_note(key, _CONTROLLER_READY, THE_CONTROLLER, f"{held[0]} {round(max(0.0, now - held[1]), 1)}", now, count=False)
        part["trouble"] = [trouble, round(now, 1)] if trouble else None
        if trouble:
            self._zwave_note(key, trouble, THE_CONTROLLER, "", now)

    def _zwave_added(self, key: str, node: str | None, now: float) -> None:
        if node is not None:
            self._netstudy_part(key, now)["gone"].pop(node, None)  # type: ignore[attr-defined]
            self._zwave_note(key, "device_added", node, "", now)

    def _zwave_removed(self, key: str, node: str | None, now: float) -> None:
        if node is None:
            return
        part = self._netstudy_part(key, now)  # type: ignore[attr-defined]
        part["dead"].pop(node, None)
        name = self._netstudy_state()["names"].get(key, {}).get(node)  # type: ignore[attr-defined]
        if name:
            part["gone"][node] = name[:120]
        self._zwave_note(key, "device_removed", node, "", now)

    def _zwave_route(self, key: str, node: str, route: dict[str, Any], sent: int | None, now: float) -> None:
        """How fast a device's last route was, and between which two
        devices a message failed on the way: told of each message once,
        and as an event once an hour."""
        state = self._netstudy_state()  # type: ignore[attr-defined]
        state["speeds"][(key, node)] = _SPEEDS.get(_plain(route.get("protocolDataRate")))
        pair = route.get("routeFailedBetween")
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(isinstance(each, int) and not isinstance(each, bool) for each in pair):
            state["failures"][(key, node)] = None
            return
        said = (tuple(pair), sent)
        fresh = (key, node) in state["failures"]
        if state["failures"].get((key, node)) == said:
            return
        state["failures"][(key, node)] = said
        # The first reading of a run can be of a message counted before it.
        if not fresh:
            return
        between = _PAIR.join(str(each) for each in pair)
        if any(
            row[1] == "route_failed" and row[2] == node and row[3] == between and now - row[0] < 3600
            for row in self._netstudy_part(key, now)["events"]  # type: ignore[attr-defined]
        ):
            self._netstudy_add(key, now, {"route_failed": 1}, node)  # type: ignore[attr-defined]
            return
        self._zwave_note(key, "route_failed", node, between, now)

    # ----------------------------------------------------------- views

    def network_zwave(self, key: str) -> dict[str, Any] | None:
        """What a Z-Wave network's page tells of what happened, or None
        where Network Health is off or the network is not Z-Wave."""
        if not self.network_health_on() or not key.startswith(STACK_ZWAVE):  # type: ignore[attr-defined]
            return None
        part = self._netstudy_record().get(key)  # type: ignore[attr-defined]
        if part is None or part["heard"] is None:
            return None
        nodes = self._netstudy_devices(key)  # type: ignore[attr-defined]

        def who(node: str) -> dict[str, Any]:
            if node == THE_CONTROLLER:
                return {"device_id": None, "name": node}
            device_id, name = nodes.get(node, (None, None))
            if device_id is None:
                return {"device_id": None, "name": part["gone"].get(node) or "a device no longer here"}
            return {"device_id": device_id, "name": self._device_name(device_id) or name}  # type: ignore[attr-defined]

        rows = zwave_rows(part)
        return {
            "since": _iso(part["heard"]),
            "latest": [
                {**{name: value for name, value in row.items() if name not in ("node", "place")}, **who(row["node"]), "at": _iso(row["at"]), "since": _iso(row["since"]),
                 "between": [who(node) for node in row["between"]]}
                for row in rows[:EVENTS_SHOWN]
            ],
            **self.zwave_page(key, part, who),  # type: ignore[attr-defined]
        }

    def _zwave_download(self, key: str, part: dict[str, Any], shown: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
        """What the download adds for a Z-Wave network (rule STACK-26)."""
        if not key.startswith(STACK_ZWAVE):
            return {}
        speeds = self._netstudy_state()["speeds"]  # type: ignore[attr-defined]
        listening = [mark for mark in self._netstudy_state()["zwave"] if mark[1] == key]  # type: ignore[attr-defined]
        return {
            "events_since": _iso(part["heard"]) if part["heard"] is not None else None,
            "listening_to": len(listening),
            "dead_now": [{**shown(node), "since": _iso(since) if since else None} for node, since in part["dead"].items()],
            "controller_trouble": {"what": part["trouble"][0], "since": _iso(part["trouble"][1])} if part["trouble"] else None,
            "speeds_kbps": [{**shown(node), "kbps": speed} for (held, node), speed in speeds.items() if held == key and speed is not None],
        }


def zwave_rows(part: dict[str, Any]) -> list[dict[str, Any]]:
    """The events of a Z-Wave network with one row for each device and
    each thing that happened to it, the newest first. A device that went
    dead and came back is one row, with how long it was dead."""
    rows: dict[tuple[str, str, str], dict[str, Any]] = {}
    for place, (at, what, node, why) in enumerate(part["events"]):
        lasted: float | None = None
        ended = what in ("came_back", _CONTROLLER_READY)
        if what == "came_back":
            what, lasted, why = "went_dead", _seconds(why), ""
        elif what == _CONTROLLER_READY:
            what, _space, after = why.partition(" ")
            lasted, why = _seconds(after), ""
        row = rows.setdefault((what, node, why), {
            "at": at, "since": at, "what": what, "node": node, "times": 0, "lasted": [],
            "now": False, "between": why.split(_PAIR) if what == "route_failed" and _PAIR in why else [],
        })
        row["at"], row["place"] = at, place
        if not ended:
            row["times"] += 1
        elif lasted is not None:
            row["lasted"] = [min([lasted, *row["lasted"]]), max([lasted, *row["lasted"]])]
    for (what, node, _why), row in rows.items():
        row["now"] = node in part["dead"] if what == "went_dead" else bool(part["trouble"]) and part["trouble"][0] == what
    return sorted(rows.values(), key=lambda row: -row["place"])


def _now() -> float:
    return dt_util.utcnow().timestamp()


def _iso(moment: float) -> str:
    return dt_util.utc_from_timestamp(moment).isoformat()


def _read_data(data: Any, name: str) -> Any:
    return data.get(name) if isinstance(data, dict) else None


def _node_id(data: Any) -> str | None:
    node = _read_data(data, "node")
    number = _plain(_read(node, "node_id"))
    return str(number) if isinstance(number, int) and not isinstance(number, bool) else None
