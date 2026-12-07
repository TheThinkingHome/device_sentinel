# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: wifi.py, Version: 0.30.23 (2026-12-06)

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
fifty nine, and both from none at all. A router reboot takes about
thirty seconds, so the confirmation delay defaults to sixty, twice
that.

Each SSID must be missing in consecutive usable scans for at least the
confirmation delay. A confirmed outage is dated from its first usable
absence, not from when the delay expired.

Absent everywhere it cannot work: no Supervisor, no wireless adapter,
or no networks chosen, and this file does nothing at all. On such a
system `router_ties.py` keeps its own trigger (rule UP-12).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.hassio import is_hassio
from homeassistant.util import dt as dt_util

from .const import (
    CONF_WIFI_CONFIRM_MODE,
    CONF_WIFI_CONFIRM_SECONDS,
    CONF_WIFI_MIN_MISSES,
    CONF_WIFI_MIN_UNAVAILABLE,
    CONF_WIFI_NETWORKS,
    CONF_WIFI_SSID_DEVICES,
    DEFAULT_WIFI_CONFIRM_SECONDS,
    DEFAULT_WIFI_MIN_MISSES,
    DEFAULT_WIFI_MIN_UNAVAILABLE,
    LOGGER,
    WIFI_CONFIRM_MODES,
    WIFI_CONFIRM_SSID,
    WIFI_CONFIRM_WHEN_AVAILABLE,
    WIFI_SCAN_SECONDS,
)


def wifi_ssid_devices(options: Mapping[str, Any]) -> dict[str, list[str]]:
    """Explicit, per-network device picks. Never infer membership from a router."""
    selected = options.get(CONF_WIFI_SSID_DEVICES)
    if not isinstance(selected, dict):
        return {}
    return {
        name: list(dict.fromkeys(device for device in devices if isinstance(device, str) and device))
        for name, devices in selected.items()
        if isinstance(name, str) and name and isinstance(devices, list)
    }


def wifi_confirm_mode(options: Mapping[str, Any]) -> str:
    mode = options.get(CONF_WIFI_CONFIRM_MODE)
    return mode if mode in WIFI_CONFIRM_MODES else WIFI_CONFIRM_SSID


def wifi_minimum(value: Any, default: int) -> int:
    """Use the default for invalid values found in imported options."""
    if type(value) in (int, float) and 1 <= value <= 100 and value == int(value):
        return int(value)
    return default


@dataclass(slots=True)
class WifiSSIDState:
    """Radio evidence for one name, never shared with another name."""

    first_missing: float | None = None
    misses: int = 0
    last_seen: float | None = None
    down_at: float | None = None
    available_before: dict[str, float] = field(default_factory=dict)
    reliable_devices: int = 0
    unavailable_devices: int = 0
    reason: str = "not_observed"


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

    # ------------------------------------------------------- settings

    @property
    def wifi_networks(self) -> list[str]:
        """The network names being watched, as chosen."""
        chosen = self.entry.options.get(CONF_WIFI_NETWORKS) or []
        return [name for name in chosen if isinstance(name, str) and name]

    @property
    def wifi_confirm_seconds(self) -> float:
        return float(
            self.entry.options.get(
                CONF_WIFI_CONFIRM_SECONDS, DEFAULT_WIFI_CONFIRM_SECONDS
            )
        )

    @property
    def wifi_min_misses(self) -> int:
        return wifi_minimum(self.entry.options.get(CONF_WIFI_MIN_MISSES), DEFAULT_WIFI_MIN_MISSES)

    @property
    def wifi_min_unavailable(self) -> int:
        return wifi_minimum(
            self.entry.options.get(CONF_WIFI_MIN_UNAVAILABLE), DEFAULT_WIFI_MIN_UNAVAILABLE
        )

    @property
    def wifi_scan_configured(self) -> bool:
        """Whether this house can detect an outage from its own radio.

        A network was chosen and an interface was found. Where this is
        false the scan does nothing and the router ties keep their own
        trigger.
        """
        return bool(self.wifi_networks and self._wifi_scan_interface)

    async def async_check_unused_adapter(self) -> None:
        """Note a wireless adapter that no chosen network puts to use.

        Asked before each report is written, because the brief is
        composed in the executor and the Supervisor answers on the
        loop. Only where no network is chosen: once one is, the sweep
        finds the adapter itself and the question has been answered.
        Held in memory, since the adapter is read again at every
        write (rule REC-02).
        """
        self._wifi_adapter_unused = None
        self._wifi_adapter_off = False
        if self.wifi_networks:
            return
        adapter = pick_adapter(await wireless_interfaces(self.hass))
        if adapter is not None:
            self._wifi_adapter_unused = adapter.get("interface") or "wireless"
            # The Supervisor says whether the interface is switched on.
            # Only a plain False reads as off: a field it leaves out
            # says nothing (rule REC-02).
            self._wifi_adapter_off = adapter.get("enabled") is False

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

    def _wifi_reset_candidate(self, name: str, state: WifiSSIDState, reason: str) -> None:
        if state.down_at is not None:
            return
        if state.misses:
            LOGGER.debug("device_sentinel: Wi-Fi %r reset %d misses: %s", name, state.misses, reason)
        state.first_missing = None
        state.misses = state.reliable_devices = state.unavailable_devices = 0
        state.reason = reason

    def _wifi_interrupt_candidates(self, reason: str) -> None:
        self._wifi_empty_since = None
        for name, state in self._wifi_ssids.items():
            self._wifi_reset_candidate(name, state, reason)
            # Keep only presence baselines, not readings from the interrupted run.
            state.available_before = {
                device: stamp for device, stamp in state.available_before.items()
                if stamp == state.last_seen
            }

    def _wifi_confirmed_ssids(self) -> dict[str, float]:
        return {name: state.down_at for name, state in self._wifi_ssids.items()
                if state.down_at is not None}

    def _wifi_restore_confirmed_ssids(self, confirmed: dict[str, float]) -> None:
        for name, since in confirmed.items():
            self._wifi_ssids[name] = WifiSSIDState(down_at=since, reason="resumed")

    def _wifi_forget_confirmed_ssids(self) -> None:
        for name in self._wifi_confirmed_ssids():
            del self._wifi_ssids[name]

    async def async_sweep_wifi(self, _now=None) -> None:
        """Ask the radio what it can hear, and judge it.

        One sweep per WIFI_SCAN_SECONDS. Where nothing is configured
        this returns on its first line, so a house without a wireless
        adapter pays a dictionary lookup a minute.
        """
        chosen = self.wifi_networks
        mode = wifi_confirm_mode(self.entry.options)
        associations = wifi_ssid_devices(self.entry.options) if mode != WIFI_CONFIRM_SSID else {}
        settings = (set(chosen), mode, self.wifi_confirm_seconds, self.wifi_min_misses,
                    self.wifi_min_unavailable, associations)
        legacy_down = self._wifi_scan_down_at is not None and not self._wifi_confirmed_ssids()
        if settings != self._wifi_scan_settings:
            self._wifi_interrupt_candidates("settings_changed")
            for name in set(self._wifi_ssids) - set(chosen):
                del self._wifi_ssids[name]
            for state in self._wifi_ssids.values():
                state.available_before.clear()
            self._wifi_scan_settings = settings
            if self._wifi_scan_down_at is not None and not self._wifi_confirmed_ssids() and (
                not legacy_down or not chosen
            ):
                self._wifi_scan_restore(dt_util.utcnow().timestamp(), "confirmed SSIDs no longer watched")
        if not chosen:
            self._wifi_scan_result = "not_configured"
            return
        if self._wifi_scan_interface is None:
            adapter = pick_adapter(await wireless_interfaces(self.hass))
            if adapter is None:
                self._wifi_scan_result = "no_adapter"
                return
            self._wifi_scan_interface = adapter.get("interface")
            if self._wifi_scan_interface is None:
                return

        points = await scan_networks(self.hass, self._wifi_scan_interface)
        now = dt_util.utcnow().timestamp()
        if points is None or any(
            not isinstance(point, dict) or not isinstance(point.get("ssid"), str)
            for point in points
        ):
            self._wifi_scan_result = "error"
            self._wifi_interrupt_candidates("scan_error")
            LOGGER.debug("device_sentinel: Wi-Fi scan invalid; absence runs interrupted")
            return
        first, observations = now, 1
        if not points:
            if self._wifi_empty_since is None:
                self._wifi_empty_since = now
                self._wifi_scan_result = "empty_unverified"
                LOGGER.debug("device_sentinel: Wi-Fi scan empty, waiting for another empty scan")
                return
            if self._wifi_scan_result == "empty_unverified":
                # The pair validates the first empty scan retroactively.
                first, observations = self._wifi_empty_since, 2
            self._wifi_scan_result = "empty_validated"
        else:
            if self._wifi_scan_result == "empty_unverified":
                self._wifi_interrupt_candidates("isolated_empty_scan")
            self._wifi_empty_since = None
            self._wifi_scan_result = "valid"

        # Share the validated result with the radio chart (rule SIG-19).
        note_air = getattr(self, "_note_air", None)
        if callable(note_air):
            note_air(points, now)
        heard = self._wifi_heard = {point["ssid"] for point in points if point["ssid"]}
        missing = set(chosen) - heard
        LOGGER.debug("device_sentinel: Wi-Fi scan %s; heard=%r missing=%r",
                     self._wifi_scan_result, sorted(heard), sorted(missing))

        readings = {
            device: self._wifi_device_availability(device, now)
            for device in {device for name in chosen for device in associations.get(name, ())}
        }
        for name in dict.fromkeys(chosen):
            state = self._wifi_ssids.setdefault(name, WifiSSIDState())
            devices = associations.get(name, ())
            if name in heard:
                if state.down_at is not None:
                    LOGGER.debug("device_sentinel: Wi-Fi %r restored: SSID heard again", name)
                elif state.first_missing is not None:
                    LOGGER.debug("device_sentinel: %s heard again after %ds, no outage",
                                 name, int(max(0, now - state.first_missing)))
                state.down_at = None
                self._wifi_reset_candidate(name, state, "heard")
                state.last_seen = now
                state.available_before = {
                    device: now for device in devices if readings[device][0] is True
                }
            elif state.down_at is None and not legacy_down:
                self._wifi_judge_ssid(name, state, first, now, observations, mode, devices, readings)

        confirmed = self._wifi_confirmed_ssids()
        if self._wifi_scan_down_at is None and confirmed:
            self._wifi_scan_declare(min(confirmed.values()), sorted(confirmed))
        elif self._wifi_scan_down_at is not None and not confirmed and (not legacy_down or not missing):
            self._wifi_scan_restore(now, "every confirmed SSID heard again" if not legacy_down
                                    else "all chosen SSIDs heard again (legacy outage)")

    def _wifi_judge_ssid(self, name, state, first, now, observations, mode, devices, readings) -> None:
        if state.first_missing is None:
            state.first_missing = first
            state.available_before = {
                device: stamp for device, stamp in state.available_before.items()
                if 0 <= first - stamp <= 2 * WIFI_SCAN_SECONDS
            }
            LOGGER.debug("device_sentinel: %s not heard, holding %ds before reporting",
                         name, int(self.wifi_confirm_seconds))
        state.misses += observations
        elapsed = max(0, now - state.first_missing)

        reliable = unavailable = 0
        for device in devices:
            available, down_since = readings[device]
            if available is True:
                state.available_before[device] = now
                reliable += 1
            elif available is False and device in state.available_before and (
                down_since is not None and down_since >= state.first_missing
                and down_since > state.available_before[device]
            ):
                reliable += 1
                unavailable += 1
            else:
                state.available_before.pop(device, None)
        state.reliable_devices, state.unavailable_devices = reliable, unavailable
        if elapsed < self.wifi_confirm_seconds or state.misses < self.wifi_min_misses:
            state.reason = "waiting_for_scans_and_delay"
        elif mode == WIFI_CONFIRM_SSID:
            state.reason = "confirmed_by_scans"
        elif unavailable >= self.wifi_min_unavailable:
            state.reason = "confirmed_by_scans_and_devices"
        elif reliable < self.wifi_min_unavailable:
            state.reason = ("confirmed_by_scans_insufficient_device_data"
                            if mode == WIFI_CONFIRM_WHEN_AVAILABLE else "insufficient_device_data")
        else:
            state.reason = "not_enough_unavailable_devices"
        if state.reason.startswith("confirmed_"):
            state.down_at = state.first_missing
        LOGGER.debug(
            "device_sentinel: Wi-Fi %r: %d/%d misses, %.0f/%.0fs, "
            "%d unavailable/%d reliable device(s), need %d: %s",
            name, state.misses, self.wifi_min_misses, elapsed, self.wifi_confirm_seconds,
            unavailable, reliable, self.wifi_min_unavailable, state.reason,
        )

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
        return {
            "configured": self.wifi_scan_configured,
            "interface": self._wifi_scan_interface,
            "networks": self.wifi_networks,
            "heard": sorted(self._wifi_heard),
            "missing": self.wifi_missing_networks,
            "confirm_seconds": self.wifi_confirm_seconds,
            "gone_at": min((state.first_missing for state in self._wifi_ssids.values()
                            if state.first_missing is not None), default=None),
            "scan_result": self._wifi_scan_result,
            "minimum_consecutive_misses": self.wifi_min_misses,
            "confirmation_mode": wifi_confirm_mode(self.entry.options),
            "minimum_unavailable_devices": self.wifi_min_unavailable,
            "ssid_states": {
                name: {
                    "first_missing": state.first_missing,
                    "consecutive_misses": state.misses,
                    "last_seen": state.last_seen,
                    "down_at": state.down_at,
                    "reliable_devices": state.reliable_devices,
                    "unavailable_devices": state.unavailable_devices,
                    "reason": state.reason,
                }
                for name, state in self._wifi_ssids.items()
            },
            "down_since": (
                dt_util.utc_from_timestamp(self._wifi_scan_down_at).isoformat()
                if self._wifi_scan_down_at is not None
                else None
            ),
        }

