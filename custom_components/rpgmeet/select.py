"""Lists to pick from: a saved scene, the background, the ambience."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import AMBIENCES, BACKGROUNDS
from .entity import TableEntity
from .session import RpgMeetConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the lists."""
    for session in entry.runtime_data.values():
        add(
            [SceneSelect(session, "scene"), BackgroundSelect(session, "background"), AmbienceSelect(session, "ambience")],
            config_subentry_id=session.subentry_id,
        )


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


class BackgroundSelect(TableEntity, SelectEntity):
    """What is behind the videos."""

    @property
    def current_option(self) -> str:
        """The background now."""
        return (self.session.state.get("background") or {}).get("id", "none")

    @property
    def options(self) -> list[str]:
        """The built-in ones, and the table's own picture while it shows."""
        return BACKGROUNDS if self.current_option in BACKGROUNDS else [*BACKGROUNDS, self.current_option]

    async def async_select_option(self, option: str) -> None:
        """Show it."""
        if option in BACKGROUNDS:
            await self.session.act("PUT", "/background", {"id": option})


class AmbienceSelect(TableEntity, SelectEntity):
    """The ambience loop started last; picking one plays it alone."""

    @property
    def _sounds(self) -> dict[str, Any]:
        return self.session.state.get("sounds") or {}

    @property
    def _own(self) -> dict[str, str]:
        return {s["id"]: s["name"] for s in self._sounds.get("own", []) if s.get("kind") == "ambience"}

    @property
    def options(self) -> list[str]:
        """The built-in loops, and those the table added."""
        return list(dict.fromkeys(["none", *AMBIENCES, *self._own.values()]))

    @property
    def current_option(self) -> str | None:
        """With rain and a tavern playing, the lights follow one of them."""
        playing = self._sounds.get("ambience") or ["none"]
        return self._own.get(playing[-1], playing[-1])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """All that plays."""
        return {"playing": [self._own.get(i, i) for i in self._sounds.get("ambience", [])]}

    async def async_select_option(self, option: str) -> None:
        """Play it."""
        loop = option if option in AMBIENCES else next((i for i, name in self._own.items() if name == option), None)
        await self.session.act("PUT", "/sounds", {"ambience": [loop] if loop else []})
