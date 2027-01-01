# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_times.py, Version: 0.33.15 (2027-01-01)

"""How fast each device carries out a command (rules SIG-22 to SIG-26).

A command is followed from the moment Home Assistant sends it to the
moment the device reports the value it was asked for. On Zigbee2MQTT
and Tasmota the command is also heard leaving Home Assistant, as the
message the broker hands back, so the network's part is known on its
own.

Only the networks a house has proven are timed and counted (rule
SIG-27). The others in the list are followed only for the Response
Times study, which keeps each command's steps for the diagnostics
download and counts nothing (rule STACK-24).

Each command to each entity ends in one of four ways: confirmed, no
response within the limit, failed, or superseded by a newer command to
the same entity. Each ends with one `device_sentinel_response` event on
the bus, carrying the times rather than a duration, so another
integration can do its own arithmetic.

Each device keeps the day's figures and one row per day. Its normal is
the median of the daily figures; a command well over it is slow.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from functools import partial
from typing import Any

from homeassistant.const import ATTR_ENTITY_ID, ENTITY_MATCH_ALL
from homeassistant.core import Event, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MEASURE_RESPONSE,
    DATA_DEVICES,
    DATA_RESPONSE_OLDER,
    DEFAULT_MEASURE_RESPONSE,
    DEV_RESPONSE,
    EVENT_RESPONSE,
    LOGGER,
    RESPONSE_CONFIRMED,
    RESPONSE_CONTEXT_SECONDS,
    RESPONSE_LIMIT_BATTERY_SECONDS,
    RESPONSE_HELP_LINK,
    RESPONSE_LIMIT_SECONDS,
    RESPONSE_NETWORKS,
    RESPONSE_NO_RESPONSE,
    RESPONSE_NOTE_NOT_BUILT,
    RESPONSE_NOTE_NOT_PROVEN,
    RESPONSE_PROVEN,
    RESPONSE_SET_WINDOW_SECONDS,
    RESPONSE_SKIP_ASSUMED,
    RESPONSE_SKIP_AT_ONCE,
    RESPONSE_SKIP_DISABLED,
    RESPONSE_SKIP_NO_BRIDGE,
    RESPONSE_SKIP_NOT_LISTED,
    RESPONSE_SKIP_NOT_WATCHED,
    RESPONSE_SKIP_SLEEPING,
    RESPONSE_SKIP_UNCHANGED,
    RESPONSE_SLOW_EXTRA_MS,
    RESPONSE_SLOW_FACTOR,
    RESPONSE_SUPERSEDED,
)
from .psquare import psquare_feed, psquare_new, psquare_read
from .response_days import (
    OLDER_DAY,
    ROW_COMMANDS,
    ROW_CONFIRMED,
    ROW_DAY,
    ROW_MAX,
    ROW_NONE,
    ROW_SLOW,
    ROW_USUAL,
    block_ok,
    fold_block,
    learning_progress,
    is_slow,
    new_block,
    older_ok,
    slow_day,
    usual_ms,
)
from .matter_mesh import node_of
from .power_source import KIND_BATTERY
from .response_networks import (
    TASMOTA,
    ZWAVE,
    at_once,
    device_answer,
    mac_key,
    note_kind,
    tasmota_command,
    tasmota_command_base,
    tasmota_entity_relay,
    tasmota_relay,
    zwave_sleeps,
)
from .response_study import want_attributes
from .response_wants import SERVICES, answered, want_for
from .stack_z2m import Z2MBridgeReader, device_key
from .stack_zwave import is_node_status

# The set topics heard: a name of up to three levels, with or without an
# endpoint. Commands come only from Home Assistant's own discovery
# topics, so set/<attribute> is never heard.
_SET_PATTERNS = ("+/set", "+/+/set", "+/+/+/set", "+/+/+/+/set")
_SET_LEAF = "/set"
# A gang's endpoint is a short word: left, l1, center.
_ENDPOINT_LONGEST = 32
# Where Tasmota devices announce themselves, unless its entry says
# otherwise.
_TASMOTA_DISCOVERY = "tasmota/discovery"
# The most Tasmota devices whose command topics are heard.
_TASMOTA_MOST = 256
# A command that asked for what the device was already doing is tied to a
# failure Zigbee2MQTT writes this soon after it: it gives a device ten
# seconds, and a full queue a little longer. This many are held for each.
NEEDLESS_SECONDS = 30.0
_UNCHANGED_KEPT = 10


def _stamp(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    return dt_util.as_local(moment).isoformat(timespec="microseconds")


def _ms(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() * 1000.0


class ResponseTimesMixin:
    """The coordinator's side of response times."""

    # ------------------------------------------------------------ setup

    def _resp_state(self) -> dict[str, Any]:
        if "_resp" not in self.__dict__:
            self._resp = {
                "pending": {},
                # When each device was last asked for what it was already
                # doing, by its address.
                "unchanged": {},
                "subscribed": {},
                "unsubs": [],
                "clock_marks": 0,
                "listening": False,
                # Tasmota: each announced device's command topic, by MAC,
                # and what is subscribed for each.
                "tasmota_found": {},
                "tasmota_discovery": {},
                "tasmota_subs": {},
            }
        return self._resp

    def response_enabled(self) -> bool:
        """Whether response times are measured (rule SIG-22)."""
        options = getattr(self.entry, "options", None) or {}  # type: ignore[attr-defined]
        return bool(options.get(CONF_MEASURE_RESPONSE, DEFAULT_MEASURE_RESPONSE))

    def response_wanted(self) -> bool:
        """Whether commands are followed at all: measured, or studied."""
        return self.response_enabled() or self.response_studying()  # type: ignore[attr-defined]

    @callback
    def response_start(self) -> None:
        """Listen for commands and for the states that answer them."""
        state = self._resp_state()
        if state["listening"] or not self.response_wanted():
            return
        state["listening"] = True
        hass = self.hass  # type: ignore[attr-defined]
        state["unsubs"].append(
            hass.bus.async_listen("call_service", self._resp_on_call, event_filter=self._resp_call_filter)
        )
        state["unsubs"].append(
            hass.bus.async_listen("state_changed", self._resp_on_state, event_filter=self._resp_state_filter)
        )

    @callback
    def response_stop(self) -> None:
        """Drop every listener and every command still waiting.

        A command waiting at a stop never gets an event: its answer may
        come while Home Assistant is down, and nothing would hear it.
        """
        state = self._resp_state()
        for unsub in state["unsubs"]:
            try:
                unsub()
            except Exception as err:  # noqa: BLE001 - never raise on teardown
                LOGGER.debug("Device Sentinel: response listener teardown: %s", err)
        state["unsubs"].clear()
        for unsubs in state["subscribed"].values():
            for unsub in unsubs:
                try:
                    unsub()
                except Exception as err:  # noqa: BLE001 - never raise on teardown
                    LOGGER.debug("Device Sentinel: set topic teardown: %s", err)
        state["subscribed"].clear()
        for key in ("tasmota_discovery", "tasmota_subs"):
            for unsubs in state[key].values():
                for unsub in unsubs:
                    try:
                        unsub()
                    except Exception as err:  # noqa: BLE001 - never raise on teardown
                        LOGGER.debug("Device Sentinel: Tasmota topic teardown: %s", err)
            state[key].clear()
        state["tasmota_found"].clear()
        for pending in state["pending"].values():
            timer = pending.get("timer")
            if timer is not None:
                timer()
        state["pending"].clear()
        state["listening"] = False

    def response_tick(self) -> None:
        """Hear each Zigbee2MQTT bridge's set topics once it is known.

        Bridges are found after the start, and more than one can run, so
        each is subscribed as it appears and dropped when it goes.
        """
        state = self._resp_state()
        if not state["listening"]:
            return
        bases = {
            reader._base
            for reader in getattr(self, "_bridge_readers", {}).values()
            if isinstance(reader, Z2MBridgeReader) and isinstance(reader._base, str) and reader._base
        }
        for base in list(state["subscribed"]):
            if base not in bases:
                for unsub in state["subscribed"].pop(base):
                    try:
                        unsub()
                    except Exception as err:  # noqa: BLE001 - never raise on teardown
                        LOGGER.debug("Device Sentinel: set topic teardown: %s", err)
        for base in bases - set(state["subscribed"]):
            state["subscribed"][base] = []
            self.hass.async_create_task(self._resp_subscribe(base))  # type: ignore[attr-defined]
        self._resp_tasmota_tick()

    async def _resp_subscribe(self, base: str) -> None:
        from homeassistant.components import mqtt

        state = self._resp_state()
        unsubs = state["subscribed"].get(base)
        if unsubs is None:
            return
        for pattern in _SET_PATTERNS:
            try:
                unsub = await mqtt.async_subscribe(
                    self.hass,  # type: ignore[attr-defined]
                    f"{base}/{pattern}",
                    partial(self._resp_on_set, base),
                )
            except Exception as err:  # noqa: BLE001 - subscribe can fail many ways
                LOGGER.warning(
                    "Device Sentinel: could not hear Zigbee2MQTT commands on %s; "
                    "response times will not include network time (%s)",
                    base,
                    err,
                )
                return
            # Torn down while the subscribe ran: the new one is dropped
            # at once, as the teardown dropped the others.
            if state["subscribed"].get(base) is not unsubs:
                unsub()
                return
            unsubs.append(unsub)

    # ---------------------------------------------------------- Tasmota

    def _resp_tasmota_wanted(self) -> bool:
        """Whether Tasmota's commands are heard: only once it is timed or
        studied, so a house that wants neither subscribes to nothing."""
        state = self._resp_state()
        return bool(state["listening"]) and (
            (TASMOTA in RESPONSE_PROVEN and self.response_enabled())
            or self.response_studying()  # type: ignore[attr-defined]
        )

    def _resp_tasmota_tick(self) -> None:
        """Hear where each Tasmota device takes its commands, then those
        topics, as devices announce themselves and go (rule SIG-27)."""
        state = self._resp_state()
        prefixes: set[str] = set()
        if self._resp_tasmota_wanted():
            for entry in self.hass.config_entries.async_entries(TASMOTA):  # type: ignore[attr-defined]
                prefix = (getattr(entry, "data", None) or {}).get("discovery_prefix") or _TASMOTA_DISCOVERY
                if isinstance(prefix, str) and prefix and not any(c in prefix for c in "+#"):
                    prefixes.add(prefix.rstrip("/"))
        for prefix in list(state["tasmota_discovery"]):
            if prefix not in prefixes:
                self._resp_drop(state["tasmota_discovery"].pop(prefix))
        for prefix in prefixes - set(state["tasmota_discovery"]):
            state["tasmota_discovery"][prefix] = []
            self.hass.async_create_task(  # type: ignore[attr-defined]
                self._resp_listen("tasmota_discovery", prefix, f"{prefix}/+/config", self._resp_on_tasmota_config)
            )
        if not prefixes:
            state["tasmota_found"].clear()
        bases = set(list(dict.fromkeys(state["tasmota_found"].values()))[:_TASMOTA_MOST])
        for base in list(state["tasmota_subs"]):
            if base not in bases:
                self._resp_drop(state["tasmota_subs"].pop(base))
        for base in bases - set(state["tasmota_subs"]):
            state["tasmota_subs"][base] = []
            self.hass.async_create_task(  # type: ignore[attr-defined]
                self._resp_listen("tasmota_subs", base, f"{base}+", partial(self._resp_on_tasmota_command, base))
            )

    @staticmethod
    def _resp_drop(unsubs: list[Any]) -> None:
        for unsub in unsubs:
            try:
                unsub()
            except Exception as err:  # noqa: BLE001 - never raise on teardown
                LOGGER.debug("Device Sentinel: topic teardown: %s", err)

    async def _resp_listen(self, table: str, key: str, topic: str, handler: Any) -> None:
        from homeassistant.components import mqtt

        state = self._resp_state()
        unsubs = state[table].get(key)
        if unsubs is None:
            return
        try:
            unsub = await mqtt.async_subscribe(self.hass, topic, handler)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - subscribe can fail many ways
            LOGGER.debug("Device Sentinel: could not hear %s: %s", topic, err)
            return
        # Torn down while the subscribe ran: dropped at once.
        if state[table].get(key) is not unsubs:
            unsub()
            return
        unsubs.append(unsub)

    @callback
    def _resp_on_tasmota_config(self, msg: Any) -> None:
        """A Tasmota device announced itself: note its command topic."""
        try:
            import json

            topic = getattr(msg, "topic", "")
            parts = str(topic).rsplit("/", 2)
            mac = mac_key(parts[-2]) if len(parts) == 3 else None
            if mac is None:
                return
            found = self._resp_state()["tasmota_found"]
            payload = getattr(msg, "payload", "")
            config = json.loads(payload) if isinstance(payload, (str, bytes, bytearray)) and payload else None
            base = tasmota_command_base(config)
            if base is None:
                # An empty announcement takes the device away.
                found.pop(mac, None)
            elif mac in found or len(found) < _TASMOTA_MOST:
                found[mac] = base
        except Exception:  # noqa: BLE001 - a hostile announcement never breaks the listener
            LOGGER.debug("Device Sentinel: a Tasmota announcement was passed over", exc_info=True)

    @callback
    def _resp_on_tasmota_command(self, base: str, msg: Any) -> None:
        """Tasmota's command for a device: the network's start."""
        try:
            topic = getattr(msg, "topic", None)
            command = tasmota_command(topic, base) if isinstance(topic, str) else None
            if command is None:
                return
            state = self._resp_state()
            macs = [mac for mac, at in state["tasmota_found"].items() if at == base]
            now = dt_util.utcnow()
            waiting = sorted(
                (
                    p for p in state["pending"].values()
                    if p["integration"] == TASMOTA and p["address"] in macs and p["set_at"] is None
                    and 0.0 <= (now - p["sent"]).total_seconds() <= RESPONSE_SET_WINDOW_SECONDS
                ),
                key=lambda p: p["sent"],
            )
            if not waiting:
                return
            chosen = waiting[0]
            relay = tasmota_relay(command)
            if relay is not None:
                registry = er.async_get(self.hass)  # type: ignore[attr-defined]
                named = [
                    p for p in waiting
                    if tasmota_entity_relay(getattr(registry.async_get(p["entity_id"]), "unique_id", "")) == relay
                ]
                if named:
                    chosen = named[0]
            chosen["set_at"] = now
        except Exception:  # noqa: BLE001 - a hostile topic never breaks the listener
            LOGGER.debug("Device Sentinel: a Tasmota command was passed over", exc_info=True)

    def response_clock_mark(self) -> None:
        """Note a clock step or a pause: every command waiting across it
        is sent with clock_stepped and counted against nothing."""
        self._resp_state()["clock_marks"] += 1

    # --------------------------------------------------------- commands

    @callback
    def _resp_call_filter(self, event_data: Any) -> bool:
        try:
            services = SERVICES.get(event_data.get("domain"))
            return bool(services) and event_data.get("service") in services
        except AttributeError:
            return False

    def _resp_targets(self, domain: str, data: Any) -> list[str]:
        """Every entity of `domain` a command names, however it names it."""
        if not isinstance(data, dict):
            return []
        ids = data.get(ATTR_ENTITY_ID)
        if ids == ENTITY_MATCH_ALL or (isinstance(ids, list) and ENTITY_MATCH_ALL in ids):
            return list(self.hass.states.async_entity_ids(domain))  # type: ignore[attr-defined]
        try:
            from homeassistant.helpers import target as target_helpers

            selection = target_helpers.TargetSelection(data)
            selected = target_helpers.async_extract_referenced_entity_ids(
                self.hass, selection  # type: ignore[attr-defined]
            )
            found = set(selected.referenced) | set(selected.indirectly_referenced)
            excluded = getattr(target_helpers, "async_extract_excluded_entity_ids", None)
            if excluded is not None and getattr(selection, "exclude", None):
                found -= set(excluded(self.hass, selection))  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - another component's helper
            LOGGER.debug("Device Sentinel: a command's targets were not read: %s", err)
            return []
        prefix = f"{domain}."
        return sorted(eid for eid in found if isinstance(eid, str) and eid.startswith(prefix))

    def _resp_check(self, entity_id: str) -> tuple[dict[str, Any] | None, str | None, str | None]:
        """Whether a command to this entity is followed: what is known of
        it, its integration, and the reason when it is not (rules SIG-22,
        SIG-27).

        Only a watched device on a listed integration is followed. A
        network not proven yet is followed only for the Response Times
        study, and its commands are never counted.
        """
        entry = er.async_get(self.hass).async_get(entity_id)  # type: ignore[attr-defined]
        platform = getattr(entry, "platform", None)
        if entry is None or platform not in RESPONSE_NETWORKS:
            return None, platform, RESPONSE_SKIP_NOT_LISTED
        if entry.disabled_by is not None:
            return None, platform, RESPONSE_SKIP_DISABLED
        mapped = getattr(self, "_entity_map", {}).get(entity_id)
        if mapped is None or entity_id in getattr(self, "_foreign_entities", set()):
            return None, platform, RESPONSE_SKIP_NOT_WATCHED
        device_id = mapped[0]
        if getattr(self, "_watched", {}).get(device_id) is None:
            return None, platform, RESPONSE_SKIP_NOT_WATCHED
        proven = platform in RESPONSE_PROVEN
        counted = proven and self.response_enabled()
        study = self.response_studying()  # type: ignore[attr-defined]
        if not counted and not study:
            return None, platform, None
        device = dr.async_get(self.hass).async_get(device_id)  # type: ignore[attr-defined]
        limit = float(RESPONSE_NETWORKS[platform])
        address = device_id
        extra: dict[str, Any] = {}
        if platform == "mqtt":
            reader = self._reader_for_device(device_id)  # type: ignore[attr-defined]
            key = device_key(device) if device is not None else None
            if not isinstance(reader, Z2MBridgeReader) or key is None:
                return None, platform, RESPONSE_SKIP_NO_BRIDGE
            address = key
            # Device Sentinel's own power record first: Zigbee2MQTT
            # lists some mains switches with no neutral as on batteries
            # (rule SIG-23).
            kind = self._resp_power_kind(device_id)
            if kind is None:
                limit = max(limit, self._resp_limit(reader, key))
            elif kind == KIND_BATTERY:
                limit = max(limit, float(RESPONSE_LIMIT_BATTERY_SECONDS))
        else:
            if self._resp_power_kind(device_id) == KIND_BATTERY:
                limit = max(limit, float(RESPONSE_LIMIT_BATTERY_SECONDS))
            if platform == ZWAVE:
                status = self._resp_node_status(device_id)
                if zwave_sleeps(status):
                    return None, platform, RESPONSE_SKIP_SLEEPING
                extra["node_status"] = status
            elif platform == TASMOTA:
                mac = next(
                    (mac_key(value) for kind, value in getattr(device, "connections", ()) or () if kind == dr.CONNECTION_NETWORK_MAC),
                    None,
                )
                address = mac or device_id
            elif platform == "matter":
                extra.update(self._resp_matter_network(device))
        return {
            "device_id": device_id,
            "integration": platform,
            "address": address,
            "limit": limit,
            "proven": proven,
            "counted": counted,
            "study": study,
            "unique_id": entry.unique_id,
            "extra": extra,
        }, platform, None

    @staticmethod
    def _resp_limit(reader: Any, address: str) -> float:
        """Five minutes for a device on batteries, a minute for any other
        (rule SIG-23), as Zigbee2MQTT lists its power, where Device
        Sentinel knows nothing of it."""
        roll = getattr(reader, "_devices_by_name", None) or {}
        for entry in roll.values():
            if isinstance(entry, dict) and entry.get("ieee_address") == address:
                if str(entry.get("power_source") or "").lower() == "battery":
                    return float(RESPONSE_LIMIT_BATTERY_SECONDS)
                break
        return float(RESPONSE_LIMIT_SECONDS)

    def _resp_power_kind(self, device_id: str) -> str | None:
        """What Device Sentinel knows powers the device, battery or mains,
        or None when it knows nothing."""
        try:
            power = self.power_of(device_id)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the power is a nicety here
            LOGGER.debug("Device Sentinel: power not read for a command: %s", err)
            return None
        kind = power.get("kind") if isinstance(power, dict) else None
        return kind if isinstance(kind, str) else None

    def _resp_node_status(self, device_id: str) -> str | None:
        """What Z-Wave's node status sensor reads for the device."""
        for entry in er.async_entries_for_device(er.async_get(self.hass), device_id):  # type: ignore[attr-defined]
            if is_node_status(entry):
                state = self.hass.states.get(entry.entity_id)  # type: ignore[attr-defined]
                return state.state if state is not None else None
        return None

    def _resp_matter_network(self, device: Any) -> dict[str, Any]:
        """A Matter device's network, as the Matter server's map has it,
        and whether it answers through a bridge."""
        identifiers = getattr(device, "identifiers", None) or ()
        bridged = any(
            isinstance(i, (tuple, list)) and len(i) > 1 and i[0] == "matter"
            and isinstance(i[1], str) and i[1].startswith("deviceid_") and len(i[1].split("-")) > 3
            for i in identifiers
        )
        network = None
        try:
            number = node_of(identifiers)
            parts = self._mesh_parts() if number is not None else None  # type: ignore[attr-defined]
            if parts:
                node = next((n for n in parts[0].values() if n.get("node_id") == number), None)
                network = node.get("network_type") if isinstance(node, dict) else None
        except Exception as err:  # noqa: BLE001 - the map is a nicety here
            LOGGER.debug("Device Sentinel: Matter network not read for a command: %s", err)
        return {"network": network if isinstance(network, str) else None, "bridged": bridged}

    @callback
    def _resp_on_call(self, event: Event[Any]) -> None:
        """A command left Home Assistant: follow each entity it changes."""
        try:
            self._resp_follow(event)
        except Exception:  # noqa: BLE001 - a measurement never breaks a command
            LOGGER.exception("Device Sentinel: a command could not be followed")

    def _resp_follow(self, event: Event[Any]) -> None:
        domain = event.data.get("domain")
        service = event.data.get("service")
        if service not in SERVICES.get(domain, ()):
            return
        sent = event.time_fired
        data = event.data.get("service_data")
        for entity_id in self._resp_targets(domain, data):
            known, platform, reason = self._resp_check(entity_id)
            if known is None:
                if reason is not None:
                    self._resp_study_seen(platform, reason)  # type: ignore[attr-defined]
                continue
            current = self.hass.states.get(entity_id)  # type: ignore[attr-defined]
            if current is None or current.attributes.get("assumed_state"):
                self._resp_study_seen(platform, RESPONSE_SKIP_ASSUMED)  # type: ignore[attr-defined]
                continue
            # A newer command ends the older one, whatever it asks.
            self._resp_supersede(entity_id, sent)
            if at_once(str(platform), domain, service, data, known["unique_id"], current.state):
                # Home Assistant writes this state as it sends the
                # command, so the state says nothing of the device.
                self._resp_study_seen(platform, RESPONSE_SKIP_AT_ONCE)  # type: ignore[attr-defined]
                continue
            want = device_answer(str(platform), domain, want_for(domain, service, data, current))
            if want is None:
                # Nothing new to carry out, so nothing to time (rule SIG-22).
                self._resp_study_seen(platform, RESPONSE_SKIP_UNCHANGED)  # type: ignore[attr-defined]
                self._resp_unchanged(known["address"], sent)
                continue
            self._resp_study_seen(platform, None)  # type: ignore[attr-defined]
            self._resp_begin(
                entity_id, known["device_id"], known["integration"], known["address"], f"{domain}.{service}",
                want, sent, event.context.id, known["limit"],
                proven=known["proven"], counted=known["counted"], study=known["study"], extra=known["extra"],
            )

    def _resp_unchanged(self, address: Any, sent: datetime) -> None:
        """Remember a command that asked for what the device was already
        doing: it is not timed, and can still get no answer (rule SIG-30)."""
        if not isinstance(address, str):
            return
        held = self._resp_state()["unchanged"]
        for other in [other for other, times in held.items() if (sent - times[-1]).total_seconds() > NEEDLESS_SECONDS]:
            del held[other]
        times = held.setdefault(address, [])
        times.append(sent)
        del times[:-_UNCHANGED_KEPT]

    def response_needless(self, address: str) -> bool:
        """Whether the command Zigbee2MQTT could not deliver just now asked
        for what the device was already doing. Each is told once, and one
        that is being timed is counted as missed there, never here."""
        state = self._resp_state()
        if any(pending["address"] == address for pending in state["pending"].values()):
            return False
        now = dt_util.utcnow()
        times = [at for at in state["unchanged"].pop(address, []) if 0 <= (now - at).total_seconds() <= NEEDLESS_SECONDS]
        if len(times) > 1:
            state["unchanged"][address] = times[1:]
        return bool(times)

    def _resp_begin(
        self,
        entity_id: str,
        device_id: str,
        integration: str,
        address: str,
        service: str,
        want: dict[str, Any],
        sent: datetime,
        context_id: str,
        limit: float = RESPONSE_LIMIT_SECONDS,
        *,
        proven: bool = True,
        counted: bool = True,
        study: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> None:
        state = self._resp_state()
        token = object()
        upstream = None
        try:
            down = self.upstream_down_since(device_id)  # type: ignore[attr-defined]
            upstream = down[0] if down else None
        except Exception as err:  # noqa: BLE001 - the ladder never stops a measurement
            LOGGER.debug("Device Sentinel: upstream not read for a command: %s", err)
        pending = {
            "token": token,
            "entity_id": entity_id,
            "device_id": device_id,
            "integration": integration,
            "address": address,
            "service": service,
            "want": want,
            "sent": sent,
            "context_id": context_id,
            "set_at": None,
            "upstream": upstream,
            "clock_mark": state["clock_marks"],
            "timer": None,
            "limit": limit,
            "proven": proven,
            "counted": counted,
            "study": study,
            "study_attrs": want_attributes(want) if study else [],
            "states": [],
            "extra": extra or {},
        }
        pending["timer"] = async_call_later(
            self.hass,  # type: ignore[attr-defined]
            limit,
            partial(self._resp_timeout, entity_id, token),
        )
        state["pending"][entity_id] = pending
        # From now on a failure is taken for this command's.
        state["unchanged"].pop(address, None)

    def _resp_supersede(self, entity_id: str, at: datetime) -> None:
        pending = self._resp_state()["pending"].get(entity_id)
        if pending is not None:
            self._resp_end(entity_id, RESPONSE_SUPERSEDED, gave_up=at)

    @callback
    def _resp_timeout(self, entity_id: str, token: object, _now: Any) -> None:
        pending = self._resp_state()["pending"].get(entity_id)
        if pending is None or pending["token"] is not token:
            return
        pending["timer"] = None
        gave_up = pending["sent"] + _seconds(pending["limit"])
        self._resp_end(entity_id, RESPONSE_NO_RESPONSE, gave_up=gave_up)

    # ----------------------------------------------------------- answers

    @callback
    def _resp_state_filter(self, event_data: Any) -> bool:
        try:
            return event_data.get("entity_id") in self._resp_state()["pending"]
        except AttributeError:
            return False

    @callback
    def _resp_on_state(self, event: Event[Any]) -> None:
        """The entity's state changed: the answer, if it holds the value asked for."""
        entity_id = event.data.get("entity_id")
        pending = self._resp_state()["pending"].get(entity_id)
        new_state = event.data.get("new_state")
        if pending is None or new_state is None:
            return
        at = event.time_fired
        self._resp_study_state(pending, new_state, at)  # type: ignore[attr-defined]
        if not answered(pending["want"], new_state):
            return
        inside = (at - pending["sent"]).total_seconds() <= RESPONSE_CONTEXT_SECONDS
        # Inside the window Home Assistant writes the command's own
        # context on the state the device's report produces; anything
        # else wrote this one.
        if inside and getattr(new_state.context, "id", None) != pending["context_id"]:
            return
        self._resp_end(entity_id, RESPONSE_CONFIRMED, reported=at)

    @callback
    def _resp_on_set(self, base: str, msg: Any) -> None:
        """Zigbee2MQTT's set message for a command: the network's start."""
        try:
            self._resp_set_heard(base, msg)
        except Exception:  # noqa: BLE001 - a hostile topic never breaks the listener
            LOGGER.debug("Device Sentinel: a set message was passed over", exc_info=True)

    def _resp_set_heard(self, base: str, msg: Any) -> None:
        topic = getattr(msg, "topic", None)
        if not isinstance(topic, str) or not topic.startswith(f"{base}/") or not topic.endswith(_SET_LEAF):
            return
        pending_all = self._resp_state()["pending"]
        if not pending_all:
            return
        now = dt_util.utcnow()
        rest = topic[len(base) + 1 : -len(_SET_LEAF)]
        reader = next(
            (r for r in getattr(self, "_bridge_readers", {}).values() if isinstance(r, Z2MBridgeReader) and r._base == base),
            None,
        )
        roll = getattr(reader, "_devices_by_name", None) or {}
        name, endpoint = rest, None
        if name not in roll:
            name, _, endpoint = rest.rpartition("/")
            if not name or name not in roll or not endpoint or len(endpoint) > _ENDPOINT_LONGEST:
                return
        address = roll[name].get("ieee_address") if isinstance(roll[name], dict) else None
        if not isinstance(address, str):
            return
        waiting = sorted(
            (
                p for p in pending_all.values()
                if p["address"] == address and p["set_at"] is None
                and 0.0 <= (now - p["sent"]).total_seconds() <= RESPONSE_SET_WINDOW_SECONDS
            ),
            key=lambda p: p["sent"],
        )
        if not waiting:
            return
        chosen = waiting[0]
        if endpoint:
            named = [p for p in waiting if self._resp_endpoint_of(p["entity_id"], endpoint)]
            if named:
                chosen = named[0]
        chosen["set_at"] = now

    def _resp_endpoint_of(self, entity_id: str, endpoint: str) -> bool:
        """Whether a gang's endpoint name belongs to this entity."""
        mark = f"_{endpoint.lower()}"
        entry = er.async_get(self.hass).async_get(entity_id)  # type: ignore[attr-defined]
        unique = str(getattr(entry, "unique_id", "") or "").lower()
        return f"{mark}_" in unique or entity_id.lower().endswith(mark)

    # ------------------------------------------------------------ endings

    def _resp_end(
        self,
        entity_id: str,
        outcome: str,
        *,
        reported: datetime | None = None,
        gave_up: datetime | None = None,
    ) -> None:
        state = self._resp_state()
        pending = state["pending"].pop(entity_id, None)
        if pending is None:
            return
        timer = pending.get("timer")
        if timer is not None:
            timer()
        stepped = pending["clock_mark"] != state["clock_marks"]
        upstream = pending["upstream"]
        if upstream is None:
            try:
                down = self.upstream_down_since(pending["device_id"])  # type: ignore[attr-defined]
                upstream = down[0] if down else None
            except Exception as err:  # noqa: BLE001 - the ladder never stops a measurement
                LOGGER.debug("Device Sentinel: upstream not read for a command: %s", err)
        record = (self.data.get(DATA_DEVICES) or {}).get(pending["device_id"])  # type: ignore[attr-defined]
        block = record.get(DEV_RESPONSE) if isinstance(record, dict) else None
        usual = usual_ms(block) if block_ok(block) else None
        payload = {
            "context_id": pending["context_id"],
            "device_id": pending["device_id"],
            "entity_id": entity_id,
            "integration": pending["integration"],
            "service": pending["service"],
            "sent": _stamp(pending["sent"]),
            "set_message": _stamp(pending["set_at"]),
            "reported": _stamp(reported),
            "gave_up": _stamp(gave_up),
            "outcome": outcome,
            "usual_ms": round(usual, 1) if usual is not None else None,
            "upstream_down": upstream,
            "clock_stepped": stepped,
        }
        ms = _ms(pending["sent"], reported) if reported is not None else None
        self._resp_study_end(pending, payload, ms)  # type: ignore[attr-defined]
        # A network not proven yet is followed for the study alone: no
        # event and no count (rule SIG-27).
        if not pending.get("counted", True) or not self.response_enabled():
            return
        self._send(EVENT_RESPONSE, payload)  # type: ignore[attr-defined]
        # Counted only when the time is the device's own: not across a
        # clock step, and not while its network is down (rule SIG-23).
        if stepped or upstream is not None:
            return
        # A command replaced by a newer one is counted only where it had
        # run past the slow line: the device had not carried it out, and
        # it was sent again. One replaced sooner says nothing.
        again = False
        if outcome == RESPONSE_SUPERSEDED:
            again = gave_up is not None and is_slow(_ms(pending["sent"], gave_up), usual)
            if not again:
                return
        if not isinstance(record, dict):
            return
        if ms is not None and ms < 0:
            return
        self._resp_count(record, RESPONSE_NO_RESPONSE if again else outcome, ms, usual, pending["device_id"])
        # Which entity it was, and the newest that went wrong (rule SIG-30).
        try:
            self.response_detail_count(  # type: ignore[attr-defined]
                record, entity_id, pending, outcome, again, ms, usual)
        except Exception as err:  # noqa: BLE001 - the figures above are kept without it
            LOGGER.debug("Device Sentinel: a command's detail not kept: %s", err)

    def _resp_count(
        self, record: dict[str, Any], outcome: str, ms: float | None, usual: float | None,
        device_id: str | None = None,
    ) -> None:
        day = dt_util.as_local(dt_util.utcnow()).date().isoformat()
        block = record.get(DEV_RESPONSE)
        if not block_ok(block) or block is None:
            block = new_block(day)
            record[DEV_RESPONSE] = block
        self._resp_close_day(block, day, device_id)
        today = block["today"]
        today["n"] += 1
        if outcome == RESPONSE_CONFIRMED and ms is not None:
            today["ok"] += 1
            if today["p50"] is None:
                today["p50"] = psquare_new()
            psquare_feed(today["p50"], 0.5, ms)
            today["max"] = ms if today["max"] is None else max(today["max"], ms)
            if is_slow(ms, usual):
                today["slow"] += 1
        elif outcome == RESPONSE_NO_RESPONSE:
            today["none"] += 1
        self._mark_cold_dirty()  # type: ignore[attr-defined]

    def _resp_close_day(self, block: dict[str, Any], before: str, device_id: str | None) -> None:
        """Close the day in progress, and keep the row that leaves the
        block with the device's older days (rule SIG-24)."""
        left: list[list[Any]] = []
        fold_block(block, before, left)
        if not left or device_id is None:
            return
        table = self.data.get(DATA_RESPONSE_OLDER)  # type: ignore[attr-defined]
        if not older_ok(table):
            table = self.data[DATA_RESPONSE_OLDER] = {}  # type: ignore[attr-defined]
        rows = {row[OLDER_DAY]: row for row in [*table.get(device_id, []), *left]}
        table[device_id] = [rows[one] for one in sorted(rows)]

    def response_older_fold(self) -> None:
        """At midnight, the older days held to How Much History to Keep,
        and those of a device gone from the house let go (rule SIG-24)."""
        table = self.data.get(DATA_RESPONSE_OLDER)  # type: ignore[attr-defined]
        if not table:
            return
        devices = self.data.get(DATA_DEVICES) or {}  # type: ignore[attr-defined]
        first = (dt_util.now().date() - timedelta(days=int(self.retention_days))).isoformat()  # type: ignore[attr-defined]
        held = {
            device_id: kept for device_id, rows in (table.items() if older_ok(table) else ())
            if device_id in devices and (kept := [row for row in rows if row[OLDER_DAY] >= first])
        }
        if held != table:
            self.data[DATA_RESPONSE_OLDER] = held  # type: ignore[attr-defined]

    def response_fold(self, record: dict[str, Any], day: str, device_id: str | None = None) -> None:
        """The midnight fold: close the day that ended (rule SIG-24).

        `day` is the day being closed; the new day follows it.
        """
        block = record.get(DEV_RESPONSE)
        if block is None:
            return
        if not block_ok(block):
            record[DEV_RESPONSE] = None
            return
        try:
            after = (datetime.strptime(day, "%Y-%m-%d").date().toordinal() + 1)
            before = datetime.fromordinal(after).date().isoformat()
        except ValueError:
            return
        self._resp_close_day(block, before, device_id)

    # ------------------------------------------------------------- views

    def response_view(self, device_id: str) -> dict[str, Any] | None:
        """What the device page and Signal Trends show (rule SIG-25)."""
        if not self.response_enabled():
            return None
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        block = record.get(DEV_RESPONSE) if isinstance(record, dict) else None
        if block is None or not block_ok(block):
            return None
        usual = usual_ms(block)
        days = list(block["days"])
        today = block["today"]
        today_usual = psquare_read(today["p50"], 0.5) if today["p50"] else None
        rows = [
            {
                "day": row[ROW_DAY],
                "usual_ms": row[ROW_USUAL],
                "max_ms": row[ROW_MAX],
                "commands": row[ROW_COMMANDS],
                "confirmed": row[ROW_CONFIRMED],
                "slow": row[ROW_SLOW],
                "no_response": row[ROW_NONE],
                "slow_day": slow_day(row),
            }
            for row in days
        ]
        done, needed = learning_progress(block)
        return {
            "usual_ms": round(usual, 1) if usual is not None else None,
            "learning": usual is None,
            "learned": done,
            "learn_needed": needed,
            "slow_line_ms": round(max(usual * RESPONSE_SLOW_FACTOR, usual + RESPONSE_SLOW_EXTRA_MS), 1) if usual is not None else None,
            "today": {
                "day": today["day"],
                "usual_ms": round(today_usual, 1) if today_usual is not None else None,
                "max_ms": round(today["max"], 1) if today["max"] is not None else None,
                "commands": today["n"],
                "slow": today["slow"],
                "no_response": today["none"],
            },
            "days": rows,
        }

    def _resp_iot_class(self, domain: str) -> str | None:
        """How the integration reaches its devices, from its manifest."""
        from homeassistant.loader import async_get_loaded_integration

        try:
            return async_get_loaded_integration(self.hass, domain).iot_class  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - not loaded, or no class given
            return None

    def _resp_note(self, domain: str, kind: str) -> dict[str, Any]:
        title = domain
        try:
            title = self._integration_title(domain)  # type: ignore[attr-defined]
        except Exception as err:  # noqa: BLE001 - the domain will do
            LOGGER.debug("Device Sentinel: integration name not read: %s", err)
        invites = kind in (RESPONSE_NOTE_NOT_PROVEN, RESPONSE_NOTE_NOT_BUILT)
        return {"kind": kind, "integration": title, "link": RESPONSE_HELP_LINK if invites else None}

    def _resp_commanded(self, device_id: str) -> list[str]:
        """The integrations of the device's entities that take commands:
        enabled, its own, and not a setting."""
        foreign = getattr(self, "_foreign_entities", set())
        found: list[str] = []
        for entry in er.async_entries_for_device(er.async_get(self.hass), device_id):  # type: ignore[attr-defined]
            if (
                entry.domain in SERVICES and entry.disabled_by is None and entry.entity_category is None
                and entry.entity_id not in foreign and isinstance(entry.platform, str)
            ):
                found.append(entry.platform)
        return list(dict.fromkeys(found))

    def response_note(self, device_id: str) -> dict[str, Any] | None:
        """Why a watched device that takes commands is not timed, for its
        page; None when it is timed, takes none, is not watched, or
        response times are off (rule SIG-28)."""
        if not self.response_enabled() or getattr(self, "_watched", {}).get(device_id) is None:
            return None
        try:
            platforms = self._resp_commanded(device_id)
            if not platforms:
                return None
            zigbee2mqtt = isinstance(self._reader_for_device(device_id), Z2MBridgeReader)  # type: ignore[attr-defined]
            kinds = [(p, note_kind(p, self._resp_iot_class(p), zigbee2mqtt=zigbee2mqtt)) for p in platforms]
            if any(kind is None for _, kind in kinds):
                return None
            own = self._watched.get(device_id)  # type: ignore[attr-defined]
            platform, kind = next(((p, k) for p, k in kinds if p == own), kinds[0])
            return self._resp_note(platform, str(kind))
        except Exception as err:  # noqa: BLE001 - a page never fails for a note
            LOGGER.debug("Device Sentinel: response note not made: %s", err)
            return None

    def response_integration_note(self, domain: str) -> dict[str, Any] | None:
        """The same for an integration's page: one line, when one of its
        watched devices takes commands that are not timed (rule SIG-28)."""
        if not self.response_enabled() or domain == "mqtt":
            return None
        try:
            kind = note_kind(domain, self._resp_iot_class(domain))
            if kind is None:
                return None
            for device_id, owner in list(getattr(self, "_watched", {}).items()):
                if owner == domain and domain in self._resp_commanded(device_id):
                    return self._resp_note(domain, kind)
        except Exception as err:  # noqa: BLE001 - a page never fails for a note
            LOGGER.debug("Device Sentinel: response note not made: %s", err)
        return None

    def response_yesterday(self, device_id: str, day: str) -> list[Any] | None:
        """The row for `day`, when it was a slow day (rule SIG-25)."""
        if not self.response_enabled():
            return None
        record = (self.data.get(DATA_DEVICES) or {}).get(device_id)  # type: ignore[attr-defined]
        block = record.get(DEV_RESPONSE) if isinstance(record, dict) else None
        if block is None or not block_ok(block):
            return None
        for row in block["days"]:
            if row[ROW_DAY] == day and slow_day(row):
                return row
        return None


def _seconds(value: float) -> Any:
    from datetime import timedelta

    return timedelta(seconds=value)
