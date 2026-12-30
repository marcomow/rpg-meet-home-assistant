"""What the table shows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TableEntity
from .session import RpgMeetConfigEntry, TableSession

type State = dict[str, Any]


def _turn(state: State) -> dict[str, Any]:
    order = state.get("initiative") or {}
    return next((e for e in order.get("entries", []) if e["id"] == order.get("turn")), {})


def _loops(state: State) -> list[str]:
    return (state.get("sounds") or {}).get("ambience", [])


@dataclass(frozen=True, kw_only=True)
class TableSensorDescription(SensorEntityDescription):
    """A sensor read from the table's state."""

    value: Callable[[State], str | int | None]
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
    # The loop started last: with rain and a tavern playing, the lights follow one of them.
    TableSensorDescription(
        key="ambience",
        value=lambda s: _loops(s)[-1] if _loops(s) else "none",
        attributes=lambda s: {"playing": _loops(s)},
    ),
    TableSensorDescription(
        key="background",
        value=lambda s: (s.get("background") or {}).get("id", "none"),
    ),
]


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the sensors."""
    add(TableSensor(session, d) for session in entry.runtime_data.values() for d in SENSORS)


class TableSensor(TableEntity, SensorEntity):
    """One part of the table's state."""

    entity_description: TableSensorDescription

    def __init__(self, session: TableSession, description: TableSensorDescription) -> None:
        super().__init__(session, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | None:
        """The state now."""
        return self.entity_description.value(self.session.state)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """More about it."""
        attributes = self.entity_description.attributes
        return attributes(self.session.state) if attributes else None
