"""Connecting an account and choosing tables."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import device_registry as dr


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
    assert flow["options"] == {"tables": {"dragons": "dragons", "abc-defg-hij": "One-shot"}}
    await hass.async_block_till_done()
    assert devices(hass) == ["One-shot", "dragons"]
    await hass.config_entries.async_unload(flow["result"].entry_id)


async def test_same_account_twice(hass, table, entry) -> None:
    flow = await hass.config_entries.flow.async_init("rpgmeet", context={"source": SOURCE_USER})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_good"})
    assert flow["reason"] == "already_configured"


async def test_other_tables(hass, table, entry) -> None:
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert flow["data_schema"]({}) == {"tables": ["dragons"]}
    await hass.config_entries.options.async_configure(flow["flow_id"], {"tables": ["abc-defg-hij"]})
    await hass.async_block_till_done()
    assert devices(hass) == ["One-shot"]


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
