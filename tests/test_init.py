"""Tests for setup, updates, failures, map entities and the new-quake event."""

from datetime import timedelta
from typing import Any

import aiohttp
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.ga_earthquakes.const import ATTRIBUTION, EVENT_NEW_QUAKE, FEED_URL
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import COLLIE_ID, KALGOORLIE_ID

AUSTRALIA = "sensor.ga_earthquakes_australia_7d"
NEARBY = "sensor.ga_earthquakes_nearby"
LATEST = "sensor.ga_earthquakes_latest"


def _without(feed: dict[str, Any], *event_ids: str) -> dict[str, Any]:
    """Return the feed with some quakes taken out."""
    return {
        **feed,
        "features": [f for f in feed["features"] if f["properties"]["event_id"] not in event_ids],
    }


def _geo_states(hass: HomeAssistant) -> dict[str, Any]:
    return {s.attributes["event_id"]: s for s in hass.states.async_all("geo_location")}


async def _next_poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=11))
    await hass.async_block_till_done()


async def test_successful_update(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_feed: AiohttpClientMocker,
    entity_registry: er.EntityRegistry,
) -> None:
    """A good fetch fills every sensor and map entity."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    australia = hass.states.get(AUSTRALIA)
    assert australia.state == "6"
    assert australia.attributes["unit_of_measurement"] == "quakes"
    assert australia.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION

    nearby = hass.states.get(NEARBY)
    assert nearby.state == "2"
    assert nearby.attributes["radius_km"] == 600
    assert nearby.attributes["min_magnitude"] == 1.5

    latest = hass.states.get(LATEST)
    assert latest.state == "2.8"
    assert latest.attributes["event_id"] == COLLIE_ID
    assert latest.attributes["place"] == "Near Collie, WA"
    # origin_time, not the mislabelled epicentral_time
    assert latest.attributes["time"] == "2026-12-18T12:08:17.399000+00:00"
    assert latest.attributes["depth_km"] == 5
    assert latest.attributes["distance_km"] == 157
    assert latest.attributes["felt_reports"] == 45
    assert latest.attributes["magnitude_type"] == "MLa075"

    geo = _geo_states(hass)
    assert set(geo) == {COLLIE_ID, KALGOORLIE_ID}
    collie = geo[COLLIE_ID]
    assert collie.state == "157.3"
    assert collie.attributes["source"] == "ga_earthquakes"
    assert collie.attributes["magnitude"] == 2.8
    assert collie.attributes["unit_of_measurement"] == "km"
    assert collie.name == "Near Collie, WA"

    # All sensors hang off one service device.
    device_ids = {
        e.device_id
        for e in er.async_entries_for_config_entry(entity_registry, config_entry.entry_id)
        if e.domain == "sensor"
    }
    assert len(device_ids) == 1

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_failed_fetch_at_setup_retries(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """If GA can't be reached at startup, HA retries setup later."""
    aioclient_mock.get(FEED_URL, exc=aiohttp.ClientError("boom"))
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_failed_fetch_marks_unavailable_then_recovers(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    feed: dict[str, Any],
) -> None:
    """A failed poll makes entities unavailable; the next good poll restores them."""
    aioclient_mock.get(FEED_URL, json=feed)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    for exc in (TimeoutError(), aiohttp.ClientError("down")):
        aioclient_mock.clear_requests()
        aioclient_mock.get(FEED_URL, exc=exc)
        await _next_poll(hass)
        for entity_id in (AUSTRALIA, NEARBY, LATEST):
            assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
        geo = hass.states.async_all("geo_location")
        assert len(geo) == 2
        assert all(s.state == STATE_UNAVAILABLE for s in geo)

    aioclient_mock.clear_requests()
    aioclient_mock.get(FEED_URL, json=feed)
    await _next_poll(hass)
    assert hass.states.get(AUSTRALIA).state == "6"
    assert len(_geo_states(hass)) == 2


async def test_bad_responses_mark_unavailable(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    feed: dict[str, Any],
) -> None:
    """HTTP errors, non-JSON bodies and JSON without features all fail cleanly."""
    aioclient_mock.get(FEED_URL, json=feed)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    for kwargs in ({"status": 503}, {"text": "<html>oops</html>"}, {"json": {"error": 1}}):
        aioclient_mock.clear_requests()
        aioclient_mock.get(FEED_URL, **kwargs)
        await _next_poll(hass)
        assert hass.states.get(AUSTRALIA).state == STATE_UNAVAILABLE, kwargs


async def test_new_quake_event_and_map_changes(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    feed: dict[str, Any],
    entity_registry: er.EntityRegistry,
) -> None:
    """Only quakes that appear after the first load fire the event."""
    events = async_capture_events(hass, EVENT_NEW_QUAKE)

    # First load: Collie hasn't happened yet. Kalgoorlie is known; no event.
    aioclient_mock.get(FEED_URL, json=_without(feed, COLLIE_ID))
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert events == []
    assert set(_geo_states(hass)) == {KALGOORLIE_ID}

    # Collie appears: exactly one event, and a new map entity.
    aioclient_mock.clear_requests()
    aioclient_mock.get(FEED_URL, json=feed)
    await _next_poll(hass)
    assert len(events) == 1
    assert events[0].data == {
        "entry_id": config_entry.entry_id,
        "location": "GA Earthquakes",
        "event_id": COLLIE_ID,
        "magnitude": 2.8,
        "magnitude_type": "MLa075",
        "place": "Near Collie, WA",
        "time": "2026-12-18T12:08:17.399000+00:00",
        "latitude": -33.3314,
        "longitude": 116.2355,
        "depth_km": 5,
        "distance_km": 157,
        "located_in_australia": True,
        "felt_reports": 45,
    }
    assert set(_geo_states(hass)) == {COLLIE_ID, KALGOORLIE_ID}

    # Same data again: nothing new fires.
    await _next_poll(hass)
    assert len(events) == 1

    # Kalgoorlie leaves the feed: its map entity and registry entry go away.
    aioclient_mock.clear_requests()
    aioclient_mock.get(FEED_URL, json=_without(feed, KALGOORLIE_ID))
    await _next_poll(hass)
    assert set(_geo_states(hass)) == {COLLIE_ID}
    unique_ids = {
        e.unique_id
        for e in er.async_entries_for_config_entry(entity_registry, config_entry.entry_id)
        if e.domain == "geo_location"
    }
    assert unique_ids == {f"{config_entry.entry_id}_{COLLIE_ID}"}
    assert len(events) == 1


async def test_no_event_on_restart(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_feed: AiohttpClientMocker,
) -> None:
    """Reloading the entry (like a restart) does not re-announce known quakes."""
    events = async_capture_events(hass, EVENT_NEW_QUAKE)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    await _next_poll(hass)
    assert events == []
