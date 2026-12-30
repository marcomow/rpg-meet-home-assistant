"""What the table shows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .dice import attributes, text
from .entity import TableEntity
from .session import RpgMeetConfigEntry, TableSession

type State = dict[str, Any]


def _turn(state: State) -> dict[str, Any]:
    order = state.get("initiative") or {}
    return next((e for e in order.get("entries", []) if e["id"] == order.get("turn")), {})


def _time(ms: int | None) -> datetime | None:
    return dt_util.utc_from_timestamp(ms / 1000) if ms else None


def _trackers(state: State) -> list[dict[str, Any]]:
    return (state.get("trackers") or {}).get("trackers", [])


def _spotlight(state: State) -> str:
    peer = (state.get("spotlight") or {}).get("peerId")
    return next((p["nickname"] for p in state.get("people", []) if p["peerId"] == peer), "none")


def _next_session(state: State) -> dict[str, Any]:
    plan = state.get("next_session") or {}
    return {
        "minutes": plan.get("minutes"),
        "weekly": plan.get("weekly"),
        "options": [{"at": _time(o["at"]), "yes": o["yes"]} for o in plan.get("options", [])],
    }


@dataclass(frozen=True, kw_only=True)
class TableSensorDescription(SensorEntityDescription):
    """A sensor read from the table's state."""

    value: Callable[[State], str | int | datetime | None]
    attributes: Callable[[State], dict[str, Any]] | None = None


SENSORS = [
    TableSensorDescription(
        key="people",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: len(s.get("people", [])),
        attributes=lambda s: {"names": [p["nickname"] for p in s.get("people", [])]},
    ),
    TableSensorDescription(
        key="turn",
        value=lambda s: _turn(s).get("name", "none"),
        attributes=lambda s: {
            "player": _turn(s).get("owner"),
            "round": (s.get("initiative") or {}).get("round", 0),
        },
    ),
    TableSensorDescription(key="spotlight", value=_spotlight),
    # Clocks, tokens and timers.
    TableSensorDescription(
        key="trackers",
        value=lambda s: len(_trackers(s)),
        attributes=lambda s: {"trackers": [{k: t.get(k) for k in ("name", "kind", "value", "size")} for t in _trackers(s)]},
    ),
    # When the first running timer ends.
    TableSensorDescription(
        key="timer",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda s: _time(min((t["endsAt"] for t in _trackers(s) if t.get("endsAt")), default=None)),
    ),
    # Unknown while the time is still being voted on.
    TableSensorDescription(
        key="next_session",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda s: _time((s.get("next_session") or {}).get("picked")),
        attributes=_next_session,
    ),
]


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the sensors."""
    for session in entry.runtime_data.values():
        add([LastRoll(session, "last_roll"), *(TableSensor(session, d) for d in SENSORS)], config_subentry_id=session.subentry_id)


class TableSensor(TableEntity, SensorEntity):
    """One part of the table's state."""

    entity_description: TableSensorDescription

    def __init__(self, session: TableSession, description: TableSensorDescription) -> None:
        super().__init__(session, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | datetime | None:
        """The state now."""
        return self.entity_description.value(self.session.state)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """More about it."""
        attributes = self.entity_description.attributes
        return attributes(self.session.state) if attributes else None


class LastRoll(TableEntity, SensorEntity):
    """The last roll everyone saw, in words."""

    @property
    def native_value(self) -> str | None:
        """Such as "2d6 (4, 3) + 3 = 10"; unknown until someone rolls."""
        return text(self.session.last_roll) if self.session.last_roll else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Every die."""
        return attributes(self.session.last_roll) if self.session.last_roll else None
