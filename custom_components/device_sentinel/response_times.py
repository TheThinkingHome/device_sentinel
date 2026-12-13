# Copyright (C) 2026 James Lander, The Thinking Home
# Licensed under GPL-3.0-or-later. See the LICENSE file in this repository.
# Device Sentinel - a Home Assistant custom integration from The Thinking Home (xeazy.com)
#   Article: https://xeazy.com/reliable-home-assistant-dead-sensor-detection/
#   Repository: https://github.com/TheThinkingHome/device_sentinel
# File: custom_components/device_sentinel/response_times.py, Version: 0.31.6 (2026-12-12)

"""How fast each device carries out a command (rules SIG-22 to SIG-26).

A command is followed from the moment Home Assistant sends it to the
moment the device reports the value it was asked for. On Zigbee2MQTT
the command is also heard leaving Home Assistant, as the set message
the broker hands back, so the network's part is known on its own.

Each command to each entity ends in one of four ways: confirmed, no
response within the limit, failed, or superseded by a newer command to
the same entity. Each ends with one `device_sentinel_response` event on
the bus, carrying the times rather than a duration, so another
integration can do its own arithmetic.

Each device keeps the day's figures and one row per day. Its normal is
the median of the daily figures; a command well over it is slow.
"""

from __future__ import annotations

from datetime import datetime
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
    DEFAULT_MEASURE_RESPONSE,
    DEV_RESPONSE,
    EVENT_RESPONSE,
    LOGGER,
    RESPONSE_CONFIRMED,
    RESPONSE_CONTEXT_SECONDS,
    RESPONSE_LIMIT_BATTERY_SECONDS,
    RESPONSE_LIMIT_SECONDS,
    RESPONSE_NO_RESPONSE,
    RESPONSE_NORMAL_DAYS,
    RESPONSE_SET_WINDOW_SECONDS,
    RESPONSE_SLOW_EXTRA_MS,
    RESPONSE_SLOW_FACTOR,
    RESPONSE_SUPERSEDED,
)
from .psquare import psquare_feed, psquare_new, psquare_read
from .response_days import (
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
    slow_day,
    usual_ms,
)
from .response_wants import SERVICES, answered, want_for
from .stack_z2m import Z2MBridgeReader, device_key

# The set topics heard: a name of up to three levels, with or without an
# endpoint. Commands come only from Home Assistant's own discovery
# topics, so set/<attribute> is never heard.
_SET_PATTERNS = ("+/set", "+/+/set", "+/+/+/set", "+/+/+/+/set")
_SET_LEAF = "/set"
# A gang's endpoint is a short word: left, l1, center.
_ENDPOINT_LONGEST = 32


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
                "subscribed": {},
                "unsubs": [],
                "clock_marks": 0,
                "listening": False,
            }
        return self._resp

    def response_enabled(self) -> bool:
        """Whether response times are measured (rule SIG-22)."""
        options = getattr(self.entry, "options", None) or {}  # type: ignore[attr-defined]
        return bool(options.get(CONF_MEASURE_RESPONSE, DEFAULT_MEASURE_RESPONSE))

    @callback
    def response_start(self) -> None:
        """Listen for commands and for the states that answer them."""
        state = self._resp_state()
        if state["listening"] or not self.response_enabled():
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

    def _resp_followable(self, entity_id: str) -> tuple[str, str, str, float] | None:
        """The device, its integration, its Zigbee2MQTT address and how
        long to wait, for an entity whose commands are followed; None for
        any other (rule SIG-22)."""
        mapped = getattr(self, "_entity_map", {}).get(entity_id)
        if mapped is None or entity_id in getattr(self, "_foreign_entities", set()):
            return None
        device_id = mapped[0]
        domain = getattr(self, "_watched", {}).get(device_id)
        if domain is None:
            return None
        reader = self._reader_for_device(device_id)  # type: ignore[attr-defined]
        if not isinstance(reader, Z2MBridgeReader):
            return None
        entry = er.async_get(self.hass).async_get(entity_id)  # type: ignore[attr-defined]
        if entry is None or entry.platform != "mqtt" or entry.disabled_by is not None:
            return None
        device = dr.async_get(self.hass).async_get(device_id)  # type: ignore[attr-defined]
        address = device_key(device) if device is not None else None
        if address is None:
            return None
        return device_id, str(domain), address, self._resp_limit(reader, address)

    @staticmethod
    def _resp_limit(reader: Any, address: str) -> float:
        """Five minutes for a device on batteries, a minute for any other
        (rule SIG-23), as Zigbee2MQTT lists its power."""
        roll = getattr(reader, "_devices_by_name", None) or {}
        for entry in roll.values():
            if isinstance(entry, dict) and entry.get("ieee_address") == address:
                if str(entry.get("power_source") or "").lower() == "battery":
                    return float(RESPONSE_LIMIT_BATTERY_SECONDS)
                break
        return float(RESPONSE_LIMIT_SECONDS)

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
            followed = self._resp_followable(entity_id)
            if followed is None:
                continue
            current = self.hass.states.get(entity_id)  # type: ignore[attr-defined]
            if current is None or current.attributes.get("assumed_state"):
                continue
            # A newer command ends the older one, whatever it asks.
            self._resp_supersede(entity_id, sent)
            want = want_for(domain, service, data, current)
            if want is None:
                # Nothing new to carry out, so nothing to time (rule SIG-22).
                continue
            device_id, integration, address, limit = followed
            self._resp_begin(
                entity_id, device_id, integration, address, f"{domain}.{service}", want, sent, event.context.id, limit
            )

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
        }
        pending["timer"] = async_call_later(
            self.hass,  # type: ignore[attr-defined]
            limit,
            partial(self._resp_timeout, entity_id, token),
        )
        state["pending"][entity_id] = pending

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
        if pending is None or new_state is None or not answered(pending["want"], new_state):
            return
        at = event.time_fired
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
        self._send(EVENT_RESPONSE, payload)  # type: ignore[attr-defined]
        # Counted only when the time is the device's own: not across a
        # clock step, not while its network is down, and never for a
        # command a newer one replaced (rule SIG-23).
        if stepped or upstream is not None or outcome == RESPONSE_SUPERSEDED:
            return
        if not isinstance(record, dict):
            return
        ms = _ms(pending["sent"], reported) if reported is not None else None
        if ms is not None and ms < 0:
            return
        self._resp_count(record, outcome, ms, usual)

    def _resp_count(self, record: dict[str, Any], outcome: str, ms: float | None, usual: float | None) -> None:
        day = dt_util.as_local(dt_util.utcnow()).date().isoformat()
        block = record.get(DEV_RESPONSE)
        if not block_ok(block) or block is None:
            block = new_block(day)
            record[DEV_RESPONSE] = block
        fold_block(block, day)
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

    def response_fold(self, record: dict[str, Any], day: str) -> None:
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
        fold_block(block, before)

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
        recent = days[-7:]
        done, needed = learning_progress(block)
        commands_days = [row[ROW_COMMANDS] for row in days[-RESPONSE_NORMAL_DAYS:]]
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
            "slow_days_7": sum(1 for row in recent if slow_day(row)),
            "days_7": len(recent),
            "no_response_7": sum(row[ROW_NONE] for row in recent),
            "commands_a_day": round(sum(commands_days) / len(commands_days)) if commands_days else None,
            "days": rows,
        }

    def response_page(self, device_id: str, series_end: str) -> dict[str, Any] | None:
        """The device page's Response graph, laid out one slot a day up to
        `series_end`, as every other daily series is (rules SIG-25, STOR-16)."""
        view = self.response_view(device_id)
        if view is None:
            return None
        rows = {row["day"]: row for row in view["days"]}
        try:
            last = datetime.strptime(series_end, "%Y-%m-%d").date()
        except ValueError:
            return None
        if not rows:
            series: dict[str, list[Any]] = {"usual": [], "max": [], "slow": [], "none": []}
        else:
            first = min(datetime.strptime(day, "%Y-%m-%d").date() for day in rows)
            span = max(0, (last - first).days) + 1
            slots = [(last.fromordinal(last.toordinal() - back)).isoformat() for back in range(span - 1, -1, -1)]
            series = {
                "usual": [rows[d]["usual_ms"] if d in rows else None for d in slots],
                "max": [rows[d]["max_ms"] if d in rows else None for d in slots],
                "slow": [bool(rows[d]["slow_day"]) if d in rows else False for d in slots],
                "none": [rows[d]["no_response"] if d in rows else 0 for d in slots],
            }
        return {**{k: v for k, v in view.items() if k != "days"}, **series}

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
