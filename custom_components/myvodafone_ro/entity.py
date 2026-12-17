"""Base entity helpers."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import VodafoneCoordinator


def currency(unit: str | None) -> str | None:
    """Map Vodafone currency labels to ISO codes."""
    if not unit:
        return None
    return {"lei": "RON", "ron": "RON", "eur": "EUR", "euro": "EUR"}.get(unit.lower(), unit.upper())


class ServiceEntity(CoordinatorEntity[VodafoneCoordinator]):
    """Entity attached to a phone number / service."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str, key: str) -> None:
        super().__init__(coordinator)
        self.service_id = service_id
        base = coordinator.config_entry.unique_id or coordinator.config_entry.entry_id
        self._attr_unique_id = f"{base}_{service_id}_{key}"
        svc = self.service or {}
        inv = svc.get("inventory") or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"service_{service_id}")},
            name=f"Vodafone {service_id}",
            manufacturer=MANUFACTURER,
            model=inv.get("service_type") or svc.get("resource_type") or "Serviciu",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.vodafone.ro/ecare/dashboard",
        )

    @property
    def service(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get("services", {}).get(self.service_id)

    @property
    def available(self) -> bool:
        return super().available and self.service is not None


class BanEntity(CoordinatorEntity[VodafoneCoordinator]):
    """Entity attached to a billing account (BAN)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VodafoneCoordinator, ban: str, key: str) -> None:
        super().__init__(coordinator)
        self.ban = ban
        base = coordinator.config_entry.unique_id or coordinator.config_entry.entry_id
        self._attr_unique_id = f"{base}_ban_{ban}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"ban_{ban}")},
            name=f"Vodafone cont facturare {ban}",
            manufacturer=MANUFACTURER,
            model="Cont de facturare",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.vodafone.ro/ecare/facturi-cont-inchis",
        )

    @property
    def bill(self) -> dict[str, Any] | None:
        return ((self.coordinator.data or {}).get("bans", {}).get(self.ban) or {}).get("latest")

    @property
    def history(self) -> list[dict[str, Any]]:
        return ((self.coordinator.data or {}).get("bans", {}).get(self.ban) or {}).get("history") or []

    @property
    def available(self) -> bool:
        return super().available and self.bill is not None
