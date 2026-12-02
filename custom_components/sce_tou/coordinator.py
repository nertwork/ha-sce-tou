"""DataUpdateCoordinator for SCE Time-of-Use Rates & Solar Billing."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BILLING_CYCLE_DAY,
    CONF_EXPORT_SENSOR,
    CONF_IMPORT_SENSOR,
    CONF_NEM_TIER,
    CONF_RATE_PLAN,
    CONF_REGION,
    DEFAULT_BILLING_CYCLE_DAY,
    DEFAULT_NEM_TIER,
    DEFAULT_RATE_PLAN,
    DEFAULT_REGION,
    DOMAIN,
    LOCAL_TICK_INTERVAL_SECONDS,
    WEB_REFRESH_INTERVAL_SECONDS,
)
from .tariff import (
    BillingCycleSummary,
    TouPeriodEvaluation,
    async_fetch_sce_tariff,
    build_tariff_table,
    compute_billing_cycle_window,
    estimate_billing_cycle_cost,
    evaluate_tou_timestamp,
    next_rate_change,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class SceTouSnapshot:
    """Coordinator snapshot consumed by sensor and binary_sensor entities."""

    tariff: dict[str, Any]
    current: TouPeriodEvaluation
    next_change_at: datetime
    next_eval: TouPeriodEvaluation
    billing_cycle: BillingCycleSummary | None = None


class SceTouCoordinator(DataUpdateCoordinator[SceTouSnapshot]):
    """Coordinate 12-hour SCE web tariff checks and minute-level TOU evaluations."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the SCE TOU coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=LOCAL_TICK_INTERVAL_SECONDS),
        )
        self.config_entry = entry
        self._tariff: dict[str, Any] = build_tariff_table(
            rate_plan=self.rate_plan,
            region=self.region,
            nem_tier=self.nem_tier,
        )
        self._last_web_refresh: datetime | None = None
        self._cycle_key: tuple[str, str] | None = None
        self._import_baseline_kwh: float | None = None
        self._export_baseline_kwh: float | None = None
        self._last_import_kwh: float | None = None
        self._last_export_kwh: float | None = None
        self._tracked_energy_cost_usd: float = 0.0

    def _opt(self, key: str, default: Any) -> Any:
        if key in self.config_entry.options:
            return self.config_entry.options[key]
        return self.config_entry.data.get(key, default)

    @property
    def rate_plan(self) -> str:
        return str(self._opt(CONF_RATE_PLAN, DEFAULT_RATE_PLAN))

    @property
    def region(self) -> int:
        return int(self._opt(CONF_REGION, DEFAULT_REGION))

    @property
    def nem_tier(self) -> str:
        return str(self._opt(CONF_NEM_TIER, DEFAULT_NEM_TIER))

    @property
    def billing_cycle_day(self) -> int:
        return int(self._opt(CONF_BILLING_CYCLE_DAY, DEFAULT_BILLING_CYCLE_DAY))

    @property
    def import_sensor(self) -> str | None:
        val = str(self._opt(CONF_IMPORT_SENSOR, "") or "").strip()
        return val or None

    @property
    def export_sensor(self) -> str | None:
        val = str(self._opt(CONF_EXPORT_SENSOR, "") or "").strip()
        return val or None

    @property
    def has_energy_sensors(self) -> bool:
        return bool(self.import_sensor or self.export_sensor)

    def _read_sensor_kwh(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable", "none", ""):
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        unit = str(state.attributes.get("unit_of_measurement", "kWh")).lower()
        if unit == "wh":
            return value / 1000.0
        if unit == "mwh":
            return value * 1000.0
        return value

    def _compute_cycle_summary(
        self, now: datetime, current_eval: TouPeriodEvaluation
    ) -> BillingCycleSummary | None:
        if not self.has_energy_sensors:
            return None

        cycle_start, cycle_end = compute_billing_cycle_window(now.date(), self.billing_cycle_day)
        cycle_key = (cycle_start.isoformat(), cycle_end.isoformat())

        imp_reading = self._read_sensor_kwh(self.import_sensor)
        exp_reading = self._read_sensor_kwh(self.export_sensor)

        if self._cycle_key != cycle_key:
            self._cycle_key = cycle_key
            self._import_baseline_kwh = imp_reading
            self._export_baseline_kwh = exp_reading
            self._last_import_kwh = imp_reading
            self._last_export_kwh = exp_reading
            self._tracked_energy_cost_usd = 0.0
        else:
            if imp_reading is not None:
                if self._import_baseline_kwh is None:
                    self._import_baseline_kwh = imp_reading
                    self._last_import_kwh = imp_reading
                elif self._last_import_kwh is not None:
                    delta_imp = imp_reading - self._last_import_kwh
                    if delta_imp < 0:
                        # Sensor reset (e.g. daily utility meter): accumulate new reading
                        delta_imp = imp_reading
                        self._import_baseline_kwh = max(
                            0.0, (self._import_baseline_kwh or 0.0) - self._last_import_kwh
                        )
                    self._tracked_energy_cost_usd += delta_imp * current_eval.gross_rate
                    self._last_import_kwh = imp_reading

            if exp_reading is not None:
                if self._export_baseline_kwh is None:
                    self._export_baseline_kwh = exp_reading
                    self._last_export_kwh = exp_reading
                elif self._last_export_kwh is not None:
                    delta_exp = exp_reading - self._last_export_kwh
                    if delta_exp < 0:
                        delta_exp = exp_reading
                        self._export_baseline_kwh = max(
                            0.0, (self._export_baseline_kwh or 0.0) - self._last_export_kwh
                        )
                    self._tracked_energy_cost_usd -= delta_exp * current_eval.export_credit_rate
                    self._last_export_kwh = exp_reading

        cycle_imp_kwh = (
            max(0.0, imp_reading - self._import_baseline_kwh)
            if imp_reading is not None and self._import_baseline_kwh is not None
            else 0.0
        )
        cycle_exp_kwh = (
            max(0.0, exp_reading - self._export_baseline_kwh)
            if exp_reading is not None and self._export_baseline_kwh is not None
            else 0.0
        )

        return estimate_billing_cycle_cost(
            today=now.date(),
            billing_cycle_day=self.billing_cycle_day,
            tariff=self._tariff,
            import_kwh=cycle_imp_kwh,
            export_kwh=cycle_exp_kwh,
            tracked_energy_cost_usd=self._tracked_energy_cost_usd,
            current_eval=current_eval,
        )

    async def _async_update_data(self) -> SceTouSnapshot:
        """Refresh SCE web tariff every 12h and evaluate current/next TOU windows."""
        now_utc = dt_util.utcnow()
        now_local = dt_util.as_local(now_utc)

        needs_web_refresh = (
            self._last_web_refresh is None
            or (now_utc - self._last_web_refresh).total_seconds() >= WEB_REFRESH_INTERVAL_SECONDS
            or self._tariff.get("rate_plan_id") != self.rate_plan
            or self._tariff.get("region") != self.region
            or self._tariff.get("nem_tier") != self.nem_tier
        )

        if needs_web_refresh:
            session = async_get_clientsession(self.hass)
            self._tariff = await async_fetch_sce_tariff(
                session=session,
                rate_plan=self.rate_plan,
                region=self.region,
                nem_tier=self.nem_tier,
            )
            self._last_web_refresh = now_utc

        current_eval = evaluate_tou_timestamp(now_local, self._tariff)
        next_dt, next_eval = next_rate_change(now_local, self._tariff)
        billing_cycle = self._compute_cycle_summary(now_local, current_eval)

        return SceTouSnapshot(
            tariff=self._tariff,
            current=current_eval,
            next_change_at=next_dt,
            next_eval=next_eval,
            billing_cycle=billing_cycle,
        )
