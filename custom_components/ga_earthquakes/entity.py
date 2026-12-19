"""Base entity shared by the sensors."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN
from .coordinator import GAEarthquakesCoordinator


class GAEarthquakesEntity(CoordinatorEntity[GAEarthquakesCoordinator]):
    """An entity that belongs to the location's service device."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: GAEarthquakesCoordinator, key: str) -> None:
        """Link the entity to the device for this config entry."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Geoscience Australia",
            model="Earthquake feed",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://earthquakes.ga.gov.au/",
        )
