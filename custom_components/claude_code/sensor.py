"""Support for Claude Statistics sensors using Anthropic Admin API."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt as dt_util

from .const import DEFAULT_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

SENSOR_CONFIGS = [
    ("total_input_tokens", "Input Tokens", "mdi:file-import"),
    ("total_output_tokens", "Output Tokens", "mdi:file-export"),
    ("total_cache_read_tokens", "Cache Read Tokens", "mdi:cached"),
    ("total_cache_creation_tokens", "Cache Creation Tokens", "mdi:cache-plus"),
    ("total_cost", "Total Cost", "mdi:currency-usd"),
    ("requests_today", "Requests Today", "mdi:api"),
]

TOKEN_FIELD_MAPPING = {
    "total_input_tokens": "uncached_input_tokens",
    "total_output_tokens": "output_tokens",
    "total_cache_read_tokens": "cache_read_input_tokens",
    "total_cache_creation_tokens": "cache_creation",  # Special handling needed
}


def _get_entry_date(entry: dict) -> str:
    """Get date from entry, handling both field names."""
    return entry.get("start_time") or entry.get("starting_at", "")


def _extract_token_value(data: list, field: str, date_filter: str = None) -> int:
    """Extract token values from nested results structure.

    Args:
        data: List of daily entries from API
        field: Field name to extract (or "cache_creation" for special handling)
        date_filter: Optional date string to filter by (e.g., "2026-02-21")

    Returns:
        Total token count
    """
    total = 0
    for entry in data:
        if date_filter and not _get_entry_date(entry).startswith(date_filter):
            continue

        for result in entry.get("results", []):
            if field == "cache_creation":
                cache = result.get("cache_creation", {})
                total += cache.get("ephemeral_5m_input_tokens", 0)
                total += cache.get("ephemeral_1h_input_tokens", 0)
            else:
                total += result.get(field, 0)

    return total


def _extract_cost_value(data: list, date_filter: str = None) -> float:
    """Extract cost values from nested results structure.

    Args:
        data: List of daily entries from API
        date_filter: Optional date string to filter by (e.g., "2026-02-21")

    Returns:
        Total cost as float
    """
    total = 0.0
    for entry in data:
        if date_filter and not _get_entry_date(entry).startswith(date_filter):
            continue

        for result in entry.get("results", []):
            amount_str = result.get("amount", "0")
            total += float(amount_str) if amount_str else 0.0

    return round(total, 4)


def _count_requests(data: list, date_filter: str = None) -> int:
    """Count number of result entries (requests) for a date.

    Args:
        data: List of daily entries from API
        date_filter: Optional date string to filter by (e.g., "2026-02-21")

    Returns:
        Number of requests
    """
    for entry in data:
        if date_filter and not _get_entry_date(entry).startswith(date_filter):
            continue
        return len(entry.get("results", []))
    return 0


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Claude API Statistics sensor."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]

    sensors = [
        ClaudeAPIUsageSensor(coordinator, sensor_type, name, icon)
        for sensor_type, name, icon in SENSOR_CONFIGS
    ]

    async_add_entities(sensors)


class ClaudeAPIUsageSensor(CoordinatorEntity, SensorEntity):
    """Representation of a Claude API Statistics sensor."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        sensor_type: str,
        name: str,
        icon: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._sensor_type = sensor_type
        self._attr_name = f"{DEFAULT_NAME} {name}"
        self._attr_unique_id = f"claude_code_{sensor_type}"
        self._attr_icon = icon
        self._attr_state_class = SensorStateClass.TOTAL

        # Set device class and unit for cost sensor
        if sensor_type == "total_cost":
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "USD"
            self._attr_suggested_display_precision = 4

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None

        data = self.coordinator.data
        usage_data = data.get("usage", {}).get("data", [])
        cost_data = data.get("cost", {}).get("data", [])

        if self._sensor_type in TOKEN_FIELD_MAPPING:
            field = TOKEN_FIELD_MAPPING[self._sensor_type]
            return _extract_token_value(usage_data, field)

        elif self._sensor_type == "total_cost":
            return _extract_cost_value(cost_data)

        elif self._sensor_type == "requests_today":
            today = dt_util.now().strftime("%Y-%m-%d")
            return _count_requests(usage_data, today)

        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes including historical data."""
        if self.coordinator.data is None:
            return {}

        data = self.coordinator.data
        usage_data = data.get("usage", {})
        cost_data = data.get("cost", {})
        attrs = {}

        # Add breakdown by model
        model_stats = defaultdict(
            lambda: {
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "cache_creation_tokens": 0,
                "requests": 0,
            }
        )
        for entry in usage_data.get("data", []):
            for result in entry.get("results", []):
                model = result.get("model", "unknown")
                model_stats[model]["input_tokens"] += result.get("uncached_input_tokens", 0)
                model_stats[model]["output_tokens"] += result.get("output_tokens", 0)
                model_stats[model]["cache_read_tokens"] += result.get(
                    "cache_read_input_tokens", 0
                )
                cache_creation = result.get("cache_creation", {})
                model_stats[model]["cache_creation_tokens"] += cache_creation.get(
                    "ephemeral_5m_input_tokens", 0
                ) + cache_creation.get("ephemeral_1h_input_tokens", 0)
                model_stats[model]["requests"] += 1

        attrs["models"] = dict(model_stats)

        # Calculate historical data for last 7 days
        daily_breakdown = {}
        for days_ago in range(7):
            date = (dt_util.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
            value = self._calculate_value_for_date(usage_data, cost_data, date)
            if value is not None and value > 0:
                daily_breakdown[date] = value

        # Add individual day attributes
        today = dt_util.now().strftime("%Y-%m-%d")
        yesterday = (dt_util.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        if today in daily_breakdown:
            attrs["today"] = daily_breakdown[today]
        if yesterday in daily_breakdown:
            attrs["yesterday"] = daily_breakdown[yesterday]

        if daily_breakdown:
            attrs["last_7_days"] = daily_breakdown

        # Calculate day-over-day change
        if yesterday in daily_breakdown and today in daily_breakdown:
            yesterday_value = daily_breakdown[yesterday]
            today_value = daily_breakdown[today]
            if yesterday_value > 0:
                change_pct = ((today_value - yesterday_value) / yesterday_value) * 100
                attrs["day_over_day_change"] = round(change_pct, 2)
                attrs["day_over_day_change_absolute"] = today_value - yesterday_value

        attrs["last_updated"] = dt_util.now().isoformat()

        return attrs

    def _calculate_value_for_date(
        self, usage_data: dict, cost_data: dict, date: str
    ) -> Any:
        """Calculate the sensor value for a specific date."""
        usage_entries = usage_data.get("data", [])
        cost_entries = cost_data.get("data", [])

        if self._sensor_type in TOKEN_FIELD_MAPPING:
            field = TOKEN_FIELD_MAPPING[self._sensor_type]
            return _extract_token_value(usage_entries, field, date)

        elif self._sensor_type == "total_cost":
            return _extract_cost_value(cost_entries, date)

        elif self._sensor_type == "requests_today":
            return _count_requests(usage_entries, date)

        return None
