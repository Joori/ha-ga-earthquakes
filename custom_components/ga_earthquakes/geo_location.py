"""Map entities: one geo_location entity per nearby quake."""

from typing import Any

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.const import Platform, UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util.unit_conversion import DistanceConverter
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

from .const import ATTRIBUTION, DOMAIN
from .coordinator import GAEarthquakesConfigEntry, GAEarthquakesCoordinator, Quake

# Entities only read data the coordinator already has.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GAEarthquakesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Keep one entity per nearby quake, adding and removing as the feed changes."""
    coordinator = entry.runtime_data
    registry = er.async_get(hass)
    entities: dict[str, GAQuakeEvent] = {}

    @callback
    def async_sync_entities() -> None:
        if not coordinator.last_update_success:
            return  # keep the current entities; they show as unavailable
        current = {quake.event_id: quake for quake in coordinator.data.nearby}

        for event_id in entities.keys() - current.keys():
            entity = entities.pop(event_id)
            if entity.registry_entry is None:
                hass.async_create_task(entity.async_remove(force_remove=True))

        # Remove registry entries for quakes that are gone. This also removes the
        # live entity, and cleans up quakes that left the feed while HA was off.
        wanted = {f"{entry.entry_id}_{event_id}" for event_id in current}
        for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            if reg_entry.domain == Platform.GEO_LOCATION and reg_entry.unique_id not in wanted:
                registry.async_remove(reg_entry.entity_id)

        new = [
            GAQuakeEvent(coordinator, quake)
            for event_id, quake in current.items()
            if event_id not in entities
        ]
        entities.update((entity.event_id, entity) for entity in new)
        if new:
            async_add_entities(new)

    async_sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(async_sync_entities))


class GAQuakeEvent(CoordinatorEntity[GAEarthquakesCoordinator], GeolocationEvent):
    """One earthquake shown on the map. Its state is the distance."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_translation_key = "quake"
    _attr_source = DOMAIN

    def __init__(self, coordinator: GAEarthquakesCoordinator, quake: Quake) -> None:
        """Create the entity from a quake."""
        super().__init__(coordinator)
        self.event_id = quake.event_id
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{quake.event_id}"
        self._attr_name = quake.place
        self._quake = quake

    @callback
    def _handle_coordinator_update(self) -> None:
        """Pick up revised details (GA updates magnitudes after review)."""
        for quake in self.coordinator.data.nearby:
            if quake.event_id == self.event_id:
                self._quake = quake
                break
        super()._handle_coordinator_update()

    @property
    def unit_of_measurement(self) -> str:
        """Return km, or miles for US customary systems."""
        if self.hass.config.units is US_CUSTOMARY_SYSTEM:
            return UnitOfLength.MILES
        return UnitOfLength.KILOMETERS

    @property
    def distance(self) -> float:
        """Return the distance from the configured location."""
        if self.hass.config.units is US_CUSTOMARY_SYSTEM:
            return DistanceConverter.convert(
                self._quake.distance_km, UnitOfLength.KILOMETERS, UnitOfLength.MILES
            )
        return self._quake.distance_km

    @property
    def latitude(self) -> float:
        """Return the epicentre latitude."""
        return self._quake.latitude

    @property
    def longitude(self) -> float:
        """Return the epicentre longitude."""
        return self._quake.longitude

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return quake details."""
        quake = self._quake
        return {
            "event_id": quake.event_id,
            "magnitude": None if quake.magnitude is None else round(quake.magnitude, 1),
            "magnitude_type": quake.magnitude_type,
            "time": quake.time.isoformat(),
            "depth_km": None if quake.depth_km is None else round(quake.depth_km, 1),
        }
