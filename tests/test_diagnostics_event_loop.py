# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: tests/test_diagnostics_event_loop.py, Version: 0.30.21 (2026-12-04)

"""The diagnostics download and Home Assistant's event loop (rule STOR-21).

Taking the addresses and the names out of a download is pure work over
a finished payload. On a reference house it held the event loop for
about 0.7 s on a small server, so no automation, state change or screen
could move while it ran. It runs in a worker thread, on a copy taken on
the loop, and reads the registries only through a copy taken there too.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar

from custom_components.device_sentinel import diagnostics
from custom_components.device_sentinel.diagnostics import async_get_config_entry_diagnostics

from tests.helpers import register_device, setup_entry


async def test_addresses_and_names_are_taken_out_off_the_loop(hass: HomeAssistant, monkeypatch):
    loop_thread = threading.get_ident()
    ran: dict[str, int] = {}
    for name in ("_redact_addresses", "hide_names"):
        real = getattr(diagnostics, name)

        def spy(*args, _real=real, _name=name, **kwargs):
            ran[_name] = threading.get_ident()
            return _real(*args, **kwargs)

        monkeypatch.setattr(diagnostics, name, spy)
    register_device(hass, "plug", "Kitchen Plug")
    entry = await setup_entry(hass)
    await async_get_config_entry_diagnostics(hass, entry)
    assert set(ran) == {"_redact_addresses", "hide_names"}
    assert loop_thread not in ran.values(), "the loop was held for the work"


async def test_the_loop_moves_while_a_large_download_is_cleaned(hass: HomeAssistant, monkeypatch):
    """A slow clean-up must not stop a callback the loop was asked to run."""
    real = diagnostics._redact_addresses

    def slow(*args, **kwargs):
        time.sleep(0.3)
        return real(*args, **kwargs)

    monkeypatch.setattr(diagnostics, "_redact_addresses", slow)
    register_device(hass, "plug", "Kitchen Plug")
    entry = await setup_entry(hass)
    loop = asyncio.get_running_loop()
    worst = [0.0]
    pending: list[asyncio.TimerHandle] = []

    def tick(at: float) -> None:
        worst[0] = max(worst[0], time.perf_counter() - at)
        pending[:] = [loop.call_later(0.01, tick, time.perf_counter() + 0.01)]

    pending.append(loop.call_later(0.01, tick, time.perf_counter() + 0.01))
    try:
        await async_get_config_entry_diagnostics(hass, entry)
    finally:
        # The probe leaves no timer behind for the next test.
        for handle in pending:
            handle.cancel()
    assert worst[0] < 0.2, f"the loop was held for {worst[0]:.2f} s"


async def test_a_name_still_hidden_and_an_area_still_found_from_the_copy(hass: HomeAssistant, monkeypatch):
    area = ar.async_get(hass).async_create("Guest Room")
    device, _ = register_device(hass, "door", "Door Guest Room")
    from homeassistant.helpers import device_registry as dr

    dr.async_get(hass).async_update_device(device.id, area_id=area.id)
    entry = await setup_entry(hass)
    entry.runtime_data._rebuild_registry_view()
    monkeypatch.setattr(diagnostics, "names_shared", lambda _entry: False)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
    assert "Door Guest Room" not in text
    assert "Guest Room" not in text
