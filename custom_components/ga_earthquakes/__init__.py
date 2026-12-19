"""The Geoscience Australia Earthquakes integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import GAEarthquakesConfigEntry, GAEarthquakesCoordinator

PLATFORMS = [Platform.GEO_LOCATION, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: GAEarthquakesConfigEntry) -> None:
    """Set up one location from a config entry."""
    coordinator = GAEarthquakesCoordinator(hass, entry)
    # Raises ConfigEntryNotReady if GA can't be reached; HA then retries setup.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: GAEarthquakesConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
