"""Data update coordinator for MyVodafone România."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import VodafoneAuthError, VodafoneClient, VodafoneError, VodafoneForbidden
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


def normalize_msisdn(value: str | None) -> str | None:
    """Return a phone number as 07xxxxxxxx when it looks like a RO mobile number."""
    if not value:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    if digits.startswith("40") and len(digits) == 11:
        digits = digits[2:]
    if len(digits) == 9:
        digits = "0" + digits
    return digits


class VodafoneCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetches everything MyVodafone shows for the account."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: VodafoneClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            # Tokens rotate on every refresh; refreshing each cycle keeps the chain alive.
            await self.client.async_refresh()
            return await self._fetch_all()
        except VodafoneAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except VodafoneError as err:
            raise UpdateFailed(str(err)) from err

    async def _safe(self, coro, default):
        try:
            return await coro
        except VodafoneForbidden as err:
            _LOGGER.debug("Ignored forbidden call: %s", err)
        except VodafoneAuthError:
            raise
        except VodafoneError as err:
            _LOGGER.warning("MyVodafone call failed: %s", err)
        return default

    async def _fetch_all(self) -> dict[str, Any]:
        client = self.client
        userinfo = await client.get_userinfo()
        roles = await self._safe(client.get_contact_roles(), [])
        ban_products = await self._safe(client.get_ban_products(), [])
        inventory = await self._safe(client.get_product_inventory(), [])

        own_msisdn = normalize_msisdn(userinfo.get("vfResourceValue") or userinfo.get("vfPhoneNumber"))
        account = {
            "name": userinfo.get("vfAccountName"),
            "login": userinfo.get("vfSsoIdentityName"),
            "customer_type": userinfo.get("vfCustomerType"),
            "customer_class": userinfo.get("vfCustomerClass"),
            "segment": userinfo.get("vfCustomerSegment"),
            "role": userinfo.get("vfCRMRole"),
            "ban": userinfo.get("vfOdsBan"),
            "msisdn": own_msisdn,
            "unique_id": userinfo.get("sub") or userinfo.get("subject"),
        }

        # --- Services (phone numbers / fixed services) -------------------------
        services: dict[str, dict[str, Any]] = {}

        def service_for(key: str, **extra: Any) -> dict[str, Any]:
            svc = services.setdefault(
                key,
                {"id": key, "plans": [], "buckets": [], "inventory": None, "out_of_bucket": None},
            )
            for k, v in extra.items():
                if v is not None:
                    svc[k] = v
            return svc

        for prod in ban_products:
            key = normalize_msisdn(prod.get("resourceValue")) if prod.get("resourceType") == "MSISDN" else prod.get("resourceValue")
            if not key:
                continue
            service_for(
                key,
                resource_type=prod.get("resourceType"),
                subscriber_no=prod.get("subscriberNo"),
                label=prod.get("translation"),
            )
        for role in roles:
            sub = role.get("subscriber") or {}
            key = normalize_msisdn(sub.get("serialNumber")) if sub.get("resourceType") == "MSISDN" else sub.get("serialNumber")
            if not key:
                continue
            service_for(
                key,
                resource_type=sub.get("resourceType"),
                subscriber_no=sub.get("subscriberNumber"),
                status=sub.get("subStatus"),
                prepaid=sub.get("isPrepaid") == "true",
                role=role.get("roleName"),
            )
        if own_msisdn:
            service_for(own_msisdn, resource_type="MSISDN", subscriber_no=userinfo.get("vfSid"))

        for group in inventory:
            msisdn = None
            for party in group.get("relatedParty", []):
                if party.get("role") == "MSISDN":
                    msisdn = normalize_msisdn(party.get("id"))
            chars = {c.get("name"): c.get("valueType") for c in group.get("productCharacteristic", [])}
            key = msisdn or next(
                (p.get("id") for p in group.get("relatedParty", []) if p.get("role") == "Subscriber"),
                None,
            )
            if not key:
                continue
            service_for(
                key,
                inventory={
                    "type": group.get("type"),
                    "status": group.get("status"),
                    "start_date": group.get("startDate"),
                    "service_type": chars.get("subscriberServiceType") or chars.get("Type"),
                    "products": [
                        {
                            "name": p.get("name"),
                            "start_date": p.get("startDate"),
                            "offer_type": next(
                                (c.get("valueType") for c in p.get("productCharacteristic", []) if c.get("name") == "OfferType"),
                                None,
                            ),
                            "prices": {
                                pr.get("name"): (pr.get("price") or {}).get("taxIncludedAmount")
                                for pr in p.get("productPrice", [])
                            },
                        }
                        for p in group.get("product", [])
                    ],
                },
            )

        # Usage / benefits per service.
        for key, svc in services.items():
            quota = None
            if key == own_msisdn:
                quota = await self._safe(client.get_service_quota(), None)
            else:
                for candidate in (svc.get("subscriber_no"), key):
                    if candidate:
                        quota = await self._safe(client.get_service_quota(candidate), None)
                        if quota:
                            break
            if not quota:
                continue
            for item in quota:
                entry = {
                    "name": item.get("name"),
                    "type": item.get("type"),
                    "category": item.get("category"),
                    "status": item.get("status"),
                    "price": item.get("priceAmount"),
                    "sale_price": item.get("priceSaleAmount", item.get("priceAmount")),
                    "currency": item.get("priceSaleCurrency") or item.get("priceCurrency"),
                    "discounts": item.get("priceAlteration") or [],
                    "benefits": list(dict.fromkeys(item.get("benefitDescription") or [])),
                }
                svc["plans"].append(entry)
                for bucket in item.get("usageSummary") or []:
                    if bucket.get("usageType") == "Money":
                        svc["out_of_bucket"] = {
                            "value": _num(bucket.get("outOfBucketValue")),
                            "unit": bucket.get("unit"),
                            "period_end": (bucket.get("consumptionPeriod") or {}).get("endDateTime"),
                        }
                        continue
                    svc["buckets"].append(
                        {
                            "name": bucket.get("name"),
                            "kind": bucket.get("type") or bucket.get("usageType"),
                            "unit": bucket.get("unit"),
                            "used": _num(bucket.get("usedValue")),
                            "total": _num(bucket.get("totalValue")),
                            "remaining": _num(bucket.get("remainingValue")),
                            "unlimited": bool(bucket.get("unlimited")),
                            "valid_until": (bucket.get("validFor") or {}).get("endDateTime"),
                            "updated_at": (bucket.get("consumptionPeriod") or {}).get("endDateTime"),
                        }
                    )

        # --- Billing accounts ----------------------------------------------------
        ban_ids = {b for b in [userinfo.get("vfOdsBan")] if b}
        for role in roles:
            if role.get("entityClass") in ("Ban", "BAN", "Account", "BillingAccount") and role.get("entityId"):
                ban_ids.add(role["entityId"])
        bans: dict[str, Any] = {}
        for ban in sorted(ban_ids):
            bills = await self._safe(client.get_customer_bills(ban), [])
            if bills:
                bans[ban] = _parse_bills(bills)

        return {"account": account, "services": services, "bans": bans}


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_bills(bills: list[dict[str, Any]]) -> dict[str, Any]:
    parsed = []
    for bill in bills:
        items = {}
        for tax in bill.get("taxItem", []):
            amount = tax.get("taxAmount") or {}
            items[tax.get("taxCategory")] = amount.get("value")
        balance = None
        for bal in (bill.get("financialAccount") or {}).get("accountBalance", []):
            balance = (bal.get("amount") or {}).get("value")
        parsed.append(
            {
                "id": bill.get("id"),
                "bill_no": bill.get("billNo"),
                "bill_date": bill.get("billDate"),
                "due_date": bill.get("paymentDueDate"),
                "next_bill_date": bill.get("nextBillDate"),
                "amount_due": (bill.get("amountDue") or {}).get("value"),
                "amount_excl_vat": (bill.get("taxExcludedAmount") or {}).get("value"),
                "currency": (bill.get("amountDue") or {}).get("unit"),
                "left_to_pay": (bill.get("leftToPay") or {}).get("value"),
                "payment_status": bill.get("paymentStatus"),
                "period_start": (bill.get("billingPeriod") or {}).get("startDateTime"),
                "period_end": (bill.get("billingPeriod") or {}).get("endDateTime"),
                "account_balance": balance,
                "items": items,
            }
        )
    parsed.sort(key=lambda b: b.get("bill_date") or "", reverse=True)
    return {"latest": parsed[0] if parsed else None, "history": parsed}
