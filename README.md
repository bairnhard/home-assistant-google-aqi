# Google AQI

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://hacs.xyz/docs/setup/custom_repositories)
[![GitHub release](https://img.shields.io/github/v/release/bairnhard/home-assistant-google-aqi?style=for-the-badge)](https://github.com/bairnhard/home-assistant-google-aqi/releases)

A custom integration for Home Assistant to monitor air quality using Google’s Air Quality API. This integration fetches current air quality data and provides forecasts for up to 96 hours in the future.

## Features
- Universal AQI and the dominant pollutant
- Sensors for PM2.5, PM10, CO, NO2, O3 and SO2
- The local AQI of your country (for example US EPA or German UBA) as `index_<code>` attributes
- Hourly forecast of the Universal AQI for up to 96 hours
- Health recommendations, and optionally sources and effects of each pollutant

Requires Home Assistant 2025.8 or newer.

## Installation

### HACS
1. In HACS, open the menu and choose **Custom repositories**.
2. Add `https://github.com/bairnhard/home-assistant-google-aqi` with the type **Integration**.
3. Download **Google AQI** and restart Home Assistant.

### Manual
Copy `custom_components/google_aqi` from the [latest release](https://github.com/bairnhard/home-assistant-google-aqi/releases) into your `config/custom_components/` folder and restart Home Assistant.

## Configuration
Go to **Settings** > **Devices & services** > **Add integration** and search for **Google AQI**.

| Setting | Meaning | Default |
|---|---|---|
| API key | Key with the Air Quality API enabled | |
| Location | Picked on a map | your home |
| Update interval | Hours between requests for current values (1 to 24) | 3 |
| Forecast interval | Hours between forecast requests (1 to 24) | 6 |
| Forecast length | Hours of forecast (1 to 96) | 48 |
| Sources and effects | Adds text attributes to the pollutant sensors | off |

To change settings later, choose **Reconfigure** in the menu of the integration entry. To refresh now, call `homeassistant.update_entity` on the AQI sensor.

Google bills the Air Quality API per request. Each forecast update can take several requests, one for every page of results.

## Attributes of the AQI sensor
The Universal AQI runs from 0 to 100, and higher is better. Local indices use their own scales.

- `category`, `dominant_pollutant`, `region`, `last_update`, `health_recommendations`
- `index_uaqi`, plus the local index such as `index_usa_epa` or `index_deu_uba`, each with `aqi`, `category` and `dominant_pollutant`
- `forecast`: a list with `datetime` (UTC), `aqi` and `dominant_pollutant`
- `last_current_api_call`, `next_current_api_call`, `current_api_status`
- `last_forecast_api_call`, `next_forecast_api_call`, `forecast_api_status`

`forecast` and `health_recommendations` are not stored in the recorder database.

### API Key Setup
1. Go to the Google Cloud Console.
2. Create a project and enable the Air Quality API.
3. Generate an API key and add it to the integration configuration.

### Development
```bash
pip install pytest-homeassistant-custom-component
python -m pytest
```

### Issues & Feature Requests
If you encounter any issues or have feature requests, please open an issue on the GitHub repository.

### License
This project is licensed under the MIT License.

