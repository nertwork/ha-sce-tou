"""Binary sensor platform for SCE Time-of-Use (TOU) Rates & Solar Billing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VERSION
from .coordinator import SceTouCoordinator, SceTouSnapshot


@dataclass(frozen=True, kw_only=True)
class SceTouBinarySensorDescription(BinarySensorEntityDescription):
    """Describe an SCE TOU binary sensor."""

    is_on_fn: Callable[[SceTouSnapshot], bool]
    attrs_fn: Callable[[SceTouSnapshot], dict[str, Any]] | None = None


def _drift_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    tariff = snap.tariff
    return {
        "status": tariff.get("status"),
        "last_fetched": tariff.get("last_fetched"),
        "source_url": tariff.get("source_url"),
        "drift_details": tariff.get("drift_details", {}),
        "fetch_error": tariff.get("fetch_error"),
    }


def _peak_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    return {
        "period": cur.period,
        "window": cur.window_label,
        "season": cur.season,
        "is_peak_window": cur.is_peak_window,
        "is_weekend": cur.is_weekend,
        "is_holiday": cur.is_holiday,
        "gross_rate": cur.gross_rate,
    }


BINARY_SENSOR_DESCRIPTIONS: tuple[SceTouBinarySensorDescription, ...] = (
    SceTouBinarySensorDescription(
        key="tariff_drift",
        translation_key="tariff_drift",
        name="Tariff Drift",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:alert-decagram-outline",
        is_on_fn=lambda s: bool(s.tariff.get("drift_detected", False)),
        attrs_fn=_drift_attrs,
    ),
    SceTouBinarySensorDescription(
        key="is_peak",
        translation_key="is_peak",
        name="Is Peak",
        icon="mdi:flash-alert-outline",
        is_on_fn=lambda s: s.current.is_peak,
        attrs_fn=_peak_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up SCE TOU binary sensors."""
    coordinator: SceTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SceTouBinarySensorEntity(coordinator, entry, desc)
        for desc in BINARY_SENSOR_DESCRIPTIONS
    )


class SceTouBinarySensorEntity(
    CoordinatorEntity[SceTouCoordinator], BinarySensorEntity
):
    """Representation of an SCE TOU binary sensor."""

    entity_description: SceTouBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SceTouCoordinator,
        entry: ConfigEntry,
        description: SceTouBinarySensorDescription,
    ) -> None:
        """Initialize the SCE TOU binary sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"SCE {coordinator.rate_plan} (Region {coordinator.region})",
            manufacturer="Southern California Edison",
            model=coordinator.rate_plan,
            sw_version=VERSION,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True if the binary sensor is active."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.is_on_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return additional state attributes."""
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
