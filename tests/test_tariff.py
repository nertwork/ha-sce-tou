"""Unit tests for the SCE tariff, holiday, drift, and billing engine."""

from __future__ import annotations

import asyncio
import importlib.util
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from custom_components.sce_tou.const import (
    BILL_VERIFIED_RATES,
    NEM_TIER_2,
    NEM_TIER_3,
    NEM_TIER_STANDARD,
    PERIOD_MID_PEAK,
    PERIOD_OFF_PEAK,
    PERIOD_ON_PEAK,
    PERIOD_SUPER_OFF_PEAK,
    PLAN_TOU_D_4_9PM,
    PLAN_TOU_D_5_8PM,
    PLAN_TOU_D_PRIME,
    SEASON_SUMMER,
    SEASON_WINTER,
)
from custom_components.sce_tou.tariff import (
    async_fetch_sce_tariff,
    build_tariff_table,
    compute_billing_cycle_window,
    estimate_billing_cycle_cost,
    evaluate_tou_timestamp,
    get_region_baseline_allowance,
    get_sce_holidays,
    is_sce_holiday,
    next_rate_change,
    parse_sce_html,
)

TZ = ZoneInfo("America/Los_Angeles")
FETCH_SCRIPT_PATH = Path(
    "/home/jfarr/projects/nertwork-ai-ops/ops/smarthome/homeassistant/scripts/fetch_sce_tou_rates.py"
)

SAMPLE_SCE_HTML_NO_DRIFT = """
<div id="accordionContainerBody67835">
  <h3>TOU-D 5 PM to 8 PM</h3>
  <p>June - September</p>
  <p>Weekdays: Off-Peak: 34¢ On-Peak: 72¢ After Baseline Credit Off-Peak: 24¢ On-Peak: 62¢</p>
  <p>Weekend: Off-Peak: 34¢ Mid-Peak: 51¢ After Baseline Credit Off-Peak: 24¢ Mid-Peak: 41¢</p>
  <p>October - May</p>
  <p>Super-Off-Peak: 32¢ Off-Peak: 37¢ Mid-Peak: 55¢ After Baseline Credit Super-Off-Peak: 23¢ Off-Peak: 28¢ Mid-Peak: 46¢</p>
</div>
"""

SAMPLE_SCE_HTML_WITH_DRIFT = """
<div id="accordionContainerBody67835">
  <h3>TOU-D 5 PM to 8 PM</h3>
  <p>June - September</p>
  <p>Weekdays: Off-Peak: 35¢ On-Peak: 74¢ After Baseline Credit Off-Peak: 25¢ On-Peak: 64¢</p>
  <p>Weekend: Off-Peak: 35¢ Mid-Peak: 51¢ After Baseline Credit Off-Peak: 25¢ Mid-Peak: 41¢</p>
  <p>October - May</p>
  <p>Super-Off-Peak: 32¢ Off-Peak: 37¢ Mid-Peak: 55¢ After Baseline Credit Super-Off-Peak: 23¢ Off-Peak: 28¢ Mid-Peak: 46¢</p>
</div>
"""


def _load_reference_fetch_script():
    if not FETCH_SCRIPT_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("ref_fetch_sce_tou_rates", FETCH_SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_exact_5_decimal_parity_with_fetch_sce_tou_rates() -> None:
    """Verify exact 5-decimal parity for TOU-D-5-8PM (NEM 2.0, Region 9)."""
    table = build_tariff_table(PLAN_TOU_D_5_8PM, region=9, nem_tier=NEM_TIER_2)

    expected = {
        "daily_basic_charge_usd": 0.79414,
        "summer_sep_credit_day_usd": -0.41,
        "baseline_credit_usd": 0.09101,
        "summer_baseline_credit_usd": 0.10099,
        "summer_baseline_allowance_kwh_day": 19.3,
        "winter_baseline_allowance_kwh_day": 12.1,
        "non_bypassable_charges_usd": 0.01164,
        "summer_non_bypassable_charges_usd": 0.00779,
        "fixed_recovery_and_tax_usd": 0.01148,
        "summer_fixed_recovery_and_tax_usd": 0.00649,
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

    for k, val in expected.items():
        assert BILL_VERIFIED_RATES[k] == val
        assert table[k] == val

    ref_mod = _load_reference_fetch_script()
    if ref_mod is not None:
        for k, ref_val in ref_mod.BILL_VERIFIED_RATES.items():
            if isinstance(ref_val, (int, float)):
                assert table[k] == ref_val, f"Mismatch on {k}: {table[k]} != {ref_val}"


def test_parse_sce_html_parity_and_drift_detection() -> None:
    """Verify parse_sce_html matches fetch_sce_tou_rates.py on clean and drifted HTML."""
    clean = parse_sce_html(SAMPLE_SCE_HTML_NO_DRIFT, PLAN_TOU_D_5_8PM, 9, NEM_TIER_2)
    assert clean["drift_detected"] is False
    assert clean["status"] == "live"
    assert clean["summer_on_peak_gross"] == 0.75028
    assert clean["summer_on_peak_export"] == 0.74249

    drifted = parse_sce_html(SAMPLE_SCE_HTML_WITH_DRIFT, PLAN_TOU_D_5_8PM, 9, NEM_TIER_2)
    assert drifted["drift_detected"] is True
    assert drifted["status"] == "drift_detected"
    assert drifted["summer_on_peak_gross"] == 0.77028  # +0.02 delta
    assert drifted["summer_on_peak"] == 0.66929
    assert drifted["summer_on_peak_export"] == 0.76249
    assert drifted["summer_off_peak_gross"] == 0.36178  # +0.01 delta

    ref_mod = _load_reference_fetch_script()
    if ref_mod is not None:
        ref_clean = ref_mod.parse_sce_html(SAMPLE_SCE_HTML_NO_DRIFT)
        ref_drift = ref_mod.parse_sce_html(SAMPLE_SCE_HTML_WITH_DRIFT)
        for key in (
            "summer_on_peak_gross",
            "summer_mid_peak_gross",
            "summer_off_peak_gross",
            "summer_on_peak",
            "summer_on_peak_export",
            "summer_off_peak_export",
            "winter_mid_peak_gross",
            "winter_super_off_peak_gross",
        ):
            assert clean[key] == ref_clean[key]
            assert drifted[key] == ref_drift[key]


def test_parse_sce_html_invalid_raises() -> None:
    with pytest.raises(ValueError):
        parse_sce_html("<html>no tou section</html>", PLAN_TOU_D_5_8PM, 9, NEM_TIER_2)


def test_tou_d_5_8pm_summer_and_winter_periods() -> None:
    tariff = build_tariff_table(PLAN_TOU_D_5_8PM, region=9, nem_tier=NEM_TIER_2)

    # Summer Weekday (Wed Jul 15, 2026)
    s_on = evaluate_tou_timestamp(datetime(2026, 7, 15, 17, 30, tzinfo=TZ), tariff)
    assert s_on.season == SEASON_SUMMER
    assert s_on.period == PERIOD_ON_PEAK
    assert s_on.is_peak is True
    assert s_on.gross_rate == 0.75028
    assert s_on.after_baseline_credit_rate == 0.64929
    assert s_on.export_credit_rate == 0.74249
    assert s_on.baseline_credit_rate == 0.10099
    assert s_on.non_bypassable_charges_rate == 0.00779

    s_off = evaluate_tou_timestamp(datetime(2026, 7, 15, 20, 0, tzinfo=TZ), tariff)
    assert s_off.period == PERIOD_OFF_PEAK
    assert s_off.is_peak is False
    assert s_off.gross_rate == 0.35178
    assert s_off.after_baseline_credit_rate == 0.25079
    assert s_off.export_credit_rate == 0.34399

    # Summer Weekend (Sat Jul 18, 2026 5-8pm)
    s_mid = evaluate_tou_timestamp(datetime(2026, 7, 18, 18, 0, tzinfo=TZ), tariff)
    assert s_mid.period == PERIOD_MID_PEAK
    assert s_mid.is_peak is False
    assert s_mid.is_weekend is True
    assert s_mid.gross_rate == 0.55011
    assert s_mid.after_baseline_credit_rate == 0.44912
    assert s_mid.export_credit_rate == 0.54232

    # Winter (Wed Nov 18, 2026)
    w_super = evaluate_tou_timestamp(datetime(2026, 11, 18, 12, 0, tzinfo=TZ), tariff)
    assert w_super.season == SEASON_WINTER
    assert w_super.period == PERIOD_SUPER_OFF_PEAK
    assert w_super.gross_rate == 0.33451
    assert w_super.after_baseline_credit_rate == 0.24350
    assert w_super.export_credit_rate == 0.32287
    assert w_super.baseline_credit_rate == 0.09101
    assert w_super.non_bypassable_charges_rate == 0.01164

    w_mid = evaluate_tou_timestamp(datetime(2026, 11, 18, 17, 0, tzinfo=TZ), tariff)
    assert w_mid.period == PERIOD_MID_PEAK
    assert w_mid.gross_rate == 0.57127
    assert w_mid.after_baseline_credit_rate == 0.48026
    assert w_mid.export_credit_rate == 0.55963

    w_off = evaluate_tou_timestamp(datetime(2026, 11, 18, 22, 0, tzinfo=TZ), tariff)
    assert w_off.period == PERIOD_OFF_PEAK
    assert w_off.gross_rate == 0.38833
    assert w_off.after_baseline_credit_rate == 0.29732
    assert w_off.export_credit_rate == 0.37669


def test_sce_holidays_and_summer_mid_peak_rule() -> None:
    """Verify all 8 SCE holidays including Sunday-to-Monday observance."""
    holidays_2026 = get_sce_holidays(2026)
    # 2026: Jan 1 (Thu), Feb 16 (3rd Mon), May 25 (last Mon), Jul 4 (Sat -> stays Jul 4),
    # Sep 7 (1st Mon), Nov 11 (Wed), Nov 26 (4th Thu), Dec 25 (Fri)
    expected_2026 = {
        date(2026, 1, 1),
        date(2026, 2, 16),
        date(2026, 5, 25),
        date(2026, 7, 4),
        date(2026, 9, 7),
        date(2026, 11, 11),
        date(2026, 11, 26),
        date(2026, 12, 25),
    }
    assert holidays_2026 == expected_2026

    # Sunday -> Monday observance check: Jul 4, 2027 is Sunday -> observed Jul 5, 2027
    assert is_sce_holiday(date(2027, 7, 5)) is True
    assert is_sce_holiday(date(2027, 7, 4)) is False

    tariff = build_tariff_table(PLAN_TOU_D_5_8PM, region=9, nem_tier=NEM_TIER_2)
    # Labor Day (Mon Sep 7, 2026 at 6 PM) must be Mid-Peak, NOT On-Peak
    labor_day = evaluate_tou_timestamp(datetime(2026, 9, 7, 18, 0, tzinfo=TZ), tariff)
    assert labor_day.is_holiday is True
    assert labor_day.period == PERIOD_MID_PEAK
    assert labor_day.is_peak is False
    assert labor_day.gross_rate == 0.55011


def test_tou_d_4_9pm_and_prime_schedules_and_nem_tiers() -> None:
    t_4_9 = build_tariff_table(PLAN_TOU_D_4_9PM, region=9, nem_tier=NEM_TIER_2)
    # 4:30 PM Summer weekday -> On-Peak for 4-9PM
    ev_4_9 = evaluate_tou_timestamp(datetime(2026, 7, 15, 16, 30, tzinfo=TZ), t_4_9)
    assert ev_4_9.period == PERIOD_ON_PEAK
    assert ev_4_9.baseline_credit_rate == 0.10099

    t_prime = build_tariff_table(PLAN_TOU_D_PRIME, region=9, nem_tier=NEM_TIER_3)
    # 8:30 PM Summer weekday -> On-Peak for PRIME, zero baseline credit, NEM 3 ACC export
    ev_prime = evaluate_tou_timestamp(datetime(2026, 7, 15, 20, 30, tzinfo=TZ), t_prime)
    assert ev_prime.period == PERIOD_ON_PEAK
    assert ev_prime.baseline_credit_rate == 0.0
    assert ev_prime.after_baseline_credit_rate == ev_prime.gross_rate
    assert ev_prime.export_credit_rate == 0.58420

    t_std = build_tariff_table(PLAN_TOU_D_5_8PM, region=9, nem_tier=NEM_TIER_STANDARD)
    ev_std = evaluate_tou_timestamp(datetime(2026, 7, 15, 18, 0, tzinfo=TZ), t_std)
    assert ev_std.export_credit_rate == 0.0


def test_regions_and_next_rate_change() -> None:
    assert get_region_baseline_allowance(9) == {"summer": 19.3, "winter": 12.1}
    assert get_region_baseline_allowance(15) == {"summer": 45.0, "winter": 9.7}
    with pytest.raises(ValueError):
        get_region_baseline_allowance(4)
    with pytest.raises(ValueError):
        get_region_baseline_allowance(17)

    tariff = build_tariff_table(PLAN_TOU_D_5_8PM, region=9, nem_tier=NEM_TIER_2)
    nxt_dt, nxt_ev = next_rate_change(datetime(2026, 11, 18, 10, 15, tzinfo=TZ), tariff)
    assert nxt_dt == datetime(2026, 11, 18, 17, 0, tzinfo=TZ)
    assert nxt_ev.period == PERIOD_MID_PEAK
    assert nxt_ev.gross_rate == 0.57127


def test_billing_cycle_window_and_cost_estimator() -> None:
    assert compute_billing_cycle_window(date(2026, 12, 1), 14) == (
        date(2026, 11, 14),
        date(2026, 12, 14),
    )
    assert compute_billing_cycle_window(date(2026, 12, 20), 14) == (
        date(2026, 12, 14),
        date(2027, 1, 14),
    )
    assert compute_billing_cycle_window(date(2026, 1, 5), 14) == (
        date(2025, 12, 14),
        date(2026, 1, 14),
    )

    tariff = build_tariff_table(PLAN_TOU_D_5_8PM, region=9, nem_tier=NEM_TIER_2)
    summary = estimate_billing_cycle_cost(
        today=date(2026, 11, 28),
        billing_cycle_day=14,
        tariff=tariff,
        import_kwh=400.0,
        export_kwh=100.0,
        tracked_energy_cost_usd=100.0,
    )
    assert summary.days_elapsed == 15
    assert summary.days_total == 30
    assert summary.base_charges_usd == round(15 * 0.79414, 2)
    # 15 winter days * 12.1 kWh = 181.5 kWh baseline, net=300 >= 181.5 -> full credit
    assert summary.baseline_credit_usd == round(-181.5 * 0.09101, 2)
    assert summary.nbc_charges_usd == round(400.0 * 0.01164 + 300.0 * 0.00030, 2)
    assert summary.projected_bill_usd > summary.net_cost_usd


def test_async_fetch_sce_tariff_fallback_on_error() -> None:
    class FailingSession:
        def get(self, *args, **kwargs):
            raise ConnectionError("offline")

    res = asyncio.run(
        async_fetch_sce_tariff(FailingSession(), PLAN_TOU_D_5_8PM, 9, NEM_TIER_2)  # type: ignore[arg-type]
    )
    assert res["status"] == "fallback"
    assert res["drift_detected"] is False
    assert res["summer_on_peak_gross"] == 0.75028
    assert "offline" in res["fetch_error"]
