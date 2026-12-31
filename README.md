# RPG Meet for Home Assistant

<img src="custom_components/rpgmeet/brand/icon.png" alt="RPG Meet" width="96">

Your home follows the game at your [RPG Meet](https://rpgmeet.app) table. The lights turn blue when the storm starts, flash gold on a natural 20, and a button on the wall plays the next scene. It works with every table, free ones too. [More on rpgmeet.app](https://rpgmeet.app/integrations#home-assistant).

## Install

You need Home Assistant 2026.3 or newer.

1. In Home Assistant, go to **Settings > Marketplace**, search for **RPG Meet** and open it. This button opens it directly:

   [![Open in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=marcomow&repository=rpg-meet-home-assistant&category=integration)
2. Download it. Restart Home Assistant.
3. In RPG Meet, open your account and make a token under **API and assistants**. Choose **Control** to use the buttons and actions, or **Read** if Home Assistant should only follow the game. You can limit the token to one table.
4. In Home Assistant, go to **Settings > Devices & services > Add integration**, pick **RPG Meet**, paste the token and choose your tables.

   [![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=rpgmeet)

Each table becomes a device with its own events and controls. To add one later, press **Add table** on the RPG Meet page. The menu next to a table renames or deletes it.

New versions show up under **Settings** like any other update. To install them without a click, make an automation; the new version starts working at the next restart:

```yaml
triggers:
  - trigger: update.became_available
    target:
      entity_id: update.rpg_meet
actions:
  - action: update.install
    target:
      entity_id: update.rpg_meet
```

## How it listens

Home Assistant keeps one connection open to each table you chose and hears what happens there, day and night. If the connection drops, it connects again by itself.

Home Assistant does not sit at the table: the others do not see it, it uses no video hours and it does not keep an unused table from being cleared.

Your home reacts whenever someone plays at the table, also when you are not there. To react only when you are, add a condition to the automation: your name is in the `names` of **People**.

## What you get

| Entity | What it shows or does |
|---|---|
| In session | On while someone is at the table. Use it to get the room ready: "when it turns on, dim the lights". |
| People | How many are there; `names` lists them. |
| Arrivals | Fires when someone comes or goes: `joined` or `left`, with the player. |
| Roll | Fires on every roll all can see: `roll`, `natural_20`, `natural_1` or `card`. See below for its details. |
| Last roll | The same roll in words, such as `2d6 (4, 3) + 3 = 10`. |
| Scene | Your saved scenes: pick one to play it. A scene saved during the game appears the next time someone comes, leaves, or the background or ambience changes. |
| Background | The background; pick another one. |
| Ambience | The loop started last, such as `storm` or `tavern`; `playing` lists them all. Picking one plays it alone. |
| Music | What plays for everyone, from YouTube or Spotify: play, pause, stop, or play another link. It plays on the players' devices, not in your home. |
| Sound effect | Fires on every sound effect: `thunder`, `door-creak` and so on. |
| Turn | Whose turn it is; `player` and `round` too. |
| Spotlight | Who is in the spotlight. |
| Trackers | How many clocks, token counts and timers there are; `trackers` lists them with their values. |
| Timer ends | When the first running timer ends. |
| Next session | When you play next; `options` lists the times while you are still voting. |
| Next scene, Next turn, Roll a d20, Pause the table, Resume the table | Buttons. |

A roll tells an automation:

| Attribute | Example |
|---|---|
| `player` | `Ada` |
| `text` | `2d6 (4, 3) + 3 = 10` |
| `total`, `modifier` | `10`, `3` |
| `dice` | `["d6"]` |
| `results` | `[{"die": "d6", "count": 2, "results": [4, 3]}]` |
| `label` | what the roll was for, when the player's sheet says so |
| `physical` | `true` for a real die typed in |

Dice with symbols, such as Genesys dice, are named without their result.

With two d20s for advantage, a roll counts as `natural_20` or `natural_1` only when it says which die to keep. In some games a low d20 is the good one: swap the colours in the automation there.

Next scene plays your own saved scenes, in order. Rolls are made as you.

A wall switch that plays a scene:

```yaml
triggers:
  - trigger: state
    entity_id: input_button.boss_fight
actions:
  - action: rpgmeet.play_scene
    data:
      device_id: YOUR_TABLE # pick the table in the visual editor
      scene: The boss fight
```

Actions for automations, wall switches and voice commands:

- `rpgmeet.play_scene`: one of your saved scenes, by name
- `rpgmeet.roll`: such as `2d6+3`, for all to see or secret; it can give the result back
- `rpgmeet.play_sound` and `rpgmeet.set_ambience`
- `rpgmeet.set_picture`: a place in words, such as "ruined castle", or a link to a picture
- `rpgmeet.start_timer` and `rpgmeet.change_tracker`

Secret rolls and hidden notes never reach Home Assistant. Neither does the pause button: it is a safety tool, and nobody's lights should tell who needed a break.

## Ready-made automations

Import one, pick your lights, done.

- **Lights follow the ambience** [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarcomow%2Frpg-meet-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Frpgmeet%2Flights_follow_ambience.yaml)
- **Flash on a natural 20 or 1** [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarcomow%2Frpg-meet-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Frpgmeet%2Fflash_natural_20.yaml) Skip this one if someone in the room is sensitive to flashing lights.
- **A light on your turn** [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarcomow%2Frpg-meet-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Frpgmeet%2Flight_on_turn.yaml)

## Remove it

Delete the account under **Settings > Devices & services > RPG Meet**, then delete the token in RPG Meet.

## Work on it

```sh
uv venv -p 3.14 && uv pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

Home Assistant is a trademark of the Open Home Foundation. This integration is made by RPG Meet and is not part of Home Assistant.
