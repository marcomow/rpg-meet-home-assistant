"""Following one table for the length of a session."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .api import RpgMeetAuthError, RpgMeetClient, RpgMeetError
from .const import EVERYONE_LEFT, LOGGER, NOBODY_CAME, NOTHING_HAPPENED

type RpgMeetConfigEntry = ConfigEntry[TableSession]

# Events that replace a part of the state as a whole.
PARTS = {
    "background.changed": "background",
    "initiative.changed": "initiative",
    "sounds.changed": "sounds",
}


class TableSession:
    """The table's state while a session is followed; nothing in between."""

    def __init__(self, hass: HomeAssistant, entry: RpgMeetConfigEntry, client: RpgMeetClient, table: str) -> None:
        self.hass = hass
        self.entry = entry
        self.client = client
        self.table = table
        self.following = False
        self.connected = False
        self.state: dict[str, Any] = {}
        self.scenes: dict[str, Any] = {}
        self._listeners: list[Callable[[], None]] = []
        self._event_listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self._task: asyncio.Task[None] | None = None
        self._stop_check: CALLBACK_TYPE | None = None
        self._started = self._last_change = dt_util.utcnow()
        self._empty_since: datetime | None = None
        self._someone_came = False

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
        if self.connected:
            await self._load_scenes()

    async def _load_scenes(self) -> None:
        try:
            self.scenes = await self.client.scenes(self.table)
        except RpgMeetError as err:
            LOGGER.debug("Scenes of %s: %s", self.table, err)
        self._changed()

    # ------------------------------------------------------------ following

    @callback
    def start(self) -> None:
        """Follow the table until the session is over."""
        if self.following:
            return
        self.following = True
        self._started = self._last_change = dt_util.utcnow()
        self._empty_since = None
        self._someone_came = False
        self._task = self.entry.async_create_background_task(self.hass, self._follow(), f"rpgmeet {self.table}")
        self._stop_check = async_track_time_interval(self.hass, self._check_over, timedelta(minutes=1))
        self._changed()

    async def stop(self) -> None:
        """Stop following."""
        task = self._end()
        if task and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    @callback
    def _end(self) -> asyncio.Task[None] | None:
        """Forget the session; answers with the task that still listens."""
        if not self.following:
            return None
        self.following = self.connected = False
        self.state = {}
        if self._stop_check:
            self._stop_check()
            self._stop_check = None
        task, self._task = self._task, None
        self._changed()
        return task

    async def _check_over(self, now: datetime) -> None:
        """Stop when nobody came, everyone left or nothing happens any more."""
        if self.connected:
            if self.state.get("people"):
                self._empty_since = None
            elif self._someone_came and self._empty_since is None:
                self._empty_since = now
        over = (
            (not self._someone_came and now - self._started >= NOBODY_CAME)
            or (self._empty_since is not None and now - self._empty_since >= EVERYONE_LEFT)
            or now - self._last_change >= NOTHING_HAPPENED
        )
        if over:
            LOGGER.debug("The session at %s is over", self.table)
            await self.stop()

    async def _follow(self) -> None:
        """Listen, and connect again when the connection drops."""
        wait = 1
        while True:
            try:
                async for message in self.client.listen(self.table):
                    wait = 1
                    self.apply(message["event"], message.get("data"))
                    if message["event"] == "connected":
                        # On the side: a closing message must not wait for it.
                        self.entry.async_create_background_task(self.hass, self._load_scenes(), "rpgmeet scenes")
            except RpgMeetAuthError:
                self.entry.async_start_reauth(self.hass)
                self._end()
                return
            except RpgMeetError as err:
                LOGGER.debug("Live events of %s: %s", self.table, err)
                if err.code in ("refused", "replaced"):
                    LOGGER.warning("Cannot follow the table %s: %s", self.table, err)
                    self._end()
                    return
            if self.connected:
                # The state is kept to tell, once connected again, whether anything changed.
                self.connected = False
                self._changed()
            await asyncio.sleep(wait + random.random())
            wait = min(wait * 2, 60)

    @callback
    def apply(self, event: str, data: Any) -> None:
        """Take in one live event."""
        if event == "connected":
            before, self.state = self.state, {"people": data["people"]}
            for name, value in data["state"].items():
                if part := PARTS.get(name):
                    self.state[part] = value
            self.connected = True
            changed = self.state != before
        elif part := PARTS.get(event):
            changed = True
            self.state[part] = data
        elif event in ("person.joined", "person.left", "person.changed"):
            changed = True
            people = self.state.get("people", [])
            if event == "person.changed":
                self.state["people"] = [data if p["peerId"] == data["peerId"] else p for p in people]
            else:
                self.state["people"] = [p for p in people if p["peerId"] != data["peerId"]]
                if event == "person.joined":
                    self.state["people"].append(data)
        elif event in ("roll.created", "sound.played"):
            changed = True
            for listener in list(self._event_listeners):
                listener(event, data)
        else:
            return
        if self.state.get("people"):
            self._someone_came = True
            self._empty_since = None
        if changed:
            self._last_change = dt_util.utcnow()
        self._changed()
