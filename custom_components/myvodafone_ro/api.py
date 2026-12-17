"""Client for the (unofficial) MyVodafone România API used by vodafone.ro/ecare."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .const import (
    URL_BAN_PRODUCTS,
    URL_CONTACT_ROLES,
    URL_CUSTOMER_BILL,
    URL_PRODUCT_INVENTORY,
    URL_REFRESH,
    URL_SERVICE_QUOTA,
    URL_USERINFO,
)

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=30)


class VodafoneError(Exception):
    """Generic API error."""


class VodafoneAuthError(VodafoneError):
    """Tokens are invalid or expired and cannot be refreshed."""


class VodafoneForbidden(VodafoneError):
    """The endpoint refused this identity (HTTP 403)."""


TokenCallback = Callable[[str, str], Awaitable[None] | None]


class VodafoneClient:
    """Small async client that keeps the SSO token pair fresh."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        access_token: str,
        refresh_token: str,
        on_tokens: TokenCallback | None = None,
    ) -> None:
        self._session = session
        self.access_token = access_token
        self.refresh_token = refresh_token
        self._on_tokens = on_tokens
        self._lock = asyncio.Lock()

    @staticmethod
    def _headers(token: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": "https://www.vodafone.ro",
            "Referer": "https://www.vodafone.ro/",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def async_refresh(self) -> None:
        """Exchange the current token pair for a new one (tokens rotate)."""
        async with self._lock:
            try:
                async with self._session.post(
                    URL_REFRESH,
                    json={
                        "accessToken": self.access_token,
                        "refreshToken": self.refresh_token,
                    },
                    headers=self._headers(),
                    timeout=TIMEOUT,
                ) as resp:
                    if resp.status in (400, 401, 403):
                        raise VodafoneAuthError(
                            f"Token refresh refused (HTTP {resp.status})"
                        )
                    if resp.status != 200:
                        raise VodafoneError(f"Token refresh failed (HTTP {resp.status})")
                    data = await resp.json(content_type=None)
            except aiohttp.ClientError as err:
                raise VodafoneError(f"Token refresh connection error: {err}") from err

            access = (data or {}).get("accessToken")
            refresh = (data or {}).get("refreshToken")
            if not access or not refresh:
                raise VodafoneAuthError("Token refresh returned no tokens")
            self.access_token = access
            self.refresh_token = refresh
            if self._on_tokens:
                result = self._on_tokens(access, refresh)
                if asyncio.iscoroutine(result):
                    await result

    async def _get(self, url: str, params: dict[str, str] | None = None, retry: bool = True) -> Any:
        try:
            async with self._session.get(
                url,
                params=params,
                headers=self._headers(self.access_token),
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 401 and retry:
                    await self.async_refresh()
                    return await self._get(url, params, retry=False)
                if resp.status == 401:
                    raise VodafoneAuthError(f"Unauthorized for {url}")
                if resp.status == 403:
                    raise VodafoneForbidden(f"Forbidden for {url}")
                if resp.status >= 400:
                    raise VodafoneError(f"HTTP {resp.status} for {url}")
                return await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise VodafoneError(f"Connection error for {url}: {err}") from err

    async def get_userinfo(self) -> dict[str, Any]:
        return await self._get(URL_USERINFO)

    async def get_contact_roles(self) -> list[dict[str, Any]]:
        return await self._get(URL_CONTACT_ROLES) or []

    async def get_ban_products(self) -> list[dict[str, Any]]:
        return await self._get(URL_BAN_PRODUCTS) or []

    async def get_product_inventory(self) -> list[dict[str, Any]]:
        return await self._get(URL_PRODUCT_INVENTORY) or []

    async def get_service_quota(self, service_id: str | None = None) -> list[dict[str, Any]]:
        params = {"type": "Price Plan, Additional", "fields": "tariffGroups,benefitDescription"}
        if service_id:
            params["realizingService.id"] = service_id
        return await self._get(URL_SERVICE_QUOTA, params) or []

    async def get_customer_bills(self, ban_id: str) -> list[dict[str, Any]]:
        return await self._get(URL_CUSTOMER_BILL, {"banId": ban_id}) or []
