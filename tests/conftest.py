"""A small RPG Meet for the tests."""

import json

import pytest
from aiohttp import WSCloseCode, web
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rpgmeet import api, session

TABLE = {"data": {}, "subentry_type": "table", "title": "dragons", "unique_id": "dragons"}
PERSON = {"peerId": "p1", "nickname": "Ada"}


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Load the integration from this repository."""


class FakeTable:
    """Answers as rpgmeet.app does (format of 2026-12-30)."""

    def __init__(self) -> None:
        self.people = [PERSON]
        self.state = {
            "background.changed": {"id": "tavern"},
            "sounds.changed": {"ambience": ["rain", "storm"], "by": "Ada", "own": []},
            "initiative.changed": {"entries": [{"id": "a", "name": "Goblin", "owner": "Ada"}], "turn": "a", "round": 2, "roster": []},
            "music.changed": {"media": {"provider": "youtube", "id": "abcdefghijk"}, "playing": True, "position": 3.5, "at": 1767225600000, "by": "Ada"},
            "trackers.changed": {"now": 0, "trackers": [
                {"id": "t1", "name": "Alarm", "kind": "clock", "value": 2, "size": 6},
                {"id": "t2", "name": "Door", "kind": "timer", "value": 0, "size": 60, "endsAt": 1767225660000},
            ]},
            "spotlight.changed": {"peerId": "p1"},
            "nextSession.changed": {"options": [{"at": 1767225600000, "yes": ["Ada"], "mine": True}], "picked": 1767225600000, "minutes": 180, "weekly": False},
        }
        self.scenes = {"scenes": [{"name": "Tavern"}, {"name": "Boss / fight"}], "current": "Tavern"}
        self.token = "rpgm_good"
        self.account = "u1"
        self.refuse: int | None = None
        self.sockets: list[web.WebSocketResponse] = []
        self.connections = 0
        self.at: list[str] = []
        self.calls: list[tuple[str, str, dict]] = []

    async def handle(self, request: web.Request) -> web.StreamResponse:
        """Any path under /api/v1."""
        path = request.path.removeprefix("/api/v1")
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return web.json_response({"error": {"code": "unauthorized", "message": "Missing or invalid token"}}, status=401)
        if path == "/me":
            return web.json_response({"id": self.account, "name": "Ada"})
        if path == "/me/tables":
            return web.json_response({
                "owned": [{"name": "dragons", "label": None}],
                "recent": [{"table": "dragons", "name": "dragons", "label": None}, {"table": "abc-defg-hij", "name": None, "label": "One-shot"}],
            })
        if path.endswith("/events"):
            self.connections += 1
            if self.refuse:
                return web.json_response({"error": {"code": "no", "message": "No"}}, status=self.refuse)
            ws = web.WebSocketResponse(timeout=0.1)
            await ws.prepare(request)
            self.sockets.append(ws)
            self.at.append(path.split("/")[2])
            await self.send("connected", {"events": [], "people": self.people, "state": self.state})
            async for _ in ws:
                pass
            return ws
        if request.method == "GET" and path.endswith("/scenes"):
            return web.json_response(self.scenes)
        self.calls.append((request.method, path, await request.json()))
        return web.json_response({"total": 17} if path.endswith("/rolls") else {})

    async def send(self, event: str, data) -> None:
        """Tell the last listener."""
        await self.sockets[-1].send_str(json.dumps({"v": 1, "table": "dragons", "event": event, "data": data, "at": 0}))

    async def close(self, code: int = WSCloseCode.GOING_AWAY) -> None:
        """Hang up."""
        await self.sockets[-1].close(code=code)


@pytest.fixture
async def table(aiohttp_server, socket_enabled, monkeypatch):
    """The fake server, in place of rpgmeet.app."""
    fake = FakeTable()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", fake.handle)
    server = await aiohttp_server(app)
    monkeypatch.setattr(api, "BASE_URL", str(server.make_url("")).rstrip("/"))
    return fake


@pytest.fixture
async def entry(hass, table, monkeypatch):
    """The table "dragons", set up."""
    monkeypatch.setattr(session, "SCENES_DELAY", 0)
    entry = MockConfigEntry(domain="rpgmeet", version=4, title="Ada", unique_id="u1", data={"token": "rpgm_good"}, subentries_data=[TABLE])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)
