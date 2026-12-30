"""Whether anyone is at the table."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import TableEntity
from .session import RpgMeetConfigEntry


async def async_setup_entry(hass: HomeAssistant, entry: RpgMeetConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    """Add the sensor."""
    for session in entry.runtime_data.values():
        add([Occupied(session, "in_session")], config_subentry_id=session.subentry_id)


class Occupied(TableEntity, BinarySensorEntity):
    """On while someone is at the table."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    @property
    def is_on(self) -> bool:
        """Whether someone is there."""
        return bool(self.session.state.get("people"))
