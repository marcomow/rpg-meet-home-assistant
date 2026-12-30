"""RPG Meet: your home follows the game at your table."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.const import CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import RpgMeetClient
from .const import CONF_TABLE, DOMAIN
from .session import RpgMeetConfigEntry, TableSession

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ENTRY = {vol.Required("config_entry_id"): cv.string}


def _session(call: ServiceCall) -> TableSession:
    entry = call.hass.config_entries.async_get_entry(call.data["config_entry_id"])
    if entry is None or entry.domain != DOMAIN or not hasattr(entry, "runtime_data"):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_table")
    return entry.runtime_data


async def _play_sound(call: ServiceCall) -> None:
    await _session(call).act("POST", "/sounds/play", {"id": call.data["sound"]})


async def _set_ambience(call: ServiceCall) -> None:
    await _session(call).act("PUT", "/sounds", {"ambience": call.data["ambience"]})


async def _start_timer(call: ServiceCall) -> None:
    await _session(call).act("POST", "/trackers", {
        "kind": "timer", "name": call.data["name"],
        "size": int(call.data["duration"].total_seconds()), "run": True,
    })


async def _play_scene(call: ServiceCall) -> None:
    await _session(call).play_scene(call.data["scene"])


async def _roll(call: ServiceCall) -> ServiceResponse:
    return await _session(call).act("POST", "/rolls", {"formula": call.data["formula"]})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    hass.services.async_register(DOMAIN, "play_sound", _play_sound, vol.Schema({**ENTRY, vol.Required("sound"): cv.string}))
    hass.services.async_register(DOMAIN, "set_ambience", _set_ambience, vol.Schema({**ENTRY, vol.Required("ambience"): vol.All(cv.ensure_list, [cv.string])}))
    hass.services.async_register(DOMAIN, "start_timer", _start_timer, vol.Schema({**ENTRY, vol.Required("name"): cv.string, vol.Required("duration"): cv.positive_time_period}))
    hass.services.async_register(DOMAIN, "play_scene", _play_scene, vol.Schema({**ENTRY, vol.Required("scene"): vol.All(cv.string, vol.Length(min=1))}))
    hass.services.async_register(DOMAIN, "roll", _roll, vol.Schema({**ENTRY, vol.Required("formula"): cv.string}), supports_response=SupportsResponse.OPTIONAL)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry) -> bool:
    """Set up one table. Nothing is sent to RPG Meet until a session is followed."""
    client = RpgMeetClient(async_get_clientsession(hass), entry.data[CONF_TOKEN])
    entry.runtime_data = TableSession(hass, entry, client, entry.data[CONF_TABLE])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry) -> bool:
    """Stop following and unload."""
    await entry.runtime_data.stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
