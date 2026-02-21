"""The Claude Statistics integration."""
from __future__ import annotations

import logging
import json
from datetime import timedelta

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]

API_BASE_URL = "https://api.anthropic.com/v1"
API_VERSION = "2023-06-01"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Claude Statistics from a config entry."""
    api_key = entry.data["api_key"]

    session = async_get_clientsession(hass)

    async def fetch_api_data(url: str, endpoint_name: str) -> dict:
        """Fetch data from Anthropic API endpoint, handling pagination."""
        headers = {
            "x-api-key": api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }
        end_date = dt_util.now()
        start_date = end_date - timedelta(days=6)
        params = {
            "starting_at": start_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "ending_at": end_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "bucket_width": "1d",
        }

        all_data = []
        page_num = 1
        has_more = True

        while has_more:
            async with session.get(url, headers=headers, params=params) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    _LOGGER.error(
                        "%s API error (status %s): %s",
                        endpoint_name,
                        resp.status,
                        error_text,
                    )
                    raise UpdateFailed(
                        f"{endpoint_name} API returned status {resp.status}: {error_text}"
                    )
                result = await resp.json()

                page_data = result.get("data", [])
                all_data.extend(page_data)
                has_more = result.get("has_more", False)

                if has_more:
                    # Use the last_id or appropriate cursor field for pagination
                    if page_data:
                        if "last_id" in result:
                            params["after_id"] = result["last_id"]
                        elif page_data[-1].get("id"):
                            params["after_id"] = page_data[-1]["id"]
                        else:
                            _LOGGER.warning(
                                "%s: has_more=True but no pagination cursor found",
                                endpoint_name,
                            )
                            has_more = False
                    else:
                        has_more = False

                    page_num += 1

        _LOGGER.info(
            "%s: fetched %d entries from %d page(s)",
            endpoint_name,
            len(all_data),
            page_num,
        )

        return {
            "data": all_data,
            "has_more": False,
        }

    async def async_update_data():
        """Fetch data from the Anthropic API."""
        try:
            usage_url = f"{API_BASE_URL}/usage_report/messages"
            cost_url = f"{API_BASE_URL}/cost_report"

            usage_data = await fetch_api_data(usage_url, "Usage")
            cost_data = await fetch_api_data(cost_url, "Cost")

            return {
                "usage": usage_data,
                "cost": cost_data,
            }

        except aiohttp.ClientError as err:
            _LOGGER.error("API communication error: %s", err)
            raise UpdateFailed(f"Error communicating with API: {err}") from err
        except Exception as err:
            _LOGGER.error("Unexpected error: %s", err)
            raise UpdateFailed(f"Unexpected error: {err}") from err

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="claude_api_stats",
        update_method=async_update_data,
        update_interval=DEFAULT_SCAN_INTERVAL,
    )

    # Fetch initial data - this will raise ConfigEntryNotReady if it fails
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _LOGGER.info("Setup complete")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok
