"""Setting up a table."""

from homeassistant.config_entries import SOURCE_USER


async def test_setup(hass, table) -> None:
    flow = await hass.config_entries.flow.async_init("rpgmeet", context={"source": SOURCE_USER})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_bad"})
    assert flow["errors"] == {"base": "invalid_auth"}
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": " rpgm_good "})
    assert flow["step_id"] == "table"
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"table": "abc-defg-hij"})
    assert flow["title"] == "One-shot"
    assert flow["data"] == {"token": "rpgm_good", "table": "abc-defg-hij"}


async def test_same_table_twice(hass, table, entry) -> None:
    flow = await hass.config_entries.flow.async_init("rpgmeet", context={"source": SOURCE_USER})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_good"})
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"table": "dragons"})
    assert flow["reason"] == "already_configured"


async def test_new_token(hass, table, entry) -> None:
    table.token = "rpgm_new"
    flow = await entry.start_reauth_flow(hass)
    flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"token": "rpgm_new"})
    assert flow["reason"] == "reauth_successful"
    assert entry.data["token"] == "rpgm_new"
