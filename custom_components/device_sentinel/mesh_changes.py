# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/mesh_changes.py, Version: 0.33.13 (2026-12-31)

"""What changes around a mesh, seen as it happens (rules SIG-32, SIG-33).

A Zigbee network shares its band with the house's own Wi-Fi and with the
neighbors', leans on the routers it has, and restarts with Zigbee2MQTT.
Each of these is read from what Device Sentinel hears anyway: the Wi-Fi
scan, Zigbee2MQTT's own messages and ZHA's list of devices. Nothing is
asked of a network.

A Wi-Fi network heard faintly comes and goes with each scan, so a Wi-Fi
change counts only once it has held for hours, and is then dated from
when it was first seen.
"""

from __future__ import annotations

from typing import Any


from .const import (
    DATA_NETWORK_KNOWN,
    LOGGER,
    NC_POWER,
    NC_LOST_COORDINATOR,
    NC_RESTARTED,
    NC_ROUTER_ADDED,
    NC_ROUTER_REMOVED,
    NC_WIFI_NEIGHBOR,
    NC_WIFI_OWN,
    STACK_ZHA,
    WIFI_KEY,
)
from .study_stacks import _read, zha_is_router

# One scan in five minutes is enough to tell an hour by.
TALLY_SECONDS = 300.0
HOUR_SECONDS = 3600.0
# How many hours in a row a Wi-Fi change must hold: the house's own is
# heard well, a neighbor's is not.
OWN_HOURS = 3
NEIGHBOR_HOURS = 6
# How much longer than that one half of a move waits for the other.
MOVE_HOURS = 3
# The first hours in a house say what is there, not what changed.
LEARN_HOURS = NEIGHBOR_HOURS + MOVE_HOURS
# A neighbor begins to count at the first and stops below the second, so
# one heard at about 50% is not a change each day (rule SIG-20).
NEIGHBOR_ON = 50
NEIGHBOR_OFF = 40
NEIGHBORS_MOST = 60
PENDING_MOST = 60
# A re-pair takes a router off the network's list for a moment.
ROUTER_HOLD_SECONDS = 600.0
# A neighbor whose network has no name.
HIDDEN = ""

Key = tuple[str | None, int]


def _channels(value: Any) -> list[int]:
    """A stored list of 2.4 GHz channels, read with care."""
    return sorted({one for one in value if isinstance(one, int) and not isinstance(one, bool) and 1 <= one <= 14}) if isinstance(value, list) else []


class WifiTally:
    """Which 2.4 GHz channels the house's own Wi-Fi and each neighbor are
    on, from scan after scan. `own` is the group None; a neighbor is its
    network's name."""

    def __init__(self) -> None:
        self.hour: int | None = None
        self.scans = 0
        # In the hour being heard: scans that heard it, and those that
        # heard it at the level that begins to count.
        self.heard: dict[Key, list[int]] = {}
        # Since when it has been heard without an hour's break, and last.
        self.since: dict[Key, float] = {}
        self.last: dict[Key, float] = {}
        # Hours in a row that say otherwise than what is known.
        self.runs: dict[Key, int] = {}

    def pending(self, known: dict[str | None, list[int]], now: float) -> list[list[Any]]:
        """What a restart would lose: since when each channel not yet known
        is heard, and when a known one was heard last, where that is not
        now (rule SIG-33)."""
        rows = [
            [group, channel, round(self.since.get((group, channel), last)), round(last)]
            for (group, channel), last in self.last.items()
            if channel not in known.get(group, []) or last < now
        ]
        # The house's own first, then the newest.
        rows.sort(key=lambda row: (row[0] is not None, -row[3], row[1]))
        return rows[:PENDING_MOST]

    def resume(self, rows: Any) -> None:
        """Take up what the last run had heard."""
        for row in rows if isinstance(rows, list) else ():
            if not isinstance(row, list) or len(row) != 4 or not (row[0] is None or isinstance(row[0], str)):
                continue
            if not _channels([row[1]]) or not all(isinstance(at, int) and not isinstance(at, bool) and at > 0 for at in row[2:]):
                continue
            self.since[(row[0], row[1])], self.last[(row[0], row[1])] = float(row[2]), float(row[3])

    def add(self, now: float, levels: dict[Key, int]) -> None:
        """One scan: the strongest level of each group on each channel."""
        self.scans += 1
        for key, level in levels.items():
            own = key[0] is None
            if not own and level < NEIGHBOR_OFF:
                continue
            row = self.heard.setdefault(key, [0, 0])
            row[0] += 1
            row[1] += own or level >= NEIGHBOR_ON
            if now - self.last.get(key, 0.0) > HOUR_SECONDS + TALLY_SECONDS:
                self.since[key] = now
            self.last[key] = now

    def close(self, known: dict[str | None, list[int]], started: float) -> list[tuple[str | None, list[int], list[int], float]]:
        """End the hour that began at `started`. Each group whose channels
        have changed: the group, what they were, what they are, and when
        that was first seen."""
        scans, heard = self.scans, self.heard
        self.scans, self.heard = 0, {}
        if not scans:
            return []
        for key in {*heard, *self.runs, *((group, channel) for group, channels in known.items() for channel in channels)}:
            times, strong = heard.get(key, (0, 0))
            held = key[1] in known.get(key[0], [])
            if not held:
                otherwise = strong * 2 >= scans
            else:
                # One of the house's own access points, heard now and
                # then, is still there.
                otherwise = not times if key[0] is None else times * 2 < scans
            if otherwise:
                self.runs[key] = self.runs.get(key, 0) + 1
                if held:
                    self.since.setdefault(key, started)
            else:
                self.runs.pop(key, None)
        found = []
        for group in {key[0] for key in self.runs}:
            need = OWN_HOURS if group is None else NEIGHBOR_HOURS
            mine = {key: hours for key, hours in self.runs.items() if key[0] == group}
            ripe = [key for key, hours in mine.items() if hours >= need]
            # A move is one channel left and another taken: the half that
            # is ripe first waits for the other, and not for long.
            if not ripe or (len(ripe) < len(mine) and max(mine.values()) < need + MOVE_HOURS):
                continue
            was = known.get(group, [])
            now = sorted(set(was) ^ {key[1] for key in ripe})
            began = [self.since[key] for key in ripe if key[1] not in was and key in self.since]
            ended = [self.last[key] for key in ripe if key[1] in was and key in self.last]
            found.append((group, was, now, min(began) if began else max(ended, default=started)))
            for key in ripe:
                del self.runs[key]
        for table in (self.since, self.last):
            for key in [key for key in table if key not in heard and key not in self.runs and key[1] not in known.get(key[0], [])]:
                del table[key]
        return found


class MeshChangesMixin:
    """The coordinator's side: what is known, and what has changed."""

    _wifi_tally: WifiTally | None = None
    _wifi_tally_at: float = 0.0
    _around_at: float = 0.0
    # Each router seen to come or go, and since when.
    _router_waits: dict[tuple[str, str], float] | None = None
    # The last return of each Zigbee2MQTT told.
    _restarts_told: dict[str, float] | None = None

    def _network_known(self, key: str) -> dict[str, Any]:
        """What a network looked like when last read, made where it is not
        there or is damaged."""
        known = self.data.get(DATA_NETWORK_KNOWN)  # type: ignore[attr-defined]
        if not isinstance(known, dict):
            known = self.data[DATA_NETWORK_KNOWN] = {}  # type: ignore[attr-defined]
        entry = known.get(key)
        if not isinstance(entry, dict):
            entry = known[key] = {}
        return entry

    # ------------------------------------------------------------- Wi-Fi

    def _wifi_levels(self) -> dict[Key, int]:
        """The latest scan, 2.4 GHz only: the strongest level of the
        house's own Wi-Fi and of each neighbor, on each channel."""
        rows = [row for row in self._air_rows() if row["channel"] <= 14]  # type: ignore[attr-defined]
        named = {row["channel"] for row in rows if row["ssid"]}
        levels: dict[Key, int] = {}
        for row in rows:
            # A network with no name is most often a second one of a
            # router that is heard by name on the same channel.
            if not row["own"] and not row["ssid"] and row["channel"] in named:
                continue
            key = (None if row["own"] else row["ssid"] or HIDDEN, row["channel"])
            levels[key] = max(levels.get(key, 0), row["signal"] or 0)
        return levels

    def note_wifi_scan(self, now: float) -> None:
        """Count the latest scan; at the end of an hour, note what has
        changed for hours (rule SIG-33)."""
        if now - self._wifi_tally_at < TALLY_SECONDS - 5:
            return
        self._wifi_tally_at = now
        if self._wifi_tally is None:
            self._wifi_tally = WifiTally()
            entry = self._network_known(WIFI_KEY)
            if entry.get("hours") != LEARN_HOURS:
                # A restart in the first hours begins them again.
                entry["hours"] = 0
            # A restart comes between the change and the hours it must
            # hold: when it was first heard is kept.
            self._wifi_tally.resume(entry.get("pending"))
        tally = self._wifi_tally
        hour = int(now // HOUR_SECONDS)
        if tally.hour is not None and hour != tally.hour:
            self._close_wifi_hour(tally, tally.hour * HOUR_SECONDS)
        tally.hour = hour
        tally.add(now, self._wifi_levels())
        self._keep_wifi_pending(tally, now)

    def _keep_wifi_pending(self, tally: WifiTally, now: float) -> None:
        """Keep what a restart would lose. It is saved at once when another
        channel is heard or left, and otherwise with whatever is saved
        next."""
        entry = self._network_known(WIFI_KEY)
        others = entry.get("neighbors")
        known: dict[str | None, list[int]] = {None: _channels(entry.get("own"))}
        known.update({name: _channels(value) for name, value in others.items()} if isinstance(others, dict) else {})
        rows = tally.pending(known, now)
        held = entry.get("pending")
        before = [row[1] for row in held if isinstance(row, list) and len(row) == 4 and row[0] is None] if isinstance(held, list) else []
        entry.pop("pending", None)
        if rows:
            entry["pending"] = rows
        if before != [row[1] for row in rows if row[0] is None]:
            self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _close_wifi_hour(self, tally: WifiTally, started: float) -> None:
        entry = self._network_known(WIFI_KEY)
        own_names = self._own_names()  # type: ignore[attr-defined]
        others = entry.get("neighbors")
        others = {
            name: channels for name, value in others.items()
            # A network the house has since taken for its own.
            if isinstance(name, str) and name not in own_names and (channels := _channels(value))
        } if isinstance(others, dict) else {}
        known: dict[str | None, list[int]] = {None: _channels(entry.get("own")), **others}
        hours = entry.get("hours")
        hours = hours if isinstance(hours, int) and not isinstance(hours, bool) and hours >= 0 else 0
        learning = hours < LEARN_HOURS
        changed = False
        for group, was, now, when in tally.close(known, started):
            known[group] = now
            changed = True
            if learning:
                continue
            self.note_network_change(  # type: ignore[attr-defined]
                WIFI_KEY, NC_WIFI_OWN if group is None else NC_WIFI_NEIGHBOR,
                ", ".join(map(str, was)) or None, ", ".join(map(str, now)) or None,
                when=when, **({} if group is None else {"ssid": group}),
            )
        if learning:
            entry["hours"] = hours + 1
        if changed or learning:
            entry["own"] = known.pop(None)
            entry["neighbors"] = dict(list({name: value for name, value in known.items() if value}.items())[-NEIGHBORS_MOST:])
            self._mark_cold_dirty()  # type: ignore[attr-defined]

    # ------------------------------------------------- what a mesh leans on

    def _zigbee_routers(self) -> dict[str, dict[str, str]]:
        """Each Zigbee network's routers, by address, where its list can be
        read now: Zigbee2MQTT's own, and ZHA's. A network read and found to
        have none is there with none, so that its first router is told; one
        not read yet is not there."""
        from .stack_z2m import is_instance

        found: dict[str, dict[str, str]] = {}
        for key, reader in (getattr(self, "_bridge_readers", {}) or {}).items():
            routers = getattr(reader, "routers", None)
            if is_instance(key) and isinstance(routers, dict):
                found[key] = dict(routers)
        app = _read(_read(_read(self.hass.data.get("zha"), "gateway_proxy"), "gateway"), "application_controller")  # type: ignore[attr-defined]
        devices = _read(app, "devices")
        if hasattr(devices, "values") and len(devices):
            names = {address: name for address, (_id, name) in self._netstudy_devices(STACK_ZHA).items()}  # type: ignore[attr-defined]
            routers = {}
            for device in list(devices.values()):
                address = str(_read(device, "ieee"))
                if zha_is_router(device) and _read(device, "nwk") != 0:
                    routers[address] = names.get(address) or address
            found[STACK_ZHA] = routers
        return found

    def _note_routers(self, now: float) -> None:
        waits = self._router_waits = self._router_waits if self._router_waits is not None else {}
        for key, routers in self._zigbee_routers().items():
            entry = self._network_known(key)
            known = entry.get("routers")
            # An older record can hold an empty list for ZHA, kept while no
            # router of ZHA's was recognized. It was never read: the routers
            # found now did not join now.
            unread = key == STACK_ZHA and not known and not entry.get("routers_read")
            if not isinstance(known, dict) or unread:
                entry["routers"] = routers
                entry["routers_read"] = True
                self._mark_cold_dirty()  # type: ignore[attr-defined]
                continue
            moved = known.keys() ^ routers.keys()
            for held in [held for held in waits if held[0] == key and held[1] not in moved]:
                del waits[held]
            for address in moved:
                since = waits.setdefault((key, address), now)
                if now - since < ROUTER_HOLD_SECONDS:
                    continue
                del waits[(key, address)]
                name = known.pop(address, None) or address
                kind = NC_ROUTER_REMOVED
                if address in routers:
                    name = known[address] = routers[address]
                    kind = NC_ROUTER_ADDED
                self.note_network_change(key, kind, None, None, when=since, name=str(name))  # type: ignore[attr-defined]
            renamed = {address: routers[address] for address in known.keys() & routers.keys() if known[address] != routers[address]}
            if renamed:
                known.update(renamed)
                self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _note_bridges(self) -> None:
        """Zigbee2MQTT's transmit power, and its restarts."""
        from .stack_z2m import is_instance

        told = self._restarts_told = self._restarts_told if self._restarts_told is not None else {}
        for key, reader in (getattr(self, "_bridge_readers", {}) or {}).items():
            if not is_instance(key):
                continue
            power = getattr(reader, "transmit_power", None)
            if power == "default" or (isinstance(power, int) and not isinstance(power, bool)):
                entry = self._network_known(key)
                before = entry.get("power")
                if before != power:
                    entry["power"] = power
                    self._mark_cold_dirty()  # type: ignore[attr-defined]
                    if isinstance(before, (int, str)) and not isinstance(before, bool):
                        self.note_network_change(key, NC_POWER, before, power)  # type: ignore[attr-defined]
            went, came = getattr(reader, "went_offline_at", None), getattr(reader, "came_online_at", None)
            if isinstance(went, float) and isinstance(came, float) and came >= went and told.get(key) != came:
                told[key] = came
                lost = self.netstudy_lost_coordinator(key, went)  # type: ignore[attr-defined]
                self.note_network_change(key, NC_RESTARTED, None, NC_LOST_COORDINATOR if lost else None, when=came)  # type: ignore[attr-defined]

    def around_tick(self, now: float) -> None:
        """Every five minutes: what has changed around each mesh."""
        self._note_bridges()
        if self._air is not None and self._air_at is not None and now - self._air_at < HOUR_SECONDS + TALLY_SECONDS:  # type: ignore[attr-defined]
            self.note_wifi_scan(now)
        if now - self._around_at < TALLY_SECONDS - 5:
            return
        self._around_at = now
        self._note_routers(now)

    def around_tick_safe(self, now: float) -> None:
        try:
            self.around_tick(now)
        except Exception as err:  # noqa: BLE001 - shown only; never breaks the minute
            LOGGER.debug("device_sentinel: changes around the networks not read: %s", err)

    def network_known_diagnostics(self) -> dict[str, Any]:
        """What each network looks like, for the download: a neighbor under
        the key whose value is given a stand-in, and routers by number."""
        found: dict[str, Any] = {}
        known = self.data.get(DATA_NETWORK_KNOWN)  # type: ignore[attr-defined]
        for key, entry in known.items() if isinstance(known, dict) else ():
            if not isinstance(entry, dict):
                continue
            row = {part: entry[part] for part in ("own", "hours", "power") if part in entry}
            if isinstance(entry.get("neighbors"), dict):
                row["neighbors"] = [{"ssid": name, "channels": channels} for name, channels in entry["neighbors"].items()]
            if isinstance(entry.get("routers"), dict):
                row["routers"] = len(entry["routers"])
            found[key] = row
        return found
