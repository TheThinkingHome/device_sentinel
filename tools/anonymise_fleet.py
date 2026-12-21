# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tools/anonymise_fleet.py, Version: 0.32.4 (2026-12-21)

"""Build the committed fleet set from real houses' files.

The test suite reads real storage from the houses that test Device
Sentinel, because no constructed house has ever had their shape. Those
files name a person's devices, which is a floor plan, so what goes into
the repository is an anonymized copy, and the real files stay with the
owner in a private archive.

    python tools/anonymise_fleet.py RAW_DIR OUT_DIR --key fleet_aliases.json

RAW_DIR holds one folder per house (reference, second, fourth, and any
further house), each with the house's storage file, its clocks file,
its answers file or the older power file if it has one, its history
file if it has one, and its diagnostics download
(`config_entry-device_sentinel-*.json`). OUT_DIR receives the same
folders: the storage, clocks, answers or power, and history files under
their own names, and in place of the diagnostics a small
`config_entry-device_sentinel-fleet.json` holding only what the suite
reads from it, each device's name and the entry's options. The answers
file holds every pencil answer, power and type alike, and
its model keys are replaced as the power file's are. The history file,
written beside the main file, holds every day older than
the main file's thirty, keyed by the same device ids, and is replaced
the same way the storage file is.

What is replaced, with the same stand-in everywhere it occurs:

- every registry id, 32 hex characters, and every config entry id, 26
  characters, wherever it stands: a key, a field, or inside a sentence;
- every device name, by name rather than by device, so two devices that
  share a name still share one, which the suite tests;
- the router's client trackers, which name people's phones and carry
  hardware addresses;
- the Wi-Fi network names, and the notification targets, which are
  often named after an email address.
- each Wi-Fi device's network address and the access point it joined,
  in the table of address changes.
- an automation's or a script's name in the source of a Logged Errors
  row, cut back to the logger that names the kind.

A missing name stays missing, since the suite tests nameless devices.
Timestamps, domains, counts and every learned number stay as they are:
they carry the shape the tests need and say nothing about a person.

The alias key, `--key`, is the owner's and is never committed. It maps
each real value to its stand-in, house by house, so a device keeps its
stand-in from one refresh to the next and a refresh's diff shows what
changed rather than churning every line. A value the key has not seen
is given the next stand-in and added.

The output is proven rather than trusted. After writing, every string
and key in every file written is checked against the real values the
run replaced, and against the names in the raw diagnostics, and the run
fails naming the first leak it finds.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

HEX_ID = re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")
ENTRY_ID = re.compile(r"(?<![0-9A-Z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Z])")
TRACKER = re.compile(r"device_tracker\.[a-z0-9_]+")
ANY_ID = re.compile(
    rf"(?P<hex>{HEX_ID.pattern})|(?P<entry>{ENTRY_ID.pattern})|(?P<tracker>{TRACKER.pattern})"
)

# The fields that carry a device's name, and the ones that carry a name
# inside a sentence.
# A removed device's record keeps the name it had for thirty days
# (rule WATCH-07).
NAME_FIELDS = {"name", "sort_name", "removed_name"}
# A problem-list item for an upstream, keyed "upstream:<domain>", names
# an integration, not a person's device, and its name is the domain
# the rest of the file carries as a scope. Anonymizing it as a device
# name would make the leak check find the domain everywhere.
UPSTREAM_PREFIX = "upstream:"


def _is_upstream(value: dict[str, Any]) -> bool:
    device_id = value.get("device_id")
    return isinstance(device_id, str) and device_id.startswith(UPSTREAM_PREFIX)
# A Problem List item's description can name a device too, as "Its
# iRobot Roomba and Braava connection failed to start" does a device
# named Roomba. A held fault is a row, not a record, and its sentence
# names the device: "At 6:26 AM, <name> stopped reporting."
SENTENCE_FIELDS = {"summary", "detail", "description", "held_faults"}
# The names a diagnostics download carries when its owner turned name
# sharing off.
PLACEHOLDER = re.compile(r"(?:Device|Area|Label) \d+")
# The Logged Errors recording (STACK-23) keeps each logger's name as its
# source, and an automation's or a script's logger carries the name its
# owner gave it ("...automation.window_master_city_blinds_disable").
# The source is cut back to the logger that names the kind, and rows
# that become the same are merged with their counts added.
ERRORS_KEY = "logged_errors"
ERRORS_SEP = "\t"
NAMED_LOGGERS = re.compile(
    r"^(homeassistant\.(?:helpers\.script|components\.script|components\.automation))\..*$"
)

STORAGE_NAMES = (
    ("device_sentinel.storage", "device_sentinel.clocks"),
    ("device_sentinel_storage.json", "device_sentinel_clocks.json"),
)
# The pencil's answers: the answers file, or the older power file. A
# house carries one or the other, under the same spelling as its
# storage file.
ANSWER_NAMES = {
    "device_sentinel.storage": ("device_sentinel.answers", "device_sentinel.power"),
    "device_sentinel_storage.json": ("device_sentinel_answers.json", "device_sentinel_power.json"),
}
# The days older than the main file's thirty, in a file of their own,
# under the same spelling as the storage file.
HISTORY_NAMES = {
    "device_sentinel.storage": "device_sentinel.history",
    "device_sentinel_storage.json": "device_sentinel_history.json",
}
DIAGNOSTICS_OUT = "config_entry-device_sentinel-fleet.json"
KEEP_TARGETS = {"persistent_notification"}
KINDS = ("ids", "entries", "names", "trackers", "networks", "targets", "models", "addresses", "entities")
# The response study (STACK-24) logs each command it times by the entity
# it was sent to, and an entity id carries the name its owner gave it
# ("cover.dining_shades"). The domain stays; the rest is a stand-in.
RESPONSE_KEY = "response_study"
# A device an integration names after itself names no person, and its
# slug stands in Device Sentinel's own reason codes
# ("no_zigbee2mqtt_bridge"), so it is no leak.
PRODUCT_SLUGS = {"zigbee2mqtt_bridge"}
# A Wi-Fi device's address and the access point it joined, in the
# table of address changes: a house's own network addresses and an
# access point's hardware address.
ADDRESS_FIELDS = {"ip", "ap"}
MAC = re.compile(r"[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}")


class House:
    """One house's aliases: the key's record, extended as needed."""

    def __init__(self, index: int, key: dict[str, dict[str, str]]) -> None:
        self.index = index
        self.key = key
        for kind in KINDS:
            key.setdefault(kind, {})
        self.used: dict[str, set[str]] = {kind: set() for kind in KINDS}

    def _alias(self, kind: str, real: str, make) -> str:
        table = self.key[kind]
        if real not in table:
            table[real] = make(len(table) + 1)
        self.used[kind].add(real)
        return table[real]

    def device_id(self, real: str) -> str:
        return self._alias(
            "ids", real, lambda n: f"{self.index:02x}fa{n:028x}"
        )

    def entity(self, real: str) -> str:
        domain = real.split(".", 1)[0]
        return self._alias("entities", real, lambda n: f"{domain}.entity_{n}")

    def entry_id(self, real: str) -> str:
        return self._alias(
            "entries", real, lambda n: f"{self.index:02d}{n:024d}"
        )

    def name(self, real: str | None) -> str | None:
        if not real:
            return real
        return self._alias("names", real, lambda n: f"Device {n:03d}")

    def tracker(self, real: str) -> str:
        return self._alias(
            "trackers", real, lambda n: f"device_tracker.client_{n:03d}"
        )

    def network(self, real: str) -> str:
        return self._alias("networks", real, lambda n: f"network_{n}")

    def address(self, real: str) -> str:
        """A network address or an access point's hardware address,
        each given a stand-in of its own kind."""
        if MAC.fullmatch(real):
            return self._alias(
                "addresses", real, lambda n: f"02:00:00:{self.index:02x}:{n // 256:02x}:{n % 256:02x}"
            )
        return self._alias(
            "addresses", real, lambda n: f"10.{self.index}.{n // 250}.{n % 250 + 1}"
        )

    def target(self, real: str) -> str:
        if real in KEEP_TARGETS:
            return real
        return self._alias("targets", real, lambda n: f"notify.target_{n}")

    def model(self, real: str) -> str:
        """A power entry's model key, `["maker", "model", "model id"]`.

        The stand-in keeps the key's shape, a list of three with the
        same parts empty, so the suite can give a device the maker and
        model the entry names. The real key stays out: an ESPHome
        device's maker is often a name its owner chose.
        """

        def make(n: int) -> str:
            try:
                parts = json.loads(real)
            except ValueError:
                parts = None
            if not isinstance(parts, list):
                return f"model_{n:03d}"
            labels = ("Maker", "Model", "Model ID", "Hardware")
            return json.dumps(
                [f"{labels[min(i, 3)]} {n:03d}" if part else part for i, part in enumerate(parts)]
            )

        return self._alias("models", real, make)

    def ids_in(self, text: str) -> str:
        """Replace every id and tracker standing inside a string.

        One pass over the original text, so a stand-in just written is
        never read again as though it were a real id.
        """

        def swap(match: re.Match[str]) -> str:
            if match.group("hex"):
                return self.device_id(match.group("hex"))
            if match.group("entry"):
                return self.entry_id(match.group("entry"))
            return self.tracker(match.group("tracker"))

        return ANY_ID.sub(swap, text)

    def names_in(self, text: str, names: list[str]) -> str:
        """Replace known device names inside a sentence, longest first,
        so a name that contains another is taken whole."""
        for real in names:
            if real and real in text:
                text = text.replace(real, self.name(real) or "")
        return text


def _walk(value: Any, house: House, names: list[str], field: str = "") -> Any:
    """Return an anonymized copy, keys kept in their order."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        upstream = _is_upstream(value)
        for key, item in value.items():
            new_key = house.ids_in(key) if isinstance(key, str) else key
            if upstream and key in NAME_FIELDS:
                out[new_key] = item
                continue
            out[new_key] = _walk(item, house, names, str(key))
        return out
    if isinstance(value, list):
        return [_walk(item, house, names, field) for item in value]
    if isinstance(value, str):
        if field in NAME_FIELDS:
            return house.name(value)
        if field in ADDRESS_FIELDS and value:
            return house.address(value)
        if field in SENTENCE_FIELDS:
            value = house.names_in(value, names)
        return house.ids_in(value)
    return value


def _response_entities(storage: Any, house: House) -> Any:
    """Replace the entity each timed command went to with a stand-in that
    keeps its domain (STACK-24)."""
    data = storage.get("data") if isinstance(storage, dict) else None
    study = data.get(RESPONSE_KEY) if isinstance(data, dict) else None
    log = study.get("log") if isinstance(study, dict) else None
    if not isinstance(log, list):
        return storage
    for entry in log:
        if isinstance(entry, dict) and isinstance(entry.get("entity_id"), str) and "." in entry["entity_id"]:
            entry["entity_id"] = house.entity(entry["entity_id"])
    return storage


def _logged_errors(storage: Any) -> Any:
    """Cut automation and script names out of the stored Logged Errors
    rows, and merge the rows that then match (STACK-23)."""
    data = storage.get("data") if isinstance(storage, dict) else None
    record = data.get(ERRORS_KEY) if isinstance(data, dict) else None
    if not isinstance(record, dict) or not isinstance(record.get("keys"), dict):
        return storage
    for table, rows in record["keys"].items():
        if not isinstance(rows, dict):
            continue
        source_at = 3 if table == "devices" else 2
        kept: dict[str, str] = {}
        first: dict[str, str] = {}
        renumber: dict[str, str] = {}
        for number, row in rows.items():
            if not isinstance(row, str):
                kept[number] = row
                continue
            parts = row.split(ERRORS_SEP)
            if len(parts) > source_at:
                parts[source_at] = NAMED_LOGGERS.sub(r"\1", parts[source_at])
            row = ERRORS_SEP.join(parts)
            if row in first:
                renumber[number] = first[row]
                continue
            first[row] = number
            kept[number] = row
        record["keys"][table] = kept
        counts = record.get(table)
        if not renumber or not isinstance(counts, dict):
            continue
        for hour, by_number in counts.items():
            if not isinstance(by_number, dict):
                continue
            merged: dict[str, Any] = {}
            for number, count in by_number.items():
                number = renumber.get(number, number)
                if isinstance(count, (int, float)) and isinstance(merged.get(number), (int, float)):
                    merged[number] += count
                else:
                    merged[number] = count
            counts[hour] = merged
    return storage


def _model_keys(part: Any, house: House) -> None:
    """Replace every model key in one part of the pencil's answers, the
    models table's keys and a device copy's `model` field."""
    if not isinstance(part, dict):
        return
    models = part.get("models")
    if isinstance(models, dict):
        part["models"] = {house.model(key): entry for key, entry in models.items()}
    for entry in (part.get("devices") or {}).values():
        if isinstance(entry, dict) and isinstance(entry.get("model"), str):
            entry["model"] = house.model(entry["model"])


def _power_models(power: Any, house: House) -> Any:
    """The power file with every model key replaced by its stand-in."""
    data = power.get("data") if isinstance(power, dict) else None
    if isinstance(data, dict):
        _model_keys(data, house)
    return power


def _answers_models(answers: Any, house: House) -> Any:
    """The answers file with every model key replaced by its stand-in,
    in both its parts: what powers a device and what it is (rule STOR-20)."""
    data = answers.get("data") if isinstance(answers, dict) else None
    if isinstance(data, dict):
        for part in ("power", "types"):
            _model_keys(data.get(part), house)
    return answers


def _options(options: dict[str, Any], house: House, names: list[str]) -> Any:
    """The entry's options, with networks and targets replaced too."""
    out = _walk(options, house, names)
    if isinstance(out.get("wifi_networks"), list):
        out["wifi_networks"] = [house.network(v) for v in out["wifi_networks"]]
    targets = out.get("brief_document_targets")
    if isinstance(targets, list):
        out["brief_document_targets"] = [house.target(v) for v in targets]
    return out


def _collect_names(value: Any, found: set[str], field: str = "") -> None:
    """Gather every value standing in a name field."""
    if isinstance(value, dict):
        upstream = _is_upstream(value)
        for key, item in value.items():
            if upstream and key in NAME_FIELDS:
                continue
            _collect_names(item, found, str(key))
    elif isinstance(value, list):
        for item in value:
            _collect_names(item, found, field)
    elif isinstance(value, str) and field in NAME_FIELDS and value:
        found.add(value)


def _strings(value: Any):
    """Every string in a structure, keys included."""
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str):
                yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _leaks(
    written: list[Path], house: House, raw_names: set[str], domains: frozenset[str] = frozenset()
) -> list[str]:
    """Every real value the run replaced, and every raw name, that
    still stands anywhere in what was written."""
    forbidden: dict[str, str] = {}
    for kind in ("ids", "entries", "trackers", "networks", "targets", "models", "addresses", "entities"):
        for real in house.used[kind]:
            forbidden[real] = kind
    # A house whose download hid its names already holds Device
    # Sentinel's own placeholders, "Device 12", which say nothing of a
    # person and can stand inside a stand-in ("Device 2" in "Device 271").
    real_names = {
        name for name in house.used["names"] | raw_names if not PLACEHOLDER.fullmatch(name)
    }
    for real in real_names:
        # A name too short or too common to search for as text is
        # still checked exactly, field by field, below.
        if len(real) >= 5:
            forbidden[real] = "name"
            slug = _slug(real)
            # A device named for its integration, "Scrypted" on scrypted,
            # has the domain for a slug, and a domain names no person.
            if len(slug) >= 8 and slug not in domains and slug not in PRODUCT_SLUGS:
                forbidden[slug] = "name slug"
    exact = real_names
    found: list[str] = []
    for path in written:
        data = json.loads(path.read_text(encoding="utf-8"))
        for text in _strings(data):
            if text in exact:
                found.append(f"{path.name}: the name {text!r}")
                continue
            for real, kind in forbidden.items():
                if real in text:
                    found.append(f"{path.name}: {kind} {real!r} in {text[:80]!r}")
                    break
            if len(found) > 20:
                return found
    return found


def anonymise_house(raw: Path, out: Path, house: House) -> list[Path]:
    """Write one house's anonymized files, and return their paths."""
    storage_name = clocks_name = None
    for storage, clocks in STORAGE_NAMES:
        if (raw / storage).exists():
            storage_name, clocks_name = storage, clocks
    if storage_name is None:
        raise SystemExit(f"{raw}: no storage file")
    answers_name, power_name = ANSWER_NAMES[storage_name]
    history_name = HISTORY_NAMES[storage_name]
    diagnostics = sorted(raw.glob("config_entry-device_sentinel-*.json"))
    if not diagnostics:
        raise SystemExit(f"{raw}: no diagnostics download")
    dump = json.loads(diagnostics[0].read_text(encoding="utf-8"))["data"]
    raw_names = {
        record.get("name")
        for record in (dump.get("devices") or {}).values()
        if isinstance(record, dict) and record.get("name")
    }
    # Names the registry no longer holds live on in the records, for a
    # device since removed, and a sentence can carry one of those too.
    stored = set(raw_names)
    for storage in (storage_name, clocks_name, answers_name, power_name, history_name):
        if (raw / storage).exists():
            _collect_names(json.loads((raw / storage).read_text(encoding="utf-8")), stored)
    names = sorted(stored, key=len, reverse=True)

    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in (storage_name, clocks_name, answers_name, power_name, history_name):
        source = raw / name
        if not source.exists():
            continue
        data = json.loads(source.read_text(encoding="utf-8"))
        if name == power_name:
            data = _power_models(data, house)
        elif name == answers_name:
            data = _answers_models(data, house)
        elif name in (storage_name, history_name):
            data = _response_entities(_logged_errors(data), house)
        target = out / name
        target.write_text(
            json.dumps(_walk(data, house, names), indent=1, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
        )
        written.append(target)

    devices = {
        house.device_id(device_id): {"name": house.name((record or {}).get("name"))}
        for device_id, record in (dump.get("devices") or {}).items()
    }
    small = {
        "data": {
            "devices": devices,
            "entry_options": _options(dump.get("entry_options") or {}, house, names),
        }
    }
    target = out / DIAGNOSTICS_OUT
    target.write_text(
        json.dumps(small, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    written.append(target)

    domains = frozenset(
        record.get("integration")
        for record in (dump.get("devices") or {}).values()
        if isinstance(record, dict) and isinstance(record.get("integration"), str)
    )
    leaks = _leaks(written, house, stored, domains)
    if leaks:
        raise SystemExit(f"{raw.name}: real values survived:\n  " + "\n  ".join(leaks))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("raw", type=Path, help="one folder per house, real files")
    parser.add_argument("out", type=Path, help="where the committed set is written")
    parser.add_argument("--key", type=Path, required=True, help="the alias key, kept private")
    args = parser.parse_args(argv)

    key = (
        json.loads(args.key.read_text(encoding="utf-8"))
        if args.key.exists()
        else {}
    )
    houses = sorted(p for p in args.raw.iterdir() if p.is_dir())
    if not houses:
        raise SystemExit(f"{args.raw}: no house folders")
    order = key.setdefault("_order", [])
    for folder in houses:
        if folder.name not in order:
            order.append(folder.name)
    for folder in houses:
        house = House(order.index(folder.name) + 1, key.setdefault(folder.name, {}))
        written = anonymise_house(folder, args.out / folder.name, house)
        sizes = ", ".join(f"{p.name} {p.stat().st_size // 1024} KB" for p in written)
        print(f"{folder.name}: {sizes}; no real value survives")
    args.key.write_text(json.dumps(key, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"alias key written to {args.key}; keep it, never commit it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
