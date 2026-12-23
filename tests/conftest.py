"""Fixtures with a simulated Google API."""

from datetime import UTC, datetime, timedelta

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)

from custom_components.google_aqi.api import CURRENT_URL, FORECAST_URL


def _concentration(code: str, value: float, units: str) -> dict:
    return {
        "code": code,
        "concentration": {"value": value, "units": units},
        "additionalInfo": {"sources": f"{code} sources", "effects": f"{code} effects"},
    }


CURRENT = {
    "dateTime": "2026-12-23T14:00:00Z",
    "regionCode": "de",
    "indexes": [
        {"code": "uaqi", "aqi": 72, "category": "Good", "dominantPollutant": "pm25"},
        {"code": "deu_uba", "category": "Moderate", "dominantPollutant": "o3"},
    ],
    "pollutants": [
        _concentration("pm25", 8.5, "MICROGRAMS_PER_CUBIC_METER"),
        _concentration("pm10", 12.0, "MICROGRAMS_PER_CUBIC_METER"),
        _concentration("co", 210.0, "PARTS_PER_BILLION"),
        _concentration("no2", 9.0, "PARTS_PER_BILLION"),
        _concentration("o3", 31.0, "PARTS_PER_BILLION"),
        _concentration("so2", 1.0, "PARTS_PER_BILLION"),
    ],
    "healthRecommendations": {"generalPopulation": "Enjoy your day."},
}


class FakeGoogle:
    """Answers requests and pages the forecast like the real API."""

    def __init__(self) -> None:
        self.current_status = 200
        self.forecast_status = 200
        self.error_body = {"error": {"message": "nope"}}
        self.page_limit = 24

    async def current(self, method, url, data):
        if self.current_status != 200:
            return AiohttpClientMockResponse(
                method, url, status=self.current_status, json=self.error_body
            )
        return AiohttpClientMockResponse(method, url, json=CURRENT)

    async def forecast(self, method, url, data):
        if self.forecast_status != 200:
            return AiohttpClientMockResponse(
                method, url, status=self.forecast_status, json=self.error_body
            )
        start = datetime.fromisoformat(data["period"]["startTime"])
        end = datetime.fromisoformat(data["period"]["endTime"])
        total = int((end - start) / timedelta(hours=1)) + 1
        offset = int(data.get("pageToken", 0))
        count = min(self.page_limit, data["pageSize"], total - offset)
        body = {
            "hourlyForecasts": [
                {
                    "dateTime": (start + timedelta(hours=i))
                    .astimezone(UTC)
                    .strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "indexes": [{"code": "uaqi", "aqi": i, "dominantPollutant": "o3"}],
                }
                for i in range(offset, offset + count)
            ]
        }
        if offset + count < total:
            body["nextPageToken"] = str(offset + count)
        return AiohttpClientMockResponse(method, url, json=body)


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Load the integration from this repository."""


@pytest.fixture
def google(aioclient_mock):
    """Simulate the Google Air Quality API."""
    fake = FakeGoogle()
    aioclient_mock.post(CURRENT_URL, side_effect=fake.current)
    aioclient_mock.post(FORECAST_URL, side_effect=fake.forecast)
    fake.mock = aioclient_mock
    return fake
