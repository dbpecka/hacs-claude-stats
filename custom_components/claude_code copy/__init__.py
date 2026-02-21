"""The Claude Code Statistics integration."""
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
    """Set up Claude Code Statistics from a config entry."""
    api_key = entry.data["api_key"]
    organization_id = entry.data["organization_id"]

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
            usage_url = f"{API_BASE_URL}/organizations/{organization_id}/usage_report/messages"
            cost_url = f"{API_BASE_URL}/organizations/{organization_id}/cost_report"

            _LOGGER.debug("Starting API data fetch for organization %s", organization_id)

            usage_data = await fetch_api_data(usage_url, "Usage")
            cost_data = await fetch_api_data(cost_url, "Cost")

            obj = {
                "usage": usage_data,
                "cost": cost_data,
            }

            _LOGGER.info(
                "API data fetched successfully - Usage entries: %d, Cost entries: %d",
                len(usage_data.get("data", [])),
                len(cost_data.get("data", [])),
            )
            _LOGGER.debug("Full API response: %s", json.dumps(obj))

            # Log sample entries to verify structure
            if usage_data.get("data"):
                _LOGGER.debug("Sample usage entry: %s", json.dumps(usage_data["data"][0]))
            else:
                _LOGGER.warning("No usage data entries returned!")

            if cost_data.get("data"):
                _LOGGER.debug("Sample cost entry: %s", json.dumps(cost_data["data"][0]))
                # Log all cost entries with their details
                for entry in cost_data.get("data", []):
                    for result in entry.get("results", []):
                        _LOGGER.info(
                            "Cost entry: date=%s, amount=%s, cost_type=%s, workspace_id=%s, description=%s",
                            entry.get("starting_at"),
                            result.get("amount"),
                            result.get("cost_type"),
                            result.get("workspace_id"),
                            result.get("description"),
                        )
            else:
                _LOGGER.warning("No cost data entries returned!")

            return obj

        except aiohttp.ClientError as err:
            _LOGGER.error("API communication error: %s", err, exc_info=True)
            raise UpdateFailed(f"Error communicating with API: {err}") from err
        except Exception as err:
            _LOGGER.error("Unexpected error during data fetch: %s", err, exc_info=True)
            raise UpdateFailed(f"Unexpected error: {err}") from err

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="claude_api_stats",
        update_method=async_update_data,
        update_interval=DEFAULT_SCAN_INTERVAL,
    )

    _LOGGER.info(
        "Created coordinator with update interval: %s",
        DEFAULT_SCAN_INTERVAL,
    )

    # Fetch initial data - this will raise ConfigEntryNotReady if it fails
    _LOGGER.debug("Starting initial data refresh")
    await coordinator.async_config_entry_first_refresh()
    _LOGGER.info("Initial data refresh completed successfully")

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
    }

    _LOGGER.debug("Setting up platforms: %s", PLATFORMS)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _LOGGER.info("Claude Code Statistics integration setup complete")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok
