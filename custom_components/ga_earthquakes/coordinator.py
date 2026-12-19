"""Fetch and parse the Geoscience Australia earthquake feed."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
import logging
from math import asin, cos, radians, sin, sqrt
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MIN_MAGNITUDE,
    DEFAULT_MIN_MAGNITUDE,
    DEFAULT_RADIUS_KM,
    DOMAIN,
    EVENT_NEW_QUAKE,
    FEED_PARAMS,
    FEED_URL,
    REQUEST_TIMEOUT,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0088

type GAEarthquakesConfigEntry = ConfigEntry[GAEarthquakesCoordinator]


@dataclass(frozen=True, slots=True)
class Quake:
    """One earthquake from the feed."""

    event_id: str
    time: datetime
    magnitude: float | None
    magnitude_type: str | None
    depth_km: float | None
    latitude: float
    longitude: float
    place: str
    located_in_australia: bool
    felt_reports: int
    distance_km: float


@dataclass(frozen=True, slots=True)
class GAEarthquakesData:
    """What the entities read after each update."""

    australia_count: int
    # Quakes within the radius at or above the minimum magnitude, newest first.
    nearby: tuple[Quake, ...]

    @property
    def latest(self) -> Quake | None:
        """Return the newest nearby quake, if any."""
        return self.nearby[0] if self.nearby else None


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle (haversine) distance between two points in km."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(min(1.0, sqrt(a)))


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def parse_features(
    features: Iterable[Mapping[str, Any]], home_lat: float, home_lon: float
) -> list[Quake]:
    """Turn GeoJSON features into Quake objects, skipping incomplete ones."""
    quakes: dict[str, Quake] = {}
    for feature in features:
        props = feature.get("properties") or {}
        event_id = props.get("event_id")
        lat = _float(props.get("latitude"))
        lon = _float(props.get("longitude"))
        # origin_time is the real quake time; epicentral_time is mislabelled.
        time = dt_util.parse_datetime(props.get("origin_time") or "")
        if not event_id or lat is None or lon is None or time is None:
            _LOGGER.debug("Skipping incomplete feature: %s", props.get("event_id"))
            continue
        quakes[event_id] = Quake(
            event_id=event_id,
            time=dt_util.as_utc(time),
            magnitude=_float(props.get("preferred_magnitude")),
            magnitude_type=props.get("preferred_magnitude_type"),
            depth_km=_float(props.get("depth")),
            latitude=lat,
            longitude=lon,
            place=props.get("description") or event_id,
            located_in_australia=props.get("located_in_australia") == "Y",
            felt_reports=int(_float(props.get("felt_reports_count")) or 0),
            distance_km=distance_km(home_lat, home_lon, lat, lon),
        )
    return list(quakes.values())


class GAEarthquakesCoordinator(DataUpdateCoordinator[GAEarthquakesData]):
    """Poll the GA feed every 10 minutes for one location."""

    config_entry: GAEarthquakesConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: GAEarthquakesConfigEntry) -> None:
        """Set up the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.latitude: float = config_entry.data[CONF_LATITUDE]
        self.longitude: float = config_entry.data[CONF_LONGITUDE]
        self.radius_km: float = config_entry.options.get(CONF_RADIUS, DEFAULT_RADIUS_KM)
        self.min_magnitude: float = config_entry.options.get(
            CONF_MIN_MAGNITUDE, DEFAULT_MIN_MAGNITUDE
        )
        # None until the first successful update, so startup fires no events.
        self._seen_ids: set[str] | None = None

    async def _async_update_data(self) -> GAEarthquakesData:
        """Download the feed and work out what the entities show."""
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                FEED_URL,
                params=FEED_PARAMS,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as response:
                response.raise_for_status()
                payload = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="fetch_failed",
                translation_placeholders={"error": str(err) or type(err).__name__},
            ) from err
        except ValueError as err:  # body was not JSON
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="invalid_response"
            ) from err

        features = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(features, list):
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="invalid_response")

        quakes = parse_features(features, self.latitude, self.longitude)
        nearby = sorted(
            (
                q
                for q in quakes
                if q.distance_km <= self.radius_km
                and q.magnitude is not None
                and q.magnitude >= self.min_magnitude
            ),
            key=lambda q: q.time,
            reverse=True,
        )
        self._fire_new_quake_events(nearby, {q.event_id for q in quakes})
        return GAEarthquakesData(
            australia_count=sum(q.located_in_australia for q in quakes),
            nearby=tuple(nearby),
        )

    def _fire_new_quake_events(self, nearby: list[Quake], feed_ids: set[str]) -> None:
        """Fire an event for each nearby quake we have not seen before."""
        nearby_ids = {q.event_id for q in nearby}
        if self._seen_ids is None:
            # First load after startup or reload: remember, but do not alert.
            self._seen_ids = nearby_ids
            return
        for quake in reversed(nearby):  # oldest first
            if quake.event_id not in self._seen_ids:
                self.hass.bus.async_fire(EVENT_NEW_QUAKE, self._event_data(quake))
        # Forget quakes that left the feed so the set cannot grow forever.
        self._seen_ids = (self._seen_ids | nearby_ids) & feed_ids

    def _event_data(self, quake: Quake) -> dict[str, Any]:
        return {
            "entry_id": self.config_entry.entry_id,
            "location": self.config_entry.title,
            "event_id": quake.event_id,
            "magnitude": _round(quake.magnitude, 1),
            "magnitude_type": quake.magnitude_type,
            "place": quake.place,
            "time": quake.time.isoformat(),
            "latitude": round(quake.latitude, 4),
            "longitude": round(quake.longitude, 4),
            "depth_km": _round(quake.depth_km, 1),
            "distance_km": round(quake.distance_km),
            "located_in_australia": quake.located_in_australia,
            "felt_reports": quake.felt_reports,
        }


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)
