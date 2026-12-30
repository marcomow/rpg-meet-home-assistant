"""Buttons for the game master."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TableEntity
from .session import RpgMeetConfigEntry, TableSession

BUTTONS = {
    "next_scene": "/scenes/next",
    "next_turn": "/initiative/next",
    "pause": "/safety/pause",
    "resume": "/safety/resume",
}


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the buttons."""
    add(TableButton(entry.runtime_data, key, path) for key, path in BUTTONS.items())


class TableButton(TableEntity, ButtonEntity):
    """Does one thing at the table, followed or not."""

    _needs_session = False

    def __init__(self, session: TableSession, key: str, path: str) -> None:
        super().__init__(session, key)
        self._path = path

    async def async_press(self) -> None:
        """Do it."""
        await self.session.act("POST", self._path)
