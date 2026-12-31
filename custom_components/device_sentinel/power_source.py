# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/power_source.py, Version: 0.33.12 (2026-12-30)

"""What powers each device (rule DEV-06).

Two sources, in this order: what the owner entered on the device page,
for the device or for its model, then the Battery Notes device library shipped inside Device Sentinel
(Andrew Jackson's library.json, MIT, see data/BATTERY_LIBRARY_LICENSE.md).
Nothing here reads an installed Battery Notes.

The library is a read-only file in the integration's own folder, read
once at start and replaced only when a release replaces it. Owner
entries live in the answers file with the device types
(answers_store.py), written only when a pencil is used, so the main
storage file never carries them.

The matcher is a port of Battery Notes' own get_device_battery_details,
so a device gets the answer Battery Notes would give it: manufacturer
compared without regard to case; model exact unless the entry names a
match method; model ID and hardware version handled as Battery Notes
handles them; several answers that disagree give none; an entry marked
MANUAL gives none, as Battery Notes skips it.

One answer is Device Sentinel's own: a device that gives
no hardware version, of a model the list names only with one, gets the
battery each of those entries names, where they agree. It is asked for
last, after what the device and its coordinator say.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import (
    CELL_VOLTS_PER_DEGREE,
    COIN_VOLTS_PER_DEGREE,
    BATTERY_GROUP_ALKALINE,
    BATTERY_GROUP_LITHIUM,
    BATTERY_GROUP_RECHARGEABLE,
    DATA_DEVICES,
    DEV_BATTERY_VALUE,
    LOGGER,
    STACK_MATTER,
    STACK_Z2M,
    STACK_ZHA,
)
from .device_fields import device_field, identifier_values
from .matter_mesh import matter_client, node_of
from .matter_power import reported_battery
from .stack_zha import mains_by_ieee

LIBRARY_PATH = Path(__file__).parent / "data" / "battery_library.json"

# The ten battery types the library names most often, most used first
# (about 95% of the library's devices), then the four wired choices,
# then Other (rule DEV-08).
BATTERY_CHOICES: tuple[str, ...] = (
    "AA", "AAA", "CR2032", "CR2450", "Rechargeable",
    "CR123A", "CR2", "CR2477", "CR1632", "CR2430",
)
POWER_MAINS = "Mains Powered"
POWER_USB = "USB Powered"
# Plugged straight into the Home Assistant machine, so it goes down with
# it, such as a Z-Wave stick.
POWER_USB_SERVER = "USB Direct to Server"
POWER_POE = "PoE Powered"  # Power over Ethernet
POWER_OTHER = "Other"
POWER_WIRED: tuple[str, ...] = (POWER_MAINS, POWER_USB, POWER_USB_SERVER, POWER_POE)
POWER_CHOICES: tuple[str, ...] = (*BATTERY_CHOICES, *POWER_WIRED, POWER_OTHER)
QUANTITY_MIN = 1
QUANTITY_MAX = 8
OTHER_MAX_LENGTH = 40

SOURCE_OWNER = "owner"
SOURCE_LIBRARY = "library"
# Mains, as the device's own Zigbee coordinator reports it (rule DEV-06).
SOURCE_STACK = "stack"
# The battery a Matter device reports in its Power Source (rule DEV-06).
SOURCE_REPORTED = "reported"
# How long the coordinators' word on mains is kept before it is read
# again: every list asks for every device's power.
STACK_POWER_SECONDS = 60.0
KIND_BATTERY = "battery"
KIND_MAINS = "mains"
KIND_USB = "usb"
KIND_POE = "poe"
WIRED_KINDS = {POWER_MAINS: KIND_MAINS, POWER_USB: KIND_USB, POWER_USB_SERVER: KIND_USB, POWER_POE: KIND_POE}



def wired_choice(text: Any) -> str | None:
    """The wired choice that typed words mean, whatever their capitals,
    or None (rules DEV-08, DEV-09): "usb direct to server" typed under
    Other is USB Direct to Server, never a battery."""
    if not isinstance(text, str):
        return None
    folded = " ".join(text.split()).casefold()
    for choice in WIRED_KINDS:
        if choice.casefold() == folded:
            return choice
    return None


REPORT_FORM = "https://github.com/andrew-codechimp/HA-Battery-Notes/issues/new"
REPORT_TEMPLATE = "new_device_request.yaml"
LIBRARY_HOME = "https://github.com/andrew-codechimp/HA-Battery-Notes"
NOT_KNOWN = "Not known"


def lithium_cell(battery_type: Any) -> bool:
    """Whether a battery type is a lithium primary cell, a coin cell
    (CR2032, CR1632, CR2450 and their kin) or a CR123A or CR2.

    Every CR type is lithium manganese dioxide: its voltage holds near
    3 V for most of its life and falls quickly at the end, and the
    percentage most coordinators work out from it holds near full the
    whole time, often exactly 100% for months. A steady reading from
    one says nothing about how long it has left (rule BAT-16)."""
    return isinstance(battery_type, str) and battery_type.strip().upper().startswith("CR")


# AA and AAA cells, by the names the library and people give them, with
# their chemistry after the size or not: "AAA", "LR03", "AA Lithium".
_PENCIL_SIZES = frozenset({"AA", "AAA", "LR6", "LR03"})


def pencil_cell(battery_type: Any) -> bool:
    """Whether a battery type is an AA or AAA cell, alkaline or lithium,
    whose voltage is corrected for the cold on the device page (rule
    BAT-03)."""
    if not isinstance(battery_type, str):
        return False
    words = battery_type.upper().split()
    return bool(words) and words[0] in _PENCIL_SIZES and all(w in ("LITHIUM", "ALKALINE") for w in words[1:])


# Alkaline cells, by the names the library and people give them.
ALKALINE_TYPES = frozenset({"AA", "AAA", "AAAA", "C", "D", "LR6", "LR03", "LR14", "LR20"})
RECHARGEABLE_TYPES = frozenset({"18650", "LIFEPO4", "NIMH"})


def battery_group(battery_type: Any) -> str:
    """Which low line a battery type is judged by (rule BAT-03).

    Alkaline: AA, AAA and their kin. Rechargeable: anything named
    rechargeable, an LIR cell, an 18650, LiFePO4 or NiMH. Lithium and
    other: coin cells, lithium AA and AAA, everything else, and a
    battery whose type is not known.
    """
    if not isinstance(battery_type, str):
        return BATTERY_GROUP_LITHIUM
    folded = " ".join(battery_type.upper().split())
    if "RECHARGEABLE" in folded or folded.startswith("LIR") or folded in RECHARGEABLE_TYPES:
        return BATTERY_GROUP_RECHARGEABLE
    if "LITHIUM" in folded:
        return BATTERY_GROUP_LITHIUM
    if folded in ALKALINE_TYPES:
        return BATTERY_GROUP_ALKALINE
    return BATTERY_GROUP_LITHIUM


# Battery words a person may type under Other, any one of which makes
# the text a battery Device Sentinel knows (rule DEV-08): a cell's code
# such as CR2032, LR44, LIR2450 or 18650, or a size or chemistry word.
KNOWN_BATTERY_WORDS = frozenset({
    "AA", "AAA", "AAAA", "C", "D", "9V", "PP3", "CR123A", "CR2", "CR-P2", "RECHARGEABLE",
    "LITHIUM", "ALKALINE", "NIMH", "LIFEPO4", "LIPO", "LI-ION", "LIION", "BATTERY",
})
# A cell's code: letters then digits, such as CR2032, LR44 or INR18650.
# Bare digits only for the cylinder sizes, so "UPS 1500" is not a battery.
_BATTERY_CODE = re.compile(r"^(?:CR|BR|LR|SR|LIR|ER|ML|PR|ICR|INR|IMR)\d+[A-Z]*$")
_CYLINDER_SIZES = frozenset({"10440", "14250", "14500", "16340", "18350", "18500", "18650", "21700", "26650", "32650"})


def known_battery_type(text: Any) -> bool:
    """Whether words typed under Other name a battery (rule DEV-08).

    Any one word is enough: "2 AA lithium" and "LR44" are batteries,
    "UPS" and "switched mains" are not."""
    if not isinstance(text, str):
        return False
    folded = text.upper().replace("×", " ")
    words = [w for w in re.split(r"[\s,/+()]+", folded) if w]
    for word in words:
        bare = word.strip(".")
        if bare in KNOWN_BATTERY_WORDS or bare.rstrip("S") in KNOWN_BATTERY_WORDS:
            return True
        if _BATTERY_CODE.match(bare) or bare in _CYLINDER_SIZES:
            return True
        if bare.replace("-", "") in KNOWN_BATTERY_WORDS:
            return True
    return bare_choice(folded)


def bare_choice(folded: str) -> bool:
    """A battery choice from the list, typed as it is listed."""
    return any(folded.strip() == choice.upper() for choice in BATTERY_CHOICES)


def power_words(battery_type: str, quantity: int | None) -> str:
    """The type as people say it: "2× AAA", or "CR2032" for one."""
    if quantity is not None and quantity > 1:
        return f"{quantity}× {battery_type}"
    return battery_type


def _fold(value: Any) -> str:
    return str(value or "").casefold()


# Words an integration fills in when it does not know the maker or the
# model. Devices that share one are not the same hardware, so an answer
# given on one must not cover the others (rule DEV-06). Compared without
# case. Seen on a tester's house: four HomeKit accessories reporting
# Default-Manufacturer and Default-Model.
PLACEHOLDER_NAMES = frozenset({
    "default-manufacturer", "default-model", "default manufacturer",
    "default model", "unknown", "unknown manufacturer", "unknown model",
    # Tasmota's own template name, shared by unrelated hardware.
    "generic",
})

# A maker that names the chip, not the product. ESPHome reports a device
# built on a bare board as made by its chip maker, with the board as its
# model, so a dryer sensor, a furnace monitor and a display share one
# "model": Espressif, and for converted Tuya hardware Beken, Realtek and
# Lightning, and Nordic Semiconductor. Raspberry Pi is left out: its own
# products report that maker too.
CHIP_MAKERS = ("espressif",)
CHIP_MAKER_NAMES = frozenset({"beken", "realtek", "lightning", "nordic semiconductor"})


def is_placeholder(value: Any) -> bool:
    """Whether a maker or model is a word that stands for none."""
    return str(value or "").strip().casefold() in PLACEHOLDER_NAMES


def stands_for_none(manufacturer: Any, model: Any) -> bool:
    """Whether a maker and model say nothing about which product a device
    is: either a placeholder, or a chip maker with its board as the model
    (rule DEV-06)."""
    maker = str(manufacturer or "").strip().casefold()
    return (
        is_placeholder(manufacturer) or is_placeholder(model)
        or maker.startswith(CHIP_MAKERS)
        or maker in CHIP_MAKER_NAMES
    )


def model_key(manufacturer: Any, model: Any, model_id: Any) -> str | None:
    """What makes two devices the same model, for an owner's entry:
    manufacturer, model and model ID, exactly as Home Assistant reports
    them. The hardware version is left out, because one model reports a
    version on some devices and none on others. None for a device with
    no manufacturer or no model, or with one that stands for none, such
    as "Default-Model", Tasmota's "Generic" or an ESPHome board made by
    Espressif (rule DEV-06).
    """
    if not manufacturer or not model or stands_for_none(manufacturer, model):
        return None
    return json.dumps([str(manufacturer), str(model), str(model_id or "")])


def placeholder_key(key: Any) -> bool:
    """Whether a stored model key names a maker or model that stands for
    none. An answer stored under one belongs to the device that gave it,
    and to no other (rule DEV-06)."""
    if not is_model_key(key):
        return False
    maker, model, _model_id = json.loads(key)
    return stands_for_none(maker, model)


def is_model_key(key: Any) -> bool:
    """Whether a stored key has the shape model_key gives: the JSON text
    of three strings, the first two not empty. A damaged key is left out
    at load rather than carried into the diagnostics."""
    if not isinstance(key, str):
        return False
    try:
        parts = json.loads(key)
    except ValueError:
        return False
    return (
        isinstance(parts, list) and len(parts) == 3
        and all(isinstance(p, str) for p in parts) and bool(parts[0]) and bool(parts[1])
    )


@dataclass(frozen=True)
class LibraryAnswer:
    """One library entry's answer for a device."""

    battery_type: str
    quantity: int | None

    @property
    def words(self) -> str:
        return power_words(self.battery_type, self.quantity)


# The most answers kept: more kinds of device than a house has.
ANSWERS_KEPT = 5000


class BatteryLibrary:
    """Battery Notes' library, indexed by manufacturer, with its rules."""

    def __init__(self, devices: list[dict[str, Any]]) -> None:
        self.size = 0
        self._answers: dict[tuple[Any, ...], LibraryAnswer | None] = {}
        self._by_maker: dict[str, list[dict[str, Any]]] = {}
        skipped = 0
        for entry in devices:
            if not _library_entry_usable(entry):
                skipped += 1
                continue
            self._by_maker.setdefault(entry["manufacturer"].casefold(), []).append(entry)
            self.size += 1
        if skipped:
            LOGGER.warning(
                "Device Sentinel left %s malformed entries out of its battery library; "
                "those devices read \"Not known\" until the library is corrected",
                skipped,
            )

    @staticmethod
    def _model_matches(entry: dict[str, Any], model: str | None) -> bool:
        wanted = _fold(entry.get("model"))
        have = _fold(model)
        method = entry.get("model_match_method")
        if method == "startswith":
            return have.startswith(wanted)
        if method == "endswith":
            return have.endswith(wanted)
        if method == "contains":
            return wanted in have
        if method:
            # A method this port does not know matches nothing, as in
            # Battery Notes, which only knows these three.
            return False
        return wanted == have

    def match(
        self,
        manufacturer: str | None,
        model: str | None,
        model_id: str | None = None,
        hw_version: str | None = None,
    ) -> LibraryAnswer | None:
        """Battery Notes' answer for a device, or None. One page asks for
        the same device many times, so each answer is kept: the library
        never changes while it is loaded."""
        asked = (manufacturer, model, model_id, hw_version)
        try:
            return self._answers[asked]
        except (KeyError, TypeError):
            pass
        answer = self._match(*asked)
        if all(value is None or isinstance(value, str) for value in asked):
            if len(self._answers) >= ANSWERS_KEPT:
                self._answers.clear()
            self._answers[asked] = answer
        return answer

    def _match(
        self,
        manufacturer: str | None,
        model: str | None,
        model_id: str | None,
        hw_version: str | None,
    ) -> LibraryAnswer | None:
        """The search itself.

        Battery Notes' own search and nothing looser, because a match
        that is not certain is worse than "Not known" and a report to
        the library.
        """
        if not manufacturer or not all(
            value is None or isinstance(value, str)
            for value in (manufacturer, model, model_id, hw_version)
        ):
            # A question that is not text has no answer; the device's
            # own fields are made text before they are asked.
            return None
        model_id = model_id or None
        hw_version = hw_version or None
        found = [
            e for e in self._by_maker.get(manufacturer.casefold(), ())
            if self._model_matches(e, model)
        ]
        if not found:
            return None
        if model_id is None and hw_version is None:
            # A device with neither matches only entries with neither.
            found = [e for e in found if e.get("model_id") is None and e.get("hw_version") is None]
            if not found:
                return None
        else:
            found = [
                e for e in found
                if not (model_id is None and e.get("model_id") is not None)
                and not (hw_version is None and e.get("hw_version") is not None)
                and not (model_id is not None and e.get("model_id") is not None
                         and _fold(e["model_id"]) != _fold(model_id))
                and not (hw_version is not None and e.get("hw_version") is not None
                         and _fold(e["hw_version"]) != _fold(hw_version))
            ]
            if not found:
                return None
        if len(found) > 1:
            def partial(e: dict[str, Any]) -> bool:
                if hw_version is None and model_id is None:
                    return e.get("hw_version") is None and e.get("model_id") is None
                if (hw_version is not None and model_id is not None
                        and _fold(e.get("hw_version")) == _fold(hw_version)
                        and _fold(e.get("model_id")) == _fold(model_id)):
                    return True
                if hw_version is not None and _fold(e.get("hw_version")) == _fold(hw_version):
                    return True
                return model_id is not None and _fold(e.get("model_id")) == _fold(model_id)

            narrowed = [e for e in found if partial(e)]
            if narrowed:
                found = narrowed
                if len(found) > 1:
                    full = [
                        e for e in found
                        if _fold(e.get("hw_version")) == _fold(hw_version)
                        and _fold(e.get("model_id")) == _fold(model_id)
                    ]
                    if full:
                        found = full
        first = found[0]
        fields = ("manufacturer", "model", "model_id", "hw_version",
                  "model_match_method", "battery_type", "battery_quantity")
        if any(any(e.get(f) != first.get(f) for f in fields) for e in found[1:]):
            # Answers that disagree give none, as in Battery Notes.
            return None
        kind = first["battery_type"]
        if kind.strip().upper() == "MANUAL":
            return None
        quantity = _quantity(first.get("battery_quantity"))
        return LibraryAnswer(kind, quantity)


    def match_unversioned(
        self, manufacturer: str | None, model: str | None, model_id: str | None = None, hw_version: str | None = None,
    ) -> LibraryAnswer | None:
        """The battery for a device that gives no hardware version, where
        Battery Notes lists its model only with one.

        The maker and the model must be the same, and the model ID where
        the entry names one. Each entry of the model must name the same
        battery, whichever version it is for: where two differ, nothing
        says which the device has.
        """
        if hw_version or not all(isinstance(value, str) and value for value in (manufacturer, model)):
            return None
        if model_id is not None and not isinstance(model_id, str):
            return None
        wanted = _fold(model_id)
        rows = [e for e in self._by_maker.get(str(manufacturer).casefold(), ()) if self._model_matches(e, model)]
        unnamed = [e for e in rows if not e.get("model_id")]
        if wanted:
            # The entry that names the device's own model ID says more
            # than one that names none, as in Battery Notes' own search.
            rows = [e for e in rows if _fold(e.get("model_id")) == wanted] or unnamed
        elif not unnamed:
            # Each entry is for one model ID, and the device gives none:
            # nothing says it is that one.
            return None
        if len({(e["battery_type"], _quantity(e.get("battery_quantity")) or 1) for e in rows}) != 1:
            return None
        entry = rows[0]
        if entry["battery_type"].strip().upper() == "MANUAL":
            return None
        return LibraryAnswer(entry["battery_type"], _quantity(entry.get("battery_quantity")))


def _library_entry_usable(entry: Any) -> bool:
    """Whether a library entry can be shown as it stands.

    The library is copied unchanged from Battery Notes, so a malformed
    entry in a future copy reaches every surface that names a battery.
    An entry is kept only when the pencil would accept the same answer
    from the owner: a type of visible characters, at most 40, already
    tidy, and a quantity of 1 to 8 or none. The fields the search reads
    must be text where present. No entry Battery Notes ships breaks
    these rules, so leaving one out costs only that device's answer,
    which reads "Not known" as an unlisted device does.
    """
    if not isinstance(entry, dict):
        return False
    if not all(isinstance(entry.get(f), str) for f in ("manufacturer", "model", "battery_type")):
        return False
    if not all(entry.get(f) is None or isinstance(entry.get(f), str)
               for f in ("model_id", "hw_version", "model_match_method")):
        return False
    kind = entry["battery_type"]
    try:
        if clean_other(kind) != kind:
            return False
    except ValueError:
        return False
    quantity = entry.get("battery_quantity")
    return quantity is None or (
        isinstance(quantity, int) and not isinstance(quantity, bool)
        and QUANTITY_MIN <= quantity <= QUANTITY_MAX
    )


def _as_text(value: Any) -> str | None:
    """A registry field as text, as Home Assistant 2026.6 and later store a
    new registration. A field saved as a number by 2026.5 is still loaded
    as one, and the library search compares text."""
    if value is None or isinstance(value, str):
        return value
    return str(value)


def _quantity(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def load_library(path: Path = LIBRARY_PATH) -> BatteryLibrary | None:
    """Read the shipped library; None, with one warning, if it cannot be."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        devices = data["devices"]
        if not isinstance(devices, list):
            raise ValueError("devices is not a list")
    except (OSError, ValueError, KeyError, TypeError) as err:
        LOGGER.warning(
            "Device Sentinel cannot read its battery library, so battery types "
            "come only from what owners enter on device pages (%s)",
            err,
        )
        return None
    return BatteryLibrary(devices)


def power_choices() -> dict[str, Any]:
    """The pencil's choices, for any page that sets power (rule DEV-08)."""
    return {
        "choices": list(POWER_CHOICES),
        "battery_choices": list(BATTERY_CHOICES),
        "wired": list(POWER_WIRED),
        "mains": POWER_MAINS,
        "usb": POWER_USB,
        "other": POWER_OTHER,
        "quantity": [QUANTITY_MIN, QUANTITY_MAX],
    }


def clean_other(text: str | None) -> str:
    """The owner's own type, tidied, or ValueError with the reason."""
    words = " ".join(str(text or "").split())
    if not words:
        raise ValueError("Type the battery or power source.")
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Cn") for ch in words):
        raise ValueError("That text holds characters that cannot be shown.")
    if len(words) > OTHER_MAX_LENGTH:
        raise ValueError(f"Keep it to {OTHER_MAX_LENGTH} characters.")
    return words


def _clean_entry(raw: Any) -> dict[str, Any] | None:
    """A stored owner entry as it must be, or None if it is not one."""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    battery_type = raw.get("type")
    if kind not in (KIND_BATTERY, *WIRED_KINDS.values()) or not isinstance(battery_type, str):
        return None
    try:
        battery_type = clean_other(battery_type)
    except ValueError:
        return None
    quantity = raw.get("quantity")
    if kind == KIND_BATTERY and wired_choice(battery_type) is not None:
        # A wired source typed under Other, as a battery, before it was a
        # choice: read as the choice, whatever its capitals
        # (rule DEV-08).
        battery_type = wired_choice(battery_type) or battery_type
        kind = WIRED_KINDS[battery_type]
    if kind == KIND_BATTERY:
        if not isinstance(quantity, int) or isinstance(quantity, bool) or not (
            QUANTITY_MIN <= quantity <= QUANTITY_MAX
        ):
            return None
    else:
        quantity = None
    set_at = raw.get("set") if isinstance(raw.get("set"), str) else None
    cleaned = {"kind": kind, "type": battery_type, "quantity": quantity, "set": set_at}
    # Typed under Other and answered battery or wired, so the Other card
    # asks no more (rule DEV-08).
    if raw.get("asked") is True:
        cleaned["asked"] = True
    return cleaned


class PowerMixin:
    """The coordinator's side of the Power row."""

    _power_library: BatteryLibrary | None = None
    _power_entries: dict[str, dict[str, Any]] = {}
    _power_models: dict[str, dict[str, Any]] = {}

    async def async_load_power(self) -> None:
        """Read the library; a missing or damaged one never stops a start.
        The owner's entries are read with the answers file."""
        hass = self.hass  # type: ignore[attr-defined]
        self._power_library = await hass.async_add_executor_job(load_library)
        # The setting labels the brief names a changed setting by come
        # from strings.json. Read here, on a worker thread, so the Brief
        # tab never reads the file on the event loop (rule CODE-06).
        await hass.async_add_executor_job(self._option_labels)  # type: ignore[attr-defined]

    def _power_reset(self) -> None:
        self._power_entries = {}
        self._power_models = {}

    def _power_read(self, payload: dict[str, Any], legacy: bool = False) -> int:
        """Take the owner's entries from a stored payload; the number left out.

        An entry belongs to a model, so one set on one button covers
        every button of that model (rule DEV-06). Read from the old
        power file, entries held per device become model entries; a
        device with no manufacturer or model keeps its entry to itself.
        The per-device copies older releases wrote, marked with their
        model, are skipped.

        Read from the answers file, a device's own entry stays its own,
        as the page showed it, even once the device reports a model, so
        a restart neither turns it into an answer for the whole model
        nor drops it when the model has one.
        """
        dropped = 0
        models = payload.get("models")
        for key, raw in (models.items() if isinstance(models, dict) else ()):
            entry = _clean_entry(raw)
            setter = raw.get("device_id") if isinstance(raw, dict) else None
            if placeholder_key(key) and entry is not None and isinstance(setter, str):
                # Kept by the device that gave it, unless it has its own.
                self._power_entries.setdefault(setter, entry)
            elif is_model_key(key) and entry is not None and isinstance(setter, str):
                self._power_models[key] = {**entry, "device_id": setter}
            else:
                dropped += 1
        devices = payload.get("devices")
        for device_id, raw in (devices.items() if isinstance(devices, dict) else ()):
            if isinstance(raw, dict) and "model" in raw:
                continue  # an older release's copy, not an entry of its own
            entry = _clean_entry(raw)
            if not isinstance(device_id, str) or entry is None:
                dropped += 1
                continue
            key = self._power_key(device_id) if legacy else None
            if key is not None and key not in self._power_models:
                self._power_models[key] = {**entry, "device_id": device_id}
            else:
                # No model, or the model already has an answer: the entry
                # stays the device's own, never dropped.
                self._power_entries[device_id] = entry
        return dropped

    def _power_payload(self) -> dict[str, Any]:
        return {
            "models": {k: dict(v) for k, v in sorted(self._power_models.items())},
            "devices": {k: dict(v) for k, v in sorted(self._power_entries.items())},
        }

    def _power_save(self) -> None:
        self._answers_save()  # type: ignore[attr-defined]

    def _power_device_fields(self, device_id: str) -> tuple[Any, ...]:
        device = dr.async_get(self.hass).async_get(device_id)  # type: ignore[attr-defined]
        return (
            _as_text(device_field(device, "manufacturer")),
            _as_text(device_field(device, "model")),
            _as_text(device_field(device, "model_id")),
            _as_text(device_field(device, "hw_version")),
        )

    def _power_key(self, device_id: str) -> str | None:
        maker, model, model_id, _hw = self._power_device_fields(device_id)
        return model_key(maker, model, model_id)

    def _model_devices_anywhere(self, key: str, leaving: str | None = None) -> list[str]:
        """Devices of this model in Home Assistant, watched or not.

        A model answer is handed on from a deleted device to one of
        these, so an excluded device of the model keeps it.
        """
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        return sorted(
            device.id
            for device in self._registry_devices(registry)  # type: ignore[attr-defined]
            if device.id != leaving and self._power_key(device.id) == key
        )

    def _model_covers(self, key: str, own: dict[str, Any], device_id: str | None = None) -> int:
        """How many devices a model answer covers: those of the model with
        no answer of their own. device_id counts as covered, since
        setting a model answer on it replaces its own."""
        return len([d for d in self._power_same_model(key) if d not in own or d == device_id])

    def _power_same_model(self, key: str, leaving: str | None = None) -> list[str]:
        """Devices Device Sentinel knows that are this model."""
        records = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        # Not a removed device's held record (rule WATCH-07), because an
        # old composite id could still answer to the model.
        return [
            d for d in records
            if d != leaving and not self.is_held(d) and self._power_key(d) == key  # type: ignore[attr-defined]
        ]

    def _power_entry(self, device_id: str) -> tuple[dict[str, Any] | None, str | None]:
        """The owner's entry that covers the device, and its model key."""
        entry = self._power_entries.get(device_id)
        if entry is not None:
            return entry, None
        key = self._power_key(device_id)
        if key is not None and key in self._power_models:
            return self._power_models[key], key
        return None, key

    def _power_model_words(self, device_id: str) -> str | None:
        if device_id not in self._power_entries:
            return None
        key = self._power_key(device_id)
        model = self._power_models.get(key) if key else None
        return power_words(model["type"], model["quantity"]) if model else None

    def power_library_answer(self, device_id: str) -> LibraryAnswer | None:
        if self._power_library is None:
            return None
        return self._power_library.match(*self._power_device_fields(device_id))

    def power_unversioned_answer(self, device_id: str) -> LibraryAnswer | None:
        """The list's battery where the device gives no hardware version
        and the list names one battery for its model (rule DEV-06)."""
        if self._power_library is None:
            return None
        return self._power_library.match_unversioned(*self._power_device_fields(device_id))

    def power_of(self, device_id: str, covers: bool = False) -> dict[str, Any] | None:
        """What powers the device, and where that came from, or None.

        covers counts the devices of the model, which walks every
        record, so only the device page asks for it: asked by every
        list, a Devices tab on a big house would cost the square of its
        size.
        """
        entry, key = self._power_entry(device_id)
        if entry is not None:
            setter = entry.get("device_id", device_id)
            return {
                "words": power_words(entry["type"], entry["quantity"]),
                "source": SOURCE_OWNER,
                "kind": entry["kind"],
                "type": entry["type"],
                "quantity": entry["quantity"],
                "set_on": setter,
                "covers": (self._model_covers(key, self._power_entries) if key else 1) if covers else None,
            }
        answer = self.power_library_answer(device_id)
        if answer is not None:
            return {
                "words": answer.words,
                "source": SOURCE_LIBRARY,
                "kind": KIND_BATTERY,
                "type": answer.battery_type,
                "quantity": answer.quantity,
            }
        # Then the battery a Matter device names for itself, where neither
        # the owner nor the library does (rule DEV-06).
        said = self.matter_battery(device_id)
        if said is not None:
            return {
                "words": power_words(said[0], said[1]),
                "source": SOURCE_REPORTED,
                "kind": KIND_BATTERY,
                "type": said[0],
                "quantity": said[1],
                "reported_by": "Matter",
            }
        # Last, the device's own Zigbee coordinator, which knows a mains
        # device from a battery one. Only mains is taken: a battery
        # device still needs its battery named (rule DEV-06).
        record = self.data.get(DATA_DEVICES, {}).get(device_id)  # type: ignore[attr-defined]
        has_battery = isinstance(record, dict) and record.get(DEV_BATTERY_VALUE) is not None
        # A device reporting a battery level is not taken as mains on
        # the coordinator's word: the two disagree, and the battery is
        # the device's own report.
        reported = None if has_battery else self.stack_mains(device_id)
        if reported is not None:
            return {
                "words": POWER_MAINS,
                "source": SOURCE_STACK,
                "kind": KIND_MAINS,
                "type": POWER_MAINS,
                "quantity": None,
                "reported_by": reported,
            }
        # At the very end, the list's battery for a device that gives no
        # hardware version, where the list names the model only with one:
        # what the device or its coordinator says comes before it.
        answer = self.power_unversioned_answer(device_id)
        if answer is not None:
            return {
                "words": answer.words,
                "source": SOURCE_LIBRARY,
                "kind": KIND_BATTERY,
                "type": answer.battery_type,
                "quantity": answer.quantity,
            }
        return None

    def power_other_unasked(self, device_id: str) -> str | None:
        """The words typed under Other, when they were saved as a battery
        before Other asked battery or wired and name no battery Device
        Sentinel knows ("UPS", "switched mains"), or None (rule DEV-08)."""
        entry, _key = self._power_entry(device_id)
        if entry is None or entry.get("kind") != KIND_BATTERY or entry.get("asked"):
            return None
        typed = entry.get("type")
        if not isinstance(typed, str) or known_battery_type(typed):
            return None
        return typed

    def stack_mains(self, device_id: str) -> str | None:
        """Which Zigbee coordinator reports the device as mains powered,
        "Zigbee2MQTT" or "ZHA", or None (rule DEV-06).

        Zigbee2MQTT words it "Mains (single phase)" or "Mains (3
        phase)"; ZHA keeps it as a flag on its own device object. A
        battery, a DC source or nothing said leaves the device to its
        owner. Read again at most once a minute, since every list asks
        for every device.
        """
        now = time.monotonic()
        cache = getattr(self, "_stack_mains_cache", None)
        if cache is None or now - cache[0] > STACK_POWER_SECONDS:
            cache = (now, self._read_stack_mains())
            self._stack_mains_cache = cache
        return cache[1].get(device_id)

    def matter_battery(self, device_id: str) -> tuple[str, int] | None:
        """The battery type and count a Matter device paired straight to
        Home Assistant reports, or None (rule DEV-06). Read again at most
        once a minute, since every list asks for every device."""
        now = time.monotonic()
        cache = getattr(self, "_matter_power_cache", None)
        if cache is None or now - cache[0] > STACK_POWER_SECONDS:
            cache = (now, self._read_matter_batteries())
            self._matter_power_cache = cache
        return cache[1].get(device_id)

    def _read_matter_batteries(self) -> dict[str, tuple[str, int]]:
        found: dict[str, tuple[str, int]] = {}
        client = matter_client(self.hass)  # type: ignore[attr-defined]
        getter = getattr(client, "get_node", None)
        if not callable(getter):
            return found
        registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
        for entry in self.hass.config_entries.async_entries(STACK_MATTER):  # type: ignore[attr-defined]
            for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
                number = node_of(device.identifiers)
                if number is None:
                    continue
                try:
                    said = reported_battery(getter(number))
                except Exception:  # noqa: BLE001 - another integration's client never raises up
                    said = None
                # Only a battery Device Sentinel knows by name, so the
                # low line and the voltage rules read it as they would
                # the library's (rule BAT-03).
                if said is not None and known_battery_type(said[0]):
                    found[device.id] = said
        return found

    def _read_stack_mains(self) -> dict[str, str]:
        found: dict[str, str] = {}
        keys: dict[str, tuple[str, str]] = getattr(self, "_stack_keys", {}) or {}
        for device_id, (stack, key) in list(keys.items()):
            if stack != STACK_Z2M:
                continue
            reader = self._reader_for_device(device_id)  # type: ignore[attr-defined]
            said = getattr(reader, "power_source", None)
            try:
                words = said(key) if callable(said) else None
            except Exception:  # noqa: BLE001 - a reader never raises up
                words = None
            if isinstance(words, str) and words.strip().casefold().startswith("mains"):
                found[device_id] = "Zigbee2MQTT"
        zha = mains_by_ieee(self.hass)  # type: ignore[attr-defined]
        if zha:
            registry = dr.async_get(self.hass)  # type: ignore[attr-defined]
            for device_id in list(getattr(self, "_watched", {}) or {}):
                device = registry.async_get(device_id)
                # Any number of parts: hOn's three once stopped this read
                # and every page that asks what powers a device (rule CODE-20).
                for domain, parts in identifier_values(device):
                    if domain == STACK_ZHA and parts and zha.get(str(parts[0]).lower()) is True:
                        found[device_id] = "ZHA"
        return found

    def battery_lithium(self, device_id: str) -> str | None:
        """The device's battery type when it is a lithium primary cell,
        from the owner's answer or the library; None otherwise (rule BAT-16)."""
        known = self.power_of(device_id)
        if known and known.get("kind") == KIND_BATTERY and lithium_cell(known.get("type")):
            return str(known["type"])
        return None

    def battery_group_of(self, device_id: str | None) -> str:
        """Which low line the device's battery is judged by, from the
        owner's answer or the library; lithium and other when neither
        knows it (rule BAT-03)."""
        known = self.power_of(device_id) if device_id else None
        if not known or known.get("kind") != KIND_BATTERY:
            return BATTERY_GROUP_LITHIUM
        return battery_group(known.get("type"))

    def coin_cell(self, device_id: str | None) -> bool:
        """Whether the device takes one lithium coin cell or CR cell, whose
        resting voltage also says when it is low (rule BAT-03)."""
        known = self.power_of(device_id) if device_id else None
        return bool(
            known
            and known.get("kind") == KIND_BATTERY
            and lithium_cell(known.get("type"))
            and known.get("quantity") in (None, 1)
        )

    def volts_per_degree(self, device_id: str | None) -> float | None:
        """How much the device's reported voltage falls for each degree of
        cold: one coin cell's, or an AA or AAA cell's times the number of
        cells, as a device reports its whole pack. None for any other
        battery, or AA and AAA cells with no count (rule BAT-03)."""
        if self.coin_cell(device_id):
            return COIN_VOLTS_PER_DEGREE
        known = self.power_of(device_id) if device_id else None
        if not known or known.get("kind") != KIND_BATTERY or not pencil_cell(known.get("type")):
            return None
        count = known.get("quantity")
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            return None
        return CELL_VOLTS_PER_DEGREE * count

    def battery_cell(self, device_id: str) -> tuple[str | None, str | None]:
        """The battery a device takes as its Power row says it, "2× AAA",
        and its type again when it is a lithium cell; None for either it
        is not. One lookup for Battery Trends' CELL column, which shows
        every known battery and "Not set" for the rest, so one blank
        does not mean two things (rule BAT-18)."""
        known = self.power_of(device_id)
        if not known:
            return None, None
        lithium = known.get("kind") == KIND_BATTERY and lithium_cell(known.get("type"))
        return known["words"], str(known["type"]) if lithium else None

    def power_text(self, device_id: str) -> str | None:
        """The plain words for a list or the brief, or None if unknown."""
        known = self.power_of(device_id)
        return known["words"] if known else None

    def power_report_url(self, device_id: str) -> str | None:
        """Battery Notes' New Device form, filled in, or None.

        Offered for a battery type the owner set that the library does
        not already give, on a device with a manufacturer and a model,
        which the form requires. Mains and USB are not batteries, so
        the library has no place for them. The title is filled too,
        "[Device]: Third Reality Smart button (3RSB22BZ)" (rule DEV-09).
        """
        entry, _key = self._power_entry(device_id)
        if entry is None or entry["kind"] != KIND_BATTERY:
            return None
        maker, model, model_id, _hw = self._power_device_fields(device_id)
        if not maker or not model:
            return None
        answer = self.power_library_answer(device_id) or self.power_unversioned_answer(device_id)
        if answer is not None and answer.battery_type == entry["type"] and (
            (answer.quantity or 1) == (entry["quantity"] or 1)
        ):
            return None
        title = f"[Device]: {maker} {model}" + (f" ({model_id})" if model_id else "")
        fields = [("template", REPORT_TEMPLATE), ("title", title), ("manufacturer", maker), ("model", model)]
        if model_id:
            fields.append(("model_id", model_id))
        fields += [("battery_type", entry["type"]), ("battery_quantity", str(entry["quantity"] or 1))]
        return f"{REPORT_FORM}?{urlencode(fields, quote_via=quote)}"

    def power_view(self, device_id: str) -> dict[str, Any]:
        """What the device page's Power row needs."""
        known = self.power_of(device_id, covers=True)
        entry, _key = self._power_entry(device_id)
        answer = self.power_library_answer(device_id) or self.power_unversioned_answer(device_id)
        set_on = known.get("set_on") if known else None
        return {
            "words": known["words"] if known else NOT_KNOWN,
            "source": known["source"] if known else None,
            # Which coordinator reported mains, for a stack answer (rule DEV-06).
            "reported_by": known.get("reported_by") if known else None,
            # Wired or battery, and the UPS or Battery Backup tick, which
            # is offered only while the power is wired (rule DEV-20).
            "kind": known.get("kind") if known else None,
            "backup_power": self.device_backup(device_id),  # type: ignore[attr-defined]
            "entry": {f: entry[f] for f in ("kind", "type", "quantity", "set")} if entry else None,
            # Where an owner's entry was set, and how many devices it
            # covers: "set on Button Master Shower, covers 4" (rule DEV-07).
            "set_on": set_on,
            # Named only while Home Assistant still has that device;
            # otherwise the page says "another device".
            "set_on_name": (
                self._device_name(set_on)  # type: ignore[attr-defined]
                if set_on and dr.async_get(self.hass).async_get(set_on) is not None  # type: ignore[attr-defined]
                else None
            ),
            "covers": known.get("covers") if known else None,
            # The model's answer, when this device has its own: what
            # clearing its own puts in place.
            "model_answer": self._power_model_words(device_id),
            "library": answer.words if answer else None,
            "library_home": LIBRARY_HOME,
            "report_url": self.power_report_url(device_id),
            "choices": list(POWER_CHOICES),
            "battery_choices": list(BATTERY_CHOICES),
            "mains": POWER_MAINS,
            "usb": POWER_USB,
            # The choices that take no quantity and no report (rule DEV-09).
            "wired": list(POWER_WIRED),
            "other": POWER_OTHER,
            "quantity": [QUANTITY_MIN, QUANTITY_MAX],
        }

    def power_diagnostics(self, device_id: str) -> dict[str, Any] | None:
        known = self.power_of(device_id)
        if known is None:
            return None
        entry, key = self._power_entry(device_id)
        return {
            "words": known["words"], "source": known["source"], "entry": entry, "model": key,
            "backup_power": self.device_backup(device_id),  # type: ignore[attr-defined]
        }

    def page_set_power(
        self,
        device_id: str,
        choice: str | None,
        quantity: int | None = None,
        other: str | None = None,
        wired: bool | None = None,
    ) -> None:
        """Set the owner's answer from the device page; None clears it.

        Words typed under Other are a battery or a wired source, as the
        person answers (rule DEV-08): wired takes no quantity and is
        judged as mains. Without an answer, as from an older page, they
        are a battery, as before.

        The answer covers every device of the same model. Clearing a
        model answer clears it for all of them; a device's own answer is
        cleared alone (rule DEV-06).
        """
        self._device(device_id)  # type: ignore[attr-defined]
        entry: dict[str, Any]
        key = self._power_key(device_id)
        covers = self._model_covers(key, self._power_entries, device_id) if key else 1
        many = f", for all {covers} devices of this model" if covers > 1 else ""
        if not choice:
            # A device's own answer, from before it reported a model, is
            # cleared alone; the model's answer, set on another device,
            # stays for the rest.
            had_own = self._power_entries.pop(device_id, None) is not None
            had_model = not had_own and key is not None and self._power_models.pop(key, None) is not None
            if not (had_own or had_model):
                return
            if had_own:
                many = ""
            self._power_save()
            # The type sets the low line (rule BAT-03).
            self._evaluate_all_batteries(rejudge=True)  # type: ignore[attr-defined]
            now = self.power_of(device_id)
            if now is not None and now["source"] == SOURCE_OWNER:
                used = f", the model's {now['words']} used"
            elif now is not None:
                used = f", the library's {now['words']} used"
            else:
                used = ""
            self._page_done(device_id, f"power entry removed{used}{many}")  # type: ignore[attr-defined]
            return
        typed_wired = wired_choice(other) if choice == POWER_OTHER else None
        if typed_wired is not None:
            # A wired source typed under Other is that choice (rule DEV-08).
            choice = typed_wired
        if choice in WIRED_KINDS:
            entry = {"kind": WIRED_KINDS[choice], "type": choice, "quantity": None}
        elif choice == POWER_OTHER and wired is True:
            text = clean_other(other)
            if text.casefold() in (NOT_KNOWN.casefold(), "not set"):
                raise ValueError("Type the battery or power source.")
            entry = {"kind": KIND_MAINS, "type": text, "quantity": None, "asked": True}
        else:
            if choice in BATTERY_CHOICES:
                battery_type = choice
            elif choice == POWER_OTHER:
                battery_type = clean_other(other)
                if battery_type.casefold() in (NOT_KNOWN.casefold(), "not set"):
                    # The dashboard's own words for nothing known; as an
                    # answer it would read as no answer (rule DASH-04).
                    raise ValueError("Type the battery or power source.")
            else:
                raise ValueError("Choose from the list.")
            if quantity is None:
                quantity = 1
            if isinstance(quantity, bool) or not isinstance(quantity, int) or not (
                QUANTITY_MIN <= quantity <= QUANTITY_MAX
            ):
                raise ValueError(f"The quantity is {QUANTITY_MIN} to {QUANTITY_MAX}.")
            entry = {"kind": KIND_BATTERY, "type": battery_type, "quantity": quantity}
            if choice == POWER_OTHER and wired is False:
                # Answered battery: the Other card asks no more (rule REC-04).
                entry["asked"] = True
        entry["set"] = dt_util.utcnow().isoformat()
        if key is not None:
            self._power_models[key] = {**entry, "device_id": device_id}
            self._power_entries.pop(device_id, None)
        else:
            self._power_entries[device_id] = entry
        self._power_save()
        # The type sets the low line (rule BAT-03).
        self._evaluate_all_batteries(rejudge=True)  # type: ignore[attr-defined]
        self._page_done(  # type: ignore[attr-defined]
            device_id, f"power set to {power_words(entry['type'], entry['quantity'])}{many}"
        )

    @callback
    def _power_forget(self, device_id: str | None, hold: bool = False) -> None:
        """A device gone from Home Assistant takes its own entry with it.

        A model entry it set passes to another device of the model, a
        watched one first, then any in Home Assistant, or goes with the
        last of them.

        hold: the device's record is held after its removal, so its own
        answer stays and a model answer with no other device to pass to
        stays with it until the purge (rule WATCH-07).
        """
        if not device_id:
            return
        changed = not hold and self._power_entries.pop(device_id, None) is not None
        for key, entry in list(self._power_models.items()):
            if entry.get("device_id") != device_id:
                continue
            others = self._power_same_model(key, leaving=device_id) or self._model_devices_anywhere(
                key, leaving=device_id
            )
            if others:
                entry["device_id"] = others[0]
            elif hold:
                continue
            else:
                del self._power_models[key]
            changed = True
        if changed:
            self._power_save()
