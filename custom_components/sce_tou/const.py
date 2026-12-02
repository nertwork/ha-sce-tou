"""Constants for the SCE Time-of-Use (TOU) Rates & Solar Billing integration."""

from __future__ import annotations

from datetime import date

DOMAIN = "sce_tou"
VERSION = "1.0.0"

SCE_TARIFF_URL = (
    "https://www.sce.com/save-money/rates-financing/residential-rate-plans/time-of-use-plans"
)

# Config / Options keys
CONF_RATE_PLAN = "rate_plan"
CONF_REGION = "region"
CONF_NEM_TIER = "nem_tier"
CONF_BILLING_CYCLE_DAY = "billing_cycle_day"
CONF_IMPORT_SENSOR = "import_sensor"
CONF_EXPORT_SENSOR = "export_sensor"

# Supported rate plans
PLAN_TOU_D_5_8PM = "TOU-D-5-8PM"
PLAN_TOU_D_4_9PM = "TOU-D-4-9PM"
PLAN_TOU_D_PRIME = "TOU-D-PRIME"
SUPPORTED_RATE_PLANS = [
    PLAN_TOU_D_5_8PM,
    PLAN_TOU_D_4_9PM,
    PLAN_TOU_D_PRIME,
]

# Supported NEM tiers
NEM_TIER_2 = "nem_2"
NEM_TIER_3 = "nem_3"
NEM_TIER_STANDARD = "standard"
SUPPORTED_NEM_TIERS = [
    NEM_TIER_2,
    NEM_TIER_3,
    NEM_TIER_STANDARD,
]

# Regions
MIN_REGION = 5
MAX_REGION = 16
DEFAULT_REGION = 9
DEFAULT_RATE_PLAN = PLAN_TOU_D_5_8PM
DEFAULT_NEM_TIER = NEM_TIER_2
DEFAULT_BILLING_CYCLE_DAY = 14

# Seasons
SEASON_SUMMER = "Summer"
SEASON_WINTER = "Winter"
SUMMER_MONTHS = (6, 7, 8, 9)

# TOU Periods
PERIOD_ON_PEAK = "On-Peak"
PERIOD_MID_PEAK = "Mid-Peak"
PERIOD_OFF_PEAK = "Off-Peak"
PERIOD_SUPER_OFF_PEAK = "Super Off-Peak"

# Fixed & Rider Constants (verified from 2026 SCE billing statements, ViewBill10152026.pdf)
DAILY_BASIC_CHARGE_USD = 0.79414
SUMMER_SEP_CREDIT_DAY_USD = -0.41
STATE_TAX_USD_PER_KWH = 0.00030
OCT_2026_RATE_CUTOVER = date(2026, 10, 1)

# Baseline credits ($/kWh)
WINTER_BASELINE_CREDIT_USD = 0.09101
SUMMER_BASELINE_CREDIT_USD = 0.10099

# Non-Bypassable Charges ($/kWh on gross imports)
WINTER_NBC_USD = 0.01164
SUMMER_NBC_USD = 0.00779

# Fixed Recovery Charge + State Tax ($/kWh on net kWh)
WINTER_FRC_AND_TAX_USD = 0.01148
SUMMER_FRC_AND_TAX_USD = 0.00649

# Baseline daily allowances (kWh/day) by SCE Baseline Region (5..16)
# Region 9 preserves exact ViewBill10152026.pdf / fetch_sce_tou_rates.py values (19.3 / 12.1).
REGION_BASELINE_ALLOWANCES: dict[int, dict[str, float]] = {
    5: {"summer": 17.0, "winter": 18.4},
    6: {"summer": 11.4, "winter": 11.0},
    7: {"summer": 12.8, "winter": 10.3},  # Historical coastal/cool fallback
    8: {"summer": 12.8, "winter": 10.3},
    9: {"summer": 19.3, "winter": 12.1},
    10: {"summer": 19.3, "winter": 12.1},
    11: {"summer": 19.3, "winter": 12.1},
    12: {"summer": 19.3, "winter": 12.1},
    13: {"summer": 22.2, "winter": 12.2},
    14: {"summer": 19.2, "winter": 11.9},
    15: {"summer": 45.0, "winter": 9.7},
    16: {"summer": 14.7, "winter": 12.4},
}

# Exact 5-decimal SCE TOU-D-5-8PM (NEM 2.0, Bundled SCE Generation, Region 9) rates
# matching fetch_sce_tou_rates.py BILL_VERIFIED_RATES verbatim.
BILL_VERIFIED_RATES: dict[str, float | str] = {
    "status": "live",
    "rate_plan": "SCE TOU-D-5-8PM (NEM 2.0 Bundled)",
    "source_url": SCE_TARIFF_URL,
    "daily_basic_charge_usd": DAILY_BASIC_CHARGE_USD,
    "summer_sep_credit_day_usd": SUMMER_SEP_CREDIT_DAY_USD,
    "baseline_credit_usd": WINTER_BASELINE_CREDIT_USD,
    "summer_baseline_credit_usd": SUMMER_BASELINE_CREDIT_USD,
    "summer_baseline_allowance_kwh_day": 19.3,
    "winter_baseline_allowance_kwh_day": 12.1,
    "non_bypassable_charges_usd": WINTER_NBC_USD,
    "summer_non_bypassable_charges_usd": SUMMER_NBC_USD,
    "fixed_recovery_and_tax_usd": WINTER_FRC_AND_TAX_USD,
    "summer_fixed_recovery_and_tax_usd": SUMMER_FRC_AND_TAX_USD,
    "summer_on_peak": 0.64929,
    "summer_mid_peak": 0.44912,
    "summer_off_peak": 0.25079,
    "winter_mid_peak": 0.48026,
    "winter_off_peak": 0.29732,
    "winter_super_off_peak": 0.24350,
    "summer_on_peak_gross": 0.75028,
    "summer_mid_peak_gross": 0.55011,
    "summer_off_peak_gross": 0.35178,
    "winter_mid_peak_gross": 0.57127,
    "winter_off_peak_gross": 0.38833,
    "winter_super_off_peak_gross": 0.33451,
    "summer_on_peak_export": 0.74249,
    "summer_mid_peak_export": 0.54232,
    "summer_off_peak_export": 0.34399,
    "winter_mid_peak_export": 0.55963,
    "winter_off_peak_export": 0.37669,
    "winter_super_off_peak_export": 0.32287,
    "schedule_d_summer_tier1_net": 0.31250,
    "schedule_d_summer_tier2_gross": 0.41349,
    "schedule_d_winter_tier1_net": 0.30250,
    "schedule_d_winter_tier2_gross": 0.39351,
}

# Rounded summary values shown on sce.com overview accordion (for drift detection)
SCE_WEB_SUMMARY_BASELINE: dict[str, dict[str, float]] = {
    PLAN_TOU_D_5_8PM: {
        "summer_on_peak_gross": 0.72,
        "summer_mid_peak_gross": 0.51,
        "summer_off_peak_gross": 0.34,
        "winter_mid_peak_gross": 0.55,
        "winter_off_peak_gross": 0.37,
        "winter_super_off_peak_gross": 0.32,
    },
    PLAN_TOU_D_4_9PM: {
        "summer_on_peak_gross": 0.59,
        "summer_mid_peak_gross": 0.45,
        "summer_off_peak_gross": 0.33,
        "winter_mid_peak_gross": 0.51,
        "winter_off_peak_gross": 0.36,
        "winter_super_off_peak_gross": 0.32,
    },
    PLAN_TOU_D_PRIME: {
        "summer_on_peak_gross": 0.61,
        "summer_mid_peak_gross": 0.40,
        "summer_off_peak_gross": 0.26,
        "winter_mid_peak_gross": 0.45,
        "winter_off_peak_gross": 0.30,
        "winter_super_off_peak_gross": 0.25,
    },
}

# Coordinator refresh cadence
WEB_REFRESH_INTERVAL_SECONDS = 43200  # 12 hours
LOCAL_TICK_INTERVAL_SECONDS = 60  # 1 minute local boundary/sensor eval
