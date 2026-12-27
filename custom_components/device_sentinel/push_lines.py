# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: push_lines.py, Version: 0.33.0 (2026-12-27)

"""A phone alert's sentence, and several of them said as one.

Several devices often change in the same minute: a power cut ends, or an
integration loses its cloud. A push carries one sentence for its family,
so twelve devices that came back read "12 devices recovered: ..." and
not the name of the last of them (rule NOTE-03).
"""

from __future__ import annotations

from .const import PUSH_NAMED

# What several devices can be said to have done in one sentence.
_SAID_OF_SEVERAL = ("recovered", "became unavailable", "stopped reporting")


class PushLine(str):
    """"At 1:12 PM, Hall Lamp recovered.", with its parts kept.

    `more` is a sentence said after it where the device is told alone;
    several devices told as one leave it out."""

    when: str
    name: str
    said: str

    def __new__(cls, when: str, name: str, said: str, more: str | None = None) -> PushLine:
        line = super().__new__(cls, f"At {when}, {name} {said}.{f' {more}' if more else ''}")
        line.when, line.name, line.said = when, name, said
        return line


def named(names: list[str], most: int = PUSH_NAMED) -> str:
    """"A, B and C", or the first few by name and "and 9 more"."""
    ordered = sorted(names, key=str.lower)
    more = len(ordered) - most
    if more > 0:
        return f"{', '.join(ordered[:most])} and {more} more"
    return f"{', '.join(ordered[:-1])} and {ordered[-1]}" if len(ordered) > 1 else "".join(ordered)


def headline(lines: list[str]) -> str:
    """The one sentence for several changes of a family: said of all the
    devices where they did the same thing, the last change otherwise."""
    last = lines[-1]
    parts = [line for line in lines if isinstance(line, PushLine)]
    if len(parts) < 2 or len(parts) != len(lines) or not isinstance(last, PushLine):
        return last
    if last.said not in _SAID_OF_SEVERAL or any(part.said != last.said for part in parts):
        return last
    # One line for each device: a device that did it twice counts once.
    names = list(dict.fromkeys(part.name for part in parts))
    if len(names) < 2:
        return last
    return f"At {last.when}, {len(names)} devices {last.said}: {named(names)}."
