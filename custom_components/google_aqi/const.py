"""Constants for the Google AQI integration."""

DOMAIN = "google_aqi"

CONF_API_KEY = "api_key"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_INTERVAL = "interval"
CONF_FORECAST_INTERVAL = "forecast_interval"
CONF_FORECAST_LENGTH = "forecast_length"
CONF_ADDITIONAL_INFO = "get_additional_info"

DEFAULT_INTERVAL = 3
DEFAULT_FORECAST_INTERVAL = 6
# Used for entries that were saved without a forecast length.
DEFAULT_FORECAST_LENGTH = 24
MAX_FORECAST_LENGTH = 96
