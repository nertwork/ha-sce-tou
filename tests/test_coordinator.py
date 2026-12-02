"""Unit tests for coordinator, setup, sensors, and binary sensors."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from custom_components.sce_tou import async_setup_entry, async_unload_entry
from custom_components.sce_tou.binary_sensor import (
    SceTouBinarySensorEntity,
)
from custom_components.sce_tou.binary_sensor import (
    async_setup_entry as bs_setup,
)
from custom_components.sce_tou.const import (
    CONF_BILLING_CYCLE_DAY,
    CONF_EXPORT_SENSOR,
    CONF_IMPORT_SENSOR,
    CONF_NEM_TIER,
    CONF_RATE_PLAN,
    CONF_REGION,
    DOMAIN,
    NEM_TIER_2,
    PLAN_TOU_D_5_8PM,
)
from custom_components.sce_tou.coordinator import SceTouCoordinator
from custom_components.sce_tou.sensor import SceTouSensorEntity
from custom_components.sce_tou.sensor import async_setup_entry as sensor_setup
from tests.test_tariff import SAMPLE_SCE_HTML_NO_DRIFT, SAMPLE_SCE_HTML_WITH_DRIFT

TZ = ZoneInfo("America/Los_Angeles")


class _FakeResp:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self._body = body

    async def text(self, encoding: str = "utf-8", errors: str = "ignore") -> str:
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, body: str = SAMPLE_SCE_HTML_NO_DRIFT, status: int = 200) -> None:
        self._body = body
        self._status = status
        self.calls = 0

    def get(self, *args, **kwargs):
        self.calls += 1
        return _FakeResp(self._status, self._body)


def test_coordinator_and_entities_without_energy_sensors() -> None:
    async def _run() -> None:
        dt_mod = sys.modules["homeassistant.util.dt"]
        aio_mod = sys.modules["homeassistant.helpers.aiohttp_client"]
        # Summer weekday 6 PM PDT -> On-Peak ($0.75028)
        dt_mod._NOW_OVERRIDE[0] = datetime(2026, 7, 15, 18, 0, tzinfo=TZ).astimezone(timezone.utc)
        fake_session = _FakeSession(SAMPLE_SCE_HTML_NO_DRIFT)
        aio_mod._SESSION_OVERRIDE[0] = fake_session

        try:
            hass = HomeAssistant()
            entry = ConfigEntry(
                entry_id="e_no_energy",
                data={
                    CONF_RATE_PLAN: PLAN_TOU_D_5_8PM,
                    CONF_REGION: 9,
                    CONF_NEM_TIER: NEM_TIER_2,
                    CONF_BILLING_CYCLE_DAY: 14,
                },
            )
            assert await async_setup_entry(hass, entry) is True
            coord: SceTouCoordinator = hass.data[DOMAIN][entry.entry_id]
            assert coord.data is not None
            assert fake_session.calls == 1

            # Second local refresh within 12h does NOT re-fetch sce.com
            await coord.async_refresh()
            assert fake_session.calls == 1

            sensors: list[SceTouSensorEntity] = []
            await sensor_setup(hass, entry, sensors.extend)
            assert len(sensors) == 7
            by_key = {s.entity_description.key: s for s in sensors}
            assert by_key["current_rate"].native_value == 0.75028
            assert by_key["current_tou_period"].native_value == "On-Peak"
            assert by_key["export_credit_rate"].native_value == 0.74249
            assert by_key["baseline_credit_rate"].native_value == 0.10099
            assert by_key["daily_base_charge"].native_value == 0.79414
            assert by_key["season"].native_value == "Summer"
            assert by_key["next_rate_change"].native_value == datetime(2026, 7, 15, 20, 0, tzinfo=TZ)
            assert by_key["current_rate"].extra_state_attributes["after_baseline_credit_rate"] == 0.64929

            bsensors: list[SceTouBinarySensorEntity] = []
            await bs_setup(hass, entry, bsensors.extend)
            assert len(bsensors) == 2
            bs_by_key = {b.entity_description.key: b for b in bsensors}
            assert bs_by_key["is_peak"].is_on is True
            assert bs_by_key["tariff_drift"].is_on is False

            assert await async_unload_entry(hass, entry) is True
            assert entry.entry_id not in hass.data[DOMAIN]
        finally:
            dt_mod._NOW_OVERRIDE[0] = None
            aio_mod._SESSION_OVERRIDE[0] = None

    asyncio.run(_run())


def test_coordinator_with_energy_sensors_and_drift() -> None:
    async def _run() -> None:
        dt_mod = sys.modules["homeassistant.util.dt"]
        aio_mod = sys.modules["homeassistant.helpers.aiohttp_client"]
        dt_mod._NOW_OVERRIDE[0] = datetime(2026, 11, 20, 10, 0, tzinfo=TZ).astimezone(timezone.utc)
        aio_mod._SESSION_OVERRIDE[0] = _FakeSession(SAMPLE_SCE_HTML_WITH_DRIFT)

        try:
            hass = HomeAssistant()
            hass.states.async_set("sensor.grid_import_kwh", "1000.0", {"unit_of_measurement": "kWh"})
            hass.states.async_set("sensor.grid_export_kwh", "200.0", {"unit_of_measurement": "kWh"})

            entry = ConfigEntry(
                entry_id="e_with_energy",
                data={
                    CONF_RATE_PLAN: PLAN_TOU_D_5_8PM,
                    CONF_REGION: 9,
                    CONF_NEM_TIER: NEM_TIER_2,
                    CONF_BILLING_CYCLE_DAY: 14,
                    CONF_IMPORT_SENSOR: "sensor.grid_import_kwh",
                    CONF_EXPORT_SENSOR: "sensor.grid_export_kwh",
                },
            )
            assert await async_setup_entry(hass, entry) is True
            coord: SceTouCoordinator = hass.data[DOMAIN][entry.entry_id]

            # Simulate +10 kWh import and +2 kWh export during Winter Super Off-Peak ($0.33451 / $0.32287)
            hass.states.async_set("sensor.grid_import_kwh", "1010.0", {"unit_of_measurement": "kWh"})
            hass.states.async_set("sensor.grid_export_kwh", "202.0", {"unit_of_measurement": "kWh"})
            await coord.async_refresh()

            sensors: list[SceTouSensorEntity] = []
            await sensor_setup(hass, entry, sensors.extend)
            assert len(sensors) == 9
            by_key = {s.entity_description.key: s for s in sensors}
            assert by_key["billing_cycle_net_cost"].native_value is not None
            assert by_key["projected_bill"].native_value is not None
            attrs = by_key["billing_cycle_net_cost"].extra_state_attributes
            assert attrs["import_kwh"] == 10.0
            assert attrs["export_kwh"] == 2.0
            assert attrs["energy_cost_usd"] == round(10.0 * 0.33451 - 2.0 * 0.32287, 2)

            bsensors: list[SceTouBinarySensorEntity] = []
            await bs_setup(hass, entry, bsensors.extend)
            bs_by_key = {b.entity_description.key: b for b in bsensors}
            assert bs_by_key["tariff_drift"].is_on is True
            assert bs_by_key["is_peak"].is_on is False
        finally:
            dt_mod._NOW_OVERRIDE[0] = None
            aio_mod._SESSION_OVERRIDE[0] = None

    asyncio.run(_run())
