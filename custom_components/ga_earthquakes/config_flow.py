"""Config flow (setup dialog) and options flow for GA Earthquakes."""

from typing import Any, override

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
    CONF_RADIUS,
    UnitOfLength,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    LocationSelector,
    LocationSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import (
    CONF_MIN_MAGNITUDE,
    DEFAULT_MIN_MAGNITUDE,
    DEFAULT_NAME,
    DEFAULT_RADIUS_KM,
    DOMAIN,
)
from .coordinator import GAEarthquakesConfigEntry

RADIUS_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=1,
        max=20000,
        step=1,
        mode=NumberSelectorMode.BOX,
        unit_of_measurement=UnitOfLength.KILOMETERS,
    )
)
MAGNITUDE_SELECTOR = NumberSelector(
    NumberSelectorConfig(min=0, max=10, step=0.1, mode=NumberSelectorMode.BOX)
)

# Radius and magnitude, shared by the setup dialog and the options dialog.
FILTER_FIELDS = {
    probatio.Required(CONF_RADIUS, default=DEFAULT_RADIUS_KM): RADIUS_SELECTOR,
    probatio.Required(CONF_MIN_MAGNITUDE, default=DEFAULT_MIN_MAGNITUDE): MAGNITUDE_SELECTOR,
}

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_LOCATION): LocationSelector(LocationSelectorConfig(radius=False)),
        **FILTER_FIELDS,
    }
)
OPTIONS_SCHEMA = probatio.Schema(FILTER_FIELDS)


def _unique_id(latitude: float, longitude: float) -> str:
    """One entry per location, to about 100 m."""
    return f"{latitude:.3f}_{longitude:.3f}"


class GAEarthquakesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup dialog."""

    VERSION = 1
    MINOR_VERSION = 1

    @override
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the location, radius and minimum magnitude."""
        if user_input is not None:
            latitude = float(user_input[CONF_LOCATION][CONF_LATITUDE])
            longitude = float(user_input[CONF_LOCATION][CONF_LONGITUDE])
            await self.async_set_unique_id(_unique_id(latitude, longitude))
            self._abort_if_unique_id_configured()

            home = _unique_id(self.hass.config.latitude, self.hass.config.longitude)
            if self.unique_id == home:
                title = DEFAULT_NAME
            else:
                title = f"{DEFAULT_NAME} {latitude:.2f}, {longitude:.2f}"

            return self.async_create_entry(
                title=title,
                data={CONF_LATITUDE: latitude, CONF_LONGITUDE: longitude},
                options={
                    CONF_RADIUS: user_input[CONF_RADIUS],
                    CONF_MIN_MAGNITUDE: user_input[CONF_MIN_MAGNITUDE],
                },
            )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA,
                {
                    CONF_LOCATION: {
                        CONF_LATITUDE: self.hass.config.latitude,
                        CONF_LONGITUDE: self.hass.config.longitude,
                    }
                },
            ),
        )

    @staticmethod
    @callback
    @override
    def async_get_options_flow(
        config_entry: GAEarthquakesConfigEntry,
    ) -> GAEarthquakesOptionsFlow:
        """Return the options flow."""
        return GAEarthquakesOptionsFlow()


class GAEarthquakesOptionsFlow(OptionsFlowWithReload):
    """Change radius and minimum magnitude; HA reloads the entry afterwards."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the options form."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
