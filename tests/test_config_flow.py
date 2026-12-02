"""Unit tests for SCE TOU ConfigFlow and OptionsFlow."""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.config_entries import AbortFlow, ConfigEntry

from custom_components.sce_tou.config_flow import SceTouConfigFlow, SceTouOptionsFlow
from custom_components.sce_tou.const import (
    CONF_BILLING_CYCLE_DAY,
    CONF_EXPORT_SENSOR,
    CONF_IMPORT_SENSOR,
    CONF_NEM_TIER,
    CONF_RATE_PLAN,
    CONF_REGION,
    NEM_TIER_2,
    NEM_TIER_3,
    PLAN_TOU_D_4_9PM,
    PLAN_TOU_D_5_8PM,
)


def test_config_flow_user_success() -> None:
    async def _run() -> None:
        flow = SceTouConfigFlow()
        form = await flow.async_step_user(None)
        assert form["type"] == "form"
        assert form["step_id"] == "user"

        res = await flow.async_step_user(
            {
                CONF_RATE_PLAN: PLAN_TOU_D_5_8PM,
                CONF_REGION: 9,
                CONF_NEM_TIER: NEM_TIER_2,
                CONF_BILLING_CYCLE_DAY: 14,
                CONF_IMPORT_SENSOR: "sensor.eagle_import",
                CONF_EXPORT_SENSOR: "  ",
            }
        )
        assert res["type"] == "create_entry"
        assert res["title"] == "SCE TOU-D-5-8PM (Region 9)"
        assert res["data"][CONF_IMPORT_SENSOR] == "sensor.eagle_import"
        assert res["data"][CONF_EXPORT_SENSOR] == ""

    asyncio.run(_run())


def test_config_flow_validation_errors_and_duplicate() -> None:
    async def _run() -> None:
        flow = SceTouConfigFlow()
        res = await flow.async_step_user(
            {
                CONF_RATE_PLAN: PLAN_TOU_D_5_8PM,
                CONF_REGION: 99,
                CONF_NEM_TIER: NEM_TIER_2,
                CONF_BILLING_CYCLE_DAY: 31,
                CONF_IMPORT_SENSOR: "invalid_no_dot",
            }
        )
        assert res["type"] == "form"
        assert res["errors"][CONF_REGION] == "invalid_region"
        assert res["errors"][CONF_BILLING_CYCLE_DAY] == "invalid_billing_cycle_day"
        assert res["errors"][CONF_IMPORT_SENSOR] == "invalid_entity_id"

        flow._configured_unique_ids.add("TOU-D-5-8PM_r9_nem_2")
        with pytest.raises(AbortFlow) as exc:
            await flow.async_step_user(
                {
                    CONF_RATE_PLAN: PLAN_TOU_D_5_8PM,
                    CONF_REGION: 9,
                    CONF_NEM_TIER: NEM_TIER_2,
                    CONF_BILLING_CYCLE_DAY: 14,
                }
            )
        assert exc.value.reason == "already_configured"

    asyncio.run(_run())


def test_options_flow_updates_without_setting_config_entry() -> None:
    async def _run() -> None:
        entry = ConfigEntry(
            entry_id="entry_1",
            data={
                CONF_RATE_PLAN: PLAN_TOU_D_5_8PM,
                CONF_REGION: 9,
                CONF_NEM_TIER: NEM_TIER_2,
                CONF_BILLING_CYCLE_DAY: 14,
            },
        )
        options_flow = SceTouConfigFlow.async_get_options_flow(entry)
        assert isinstance(options_flow, SceTouOptionsFlow)
        options_flow.config_entry = entry

        init_form = await options_flow.async_step_init(None)
        assert init_form["type"] == "form"

        res = await options_flow.async_step_init(
            {
                CONF_RATE_PLAN: PLAN_TOU_D_4_9PM,
                CONF_REGION: 10,
                CONF_NEM_TIER: NEM_TIER_3,
                CONF_BILLING_CYCLE_DAY: 1,
                CONF_IMPORT_SENSOR: "sensor.grid_in",
                CONF_EXPORT_SENSOR: "sensor.grid_out",
            }
        )
        assert res["type"] == "create_entry"
        assert res["data"][CONF_RATE_PLAN] == PLAN_TOU_D_4_9PM
        assert res["data"][CONF_REGION] == 10
        assert res["data"][CONF_NEM_TIER] == NEM_TIER_3
        assert res["data"][CONF_BILLING_CYCLE_DAY] == 1

    asyncio.run(_run())
