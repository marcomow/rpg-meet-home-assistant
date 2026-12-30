"""Constants for RPG Meet."""

from logging import getLogger

DOMAIN = "rpgmeet"
LOGGER = getLogger(__package__)
BASE_URL = "https://rpgmeet.app"

CONF_TABLES = "tables"
# The type of a subentry.
TABLE = "table"

BACKGROUNDS = ["none", "wood", "felt", "slate", "parchment", "starry", "tavern"]
AMBIENCES = [
    "rain", "storm", "wind", "forest-day", "forest-night", "campfire",
    "tavern", "market", "cave", "sea", "river", "battle",
]
SOUND_EFFECTS = [
    "door-creak", "door-slam", "knock", "sword-clash", "arrow", "punch",
    "explosion", "thunder", "spell", "roar", "wolf-howl", "horse", "scream",
    "bell", "war-horn", "coins", "glass", "heartbeat",
]
