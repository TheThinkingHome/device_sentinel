# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/study_matter.py, Version: 0.30.17 (2026-12-01)

"""Matter's own clock of when each device was last heard (rule STACK-06).

Home Assistant keeps no last-contact time for a Matter device, and a
sleepy device's report of a value that did not change never reaches an
entity. Every value a device sends does reach Home Assistant's Matter
client. Device Sentinel listens there for each device paired straight to
Home Assistant, and each message counts as the device being heard, as a
Last Seen entity's does: its
rhythm is learned from those times and it is judged by the same freeze
rule as every other device. On a tester's house, buttons and a smoke
detector were heard 3 to 20 times in 31 hours while their entities had
not changed in 7.5 days.

- A whole-node update comes from the server, also when it marks a device
  away, and is never contact.
- A message does not end an unavailable verdict: Home Assistant showing
  the device available again does.
- A device behind a Matter hub is heard through the hub's own node, not
  its own, and is left as it was (waiting on a tester's hub).

The clock behind each device's record is the record's own last report,
so a restart loses nothing. The listening, and the counts Extended
Diagnostics records beside it (how often heard, the longest silence),
start again at each restart.
"""

from __future__ import annotations

import time
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr

from .const import (
    DATA_DEVICES,
    DEV_FROZEN_CATEGORY,
    FREEZE_CATEGORY_UNAVAILABLE,
    LOGGER,
    STACK_MATTER,
)
from .matter_mesh import matter_client, node_of

# What a device sends itself: a changed value, or an event such as a press.
CONTACT = frozenset({"attribute_updated", "node_event"})
# A whole-node update comes from the server, also when it marks a device
# unavailable, so it is counted apart and is never contact.
NODE_UPDATED = "node_updated"
# The Power Source cluster and the attributes read from it, by the Matter
# specification's numbers: 19 the replacement words, 20 the common
# designation (1 is AAA), 21 ANSI, 22 IEC, 25 the number of cells; 31 is
# the list of endpoints a source powers, never a count.
POWER_CLUSTER = 47
FEATURE_MAP = 65532
POWER_WIRED, POWER_BATTERY, POWER_RECHARGEABLE, POWER_REPLACEABLE = 1, 2, 4, 8
BATTERY_WORDS = {19: "replacement", 20: "designation", 21: "ansi", 22: "iec", 25: "quantity"}


class MatterContactMixin:
    """The coordinator's contact clock for each Matter device."""

    def _contact_state(self) -> dict[str, Any]:
        if "_matter_contact" not in self.__dict__:
            self._matter_contact = {"client": None, "unsubs": {}, "nodes": {}, "devices": {}}
        return self._matter_contact

    @callback
    def _matter_contact_tick(self, now: float) -> None:
        """Listen to each Matter device not yet listened to. Safe every minute."""
        state = self._contact_state()
        client = matter_client(self.hass)  # type: ignore[attr-defined]
        if client is None or not callable(getattr(client, "subscribe_events", None)):
            self._matter_contact_clear()
            return
        if client is not state["client"]:
            # A new client after a Matter reload: the old listeners died with the old one.
            self._matter_contact_clear()
            state["client"] = client
        # Each node's device and entry, read again each minute, so a device
        # added or removed is heard from or forgotten. After the client
        # check, whose clearing would otherwise empty it.
        state["devices"] = self._matter_node_devices()
        try:
            nodes = list(client.get_nodes() or [])
        except Exception as err:  # noqa: BLE001 - another integration's client
            LOGGER.debug("device_sentinel: Matter nodes not read for the contact clock: %s", err)
            return
        for node in nodes:
            number = getattr(node, "node_id", None)
            if not isinstance(number, int) or number in state["unsubs"]:
                continue
            try:
                state["unsubs"][number] = client.subscribe_events(
                    self._contact_heard(number, now), node_filter=number
                )
            except Exception as err:  # noqa: BLE001
                LOGGER.debug("device_sentinel: Matter node %s not listened to: %s", number, err)

    def _contact_heard(self, number: int, since: float):
        """The listener for one device: cheap, never raises."""
        nodes = self._contact_state()["nodes"]
        nodes.setdefault(number, {"since": since, "last": None, "count": 0, "longest": 0.0, "updates": 0})

        def heard(event: Any, _data: Any) -> None:
            try:
                what = str(getattr(event, "value", event))
                row = nodes.get(number)
                if row is None:
                    return
                if what == NODE_UPDATED:
                    row["updates"] += 1
                    return
                if what not in CONTACT:
                    return
                now = _wall()
                start = row["last"] if row["last"] is not None else row["since"]
                row["longest"] = max(row["longest"], now - start)
                row["last"] = now
                row["count"] += 1
                self._matter_spoke(number)
            except Exception as err:  # noqa: BLE001 - a listener on another integration's client never raises
                LOGGER.debug("device_sentinel: a Matter message was not counted: %s", err)
                return

        return heard

    def _matter_node_devices(self) -> dict[int, tuple[str, str]]:
        """Each Matter node paired straight to Home Assistant: its device
        and its config entry, by node number. A device behind a Matter
        hub has no node of its own and is not here."""
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        found: dict[int, tuple[str, str]] = {}
        for entry in self.hass.config_entries.async_entries(STACK_MATTER):  # type: ignore[attr-defined]
            for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
                number = node_of(device.identifiers)
                if number is not None:
                    found[number] = (device.id, entry.entry_id)
        return found

    @callback
    def _matter_spoke(self, number: int) -> None:
        """A message from the device: it is heard, as a Last Seen entity
        moving says (rule STACK-06)."""
        found = self._contact_state()["devices"].get(number)
        if found is None:
            return
        device_id, _entry_id = found
        if device_id not in self._watched:  # type: ignore[attr-defined]
            return
        record = self.data.get(DATA_DEVICES, {}).get(device_id)  # type: ignore[attr-defined]
        if record is None:
            return
        # Home Assistant showing it available ends an unavailable verdict;
        # a message alone would end it and the next minute raise it again.
        if record.get(DEV_FROZEN_CATEGORY) == FREEZE_CATEGORY_UNAVAILABLE:
            return
        # Not counted toward Matter's update bursts: a Matter server that
        # reconnects hears from every device at once, which is not the
        # integration reloading, and two such mornings in a week would
        # read Matter as a cloud that polls (rules UP-17, STACK-06).
        self._record_activity(device_id, None)  # type: ignore[attr-defined]

    @callback
    def _matter_contact_clear(self) -> None:
        """Stop listening and forget the clock."""
        state = self._contact_state()
        for unsub in list(state["unsubs"].values()):
            try:
                unsub()
            except Exception as err:  # noqa: BLE001 - the client may already be gone
                LOGGER.debug("device_sentinel: a Matter listener was already gone: %s", err)
        state["unsubs"].clear()
        state["nodes"].clear()
        state["devices"] = {}
        state["client"] = None

    def matter_contact_view(self) -> dict[int, dict[str, Any]]:
        """Each listened-to device's clock, for the download."""
        now = _wall()
        out: dict[int, dict[str, Any]] = {}
        for number, row in self._contact_state()["nodes"].items():
            start = row["last"] if row["last"] is not None else row["since"]
            out[number] = {
                "heard": row["count"],
                # Whole-node updates from the server, not the device.
                "server_updates": row.get("updates", 0),
                "last_seconds_ago": round(now - row["last"]) if row["last"] is not None else None,
                "listening_seconds": round(now - row["since"]),
                # The silence still running counts once it is the longest.
                "longest_silence_seconds": round(max(row["longest"], now - start)),
            }
        return out


def _wall() -> float:
    return time.time()


def power_source(node: Any) -> dict[str, Any] | None:
    """What the device's Power Source cluster says, or None when it has none."""
    attributes = getattr(getattr(node, "node_data", None), "attributes", None)
    if not isinstance(attributes, dict):
        return None
    sources: list[dict[str, Any]] = []
    for path, value in attributes.items():
        parts = str(path).split("/")
        if len(parts) != 3 or parts[1] != str(POWER_CLUSTER) or parts[2] != str(FEATURE_MAP):
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            continue
        row: dict[str, Any] = {
            "endpoint": parts[0],
            "wired": bool(value & POWER_WIRED),
            "battery": bool(value & POWER_BATTERY),
            "rechargeable": bool(value & POWER_RECHARGEABLE),
            "replaceable": bool(value & POWER_REPLACEABLE),
        }
        for attribute, name in BATTERY_WORDS.items():
            found = attributes.get(f"{parts[0]}/{POWER_CLUSTER}/{attribute}")
            if isinstance(found, (str, int)) and not isinstance(found, bool) and found != "":
                row[name] = found if isinstance(found, int) else found[:60]
        sources.append(row)
    return {"sources": sources[:4]} if sources else None
