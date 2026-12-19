"""Sensors: quake counts and the latest nearby quake."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GAEarthquakesConfigEntry, GAEarthquakesCoordinator
from .entity import GAEarthquakesEntity

# Sensors only read data the coordinator already has.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GAEarthquakesSensorDescription(SensorEntityDescription):
    """Describes one sensor: how to get its state and attributes."""

    value_fn: Callable[[GAEarthquakesCoordinator], float | int | None]
    attrs_fn: Callable[[GAEarthquakesCoordinator], dict[str, Any]] = lambda _: {}


def _latest_magnitude(coordinator: GAEarthquakesCoordinator) -> float | None:
    quake = coordinator.data.latest
    if quake is None or quake.magnitude is None:
        return None
    return round(quake.magnitude, 1)


def _latest_attrs(coordinator: GAEarthquakesCoordinator) -> dict[str, Any]:
    quake = coordinator.data.latest
    if quake is None:
        return {}
    return {
        "event_id": quake.event_id,
        "place": quake.place,
        "time": quake.time.isoformat(),
        "magnitude_type": quake.magnitude_type,
        "depth_km": None if quake.depth_km is None else round(quake.depth_km, 1),
        "distance_km": round(quake.distance_km),
        "felt_reports": quake.felt_reports,
    }


SENSORS: tuple[GAEarthquakesSensorDescription, ...] = (
    GAEarthquakesSensorDescription(
        key="australia_7d",
        translation_key="australia_7d",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.data.australia_count,
    ),
    GAEarthquakesSensorDescription(
        key="nearby",
        translation_key="nearby",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: len(c.data.nearby),
        attrs_fn=lambda c: {"radius_km": c.radius_km, "min_magnitude": c.min_magnitude},
    ),
    GAEarthquakesSensorDescription(
        key="latest",
        translation_key="latest",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_latest_magnitude,
        attrs_fn=_latest_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GAEarthquakesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the three sensors for this location."""
    coordinator = entry.runtime_data
    async_add_entities(GAEarthquakesSensor(coordinator, description) for description in SENSORS)


class GAEarthquakesSensor(GAEarthquakesEntity, SensorEntity):
    """A sensor whose value comes from the coordinator."""

    entity_description: GAEarthquakesSensorDescription

    def __init__(
        self,
        coordinator: GAEarthquakesCoordinator,
        description: GAEarthquakesSensorDescription,
    ) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | int | None:
        """Return the state."""
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the small set of extra attributes."""
        return self.entity_description.attrs_fn(self.coordinator)
