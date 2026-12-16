# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: whats_new.py, Version: 0.31.12 (2026-12-16)

"""The What's New tab (rule DASH-21).

A place to tell each house what changed, with no pop-up, no phone
alert and nothing sent out of the house. Each release ships its own
lines in whats_new.json inside the integration; nothing is fetched.

After an update the tab shows every release the house has not seen,
one line each, newest first, from the last release whose page it
opened. An update to a Latest shows that Latest's own summary lines and
the line's breaking changes instead, whatever version the house came
from. A Latest's summary list is never read as its own release's
breaking changes, and the same change is never listed twice. Ticking "Hide this page until the next update" removes the tab
until the installed version changes; the What's New setting turns it
off permanently. A new install sees a welcome instead of the
changelog. Kept per house in storage, so one tick is every admin's.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from homeassistant.const import __version__ as HA_VERSION

from .study import extended_on, hardware_choices
from .const import (
    CONF_SHARE_NAMES,
    CONF_EXTENDED_DIAGNOSTICS,
    CONF_STUDY_HARDWARE,
    CONF_WHATS_NEW,
    DATA_WHATS_NEW,
    DEFAULT_SHARE_NAMES,
    DEFAULT_WHATS_NEW,
    LOGGER,
    PROBE_FILE_ROLLS,
    REPORT_CLASSIFICATION,
    REPORT_DIR,
    REPORT_STACK_PROBE,
    REPORT_TELEMETRY,
    WHATS_NEW_FROM,
    WHATS_NEW_HIDDEN,
    WHATS_NEW_SEEN,
    WHATS_NEW_WELCOME,
)

WHATS_NEW_FILE = Path(__file__).parent / "whats_new.json"
REPOSITORY = "https://github.com/TheThinkingHome/device_sentinel"

# The files in Device Sentinel's own folder that the GitHub forms ask
# for, and the only ones the page may download (rule DASH-21): the bug
# form's diagnostic files, and the contribution form's probe log with
# its older copies.
WHATS_NEW_FILES = (
    REPORT_TELEMETRY,
    REPORT_CLASSIFICATION,
    REPORT_STACK_PROBE,
    *(f"{REPORT_STACK_PROBE}.{n}" for n in range(1, PROBE_FILE_ROLLS + 1)),
)
WHATS_NEW_FILE_MAX_BYTES = 5_000_000


def version_tuple(value: Any) -> tuple[int, ...]:
    """A release number as a tuple of numbers, so releases compare in order; anything
    that is not one reads as (0,), older than every release."""
    if not isinstance(value, str):
        return (0,)
    parts = []
    for part in value.strip().split("."):
        if not part.isdigit():
            return (0,)
        parts.append(int(part))
    return tuple(parts) or (0,)


def load_whats_new(path: Path = WHATS_NEW_FILE) -> dict[str, Any]:
    """The lines shipped with the integration (rule REL-18), or an empty
    set when the file is missing or damaged: the page then says nothing
    new rather than failing."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        LOGGER.warning("device_sentinel: What's New could not be read: %s", err)
        return {}
    return data if isinstance(data, dict) else {}


def note_version(store: Any, came_from: Any, running: str, had_devices: bool) -> dict[str, Any]:
    """The What's New record after a start (rules DASH-21, STOR-26).

    On a version change the page opens again, from the last release
    whose page this house opened, or from the version it ran before if
    it never opened one. A house with no earlier version and no devices
    is a new install, and sees the welcome. The same version keeps the
    record as it was.
    """
    record = dict(store) if isinstance(store, dict) else {}
    if came_from == running and record:
        return record
    seen = record.get(WHATS_NEW_SEEN)
    fresh = not came_from and not had_devices
    since = seen if isinstance(seen, str) else came_from if isinstance(came_from, str) else None
    return {
        WHATS_NEW_FROM: None if fresh else since,
        WHATS_NEW_SEEN: seen if isinstance(seen, str) else None,
        WHATS_NEW_HIDDEN: False,
        WHATS_NEW_WELCOME: fresh,
    }


def latest_summary(lines: dict[str, Any], running: str) -> dict[str, list[str]] | None:
    """The running release's own summary when it is a Latest: its lines and
    the whole line's breaking changes, or None (rule REL-18)."""
    for row in lines.get("releases") or []:
        if not isinstance(row, dict) or row.get("version") != running or row.get("latest") is not True:
            continue
        texts = [text for text in row.get("lines") or [] if isinstance(text, str)]
        if not texts:
            return None
        return {
            "lines": texts,
            "breaking": [text for text in row.get("summary_breaking") or [] if isinstance(text, str)],
        }
    return None


class WhatsNewMixin:
    """The What's New tab's record and what it shows."""

    _whats_new_lines: dict[str, Any] | None = None

    def _whats_new_record(self) -> dict[str, Any]:
        record = self.data.get(DATA_WHATS_NEW)  # type: ignore[attr-defined]
        if not isinstance(record, dict):
            record = {}
            self.data[DATA_WHATS_NEW] = record  # type: ignore[attr-defined]
        return record

    def whats_new_shown(self) -> bool:
        """Whether the tab is on the row: the setting on, and not hidden
        until the next update."""
        if not self.entry.options.get(CONF_WHATS_NEW, DEFAULT_WHATS_NEW):  # type: ignore[attr-defined]
            return False
        return not self._whats_new_record().get(WHATS_NEW_HIDDEN)

    async def async_whats_new_lines(self) -> dict[str, Any]:
        """The shipped lines, read once from the file, off the event loop."""
        if self._whats_new_lines is None:
            self._whats_new_lines = await self.hass.async_add_executor_job(load_whats_new)  # type: ignore[attr-defined]
        return self._whats_new_lines

    def whats_new_view(self, lines: dict[str, Any]) -> dict[str, Any]:
        """What the tab shows (rule DASH-21)."""
        record = self._whats_new_record()
        running = self.version  # type: ignore[attr-defined]
        since = record.get(WHATS_NEW_FROM)
        low = version_tuple(since)
        high = version_tuple(running)
        releases = []
        breaking = []
        for row in lines.get("releases") or []:
            if not isinstance(row, dict) or not isinstance(row.get("version"), str):
                continue
            at = version_tuple(row["version"])
            if not low < at <= high:
                continue
            if isinstance(row.get("line"), str):
                releases.append({"version": row["version"], "line": row["line"]})
            # Only what changed in this release itself: a Latest's summary
            # list restates its line, which the house has already been
            # shown release by release (rule DASH-21).
            for text in row.get("breaking") or []:
                if isinstance(text, str):
                    breaking.append({"version": row["version"], "text": text})
        releases.sort(key=lambda row: version_tuple(row["version"]), reverse=True)
        breaking.sort(key=lambda row: version_tuple(row["version"]), reverse=True)
        # The same change is listed once, under the newest release that
        # names it (rule DASH-21).
        said: set[str] = set()
        once = []
        for row in breaking:
            if row["text"] not in said:
                said.add(row["text"])
                once.append(row)
        breaking = once
        # An update to a Latest shows the Latest's own summary, one set of
        # lines for the whole line, whatever version the house came from
        # (rules DASH-21, REL-18).
        summary = latest_summary(lines, running)
        latest = summary is not None and low < high and not record.get(WHATS_NEW_WELCOME)
        if latest:
            releases = [{"version": running, "line": text} for text in summary["lines"]]
            breaking = [{"version": running, "text": text} for text in summary["breaking"]]
        options = self.entry.options  # type: ignore[attr-defined]
        chosen = set(hardware_choices(options))
        from .config_flow import _studiable  # noqa: PLC0415 - the Settings screen's own list

        offered = sorted(set(_studiable(self.hass)) | chosen)  # type: ignore[attr-defined]
        return {
            "shown": self.whats_new_shown(),
            "version": running,
            "since": since if isinstance(since, str) else None,
            "welcome": lines.get("welcome") if record.get(WHATS_NEW_WELCOME) else None,
            "releases": releases,
            "breaking": breaking,
            "latest": latest,
            "help_title": lines.get("help_title") if isinstance(lines.get("help_title"), str) else None,
            "help_intro": lines.get("help_intro") if isinstance(lines.get("help_intro"), str) else None,
            "looking_for": [text for text in lines.get("looking_for") or [] if isinstance(text, str)],
            "discussion": lines.get("discussion") if isinstance(lines.get("discussion"), str) else None,
            "extended": extended_on(options),
            "study": [{"label": label, "on": label in chosen} for label in offered],
            "share_names": bool(options.get(CONF_SHARE_NAMES, DEFAULT_SHARE_NAMES)),
            "entry_id": self.entry.entry_id,  # type: ignore[attr-defined]
            "ha_version": HA_VERSION,
            "repository": REPOSITORY,
        }

    def _whats_new_path(self, name: str) -> Path:
        return Path(self.hass.config.path(REPORT_DIR)) / name  # type: ignore[attr-defined]

    async def async_whats_new_files(self) -> dict[str, int]:
        """Which of the forms' files this house has, by name, with their
        sizes in bytes (rule DASH-21)."""

        def sizes() -> dict[str, int]:
            found = {}
            for name in WHATS_NEW_FILES:
                path = self._whats_new_path(name)
                if path.is_file():
                    found[name] = path.stat().st_size
            return found

        return await self.hass.async_add_executor_job(sizes)  # type: ignore[attr-defined]

    async def async_whats_new_file(self, name: str) -> str | None:
        """One of the forms' files, as text, for the page to download; None
        for a name outside the list, a missing file or one too large."""
        if name not in WHATS_NEW_FILES:
            return None

        def read() -> str | None:
            path = self._whats_new_path(name)
            if not path.is_file() or path.stat().st_size > WHATS_NEW_FILE_MAX_BYTES:
                return None
            return path.read_text(encoding="utf-8", errors="replace")

        return await self.hass.async_add_executor_job(read)  # type: ignore[attr-defined]

    def whats_new_seen(self) -> None:
        """The page was opened: what it showed is told, so the next update
        starts from here (rule DASH-21)."""
        record = self._whats_new_record()
        if record.get(WHATS_NEW_SEEN) != self.version:  # type: ignore[attr-defined]
            record[WHATS_NEW_SEEN] = self.version  # type: ignore[attr-defined]
            self._dirty = True  # type: ignore[attr-defined]

    def whats_new_hide(self, hidden: bool) -> None:
        """The tick: hidden until the installed version changes."""
        record = self._whats_new_record()
        record[WHATS_NEW_HIDDEN] = bool(hidden)
        self._dirty = True  # type: ignore[attr-defined]
        self._critical = True  # type: ignore[attr-defined]

    def whats_new_set_option(self, key: str, value: Any) -> None:
        """A switch on the page writes the same setting as Settings does:
        Enable Extended Diagnostics, a Hardware to Study choice, or Share
        Names in Diagnostics. Turning Extended Diagnostics off unticks
        every box, as Settings does (rule STACK-11)."""
        options = dict(self.entry.options)  # type: ignore[attr-defined]
        options[key] = value
        if key == CONF_EXTENDED_DIAGNOSTICS and not value:
            options[CONF_STUDY_HARDWARE] = []
        self.hass.config_entries.async_update_entry(self.entry, options=options)  # type: ignore[attr-defined]
