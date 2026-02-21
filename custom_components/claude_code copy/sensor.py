"""Support for Claude Code Statistics sensors using Anthropic Admin API."""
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


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Claude Code API Statistics sensor."""
    _LOGGER.debug("Setting up sensor platform for config entry %s", config_entry.entry_id)
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]

    _LOGGER.debug(
        "Coordinator data available: %s, data: %s",
        coordinator.data is not None,
        type(coordinator.data).__name__ if coordinator.data else "None",
    )

    sensors = [
        ClaudeAPIUsageSensor(coordinator, sensor_type, name, icon)
        for sensor_type, name, icon in SENSOR_CONFIGS
    ]

    _LOGGER.info("Adding %d Claude Code sensors", len(sensors))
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

        _LOGGER.debug(
            "Initialized sensor: %s (type: %s, id: %s)",
            self._attr_name,
            sensor_type,
            self._attr_unique_id,
        )

        # Set device class and unit for cost sensor
        if sensor_type == "total_cost":
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "USD"
            self._attr_suggested_display_precision = 4

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            _LOGGER.warning(
                "Sensor %s: coordinator.data is None",
                self._sensor_type,
            )
            return None

        data = self.coordinator.data
        usage_data = data.get("usage", {})
        cost_data = data.get("cost", {})

        _LOGGER.debug(
            "Sensor %s: processing data - usage entries: %d, cost entries: %d",
            self._sensor_type,
            len(usage_data.get("data", [])),
            len(cost_data.get("data", [])),
        )

        # Log sample entry structure to verify field names
        if usage_data.get("data") and self._sensor_type in TOKEN_FIELD_MAPPING:
            sample_entry = usage_data["data"][0]
            _LOGGER.debug(
                "Sensor %s: sample usage entry keys: %s",
                self._sensor_type,
                list(sample_entry.keys()),
            )
        if cost_data.get("data") and self._sensor_type == "total_cost":
            sample_entry = cost_data["data"][0]
            _LOGGER.debug(
                "Sensor %s: sample cost entry keys: %s",
                self._sensor_type,
                list(sample_entry.keys()),
            )

        if self._sensor_type in TOKEN_FIELD_MAPPING:
            field = TOKEN_FIELD_MAPPING[self._sensor_type]
            entries = usage_data.get("data", [])
            total = 0
            result_count = 0

            # Data is nested: each entry has a "results" array with the actual data
            for entry in entries:
                for result in entry.get("results", []):
                    if field == "cache_creation":
                        # Cache creation is nested in its own object
                        cache_creation = result.get("cache_creation", {})
                        total += cache_creation.get("ephemeral_5m_input_tokens", 0)
                        total += cache_creation.get("ephemeral_1h_input_tokens", 0)
                    else:
                        total += result.get(field, 0)
                    result_count += 1

            _LOGGER.debug(
                "Sensor %s (%s): calculated total %s from %d entries with %d results",
                self._sensor_type,
                field,
                total,
                len(entries),
                result_count,
            )
            return total

        elif self._sensor_type == "total_cost":
            entries = cost_data.get("data", [])
            total = 0
            result_count = 0
            daily_costs = []

            # Data is nested: each entry has a "results" array with the actual data
            for entry in entries:
                day_total = 0
                for result in entry.get("results", []):
                    # Amount is returned as a string, convert to float
                    amount_str = result.get("amount", "0")
                    amount = float(amount_str) if amount_str else 0
                    day_total += amount
                    total += amount
                    result_count += 1

                if day_total > 0:
                    date = entry.get("starting_at", "unknown")
                    daily_costs.append(f"{date}: ${day_total:.4f}")

            rounded = round(total, 4)
            _LOGGER.info(
                "Sensor %s: calculated cost $%s from %d entries with %d results. Daily breakdown: %s",
                self._sensor_type,
                rounded,
                len(entries),
                result_count,
                ", ".join(daily_costs) if daily_costs else "none",
            )
            return rounded

        elif self._sensor_type == "requests_today":
            today = dt_util.now().strftime("%Y-%m-%d")
            entries = usage_data.get("data", [])
            _LOGGER.debug(
                "Sensor %s: looking for today's date %s in %d entries",
                self._sensor_type,
                today,
                len(entries),
            )
            for entry in entries:
                # Check both start_time and starting_at fields
                start_time = entry.get("start_time", "") or entry.get("starting_at", "")
                if start_time.startswith(today):
                    # Count the number of results in this day's entry
                    count = len(entry.get("results", []))
                    _LOGGER.debug(
                        "Sensor %s: found today's entry with %d result(s)",
                        self._sensor_type,
                        count,
                    )
                    return count
            _LOGGER.debug(
                "Sensor %s: no entry found for today (%s)",
                self._sensor_type,
                today,
            )
            return 0

        _LOGGER.warning("Sensor %s: unknown sensor type", self._sensor_type)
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
        model_stats = defaultdict(lambda: {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_creation_tokens": 0, "requests": 0})
        for entry in usage_data.get("data", []):
            # Data is nested in results array
            for result in entry.get("results", []):
                model = result.get("model", "unknown")
                model_stats[model]["input_tokens"] += result.get("uncached_input_tokens", 0)
                model_stats[model]["output_tokens"] += result.get("output_tokens", 0)
                model_stats[model]["cache_read_tokens"] += result.get("cache_read_input_tokens", 0)
                # Cache creation is nested in its own object
                cache_creation = result.get("cache_creation", {})
                model_stats[model]["cache_creation_tokens"] += cache_creation.get("ephemeral_5m_input_tokens", 0) + cache_creation.get("ephemeral_1h_input_tokens", 0)
                model_stats[model]["requests"] += 1

        attrs["models"] = dict(model_stats)

        # Add historical data
        today = dt_util.now().strftime("%Y-%m-%d")
        yesterday = (dt_util.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        # Calculate yesterday's value for this sensor
        yesterday_value = self._calculate_value_for_date(
            usage_data, cost_data, yesterday
        )
        if yesterday_value is not None:
            attrs["yesterday"] = yesterday_value

        # Calculate today's value
        today_value = self._calculate_value_for_date(
            usage_data, cost_data, today
        )
        if today_value is not None:
            attrs["today"] = today_value

        # Add last 7 days breakdown
        daily_breakdown = {}
        for days_ago in range(7):
            date = (dt_util.now() - timedelta(days=days_ago)).strftime("%Y-%m-%d")
            value = self._calculate_value_for_date(usage_data, cost_data, date)
            if value is not None:
                daily_breakdown[date] = value

        if daily_breakdown:
            attrs["last_7_days"] = daily_breakdown

        # Calculate day-over-day change
        if yesterday_value is not None and today_value is not None:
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
        # Find entries for the specific date (check both field names)
        date_usage_entries = [
            entry
            for entry in usage_data.get("data", [])
            if (entry.get("start_time", "") or entry.get("starting_at", "")).startswith(date)
        ]
        date_cost_entries = [
            entry
            for entry in cost_data.get("data", [])
            if (entry.get("start_time", "") or entry.get("starting_at", "")).startswith(date)
        ]

        _LOGGER.debug(
            "Sensor %s: calculating value for date %s - found %d usage entries, %d cost entries",
            self._sensor_type,
            date,
            len(date_usage_entries),
            len(date_cost_entries),
        )

        if self._sensor_type in TOKEN_FIELD_MAPPING:
            field = TOKEN_FIELD_MAPPING[self._sensor_type]
            value = 0
            # Data is nested in results array
            for entry in date_usage_entries:
                for result in entry.get("results", []):
                    if field == "cache_creation":
                        # Cache creation is nested in its own object
                        cache_creation = result.get("cache_creation", {})
                        value += cache_creation.get("ephemeral_5m_input_tokens", 0)
                        value += cache_creation.get("ephemeral_1h_input_tokens", 0)
                    else:
                        value += result.get(field, 0)
            _LOGGER.debug(
                "Sensor %s: date %s %s = %s",
                self._sensor_type,
                date,
                field,
                value,
            )
            return value

        elif self._sensor_type == "total_cost":
            total = 0
            # Data is nested in results array
            for entry in date_cost_entries:
                for result in entry.get("results", []):
                    amount_str = result.get("amount", "0")
                    total += float(amount_str) if amount_str else 0
            rounded = round(total, 4)
            _LOGGER.debug(
                "Sensor %s: date %s cost = %s",
                self._sensor_type,
                date,
                rounded,
            )
            return rounded

        elif self._sensor_type == "requests_today":
            for entry in date_usage_entries:
                # Count the number of results
                count = len(entry.get("results", []))
                _LOGGER.debug(
                    "Sensor %s: date %s requests = %s",
                    self._sensor_type,
                    date,
                    count,
                )
                return count
            _LOGGER.debug(
                "Sensor %s: date %s no requests found",
                self._sensor_type,
                date,
            )
            return 0

        return None
