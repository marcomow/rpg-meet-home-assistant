"""Reading a roll as RPG Meet tells it."""

from __future__ import annotations

from typing import Any

# Dice whose faces are symbols: the app reads them, a line of text cannot.
SYMBOL_DICE = {
    "AchtungCthulhuChallengeDie", "BrokenCompassDie", "BrokenCompassLuckCoin", "GenesysDie", "LFRDie",
    "MutantChroniclesDie", "OneRingFeatDie", "StarWarsDie", "ValravenDie",
}
SYMBOL_NAMES = {"plot die", "effect d6", "double edge", "double bane"}
COINS = {"Coin", "CallOfCthulhuCoin"}


def _signed(number: int) -> str:
    return f" - {-number}" if number < 0 else f" + {number}"


def results(die: dict[str, Any]) -> list[int | str]:
    """What these dice show; empty for symbols. Some games' dice come as faces, counted from 0; a physical die's as text."""
    if "values" in die:
        return [int(v) if str(v).isdecimal() else v for v in die["values"]]
    kind, faces = die.get("die"), die.get("faces") or []
    if kind in SYMBOL_DICE or die.get("name") in SYMBOL_NAMES:
        return []
    if kind in COINS:
        return ["tails" if face else "heads" for face in faces]
    if kind == "FudgeDie":
        return ["++--00"[face] for face in faces]
    if kind == "VampireDie":
        return [10 - face for face in faces]
    if die.get("name") == "steel d3":
        return [face % 3 + 1 for face in faces]
    return [face + 1 for face in faces]


def details(roll: dict[str, Any]) -> list[dict[str, Any]]:
    """Each kind of die in the roll: how many, and what each showed."""
    return [
        {
            "die": die.get("name"), "count": die.get("count") or len(die.get("values") or die.get("faces") or []),
            "results": results(die), **({"modifier": die["modifier"]} if die.get("modifier") else {}),
        }
        for die in roll.get("dice") or []
    ]


def text(roll: dict[str, Any]) -> str:
    """One line: "2d6 (4, 3) + 3 = 10"."""
    parts = []
    for die in details(roll):
        name = die["die"] or "die"
        line = f"{die['count']}{name}" if name[:1] == "d" and name[1:].isdecimal() else f"{die['count']} {name}"
        if die["results"]:
            line += f" ({', '.join(map(str, die['results']))})"
        parts.append(line + (_signed(die["modifier"]) if "modifier" in die else ""))
    line = " + ".join(parts) + (_signed(roll["modifier"]) if roll.get("modifier") else "")
    if roll.get("total") is not None:
        line += f" = {roll['total']}"
    # Home Assistant keeps at most 255 characters as a state.
    return (f"{roll['label']}: {line}" if roll.get("label") else line)[:255]


def natural(roll: dict[str, Any]) -> int | None:
    """The d20 that counts, before modifiers; None without one.

    shortcut: two d20s count only when the roll says which one to keep (the best or the worst);
    read the game's own success once the API tells it.
    """
    values = [
        v for die in roll.get("dice") or []
        if "d20" in die.get("name", "") and die.get("sides", 20) == 20
        for v in results(die) if isinstance(v, int)
    ]
    group = roll.get("group") or {}
    keep = group.get("keep") or {}
    how = keep.get("of") if keep.get("n") == 1 else group.get("total")
    if len(values) == 1:
        return values[0]
    if values and how == "highest":
        return max(values)
    if values and how == "lowest":
        return min(values)
    return None


def attributes(roll: dict[str, Any]) -> dict[str, Any]:
    """All of it, for automations."""
    dice = details(roll)
    return {
        "player": (roll.get("by") or {}).get("nickname"),
        "text": text(roll),
        "total": roll.get("total"),
        "modifier": roll.get("modifier", 0),
        "dice": [d["die"] for d in dice],
        "results": dice,
        "label": roll.get("label"),
        "physical": bool(roll.get("reported")),
    }
