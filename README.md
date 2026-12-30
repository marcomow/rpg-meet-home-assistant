# RPG Meet for Home Assistant

<img src="custom_components/rpgmeet/brand/icon.png" alt="RPG Meet" width="96">

Your home follows the game at your [RPG Meet](https://rpgmeet.app) table. The lights turn blue when the storm starts, flash gold on a natural 20, and a button on the wall plays the next scene. It works with every table, free ones too.

## Install

You need Home Assistant 2026.3 or newer.

1. Open the repository in Home Assistant:

   [![Open in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=marcomow&repository=rpg-meet-home-assistant&category=integration)

   Or go to **Settings > Marketplace > Add from link** and paste `https://github.com/marcomow/rpg-meet-home-assistant`.
2. Install it. Restart Home Assistant if it asks.
3. In RPG Meet, open your account and make a token under **API and assistants**. Choose **Control** to use the buttons and actions, or **Read** if Home Assistant should only follow the game. You can limit the token to one table.
4. In Home Assistant, go to **Settings > Devices & services > Add integration**, pick **RPG Meet**, paste the token and choose the table.

Add the integration again for another table.

## Follow a session

Turn on **Follow session** when you sit down to play. Home Assistant then opens one connection to RPG Meet and hears what happens at the table. It turns itself off when

- everyone has been gone for 15 minutes,
- nobody came within an hour, or
- nothing happened for three hours.

While it is off, Home Assistant sends nothing to RPG Meet and hears nothing, unless you press a button. After a restart of Home Assistant, turn it on again.

Home Assistant does not sit at the table: the others do not see it and it uses no video hours.

## What you get

| Entity | What it shows or does |
|---|---|
| Follow session | The switch above. Use it to get the room ready too: "when it turns on, dim the lights". |
| In session | On while someone is at the table. |
| People | How many are there; `names` lists them. |
| Turn | Whose turn it is; `player` and `round` too. |
| Ambience | The ambience loop started last, such as `storm` or `tavern`; `playing` lists them all. |
| Background | The background, such as `starry`. |
| Roll | Fires on every roll all can see: `roll`, `natural_20` or `natural_1`, with the player and the total. |
| Sound effect | Fires on every sound effect: `thunder`, `door-creak` and so on. |
| Scene | Your saved scenes: pick one to play it. The list is read when you turn on Follow session, and shows the scene last played from Home Assistant. |
| Next scene, Next turn, Roll a d20, Pause the table, Resume the table | Buttons. They work without following the session too. |

With two d20s for advantage, a roll counts as `natural_20` or `natural_1` only when it says which die to keep. In some games a low d20 is the good one: swap the colours in the automation there.

Next scene plays your own saved scenes, in order. Rolls are made as you, and everyone at the table sees them.

A wall switch that plays a scene:

```yaml
triggers:
  - trigger: state
    entity_id: input_button.boss_fight
actions:
  - action: rpgmeet.play_scene
    data:
      config_entry_id: YOUR_TABLE # pick the table in the visual editor
      scene: The boss fight
```

Actions for automations, wall switches and voice commands: `rpgmeet.play_scene`, `rpgmeet.roll` (such as `2d6+3`), `rpgmeet.play_sound`, `rpgmeet.set_ambience` and `rpgmeet.start_timer`.

Secret rolls and hidden notes never reach Home Assistant. Neither does the pause button: it is a safety tool, and nobody's lights should tell who needed a break.

## Ready-made automations

Import one, pick your lights, done.

- **Lights follow the ambience** [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarcomow%2Frpg-meet-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Frpgmeet%2Flights_follow_ambience.yaml)
- **Flash on a natural 20 or 1** [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarcomow%2Frpg-meet-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Frpgmeet%2Fflash_natural_20.yaml) Skip this one if someone in the room is sensitive to flashing lights.
- **A light on your turn** [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarcomow%2Frpg-meet-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Frpgmeet%2Flight_on_turn.yaml)

## Remove it

Delete the table under **Settings > Devices & services > RPG Meet**, then delete the token in RPG Meet.

## Work on it

```sh
uv venv -p 3.14 && uv pip install -r requirements_test.txt
.venv/bin/python -m pytest
```

Home Assistant is a trademark of the Open Home Foundation. This integration is made by RPG Meet and is not part of Home Assistant.
