"""Config flow for Google AQI."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import GoogleAQIAuthError, GoogleAQIError, async_fetch_current
from .const import (
    CONF_ADDITIONAL_INFO,
    CONF_API_KEY,
    CONF_FORECAST_INTERVAL,
    CONF_FORECAST_LENGTH,
    CONF_INTERVAL,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    DEFAULT_FORECAST_INTERVAL,
    DEFAULT_INTERVAL,
    DOMAIN,
    MAX_FORECAST_LENGTH,
)

CONF_LOCATION = "location"
API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _hours(maximum: int) -> vol.All:
    selector = NumberSelector(
        NumberSelectorConfig(min=1, max=maximum, step=1, mode=NumberSelectorMode.BOX)
    )
    return vol.All(selector, vol.Coerce(int))


def _schema(values: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_API_KEY): API_KEY_SELECTOR,
            vol.Required(
                CONF_LOCATION,
                default={
                    CONF_LATITUDE: values[CONF_LATITUDE],
                    CONF_LONGITUDE: values[CONF_LONGITUDE],
                },
            ): LocationSelector(),
            vol.Required(
                CONF_INTERVAL, default=values.get(CONF_INTERVAL, DEFAULT_INTERVAL)
            ): _hours(24),
            vol.Required(
                CONF_FORECAST_INTERVAL,
                default=values.get(CONF_FORECAST_INTERVAL, DEFAULT_FORECAST_INTERVAL),
            ): _hours(24),
            vol.Required(
                CONF_FORECAST_LENGTH, default=values.get(CONF_FORECAST_LENGTH, 48)
            ): _hours(MAX_FORECAST_LENGTH),
            vol.Required(
                CONF_ADDITIONAL_INFO, default=values.get(CONF_ADDITIONAL_INFO, False)
            ): BooleanSelector(),
        }
    )


def _entry_data(user_input: dict[str, Any]) -> dict[str, Any]:
    """Flatten the map picker into the stored latitude and longitude."""
    data = dict(user_input)
    location = data.pop(CONF_LOCATION)
    data[CONF_LATITUDE] = location[CONF_LATITUDE]
    data[CONF_LONGITUDE] = location[CONF_LONGITUDE]
    data[CONF_API_KEY] = data[CONF_API_KEY].strip()
    return data


class GoogleAQIConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Google AQI."""

    VERSION = 1

    async def _async_check(self, data: Mapping[str, Any]) -> dict[str, str]:
        """Try one request and return form errors."""
        try:
            await async_fetch_current(
                async_get_clientsession(self.hass),
                data[CONF_API_KEY],
                data[CONF_LATITUDE],
                data[CONF_LONGITUDE],
            )
        except GoogleAQIAuthError:
            return {"base": "invalid_auth"}
        except GoogleAQIError:
            return {"base": "cannot_connect"}
        return {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a location."""
        errors: dict[str, str] = {}
        values: Mapping[str, Any] = {
            CONF_LATITUDE: self.hass.config.latitude,
            CONF_LONGITUDE: self.hass.config.longitude,
        }
        if user_input is not None:
            data = values = _entry_data(user_input)
            self._async_abort_entries_match(
                {
                    CONF_LATITUDE: data[CONF_LATITUDE],
                    CONF_LONGITUDE: data[CONF_LONGITUDE],
                }
            )
            if not (errors := await self._async_check(data)):
                return self.async_create_entry(title="Google AQI", data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _schema(values), user_input or {}
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the settings of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        values: Mapping[str, Any] = entry.data
        if user_input is not None:
            data = values = _entry_data(user_input)
            if not (errors := await self._async_check(data)):
                return self.async_update_reload_and_abort(entry, data_updates=data)

        schema = self.add_suggested_values_to_schema(
            _schema(values), {CONF_API_KEY: values[CONF_API_KEY]}
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start when Google rejects the key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            errors = await self._async_check({**entry.data, CONF_API_KEY: key})
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: key}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): API_KEY_SELECTOR}),
            errors=errors,
        )
