"""Data update coordinators for Google AQI."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .api import (
    GoogleAQIAuthError,
    GoogleAQIError,
    async_fetch_current,
    async_fetch_forecast,
)
from .const import (
    CONF_ADDITIONAL_INFO,
    CONF_API_KEY,
    CONF_FORECAST_INTERVAL,
    CONF_FORECAST_LENGTH,
    CONF_INTERVAL,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_FORECAST_LENGTH,
    DEFAULT_INTERVAL,
    DOMAIN,
    MAX_FORECAST_LENGTH,
)

_LOGGER = logging.getLogger(__name__)
RETRY_INTERVAL = timedelta(minutes=15)


@dataclass
class GoogleAQIData:
    """The two coordinators of one config entry."""

    current: CurrentCoordinator
    forecast: ForecastCoordinator


type GoogleAQIConfigEntry = ConfigEntry[GoogleAQIData]


class GoogleAQICoordinator[DataT](DataUpdateCoordinator[DataT]):
    """Fetch on a fixed interval and remember when and how it went."""

    config_entry: GoogleAQIConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: GoogleAQIConfigEntry, name: str, hours: int
    ) -> None:
        """Set up the coordinator."""
        self._interval = timedelta(hours=hours)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {name}",
            update_interval=self._interval,
        )
        self.last_call: datetime | None = None
        self.next_call: datetime | None = None
        self.status: str | None = None

    @property
    def _location(self) -> tuple[str, float, float]:
        data = self.config_entry.data
        return data[CONF_API_KEY], data[CONF_LATITUDE], data[CONF_LONGITUDE]

    async def _async_update_data(self) -> DataT:
        self.last_call = dt_util.utcnow()
        try:
            data = await self._async_fetch()
        except GoogleAQIError as err:
            self.status = "error"
            self.update_interval = RETRY_INTERVAL
            self.next_call = self.last_call + RETRY_INTERVAL
            if isinstance(err, GoogleAQIAuthError):
                raise ConfigEntryAuthFailed(str(err)) from err
            raise UpdateFailed(str(err)) from err
        self.status = "successful"
        self.update_interval = self._interval
        self.next_call = self.last_call + self._interval
        return data

    @abstractmethod
    async def _async_fetch(self) -> DataT:
        """Request the data from Google."""


class CurrentCoordinator(GoogleAQICoordinator[dict[str, Any]]):
    """Current conditions."""

    def __init__(self, hass: HomeAssistant, entry: GoogleAQIConfigEntry) -> None:
        """Set up the coordinator."""
        hours = entry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL)
        super().__init__(hass, entry, "current", hours)

    async def _async_fetch(self) -> dict[str, Any]:
        data = await async_fetch_current(
            async_get_clientsession(self.hass),
            *self._location,
            self.config_entry.data.get(CONF_ADDITIONAL_INFO, False),
        )
        return {
            "region": data.get("regionCode"),
            "last_update": data.get("dateTime"),
            "indices": {i["code"]: i for i in data.get("indexes", []) if "code" in i},
            "pollutants": {
                p["code"]: p for p in data.get("pollutants", []) if "code" in p
            },
            "health_recommendations": data.get("healthRecommendations"),
        }


class ForecastCoordinator(GoogleAQICoordinator[list[dict[str, Any]]]):
    """Hourly forecast of the Universal AQI."""

    def __init__(self, hass: HomeAssistant, entry: GoogleAQIConfigEntry) -> None:
        """Set up the coordinator."""
        hours = entry.data.get(CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL)
        super().__init__(hass, entry, "forecast", hours)

    async def _async_fetch(self) -> list[dict[str, Any]]:
        length = self.config_entry.data.get(
            CONF_FORECAST_LENGTH, DEFAULT_FORECAST_LENGTH
        )
        forecasts = await async_fetch_forecast(
            async_get_clientsession(self.hass),
            *self._location,
            min(length, MAX_FORECAST_LENGTH),
        )
        result = []
        for forecast in forecasts:
            uaqi = next(
                (i for i in forecast.get("indexes", []) if i.get("code") == "uaqi"), {}
            )
            result.append(
                {
                    "datetime": forecast.get("dateTime"),
                    "aqi": uaqi.get("aqi"),
                    "dominant_pollutant": uaqi.get("dominantPollutant"),
                }
            )
        return result
