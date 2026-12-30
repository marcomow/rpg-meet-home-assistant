"""Constants for RPG Meet."""

from datetime import timedelta
from logging import getLogger

DOMAIN = "rpgmeet"
LOGGER = getLogger(__package__)
BASE_URL = "https://rpgmeet.app"

CONF_TABLE = "table"

# When following a session stops by itself.
NOBODY_CAME = timedelta(hours=1)
EVERYONE_LEFT = timedelta(minutes=15)
NOTHING_HAPPENED = timedelta(hours=3)

SOUND_EFFECTS = [
    "door-creak", "door-slam", "knock", "sword-clash", "arrow", "punch",
    "explosion", "thunder", "spell", "roar", "wolf-howl", "horse", "scream",
    "bell", "war-horn", "coins", "glass", "heartbeat",
]
