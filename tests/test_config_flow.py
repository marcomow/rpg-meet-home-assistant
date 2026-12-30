"""Connecting an account and choosing tables."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry


def devices(hass) -> list[str]:
    return sorted(d.name for d in dr.async_get(hass).devices if any(i[0] == "rpgmeet" for i in d.identifiers))


async def test_setup(hass, table) -> None:
    flows = hass.config_entries.flow
    flow = await flows.async_init("rpgmeet", context={"source": SOURCE_USER})
    flow = await flows.async_configure(flow["flow_id"], {"token": "rpgm_bad"})
    assert flow["errors"] == {"base": "invalid_auth"}
    flow = await flows.async_configure(flow["flow_id"], {"token": " rpgm_good "})
    assert flow["step_id"] == "tables"
    assert flow["data_schema"]({}) == {"tables": ["dragons"]}  # the owned ones
    flow = await flows.async_configure(flow["flow_id"], {"tables": ["dragons", "abc-defg-hij"]})
    assert flow["title"] == "Ada"
    assert flow["data"] == {"token": "rpgm_good"}
    assert [(s["unique_id"], s["title"]) for s in flow["subentries"]] == [("dragons", "dragons"), ("abc-defg-hij", "One-shot")]
    await hass.async_block_till_done()
    assert devices(hass) == ["One-shot", "dragons"]
    await hass.config_entries.async_unload(flow["result"].entry_id)


async def test_same_account_twice(hass, table, entry) -> None:
    flow = await hass.config_entries.flow.async_init("rpgmeet", context={"source": SOURCE_USER})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_good"})
    assert flow["reason"] == "already_configured"


async def test_add_rename_and_delete_a_table(hass, table, entry) -> None:
    flows = hass.config_entries.subentries
    flow = await flows.async_init((entry.entry_id, "table"), context={"source": SOURCE_USER})
    assert [o["value"] for o in flow["data_schema"].schema["table"].config["options"]] == ["abc-defg-hij"]
    await flows.async_configure(flow["flow_id"], {"table": "abc-defg-hij"})
    await hass.async_block_till_done()
    assert devices(hass) == ["One-shot", "dragons"]
    flow = await flows.async_init((entry.entry_id, "table"), context={"source": SOURCE_USER})
    assert flow["reason"] == "no_tables"

    dragons, one_shot = entry.subentries.values()
    hass.config_entries.async_update_subentry(entry, dragons, title="Dragons")
    await hass.async_block_till_done()
    assert devices(hass) == ["Dragons", "One-shot"]
    hass.config_entries.async_remove_subentry(entry, one_shot.subentry_id)
    await hass.async_block_till_done()
    assert devices(hass) == ["Dragons"]


async def test_tables_from_the_options(hass, table) -> None:
    entry = MockConfigEntry(domain="rpgmeet", version=3, title="Ada", unique_id="u1", data={"token": "rpgm_good"}, options={"tables": {"dragons": "Dragons"}})
    entry.add_to_hass(hass)
    old = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("rpgmeet", "u1_dragons")}, name="Dragons")
    er.async_get(hass).async_get_or_create("sensor", "rpgmeet", "u1_dragons_people", config_entry=entry, device_id=old.id, suggested_object_id="my_name")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (devices(hass), dict(entry.options)) == (["Dragons"], {})
    people = er.async_get(hass).async_get("sensor.my_name")
    assert people.config_subentry_id == next(iter(entry.subentries))
    device = dr.async_get(hass).async_get(people.device_id)
    assert device.config_subentry_id == people.config_subentry_id
    await hass.config_entries.async_unload(entry.entry_id)


async def test_new_token(hass, table, entry) -> None:
    table.token = "rpgm_new"
    table.account = "u2"
    flow = await entry.start_reauth_flow(hass)
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_new"})
    assert flow["errors"] == {"base": "other_account"}
    table.account = "u1"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_new"})
    assert flow["reason"] == "reauth_successful"
    assert entry.data["token"] == "rpgm_new"
    await hass.async_block_till_done()
