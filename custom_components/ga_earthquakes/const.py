"""Constants for the Geoscience Australia Earthquakes integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "ga_earthquakes"
DEFAULT_NAME: Final = "GA Earthquakes"

ATTRIBUTION: Final = "© Commonwealth of Australia (Geoscience Australia)"

# GA's public WFS feed: every quake GA shows on its own map in the last 7 days.
FEED_URL: Final = "https://earthquakes.ga.gov.au/geoserver/earthquakes/wfs"
FEED_PARAMS: Final = {
    "service": "WFS",
    "version": "1.1.0",
    "request": "GetFeature",
    "typeName": "earthquakes:earthquakes_seven_days",
    "outputFormat": "application/json",
    "CQL_FILTER": "display_flag='Y'",
}
REQUEST_TIMEOUT: Final = 30  # seconds
UPDATE_INTERVAL: Final = timedelta(minutes=10)

CONF_MIN_MAGNITUDE: Final = "min_magnitude"
# CONF_RADIUS ("radius") comes from homeassistant.const.

DEFAULT_RADIUS_KM: Final = 500
DEFAULT_MIN_MAGNITUDE: Final = 3.0

EVENT_NEW_QUAKE: Final = "ga_earthquakes_new_quake"
