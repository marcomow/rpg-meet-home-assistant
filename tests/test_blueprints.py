"""The ready-made automations run with real entity states."""

import asyncio
import shutil
from pathlib import Path

import pytest
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_mock_service

SOURCE = Path(__file__).parent.parent / "blueprints/automation/rpgmeet"


@pytest.fixture
def config_dir(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    shutil.copytree(SOURCE, tmp_path / "blueprints/automation/rpgmeet")


async def use(hass, name: str, **inputs) -> None:
    assert await async_setup_component(hass, "automation", {"automation": {"use_blueprint": {"path": f"rpgmeet/{name}.yaml", "input": inputs}}})
    await hass.async_block_till_done()
    assert hass.states.async_all("automation")[0].state == "on"


async def test_ambience(hass, config_dir) -> None:
    on = async_mock_service(hass, "light", "turn_on")
    hass.states.async_set("select.a", "none")
    await use(hass, "lights_follow_ambience", ambience="select.a", lights={"entity_id": "light.x"})
    hass.states.async_set("select.a", "forest-night")
    await hass.async_block_till_done()
    hass.states.async_set("select.a", "own-1234abcd")
    await hass.async_block_till_done()
    for state in ("unavailable", "storm"):
        hass.states.async_set("select.a", state)
        await hass.async_block_till_done()
    assert [c.data["rgb_color"] for c in on] == [[20, 80, 60], [255, 200, 140]]


async def test_flash(hass, config_dir) -> None:
    on = async_mock_service(hass, "light", "turn_on")
    async_mock_service(hass, "scene", "create")
    async_mock_service(hass, "scene", "turn_on")
    hass.states.async_set("event.r", "unknown")
    await use(hass, "flash_natural_20", roll="event.r", lights=["light.x"])
    hass.states.async_set("event.r", "2026-01-01T00:00:00", {"event_type": "roll"})
    await hass.async_block_till_done()
    assert not on
    hass.states.async_set("event.r", "2026-01-01T00:00:01", {"event_type": "natural_20"})
    await asyncio.sleep(0.05)
    assert on[0].data["rgb_color"] == [255, 190, 0]
    await hass.services.async_call("automation", "turn_off", {"entity_id": hass.states.async_all("automation")[0].entity_id}, blocking=True)


async def test_turn(hass, config_dir) -> None:
    on = async_mock_service(hass, "light", "turn_on")
    off = async_mock_service(hass, "light", "turn_off")
    hass.states.async_set("sensor.t", "none")
    await use(hass, "light_on_turn", turn="sensor.t", player="Ada", light={"entity_id": "light.x"})
    hass.states.async_set("sensor.t", "Thorin", {"player": "Ada", "round": 1})
    await hass.async_block_till_done()
    assert len(on) == 1
    # A restart or a lost connection changes nothing.
    for state in ("unavailable", "Thorin"):
        hass.states.async_set("sensor.t", state, {"player": "Ada", "round": 1})
        await hass.async_block_till_done()
    assert (len(on), len(off)) == (1, 0)
    hass.states.async_set("sensor.t", "Goblin", {"player": "Bo", "round": 1})
    await hass.async_block_till_done()
    assert len(off) == 1
    # Not this player's turn before either: the light is left alone.
    hass.states.async_set("sensor.t", "Orc", {"player": "Bo", "round": 1})
    await hass.async_block_till_done()
    assert len(off) == 1
