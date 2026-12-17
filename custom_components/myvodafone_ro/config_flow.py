"""Config flow for MyVodafone România."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import VodafoneAuthError, VodafoneClient, VodafoneError
from .const import CONF_ACCESS_TOKEN, CONF_REFRESH_TOKEN, CONF_TOKENS, DOMAIN

_LOGGER = logging.getLogger(__name__)

SCHEMA = vol.Schema(
    {vol.Required(CONF_TOKENS): selector.TextSelector(selector.TextSelectorConfig(multiline=True))}
)


def parse_tokens(raw: str) -> tuple[str, str]:
    """Accept the JSON copied from the browser ({accessToken, refreshToken})."""
    raw = raw.strip()
    data = json.loads(raw)
    if isinstance(data, dict) and "baseSSO" in data:
        data = data["baseSSO"]
    access = data.get("accessToken")
    refresh = data.get("refreshToken")
    if not access or not refresh:
        raise ValueError("missing tokens")
    return access, refresh


class MyVodafoneConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    async def _validate(self, raw: str) -> tuple[dict[str, str], dict[str, Any]]:
        access, refresh = parse_tokens(raw)
        client = VodafoneClient(async_get_clientsession(self.hass), access, refresh)
        # Refresh immediately so this integration owns a fresh token pair.
        await client.async_refresh()
        userinfo = await client.get_userinfo()
        return (
            {CONF_ACCESS_TOKEN: client.access_token, CONF_REFRESH_TOKEN: client.refresh_token},
            userinfo,
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                tokens, userinfo = await self._validate(user_input[CONF_TOKENS])
            except (ValueError, json.JSONDecodeError, AttributeError):
                errors["base"] = "invalid_format"
            except VodafoneAuthError:
                errors["base"] = "invalid_auth"
            except VodafoneError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(userinfo.get("sub") or userinfo.get("vfSsoIdentityName"))
                self._abort_if_unique_id_configured()
                title = userinfo.get("vfSsoIdentityName") or userinfo.get("vfAccountName") or "MyVodafone"
                return self.async_create_entry(title=f"MyVodafone {title}", data=tokens)
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                tokens, userinfo = await self._validate(user_input[CONF_TOKENS])
            except (ValueError, json.JSONDecodeError, AttributeError):
                errors["base"] = "invalid_format"
            except VodafoneAuthError:
                errors["base"] = "invalid_auth"
            except VodafoneError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(userinfo.get("sub") or userinfo.get("vfSsoIdentityName"))
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(self._get_reauth_entry(), data=tokens)
        return self.async_show_form(step_id="reauth_confirm", data_schema=SCHEMA, errors=errors)
