# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/network_unknown.py, Version: 0.33.13 (2026-12-31)

"""The words of a warning or error in Zigbee2MQTT's log that Device
Sentinel does not know, one example of each kind (rule STACK-26).

A line of the log can hold anything: a device's name, a door code, the
password in a web address, the network's own key. So a line is never
kept as it came. What can be private is taken out before it is stored,
and what is not sure to be harmless goes with it. A device is kept as its
address and is given its name only when the download is made.

Kinds are told apart with the numbers left out, so that the same error
with another number is the same kind.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable
from functools import lru_cache
from typing import Any

# A device in a stored line: its address between these two.
_OPEN, _CLOSE = "\u27e8", "\u27e9"
_DEVICE = re.compile(f"{_OPEN}([^{_OPEN}{_CLOSE}]*){_CLOSE}")
# How much of a line is read, and how much of it is kept.
_READ, _KEPT, _KIND = 800, 240, 160
# A device's name with no quotes around it is looked for from this length.
_NAME_LEAST = 4
HIDDEN, ADDRESS = "[hidden]", "[address]"

_WRITER = re.compile(r"^(?:z2m|zh|zhc)(?::[\w-]+)*: ")
_IEEE = re.compile(r"(?<![0-9A-Za-z])0x[0-9a-fA-F]{16}(?![0-9A-Za-z])")
_WEB = re.compile(r"[A-Za-z][\w+.-]{0,20}://\S+")
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w.-]{1,255}")
# A settings word, then its value: password: x, "user"="x", token is x.
_SECRET = re.compile(
    r"(?i)((?:passw(?:or)?d|passphrase|pwd|token|secret|credential|pin[ _-]?code|\bpin|api[ _-]?key|network[ _-]?key"
    r"|link[ _-]?key|auth[ _-]?key|install[ _-]?code|user(?:[ _-]?name)?|ssid)s?[\"'`]?\s*(?:[:=]|\bis\b|\bof\b|(?=[\"'`]))\s*)"
    r"(\"[^\"]*\"?|'[^']*'?|`[^`]*`?|\S+)"
)
_CODE = re.compile(r"(?i)pin[ _-]?code|\bpins?\b|passw|passphrase|install[ _-]?code")
_IPV4 = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.]*\d)")
# An address of this kind has four groups or more, so a time is not one.
_COLONS = re.compile(r"(?<![0-9A-Za-z:])(?:[0-9A-Fa-f]{0,4}[:-]){3,7}[0-9A-Fa-f]{0,4}(?![0-9A-Za-z])")
_HOST = re.compile(
    r"(?i)(?<![\w.-])(?:[\w-]{1,63}\.){1,8}(?:com|org|net|io|local|lan|home|internal|arpa|info|dev|app|me|cloud|xyz|(?!js|ts|py|sh|md|so|db)[a-z]{2})(?![\w-])"
)
_NUMBERS = re.compile(
    r"(?<![0-9A-Za-z,])(?:0x)?[0-9a-fA-F]{1,3}(?:[\s,]++(?:0x)?[0-9a-fA-F]{1,3}(?![0-9A-Za-z])){7,}+"
)
_BRACKETS = re.compile(r"(?:<Buffer |[\[(<])\[hidden\][\])>]")
_LONG_NUMBER = re.compile(r"(?<![0-9A-Za-z])(?:0x)?[0-9a-fA-F]{8,}(?![0-9A-Za-z])")
_TOKEN = re.compile(r"(?<![\w+=-])(?=[\w+=-]*\d)(?=[\w+=-]*[A-Za-z])[\w+=-]{20,}")
_QUOTED = re.compile(r"(?<!\w)([\"'`])(.*?)\1(?!\w)")
_LETTER = re.compile(r"[^\W\d_]")


@lru_cache(maxsize=8)
def _names(names: frozenset[str]) -> re.Pattern[str] | None:
    """Every device's name, the longest first. A short one counts only in
    quotes or as a part of a topic."""
    ordered = sorted((name for name in names if name.strip()), key=lambda name: (-len(name), name))
    if not ordered:
        return None
    every = "|".join(map(re.escape, ordered))
    longer = "|".join(re.escape(name) for name in ordered if len(name) >= _NAME_LEAST)
    quoted = rf"(?<=[\"'`/])(?:{every})(?=[\"'`/])"
    return re.compile(rf"{quoted}|(?<!\w)(?:{longer})(?!\w)" if longer else quoted)


def without_secrets(message: str, addresses: dict[str, str]) -> str:
    """A line of the log with what can be private taken out. `addresses`
    is each device's address by its name."""
    line = message[:_READ]
    writer = _WRITER.match(line)
    line = (line[writer.end():] if writer else line).strip().split("\n", 1)[0]
    line = line.replace(_OPEN, "(").replace(_CLOSE, ")")
    names = _names(frozenset(addresses))
    if names is not None:
        line = names.sub(lambda found: f"{_OPEN}{addresses[found.group(0)]}{_CLOSE}", line)
    # What stands between braces is a message or its settings: a door
    # code, a name, a schedule. Nothing in it tells one error from another.
    line = re.sub(r"\{.*\}|\{.*$", "{...}", line)
    held: list[str] = []

    def hold(found: re.Match[str]) -> str:
        held.append(found.group(1))
        return f"{_OPEN}{len(held) - 1}{_CLOSE}"

    line = _DEVICE.sub(hold, line)
    known = set(addresses.values())

    def address(found: re.Match[str]) -> str:
        if found.group(0) not in known:
            return ADDRESS
        held.append(found.group(0))
        return f"{_OPEN}{len(held) - 1}{_CLOSE}"

    line = _WEB.sub(ADDRESS, line)
    line = _SECRET.sub(rf"\1{HIDDEN}", line)
    line = _IEEE.sub(address, line)
    line = _EMAIL.sub(ADDRESS, line)
    line = _BRACKETS.sub(HIDDEN, _NUMBERS.sub(HIDDEN, line))
    line = _COLONS.sub(ADDRESS, line)
    line = _IPV4.sub(ADDRESS, line)
    line = _HOST.sub(ADDRESS, line)
    line = _LONG_NUMBER.sub(HIDDEN, line)
    line = _TOKEN.sub(HIDDEN, line)
    if _CODE.search(line):
        # A line about a code or a password can give it as a bare number.
        line = re.sub(r"\d{3,}", HIDDEN, line)
    line = " ".join(line.split())
    line = line if len(line) <= _KEPT else _cut(line)
    return _DEVICE.sub(lambda found: f"{_OPEN}{held[int(found.group(1))]}{_CLOSE}", line)


def _cut(line: str) -> str:
    """The first of a long line, never through the middle of a device."""
    kept = line[:_KEPT]
    if kept.rfind(_OPEN) > kept.rfind(_CLOSE):
        kept = kept[:kept.rfind(_OPEN)]
    return kept + "..."


def kind_of(line: str) -> str:
    """What makes two lines the same kind: their words, whatever device
    and whatever number."""
    return re.sub(r"\d+", "#", _DEVICE.sub(_OPEN + _CLOSE, line))[:_KIND]


def keep_line(rows: list[list[Any]], level: str, writer: str, line: str, now: float, most: int) -> None:
    """Count a line, and keep its words as the newest example of its kind.
    With as many kinds as are kept, the one longest unseen goes."""
    kind = kind_of(line)
    for row in rows:
        if row[0] == level and row[1] == writer and row[2] == kind:
            row[3:] = [line, row[4] + 1, row[5], round(now)]
            return
    if len(rows) >= most:
        rows.remove(min(rows, key=lambda row: row[6]))
    rows.append([level, writer, kind, line, 1, round(now), round(now)])


def clean_lines(raw: Any, most: int, moment_ok: Callable[[Any], bool]) -> list[list[Any]]:
    """The stored lines, each read with care (rule STOR-07)."""
    return [
        row for row in (raw if isinstance(raw, list) else [])
        if isinstance(row, list) and len(row) == 7
        and all(isinstance(each, str) and len(each) <= 4 * _READ for each in row[:4])
        and all(isinstance(each, int) and not isinstance(each, bool) for each in row[4:])
        and 0 < row[4] < math.inf and moment_ok(row[5]) and moment_ok(row[6])
    ][:most]


def line_said(line: str, name_of: Callable[[str], str], names: bool) -> str:
    """A stored line as the download tells it. With Share Names off, a
    device is "[device]" and nothing in quotes is told but a number: it
    can be the name of a group, or of a device removed since."""
    if names:
        return _DEVICE.sub(lambda found: name_of(found.group(1)), line)
    line = _DEVICE.sub("[device]", line)
    return _QUOTED.sub(
        lambda found: f"{found.group(1)}[name]{found.group(1)}"
        if _LETTER.search(found.group(2)) and found.group(2) != "[device]" else found.group(0), line,
    )


def devices_in(line: str) -> Iterable[str]:
    """The addresses of the devices a stored line is about."""
    return dict.fromkeys(_DEVICE.findall(line))
