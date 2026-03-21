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

# (sensor_type, display_name, icon)
SENSOR_CONFIGS = [
    ("input_tokens", "Input Tokens Today", "mdi:file-import"),
    ("output_tokens", "Output Tokens Today", "mdi:file-export"),
    ("cache_read_tokens", "Cache Read Tokens Today", "mdi:cached"),
    ("cache_creation_tokens", "Cache Creation Tokens Today", "mdi:cache-plus"),
    ("cost", "Cost Today", "mdi:currency-usd"),
    ("requests", "Requests Today", "mdi:api"),
]

# Maps sensor_type -> (data_source, api_field)
# api_field=None means the sensor has special extraction logic
FIELD_MAP = {
    "input_tokens": ("usage", "uncached_input_tokens"),
    "output_tokens": ("usage", "output_tokens"),
    "cache_read_tokens": ("usage", "cache_read_input_tokens"),
    "cache_creation_tokens": ("usage", "cache_creation"),  # special: sum of sub-fields
    "cost": ("cost", None),
    "requests": ("usage", None),
}


def _get_entry_date(entry: dict) -> str:
    return entry.get("start_time") or entry.get("starting_at", "")


def _results_for_date(data: list, date: str) -> list:
    """Return the results list for the given date (YYYY-MM-DD)."""
    for entry in data:
        if _get_entry_date(entry).startswith(date):
            return entry.get("results", [])
    return []


def _sum_tokens(results: list, field: str) -> int:
    total = 0
    for result in results:
        if field == "cache_creation":
            cache = result.get("cache_creation", {})
            total += cache.get("ephemeral_5m_input_tokens", 0)
            total += cache.get("ephemeral_1h_input_tokens", 0)
        else:
            total += result.get(field, 0)
    return total


def _sum_cost(results: list) -> float:
    total = 0.0
    for result in results:
        amount_str = result.get("amount", "0")
        total += float(amount_str) if amount_str else 0.0
    return round(total, 4)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Claude Statistics sensors."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]
    async_add_entities(
        ClaudeAPIUsageSensor(coordinator, sensor_type, name, icon)
        for sensor_type, name, icon in SENSOR_CONFIGS
    )


class ClaudeAPIUsageSensor(CoordinatorEntity, SensorEntity):
    """A sensor representing today's Claude API usage, reset at midnight."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        sensor_type: str,
        name: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._sensor_type = sensor_type
        self._attr_name = f"{DEFAULT_NAME} {name}"
        self._attr_unique_id = f"claude_stats_{sensor_type}"
        self._attr_icon = icon
        self._attr_state_class = SensorStateClass.TOTAL

        if sensor_type == "cost":
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "USD"
            self._attr_suggested_display_precision = 4

    @property
    def last_reset(self):
        """Midnight of today. When this changes, HA starts a new statistics period."""
        return dt_util.start_of_local_day()

    def _value_for_date(self, date: str) -> int | float | None:
        """Calculate this sensor's value for a given date (YYYY-MM-DD)."""
        if self.coordinator.data is None:
            return None

        data = self.coordinator.data
        source, field = FIELD_MAP[self._sensor_type]

        if source == "usage":
            results = _results_for_date(data.get("usage", {}).get("data", []), date)
            if self._sensor_type == "requests":
                return len(results)
            return _sum_tokens(results, field)

        if source == "cost":
            results = _results_for_date(data.get("cost", {}).get("data", []), date)
            return _sum_cost(results)

        return None

    @property
    def native_value(self) -> int | float | None:
        today = dt_util.now().strftime("%Y-%m-%d")
        return self._value_for_date(today)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.coordinator.data is None:
            return {}

        now = dt_util.now()
        today = now.strftime("%Y-%m-%d")
        yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")

        attrs = {}

        yesterday_val = self._value_for_date(yesterday)
        today_val = self._value_for_date(today)

        if yesterday_val is not None:
            attrs["yesterday"] = yesterday_val

        if yesterday_val and today_val is not None and yesterday_val > 0:
            attrs["day_over_day_change"] = round(
                ((today_val - yesterday_val) / yesterday_val) * 100, 2
            )
            attrs["day_over_day_change_absolute"] = today_val - yesterday_val

        # Per-model breakdown for today (usage sensors only)
        if self._sensor_type != "cost":
            usage_results = _results_for_date(
                self.coordinator.data.get("usage", {}).get("data", []), today
            )
            if usage_results:
                model_stats: dict = defaultdict(
                    lambda: {
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "cache_read_tokens": 0,
                        "cache_creation_tokens": 0,
                        "requests": 0,
                    }
                )
                for result in usage_results:
                    model = result.get("model", "unknown")
                    model_stats[model]["input_tokens"] += result.get("uncached_input_tokens", 0)
                    model_stats[model]["output_tokens"] += result.get("output_tokens", 0)
                    model_stats[model]["cache_read_tokens"] += result.get(
                        "cache_read_input_tokens", 0
                    )
                    cache = result.get("cache_creation", {})
                    model_stats[model]["cache_creation_tokens"] += cache.get(
                        "ephemeral_5m_input_tokens", 0
                    ) + cache.get("ephemeral_1h_input_tokens", 0)
                    model_stats[model]["requests"] += 1
                attrs["models"] = dict(model_stats)

        return attrs
