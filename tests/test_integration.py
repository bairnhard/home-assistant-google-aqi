"""Tests for setup, sensors, polling and the config flow."""

from datetime import timedelta

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.google_aqi.api import CURRENT_URL, FORECAST_URL
from custom_components.google_aqi.const import DOMAIN

# The shape saved by version 1.0.1.
DATA = {
    "api_key": "secret-key",
    "latitude": 48.1,
    "longitude": 11.5,
    "interval": 3,
    "forecast_interval": 6,
    "forecast_length": 48,
    "get_additional_info": True,
}
KEYS = ["aqi", "dominant_pollutant", "pm25", "pm10", "co", "no2", "o3", "so2"]


async def _setup(hass, **changes):
    entry = MockConfigEntry(domain=DOMAIN, title="Google AQI", data=DATA | changes)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _calls(google, url):
    return sum(str(call[1]).startswith(url) for call in google.mock.mock_calls)


async def test_sensors(hass, google):
    entry = await _setup(hass)
    registry = er.async_get(hass)
    for key in KEYS:
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")

    aqi = hass.states.get("sensor.google_aqi_aqi")
    assert aqi.state == "72"
    assert aqi.attributes["category"] == "Good"
    assert aqi.attributes["index_uaqi"]["aqi"] == 72
    assert aqi.attributes["index_deu_uba"]["category"] == "Moderate"
    assert aqi.attributes["health_recommendations"]
    assert aqi.attributes["current_api_status"] == "successful"
    assert aqi.attributes["forecast_api_status"] == "successful"
    assert aqi.attributes["next_current_api_call"] - aqi.attributes[
        "last_current_api_call"
    ] == timedelta(hours=3)

    pm25 = hass.states.get("sensor.google_aqi_pm2_5")
    assert pm25.state == "8.5"
    assert pm25.attributes["unit_of_measurement"] in ("µg/m³", "μg/m³")
    assert pm25.attributes["unit"] == "MICROGRAMS_PER_CUBIC_METER"
    assert pm25.attributes["sources"] == "pm25 sources"
    assert (
        hass.states.get("sensor.google_aqi_co").attributes["unit_of_measurement"]
        == "ppb"
    )


async def test_forecast_reads_all_pages(hass, google):
    await _setup(hass, forecast_length=96)
    forecast = hass.states.get("sensor.google_aqi_aqi").attributes["forecast"]
    assert [item["aqi"] for item in forecast] == list(range(96))
    assert _calls(google, FORECAST_URL) == 4


async def test_intervals(hass, google, freezer):
    await _setup(hass, interval=1, forecast_interval=2)
    for _ in range(6):
        freezer.tick(timedelta(hours=1, seconds=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert _calls(google, CURRENT_URL) == 7
    # Two pages of 24 per forecast: at start and after 2, 4 and 6 hours.
    assert _calls(google, FORECAST_URL) == 8


async def test_outage_and_retry(hass, google, freezer):
    await _setup(hass)
    google.current_status = 500
    freezer.tick(timedelta(hours=3, seconds=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.google_aqi_pm10").state == "unavailable"

    google.current_status = 200
    freezer.tick(timedelta(minutes=15, seconds=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.google_aqi_pm10").state == "12.0"


async def test_forecast_failure_keeps_current_values(hass, google):
    google.forecast_status = 500
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    aqi = hass.states.get("sensor.google_aqi_aqi")
    assert aqi.state == "72"
    assert aqi.attributes["forecast"] == []
    assert aqi.attributes["forecast_api_status"] == "error"


async def test_rejected_key_starts_reauth(hass, google):
    google.current_status = 403
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flow = hass.config_entries.flow.async_progress()[0]
    assert flow["context"]["source"] == "reauth"

    google.current_status = 200
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_key": "new-key"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data["api_key"] == "new-key"
    assert entry.state is ConfigEntryState.LOADED


async def test_key_is_not_logged(hass, google, caplog):
    google.current_status = 500
    google.error_body = {"error": {"message": "bad secret-key"}}
    await _setup(hass)
    assert "secret-key" not in caplog.text


async def test_unload(hass, google):
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)


def _input(**changes):
    return {
        "api_key": " secret-key ",
        "location": {"latitude": 48.1, "longitude": 11.5},
        "interval": 1,
        "forecast_interval": 6,
        "forecast_length": 48,
        "get_additional_info": False,
    } | changes


async def test_config_flow(hass, google):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    google.current_status = 400
    google.error_body = {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _input())
    assert result["errors"] == {"base": "invalid_auth"}

    google.current_status = 200
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _input())
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA | {"interval": 1, "get_additional_info": False}

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _input())
    assert result["reason"] == "already_configured"


async def test_reconfigure(hass, google):
    entry = await _setup(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _input(interval=12)
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["interval"] == 12
    assert entry.state is ConfigEntryState.LOADED
