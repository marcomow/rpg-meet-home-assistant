"""RPG Meet: your home follows the game at your table."""

from __future__ import annotations

from types import MappingProxyType

import voluptuous as vol
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import CONF_DEVICE_ID, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import RpgMeetClient
from .const import DOMAIN, TABLE
from .session import RpgMeetConfigEntry, TableSession

PLATFORMS = [
    Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.MEDIA_PLAYER, Platform.SELECT, Platform.SENSOR,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

DEVICE = {vol.Required(CONF_DEVICE_ID): cv.string}


def _session(call: ServiceCall) -> TableSession:
    device = dr.async_get(call.hass).async_get(call.data[CONF_DEVICE_ID])
    for entry in call.hass.config_entries.async_loaded_entries(DOMAIN):
        for session in entry.runtime_data.values():
            if device and (DOMAIN, f"{entry.unique_id}_{session.table}") in device.identifiers:
                return session
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_table")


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
    return await _session(call).act("POST", "/rolls", {"formula": call.data["formula"], "hidden": call.data["secret"]})


async def _set_picture(call: ServiceCall) -> None:
    picture = call.data["picture"]
    await _session(call).act("PUT", "/background", {
        "id": "custom", "image": picture if picture.startswith("https://") else f"find: {picture}",
    })


async def _change_tracker(call: ServiceCall) -> None:
    session = _session(call)
    name = call.data["name"].casefold()
    trackers = (session.state.get("trackers") or {}).get("trackers", [])
    found = next((t["id"] for t in trackers if t["name"].casefold() == name), None)
    if not found:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_tracker", translation_placeholders={"name": call.data["name"]})
    await session.act("PATCH", f"/trackers/{found}", {k: call.data[k] for k in ("by", "value") if k in call.data})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    hass.services.async_register(DOMAIN, "play_sound", _play_sound, vol.Schema({**DEVICE, vol.Required("sound"): cv.string}))
    hass.services.async_register(DOMAIN, "set_ambience", _set_ambience, vol.Schema({**DEVICE, vol.Required("ambience"): vol.All(cv.ensure_list, [cv.string])}))
    hass.services.async_register(DOMAIN, "start_timer", _start_timer, vol.Schema({**DEVICE, vol.Required("name"): cv.string, vol.Required("duration"): cv.positive_time_period}))
    hass.services.async_register(DOMAIN, "play_scene", _play_scene, vol.Schema({**DEVICE, vol.Required("scene"): vol.All(cv.string, vol.Length(min=1))}))
    hass.services.async_register(DOMAIN, "roll", _roll, vol.Schema({
        **DEVICE, vol.Required("formula"): cv.string, vol.Optional("secret", default=False): cv.boolean,
    }), supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "set_picture", _set_picture, vol.Schema({**DEVICE, vol.Required("picture"): cv.string}))
    hass.services.async_register(DOMAIN, "change_tracker", _change_tracker, vol.Schema(vol.All(
        {**DEVICE, vol.Required("name"): cv.string, vol.Exclusive("by", "change"): vol.Coerce(int), vol.Exclusive("value", "change"): cv.positive_int},
        cv.has_at_least_one_key("by", "value"),
    )))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry) -> bool:
    """Set up the chosen tables, each a device."""
    client = RpgMeetClient(async_get_clientsession(hass), entry.data[CONF_TOKEN])
    entry.runtime_data = {str(s.unique_id): TableSession(hass, entry, client, s) for s in entry.subentries.values()}
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for session in entry.runtime_data.values():
        session.start()
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: RpgMeetConfigEntry) -> None:
    """A table was added, renamed or removed, or the token is new."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_migrate_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry) -> bool:
    """Tables were an option before the first release; now each is a subentry."""
    if entry.version == 3:
        # They come back under their table, with the same names.
        devices = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
            devices.async_remove_device(device.id)
        for table, title in entry.options["tables"].items():
            hass.config_entries.async_add_subentry(
                entry, ConfigSubentry(data=MappingProxyType({}), subentry_type=TABLE, title=title, unique_id=table))
        hass.config_entries.async_update_entry(entry, options={}, version=4)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry) -> bool:
    """Unload; Home Assistant ends the connections."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
