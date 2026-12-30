"""The RPG Meet API: calls and live events."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType, WSServerHandshakeError

from .const import BASE_URL

# The live events this integration uses.
EVENTS = [
    "background.changed", "initiative.changed", "music.changed", "nextSession.changed", "person.changed",
    "person.joined", "person.left", "roll.created", "sound.played", "sounds.changed", "spotlight.changed",
    "trackers.changed",
]
# Refusals that trying again soon does not change (a locked table); any other is tried again.
REFUSED = {403: "refused", 404: "refused", 422: "refused"}
CLOSE_REPLACED, CLOSE_GONE, CLOSE_TOKEN, CLOSE_REMOVED = 4003, 4004, 4005, 4006


class RpgMeetError(Exception):
    """RPG Meet refused a call or could not be reached."""

    def __init__(self, message: str, code: str = "unreachable") -> None:
        super().__init__(message)
        self.code = code


class RpgMeetAuthError(RpgMeetError):
    """The token is wrong or was removed."""


class RpgMeetClient:
    """One account's access, by its token."""

    def __init__(self, session: ClientSession, token: str) -> None:
        self._session = session
        self._headers = {"Authorization": f"Bearer {token}"}

    async def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            async with self._session.request(
                method, f"{BASE_URL}/api/v1{path}", json=body, headers=self._headers,
                timeout=ClientTimeout(total=15),
            ) as res:
                data = await res.json(content_type=None)
                status = res.status
        except (ClientError, TimeoutError, ValueError) as err:
            raise RpgMeetError(f"RPG Meet did not answer: {err}") from err
        if status < 400:
            return data
        error = data.get("error") if isinstance(data, dict) else None
        error = error if isinstance(error, dict) else {}
        kind = RpgMeetAuthError if status == 401 else RpgMeetError
        raise kind(error.get("message", f"HTTP {status}"), error.get("code", str(status)))

    async def me(self) -> dict[str, Any]:
        """The account: id and name."""
        return await self._call("GET", "/me")

    async def tables(self) -> tuple[dict[str, str], list[str]]:
        """Tables this token reaches, name or id -> title, and which of them the account owns."""
        data = await self._call("GET", "/me/tables")
        found: dict[str, str] = {}
        for t in data["owned"]:
            if t.get("name"):
                found[t["name"]] = t.get("label") or t["name"]
        owned = list(found)
        for t in data["recent"]:
            key = t["name"] or t["table"]
            found.setdefault(key, t.get("label") or key)
        return found, owned

    async def act(self, table: str, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        """Run an action at the table."""
        return await self._call(method, f"/tables/{quote(table, safe='')}{path}", body or {})

    async def scenes(self, table: str) -> dict[str, Any]:
        """This account's saved scenes at the table, and the one played last."""
        return await self._call("GET", f"/tables/{quote(table, safe='')}/scenes")

    async def listen(self, table: str) -> AsyncGenerator[dict[str, Any]]:
        """Yield the table's live events until the connection ends; "connected" comes first."""
        url = f"{BASE_URL}/api/v1/tables/{quote(table, safe='')}/events?events={','.join(EVENTS)}"
        try:
            async with self._session.ws_connect(url, headers=self._headers, heartbeat=45) as ws:
                async for message in ws:
                    if message.type is WSMsgType.TEXT:
                        yield json.loads(message.data)
                code = ws.close_code
        except WSServerHandshakeError as err:
            kind = RpgMeetAuthError if err.status == 401 else RpgMeetError
            raise kind(f"RPG Meet refused the connection ({err.status})", REFUSED.get(err.status, str(err.status))) from err
        except (ClientError, TimeoutError, ValueError) as err:
            raise RpgMeetError(f"RPG Meet did not answer: {err}") from err
        if code == CLOSE_TOKEN:
            raise RpgMeetAuthError("The token was removed or has expired", "unauthorized")
        if code in (CLOSE_REPLACED, CLOSE_GONE, CLOSE_REMOVED):
            raise RpgMeetError("RPG Meet closed the connection", "closed")
