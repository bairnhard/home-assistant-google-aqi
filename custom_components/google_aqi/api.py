"""Client for the Google Air Quality API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp

BASE_URL = "https://airquality.googleapis.com/v1"
CURRENT_URL = f"{BASE_URL}/currentConditions:lookup"
FORECAST_URL = f"{BASE_URL}/forecast:lookup"
TIMEOUT = aiohttp.ClientTimeout(total=30)


class GoogleAQIError(Exception):
    """The request failed."""


class GoogleAQIAuthError(GoogleAQIError):
    """The API key was rejected or may not use the Air Quality API."""


async def _post(
    session: aiohttp.ClientSession, url: str, api_key: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Send one request. Error messages never contain the URL or the key."""
    try:
        async with session.post(
            url, json=body, params={"key": api_key}, timeout=TIMEOUT
        ) as response:
            if response.status == 200:
                return await response.json()
            status, text = response.status, await response.text()
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise GoogleAQIError(type(err).__name__) from None

    message = f"HTTP {status}: {text[:300].replace(api_key, '***')}"
    if status in (401, 403) or (status == 400 and "API_KEY_INVALID" in text):
        raise GoogleAQIAuthError(message)
    raise GoogleAQIError(message)


async def async_fetch_current(
    session: aiohttp.ClientSession,
    api_key: str,
    latitude: float,
    longitude: float,
    additional_info: bool = False,
) -> dict[str, Any]:
    """Return the current conditions."""
    computations = [
        "HEALTH_RECOMMENDATIONS",
        "LOCAL_AQI",
        "DOMINANT_POLLUTANT_CONCENTRATION",
        "POLLUTANT_CONCENTRATION",
    ]
    if additional_info:
        computations.append("POLLUTANT_ADDITIONAL_INFO")
    body = {
        "location": {"latitude": latitude, "longitude": longitude},
        "extraComputations": computations,
    }
    return await _post(session, CURRENT_URL, api_key, body)


async def async_fetch_forecast(
    session: aiohttp.ClientSession,
    api_key: str,
    latitude: float,
    longitude: float,
    hours: int,
) -> list[dict[str, Any]]:
    """Return `hours` hourly forecasts, starting with the next full hour."""
    start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    start += timedelta(hours=1)
    # The end time is inclusive.
    end = start + timedelta(hours=hours - 1)
    body: dict[str, Any] = {
        "location": {"latitude": latitude, "longitude": longitude},
        "period": {
            "startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "pageSize": hours,
    }

    forecasts: list[dict[str, Any]] = []
    # The API may return fewer records per page than requested.
    for _ in range(hours):
        data = await _post(session, FORECAST_URL, api_key, body)
        forecasts.extend(data.get("hourlyForecasts", []))
        token = data.get("nextPageToken")
        if not token or len(forecasts) >= hours:
            break
        body["pageToken"] = token

    if not forecasts:
        raise GoogleAQIError("The response contained no forecast")
    return forecasts[:hours]
