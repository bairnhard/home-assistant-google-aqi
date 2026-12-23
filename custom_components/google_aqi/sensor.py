"""Sensors for Google AQI."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ADDITIONAL_INFO, DOMAIN
from .coordinator import CurrentCoordinator, GoogleAQIConfigEntry

PARALLEL_UPDATES = 0

UNITS = {
    "MICROGRAMS_PER_CUBIC_METER": "µg/m³",
    "PARTS_PER_BILLION": "ppb",
}


def _pollutant(
    key: str,
    name: str,
    icon: str = "mdi:molecule",
    device_class: SensorDeviceClass | None = None,
) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        name=name,
        icon=icon,
        device_class=device_class,
        state_class=SensorStateClass.MEASUREMENT,
    )


AQI = SensorEntityDescription(
    key="aqi",
    name="AQI",
    icon="mdi:air-filter",
    device_class=SensorDeviceClass.AQI,
    state_class=SensorStateClass.MEASUREMENT,
)
DOMINANT_POLLUTANT = SensorEntityDescription(
    key="dominant_pollutant", name="Dominant Pollutant", icon="mdi:chemical-weapon"
)
POLLUTANTS = (
    _pollutant("pm25", "PM2.5", "mdi:blur", SensorDeviceClass.PM25),
    _pollutant("pm10", "PM10", "mdi:blur", SensorDeviceClass.PM10),
    _pollutant("co", "CO"),
    _pollutant("no2", "NO2"),
    _pollutant("o3", "O3"),
    _pollutant("so2", "SO2"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoogleAQIConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of a config entry."""
    coordinator = entry.runtime_data.current
    async_add_entities(
        [
            AqiSensor(coordinator, AQI),
            DominantPollutantSensor(coordinator, DOMINANT_POLLUTANT),
            *(PollutantSensor(coordinator, desc) for desc in POLLUTANTS),
        ]
    )


class GoogleAQISensor(CoordinatorEntity[CurrentCoordinator], SensorEntity):
    """Base class for the Google AQI sensors."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: CurrentCoordinator, description: SensorEntityDescription
    ) -> None:
        """Set up the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Google AQI",
            manufacturer="Google",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _uaqi(self) -> dict[str, Any]:
        return self.coordinator.data["indices"].get("uaqi", {})


class AqiSensor(GoogleAQISensor):
    """Universal AQI, with local indices and the forecast as attributes."""

    _unrecorded_attributes = frozenset({"forecast", "health_recommendations"})

    async def async_added_to_hass(self) -> None:
        """Also follow the forecast coordinator."""
        await super().async_added_to_hass()
        forecast = self.coordinator.config_entry.runtime_data.forecast
        self.async_on_remove(forecast.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> int | None:
        """Return the Universal AQI."""
        return self._uaqi.get("aqi")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return details, local indices and the forecast."""
        current = self.coordinator
        forecast = current.config_entry.runtime_data.forecast
        data = current.data
        attributes = {
            "category": self._uaqi.get("category"),
            "dominant_pollutant": self._uaqi.get("dominantPollutant"),
            "region": data["region"],
            "last_update": data["last_update"],
            "health_recommendations": data["health_recommendations"],
            "forecast": forecast.data or [],
            "last_current_api_call": current.last_call,
            "next_current_api_call": current.next_call,
            "current_api_status": current.status,
            "last_forecast_api_call": forecast.last_call,
            "next_forecast_api_call": forecast.next_call,
            "forecast_api_status": forecast.status,
        }
        for code, index in data["indices"].items():
            attributes[f"index_{code}"] = {
                "aqi": index.get("aqi"),
                "category": index.get("category"),
                "dominant_pollutant": index.get("dominantPollutant"),
            }
        return attributes


class DominantPollutantSensor(GoogleAQISensor):
    """Pollutant that determines the Universal AQI."""

    @property
    def native_value(self) -> str | None:
        """Return the pollutant code."""
        return self._uaqi.get("dominantPollutant")


class PollutantSensor(GoogleAQISensor):
    """Concentration of one pollutant."""

    @property
    def _pollutant(self) -> dict[str, Any]:
        return self.coordinator.data["pollutants"].get(self.entity_description.key, {})

    @property
    def native_value(self) -> float | None:
        """Return the concentration."""
        return self._pollutant.get("concentration", {}).get("value")

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the unit Google reports."""
        units = self._pollutant.get("concentration", {}).get("units")
        return UNITS.get(units, units)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the raw unit and, if enabled, sources and effects."""
        if not (pollutant := self._pollutant):
            return None
        attributes = {"unit": pollutant.get("concentration", {}).get("units")}
        if self.coordinator.config_entry.data.get(CONF_ADDITIONAL_INFO):
            info = pollutant.get("additionalInfo", {})
            attributes["sources"] = info.get("sources")
            attributes["effects"] = info.get("effects")
        return attributes
