"""Setting up a table."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import RpgMeetAuthError, RpgMeetClient, RpgMeetError
from .const import BASE_URL, CONF_TABLE, DOMAIN

TOKEN_SCHEMA = vol.Schema({
    vol.Required(CONF_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
})


class RpgMeetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for a token, then for one of its tables."""

    def __init__(self) -> None:
        self._token = ""
        self._tables: dict[str, str] = {}

    async def _load(self, token: str, errors: dict[str, str]) -> None:
        self._token = token.strip()
        try:
            self._tables = await RpgMeetClient(async_get_clientsession(self.hass), self._token).tables()
        except RpgMeetAuthError:
            errors["base"] = "invalid_auth"
        except RpgMeetError:
            errors["base"] = "cannot_connect"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            await self._load(user_input[CONF_TOKEN], errors)
            if not errors:
                if self._tables:
                    return await self.async_step_table()
                errors["base"] = "no_tables"
        return self.async_show_form(
            step_id="user", data_schema=TOKEN_SCHEMA, errors=errors, description_placeholders={"url": BASE_URL},
        )

    async def async_step_table(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask which table."""
        if user_input is not None:
            table = user_input[CONF_TABLE]
            await self.async_set_unique_id(table)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=self._tables[table], data={CONF_TOKEN: self._token, CONF_TABLE: table})
        options = [SelectOptionDict(value=k, label=v) for k, v in self._tables.items()]
        return self.async_show_form(step_id="table", data_schema=vol.Schema({
            vol.Required(CONF_TABLE, default=options[0]["value"]): SelectSelector(
                SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)),
        }))

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The token stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a new token."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            await self._load(user_input[CONF_TOKEN], errors)
            if not errors:
                if entry.data[CONF_TABLE] in self._tables:
                    return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: self._token})
                errors["base"] = "other_table"
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=TOKEN_SCHEMA, errors=errors,
            description_placeholders={"url": BASE_URL, "table": entry.title},
        )
