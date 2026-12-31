# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/device_recommendations.py, Version: 0.33.13 (2026-12-31)

"""Recommendations about single devices, for the Recommendations tab.

Each card lists the devices it covers by name, and the cards run in
this order (rule REC-04): a detected battery replacement to confirm, a
device with no power set, the switched-off sensor cards, one with no
area, devices sharing a name, a device slow to judge for freeze,
offered a freeze mute (rule REC-06), and two about types: a device
with no type, and a model whose devices have more than one. Watched
devices only, but for Switch On to Watch, which lists devices set aside
because nothing they have switched on reports (rules WATCH-04, REC-05). A device leaves its card when its condition is gone,
as the other recommendations do.

The switched-off cards are read from a device's own entities only
(rule REC-05). Each row, and each written recommendation, is
acknowledged on its own with a checkbox that can be unticked again.
An acknowledgement is kept in the answers file and forgotten when its
device leaves the card, or its line goes, so a problem that comes back
is active again. A sensor a person switched off themselves starts
acknowledged (rule REC-07). Each card and line says whether Simple
shows it (rule REC-09); the dashboard counts what is unticked in the
cards its mode shows (rule REC-08).

The tab lists every device, and each can be put right from the list.
The emailed brief, and its file, carries one line for each kind, with
its count of devices not acknowledged, pointing to the tab. The slow
card and the two type cards stay out of the brief, because a slow
device or a missing or mixed type is not a fault (rule REC-10).
"""

from __future__ import annotations

from typing import Any

from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from . import clock
from .const import (
    DATA_DEVICES,
    LOGGER,
    DEV_FROZEN_CATEGORY,
    FREEZE_CATEGORY_FROZEN,
    LIBRARY_COPIES,
    RECOMMENDATION_LIBRARY,
    SLOW_REPORTER_SECONDS,
    DEV_FIRST_OBSERVED,
    DEV_WATCHED_FROM,
    FREEZE_CATEGORY_NEVER_REPORTED,
)
from .device_fields import area_name_of
from .naming import devices_sharing_a_name
from .stack_z2m import is_instance
from .stacks import judged_by_clock

KIND_POWER = "power"
KIND_AREA = "area"
KIND_LAST_SEEN = "last_seen"
KIND_NAMES = "names"
KIND_TYPE = "type"
KIND_MIXED_TYPES = "mixed_types"
KIND_SLOW = "slow"
# A device that has never reported for two weeks or more (rule REC-15).
KIND_NEVER_REPORTED = "never_reported"
NEVER_REPORTED_CARD_DAYS = 14
KIND_BATTERY_OFF = "battery_off"
KIND_SIGNAL_OFF = "signal_off"
KIND_NODE_STATUS_OFF = "node_status_off"
# A battery device's own voltage sensor, all switched off, listed only
# for a device with a battery reading.
KIND_VOLTAGE_OFF = "voltage_off"
# A device set aside with nothing switched on that reports, and a sensor
# switched off that would let Device Sentinel watch it (rules WATCH-04,
# REC-05).
KIND_SWITCH_ON_TO_WATCH = "switch_on_to_watch"
# Models with devices behind on firmware, one row a model (rule REC-12).
KIND_FIRMWARE = "firmware"
FIRMWARE_TITLE = "Firmware and Software Updates"
# A Lightwave or Tado connection sensor switched off, a hub's or a
# device's: it has no word to give until it is on (rules STACK-16,
# STACK-17). Its key is the old Cloud Link card's, so a tick given to
# that card stays.
KIND_HUB_LINK_OFF = "hub_link_off"

# The switched-off cards and the kind of sensor each one turns on
# (rule REC-05).
SWITCHED_OFF_CARDS = {
    KIND_LAST_SEEN: "last_seen",
    KIND_BATTERY_OFF: "battery",
    KIND_SIGNAL_OFF: "signal",
    KIND_NODE_STATUS_OFF: "node_status",
    KIND_VOLTAGE_OFF: "voltage",
    KIND_HUB_LINK_OFF: "hub_link",
}
# The cards Simple shows: the ones that stop a missed or false alarm,
# with Confirm Battery Replacement. Signal Sensor Switched Off and
# Battery Voltage Switched Off join them too, because Simple's device
# page offers no turn-on button, so each sensor a Simple user may need
# on has its card here (rule REC-09).
# Two devices holding one network address at once (rule UP-19): in
# Simple too, because it makes a working device look dead.
KIND_SHARED_ADDRESS = "shared_address"
# A model that may report live, or may report cached values, after a
# restart (rule WATCH-12): in Simple too, because a wrong setting lists
# a working device or misses a dead one.
KIND_RESTART_LIVE = "restart_live"
KIND_RESTART_CACHED = "restart_cached"
# A device whose power was typed under Other and saved as a battery
# before Other asked battery or wired (rule DEV-08).
KIND_OTHER_POWER = "other_power"

# A battery device that Zigbee2MQTT takes for mains-powered and calls
# offline while it sleeps (rule REC-17), and how many short drop-outs in
# seven days say that it does harm.
KIND_CALLED_MAINS = "called_mains"
CALLED_MAINS_DROPS = 5
CALLED_MAINS_TITLE = "Battery Devices Zigbee2MQTT Treats as Mains-Powered"

# The whole tab in the order of what ignoring each costs, most first
# (rule REC-01): an alarm that cannot reach you or cannot fire; a
# working device that looks dead or a reading that is wrong; hardware
# to put right; fewer false alarms and clearer reports; better charts
# and forecasts; and the inventory last. A written line is named by
# the start of its key, a card by its kind, the networks' own cards by
# "network". Each item's place is its position here.
SEVERITY_ORDER: tuple[str, ...] = (
    "line:target:", "line:no_target", "line:muted:",
    f"card:{KIND_NODE_STATUS_OFF}", f"card:{KIND_LAST_SEEN}", f"card:{KIND_SWITCH_ON_TO_WATCH}",
    f"card:{KIND_BATTERY_OFF}", f"card:{KIND_HUB_LINK_OFF}",
    "line:z2m_availability", "line:internet_source", "line:z2m_log_level:",
    f"card:{KIND_RESTART_CACHED}", f"card:{KIND_RESTART_LIVE}",
    f"card:{KIND_SHARED_ADDRESS}", f"card:{KIND_OTHER_POWER}", f"card:{KIND_CALLED_MAINS}", "line:links",
    f"card:{KIND_FIRMWARE}", "network",
    f"card:{KIND_NEVER_REPORTED}", f"card:{KIND_SLOW}", "line:offer:", "line:router:", f"card:{KIND_NAMES}", f"card:{KIND_AREA}",
    f"card:{KIND_SIGNAL_OFF}", f"card:{KIND_VOLTAGE_OFF}",
    f"card:{KIND_POWER}", f"card:{KIND_TYPE}", f"card:{KIND_MIXED_TYPES}",
)
# An item not named above, which a later release may add, goes last
# rather than ahead of a named one.
SEVERITY_UNKNOWN = len(SEVERITY_ORDER)


def tick_key(row: dict[str, Any]) -> str:
    """What a row's tick is kept under: its device, or its own key where
    several rows can open the same device (rules REC-07, REC-12)."""
    return str(row.get("ack") or row["device_id"])


def card_rank(kind: str) -> int:
    """A card's place on the tab, most severe first (rule REC-01)."""
    name = f"card:{kind}"
    return SEVERITY_ORDER.index(name) if name in SEVERITY_ORDER else SEVERITY_UNKNOWN


def line_rank(key: str) -> int:
    """A written line's place on the tab, by the start of its key (rule REC-01)."""
    for place, name in enumerate(SEVERITY_ORDER):
        if not name.startswith("line:"):
            continue
        start = name[len("line:"):]
        if key == start or (start.endswith(":") and key.startswith(start)):
            return place
    return SEVERITY_UNKNOWN


NETWORK_RANK = SEVERITY_ORDER.index("network")


def _count(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _short_day(iso: str) -> str:
    """A day as the brief writes one: Oct 18."""
    from datetime import date

    return clock.day_text(date.fromisoformat(iso))


def _answers_words(devices: int, answers: int) -> str:
    """How many answers a card needs, as its title counts them, where
    devices of one model share one (rule REC-08)."""
    if answers >= devices:
        return "One answer sets each device of that model"
    return (
        f"{_count(answers, 'answer covers', 'answers cover')} them all, since devices of one model "
        "share an answer"
    )


def _parent_and_child(devices: Any, ids: list[str], kinds: dict[str, Any]) -> bool:
    """Whether a model's types split only as a unit and the parts under
    it: each device of one type has devices of the model under it, and
    each of the other has its parent in the model, as a Lightwave unit
    is a hub over its sockets. That split is true, not a conflict, so
    the model is not on Model With More Than One Type (rule REC-04)."""
    members = set(ids)
    parents, children = set(), set()
    for device_id in ids:
        entry = devices.async_get(device_id)
        parent = getattr(entry, "via_device_id", None) if entry is not None else None
        if parent in members:
            children.add(device_id)
            parents.add(parent)
    if not parents or parents & children or parents | children != members:
        return False
    return len({kinds[d] for d in parents}) == 1 and len({kinds[d] for d in children}) == 1


class DeviceRecommendationsMixin:
    """The coordinator's device recommendations."""

    def switched_off_voltage(self) -> dict[str, str]:
        """The devices Battery Voltage Switched Off lists, with who
        switched each off.

        Only a device with a battery reading, whose power is not set to
        mains, USB or PoE, and whose voltage nothing else reports, such
        as ZHA's battery_voltage on its battery sensor. One place, so
        the card and the diagnostics download count the same devices
        (rule REC-05).
        """
        return {
            d: who for d, who in self.switched_off_devices("voltage").items()  # type: ignore[attr-defined]
            if d in self._battery_entity  # type: ignore[attr-defined]
            and self.battery_voltage_now(d) is None  # type: ignore[attr-defined]
            # A device whose power is mains, USB or PoE: its voltage
            # sensor reads the supply, not a battery.
            and (self.power_of(d) or {}).get("kind", "battery") == "battery"  # type: ignore[attr-defined]
        }

    def battery_called_mains(self, watched: list[str]) -> dict[str, tuple[str, int]]:
        """The battery devices Zigbee2MQTT takes for mains-powered that keep
        dropping out, each with the power it says and how many short
        drop-outs it had in seven days (rule REC-17)."""
        keys: dict[str, tuple[str, str]] = getattr(self, "_stack_keys", {}) or {}
        found: dict[str, str] = {}
        for device_id in watched:
            stack, key = keys.get(device_id, (None, None))
            if stack is None or not is_instance(stack) or (self.power_of(device_id) or {}).get("kind") != "battery":  # type: ignore[attr-defined]
                continue
            asked = getattr(self._reader_for_device(device_id), "called_mains", None)  # type: ignore[attr-defined]
            words = asked(key) if callable(asked) else None
            if words:
                found[device_id] = words
        drops = self.short_drops_by_device(list(found)) if found else {}  # type: ignore[attr-defined]
        return {d: (words, drops[d]) for d, words in found.items() if drops.get(d, 0) >= CALLED_MAINS_DROPS}

    def device_recommendations(self) -> list[dict[str, Any]]:
        """Each kind that applies, with its devices in name order."""
        hass = self.hass  # type: ignore[attr-defined]
        devices = dr.async_get(hass)
        watched = [d for d in self._watched if devices.async_get(d) is not None]  # type: ignore[attr-defined]

        def area_of(device_id: str) -> str | None:
            # The area Home Assistant places it in, a child device's
            # parent's when it has none of its own (rule DEV-18).
            entry = devices.async_get(device_id)
            return area_name_of(hass, entry) if entry is not None else None

        def own_name(device_id: str) -> str:
            # What a rename box starts from: the device's own name, never
            # the parent's put before it (rule DEV-18).
            entry = devices.async_get(device_id)
            return str((entry.name_by_user or entry.name or "") if entry is not None else "")

        def rows(ids: list[str]) -> list[dict[str, Any]]:
            listed = [
                {"device_id": d, "name": self._device_name(d), "area": area_of(d), "own_name": own_name(d)}  # type: ignore[attr-defined]
                for d in ids
            ]
            return sorted(listed, key=lambda row: (str(row["name"]).casefold(), row["device_id"]))

        def with_models(listed: list[dict[str, Any]]) -> list[dict[str, Any]]:
            """Each row with the model its answer covers: the key one
            answer is stored under, and the maker and model to show. A
            device with no model, or one that stands for none, has no
            key and keeps its own row (rule DEV-06)."""
            for row in listed:
                row["model_key"] = self._power_key(row["device_id"])  # type: ignore[attr-defined]
                maker, model, _model_id, _hw = self._power_device_fields(row["device_id"])  # type: ignore[attr-defined]
                row["model"] = " ".join(part for part in (maker, model) if part) if row["model_key"] else ""
            return listed

        def answers_in(listed: list[dict[str, Any]]) -> int:
            return len({row["model_key"] or row["device_id"] for row in listed})

        cards: list[dict[str, Any]] = []
        # Each kind is built on its own (rule REC-14): one that cannot be
        # built is sent as a card that says so, and the rest still arrive.
        builders: list[tuple[str, str, Any]] = []

        # A rise Device Sentinel is not sure of is asked at the top of
        # Battery Trends, not here: it is a question, not a recommendation
        # (rule BAT-06).


        def build_other_power() -> None:
            # Words typed under Other and saved as a battery before Other
            # asked battery or wired, naming no battery Device Sentinel knows
            # (rules DEV-08, REC-04). In Simple too: until answered, a wired
            # device sits in the battery lists.
            typed = {d: self.power_other_unasked(d) for d in watched}  # type: ignore[attr-defined]
            other_ids = [d for d, words in typed.items() if words]
            if other_ids:
                listed = rows(other_ids)
                for row in listed:
                    row["detail"] = typed[row["device_id"]]
                    # Kept when answered battery, so the count stays as given.
                    row["quantity"] = (self._power_entry(row["device_id"])[0] or {}).get("quantity")  # type: ignore[attr-defined]
                cards.append({
                    "kind": KIND_OTHER_POWER,
                    "title": "Check Power Typed Under Other",
                    "body": (
                        f"{_count(len(other_ids), 'device has', 'devices have')} power typed under Other, "
                        "saved before Device Sentinel asked whether it is a battery or wired. Until it "
                        "is answered, each is treated as a battery device. Answer each one here."
                    ),
                    "devices": listed,
                    "brief_words": lambda n: (
                        f"{_count(n, 'device has', 'devices have')} power typed under Other that is treated "
                        "as a battery. Answer battery or wired on the Recommendations tab."
                    ),
                })
        builders.append((KIND_OTHER_POWER, "Check Power Typed Under Other", build_other_power))

        def build_called_mains() -> None:
            # Zigbee2MQTT asks a mains-powered device for an answer every few
            # minutes, and calls it offline when none comes. A battery device
            # it takes for mains-powered is asleep, so it drops out all day
            # though nothing is wrong with it (rule REC-17). One that never
            # drops out does no harm and is left off.
            said = self.battery_called_mains(watched)  # type: ignore[attr-defined]
            if said:
                listed = rows(list(said))
                for row in listed:
                    words, drops = said[row["device_id"]]
                    row["detail"] = f'{drops} short drop-outs in 7 days. Zigbee2MQTT says its power is "{words}".'
                cards.append({
                    "kind": KIND_CALLED_MAINS,
                    "title": CALLED_MAINS_TITLE,
                    "body": (
                        "Zigbee2MQTT checks a mains-powered device every few minutes and calls it offline when it "
                        "doesn't answer. A battery device sleeps most of the time, so it can't answer, and it seems "
                        "to drop out all day. Wake the device, open it in Zigbee2MQTT and press Reconfigure. If its "
                        "power doesn't change to Battery, open the device's Settings there and set its Availability "
                        "timeout to 1500 minutes."
                    ),
                    "devices": listed,
                    "brief_words": lambda n: (
                        "Zigbee2MQTT treats a battery device as mains-powered and "
                        "calls it offline while it sleeps. The Recommendations tab says how to fix it."
                        if n == 1 else
                        f"Zigbee2MQTT treats {n} battery devices as mains-powered and calls them offline while "
                        "they sleep. The Recommendations tab says how to fix it."
                    ),
                })
        builders.append((KIND_CALLED_MAINS, CALLED_MAINS_TITLE, build_called_mains))

        def build_power() -> None:
            power = [d for d in watched if self.power_of(d) is None]  # type: ignore[attr-defined]
            if power:
                listed = with_models(rows(power))
                cards.append({
                    "kind": KIND_POWER,
                    "title": "Power Not Set",
                    # One row per model: one answer sets each device of that
                    # model (rules DEV-06, REC-04).
                    "grouped": True,
                    "body": (
                        f"{_count(len(power), 'device has', 'devices have')} no battery or power "
                        f"source set. {_answers_words(len(power), answers_in(listed))}, and a low "
                        "battery warning names the battery to buy."
                    ),
                    "devices": listed,
                    # The title counts the answers still needed, one for
                    # each model, and the words the devices: where the two
                    # differ, the words say so (rule REC-08).
                    "brief_words": lambda n, answers: (
                        f"{_count(n, 'device has', 'devices have')} no battery or power "
                        "source set. "
                        + (f"{_count(answers, 'answer covers', 'answers cover')} them all, since devices "
                           "of one model share an answer. " if answers < n else "")
                        + "Set them from the Recommendations tab, and a low battery "
                        "warning names the battery to buy."
                    ),
                })
        builders.append((KIND_POWER, "Power Not Set", build_power))

        def build_switched_off() -> None:
            # The switched-off cards: a device is listed when none of its
            # own entities of the kind is on (rule REC-05).
            off = {
                kind: self.switched_off_devices(sensor)  # type: ignore[attr-defined]
                for kind, sensor in SWITCHED_OFF_CARDS.items()
                if kind != KIND_VOLTAGE_OFF
            }
            off[KIND_VOLTAGE_OFF] = self.switched_off_voltage()
            switched_off_words = (
                (KIND_LAST_SEEN, "Last Seen Sensor Switched Off", "a Last Seen sensor",
                 "With it on, Device Sentinel notices the device going quiet sooner."),
                (KIND_BATTERY_OFF, "Battery Sensor Switched Off", "a battery sensor",
                 "With it on, Device Sentinel warns you when the battery runs low."),
                (KIND_HUB_LINK_OFF, "Connection Sensor Switched Off", "a connection sensor",
                 "With it on, Device Sentinel tells you when the device loses its connection. "
                 "For a hub, that is one problem for the hub and the devices it controls."),
                (KIND_NODE_STATUS_OFF, "Z-Wave Status Switched Off", "a Z-Wave status sensor",
                 "It is the only place Home Assistant shows that Z-Wave can no longer reach "
                 "a device, so with it on, Device Sentinel reports the device unavailable."),
                (KIND_SIGNAL_OFF, "Signal Sensor Switched Off", "a signal sensor",
                 "With it on, Device Sentinel charts the device's signal and tells you when "
                 "a signal reading is stuck."),
                # The card's own words (rule REC-05).
                (KIND_VOLTAGE_OFF, "Battery Voltage Switched Off", "a battery voltage sensor",
                 lambda n: (
                    "This device has a battery voltage entity" if n == 1
                    else "These devices have battery voltage entities"
                 ) + " which can be used for more accurate battery reporting and forecasting."),
            )
            for kind, title, sensor_words, gain_words in switched_off_words:
                ids = [d for d in watched if d in off[kind]]
                if not ids:
                    continue
                # A sentence, or one that follows the count.
                gain = gain_words(len(ids)) if callable(gain_words) else gain_words
                listed = rows(ids)
                for row in listed:
                    row["by_user"] = off[kind][row["device_id"]] == "user"
                cards.append({
                    "kind": kind,
                    "title": title,
                    "body": (
                        f"{_count(len(ids), 'device has', 'devices have')} {sensor_words} "
                        f"that is switched off. {gain} Turn each one on here."
                    ),
                    "devices": listed,
                    "brief_words": (
                        lambda n, sensor_words=sensor_words, gain_words=gain_words: (
                            f"{_count(n, 'device has', 'devices have')} {sensor_words} that "
                            f"is switched off. {gain_words(n) if callable(gain_words) else gain_words} "
                            "Turn them on from the Recommendations tab."
                        )
                    ),
                })
        builders.append(("switched_off", "Sensors Switched Off", build_switched_off))

        def build_switch_on_to_watch() -> None:
            # Devices set aside with nothing switched on that reports, each
            # with the one sensor that would let Device Sentinel watch it
            # (rules WATCH-04, REC-05). Not watched devices: until the
            # sensor is on, the device cannot be watched at all.
            from homeassistant.helpers import entity_registry as er

            chosen = {
                d: ent for d, ent in self.watch_candidates().items()  # type: ignore[attr-defined]
                if devices.async_get(d) is not None
            }
            if not chosen:
                return
            listed = rows(list(chosen))
            for row in listed:
                ent = chosen[row["device_id"]]
                row["detail"] = self.watch_entity_words(ent)  # type: ignore[attr-defined]
                row["entity_id"] = ent.entity_id
                row["by_user"] = ent.disabled_by is er.RegistryEntryDisabler.USER
            n = len(listed)
            cards.append({
                "kind": KIND_SWITCH_ON_TO_WATCH,
                "title": "Switch On to Watch",
                "body": (
                    f"{_count(n, 'device has', 'devices have')} nothing switched on that reports, so "
                    f"Device Sentinel cannot tell you when {'it stops' if n == 1 else 'they stop'} working. "
                    f"{'It has' if n == 1 else 'Each has'} a sensor switched off that would let Device "
                    "Sentinel watch it. "
                    f"{'Turn it on here.' if n == 1 else 'Turn each one on here.'}"
                ),
                "devices": listed,
                "brief_words": lambda n: (
                    f"{_count(n, 'device has', 'devices have')} nothing switched on that reports, so "
                    "Device Sentinel cannot tell you when "
                    f"{'it stops' if n == 1 else 'they stop'} working. Turn on the sensor named for "
                    f"{'it' if n == 1 else 'each'} on the Recommendations tab."
                ),
            })
        builders.append((KIND_SWITCH_ON_TO_WATCH, "Switch On to Watch", build_switch_on_to_watch))

        def build_no_area() -> None:
            no_area = [d for d in watched if area_of(d) is None]
            if no_area:
                cards.append({
                    "kind": KIND_AREA,
                    "title": "No Area Assigned",
                    "body": (
                        f"{_count(len(no_area), 'device has', 'devices have')} no area. The "
                        "Daily Brief and the Problem List name each device with its room, "
                        "so these appear without one. Choose each one's area here."
                    ),
                    "devices": rows(no_area),
                    "brief_words": lambda n: (
                        f"{_count(n, 'device has', 'devices have')} no area, so the "
                        "Daily Brief and the Problem List show them without a room. Assign "
                        "them from the Recommendations tab."
                    ),
                })
        builders.append((KIND_AREA, "No Area Assigned", build_no_area))

        def build_shared_address() -> None:
            # Devices holding one network address at once, each row naming the
            # address it shares (rule UP-19).
            shared_ips = self.shared_addresses()  # type: ignore[attr-defined]
            if shared_ips:
                listed = []
                for ip, ids in sorted(shared_ips.items()):
                    for row in rows([d for d in ids if d in watched] or list(ids)):
                        row["detail"] = ip
                        listed.append(row)
                cards.append({
                    "kind": KIND_SHARED_ADDRESS,
                    "title": "Devices Sharing a Network Address",
                    "body": (
                        "These devices hold the same network address at the same time, so "
                        "either one can look like it has stopped working. Reserve an address "
                        "for each device in your router's DHCP settings, so the router gives "
                        "each one its own."
                    ),
                    "devices": listed,
                    "brief_words": lambda n: (
                        f"{_count(n, 'device shares', 'devices share')} a network address "
                        "with another device. Reserve an address for each one in your "
                        "router's DHCP settings."
                    ),
                })
        builders.append((KIND_SHARED_ADDRESS, "Devices Sharing a Network Address", build_shared_address))

        def build_shared_name() -> None:
            # Devices of one name are told apart by their areas, as Home
            # Assistant names them: only a device sharing its name and its
            # area with another, or one with no area, is listed (rule REC-04).
            shared = devices_sharing_a_name({
                d: (str(self._device_name(d) or ""), area_of(d))  # type: ignore[attr-defined]
                for d in watched
            })
            if shared:
                cards.append({
                    "kind": KIND_NAMES,
                    "title": "Devices Sharing A Name",
                    "body": (
                        f"{_count(len(shared), 'device has', 'devices have')} the same name as "
                        "another device in the same area, or no area to tell "
                        f"{'it' if len(shared) == 1 else 'them'} apart. In notifications and "
                        "the Daily Brief they cannot be told apart. Give each its own name "
                        "here, or set the area where it reads Not Set."
                    ),
                    "devices": rows(shared),
                    "brief_words": lambda n: (
                        f"{_count(n, 'device has', 'devices have')} the same name as another "
                        "device in the same area, or no area, so they cannot be told apart in "
                        "this brief or in notifications. Rename them, or set their areas, from "
                        "the Recommendations tab."
                    ),
                })
        builders.append((KIND_NAMES, "Devices Sharing A Name", build_shared_name))

        def build_never_reported() -> None:
            # A device listed as never reported for two weeks or more: it may
            # be paired but dead, or something that will never speak, such
            # as a remote nobody uses. It stays on the Problem List; the card
            # asks a person to check it or exclude it (rule REC-15).
            records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
            since_days = dt_util.utcnow().timestamp() - NEVER_REPORTED_CARD_DAYS * 86400
            silent = []
            for device_id in watched:
                record = records.get(device_id) or {}
                if record.get(DEV_FROZEN_CATEGORY) != FREEZE_CATEGORY_NEVER_REPORTED:
                    continue
                # Watched again later counts from then (rule WATCH-08).
                first = record.get(DEV_WATCHED_FROM) or record.get(DEV_FIRST_OBSERVED)
                first_ts: float | None = None
                if isinstance(first, (int, float)) and not isinstance(first, bool):
                    first_ts = float(first)
                elif isinstance(first, str):
                    parsed = dt_util.parse_datetime(first)
                    first_ts = parsed.timestamp() if parsed is not None else None
                if first_ts is not None and first_ts <= since_days:
                    silent.append(device_id)
            if silent:
                cards.append({
                    "kind": KIND_NEVER_REPORTED,
                    "title": "Devices That Have Never Reported",
                    "body": (
                        f"These devices have not sent a single report in {NEVER_REPORTED_CARD_DAYS} days or more. "
                        "Check each one: it may need a new battery or pairing again. A device that "
                        "will never report, such as a remote nobody uses, can be excluded here. It "
                        "stays on the Problem List until it reports or is excluded."
                    ),
                    "devices": rows(silent),
                })
        builders.append((KIND_NEVER_REPORTED, "Devices That Have Never Reported", build_never_reported))

        def build_slow() -> None:
            # A device slow to judge for freeze: its wait in use is over
            # SLOW_REPORTER_SECONDS, it reports on a person's habits rather
            # than a rhythm, and a freeze verdict for it comes late and is
            # often noise. The card offers a freeze mute and changes nothing
            # itself. A device already muted for freeze or for everything,
            # and one the freeze rules never judge frozen, such as an awake
            # ESPHome device, an available Matter button, light, plug or
            # switch, or a device its link sensor reads connected for, are
            # left off (rule REC-06). Not in the emailed brief, because a
            # slow device is not a fault (rule REC-10).
            slow = [d for d in watched if self._slow_reporter(d)]  # type: ignore[attr-defined]
            if slow:
                cards.append({
                    "kind": KIND_SLOW,
                    "title": "Slow Reporting Devices",
                    "body": (
                        "These devices go quiet for long periods. They are often devices that "
                        "sleep until a person triggers or interacts with them. Because these "
                        "devices do not report on a rhythm, Device Sentinel has trouble "
                        "accurately reporting a frozen verdict. Often a freeze verdict for "
                        "this device is noise and the best practice is to mute it. Device "
                        "Sentinel will still report when it becomes unavailable or its "
                        "battery runs low."
                    ),
                    "devices": rows(slow),
                })
        builders.append((KIND_SLOW, "Slow Reporting Devices", build_slow))

        def build_restart() -> None:
            # A model whose devices were marked back by a person, or were
            # reported back at a restart and then listed frozen unchanged,
            # often enough to offer its setting (rule WATCH-12). One row a
            # model, set from the row.
            found = self.restart_recommendations()  # type: ignore[attr-defined]
            for kind, mode, title in (
                (KIND_RESTART_LIVE, "live", "Models That May Report Live"),
                (KIND_RESTART_CACHED, "cached", "Models That May Report Cached Values"),
            ):
                listed = [
                    {
                        "device_id": row["device_id"], "name": row["model"], "area": None,
                        "text": row["text"], "button": row["button"], "under": row["under"],
                        "mode": mode,
                    }
                    for row in found if row["card"] == mode
                ]
                if listed:
                    listed.sort(key=lambda row: (str(row["name"]).casefold(), row["device_id"]))
                    cards.append({"kind": kind, "title": title, "body": "", "devices": listed})
        builders.append(("restart", "Models That May Report Live or Cached Values", build_restart))

        def build_firmware() -> None:
            # Models with devices behind on firmware, one row a model, and
            # each update waiting on a device that has several, opened to
            # the devices that are behind (rule REC-12). In the brief,
            # because a device behind is something to put right.
            firmware = self.firmware_rows()  # type: ignore[attr-defined]
            if firmware:
                cards.append({
                    "kind": KIND_FIRMWARE,
                    "title": FIRMWARE_TITLE,
                    "body": "",
                    "devices": [
                        {**row, "area": None} for row in firmware
                    ],
                    "brief_words": lambda n: (
                        f"{_count(n, 'update is', 'updates are')} waiting for your devices. "
                        "See them on the Recommendations tab."
                    ),
                })
        builders.append((KIND_FIRMWARE, FIRMWARE_TITLE, build_firmware))

        def build_types() -> None:
            # Last: a missing or mixed type. The type decides a Matter
            # device's freeze rule (rule STACK-06); for any other it changes
            # no judgment.
            kinds = {d: self.type_words(d) for d in watched}  # type: ignore[attr-defined]
            untyped = [d for d in watched if not kinds[d]]
            if untyped:
                listed = with_models(rows(untyped))
                cards.append({
                    "kind": KIND_TYPE,
                    "title": "Type Not Set",
                    "grouped": True,
                    "body": (
                        f"{_count(len(untyped), 'device has', 'devices have')} no "
                        f"type. {_answers_words(len(untyped), answers_in(listed))}, and each "
                        "device joins the others of its kind on the Devices and Battery Trends tabs."
                    ),
                    "devices": listed,
                })
            # Models whose devices disagree: a device given its own type
            # apart from the rest of its model, by an owner or by its
            # entities. Devices with no type are the card above's.
            by_model: dict[str, list[str]] = {}
            for device_id in watched:
                key = self._power_key(device_id)  # type: ignore[attr-defined]
                if key is not None and kinds[device_id]:
                    by_model.setdefault(key, []).append(device_id)
            mixed = [
                ids for ids in by_model.values()
                if len({kinds[d] for d in ids}) > 1 and not _parent_and_child(devices, ids, kinds)
            ]
            if mixed:
                listed_mixed = []
                for ids in mixed:
                    for row in with_models(rows(ids)):
                        row["type"] = kinds[row["device_id"]]
                        listed_mixed.append(row)
                cards.append({
                    "kind": KIND_MIXED_TYPES,
                    "title": "Model With More Than One Type",
                    "grouped": True,
                    "body": (
                        f"{_count(len(mixed), 'model has', 'models have')} devices of more than one "
                        "type. Pick the type for the model here, and one answer sets each device "
                        "of that model."
                    ),
                    "devices": listed_mixed,
                })
        builders.append((KIND_TYPE, "Type Not Set", build_types))

        for kind, title, build in builders:
            mark = len(cards)
            try:
                build()
            except Exception as err:  # noqa: BLE001 - one card never stops the tab
                del cards[mark:]
                LOGGER.warning("Device Sentinel could not build the %s card: %s", title, err)
                cards.append({"kind": kind, "title": title, "body": "", "devices": [], "failed": True})
        return self._acknowledged_cards(cards)

    # ------------------------------------------------- acknowledgement

    def _acks(self) -> dict[str, Any]:
        """The acknowledgements, read from the answers file (rule REC-07)."""
        found = getattr(self, "_recommendation_acks", None)
        if not isinstance(found, dict):
            found = {"devices": {}, "lines": {}, "cards": {}}
            self._recommendation_acks = found
        return found

    def _acknowledged_cards(self, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Mark each row acknowledged or not, and word each card's brief
        line for the rows still active (rule REC-07).

        A row's tick is the person's own. A switched-off sensor the
        person switched off themselves starts ticked: it is shown, so
        the person sees Device Sentinel would like it on, and left out
        of the count and the Brief. This only reads: ticks are
        forgotten at the midnight run alone
        (`prune_recommendation_acks`), so the report writer, off Home
        Assistant's own thread, never changes them.
        """
        kept: dict[str, dict[str, bool]] = self._acks().get("devices") or {}
        whole: dict[str, bool] = self._acks().get("cards") or {}
        for card in cards:
            kind = card["kind"]
            own = kept.get(kind) or {}
            active = 0
            for row in card["devices"]:
                default = bool(row.get("by_user"))
                row["acknowledged"] = bool(own.get(tick_key(row), default))
                if not row["acknowledged"]:
                    active += 1
            # The whole card ticked silences every row in it, rows added
            # later included, until it is unticked or opened (rule
            # REC-07). The rows keep their own ticks underneath.
            card["card_acknowledged"] = bool(whole.get(kind, False))
            if card["card_acknowledged"]:
                active = 0
            # What the title counts: the answers still needed. One answer
            # covers a model on a grouped card, so a model counts once
            # however many of its devices wait (rule REC-08).
            if card.get("grouped") and active:
                card["active"] = len({
                    row.get("model_key") or row["device_id"]
                    for row in card["devices"] if not row["acknowledged"]
                })
            else:
                card["active"] = active
            # Every card is in Simple as in Advanced (rule REC-09): the
            # steps pace a new house, and a person ticks
            # Acknowledged on any they will not act on.
            card["simple"] = True
            card["rank"] = card_rank(kind)
            words = card.pop("brief_words", None)
            if callable(words):
                # The brief's words count the devices still waiting.
                counts = (active, card["active"]) if card.get("grouped") else (active,)
                card["brief"] = words(*counts) if active else None
        # Most severe first; the order within a place is the order built
        # (rule REC-01).
        cards.sort(key=lambda card: card["rank"])
        return cards

    def recommendation_lines(self) -> list[dict[str, Any]]:
        """The written recommendations, each marked acknowledged or not
        (rule REC-07). Reads only, as `_acknowledged_cards` does."""
        entries = self._recommendation_entries()  # type: ignore[attr-defined]
        kept: dict[str, bool] = self._acks().get("lines") or {}
        for entry in entries:
            entry["acknowledged"] = bool(kept.get(entry["key"], self._library_tick(entry["key"], kept)) or False)
        return entries

    def _library_tick(self, key: str, kept: dict[str, bool]) -> bool | None:
        """A card's tick carried over from the library line that named
        its integration before each had a card (rule REC-03), or None
        when no such line was answered."""
        if not key.startswith("offer:"):
            return None
        domain = key.split(":", 1)[1]
        for name, members in RECOMMENDATION_LIBRARY.items():
            line = f"library_{name}"
            if line in kept and (
                domain in members
                or (name == LIBRARY_COPIES and self._is_helper(domain))  # type: ignore[attr-defined]
            ):
                return bool(kept[line])
        return None

    def prune_recommendation_acks(self) -> None:
        """Forget each tick whose device has left its card or whose
        line is gone, at the midnight run only (rule REC-07).

        One place, on Home Assistant's own thread, at a time every
        reader has long since been heard: a start is not a midnight, so
        a line missing for a moment while a reader starts never loses
        its tick. The new dictionaries are put in place whole.
        """
        acks = self._acks()
        cards = {card["kind"]: {tick_key(row) for row in card["devices"]}
                 for card in self.device_recommendations()}
        old_devices: dict[str, dict[str, bool]] = acks.get("devices") or {}
        devices = {
            kind: {d: on for d, on in ticks.items() if d in cards.get(kind, set())}
            for kind, ticks in old_devices.items()
        }
        devices = {kind: ticks for kind, ticks in devices.items() if ticks}
        # A whole card's tick, kept while the card is shown.
        old_cards: dict[str, bool] = acks.get("cards") or {}
        whole = {kind: on for kind, on in old_cards.items() if kind in cards}
        present = {entry["key"] for entry in self._recommendation_entries()}  # type: ignore[attr-defined]
        # A network card's tick, kept while the card is shown (rule REC-07).
        present |= self.network_ack_present()  # type: ignore[attr-defined]
        old_lines: dict[str, bool] = acks.get("lines") or {}
        lines = {key: on for key, on in old_lines.items() if key in present}
        # A library line's tick moves onto each card it answers, then
        # the line's own key goes (rule REC-03).
        for key in present - set(lines):
            carried = self._library_tick(key, old_lines)
            if carried is not None:
                lines[key] = carried
        if devices != old_devices or lines != old_lines or whole != old_cards:
            acks["devices"] = devices
            acks["lines"] = lines
            acks["cards"] = whole
            self._answers_save()  # type: ignore[attr-defined]

    def set_recommendation_ack(
        self, on: bool, *, kind: str | None = None, device_id: str | None = None,
        line: str | None = None, card: str | None = None,
    ) -> None:
        """Tick or untick one device on one card, a whole card, or one
        written line.

        Kept as the person left it, true or false, so a sensor they
        switched off can be unticked to count again. Ticking or unticking
        one device takes the whole card's tick off, since the person is
        working on that card again (rule REC-07).
        """
        acks = self._acks()
        if card is not None:
            shown = {c["kind"] for c in self.device_recommendations()}
            if card not in shown:
                raise ValueError("That recommendation is no longer shown")
            acks.setdefault("cards", {})[card] = bool(on)
        elif line is not None:
            present = {entry["key"] for entry in self._recommendation_entries()}  # type: ignore[attr-defined]
            # A network card's tick, every recommendation having one
            # (rule REC-07).
            present |= self.network_ack_present()  # type: ignore[attr-defined]
            if line not in present:
                raise ValueError("That recommendation is no longer shown")
            acks.setdefault("lines", {})[line] = bool(on)
        else:
            cards = {c["kind"]: c for c in self.device_recommendations()}
            shown = cards.get(kind or "")
            if shown is None or device_id not in {tick_key(row) for row in shown["devices"]}:
                raise ValueError("That device is no longer on that card")
            acks.setdefault("devices", {}).setdefault(str(kind), {})[str(device_id)] = bool(on)
            acks.setdefault("cards", {}).pop(str(kind), None)
        self._answers_save()  # type: ignore[attr-defined]
        self._mark_changed()  # type: ignore[attr-defined]

    def _acks_read(self, payload: Any) -> int:
        """Take the acknowledgements from the answers file; anything not
        in their shape is dropped and counted (rule STOR-09)."""
        dropped = 0
        devices: dict[str, dict[str, bool]] = {}
        lines: dict[str, bool] = {}
        if not isinstance(payload, dict):
            dropped += payload is not None
            payload = {}
        raw_devices = payload.get("devices", {})
        if isinstance(raw_devices, dict):
            for kind, ticks in raw_devices.items():
                if not isinstance(ticks, dict):
                    dropped += 1
                    continue
                for device_id, value in ticks.items():
                    if isinstance(value, bool):
                        devices.setdefault(str(kind), {})[str(device_id)] = value
                    else:
                        dropped += 1
        else:
            dropped += 1
        raw_lines = payload.get("lines", {})
        if isinstance(raw_lines, dict):
            for key, value in raw_lines.items():
                if isinstance(value, bool):
                    lines[str(key)] = value
                else:
                    dropped += 1
        else:
            dropped += 1
        # Whole cards; a file written before they existed has none.
        cards: dict[str, bool] = {}
        raw_cards = payload.get("cards", {})
        if isinstance(raw_cards, dict):
            for key, value in raw_cards.items():
                if isinstance(value, bool):
                    cards[str(key)] = value
                else:
                    dropped += 1
        else:
            dropped += 1
        self._recommendation_acks = {"devices": devices, "lines": lines, "cards": cards}
        return dropped

    def _acks_payload(self) -> dict[str, Any]:
        acks = self._acks()
        return {
            "devices": {kind: dict(ticks) for kind, ticks in acks.get("devices", {}).items() if ticks},
            "lines": dict(acks.get("lines", {})),
            "cards": {kind: on for kind, on in (acks.get("cards") or {}).items()},
        }

    def _slow_reporter(self, device_id: str) -> bool:
        """Whether a watched device's wait in use is over the slow line (rule REC-06).

        A device muted for everything is never judged frozen either, so
        it is left off as a freeze-muted one is.
        """
        if device_id in self._muted_devices:  # type: ignore[attr-defined]
            return False
        if self._freeze_muted(device_id):  # type: ignore[attr-defined]
            return False
        # A Tado device is never judged frozen by its clock, so a freeze
        # mute changes nothing for it (rule STACK-20).
        if not judged_by_clock(self._watched.get(device_id)):  # type: ignore[attr-defined]
            return False
        record = self.data.get(DATA_DEVICES, {}).get(device_id)  # type: ignore[attr-defined]
        if not isinstance(record, dict):
            return False
        # Left off only where judgment leaves it (rule STACK-07): an
        # awake ESPHome device, connected or dropped (a drop is judged
        # unavailable, never frozen), with no frozen verdict standing.
        # Otherwise the freeze rule can still judge it, so the card
        # still offers the mute.
        if (
            (
                self._awake_esphome(device_id)  # type: ignore[attr-defined]
                or self._dropped_esphome(device_id)  # type: ignore[attr-defined]
                # a Matter device of a type that reports only on use, available (rule STACK-06).
                or self._matter_available_now(device_id)  # type: ignore[attr-defined]
                # a device its link sensor reads connected for, as a
                # Lightwave dimmer's Connected sensor does (rule STACK-16).
                or self._link_up(device_id)  # type: ignore[attr-defined]
            )
            and record.get(DEV_FROZEN_CATEGORY) != FREEZE_CATEGORY_FROZEN
        ):
            return False
        # Judged by its hub: never judged frozen, so a freeze mute
        # offers nothing (rule STACK-09).
        if self.judged_by_hub(device_id):  # type: ignore[attr-defined]
            return False
        window = self._freeze_window(record)  # type: ignore[attr-defined]
        return window is not None and window > SLOW_REPORTER_SECONDS
