"""The list of your saved scenes."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TableEntity
from .session import RpgMeetConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the list."""
    add(SceneSelect(session, "scene") for session in entry.runtime_data.values())


class SceneSelect(TableEntity, SelectEntity):
    """Plays the scene you pick; shows the one played last."""

    @property
    def options(self) -> list[str]:
        """The scenes, in play order."""
        return [scene["name"] for scene in self.session.scenes.get("scenes", [])]

    @property
    def current_option(self) -> str | None:
        """The scene played last."""
        return self.session.scenes.get("current")

    async def async_select_option(self, option: str) -> None:
        """Play it."""
        await self.session.play_scene(option)
