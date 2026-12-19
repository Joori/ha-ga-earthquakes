"""Shared test fixtures for GA Earthquakes."""

from copy import deepcopy
from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry, load_json_object_fixture
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.ga_earthquakes.const import CONF_MIN_MAGNITUDE, DOMAIN, FEED_URL
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import HomeAssistant

# Perth. Within 600 km at M1.5+ the sample has two quakes:
# Near Collie, WA (M2.78, newest) and 4 km SE of Kalgoorlie-Boulder, WA (M1.89).
PERTH = {CONF_LATITUDE: -31.9523, CONF_LONGITUDE: 115.8613}
OPTIONS = {CONF_RADIUS: 600, CONF_MIN_MAGNITUDE: 1.5}

COLLIE_ID = "ga2026yzfyys"
KALGOORLIE_ID = "ga2026ypomfx"


@pytest.fixture
def feed() -> dict[str, Any]:
    """Return a fresh copy of the saved GA response (43 quakes, 6 in Australia)."""
    return deepcopy(load_json_object_fixture("earthquakes_seven_days.json"))


@pytest.fixture
def mock_feed(aioclient_mock: AiohttpClientMocker, feed: dict[str, Any]) -> AiohttpClientMocker:
    """Serve the saved GA response instead of calling the internet."""
    aioclient_mock.get(FEED_URL, json=feed)
    return aioclient_mock


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry for Perth, added to hass."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="GA Earthquakes",
        unique_id="-31.952_115.861",
        data=PERTH,
        options=OPTIONS,
    )
    entry.add_to_hass(hass)
    return entry
