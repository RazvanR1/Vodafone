"""Sensors for MyVodafone România."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from . import VodafoneConfigEntry
from .coordinator import VodafoneCoordinator
from .entity import BanEntity, ServiceEntity, currency

UNLIMITED = "Nelimitat"

PAYMENT_STATUS = {
    "PAID": "Plătită",
    "PARTIALLY_PAID": "Plătită parțial",
    "UNPAID": "Neplătită",
    "OVERDUE": "Restantă",
}


def _ts(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = dt_util.parse_datetime(value)
    if parsed and parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.UTC)
    return parsed


async def async_setup_entry(
    hass: HomeAssistant, entry: VodafoneConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    data = coordinator.data or {}
    entities: list[SensorEntity] = []

    for service_id, svc in data.get("services", {}).items():
        entities.append(PlanSensor(coordinator, service_id))
        entities.append(MonthlyCostSensor(coordinator, service_id))
        if svc.get("inventory"):
            entities.append(ServiceStatusSensor(coordinator, service_id))
        if svc.get("out_of_bucket") is not None:
            entities.append(OutOfBucketSensor(coordinator, service_id))
        if svc.get("buckets"):
            entities.append(BenefitsResetSensor(coordinator, service_id))
        seen: set[str] = set()
        for bucket in svc.get("buckets", []):
            key = slugify(bucket.get("name") or "bucket")
            if key in seen:
                continue
            seen.add(key)
            entities.append(BucketSensor(coordinator, service_id, bucket.get("name"), key))

    for ban in data.get("bans", {}):
        entities.extend(
            [
                BillAmountSensor(coordinator, ban),
                BillDueDateSensor(coordinator, ban),
                BillLeftToPaySensor(coordinator, ban),
                BillStatusSensor(coordinator, ban),
                NextBillDateSensor(coordinator, ban),
                AccountBalanceSensor(coordinator, ban),
            ]
        )

    async_add_entities(entities)


# --------------------------------------------------------------------------- services


class PlanSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:sim"
    _attr_name = "Abonament"

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str) -> None:
        super().__init__(coordinator, service_id, "plan")

    def _main(self) -> dict[str, Any] | None:
        plans = (self.service or {}).get("plans") or []
        return next((p for p in plans if p.get("type") == "Price Plan"), plans[0] if plans else None)

    @property
    def native_value(self) -> str | None:
        main = self._main()
        if main:
            return main.get("name")
        inv = (self.service or {}).get("inventory") or {}
        products = inv.get("products") or []
        return products[0].get("name") if products else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        svc = self.service or {}
        main = self._main() or {}
        inv = svc.get("inventory") or {}
        return {
            "numar": svc.get("id"),
            "tip_serviciu": inv.get("service_type") or svc.get("resource_type"),
            "tip_contract": inv.get("type"),
            "activ_din": inv.get("start_date"),
            "pret_lista": main.get("price"),
            "pret_cu_reducere": main.get("sale_price"),
            "moneda": main.get("currency"),
            "reduceri": main.get("discounts"),
            "beneficii": main.get("benefits"),
            "extraoptiuni": [
                {"nume": p.get("name"), "categorie": p.get("category"), "pret": p.get("sale_price")}
                for p in svc.get("plans", [])
                if p.get("type") != "Price Plan"
            ],
        }


class MonthlyCostSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:cash-sync"
    _attr_name = "Cost lunar abonament"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str) -> None:
        super().__init__(coordinator, service_id, "monthly_cost")

    @property
    def native_value(self) -> float | None:
        plans = (self.service or {}).get("plans") or []
        main = next((p for p in plans if p.get("type") == "Price Plan"), None)
        if main:
            return main.get("sale_price")
        inv = (self.service or {}).get("inventory") or {}
        for prod in inv.get("products", []):
            price = (prod.get("prices") or {}).get("Sale Price") or (prod.get("prices") or {}).get("Base Price")
            if price:
                return price.get("value")
        return None

    @property
    def native_unit_of_measurement(self) -> str | None:
        plans = (self.service or {}).get("plans") or []
        main = next((p for p in plans if p.get("type") == "Price Plan"), None)
        if main:
            return currency(main.get("currency")) or "EUR"
        return "EUR"


class ServiceStatusSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:check-network"
    _attr_name = "Stare serviciu"

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str) -> None:
        super().__init__(coordinator, service_id, "status")

    @property
    def native_value(self) -> str | None:
        status = ((self.service or {}).get("inventory") or {}).get("status")
        return {"A": "Activ", "S": "Suspendat", "C": "Închis"}.get(status, status)


class OutOfBucketSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:cash-plus"
    _attr_name = "Cost extra (în afara abonamentului)"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str) -> None:
        super().__init__(coordinator, service_id, "out_of_bucket")

    @property
    def native_value(self) -> float | None:
        return ((self.service or {}).get("out_of_bucket") or {}).get("value")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return currency(((self.service or {}).get("out_of_bucket") or {}).get("unit")) or "EUR"


class BenefitsResetSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:calendar-refresh"
    _attr_name = "Resetare beneficii"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str) -> None:
        super().__init__(coordinator, service_id, "benefits_reset")

    @property
    def native_value(self) -> datetime | None:
        dates = [_ts(b.get("valid_until")) for b in (self.service or {}).get("buckets", [])]
        dates = [d for d in dates if d]
        return min(dates) if dates else None


class BucketSensor(ServiceEntity, SensorEntity):
    """Remaining amount of one benefit (data, minutes, SMS, roaming...)."""

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str, name: str | None, key: str) -> None:
        super().__init__(coordinator, service_id, f"bucket_{key}")
        self._bucket_name = name
        self._attr_name = name or key
        bucket = self._bucket() or {}
        unit = (bucket.get("unit") or "").lower()
        if bucket.get("unlimited"):
            self._attr_icon = "mdi:infinity"
        elif unit in ("mb", "gb", "kb"):
            self._attr_icon = "mdi:web"
            self._attr_device_class = SensorDeviceClass.DATA_SIZE
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = {
                "mb": UnitOfInformation.MEGABYTES,
                "gb": UnitOfInformation.GIGABYTES,
                "kb": UnitOfInformation.KILOBYTES,
            }[unit]
            self._attr_suggested_display_precision = 0
        else:
            self._attr_icon = "mdi:phone-clock" if unit == "min" else "mdi:message-text"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = bucket.get("unit")

    def _bucket(self) -> dict[str, Any] | None:
        for bucket in (self.service or {}).get("buckets", []):
            if bucket.get("name") == self._bucket_name:
                return bucket
        return None

    @property
    def native_value(self) -> Any:
        bucket = self._bucket()
        if not bucket:
            return None
        if bucket.get("unlimited"):
            return UNLIMITED if getattr(self, "_attr_native_unit_of_measurement", None) is None else None
        return bucket.get("remaining")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        bucket = self._bucket() or {}
        total = bucket.get("total")
        used = bucket.get("used")
        return {
            "folosit": used,
            "total": total,
            "ramas": bucket.get("remaining"),
            "unitate": bucket.get("unit"),
            "procent_folosit": round(used / total * 100, 1) if total and used is not None else None,
            "nelimitat": bucket.get("unlimited"),
            "tip": bucket.get("kind"),
            "valabil_pana_la": bucket.get("valid_until"),
            "actualizat_la": bucket.get("updated_at"),
        }


# --------------------------------------------------------------------------- billing


class _BillSensor(BanEntity, SensorEntity):
    def _attrs_common(self) -> dict[str, Any]:
        bill = self.bill or {}
        return {"factura": bill.get("bill_no"), "cont_facturare": self.ban}


class BillAmountSensor(_BillSensor):
    _attr_icon = "mdi:receipt-text"
    _attr_name = "Ultima factură"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "bill_amount")

    @property
    def native_value(self) -> float | None:
        return (self.bill or {}).get("amount_due")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return currency((self.bill or {}).get("currency")) or "RON"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        bill = self.bill or {}
        return {
            **self._attrs_common(),
            "data_emitere": bill.get("bill_date"),
            "scadenta": bill.get("due_date"),
            "perioada_start": bill.get("period_start"),
            "perioada_sfarsit": bill.get("period_end"),
            "fara_tva": bill.get("amount_excl_vat"),
            "detalii": bill.get("items"),
            "istoric": [
                {
                    "factura": b.get("bill_no"),
                    "data": (b.get("bill_date") or "")[:10],
                    "suma": b.get("amount_due"),
                    "status": PAYMENT_STATUS.get(b.get("payment_status"), b.get("payment_status")),
                }
                for b in self.history[:12]
            ],
        }


class BillDueDateSensor(_BillSensor):
    _attr_icon = "mdi:calendar-alert"
    _attr_name = "Scadență factură"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "due_date")

    @property
    def native_value(self) -> datetime | None:
        return _ts((self.bill or {}).get("due_date"))


class NextBillDateSensor(_BillSensor):
    _attr_icon = "mdi:calendar-arrow-right"
    _attr_name = "Următoarea factură"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "next_bill_date")

    @property
    def native_value(self) -> datetime | None:
        return _ts((self.bill or {}).get("next_bill_date"))


class BillLeftToPaySensor(_BillSensor):
    _attr_icon = "mdi:cash-clock"
    _attr_name = "Rest de plată"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "left_to_pay")

    @property
    def native_value(self) -> float | None:
        return (self.bill or {}).get("left_to_pay")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return currency((self.bill or {}).get("currency")) or "RON"


class AccountBalanceSensor(_BillSensor):
    _attr_icon = "mdi:scale-balance"
    _attr_name = "Sold cont"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "balance")

    @property
    def native_value(self) -> float | None:
        return (self.bill or {}).get("account_balance")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return currency((self.bill or {}).get("currency")) or "RON"


class BillStatusSensor(_BillSensor):
    _attr_icon = "mdi:receipt-text-check"
    _attr_name = "Status plată factură"

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "payment_status")

    @property
    def native_value(self) -> str | None:
        bill = self.bill or {}
        status = bill.get("payment_status")
        # Vodafone reports PARTIALLY_PAID even when nothing is left to pay.
        if bill.get("left_to_pay") == 0 and status in ("PARTIALLY_PAID", "UNPAID"):
            return PAYMENT_STATUS["PAID"]
        return PAYMENT_STATUS.get(status, status)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**self._attrs_common(), "cod_status": (self.bill or {}).get("payment_status")}
