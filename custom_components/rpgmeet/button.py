"""Buttons that act at the table."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TableEntity
from .session import RpgMeetConfigEntry, TableSession

BUTTONS: dict[str, Callable[[TableSession], Awaitable[Any]]] = {
    "next_scene": lambda s: s.play_scene(),
    "next_turn": lambda s: s.act("POST", "/initiative/next"),
    "roll_d20": lambda s: s.act("POST", "/rolls", {"formula": "d20"}),
    "pause": lambda s: s.act("POST", "/safety/pause"),
    "resume": lambda s: s.act("POST", "/safety/resume"),
}


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the buttons."""
    for session in entry.runtime_data.values():
        add([TableButton(session, key, press) for key, press in BUTTONS.items()], config_subentry_id=session.subentry_id)


class TableButton(TableEntity, ButtonEntity):
    """Does one thing at the table."""

    _needs_connection = False

    def __init__(self, session: TableSession, key: str, press: Callable[[TableSession], Awaitable[Any]]) -> None:
        super().__init__(session, key)
        self._press = press

    async def async_press(self) -> None:
        """Do it."""
        await self._press(self.session)
