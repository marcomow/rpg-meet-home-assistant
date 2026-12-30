"""What every entity of a table shares."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import BASE_URL, DOMAIN
from .session import TableSession


class TableEntity(Entity):
    """An entity of a followed table."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    # Unknown while no session is followed: only what follows the table sets this.
    _needs_session = True

    def __init__(self, session: TableSession, key: str) -> None:
        self.session = session
        self._attr_translation_key = key
        self._attr_unique_id = f"{session.entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, session.entry.unique_id or session.table)},
            name=session.entry.title,
            manufacturer="RPG Meet",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"{BASE_URL}/?room={session.table}",
        )

    @property
    def available(self) -> bool:
        """Whether the table is followed and answers."""
        return self.session.connected or not self._needs_session

    async def async_added_to_hass(self) -> None:
        """Follow the changes."""
        self.async_on_remove(self.session.on_change(self.async_write_ha_state))
