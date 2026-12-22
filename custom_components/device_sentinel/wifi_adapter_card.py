# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/wifi_adapter_card.py, Version: 0.32.6 (2026-12-22)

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
CASE_NO_NETWORK = "no_network"
CASE_NO_ADAPTER = "no_adapter"
CARD_CASES = (CASE_OFF, CASE_NOT_CONNECTED, CASE_NO_NETWORK, CASE_NO_ADAPTER)

# The interfaces are asked again at most this often: the dashboard
# reads the card at every refresh.
ADAPTER_CARD_SECONDS = 30.0

# The longest the Supervisor is waited on: the reports and the midnight
# fold read the card first, and must never wait on a Supervisor that
# hangs, as one can while it updates itself.
ADAPTER_CARD_TIMEOUT = 10.0

ADAPTER_WIKI = f"{WIKI_LINK_WIFI}#no-wi-fi-adapter"


def adapter_case(
    interfaces: list[dict[str, Any]] | None, networks_chosen: bool, scan_heard: bool | None = True,
) -> tuple[str | None, str | None]:
    """The card's case and the adapter it names, from the host's
    interfaces. None where there is nothing to ask: no Supervisor or
    no answer from it (said nowhere, since nothing is known), or an
    adapter in use with a network chosen (rule DASH-23).

    Not set up comes first (the Supervisor's "enabled" False: the
    adapter is not connected to a network, saved or not). One that hears
    networks all the same is in use (rule UP-12), so it is asked about
    only while its scan names none, and asked for a network where none
    is chosen. The network the server is joined to going down reads the
    same way, and must not ask to set the adapter up. scan_heard None is
    not yet known, after a restart: nothing is asked then. An adapter
    set up but joined to no network, with networks chosen, is asked
    about only while the scan cannot be trusted (scan_heard False)."""
    if interfaces is None:
        return None, None
    wireless = [row for row in interfaces if isinstance(row, dict) and row.get("type") == "wireless"]
    if not wireless:
        return CASE_NO_ADAPTER, None
    adapter = pick_adapter(wireless) or wireless[0]
    name = adapter.get("interface") if isinstance(adapter.get("interface"), str) else None
    # Only a plain False reads as not set up: a field the Supervisor leaves out
    # says nothing (rule REC-02).
    if adapter.get("enabled") is False:
        if scan_heard is None:
            # Not yet known, after a restart: nothing is asked.
            return None, name
        if scan_heard:
            return (None, name) if networks_chosen else (CASE_NO_NETWORK, name)
        return CASE_OFF, name
    if networks_chosen:
        if adapter.get("connected") is not True and scan_heard is False:
            return CASE_NOT_CONNECTED, name
        return None, name
    if adapter.get("connected") is not True:
        return CASE_NOT_CONNECTED, name
    return CASE_NO_NETWORK, name


class WifiAdapterCardMixin:
    """The Networks tab's question about the server's Wi-Fi adapter."""

    _adapter_card_read_at: float | None = None
    _adapter_card_seen: dict[str, Any] | None = None

    def _adapter_card_record(self) -> dict[str, Any]:
        """The kept answer: the case a person said No to, and when."""
        record = self.data.get(DATA_WIFI_ADAPTER_CARD)  # type: ignore[attr-defined]
        return record if isinstance(record, dict) else {}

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
        chosen = bool(getattr(self, "wifi_networks", None))
        if chosen:
            unknown = getattr(self, "_wifi_scan_interface", None) is None and getattr(
                self, "_wifi_unusable_since", None) is None
            heard = bool(getattr(self, "wifi_scan_configured", True))
        else:
            # With no network chosen, the hourly channel scan is the proof.
            air = getattr(self, "_air_why", "not_yet")
            unknown = air == "not_yet"
            heard = air == "ok"
        case, name = adapter_case(interfaces, chosen, None if unknown else heard)
        record = self._adapter_card_record()
        if case is None and record and not unknown:
            # The adapter is in use: the No is answered, and a later stop
            # asks again (rule DASH-23).
            self.data.pop(DATA_WIFI_ADAPTER_CARD, None)  # type: ignore[attr-defined]
            self._mark_changed()  # type: ignore[attr-defined]
            record = {}
        self._adapter_card_seen = {"case": case, "adapter": name, "declined": bool(record.get("no_at"))} if case else None
        return self._adapter_card_view()

    def _adapter_card_view(self) -> dict[str, Any] | None:
        seen = self._adapter_card_seen
        if not seen or not seen.get("case"):
            return None
        return {**seen, "wiki": ADAPTER_WIKI}

    def adapter_card_no(self) -> bool:
        """A person's No: the card folds to one line and the tab's count
        goes, until the adapter is put to use (rule DASH-23). False when
        the card is not asking."""
        seen = self._adapter_card_seen
        if not seen or not seen.get("case"):
            return False
        self.data[DATA_WIFI_ADAPTER_CARD] = {  # type: ignore[attr-defined]
            "case": seen["case"], "no_at": dt_util.utcnow().isoformat(),
        }
        self._adapter_card_seen = {**seen, "declined": True}
        self._mark_changed()  # type: ignore[attr-defined]
        return True
