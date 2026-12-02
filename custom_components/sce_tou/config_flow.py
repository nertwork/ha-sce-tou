"""Config flow and options flow for SCE Time-of-Use (TOU) Rates & Solar Billing."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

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
    MAX_REGION,
    MIN_REGION,
    NEM_TIER_2,
    NEM_TIER_3,
    NEM_TIER_STANDARD,
    SUPPORTED_NEM_TIERS,
    SUPPORTED_RATE_PLANS,
)


def _normalize_entity_id(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _validate_inputs(
    user_input: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate and normalize user/options input."""
    errors: dict[str, str] = {}
    cleaned = dict(user_input)

    rate_plan = str(cleaned.get(CONF_RATE_PLAN, DEFAULT_RATE_PLAN))
    if rate_plan not in SUPPORTED_RATE_PLANS:
        errors[CONF_RATE_PLAN] = "invalid_rate_plan"

    try:
        region = int(cleaned.get(CONF_REGION, DEFAULT_REGION))
        if not (MIN_REGION <= region <= MAX_REGION):
            errors[CONF_REGION] = "invalid_region"
        cleaned[CONF_REGION] = region
    except (TypeError, ValueError):
        errors[CONF_REGION] = "invalid_region"

    nem_tier = str(cleaned.get(CONF_NEM_TIER, DEFAULT_NEM_TIER))
    if nem_tier not in SUPPORTED_NEM_TIERS:
        errors[CONF_NEM_TIER] = "invalid_nem_tier"

    try:
        cycle_day = int(cleaned.get(CONF_BILLING_CYCLE_DAY, DEFAULT_BILLING_CYCLE_DAY))
        if not (1 <= cycle_day <= 28):
            errors[CONF_BILLING_CYCLE_DAY] = "invalid_billing_cycle_day"
        cleaned[CONF_BILLING_CYCLE_DAY] = cycle_day
    except (TypeError, ValueError):
        errors[CONF_BILLING_CYCLE_DAY] = "invalid_billing_cycle_day"

    for key in (CONF_IMPORT_SENSOR, CONF_EXPORT_SENSOR):
        ent = _normalize_entity_id(cleaned.get(key))
        if ent and "." not in ent:
            errors[key] = "invalid_entity_id"
        cleaned[key] = ent

    return cleaned, errors


def _build_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Build config/options voluptuous schema with HA selectors."""
    import_default = _normalize_entity_id(defaults.get(CONF_IMPORT_SENSOR))
    export_default = _normalize_entity_id(defaults.get(CONF_EXPORT_SENSOR))

    fields: dict[Any, Any] = {
        vol.Required(
            CONF_RATE_PLAN,
            default=defaults.get(CONF_RATE_PLAN, DEFAULT_RATE_PLAN),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=SUPPORTED_RATE_PLANS,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(
            CONF_REGION,
            default=int(defaults.get(CONF_REGION, DEFAULT_REGION)),
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=MIN_REGION,
                max=MAX_REGION,
                step=1,
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        vol.Required(
            CONF_NEM_TIER,
            default=defaults.get(CONF_NEM_TIER, DEFAULT_NEM_TIER),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    {"value": NEM_TIER_2, "label": "NEM 2.0 (Retail minus NBCs)"},
                    {"value": NEM_TIER_3, "label": "NEM 3.0 / Net Billing Tariff (ACC)"},
                    {"value": NEM_TIER_STANDARD, "label": "Standard (No Solar Export)"},
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(
            CONF_BILLING_CYCLE_DAY,
            default=int(defaults.get(CONF_BILLING_CYCLE_DAY, DEFAULT_BILLING_CYCLE_DAY)),
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1,
                max=28,
                step=1,
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
    }

    if import_default:
        fields[vol.Optional(CONF_IMPORT_SENSOR, default=import_default)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor")
        )
    else:
        fields[vol.Optional(CONF_IMPORT_SENSOR)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor")
        )

    if export_default:
        fields[vol.Optional(CONF_EXPORT_SENSOR, default=export_default)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor")
        )
    else:
        fields[vol.Optional(CONF_EXPORT_SENSOR)] = selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor")
        )

    return vol.Schema(fields)


class SceTouConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for SCE TOU Rates & Solar Billing."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial configuration step."""
        errors: dict[str, str] = {}
        defaults: dict[str, Any] = user_input or {}

        if user_input is not None:
            cleaned, errors = _validate_inputs(user_input)
            if not errors:
                unique_id = (
                    f"{cleaned[CONF_RATE_PLAN]}_r{cleaned[CONF_REGION]}_{cleaned[CONF_NEM_TIER]}"
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                title = f"SCE {cleaned[CONF_RATE_PLAN]} (Region {cleaned[CONF_REGION]})"
                return self.async_create_entry(title=title, data=cleaned)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(defaults),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> SceTouOptionsFlow:
        """Return the options flow handler."""
        return SceTouOptionsFlow()


class SceTouOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for SCE TOU Rates & Solar Billing."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the integration options."""
        errors: dict[str, str] = {}
        current: dict[str, Any] = {
            **self.config_entry.data,
            **self.config_entry.options,
        }

        if user_input is not None:
            cleaned, errors = _validate_inputs(user_input)
            if not errors:
                return self.async_create_entry(title="", data=cleaned)
            current = {**current, **user_input}

        return self.async_show_form(
            step_id="init",
            data_schema=_build_schema(current),
            errors=errors,
        )
