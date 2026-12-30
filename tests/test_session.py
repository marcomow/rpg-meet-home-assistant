"""Following a session."""

import asyncio
from datetime import timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.rpgmeet import session as session_module
from custom_components.rpgmeet.event import natural

SWITCH = "switch.dragons_follow_session"


async def until(check) -> None:
    """Wait for real network traffic with the fake table."""
    async with asyncio.timeout(5):
        while not check():
            await asyncio.sleep(0.01)


async def turn(hass, on: bool) -> None:
    await hass.services.async_call("switch", "turn_on" if on else "turn_off", {"entity_id": SWITCH}, blocking=True)


@pytest.fixture
def state(hass):
    return lambda entity: hass.states.get(entity).state


async def test_follow(hass, table, entry, state) -> None:
    assert table.connections == 0
    assert state(SWITCH) == "off"
    assert state("sensor.dragons_ambience") == "unavailable"
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_ambience") == "storm")
    assert state("sensor.dragons_turn") == "Goblin"
    assert state("sensor.dragons_background") == "tavern"
    assert state("sensor.dragons_people") == "1"
    assert state("binary_sensor.dragons_in_session") == "on"

    await table.send("sounds.changed", {"ambience": [], "by": "Ada", "own": []})
    await until(lambda: state("sensor.dragons_ambience") == "none")
    await table.send("something.new", {"x": 1})
    await table.send("roll.created", {"id": 1, "by": {"nickname": "Ada"}, "total": 23, "dice": [{"die": "D20", "name": "d20", "sides": 20, "values": [20]}]})
    await until(lambda: state("event.dragons_roll") not in ("unknown", "unavailable"))
    assert hass.states.get("event.dragons_roll").attributes["event_type"] == "natural_20"
    await table.send("sound.played", {"id": "thunder", "by": "Ada"})
    await until(lambda: hass.states.get("event.dragons_sound_effect").attributes["event_type"] == "thunder")
    await table.send("person.joined", {"peerId": "p2", "nickname": "Bo"})
    await until(lambda: state("sensor.dragons_people") == "2")
    await table.send("person.left", {"peerId": "p1", "nickname": "Ada"})
    await until(lambda: hass.states.get("sensor.dragons_people").attributes["names"] == ["Bo"])

    await turn(hass, False)
    assert state("sensor.dragons_ambience") == "unavailable"
    await until(lambda: table.sockets[-1].closed)


async def test_reconnects(hass, table, entry, state, monkeypatch) -> None:
    monkeypatch.setattr(session_module.random, "random", lambda: -0.99)
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "1")
    await table.close()
    await until(lambda: table.connections == 2 and state("sensor.dragons_people") == "1")


@pytest.mark.parametrize("code", [4003, 4004, 4006])
async def test_told_to_go(hass, table, entry, state, code) -> None:
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "1")
    await table.close(code)
    await until(lambda: state(SWITCH) == "off")
    assert table.connections == 1


async def test_token_revoked(hass, table, entry, state) -> None:
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "1")
    await table.close(4005)
    await until(lambda: state(SWITCH) == "off")
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_refused(hass, table, entry, state) -> None:
    table.refuse = 403
    await turn(hass, True)
    await until(lambda: state(SWITCH) == "off")
    assert table.connections == 1


async def after(hass, entry, delta: timedelta) -> None:
    """The check that runs every minute, as if `delta` had passed."""
    await entry.runtime_data._check_over(dt_util.utcnow() + delta)
    await hass.async_block_till_done()


async def test_ends_when_everyone_left(hass, table, entry, state) -> None:
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "1")
    await table.send("person.left", {"peerId": "p1", "nickname": "Ada"})
    await until(lambda: state("sensor.dragons_people") == "0")
    await after(hass, entry, timedelta())
    await after(hass, entry, timedelta(minutes=14))
    assert state(SWITCH) == "on"
    await after(hass, entry, timedelta(minutes=16))
    assert state(SWITCH) == "off"


async def test_ends_when_nobody_came(hass, table, entry, state) -> None:
    table.people = []
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "0")
    await after(hass, entry, timedelta(minutes=59))
    assert state(SWITCH) == "on"
    await after(hass, entry, timedelta(hours=1, minutes=1))
    assert state(SWITCH) == "off"


async def test_ends_when_nothing_happens(hass, table, entry, state) -> None:
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "1")
    await after(hass, entry, timedelta(hours=2, minutes=59))
    assert state(SWITCH) == "on"
    await after(hass, entry, timedelta(hours=3, minutes=1))
    assert state(SWITCH) == "off"


async def test_actions(hass, table, entry) -> None:
    await hass.services.async_call("button", "press", {"entity_id": "button.dragons_next_scene"}, blocking=True)
    target = {"config_entry_id": entry.entry_id}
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
    await turn(hass, True)
    await until(lambda: state("select.dragons_scene") == "Tavern")
    assert hass.states.get("select.dragons_scene").attributes["options"] == ["Tavern", "Boss / fight"]
    table.scenes["current"] = "Boss / fight"
    await hass.services.async_call("select", "select_option", {"entity_id": "select.dragons_scene", "option": "Boss / fight"}, blocking=True)
    assert table.calls == [("POST", "/tables/dragons/scenes/Boss / fight/apply", {})]
    assert state("select.dragons_scene") == "Boss / fight"


async def test_roll_and_play_scene_actions(hass, table, entry) -> None:
    target = {"config_entry_id": entry.entry_id}
    await hass.services.async_call("button", "press", {"entity_id": "button.dragons_roll_a_d20"}, blocking=True)
    result = await hass.services.async_call("rpgmeet", "roll", {**target, "formula": "2d6+3"}, blocking=True, return_response=True)
    await hass.services.async_call("rpgmeet", "play_scene", {**target, "scene": "Tavern"}, blocking=True)
    assert result == {"total": 17}
    assert table.calls == [
        ("POST", "/tables/dragons/rolls", {"formula": "d20"}),
        ("POST", "/tables/dragons/rolls", {"formula": "2d6+3"}),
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


async def test_unload(hass, table, entry, state) -> None:
    await turn(hass, True)
    await until(lambda: state("sensor.dragons_people") == "1")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await until(lambda: table.sockets[-1].closed)
