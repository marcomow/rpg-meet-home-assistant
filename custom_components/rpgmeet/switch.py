"""The switch that follows a session."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TableEntity
from .session import RpgMeetConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the switch."""
    add([FollowSwitch(entry.runtime_data, "follow_session")])


class FollowSwitch(TableEntity, SwitchEntity):
    """On while this home follows the table; turns itself off when the session is over."""

    _needs_session = False

    @property
    def is_on(self) -> bool:
        """Whether a session is followed."""
        return self.session.following

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Follow the table."""
        self.session.start()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop following."""
        await self.session.stop()
