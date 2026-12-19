"""Tests for the setup dialog and the options dialog."""

from unittest.mock import patch

from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.ga_earthquakes.const import CONF_MIN_MAGNITUDE, DOMAIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import PERTH


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_user_flow_home_location(hass: HomeAssistant) -> None:
    """Picking the Home zone creates an entry titled 'GA Earthquakes'."""
    hass.config.latitude = PERTH[CONF_LATITUDE]
    hass.config.longitude = PERTH[CONF_LONGITUDE]

    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch(
        "custom_components.ga_earthquakes.async_setup_entry", return_value=True
    ) as mock_setup:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_LOCATION: PERTH, CONF_RADIUS: 300, CONF_MIN_MAGNITUDE: 2.5},
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "GA Earthquakes"
    assert result["data"] == PERTH
    assert result["options"] == {CONF_RADIUS: 300, CONF_MIN_MAGNITUDE: 2.5}
    assert result["result"].unique_id == "-31.952_115.861"
    assert len(mock_setup.mock_calls) == 1


async def test_user_flow_defaults_and_other_location(hass: HomeAssistant) -> None:
    """Leaving radius/magnitude alone uses 500 km / 3.0; title shows coordinates."""
    result = await _start(hass)
    sydney = {CONF_LATITUDE: -33.8688, CONF_LONGITUDE: 151.2093}

    with patch("custom_components.ga_earthquakes.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_LOCATION: sydney}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "GA Earthquakes -33.87, 151.21"
    assert result["options"] == {CONF_RADIUS: 500, CONF_MIN_MAGNITUDE: 3.0}


async def test_same_location_twice_aborts(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """A second entry for the same spot is refused."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_LOCATION: PERTH, CONF_RADIUS: 100, CONF_MIN_MAGNITUDE: 4.0},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_feed: AiohttpClientMocker,
) -> None:
    """Changing options saves them and reloads the entry with the new filter."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ga_earthquakes_nearby").state == "2"

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_RADIUS: 600, CONF_MIN_MAGNITUDE: 2.0}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_RADIUS: 600, CONF_MIN_MAGNITUDE: 2.0}
    assert config_entry.state is ConfigEntryState.LOADED
    # Reloaded: Kalgoorlie (M1.9) is now below the minimum magnitude.
    assert hass.states.get("sensor.ga_earthquakes_nearby").state == "1"
