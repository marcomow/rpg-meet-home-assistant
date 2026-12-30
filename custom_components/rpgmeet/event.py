"""What happens once: a roll, a sound effect, someone coming."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SOUND_EFFECTS
from .dice import attributes, natural
from .entity import TableEntity
from .session import RpgMeetConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the events."""
    for session in entry.runtime_data.values():
        add(
            [RollEvent(session, "roll"), SoundEvent(session, "sound"), ArrivalEvent(session, "arrival")],
            config_subentry_id=session.subentry_id,
        )


class _Happening(TableEntity, EventEntity):
    """Fires on some live events."""

    _on: tuple[str, ...]

    async def async_added_to_hass(self) -> None:
        """Follow the events."""
        await super().async_added_to_hass()
        self.async_on_remove(self.session.on_event(self._heard))

    @callback
    def _heard(self, event: str, data: dict[str, Any]) -> None:
        if event in self._on:
            self._fire(event, data)
            self.async_write_ha_state()

    def _fire(self, event: str, data: dict[str, Any]) -> None:
        raise NotImplementedError


class RollEvent(_Happening):
    """Dice were rolled for everyone to see."""

    _on = ("roll.created",)
    _attr_event_types = ["roll", "natural_20", "natural_1", "card"]

    def _fire(self, event: str, data: dict[str, Any]) -> None:
        kind = {20: "natural_20", 1: "natural_1"}.get(natural(data) or 0, "roll")
        self._trigger_event("card" if data.get("play") else kind, attributes(data))


class SoundEvent(_Happening):
    """A sound effect was played."""

    _on = ("sound.played",)
    # "own": a sound that someone at the table uploaded.
    _attr_event_types = [*SOUND_EFFECTS, "own"]

    def _fire(self, event: str, data: dict[str, Any]) -> None:
        sound = data["id"]
        self._trigger_event(sound if sound in SOUND_EFFECTS else "own", {"id": sound, "player": data.get("by")})


class ArrivalEvent(_Happening):
    """Someone came or left. A lost connection is both, one after the other."""

    _on = ("person.joined", "person.left")
    _attr_event_types = ["joined", "left"]

    def _fire(self, event: str, data: dict[str, Any]) -> None:
        self._trigger_event(event.removeprefix("person."), {"player": data["nickname"], "character": data.get("character")})
