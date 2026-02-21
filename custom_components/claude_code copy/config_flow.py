"""Config flow for Claude Code Statistics integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required("api_key"): str,
        vol.Required("organization_id"): str,
    }
)


async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any] | str:
    """Validate input. Returns title dict or error code string."""
    if not data["api_key"].startswith("sk-ant-"):
        return "invalid_api_key"
    if not data["organization_id"]:
        return "invalid_org_id"
    return {"title": "Claude Code Statistics"}


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Claude Code Statistics."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                # Prevent duplicate entries for same organization
                await self.async_set_unique_id(user_input["organization_id"])
                self._abort_if_unique_id_configured()

                result = await validate_input(self.hass, user_input)
                if isinstance(result, str):
                    errors["base"] = result
                else:
                    return self.async_create_entry(title=result["title"], data=user_input)
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )
