"""The music everyone at the table hears."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import TableEntity
from .session import RpgMeetConfigEntry

SOURCES = {
    "youtube": ("YouTube", "https://www.youtube.com/watch?v="),
    "spotify": ("Spotify", "https://open.spotify.com/"),
    "tabletopaudio": ("Tabletop Audio", "https://tabletopaudio.com/index.html?"),
}


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the player."""
    for session in entry.runtime_data.values():
        add([Music(session, "music")], config_subentry_id=session.subentry_id)


class Music(TableEntity, MediaPlayerEntity):
    """Plays on everyone's own device, not in this home."""

    _attr_media_content_type = MediaType.MUSIC
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.SEEK | MediaPlayerEntityFeature.PLAY_MEDIA
    )

    @property
    def _music(self) -> dict[str, Any]:
        return self.session.state.get("music") or {}

    @property
    def _source(self) -> tuple[str, str]:
        return SOURCES.get((self._music.get("media") or {}).get("provider", ""), ("", ""))

    @property
    def state(self) -> MediaPlayerState:
        """Idle when nothing is shared."""
        if not self._music.get("media"):
            return MediaPlayerState.IDLE
        return MediaPlayerState.PLAYING if self._music.get("playing") else MediaPlayerState.PAUSED

    @property
    def app_name(self) -> str | None:
        """Where the music comes from; its title is not told."""
        return self._source[0] or None

    @property
    def media_content_id(self) -> str | None:
        """The link."""
        media = self._music.get("media")
        return self._source[1] + media["id"] if media and self._source[1] else None

    @property
    def media_position(self) -> int | None:
        """Seconds, at the time below."""
        return int(self._music.get("position", 0)) if self._music.get("media") else None

    @property
    def media_position_updated_at(self) -> datetime | None:
        """When the position was read."""
        return dt_util.utc_from_timestamp(self._music["at"] / 1000) if self._music.get("media") else None

    async def _set(self, **change: Any) -> None:
        await self.session.act("PUT", "/music", change)

    async def async_media_play(self) -> None:
        """Play."""
        await self._set(playing=True)

    async def async_media_pause(self) -> None:
        """Pause."""
        await self._set(playing=False)

    async def async_media_stop(self) -> None:
        """Take the music away."""
        await self._set(media=None)

    async def async_media_seek(self, position: float) -> None:
        """Go to a position in seconds."""
        await self._set(position=position)

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        """Share a YouTube or Spotify link."""
        await self._set(url=media_id, playing=True)
