"""Sensor platform for SCE Time-of-Use (TOU) Rates & Solar Billing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, VERSION
from .coordinator import SceTouCoordinator, SceTouSnapshot


@dataclass(frozen=True, kw_only=True)
class SceTouSensorEntityDescription(SensorEntityDescription):
    """Describe an SCE TOU sensor."""

    value_fn: Callable[[SceTouSnapshot], Any]
    attrs_fn: Callable[[SceTouSnapshot], dict[str, Any]] | None = None
    requires_energy_sensors: bool = False


def _current_rate_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    tariff = snap.tariff
    return {
        "rate_plan": tariff.get("rate_plan"),
        "rate_plan_id": cur.rate_plan,
        "region": cur.region,
        "nem_tier": cur.nem_tier,
        "season": cur.season,
        "period": cur.period,
        "window": cur.window_label,
        "is_holiday": cur.is_holiday,
        "after_baseline_credit_rate": cur.after_baseline_credit_rate,
        "export_credit_rate": cur.export_credit_rate,
        "baseline_credit_rate": cur.baseline_credit_rate,
        "non_bypassable_charges": cur.non_bypassable_charges_rate,
        "fixed_recovery_and_tax": cur.fixed_recovery_and_tax_rate,
        "daily_base_charge": cur.daily_base_charge,
        "tariff_sync_status": tariff.get("status", "live"),
        "last_fetched": tariff.get("last_fetched"),
    }


def _period_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    return {
        "rate_plan": cur.rate_plan,
        "season": cur.season,
        "window": cur.window_label,
        "is_peak": cur.is_peak,
        "is_peak_window": cur.is_peak_window,
        "is_weekend": cur.is_weekend,
        "is_holiday": cur.is_holiday,
        "rate_usd_per_kwh": cur.gross_rate,
        "export_rate_usd_per_kwh": cur.export_credit_rate,
    }


def _export_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    return {
        "nem_tier": cur.nem_tier,
        "non_bypassable_charges_deducted": cur.non_bypassable_charges_rate,
        "period": cur.period,
        "season": cur.season,
    }


def _baseline_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    return {
        "daily_baseline_allowance_kwh": cur.daily_baseline_allowance_kwh,
        "season": cur.season,
        "region": cur.region,
        "rate_plan": cur.rate_plan,
    }


def _base_charge_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    effective = round(
        cur.daily_base_charge + (cur.summer_sep_credit_day if cur.season == "Summer" else 0.0),
        5,
    )
    return {
        "summer_sep_credit_day_usd": cur.summer_sep_credit_day,
        "effective_daily_charge_usd": effective,
        "season": cur.season,
    }


def _next_change_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    now_utc = dt_util.utcnow()
    next_utc = snap.next_change_at.astimezone(now_utc.tzinfo)
    minutes_until = max(0, int((next_utc - now_utc).total_seconds() // 60))
    return {
        "next_period": snap.next_eval.period,
        "next_window": snap.next_eval.window_label,
        "next_rate_usd_per_kwh": snap.next_eval.gross_rate,
        "next_export_rate_usd_per_kwh": snap.next_eval.export_credit_rate,
        "minutes_until_change": minutes_until,
    }


def _season_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    cur = snap.current
    return {
        "summer_months": "June - September",
        "winter_months": "October - May",
        "daily_baseline_allowance_kwh": cur.daily_baseline_allowance_kwh,
        "region": cur.region,
    }


def _cycle_cost_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    bc = snap.billing_cycle
    if bc is None:
        return {}
    return {
        "cycle_start": bc.cycle_start.isoformat(),
        "cycle_end": bc.cycle_end.isoformat(),
        "days_elapsed": bc.days_elapsed,
        "days_total": bc.days_total,
        "import_kwh": bc.import_kwh,
        "export_kwh": bc.export_kwh,
        "net_kwh": bc.net_kwh,
        "energy_cost_usd": bc.energy_cost_usd,
        "base_charges_usd": bc.base_charges_usd,
        "baseline_credit_usd": bc.baseline_credit_usd,
        "nbc_charges_usd": bc.nbc_charges_usd,
    }


def _projected_bill_attrs(snap: SceTouSnapshot) -> dict[str, Any]:
    bc = snap.billing_cycle
    if bc is None:
        return {}
    return {
        "cycle_start": bc.cycle_start.isoformat(),
        "cycle_end": bc.cycle_end.isoformat(),
        "days_elapsed": bc.days_elapsed,
        "days_total": bc.days_total,
        "projected_net_kwh": bc.projected_net_kwh,
        "current_net_cost_usd": bc.net_cost_usd,
    }


SENSOR_DESCRIPTIONS: tuple[SceTouSensorEntityDescription, ...] = (
    SceTouSensorEntityDescription(
        key="current_rate",
        translation_key="current_rate",
        name="Current Rate",
        native_unit_of_measurement="USD/kWh",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        icon="mdi:currency-usd",
        value_fn=lambda s: s.current.gross_rate,
        attrs_fn=_current_rate_attrs,
    ),
    SceTouSensorEntityDescription(
        key="current_tou_period",
        translation_key="current_tou_period",
        name="Current TOU Period",
        icon="mdi:clock-time-five-outline",
        value_fn=lambda s: s.current.period,
        attrs_fn=_period_attrs,
    ),
    SceTouSensorEntityDescription(
        key="export_credit_rate",
        translation_key="export_credit_rate",
        name="Export Credit Rate",
        native_unit_of_measurement="USD/kWh",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        icon="mdi:solar-power",
        value_fn=lambda s: s.current.export_credit_rate,
        attrs_fn=_export_attrs,
    ),
    SceTouSensorEntityDescription(
        key="baseline_credit_rate",
        translation_key="baseline_credit_rate",
        name="Baseline Credit Rate",
        native_unit_of_measurement="USD/kWh",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        icon="mdi:tag-minus-outline",
        value_fn=lambda s: s.current.baseline_credit_rate,
        attrs_fn=_baseline_attrs,
    ),
    SceTouSensorEntityDescription(
        key="daily_base_charge",
        translation_key="daily_base_charge",
        name="Daily Base Charge",
        native_unit_of_measurement="USD/d",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        icon="mdi:calendar-today",
        value_fn=lambda s: s.current.daily_base_charge,
        attrs_fn=_base_charge_attrs,
    ),
    SceTouSensorEntityDescription(
        key="next_rate_change",
        translation_key="next_rate_change",
        name="Next Rate Change",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:clock-fast",
        value_fn=lambda s: s.next_change_at,
        attrs_fn=_next_change_attrs,
    ),
    SceTouSensorEntityDescription(
        key="season",
        translation_key="season",
        name="Season",
        icon="mdi:weather-sunny",
        value_fn=lambda s: s.current.season,
        attrs_fn=_season_attrs,
    ),
    SceTouSensorEntityDescription(
        key="billing_cycle_net_cost",
        translation_key="billing_cycle_net_cost",
        name="Billing Cycle Net Cost",
        native_unit_of_measurement="USD",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        icon="mdi:cash-multiple",
        value_fn=lambda s: s.billing_cycle.net_cost_usd if s.billing_cycle else None,
        attrs_fn=_cycle_cost_attrs,
        requires_energy_sensors=True,
    ),
    SceTouSensorEntityDescription(
        key="projected_bill",
        translation_key="projected_bill",
        name="Projected Bill",
        native_unit_of_measurement="USD",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        icon="mdi:finance",
        value_fn=lambda s: s.billing_cycle.projected_bill_usd if s.billing_cycle else None,
        attrs_fn=_projected_bill_attrs,
        requires_energy_sensors=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up SCE TOU sensor entities."""
    coordinator: SceTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        SceTouSensorEntity(coordinator, entry, desc)
        for desc in SENSOR_DESCRIPTIONS
        if not desc.requires_energy_sensors or coordinator.has_energy_sensors
    ]
    async_add_entities(entities)


class SceTouSensorEntity(CoordinatorEntity[SceTouCoordinator], SensorEntity):
    """Representation of an SCE TOU sensor."""

    entity_description: SceTouSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SceTouCoordinator,
        entry: ConfigEntry,
        description: SceTouSensorEntityDescription,
    ) -> None:
        """Initialize the SCE TOU sensor."""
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
    def native_value(self) -> float | str | datetime | None:
        """Return the current sensor value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return additional state attributes."""
        if self.coordinator.data is None or self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
