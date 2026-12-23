# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: wifi.py, Version: 0.32.7 (2026-12-23)

"""Is the WiFi network up? Asked of the host's own radio.

Seeing an outage and saying which devices went with it are separate
jobs with separate sources. This file answers the first: whether the
network exists at all. It needs no router integration, so it works
the same whatever router a person owns, because most router
integrations publish nothing usable. Which devices went down with it
is the other question, answered by `router_ties.py` where a
supported router exists (rule UP-12).

**The network is up while any access point broadcasts a chosen name**,
whatever its signal (rule UP-12). The scan reports what the host's
radio can hear from where the server sits, so a weak reading means
the host is far from that access point rather than that the access
point is failing: a mesh satellite fifty feet away behind three
concrete walls may serve the devices beside it perfectly while barely
reaching the server. Judging it by its signal at the server would be
judging the wrong thing.

On a two satellite mesh across a night of scans, the near satellite
was missing from one sweep of about two hundred, the far one from
fifty nine, and both from none at all.

Each SSID must be missing from three usable scans in a row, and for the
confirmation delay, two minutes by default. The delay starts again each
time a trusted Wi-Fi device reports (`wifi_devices.py`, rule UP-21), and
a network the adapter is connected to is up whatever a scan names (rule
UP-12). A confirmed outage is dated from its first usable absence, or
from the last such report where that is later.

Absent everywhere it cannot work: no Supervisor, no wireless adapter,
or no networks chosen, and this file does nothing at all. On such a
system `router_ties.py` keeps its own trigger (rule UP-12).
"""

from __future__ import annotations

from collections import Counter
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.hassio import is_hassio
from homeassistant.util import dt as dt_util

from .const import (
    CONF_WIFI_CONFIRM_SECONDS,
    CONF_WIFI_NETWORKS,
    DATA_WIFI_SCAN_STATE,
    DEFAULT_WIFI_CONFIRM_SECONDS,
    LOGGER,
    WIFI_ADAPTER_LOST_SECONDS,
    WIFI_CONFIRM_LEAST,
    WIFI_CONFIRM_MOST,
    WIFI_CONFIRM_SLACK,
    WIFI_DEVICES_OVERRULED_SECONDS,
    WIFI_MISSING_SCANS,
    WIFI_STATE_CHOSEN_HEARD,
    WIFI_STATE_HEARD_SLACK_SECONDS,
    WIFI_STATE_NETWORKS,
    WIFI_STATE_OTHER_HEARD,
    WIFI_STATE_SSIDS,
)

_NEIGHBOUR_LOOKBACK = 24 * 60 * 60


@dataclass(slots=True)
class WifiSSIDState:
    """Radio evidence for one name, never shared with another name."""

    first_missing: float | None = None
    down_at: float | None = None
    missing_scans: int = 0
    # When a trusted device last reported since the network went missing.
    last_word: float | None = None


def said(err: BaseException) -> str:
    """An error as the log can read it: its kind, and its words when it
    has any. A request cut off as Home Assistant stops carries no words,
    so its kind is all there is to say."""
    text = str(err).strip()
    return f"{type(err).__name__}: {text}" if text else type(err).__name__


def has_supervisor(hass) -> bool:
    """Whether Home Assistant runs with the Supervisor, as Home Assistant
    OS and Supervised installs do, and a Container or Core install does
    not (rule UP-12)."""
    return is_hassio(hass)


def supervisor_client(hass) -> Any | None:
    """Home Assistant's own client for the Supervisor, or None where
    there is no Supervisor (rule CODE-20).

    Asked through what Home Assistant offers integrations, never an
    internal slot: the slot once read here is left empty after a
    restart until a settings page that talks to the Supervisor is
    opened. The import waits for the Supervisor, since its library is
    installed only where the Supervisor runs."""
    if not has_supervisor(hass):
        return None
    from homeassistant.components.hassio import get_supervisor_client

    return get_supervisor_client(hass)


def plain(record: Any) -> Any:
    """A record from the Supervisor client as the dictionary the rest of
    Device Sentinel reads, with the same keys the Supervisor uses. A row
    the client could not turn into a record is passed on as it came, and
    the reader skips what it cannot use (rule CODE-20)."""
    to_dict = getattr(record, "to_dict", None)
    return to_dict() if callable(to_dict) else record


async def read_interfaces_why(hass) -> tuple[list[dict[str, Any]] | None, str]:
    """The host's network interfaces, or None, with why none came back:
    "no_supervisor" where Home Assistant runs without the Supervisor, as
    a Container or Core install does, or the kind of error the
    Supervisor gave. Read-only: nothing here writes to the host
    (rule UP-12)."""
    if not has_supervisor(hass):
        return None, "no_supervisor"
    try:
        info = await supervisor_client(hass).network.info()
    except Exception as err:  # noqa: BLE001 - absent is not broken
        LOGGER.debug("device_sentinel: supervisor network read failed: %s", said(err))
        return None, f"supervisor_error: {type(err).__name__}"
    rows = [plain(row) for row in getattr(info, "interfaces", None) or []]
    return [row for row in rows if isinstance(row, dict)], "ok"


async def read_interfaces(hass) -> list[dict[str, Any]] | None:
    """Return the host's network interfaces, or None if it cannot be
    asked. Read-only: nothing here writes to the host."""
    rows, _why = await read_interfaces_why(hass)
    return rows


async def wireless_interfaces(hass) -> list[dict[str, Any]]:
    """Every wireless interface the host has, configured or not."""
    return [
        row for row in (await read_interfaces(hass) or [])
        if row.get("type") == "wireless"
    ]


def pick_adapter(wireless: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The wireless adapter to scan with: the one connected to a network,
    then one switched on, then the first listed (rule UP-12).

    A server can have two, its own and a USB adapter plugged in for
    range, and the Supervisor lists them in no promised order. An
    adapter switched off, or on but joined to no network, hears
    nothing, so the first listed alone can be the wrong one.
    """
    for wanted in (
        lambda row: row.get("connected") is True,
        lambda row: row.get("enabled") is not False,
    ):
        for row in wireless:
            if wanted(row):
                return row
    return wireless[0] if wireless else None


def adapter_rows(wireless: list[dict[str, Any]], used: str | None) -> list[dict[str, Any]]:
    """Each wireless adapter for the diagnostics download: its name,
    whether it is switched on and connected, and whether it is the one
    in use. Never its network's name or its address (rule STOR-21)."""
    return [
        {
            "interface": row.get("interface"),
            "enabled": row.get("enabled"),
            "connected": row.get("connected"),
            "used": used is not None and row.get("interface") == used,
        }
        for row in wireless
    ]


async def read_board(hass) -> str | None:
    """The hardware Home Assistant OS reports, such as "rpi4-64", "green"
    or "generic-x86-64", or None where it cannot be asked."""
    if not has_supervisor(hass):
        return None
    try:
        info = await supervisor_client(hass).os.info()
    except Exception as err:  # noqa: BLE001 - absent is not broken
        LOGGER.debug("device_sentinel: supervisor os read failed: %s", said(err))
        return None
    board = getattr(info, "board", None)
    return board if isinstance(board, str) and board else None


# Set while the dashboard's Settings page opens Configure's screens: the
# Wi-Fi screen then offers the networks Device Sentinel's own last scan
# heard, instead of asking for a live scan that takes seconds.
LAST_SCAN_ONLY: ContextVar[bool] = ContextVar("device_sentinel_last_scan_only", default=False)


def last_heard_names(coordinator: Any) -> list[str]:
    """The network names Device Sentinel's own last scan heard."""
    rows = getattr(coordinator, "_air", None)
    if not isinstance(rows, list):
        return []
    return sorted({
        row["ssid"] for row in rows
        if isinstance(row, dict) and isinstance(row.get("ssid"), str) and row["ssid"]
    })


async def scan_networks(hass, interface: str) -> list[Any] | None:
    """Return every access point the radio can hear, or None.

    Each carries its own hardware address, so two satellites of one
    mesh broadcasting the same name are two entries rather than one.
    """
    if not has_supervisor(hass):
        return None
    try:
        points = await supervisor_client(hass).network.access_points(interface)
        if not isinstance(points, list):
            raise ValueError("missing access point list")
        return [plain(point) for point in points]
    except Exception as err:  # noqa: BLE001 - absent is not broken
        LOGGER.debug("device_sentinel: wifi scan failed: %s", said(err))
        return None


class WifiScanMixin:
    """Watch the host's radio for the networks a person named."""

    _wifi_adapter_connected: bool | None = None
    _wifi_joined: str | None = None

    # ------------------------------------------------------- settings

    @property
    def wifi_networks(self) -> list[str]:
        """The network names being watched, as chosen."""
        chosen = self.entry.options.get(CONF_WIFI_NETWORKS) or []
        return [name for name in chosen if isinstance(name, str) and name]

    @property
    def wifi_confirm_seconds(self) -> float:
        """How long a network must be missing, kept between two and five
        minutes: a shorter wait from an earlier release counts as two
        (rule UP-12)."""
        kept = float(self.entry.options.get(CONF_WIFI_CONFIRM_SECONDS, DEFAULT_WIFI_CONFIRM_SECONDS))
        return min(max(kept, float(WIFI_CONFIRM_LEAST)), float(WIFI_CONFIRM_MOST))

    @property
    def wifi_missing_since(self) -> float | None:
        """Since when a chosen network has been missing with nothing
        decided yet, or None."""
        return min((state.first_missing for state in self._wifi_ssids.values()
                    if state.first_missing is not None), default=None)

    @property
    def wifi_scan_configured(self) -> bool:
        """Whether this house can detect an outage from its own radio.

        A network was chosen, an adapter was found usable at the last
        sweep that reached the Supervisor (connected, or heard to scan), and the scan has not gone
        WIFI_ADAPTER_LOST_SECONDS without evidence. Where this is false
        the router ties keep their own trigger: a scan that hears nothing
        it can judge proves nothing, and standing the ties down then left
        a real outage unseen (rule UP-12). One unanswered sweep changes
        nothing.
        """
        return bool(
            self.wifi_networks and self._wifi_scan_interface and self._wifi_adapter_usable
            and not self._wifi_deaf(dt_util.utcnow().timestamp())
        )

    def _wifi_deaf(self, now: float) -> bool:
        """Whether the scan has gone WIFI_ADAPTER_LOST_SECONDS without
        evidence (rule UP-12)."""
        since = self._wifi_unusable_since
        return since is not None and now - since >= WIFI_ADAPTER_LOST_SECONDS

    @property
    def wifi_scan_down_at(self) -> float | None:
        """When the current aggregate radio outage began."""
        return self._wifi_scan_down_at

    @property
    def wifi_missing_networks(self) -> list[str]:
        """Chosen networks the radio cannot currently hear.

        Reported on the status sensor, because a network chosen while
        it was up and never heard since is a thing a person needs
        told: it may have been renamed, or it may be gone.
        """
        return sorted(set(self.wifi_networks) - set(self._wifi_heard))

    # ---------------------------------------------------------- sweep

    def _wifi_confirmed_ssids(self) -> dict[str, float]:
        return {
            name: state.down_at for name, state in self._wifi_ssids.items()
            if state.down_at is not None
        }

    def _wifi_restore_confirmed_ssids(self, confirmed: dict[str, float]) -> None:
        for name, since in confirmed.items():
            self._wifi_ssids[name] = WifiSSIDState(down_at=since)

    def _wifi_forget_confirmed_ssids(self) -> None:
        for name in self._wifi_confirmed_ssids():
            del self._wifi_ssids[name]
        self._wifi_keep_state()

    # ------------------------------------------------- kept across starts

    @staticmethod
    def _wifi_moment(value: Any, now: float) -> float | None:
        """A stored time that can be read: a number, not in the future."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        value = float(value)
        return value if value == value and 0.0 < value <= now else None

    def wifi_stored_ssids(self, now: float) -> dict[str, float]:
        """The confirmed networks kept beside an outage, each read with
        care: a damaged entry is left out (rules UP-12, STOR-07)."""
        stored = self.data.get(DATA_WIFI_SCAN_STATE)
        ssids = stored.get(WIFI_STATE_SSIDS) if isinstance(stored, dict) else None
        if not isinstance(ssids, dict):
            return {}
        kept = {}
        for name, when in ssids.items():
            moment = self._wifi_moment(when, now)
            if isinstance(name, str) and name and moment is not None:
                kept[name] = moment
        return kept

    def _wifi_load_heard(self, chosen: frozenset[str]) -> None:
        """At the first sweep, the heard times kept for these same
        networks, so an empty scan just after a restart is judged as
        before it (rule UP-12). Kept for other networks, or damaged,
        they are not used."""
        self._wifi_last_chosen_heard = self._wifi_last_other_heard = None
        stored = self.data.get(DATA_WIFI_SCAN_STATE)
        if not isinstance(stored, dict):
            return
        networks = stored.get(WIFI_STATE_NETWORKS)
        if not isinstance(networks, list) or frozenset(
            name for name in networks if isinstance(name, str)
        ) != chosen:
            return
        now = dt_util.utcnow().timestamp()
        self._wifi_last_chosen_heard = self._wifi_moment(stored.get(WIFI_STATE_CHOSEN_HEARD), now)
        self._wifi_last_other_heard = self._wifi_moment(stored.get(WIFI_STATE_OTHER_HEARD), now)

    def _wifi_keep_state(self) -> None:
        """Keep the radio's record in the main file (rule UP-12).

        Written when the networks or the confirmed ones change, and
        when a heard time has moved an hour past the one kept, so a
        sweep each minute never writes the main file by itself. Gone
        when no network is chosen.
        """
        chosen = sorted(self.wifi_networks)
        if not chosen:
            if self.data.pop(DATA_WIFI_SCAN_STATE, None) is not None:
                self._mark_cold_dirty()  # type: ignore[attr-defined]
            return
        state = {
            WIFI_STATE_NETWORKS: chosen,
            WIFI_STATE_CHOSEN_HEARD: self._wifi_last_chosen_heard,
            WIFI_STATE_OTHER_HEARD: self._wifi_last_other_heard,
            WIFI_STATE_SSIDS: self._wifi_confirmed_ssids(),
        }
        stored = self.data.get(DATA_WIFI_SCAN_STATE)
        if isinstance(stored, dict) and stored.get(WIFI_STATE_NETWORKS) == chosen and stored.get(
            WIFI_STATE_SSIDS
        ) == state[WIFI_STATE_SSIDS] and all(
            self._wifi_heard_close(stored.get(key), state[key])
            for key in (WIFI_STATE_CHOSEN_HEARD, WIFI_STATE_OTHER_HEARD)
        ):
            return
        self.data[DATA_WIFI_SCAN_STATE] = state
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    @staticmethod
    def _wifi_heard_close(stored: Any, live: float | None) -> bool:
        if live is None or stored is None:
            return live is None and stored is None
        return isinstance(stored, (int, float)) and abs(live - stored) < WIFI_STATE_HEARD_SLACK_SECONDS

    def _wifi_adapter_lost(self, reason: str) -> None:
        """The adapter is gone, or not connected and not heard to scan,
        so the trackers decide at once (rule UP-12)."""
        self._wifi_adapter_usable = False
        self._wifi_no_answer(reason)

    def _wifi_unconnected_silent(self) -> None:
        """A sweep by an adapter not connected to a network that named
        none. It proves nothing. An adapter that has named one since it
        lost its connection is given the time a connected one is, so one
        failed scan does not hand an outage over; any other hands over
        at once (rule UP-12)."""
        if self._wifi_hears_unconnected:
            self._wifi_no_answer("adapter_disabled")
        else:
            self._wifi_adapter_lost("adapter_disabled")

    def _wifi_no_answer(self, reason: str) -> None:
        """Leave pending and confirmed outages alone without radio evidence,
        for WIFI_ADAPTER_LOST_SECONDS. Past that the scan is deaf: the
        trackers decide, and an outage the scan declared is handed to
        them as if the network were heard, so with nothing fallen it
        ends and with trackers away their recovery decides. Kept open,
        nothing could end it (rule UP-12)."""
        now = dt_util.utcnow().timestamp()
        self._wifi_scan_result = reason
        self._wifi_last_no_answer = now
        self._wifi_last_no_answer_reason = reason
        LOGGER.debug("device_sentinel: Wi-Fi sweep gave no evidence: %s", reason)
        if self._wifi_unusable_since is None:
            self._wifi_unusable_since = now
        if not self._wifi_deaf(now):
            return
        if self._wifi_ssids or self._wifi_scan_down_at is not None:
            self._wifi_ssids.clear()
            if self._wifi_scan_down_at is not None:
                self._wifi_scan_restore(now, "the scan has no evidence; the trackers decide")
            self._wifi_keep_state()

    async def async_sweep_wifi(self, _now=None) -> None:
        """Ask the radio what it can hear once per WIFI_SCAN_SECONDS."""
        chosen = frozenset(self.wifi_networks)
        delay = self.wifi_confirm_seconds
        settings = (chosen, delay)
        before = self._wifi_confirmed_ssids()
        legacy_down = self._wifi_scan_down_at is not None and not before
        if settings != self._wifi_scan_settings:
            if self._wifi_scan_settings is None:
                self._wifi_load_heard(chosen)
            elif chosen != self._wifi_scan_settings[0]:
                self._wifi_last_chosen_heard = self._wifi_last_other_heard = None
            for name in self._wifi_ssids.keys() - chosen:
                del self._wifi_ssids[name]
            for state in self._wifi_ssids.values():
                state.first_missing = state.last_word = None
                state.missing_scans = 0
            self._wifi_scan_settings = settings
            if self._wifi_scan_down_at is not None and (
                not chosen or (before and not self._wifi_confirmed_ssids())
            ):
                self._wifi_scan_restore(dt_util.utcnow().timestamp(), "confirmed SSIDs no longer watched")
                legacy_down = False
        if not chosen:
            self._wifi_adapter_connected = None
            self._wifi_scan_result = "not_configured"
            self._wifi_keep_state()
            return

        rows = await read_interfaces(self.hass)
        if rows is None:
            self._wifi_no_answer("interface_read_failed")
            return
        wireless = [row for row in rows if row.get("type") == "wireless"]
        adapter = next(
            (row for row in wireless if row.get("interface") == self._wifi_scan_interface), None
        ) if self._wifi_scan_interface is not None else None
        if adapter is None or adapter.get("enabled") is False:
            # The one in use is gone or not connected: another adapter
            # that is, a USB one plugged in for range, may listen better.
            other = pick_adapter(wireless)
            if other is not None and (adapter is None or other.get("enabled") is not False):
                adapter = other
                self._wifi_scan_interface = other.get("interface")
                self._wifi_hears_unconnected = False
        if adapter is None or self._wifi_scan_interface is None:
            self._wifi_adapter_connected = None
            self._wifi_adapter_lost("no_adapter")
            return
        # The Supervisor's "enabled" is False whenever the adapter is not
        # connected to a network, so also while the network the server is
        # joined to is down: the outage to be caught. Such an adapter is
        # scanned, and believed only when its scan names a network (rule
        # UP-12).
        unconnected = adapter.get("enabled") is False
        # An enabled interface need not be associated. Older responses
        # may only include the enabled flag.
        connected = adapter.get("connected")
        self._wifi_adapter_connected = (
            connected if isinstance(connected, bool) else adapter.get("enabled")
        )
        if self._wifi_adapter_connected is not False:
            self._wifi_unconnected_since = None
        elif self._wifi_unconnected_since is None:  # type: ignore[has-type]
            self._wifi_unconnected_since = dt_util.utcnow().timestamp()
        wifi = adapter.get("wifi")
        joined = wifi.get("ssid") if isinstance(wifi, dict) and connected is True else None
        self._wifi_joined = joined if isinstance(joined, str) and joined else None
        if not unconnected:
            self._wifi_adapter_usable = True
            self._wifi_hears_unconnected = False

        points = await scan_networks(self.hass, self._wifi_scan_interface)
        now = dt_util.utcnow().timestamp()
        if points is None or any(
            not isinstance(point, dict) or not isinstance(point.get("ssid"), str)
            for point in points
        ):
            if unconnected:
                self._wifi_unconnected_silent()
            else:
                self._wifi_no_answer("scan_error")
            return
        if unconnected:
            if not any(point["ssid"] for point in points):
                self._wifi_unconnected_silent()
                return
            self._wifi_adapter_usable = self._wifi_hears_unconnected = True
        heard = {point["ssid"] for point in points if point["ssid"]}
        if self._wifi_joined in chosen:
            # Connected to it, so it is up, though this scan missed it.
            if not points:
                self._wifi_no_answer("empty_while_connected")
                return
            heard.add(self._wifi_joined)
        if points:
            if heard & chosen:
                self._wifi_last_chosen_heard = now
            # An unnamed access point also proves that something besides
            # the chosen networks can be heard.
            if any(point["ssid"] not in chosen for point in points):
                self._wifi_last_other_heard = now
            self._wifi_scan_result = "valid"
        elif self._wifi_heard_recently(self._wifi_last_other_heard, now):
            self._wifi_no_answer("empty_with_other_networks")
            return
        elif not self._wifi_heard_recently(self._wifi_last_chosen_heard, now):
            self._wifi_no_answer("empty_without_baseline")
            return
        else:
            self._wifi_scan_result = "empty_chosen_only"

        # Evidence: the scan is listening again (rule UP-12).
        self._wifi_unusable_since = None
        self._note_air(points, now)
        self._wifi_heard = heard
        missing = chosen - heard
        for name in sorted(chosen):
            state = self._wifi_ssids.setdefault(name, WifiSSIDState())
            if name in heard:
                if state.first_missing is not None:
                    LOGGER.debug("device_sentinel: %s heard again after %ds, no outage",
                                 name, int(max(0, now - state.first_missing)))
                state.first_missing = state.down_at = state.last_word = None
                state.missing_scans = 0
            elif state.down_at is None and not legacy_down:
                # Only usable scans reach here. The count is each SSID's
                # own, and the scans and the delay must both be met (rule
                # UP-12).
                state.missing_scans += 1
                if state.first_missing is None:
                    state.first_missing = now
                    LOGGER.debug("device_sentinel: %s not heard, holding %ds before reporting",
                                 name, int(delay))
                self._wifi_judge_missing(name, state, now, delay)

        confirmed = self._wifi_confirmed_ssids()
        if self._wifi_scan_down_at is None and confirmed:
            self._wifi_scan_declare(min(confirmed.values()), sorted(confirmed))
        elif self._wifi_scan_down_at is not None and not confirmed and (not legacy_down or not missing):
            self._wifi_scan_restore(now)
        elif confirmed != before:
            self._remember_wifi_outage()
        self._wifi_keep_state()

    def _wifi_judge_missing(self, name: str, state: WifiSSIDState, now: float, delay: float) -> None:
        """Whether a network missing from this scan is down (rules UP-12,
        UP-21). A trusted device's report starts the delay again. Scans
        that miss the network for half an hour are believed over it."""
        first = state.first_missing
        if first is None:
            return
        word = self.wifi_last_word(name, first, now)  # type: ignore[attr-defined]
        if word is not None:
            state.last_word = word
        if state.missing_scans < WIFI_MISSING_SCANS:
            return
        since = state.last_word if state.last_word is not None else first
        if now - since >= delay - WIFI_CONFIRM_SLACK:
            state.down_at = self.wifi_first_to_notice(name, since)  # type: ignore[attr-defined]
        elif now - first >= WIFI_DEVICES_OVERRULED_SECONDS:
            LOGGER.debug("device_sentinel: %s missing for %ds though Wi-Fi devices report", name, int(now - first))
            state.down_at = first
        else:
            return
        state.first_missing = state.last_word = None

    @staticmethod
    def _wifi_heard_recently(stamp: float | None, now: float) -> bool:
        return stamp is not None and 0 <= now - stamp <= _NEIGHBOUR_LOOKBACK

    # ----------------------------------------------------- the verdict

    def _wifi_scan_declare(self, since: float, missing: list[str]) -> None:
        self._wifi_scan_down_at = since
        LOGGER.debug(
            "device_sentinel: wifi outage, %s not heard since %s",
            ", ".join(missing),
            dt_util.utc_from_timestamp(since).isoformat(),
        )
        self.on_wifi_scan_down(since, missing)

    def _wifi_scan_restore(self, now: float, reason: str = "radio recovery") -> None:
        since = self._wifi_scan_down_at
        self._wifi_scan_down_at = None
        LOGGER.debug(
            "device_sentinel: Wi-Fi radio outage over after %.0fs: %s",
            max(0.0, now - (since or now)),
            reason,
        )
        self.on_wifi_scan_restored(since, now)

    # These two are what the coordinator overrides to join the scan to
    # the rest of the upstream machinery. Defined here so this file
    # can be read, and tested, without it.
    @callback
    def on_wifi_scan_down(self, since: float, missing: list[str]) -> None:
        """A chosen network stopped being heard."""

    @callback
    def on_wifi_scan_restored(
        self, since: float | None, now: float
    ) -> None:
        """No confirmed SSID outage remains."""

    # ---------------------------------------------------- diagnostics

    async def async_adapter_diagnostics(self) -> dict[str, Any]:
        """Why the server can or cannot watch Wi-Fi, read fresh for the
        download: whether the Supervisor answered, every wireless adapter
        it listed and which one is in use, and the hardware (rule UP-12)."""
        rows, why = await read_interfaces_why(self.hass)
        wireless = [row for row in rows or [] if row.get("type") == "wireless"]
        if rows is not None and not wireless:
            why = "no_adapter"
        used = self._wifi_scan_interface
        if used is None:
            picked = pick_adapter(wireless)
            used = picked.get("interface") if picked is not None else None
        return {
            "why": why,
            "adapters": adapter_rows(wireless, used),
            "board": await read_board(self.hass),
        }

    @property
    def wifi_scan_diagnostics(self) -> dict[str, Any]:
        """What the scan knows, for a diagnostics download."""
        trusted = self.trusted_wifi_devices()  # type: ignore[attr-defined]
        return {
            "configured": self.wifi_scan_configured,
            "interface": self._wifi_scan_interface,
            # Whether that adapter was found usable at the last sweep
            # the Supervisor answered: connected, or naming networks
            # without a connection (rule UP-12).
            "adapter_usable": self._wifi_adapter_usable,
            "adapter_connected": self._wifi_adapter_connected,
            "adapter_joined_to_chosen": self._wifi_joined in self.wifi_networks if self._wifi_joined else False,
            "minimum_missing_scans": WIFI_MISSING_SCANS,
            # The devices whose report starts the delay again, and how
            # many of them say which network they are on (rule UP-21).
            "trusted_devices": dict(Counter(self._watched.get(i, "") for i in trusted)),  # type: ignore[attr-defined]
            "trusted_naming_network": sum(ssid is not None for ssid in trusted.values()),
            # Since when no sweep has counted, or None; five minutes of
            # it hands outages to the trackers (rule UP-12).
            "no_evidence_since": self._wifi_unusable_since,
            "networks": self.wifi_networks,
            "heard": sorted(self._wifi_heard),
            "missing": self.wifi_missing_networks,
            "confirm_seconds": self.wifi_confirm_seconds,
            "gone_at": min((state.first_missing for state in self._wifi_ssids.values()
                            if state.first_missing is not None), default=None),
            "scan_result": self._wifi_scan_result,
            "last_no_answer": self._wifi_last_no_answer,
            "last_no_answer_reason": self._wifi_last_no_answer_reason,
            "last_chosen_heard": self._wifi_last_chosen_heard,
            "last_other_heard": self._wifi_last_other_heard,
            "ssid_states": {
                name: {
                    "first_missing": state.first_missing,
                    "down_at": state.down_at,
                    "consecutive_missing_scans": state.missing_scans,
                    "confirmation_pending": state.first_missing is not None,
                    "last_device_report": state.last_word,
                }
                for name, state in self._wifi_ssids.items()
            },
            "down_since": (
                dt_util.utc_from_timestamp(self._wifi_scan_down_at).isoformat()
                if self._wifi_scan_down_at is not None
                else None
            ),
        }

