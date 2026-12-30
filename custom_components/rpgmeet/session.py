"""Listening to one table."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .api import RpgMeetAuthError, RpgMeetClient, RpgMeetError
from .const import LOGGER

type RpgMeetConfigEntry = ConfigEntry[dict[str, TableSession]]

# Events that replace a part of the state as a whole.
PARTS = {
    "background.changed": "background",
    "initiative.changed": "initiative",
    "music.changed": "music",
    "nextSession.changed": "next_session",
    "sounds.changed": "sounds",
    "spotlight.changed": "spotlight",
    "trackers.changed": "trackers",
}
# After these the saved scenes are read again, once things are quiet for a moment (seconds).
RELOADS_SCENES = {"connected", "background.changed", "sounds.changed", "person.joined", "person.left"}
SCENES_DELAY = 1
# Before asking again at a table that is locked, or that the account may not enter (seconds).
REFUSED_WAIT = 3600


class TableSession:
    """One table, as its live events tell it."""

    def __init__(self, hass: HomeAssistant, entry: RpgMeetConfigEntry, client: RpgMeetClient, subentry: ConfigSubentry) -> None:
        self.hass = hass
        self.entry = entry
        self.client = client
        self.subentry_id = subentry.subentry_id
        self.table = str(subentry.unique_id)
        self.title = subentry.title
        self.connected = False
        self.state: dict[str, Any] = {}
        self.scenes: dict[str, Any] = {}
        self.last_roll: dict[str, Any] = {}
        self._listeners: list[Callable[[], None]] = []
        self._event_listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self._scenes_task: asyncio.Task[None] | None = None

    # ------------------------------------------------------------ entities

    @callback
    def on_change(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `listener` whenever the state changes."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def on_event(self, listener: Callable[[str, dict[str, Any]], None]) -> CALLBACK_TYPE:
        """Call `listener` for what happens once: a roll, a sound."""
        self._event_listeners.append(listener)
        return lambda: self._event_listeners.remove(listener)

    @callback
    def _changed(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _tell(self, event: str, data: dict[str, Any]) -> None:
        for listener in list(self._event_listeners):
            listener(event, data)

    async def act(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        """Do something at the table; gives its answer."""
        try:
            return await self.client.act(self.table, method, path, body)
        except RpgMeetAuthError as err:
            self.entry.async_start_reauth(self.hass)
            raise HomeAssistantError(str(err)) from err
        except RpgMeetError as err:
            raise HomeAssistantError(str(err)) from err

    async def play_scene(self, name: str | None = None) -> None:
        """Play a saved scene, or the next one."""
        await self.act("POST", f"/scenes/{quote(name, safe='')}/apply" if name else "/scenes/next")
        self._refresh_scenes()

    @callback
    def _refresh_scenes(self) -> None:
        if self._scenes_task:
            self._scenes_task.cancel()
        self._scenes_task = self.entry.async_create_background_task(self.hass, self._load_scenes(), "rpgmeet scenes")

    async def _load_scenes(self) -> None:
        await asyncio.sleep(SCENES_DELAY)
        try:
            self.scenes = await self.client.scenes(self.table)
        except RpgMeetError as err:
            LOGGER.debug("Scenes of %s: %s", self.table, err)
        self._changed()

    # ------------------------------------------------------------ listening

    @callback
    def start(self) -> None:
        """Listen for as long as the entry is loaded."""
        self.entry.async_create_background_task(self.hass, self._listen(), f"rpgmeet {self.table}")

    async def _listen(self) -> None:
        """Listen, and connect again when the connection drops."""
        wait = 1
        while True:
            try:
                async for message in self.client.listen(self.table):
                    wait = 1
                    self.apply(message["event"], message.get("data"))
            except RpgMeetAuthError:
                self.entry.async_start_reauth(self.hass)
                self._lost()
                return
            except RpgMeetError as err:
                LOGGER.debug("Live events of %s: %s", self.table, err)
                if err.code == "closed":
                    LOGGER.warning("No longer listening to the table %s: it is gone, you were removed or too many connections are open", self.table)
                    self._lost()
                    return
                if err.code == "refused":
                    wait = REFUSED_WAIT
            # A short break, such as an update of RPG Meet, must not set off automations.
            if wait > 4:
                self._lost()
            await asyncio.sleep(wait + random.random())
            wait = min(wait * 2, 60)

    @callback
    def _lost(self) -> None:
        if self.connected:
            self.connected = False
            self._changed()

    @callback
    def apply(self, event: str, data: Any) -> None:
        """Take in one live event."""
        if event == "connected":
            self.state = {"people": data["people"]}
            for name, value in data["state"].items():
                if part := PARTS.get(name):
                    self.state[part] = value
            self.connected = True
        elif part := PARTS.get(event):
            self.state[part] = data
        elif event in ("person.joined", "person.left", "person.changed"):
            people = self.state.get("people", [])
            if event == "person.changed":
                self.state["people"] = [data if p["peerId"] == data["peerId"] else p for p in people]
            else:
                self.state["people"] = [p for p in people if p["peerId"] != data["peerId"]]
                if event == "person.joined":
                    self.state["people"].append(data)
                self._tell(event, data)
        elif event == "roll.created":
            # Secret rolls are never sent; one must not light up the room if it ever were.
            if data.get("hidden") or not data.get("dice"):
                return
            self.last_roll = data
            self._tell(event, data)
        elif event == "sound.played":
            self._tell(event, data)
        else:
            return
        # Saving a scene is told to nobody: read the list again whenever something moves at the table.
        if event in RELOADS_SCENES:
            self._refresh_scenes()
        self._changed()
