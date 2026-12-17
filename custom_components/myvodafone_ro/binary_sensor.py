"""Binary sensors for MyVodafone România."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VodafoneConfigEntry
from .coordinator import VodafoneCoordinator
from .entity import BanEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: VodafoneConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        UnpaidBillSensor(coordinator, ban) for ban in (coordinator.data or {}).get("bans", {})
    )


class UnpaidBillSensor(BanEntity, BinarySensorEntity):
    """On when there is something left to pay on the account."""

    _attr_translation_key = "bill_unpaid"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:cash-alert"

    def __init__(self, coordinator: VodafoneCoordinator, ban: str) -> None:
        super().__init__(coordinator, ban, "unpaid")

    @property
    def is_on(self) -> bool | None:
        left = (self.bill or {}).get("left_to_pay")
        return None if left is None else left > 0
