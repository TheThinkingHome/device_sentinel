# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/internet.py, Version: 0.33.11 (2026-12-30)

"""Is the internet up? Read from what the house knows (rule UP-22).

Device Sentinel sends nothing out to find out. A router integration, a
coordinator or a ping sensor says so, and Home Assistant OS tests its
own connection. The sensors a person chose decide; Home Assistant OS
decides where none is chosen or none of them has a reading.

The internet is down when every chosen sensor with a reading says so,
for two minutes: a router's restart cuts it for about one. It is back
when one of them says so, for two minutes. A person can have any one of
them decide instead: then it is down when one says so, and back when
none does. Both are dated from the moment they were first said. A source that has never said the internet
is up decides nothing: Home Assistant OS says it is down for good on a
network that blocks the page it tests.

What each source said and when is kept, chosen or not, with the
integrations whose entities became unavailable during an outage. Which
source is soonest, and what an outage takes with it, differ by house.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    CONF_INTERNET_SENSORS,
    CONF_INTERNET_WHEN,
    DATA_INCIDENTS,
    DATA_INTERNET,
    DATA_SHORT_DROPS,
    INTERNET_KEY,
    INTERNET_WHEN_ANY,
    SYS_INTERNET_DOWN,
    SYS_INTERNET_UP,
    UPSTREAM_INTERNET,
)
from .wifi import has_supervisor

# How long the internet must be gone, or back, before it is said.
HOLD_SECONDS = 120.0
# The check runs each minute, a second or so early or late.
HOLD_SLACK_SECONDS = 5.0
# Where any one sensor decides, how long one that said "down" and then
# lost its reading is waited for: a router that restarts takes its sensor
# with it. After that it is ignored.
QUIET_WAIT_SECONDS = 1800.0
# Home Assistant OS's own check, among the sources.
OS_SOURCE = "home_assistant_os"
OS_NAME = "Home Assistant OS"
# The signal Home Assistant passes the Supervisor's news on with.
SUPERVISOR_SIGNAL = "supervisor_event"
# How often the house is searched for internet sensors, in checks.
SEARCH_EVERY = 10
# How long a source that is there has, after a start, to say that the
# internet is up before a recommendation says it has not, and how many
# sensors to choose from it names.
ADVICE_WAIT_SECONDS = 3600.0
ADVICE_NAMES = 3
# What is kept: each source's changes, and the outages with what became
# unavailable in them, watched this long after the internet is back.
LOG_ROWS = 400
LOG_DAYS = 30
OUTAGES_KEPT = 20
SOURCES_KEPT = 50
WATCH_AFTER_SECONDS = 1800.0
# An entity can go a little before the source that is asked says why.
WENT_BEFORE_SECONDS = 900.0

DOWN_AT, LOG, OUTAGES, BEEN_UP, WATCHED = "down_at", "log", "outages", "been_up", "watched"
_UP = frozenset({"on", "online", "up", "connected", "ok", "full", "true"})
_DOWN = frozenset({"off", "offline", "down", "disconnected", "no internet", "no_internet", "not connected",
                   "not_connected", "limited", "false"})
# The sensors Home Assistant's own integrations give for it, by
# integration and translation key.
_KNOWN = {
    ("fritz", "is_connected"),
    ("freebox", "connection_state"),
    ("sfr_box", "wan_status"),
    ("smlight", "internet"),
    ("tplink_omada", "online_detection"),
    ("upnp", "wan_status"),
}
# Any other says it in its name.
_NAMED = re.compile(r"\b(internet|wan)\b", re.IGNORECASE)
_NOT_ITS_STATE = re.compile(
    r"\b(speed|rate|ip|address|usage|traffic|download\w*|upload\w*|latency|ping|uptime|access|port|bytes|packets|received|sent)\b",
    re.IGNORECASE)


def reading_of(state: Any) -> bool | None:
    """Whether a sensor says the internet is up, or None where it has no
    reading or says something else."""
    value = str(getattr(state, "state", "") or "").strip().lower()
    if value in ("", STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    said = True if value in _UP else False if value in _DOWN else None
    if said is not None and state.attributes.get("device_class") == "problem":
        # On means trouble.
        return not said
    return said


def _public(host: Any) -> bool:
    """Whether a ping sensor's host is out on the internet."""
    text = str(host or "").strip()
    try:
        return ipaddress.ip_address(text).is_global
    except ValueError:
        return "." in text and not text.lower().endswith((".local", ".lan", ".home", ".internal", ".home.arpa"))


def _moment(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1e9 <= value < 1e11:
        return None
    return float(value)


class InternetMixin:
    """The house's internet connection, mixed into the coordinator."""

    # --------------------------------------------------------- set up

    def internet_start(self) -> None:
        """Listen for each source's news."""
        self._internet_os: bool | None = None
        self._internet_os_read: Any = None
        self._internet_os_at = 0.0
        self._internet_found: list[str] = []
        self._internet_said: dict[str, bool | None] = {}
        self._internet_quiet: dict[str, float] = {}
        self._internet_gone: tuple[float, int] | None = None
        self._internet_back: tuple[float, int] | None = None
        self._internet_checks = 0
        self._internet_unsub: Any = None
        self._internet_heard: tuple[str, ...] = ()
        self._internet_store_checked: Any = None
        self._internet_started = dt_util.utcnow().timestamp()
        self._unsubs.append(self._internet_stop)  # type: ignore[attr-defined]
        if has_supervisor(self.hass):  # type: ignore[attr-defined]
            self._unsubs.append(async_dispatcher_connect(  # type: ignore[attr-defined]
                self.hass, SUPERVISOR_SIGNAL, self._on_supervisor_news))  # type: ignore[attr-defined]
        self._internet_listen()

    @callback
    def _internet_stop(self) -> None:
        if self._internet_unsub is not None:
            self._internet_unsub()
            self._internet_unsub = None

    def _internet_listen(self) -> None:
        """Search the house for internet sensors and listen to them, and to
        the ones chosen."""
        self._internet_found = self.internet_candidates()
        wanted = tuple(sorted({*self._internet_found, *self.internet_sensors}))
        if wanted == self._internet_heard:
            return
        self._internet_stop()
        self._internet_heard = wanted
        for gone in set(self._internet_said) - set(wanted) - {OS_SOURCE}:
            self._internet_said.pop(gone)
            self._internet_quiet.pop(gone, None)
        if wanted:
            self._internet_unsub = async_track_state_change_event(
                self.hass, list(wanted), self._on_internet_sensor)  # type: ignore[attr-defined]
        now = dt_util.utcnow().timestamp()
        for entity_id in wanted:
            self._internet_note(entity_id, reading_of(self.hass.states.get(entity_id)), now)  # type: ignore[attr-defined]

    @property
    def internet_sensors(self) -> list[str]:
        """The sensors a person chose, as chosen."""
        chosen = self.entry.options.get(CONF_INTERNET_SENSORS)  # type: ignore[attr-defined]
        return [eid for eid in (chosen if isinstance(chosen, (list, tuple)) else ()) if isinstance(eid, str) and "." in eid]

    def internet_candidates(self) -> list[str]:
        """Each sensor in the house that says whether the internet is up."""
        found = []
        registry = er.async_get(self.hass)  # type: ignore[attr-defined]
        for state in self.hass.states.async_all(("binary_sensor", "sensor")):  # type: ignore[attr-defined]
            entity_id = state.entity_id
            entry = registry.async_get(entity_id)
            platform = getattr(entry, "platform", None)
            if platform == "device_sentinel":
                continue
            if (platform, getattr(entry, "translation_key", None)) in _KNOWN:
                found.append(entity_id)
                continue
            if platform == "ping":
                if state.domain == "binary_sensor" and self._pings_the_internet(entry):
                    found.append(entity_id)
                continue
            attributes = state.attributes
            if state.domain == "binary_sensor":
                if attributes.get("device_class") not in ("connectivity", "problem"):
                    continue
            elif reading_of(state) is None or attributes.get("unit_of_measurement"):
                continue
            words = f"{attributes.get('friendly_name') or ''} {entity_id.partition('.')[2].replace('_', ' ')}"
            if _NAMED.search(words) and not _NOT_ITS_STATE.search(words):
                found.append(entity_id)
        return sorted(found)

    def _pings_the_internet(self, entry: Any) -> bool:
        source = self.hass.config_entries.async_get_entry(entry.config_entry_id or "")  # type: ignore[attr-defined]
        return source is not None and _public({**source.data, **source.options}.get("host"))

    # --------------------------------------------------------- hearing

    @callback
    def _on_internet_sensor(self, event: Event) -> None:
        now = event.time_fired.timestamp()
        self._internet_note(event.data["entity_id"], reading_of(event.data.get("new_state")), now)
        self._internet_judge(now)

    @callback
    def _on_supervisor_news(self, news: Any) -> None:
        """Home Assistant OS found its connection gone, or back."""
        if not isinstance(news, dict) or news.get("event") != "supervisor_update" or news.get("update_key") != "network":
            return
        said = news.get("data")
        if not isinstance(said, dict) or "host_internet" not in said:
            return
        value = said["host_internet"]
        now = dt_util.utcnow().timestamp()
        self._internet_note(OS_SOURCE, value if isinstance(value, bool) else None, now)
        self._internet_judge(now)

    def _internet_read_os(self, now: float) -> None:
        """What Home Assistant last read from the Supervisor, every five
        minutes: the reading at a start, and one whose news was missed."""
        if not has_supervisor(self.hass):  # type: ignore[attr-defined]
            return
        from homeassistant.components.hassio import get_network_info

        try:
            info = get_network_info(self.hass)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - not read yet
            return
        if not isinstance(info, dict) or info == self._internet_os_read:
            return
        # Read once: the news is newer than a reading seen before.
        self._internet_os_read = info
        value = info.get("host_internet")
        self._internet_note(OS_SOURCE, value if isinstance(value, bool) else None, now)

    def _internet_note(self, source: str, said: bool | None, now: float) -> None:
        """Keep what a source says, and when it changed."""
        if source == OS_SOURCE:
            if self._internet_os is not said:
                self._internet_os_at = now
            self._internet_os = said
        if source in self._internet_said and self._internet_said[source] is said:
            return
        first = source not in self._internet_said
        if said is None and self._internet_said.get(source) is False:
            self._internet_quiet[source] = now
        else:
            self._internet_quiet.pop(source, None)
        self._internet_said[source] = said
        store = self._internet_store()
        if said and source not in store[BEEN_UP]:
            store[BEEN_UP] = [*store[BEEN_UP], source][-SOURCES_KEPT:]
        rows = store[LOG]
        word = {True: "up", False: "down", None: "none"}[said]
        last = next((row[2] for row in reversed(rows) if row[1] == source), None)
        # At a start each source is heard anew: only a change is news.
        if last == word or (first and said is None):
            return
        if store[WATCHED] is None:
            store[WATCHED] = round(now, 1)
        rows.append([round(now, 1), source, word])
        oldest = now - LOG_DAYS * 86400.0
        store[LOG] = [row for row in rows[-LOG_ROWS:] if row[0] >= oldest]
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _internet_store(self) -> dict[str, Any]:
        """The stored record, each part put right where it is damaged."""
        store = self.data.get(DATA_INTERNET)  # type: ignore[attr-defined]
        if not isinstance(store, dict):
            store = self.data[DATA_INTERNET] = {}  # type: ignore[attr-defined]
        if self._internet_store_checked is not store:
            log = store.get(LOG)
            store[LOG] = [
                row for row in (log if isinstance(log, list) else ())
                if isinstance(row, list) and len(row) == 3 and _moment(row[0]) is not None
                and isinstance(row[1], str) and row[2] in ("up", "down", "none")
            ]
            been_up = store.get(BEEN_UP)
            store[BEEN_UP] = [source for source in (been_up if isinstance(been_up, list) else ()) if isinstance(source, str)]
            outages = store.get(OUTAGES)
            store[OUTAGES] = [
                row for row in (outages if isinstance(outages, list) else ())
                if isinstance(row, dict) and _moment(row.get("start")) is not None
                and (row.get("end") is None or _moment(row.get("end")) is not None)
            ]
            for row in store[OUTAGES]:
                row.setdefault("end", None)
                if not isinstance(row.get("integrations"), dict):
                    row["integrations"] = {}
                row["integrations"] = {
                    domain: seen for domain, seen in row["integrations"].items()
                    if isinstance(seen, dict) and _moment(seen.get("went")) is not None
                }
            if _moment(store.get(WATCHED)) is None:
                # A record without it: its first news.
                store[WATCHED] = min((row[0] for row in store[LOG]), default=None)
            self._internet_store_checked = store
        return store

    def internet_watched_from(self) -> str | None:
        """When Device Sentinel began to watch the internet, while that is
        inside the days the Networks tab covers: before it, an outage
        would not be known (rule UP-22)."""
        began = _moment(self._internet_store()[WATCHED])
        days = self.network_window(INTERNET_KEY)  # type: ignore[attr-defined]
        if began is None or began < dt_util.utcnow().timestamp() - days * 86400:
            return None
        return _iso(began)

    # --------------------------------------------------------- judging

    def internet_deciding(self) -> list[str]:
        """The sources that decide now: the chosen sensors with a reading,
        else Home Assistant OS. Each has said at least once that the
        internet is up."""
        been_up = self._internet_store()[BEEN_UP]
        chosen = [eid for eid in self.internet_sensors
                  if self._internet_said.get(eid) is not None and eid in been_up]
        if chosen:
            return chosen
        return [OS_SOURCE] if self._internet_os is not None and OS_SOURCE in been_up else []

    @property
    def internet_any(self) -> bool:
        """Whether any one of the chosen sensors decides (rule UP-22)."""
        return self.entry.options.get(CONF_INTERNET_WHEN) == INTERNET_WHEN_ANY  # type: ignore[attr-defined, no-any-return]

    def internet_reading(self) -> bool | None:
        """Whether the internet is up now: one deciding source that says so
        is enough, unless a person has any one of them say that it is
        down."""
        deciding = self.internet_deciding()
        if self.internet_any and deciding != [OS_SOURCE]:
            if any(self._internet_said.get(source) is False for source in deciding):
                return False
            now, been_up = dt_util.utcnow().timestamp(), self._internet_store()[BEEN_UP]
            if any(
                source in been_up and now - self._internet_quiet.get(source, -QUIET_WAIT_SECONDS) < QUIET_WAIT_SECONDS
                for source in self.internet_sensors
            ):
                return None
        if not deciding:
            return None
        up = any(self._internet_said.get(source) for source in deciding)
        if up and deciding == [OS_SOURCE] and self.internet_sensors and self._internet_os_stale():
            # A router that restarts takes its sensor with it, and Home
            # Assistant OS checks only every few minutes: its word from
            # before the outage says nothing about now.
            return None
        return up

    def _internet_os_stale(self) -> bool:
        """Whether Home Assistant OS has said nothing since the internet
        was found gone."""
        gone = self.internet_down_at or (self._internet_gone[0] if self._internet_gone else None)
        return gone is not None and self._internet_os_at < gone

    @property
    def internet_down_at(self) -> float | None:
        """When the outage that stands began, or None."""
        store = self.data.get(DATA_INTERNET)  # type: ignore[attr-defined]
        return _moment(store.get(DOWN_AT)) if isinstance(store, dict) else None

    def _internet_judge(self, now: float, checked: bool = False) -> None:
        """Follow the reading: since when it is gone, or back.

        No reading changes nothing. Each hold needs two of the minute's
        checks as well as its two minutes, so a host that slept through
        them declares nothing on waking.
        """
        up = self.internet_reading()
        if up is None:
            return
        if up:
            self._internet_gone = None
            since, checks = self._internet_back or (now, 0)
            self._internet_back = (since, checks + checked)
        else:
            self._internet_back = None
            since, checks = self._internet_gone or (now, 0)
            self._internet_gone = (since, checks + checked)

    @staticmethod
    def _internet_held(wait: tuple[float, int] | None, now: float) -> bool:
        return wait is not None and wait[1] >= 2 and now - wait[0] >= HOLD_SECONDS - HOLD_SLACK_SECONDS

    @callback
    def internet_tick(self) -> None:
        """The minute's check."""
        now = dt_util.utcnow().timestamp()
        if self._internet_checks % SEARCH_EVERY == 0 or set(self.internet_sensors) - set(self._internet_heard):
            self._internet_listen()
        self._internet_checks += 1
        self._internet_read_os(now)
        self._internet_judge(now, checked=True)
        down = self.internet_down_at
        if down is None and self._internet_held(self._internet_gone, now):
            # After a power cut the router is up minutes after Home
            # Assistant, so nothing is news in a startup (rule WATCH-10).
            if not self._in_startup_grace():  # type: ignore[attr-defined]
                self._internet_down(self._internet_gone[0])  # type: ignore[index]
        elif down is not None and self._internet_held(self._internet_back, now):
            self._internet_up(down, max(down, self._internet_back[0]))  # type: ignore[index]
        elif down is not None and not self.internet_known():
            # Nothing is left that could say it is back.
            self._internet_gone = None
            self._internet_up(down, now, told=False)
        self._internet_watch(now)

    def internet_advice(self) -> str | None:
        """What a person can do where nothing tells Device Sentinel
        whether the internet is up, or None (rule UP-22).

        Said at once where that is plain from what is set up. A source
        that is there and has not said the internet is up gets an hour
        after a start to say so.
        """
        if self._in_startup_grace() or self.internet_deciding():  # type: ignore[attr-defined]
            return None
        system = has_supervisor(self.hass)  # type: ignore[attr-defined]
        chosen = self.internet_sensors
        been_up = self._internet_store()[BEEN_UP]
        waited = dt_util.utcnow().timestamp() - self._internet_started >= ADVICE_WAIT_SECONDS
        one = len(chosen) == 1
        if chosen and not any(self.hass.states.get(eid) for eid in chosen):  # type: ignore[attr-defined]
            why = f"the sensor{'' if one else 's'} you chose {'is' if one else 'are'} no longer in Home Assistant."
        elif chosen:
            if not waited or any(eid in been_up for eid in chosen):
                # One that has said so and is quiet for now will say so again.
                return None
            why = f"the sensor{'' if one else 's'} you chose {'has' if one else 'have'} not said that your internet is up since Device Sentinel began to ask."
        elif not system:
            why = "nothing tells Device Sentinel whether your internet is up."
        elif waited and self._internet_os is False:
            why = ("Home Assistant OS tests your internet connection, and the test has failed since Device Sentinel "
                   "began to ask. Your network may block it.")
        else:
            return None
        offered = [self._internet_source_name(eid) for eid in self._internet_found if eid not in chosen]
        where = "in Device Sentinel's settings, open Internet and choose"
        if offered:
            names = offered[0] if len(offered) == 1 else f"{', '.join(offered[:ADVICE_NAMES][:-1])} or {offered[:ADVICE_NAMES][-1]}"
            return f"{why} {where[0].upper()}{where[1:]} {names} under Internet Sensors."
        return (f"{why} In Home Assistant, open Settings, Devices & services, and add the Ping integration with 1.1.1.1 "
                f"as its host. Then, {where} the new sensor under Internet Sensors.")

    def internet_known(self) -> bool:
        """Whether this house can tell its internet connection at all."""
        return bool(has_supervisor(self.hass) or self.internet_sensors)  # type: ignore[attr-defined]

    def _internet_down(self, since: float) -> None:
        store = self._internet_store()
        store[DOWN_AT] = since
        store[OUTAGES] = [*store[OUTAGES], {"start": since, "end": None, "integrations": {}}][-OUTAGES_KEPT:]
        self._record_system_event(SYS_INTERNET_DOWN, scope=INTERNET_KEY, when=since)  # type: ignore[attr-defined]
        self.fire_upstream_down(  # type: ignore[attr-defined]
            UPSTREAM_INTERNET, INTERNET_KEY, dt_util.as_local(dt_util.utc_from_timestamp(since)).isoformat(), 0,
            device_ids=[])
        self._tell_internet(SYS_INTERNET_DOWN)
        self._mark_cold_dirty()  # type: ignore[attr-defined]
        self._critical = True

    def _internet_up(self, since: float, when: float, told: bool = True) -> None:
        store = self._internet_store()
        store[DOWN_AT] = None
        for row in reversed(store[OUTAGES]):
            if row["end"] is None:
                row["end"] = when
                break
        length = max(0.0, when - since)
        self._record_system_event(  # type: ignore[attr-defined]
            SYS_INTERNET_UP, scope=INTERNET_KEY, when=when, duration=length)
        self.fire_upstream_restored(  # type: ignore[attr-defined]
            UPSTREAM_INTERNET, INTERNET_KEY, dt_util.as_local(dt_util.utc_from_timestamp(since)).isoformat(), 0,
            length, device_ids=[])
        if told:
            self._tell_internet(SYS_INTERNET_UP)
        self._mark_cold_dirty()  # type: ignore[attr-defined]
        self._critical = True

    def _tell_internet(self, kind: str) -> None:
        """Alert the phone, never waiting for it: an alert sent while the
        internet is down can take its service a while to give up on."""
        self.hass.async_create_background_task(  # type: ignore[attr-defined]
            self.async_push_internet(kind), "device_sentinel internet alert")  # type: ignore[attr-defined]

    # ------------------------------------------------- what went with it

    def _internet_watch(self, now: float) -> None:
        """Keep, by integration, what became unavailable during an outage
        and when it was back."""
        outages = self._internet_store()[OUTAGES]
        if not outages:
            return
        outage = outages[-1]
        end = outage["end"]
        if end is not None and now - end > WATCH_AFTER_SECONDS:
            return
        registry = er.async_get(self.hass)  # type: ignore[attr-defined]
        start = outage["start"] - WENT_BEFORE_SECONDS
        until = end if end is not None else now
        away: dict[str, list[float]] = {}
        have: dict[str, int] = {}
        for state in self.hass.states.async_all():  # type: ignore[attr-defined]
            entry = registry.async_get(state.entity_id)
            if entry is None or entry.platform == "device_sentinel":
                continue
            have[entry.platform] = have.get(entry.platform, 0) + 1
            if state.state == STATE_UNAVAILABLE and start <= (at := state.last_changed.timestamp()) <= until:
                away.setdefault(entry.platform, []).append(at)
        kept = outage["integrations"]
        before = repr(kept)
        if self._internet_started > outage["start"]:
            # Home Assistant started during it, and dates each state from
            # its start: what was unavailable long before looks new.
            away = {domain: moments for domain, moments in away.items() if domain in kept}
        for domain, moments in away.items():
            seen = kept.setdefault(domain, {"went": min(moments), "entities": 0})
            seen["went"] = min(seen["went"], *moments)
            seen["entities"] = max(int(seen.get("entities") or 0), len(moments))
            seen["of"] = have[domain]
            seen["back"] = None
        for domain, seen in kept.items():
            if domain not in away and seen.get("back") is None:
                seen["back"] = now
        if repr(kept) != before:
            self._mark_cold_dirty()  # type: ignore[attr-defined]

    # --------------------------------------------------------- showing

    def internet_status(self) -> dict[str, Any]:
        """Its state on the Networks tab (rule DASH-17)."""
        down = self.internet_down_at
        if down is not None:
            return {"state": "down", "words": "Down", "since": dt_util.utc_from_timestamp(down).isoformat()}
        reading = self.internet_reading()
        if reading is None:
            words = "Not heard from yet" if self.internet_known() else "No sensor chosen"
            return {"state": "unknown", "words": words, "since": None}
        return {"state": "ok", "words": "Connected", "since": None}

    def _internet_source_name(self, source: str) -> str:
        if source == OS_SOURCE:
            return OS_NAME
        state = self.hass.states.get(source)  # type: ignore[attr-defined]
        return str((state.attributes.get("friendly_name") if state else None) or source)

    def internet_page(self) -> dict[str, Any]:
        """The Internet page's own part: what tells Device Sentinel, and
        what became unavailable in the last outage."""
        store = self._internet_store()
        deciding = self.internet_deciding()
        since = {row[1]: row[0] for row in store[LOG]}
        sources = [OS_SOURCE] if has_supervisor(self.hass) else []  # type: ignore[attr-defined]
        sources += [eid for eid in dict.fromkeys([*self.internet_sensors, *self._internet_found])]
        rows = [{
            "source": source,
            "entity_id": None if source == OS_SOURCE else source,
            "name": self._internet_source_name(source),
            "says": {True: "up", False: "down", None: None}[self._internet_said.get(source)],
            "since": _iso(since.get(source)),
            "chosen": source in self.internet_sensors,
            "decides": source in deciding,
            "been_up": source in store[BEEN_UP],
        } for source in sources]
        rows.sort(key=lambda row: (not row["decides"], not row["chosen"], row["name"].lower()))
        last = store[OUTAGES][-1] if store[OUTAGES] else None
        return {
            "sources": rows,
            "chosen": len(self.internet_sensors),
            "any": self.internet_any,
            "last": None if last is None else {
                "start": _iso(last["start"]), "end": _iso(last["end"]),
                "integrations": self._internet_went(last["integrations"]),
            },
        }

    def _internet_went(self, kept: dict[str, Any]) -> list[dict[str, Any]]:
        rows = [{
            "domain": domain,
            "name": self._integration_title(domain),  # type: ignore[attr-defined]
            "cloud": str(self.iot_class_of(domain) or "").startswith("cloud"),  # type: ignore[attr-defined]
            "went": _iso(seen["went"]),
            "back": _iso(seen.get("back")),
            "entities": seen.get("entities"),
            "of": seen.get("of"),
        } for domain, seen in kept.items()]
        rows.sort(key=lambda row: (row["went"] or "", row["name"].lower()))
        return rows

    def internet_diagnostics(self) -> dict[str, Any]:
        """For the download: every source, its changes, and each outage
        with the integrations and the devices that went during it."""
        store = self._internet_store()
        page = self.internet_page()
        for row in page["sources"]:
            entry = er.async_get(self.hass).async_get(row["entity_id"] or "")  # type: ignore[attr-defined]
            row["integration"] = getattr(entry, "platform", None)
            row.pop("name")
        return {
            "known": self.internet_known(),
            "reading": self.internet_reading(),
            "deciding": self.internet_deciding(),
            "down_at": self.internet_down_at,
            "sources": page["sources"],
            "log": [{"at": row[0], "entity_id": row[1], "said": row[2]} for row in store[LOG]],
            "outages": [{
                "start": row["start"], "end": row["end"],
                "integrations": [
                    {"integration": domain, "iot_class": self.iot_class_of(domain), **seen}  # type: ignore[attr-defined]
                    for domain, seen in row["integrations"].items()
                ],
                "devices": self._internet_devices(row["start"], row["end"]),
            } for row in store[OUTAGES]],
        }

    def _internet_devices(self, start: float, end: float | None) -> list[dict[str, Any]]:
        """The watched devices that dropped out or were listed from 15
        minutes before an outage to its end."""
        first, last = start - WENT_BEFORE_SECONDS, end if end is not None else dt_util.utcnow().timestamp()
        rows: list[dict[str, Any]] = []

        def add(device_id: Any, at: Any, how: str, length: Any = None) -> None:
            if isinstance(device_id, str) and (when := _moment(at)) is not None and first <= when <= last:
                domain = self._watched.get(device_id)  # type: ignore[attr-defined]
                rows.append({"device_id": device_id, "integration": domain,
                             "iot_class": self.iot_class_of(domain),  # type: ignore[attr-defined]
                             "at": when, "how": how, "seconds": length})

        for row in _rows(self.data.get(DATA_SHORT_DROPS)):  # type: ignore[attr-defined]
            add(row.get("device_id"), row.get("went"), "short_drop_out", row.get("length"))
        for row in _rows(self.data.get(DATA_INCIDENTS)):  # type: ignore[attr-defined]
            add(row.get("device_id"), row.get("when"), f"{row.get('event')} {row.get('kind')}")
        rows.sort(key=lambda row: row["at"])
        return rows[:200]


def _rows(table: Any) -> Iterable[dict[str, Any]]:
    return [row for row in table if isinstance(row, dict)] if isinstance(table, list) else []


def _iso(stamp: Any) -> str | None:
    at = _moment(stamp)
    return dt_util.utc_from_timestamp(at).isoformat() if at is not None else None
