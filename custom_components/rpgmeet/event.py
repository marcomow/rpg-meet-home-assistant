"""What happens once: a roll, a sound effect."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SOUND_EFFECTS
from .entity import TableEntity
from .session import RpgMeetConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the events."""
    for session in entry.runtime_data.values():
        add([RollEvent(session, "roll"), SoundEvent(session, "sound")])


def _numbers(die: dict[str, Any]) -> list[int]:
    """What a d20 shows. Some games' dice come as faces, counted from 0; a physical die's as text."""
    if "values" in die:
        return [int(v) for v in die["values"] if str(v).isdecimal()]
    return [face + 1 for face in die.get("faces") or []]


def natural(roll: dict[str, Any]) -> int | None:
    """The d20 that counts, before modifiers; None without one.

    shortcut: two d20s count only when the roll says which one to keep (the best or the worst);
    read the game's own success once the API tells it.
    """
    values = [
        v for die in roll.get("dice") or []
        if "d20" in die.get("name", "") and die.get("sides", 20) == 20
        for v in _numbers(die)
    ]
    group = roll.get("group") or {}
    keep = group.get("keep") or {}
    how = keep.get("of") if keep.get("n") == 1 else group.get("total")
    if len(values) == 1:
        return values[0]
    if values and how == "highest":
        return max(values)
    if values and how == "lowest":
        return min(values)
    return None


class _Happening(TableEntity, EventEntity):
    """Fires on one live event."""

    _on: str

    async def async_added_to_hass(self) -> None:
        """Follow the events."""
        await super().async_added_to_hass()
        self.async_on_remove(self.session.on_event(self._heard))

    @callback
    def _heard(self, event: str, data: dict[str, Any]) -> None:
        if event == self._on:
            self._fire(data)
            self.async_write_ha_state()

    def _fire(self, data: dict[str, Any]) -> None:
        raise NotImplementedError


class RollEvent(_Happening):
    """Dice were rolled for everyone to see."""

    _on = "roll.created"
    _attr_event_types = ["roll", "natural_20", "natural_1"]

    def _fire(self, data: dict[str, Any]) -> None:
        # Never sent by RPG Meet; a secret roll must not light up the room if it ever were.
        if data.get("hidden") or not data.get("dice"):
            return
        kind = {20: "natural_20", 1: "natural_1"}.get(natural(data) or 0, "roll")
        self._trigger_event(kind, {
            "player": (data.get("by") or {}).get("nickname"),
            "total": data.get("total"),
            "dice": [d.get("name") for d in data["dice"]],
        })


class SoundEvent(_Happening):
    """A sound effect was played."""

    _on = "sound.played"
    # "own": a sound that someone at the table uploaded.
    _attr_event_types = [*SOUND_EFFECTS, "own"]

    def _fire(self, data: dict[str, Any]) -> None:
        sound = data["id"]
        self._trigger_event(sound if sound in SOUND_EFFECTS else "own", {"id": sound, "player": data.get("by")})
