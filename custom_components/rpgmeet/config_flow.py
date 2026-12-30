"""Connecting an account and choosing its tables."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_TOKEN
from homeassistant.core import callback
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
from .const import BASE_URL, CONF_TABLES, DOMAIN, TABLE

TOKEN_SCHEMA = vol.Schema({
    vol.Required(CONF_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
})


def _options(tables: dict[str, str]) -> list[SelectOptionDict]:
    return [SelectOptionDict(value=k, label=v) for k, v in tables.items()]


class RpgMeetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for a token, then for the tables."""

    VERSION = 4

    def __init__(self) -> None:
        self._token = ""
        self._name = ""
        self._tables: dict[str, str] = {}
        self._owned: list[str] = []

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """Adding a table later."""
        return {TABLE: TableFlow}

    async def _load(self, token: str, errors: dict[str, str]) -> None:
        self._token = token.strip()
        client = RpgMeetClient(async_get_clientsession(self.hass), self._token)
        try:
            me = await client.me()
            self._tables, self._owned = await client.tables()
        except RpgMeetAuthError:
            errors["base"] = "invalid_auth"
        except RpgMeetError:
            errors["base"] = "cannot_connect"
        else:
            self._name = me.get("name") or "RPG Meet"
            await self.async_set_unique_id(me["id"], raise_on_progress=False)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            await self._load(user_input[CONF_TOKEN], errors)
            if not errors:
                self._abort_if_unique_id_configured()
                if self._tables:
                    return await self.async_step_tables()
                errors["base"] = "no_tables"
        return self.async_show_form(
            step_id="user", data_schema=TOKEN_SCHEMA, errors=errors, description_placeholders={"url": BASE_URL},
        )

    async def async_step_tables(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask which tables."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._name, data={CONF_TOKEN: self._token},
                subentries=[
                    ConfigSubentryData(data={}, subentry_type=TABLE, title=self._tables[t], unique_id=t)
                    for t in user_input[CONF_TABLES]
                ],
            )
        return self.async_show_form(step_id="tables", data_schema=vol.Schema({
            vol.Required(CONF_TABLES, default=self._owned or list(self._tables)[:1]): SelectSelector(
                SelectSelectorConfig(options=_options(self._tables), multiple=True, mode=SelectSelectorMode.LIST)),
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
                if self.unique_id == entry.unique_id:
                    return self.async_update_and_abort(entry, data_updates={CONF_TOKEN: self._token})
                errors["base"] = "other_account"
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=TOKEN_SCHEMA, errors=errors, description_placeholders={"url": BASE_URL},
        )


class TableFlow(ConfigSubentryFlow):
    """Add a table."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Ask which one."""
        entry = self._get_entry()
        try:
            tables, _ = await RpgMeetClient(async_get_clientsession(self.hass), entry.data[CONF_TOKEN]).tables()
        except RpgMeetError:
            return self.async_abort(reason="cannot_connect")
        chosen = {s.unique_id for s in entry.subentries.values()}
        tables = {k: v for k, v in tables.items() if k not in chosen}
        if not tables:
            return self.async_abort(reason="no_tables")
        if user_input is not None and (table := user_input[TABLE]) in tables:
            return self.async_create_entry(title=tables[table], data={}, unique_id=table)
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(TABLE): SelectSelector(SelectSelectorConfig(options=_options(tables), mode=SelectSelectorMode.LIST)),
        }))
