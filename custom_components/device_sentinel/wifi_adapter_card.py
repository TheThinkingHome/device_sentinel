# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/wifi_adapter_card.py, Version: 0.32.7 (2026-12-23)

"""The Wi-Fi adapter card at the top of the Networks tab (rule DASH-23).

Without a Wi-Fi adapter it can listen with, Device Sentinel judges a
Wi-Fi outage from devices leaving the router, and a power cut then
reads as the Wi-Fi going down (Walter MacVane's house, its adapter
not connected to a network). So the Networks tab asks, as Battery
Trends asks about a battery: set the adapter up, connect it, choose a
network, or add one. No folds the card for good; it opens again only
once the adapter has been put to use and later stops being used.
"""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.util import dt as dt_util

from .const import DATA_WIFI_ADAPTER_CARD, LOGGER, WIKI_LINK_WIFI
from .wifi import pick_adapter, read_interfaces_why

# What the card asks, by what the server has (rule DASH-23).
CASE_OFF = "off"
CASE_NOT_CONNECTED = "not_connected"
CASE_UNCONNECTED = "unconnected"
CASE_NO_NETWORK = "no_network"
CASE_NO_ADAPTER = "no_adapter"
CASE_OTHER_NETWORK = "other_network"

# The question each case asks, in the order they are asked. A No answers
# its own question and no other.
QUESTIONS = {
    CASE_NO_ADAPTER: "adapter",
    CASE_OFF: "connect",
    CASE_NOT_CONNECTED: "connect",
    CASE_UNCONNECTED: "connect",
    CASE_NO_NETWORK: "choose",
    CASE_OTHER_NETWORK: "match",
}
CARD_CASES = tuple(QUESTIONS)

# An adapter that hears without a connection, on a house with its
# networks chosen, is asked about only once it has been without one this
# long: a router's restart takes the connection for a minute or two.
UNCONNECTED_ASK_SECONDS = 3600.0

# The interfaces are asked again at most this often: the dashboard
# reads the card at every refresh.
ADAPTER_CARD_SECONDS = 30.0

# The longest the Supervisor is waited on: the reports and the midnight
# fold read the card first, and must never wait on a Supervisor that
# hangs, as one can while it updates itself.
ADAPTER_CARD_TIMEOUT = 10.0

ADAPTER_WIKI = f"{WIKI_LINK_WIFI}#no-wi-fi-adapter"


def adapter_cases(
    interfaces: list[dict[str, Any]] | None, chosen: list[str], scan_heard: bool | None = True,
    long_unconnected: bool = False,
) -> tuple[list[str], str | None]:
    """The questions to ask, first to last, and the adapter they name,
    from the host's interfaces (rule DASH-23). None where there is
    nothing to ask: no Supervisor or no answer from it (said nowhere,
    since nothing is known), or an adapter connected to a chosen network.

    Connecting comes before choosing. An adapter that is not connected
    can hear networks all the same and is in use (rule UP-12), so the
    words differ by whether its scan names any, and with networks chosen
    it is asked about only once it has been without a connection for
    long: its own network going down reads the same way. scan_heard None
    is not yet known, after a restart: nothing is asked of it then."""
    if interfaces is None:
        return [], None
    wireless = [row for row in interfaces if isinstance(row, dict) and row.get("type") == "wireless"]
    if not wireless:
        return [CASE_NO_ADAPTER], None
    adapter = pick_adapter(wireless) or wireless[0]
    name = adapter.get("interface") if isinstance(adapter.get("interface"), str) else None
    # Only a plain False reads as not connected: a field the Supervisor
    # leaves out says nothing (rule REC-02).
    if adapter.get("connected") is True or (adapter.get("connected") is None and adapter.get("enabled") is not False):
        if not chosen:
            return [CASE_NO_NETWORK], name
        joined = joined_network(interfaces, name)
        return ([CASE_OTHER_NETWORK] if joined is not None and joined not in chosen else []), name
    if scan_heard is None:
        return [], name
    if not scan_heard:
        return [CASE_OFF if adapter.get("enabled") is False else CASE_NOT_CONNECTED], name
    if not chosen:
        return [CASE_UNCONNECTED, CASE_NO_NETWORK], name
    return ([CASE_UNCONNECTED] if long_unconnected else []), name


def joined_network(interfaces: list[dict[str, Any]] | None, name: str | None) -> str | None:
    """The network the named adapter is connected to, or None where it
    is not connected or the Supervisor does not say."""
    for row in interfaces or []:
        if not isinstance(row, dict) or row.get("type") != "wireless" or row.get("interface") != name:
            continue
        wifi = row.get("wifi")
        ssid = wifi.get("ssid") if isinstance(wifi, dict) and row.get("connected") is True else None
        return ssid if isinstance(ssid, str) and ssid else None
    return None


CONNECTION_TYPES = {"wireless": "Wi-Fi", "ethernet": "Wired", "vlan": "VLAN"}


def server_connections(interfaces: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Each network adapter of the server for the Wi-Fi page: its name,
    what kind it is, what it is connected to, its signal and its address
    (rule DASH-17). For the dashboard alone: no download has it."""
    found = []
    for row in interfaces or []:
        name = row.get("interface") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name:
            continue
        connected = row.get("connected") is True
        wifi = row.get("wifi") if isinstance(row.get("wifi"), dict) else {}
        signal = wifi.get("signal")
        held = row.get("ipv4") if isinstance(row.get("ipv4"), dict) else {}
        addresses = held.get("address") if isinstance(held.get("address"), (list, tuple)) else []
        kind = row.get("type")
        found.append({
            "adapter": name,
            "type": CONNECTION_TYPES.get(kind, "Other") if isinstance(kind, str) else "Other",
            "connected": connected,
            "network": joined_network([row], name),
            "signal": signal if connected and isinstance(signal, int) and not isinstance(signal, bool)
            and 0 <= signal <= 100 else None,
            "addresses": [str(address).split("/")[0] for address in addresses if address] if connected else [],
        })
    return found


class WifiAdapterCardMixin:
    """The Networks tab's question about the server's Wi-Fi adapter."""

    _adapter_card_read_at: float | None = None
    _adapter_card_seen: dict[str, Any] | None = None

    # Since when each sweep has found the adapter without a connection.
    _wifi_unconnected_since: float | None = None

    def _adapter_card_noes(self) -> dict[str, str]:
        """The questions a person said No to, and when. A record
        without its list has the last case alone."""
        record = self.data.get(DATA_WIFI_ADAPTER_CARD)  # type: ignore[attr-defined]
        if not isinstance(record, dict):
            return {}
        noes = record.get("noes")
        if isinstance(noes, dict):
            return {key: at for key, at in noes.items() if key in QUESTIONS.values() and isinstance(at, str)}
        case, at = record.get("case"), record.get("no_at")
        return {QUESTIONS[case]: at} if isinstance(case, str) and case in QUESTIONS and isinstance(at, str) else {}

    @property
    def adapter_card_open(self) -> bool:
        """Whether the card was last seen asking and not answered No:
        the Networks tab's count and the new-install step read it
        (rules DASH-23, REC-16)."""
        seen = self._adapter_card_seen
        return bool(seen and seen.get("case") and not seen.get("declined"))

    async def async_adapter_card(self, now: float | None = None) -> dict[str, Any] | None:
        """The card for the Networks tab, or None where there is nothing
        to ask (rule DASH-23). Read from the Supervisor, at most every
        ADAPTER_CARD_SECONDS."""
        now = dt_util.utcnow().timestamp() if now is None else now
        if self._adapter_card_read_at is not None and now - self._adapter_card_read_at < ADAPTER_CARD_SECONDS:
            return self._adapter_card_view()
        self._adapter_card_read_at = now
        try:
            async with asyncio.timeout(ADAPTER_CARD_TIMEOUT):
                interfaces, _why = await read_interfaces_why(self.hass)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the tab still shows without it
            LOGGER.debug("device_sentinel: adapter card not read: %s", err)
            return self._adapter_card_view()
        if interfaces is None:
            # No Supervisor, or no answer: nothing is known, so nothing is
            # asked, and a No already given is kept.
            self._adapter_card_seen = None
            return None
        # Before the first sweep the scan is unknown, not deaf: an adapter
        # is not asked about in the minute after a restart, and a No
        # already given is kept.
        chosen = [str(ssid) for ssid in getattr(self, "wifi_networks", None) or ()]
        if chosen:
            unknown = getattr(self, "_wifi_scan_interface", None) is None and getattr(
                self, "_wifi_unusable_since", None) is None
            heard = bool(getattr(self, "wifi_scan_configured", True))
        else:
            # With no network chosen, the hourly channel scan is the proof.
            air = getattr(self, "_air_why", "not_yet")
            unknown = air == "not_yet"
            heard = air == "ok"
        since = self._wifi_unconnected_since
        cases, name = adapter_cases(interfaces, chosen, None if unknown else heard,
                                    since is not None and now - since >= UNCONNECTED_ASK_SECONDS)
        joined = joined_network(interfaces, name)
        # What ends each No: the thing asked for being done. A later stop
        # asks again. An adapter off its network for a minute ends none.
        ended = set()
        if cases != [CASE_NO_ADAPTER]:
            ended.add("adapter")
        if joined is not None:
            ended.add("connect")
        if chosen:
            ended.add("choose")
        if joined is not None and joined in chosen:
            ended.add("match")
        noes = self._adapter_card_noes()
        kept = {key: at for key, at in noes.items() if key not in ended}
        if kept != noes:
            self._keep_adapter_card_noes(kept)
        # The first question not answered No, else the first, folded.
        case = next((c for c in cases if QUESTIONS[c] not in kept), cases[0] if cases else None)
        self._adapter_card_seen = {
            "case": case, "adapter": name, "declined": QUESTIONS[case] in kept,
            # Which of the two setup steps this is, on a house with no
            # network chosen yet, so the second question is expected.
            "step": None if chosen else {"connect": 1, "choose": 2}.get(QUESTIONS[case]),
        } if case else None
        if case == CASE_OTHER_NETWORK and self._adapter_card_seen is not None:
            self._adapter_card_seen.update(joined=joined, chosen=chosen)
        return self._adapter_card_view()

    def _keep_adapter_card_noes(self, noes: dict[str, str], case: str | None = None) -> None:
        """Keep the Noes, with the last case and time beside them, which
        an earlier release reads after a downgrade."""
        if noes:
            last = max(noes, key=lambda key: noes[key])
            self.data[DATA_WIFI_ADAPTER_CARD] = {  # type: ignore[attr-defined]
                "case": case or next(c for c in CARD_CASES if QUESTIONS[c] == last),
                "no_at": noes[last], "noes": dict(noes),
            }
        else:
            self.data.pop(DATA_WIFI_ADAPTER_CARD, None)  # type: ignore[attr-defined]
        self._mark_changed()  # type: ignore[attr-defined]

    async def async_server_connections(self) -> list[dict[str, Any]]:
        """The server's network adapters, read from the Supervisor when
        the Wi-Fi page is opened; none where it does not answer."""
        try:
            async with asyncio.timeout(ADAPTER_CARD_TIMEOUT):
                interfaces, _why = await read_interfaces_why(self.hass)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the page still shows without it
            LOGGER.debug("device_sentinel: the server's connections were not read: %s", err)
            return []
        return server_connections(interfaces)

    def _adapter_card_view(self) -> dict[str, Any] | None:
        seen = self._adapter_card_seen
        if not seen or not seen.get("case"):
            return None
        return {**seen, "wiki": ADAPTER_WIKI}

    def adapter_card_no(self) -> bool:
        """A person's No to the question now asked: it folds to one line,
        unless another is left to ask (rule DASH-23). False when the card
        is not asking."""
        seen = self._adapter_card_seen
        if not seen or not seen.get("case"):
            return False
        noes = {**self._adapter_card_noes(), QUESTIONS[seen["case"]]: dt_util.utcnow().isoformat()}
        self._keep_adapter_card_noes(noes, seen["case"])
        self._adapter_card_seen = {**seen, "declined": True}
        # Read again at the next look: another question may be waiting.
        self._adapter_card_read_at = None
        return True
