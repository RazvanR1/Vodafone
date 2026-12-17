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

UNLIMITED = "unlimited"

PAYMENT_STATUS = {
    "PAID": "paid",
    "PARTIALLY_PAID": "partially_paid",
    "UNPAID": "unpaid",
    "OVERDUE": "overdue",
}
SERVICE_STATUS = {"A": "active", "S": "suspended", "C": "closed"}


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
    _attr_translation_key = "plan"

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
            "number": svc.get("id"),
            "service_type": inv.get("service_type") or svc.get("resource_type"),
            "contract_type": inv.get("type"),
            "active_since": inv.get("start_date"),
            "list_price": main.get("price"),
            "discounted_price": main.get("sale_price"),
            "currency": main.get("currency"),
            "discounts": main.get("discounts"),
            "benefits": main.get("benefits"),
            "extra_options": [
                {"name": p.get("name"), "category": p.get("category"), "price": p.get("sale_price")}
                for p in svc.get("plans", [])
                if p.get("type") != "Price Plan"
            ],
        }


class MonthlyCostSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:cash-sync"
    _attr_translation_key = "monthly_cost"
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
    _attr_translation_key = "service_status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [*SERVICE_STATUS.values(), "other"]

    def __init__(self, coordinator: VodafoneCoordinator, service_id: str) -> None:
        super().__init__(coordinator, service_id, "status")

    @property
    def native_value(self) -> str | None:
        status = ((self.service or {}).get("inventory") or {}).get("status")
        if status is None:
            return None
        return SERVICE_STATUS.get(status, "other")


class OutOfBucketSensor(ServiceEntity, SensorEntity):
    _attr_icon = "mdi:cash-plus"
    _attr_translation_key = "out_of_bucket"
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
    _attr_translation_key = "benefits_reset"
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
        self._attr_translation_key = "bucket"
        self._attr_translation_placeholders = {"name": name or key}
        bucket = self._bucket() or {}
        unit = (bucket.get("unit") or "").lower()
        if bucket.get("unlimited"):
            self._attr_icon = "mdi:infinity"
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = [UNLIMITED]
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
            "used": used,
            "total": total,
            "remaining": bucket.get("remaining"),
            "unit": bucket.get("unit"),
            "percent_used": round(used / total * 100, 1) if total and used is not None else None,
            "unlimited": bucket.get("unlimited"),
            "kind": bucket.get("kind"),
            "valid_until": bucket.get("valid_until"),
            "updated_at": bucket.get("updated_at"),
        }


# --------------------------------------------------------------------------- billing


class _BillSensor(BanEntity, SensorEntity):
    def _attrs_common(self) -> dict[str, Any]:
        bill = self.bill or {}
        return {"bill_number": bill.get("bill_no"), "billing_account": self.ban}


class BillAmountSensor(_BillSensor):
    _attr_icon = "mdi:receipt-text"
    _attr_translation_key = "bill_amount"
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
            "bill_date": bill.get("bill_date"),
            "due_date": bill.get("due_date"),
            "period_start": bill.get("period_start"),
            "period_end": bill.get("period_end"),
            "amount_excl_vat": bill.get("amount_excl_vat"),
            "items": bill.get("items"),
            "history": [
                {
                    "bill_number": b.get("bill_no"),
                    "date": (b.get("bill_date") or "")[:10],
                    "amount": b.get("amount_due"),
                    "status": b.get("payment_status"),
                }
                for b in self.history[:12]
            ],
        }


class BillDueDateSensor(_BillSensor):
    _attr_icon = "mdi:calendar-alert"
    _attr_translation_key = "bill_due_date"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "due_date")

    @property
    def native_value(self) -> datetime | None:
        return _ts((self.bill or {}).get("due_date"))


class NextBillDateSensor(_BillSensor):
    _attr_icon = "mdi:calendar-arrow-right"
    _attr_translation_key = "next_bill_date"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "next_bill_date")

    @property
    def native_value(self) -> datetime | None:
        return _ts((self.bill or {}).get("next_bill_date"))


class BillLeftToPaySensor(_BillSensor):
    _attr_icon = "mdi:cash-clock"
    _attr_translation_key = "left_to_pay"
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
    _attr_translation_key = "account_balance"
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
    _attr_translation_key = "payment_status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [*PAYMENT_STATUS.values(), "other"]

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "payment_status")

    @property
    def native_value(self) -> str | None:
        bill = self.bill or {}
        status = bill.get("payment_status")
        # Vodafone reports PARTIALLY_PAID even when nothing is left to pay.
        if bill.get("left_to_pay") == 0 and status in ("PARTIALLY_PAID", "UNPAID"):
            return PAYMENT_STATUS["PAID"]
        if status is None:
            return None
        return PAYMENT_STATUS.get(status, "other")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**self._attrs_common(), "raw_status": (self.bill or {}).get("payment_status")}
