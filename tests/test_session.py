"""Following a session."""

import asyncio
from types import MappingProxyType

import pytest
from homeassistant.config_entries import ConfigSubentry
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.rpgmeet import session as session_module
from custom_components.rpgmeet.dice import natural, text

PEOPLE = "sensor.dragons_people"


async def until(check) -> None:
    """Wait for real network traffic with the fake table."""
    async with asyncio.timeout(5):
        while not check():
            await asyncio.sleep(0.01)


def device(hass) -> dict[str, str]:
    """The table, as an action names it."""
    return {"device_id": er.async_get(hass).async_get("sensor.dragons_people").device_id}


@pytest.fixture
def state(hass):
    return lambda entity: hass.states.get(entity).state


async def test_follow(hass, table, entry, state) -> None:
    await until(lambda: state("select.dragons_ambience") == "storm")
    assert state("sensor.dragons_turn") == "Goblin"
    assert state("select.dragons_background") == "tavern"
    assert state("sensor.dragons_people") == "1"
    assert state("binary_sensor.dragons_in_session") == "on"

    await table.send("sounds.changed", {"ambience": [], "by": "Ada", "own": []})
    await until(lambda: state("select.dragons_ambience") == "none")
    await table.send("something.new", {"x": 1})
    await table.send("roll.created", {"id": 1, "by": {"nickname": "Ada"}, "total": 23, "dice": [{"die": "D20", "name": "d20", "sides": 20, "values": [20]}]})
    await until(lambda: state("event.dragons_roll") not in ("unknown", "unavailable"))
    roll = hass.states.get("event.dragons_roll").attributes
    assert roll["event_type"] == "natural_20"
    assert (roll["player"], roll["dice"], roll["results"]) == ("Ada", ["d20"], [{"die": "d20", "count": 1, "results": [20]}])
    assert state("sensor.dragons_last_roll") == roll["text"] == "1d20 (20) = 23"
    await table.send("sound.played", {"id": "thunder", "by": "Ada"})
    await until(lambda: hass.states.get("event.dragons_sound_effect").attributes["event_type"] == "thunder")
    await table.send("person.joined", {"peerId": "p2", "nickname": "Bo"})
    await until(lambda: state("sensor.dragons_people") == "2")
    await table.send("person.left", {"peerId": "p1", "nickname": "Ada"})
    await until(lambda: hass.states.get("sensor.dragons_people").attributes["names"] == ["Bo"])
    arrival = hass.states.get("event.dragons_arrivals").attributes
    assert (arrival["event_type"], arrival["player"]) == ("left", "Ada")

    assert await hass.config_entries.async_unload(entry.entry_id)
    await until(lambda: table.sockets[-1].closed)


async def test_reconnects(hass, table, entry, state, monkeypatch) -> None:
    monkeypatch.setattr(session_module.random, "random", lambda: -0.9)
    await until(lambda: state(PEOPLE) == "1")
    seen = []
    hass.bus.async_listen("state_changed", lambda e: seen.append(e.data["new_state"].state))
    await table.close()
    await until(lambda: table.connections == 2)
    await table.send("person.joined", {"peerId": "p2", "nickname": "Bo"})
    await until(lambda: state(PEOPLE) == "2")
    assert "unavailable" not in seen  # a short break sets off no automation


async def test_long_break(hass, table, entry, state, monkeypatch) -> None:
    monkeypatch.setattr(session_module.random, "random", lambda: -0.99)
    await until(lambda: state(PEOPLE) == "1")

    async def fast(seconds, sleep=asyncio.sleep):
        await sleep(min(seconds, 0.01))
    monkeypatch.setattr(session_module.asyncio, "sleep", fast)
    table.refuse = 500
    await table.close()
    await until(lambda: state(PEOPLE) == "unavailable")
    table.refuse = None
    await until(lambda: state(PEOPLE) == "1")


@pytest.mark.parametrize("code", [4003, 4004, 4006])
async def test_told_to_go(hass, table, entry, state, code) -> None:
    await until(lambda: state(PEOPLE) == "1")
    await table.close(code)
    await until(lambda: state(PEOPLE) == "unavailable")
    assert table.connections == 1


async def test_token_revoked(hass, table, entry, state) -> None:
    await until(lambda: state(PEOPLE) == "1")
    await table.close(4005)
    await until(lambda: state(PEOPLE) == "unavailable")
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_locked(hass, table, entry, state) -> None:
    await until(lambda: state(PEOPLE) == "1")
    table.refuse = 403
    await table.close(4008)
    await until(lambda: state(PEOPLE) == "unavailable")
    assert table.connections == 2


async def test_two_tables(hass, table, entry, state) -> None:
    hass.config_entries.async_add_subentry(entry, ConfigSubentry(data=MappingProxyType({}), subentry_type="table", title="One-shot", unique_id="abc-defg-hij"))
    await hass.async_block_till_done()
    await until(lambda: state(PEOPLE) == state("sensor.one_shot_people") == "1")
    assert set(table.at) == {"dragons", "abc-defg-hij"}
    await hass.services.async_call("button", "press", {"entity_id": "button.one_shot_next_turn"}, blocking=True)
    assert table.calls == [("POST", "/tables/abc-defg-hij/initiative/next", {})]


async def test_actions(hass, table, entry) -> None:
    await hass.services.async_call("button", "press", {"entity_id": "button.dragons_next_scene"}, blocking=True)
    target = device(hass)
    await hass.services.async_call("rpgmeet", "play_sound", {**target, "sound": "thunder"}, blocking=True)
    await hass.services.async_call("rpgmeet", "set_ambience", {**target, "ambience": ["rain"]}, blocking=True)
    await hass.services.async_call("rpgmeet", "start_timer", {**target, "name": "Door", "duration": {"minutes": 2}}, blocking=True)
    assert table.calls == [
        ("POST", "/tables/dragons/scenes/next", {}),
        ("POST", "/tables/dragons/sounds/play", {"id": "thunder"}),
        ("PUT", "/tables/dragons/sounds", {"ambience": ["rain"]}),
        ("POST", "/tables/dragons/trackers", {"kind": "timer", "name": "Door", "size": 120, "run": True}),
    ]
    table.token = "rpgm_new"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("button", "press", {"entity_id": "button.dragons_next_turn"}, blocking=True)


async def test_scenes(hass, table, entry, state) -> None:
    await until(lambda: state("select.dragons_scene") == "Tavern")
    assert hass.states.get("select.dragons_scene").attributes["options"] == ["Tavern", "Boss / fight"]
    table.scenes["current"] = "Boss / fight"
    await hass.services.async_call("select", "select_option", {"entity_id": "select.dragons_scene", "option": "Boss / fight"}, blocking=True)
    assert table.calls == [("POST", "/tables/dragons/scenes/Boss / fight/apply", {})]
    await until(lambda: state("select.dragons_scene") == "Boss / fight")


async def test_roll_and_play_scene_actions(hass, table, entry) -> None:
    target = device(hass)
    await hass.services.async_call("button", "press", {"entity_id": "button.dragons_roll_a_d20"}, blocking=True)
    result = await hass.services.async_call("rpgmeet", "roll", {**target, "formula": "2d6+3"}, blocking=True, return_response=True)
    await hass.services.async_call("rpgmeet", "play_scene", {**target, "scene": "Tavern"}, blocking=True)
    assert result == {"total": 17}
    assert table.calls == [
        ("POST", "/tables/dragons/rolls", {"formula": "d20"}),
        ("POST", "/tables/dragons/rolls", {"formula": "2d6+3", "hidden": False}),
        ("POST", "/tables/dragons/scenes/Tavern/apply", {}),
    ]


def test_natural() -> None:
    def roll(*values, **group):
        return {"dice": [{"name": "d20", "sides": 20, "values": list(values)}], "group": group}
    assert natural(roll(20)) == 20
    assert natural(roll(20, 3, total="lowest")) == 3
    assert natural(roll(20, 3, keep={"n": 1, "of": "highest"})) == 20
    assert natural(roll(20, 3)) is None
    # A 5e die (faces only) and a physical one (text, no sides).
    assert natural({"dice": [{"die": "OGL5eDie", "name": "d20", "sides": 20, "faces": [19]}]}) == 20
    assert natural({"dice": [{"die": "PolyDie", "name": "d20", "values": ["1"]}]}) == 1
    assert natural({"dice": [{"name": "d6", "sides": 6, "values": [1]}]}) is None


def test_text() -> None:
    assert text({"dice": [{"die": "PolyDie", "name": "d6", "count": 2, "values": [4, 3]}], "modifier": 3, "total": 10}) == "2d6 (4, 3) + 3 = 10"
    assert text({"dice": [{"die": "PolyDie", "name": "d20", "values": ["7"]}], "label": "Stealth", "modifier": -1, "total": 6}) == "Stealth: 1d20 (7) - 1 = 6"
    assert text({"dice": [{"die": "FudgeDie", "name": "fudge", "count": 4, "faces": [0, 2, 4, 5]}]}) == "4 fudge (+, -, 0, 0)"
    assert text({"dice": [{"die": "GenesysDie", "name": "boost", "count": 1, "faces": [2]}]}) == "1 boost"


async def test_more_of_the_table(hass, table, entry, state) -> None:
    await until(lambda: state("media_player.dragons_music") == "playing")
    music = hass.states.get("media_player.dragons_music").attributes
    assert (music["app_name"], music["media_content_id"]) == ("YouTube", "https://www.youtube.com/watch?v=abcdefghijk")
    assert state("sensor.dragons_spotlight") == "Ada"
    assert state("sensor.dragons_timer_ends") == "2026-01-01T00:01:00+00:00"
    assert state("sensor.dragons_next_session") == "2026-01-01T00:00:00+00:00"
    assert state("sensor.dragons_trackers") == "2"

    async def call(domain, service, **data):
        await hass.services.async_call(domain, service, data, blocking=True)
    await call("media_player", "media_pause", entity_id="media_player.dragons_music")
    await call("media_player", "play_media", entity_id="media_player.dragons_music", media_content_type="music", media_content_id="https://youtu.be/abcdefghijk")
    await call("select", "select_option", entity_id="select.dragons_background", option="starry")
    await call("select", "select_option", entity_id="select.dragons_ambience", option="cave")
    await call("select", "select_option", entity_id="select.dragons_ambience", option="none")
    await call("rpgmeet", "set_picture", **device(hass), picture="ruined castle")
    await call("rpgmeet", "change_tracker", **device(hass), name="alarm", by=1)
    assert table.calls == [
        ("PUT", "/tables/dragons/music", {"playing": False}),
        ("PUT", "/tables/dragons/music", {"url": "https://youtu.be/abcdefghijk", "playing": True}),
        ("PUT", "/tables/dragons/background", {"id": "starry"}),
        ("PUT", "/tables/dragons/sounds", {"ambience": ["cave"]}),
        ("PUT", "/tables/dragons/sounds", {"ambience": []}),
        ("PUT", "/tables/dragons/background", {"id": "custom", "image": "find: ruined castle"}),
        ("PATCH", "/tables/dragons/trackers/t1", {"by": 1}),
    ]
    with pytest.raises(HomeAssistantError):
        await call("rpgmeet", "change_tracker", **device(hass), name="nothing", by=1)
