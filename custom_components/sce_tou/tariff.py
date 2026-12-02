"""Pure-Python SCE Time-of-Use (TOU) tariff, holiday, and drift-detection engine."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

import aiohttp

from .const import (
    BILL_VERIFIED_RATES,
    DAILY_BASIC_CHARGE_USD,
    DEFAULT_NEM_TIER,
    DEFAULT_RATE_PLAN,
    DEFAULT_REGION,
    MAX_REGION,
    MIN_REGION,
    NEM_TIER_2,
    NEM_TIER_3,
    PERIOD_MID_PEAK,
    PERIOD_OFF_PEAK,
    PERIOD_ON_PEAK,
    PERIOD_SUPER_OFF_PEAK,
    PLAN_TOU_D_4_9PM,
    PLAN_TOU_D_5_8PM,
    PLAN_TOU_D_PRIME,
    REGION_BASELINE_ALLOWANCES,
    SCE_TARIFF_URL,
    SCE_WEB_SUMMARY_BASELINE,
    SEASON_SUMMER,
    SEASON_WINTER,
    STATE_TAX_USD_PER_KWH,
    SUMMER_BASELINE_CREDIT_USD,
    SUMMER_FRC_AND_TAX_USD,
    SUMMER_MONTHS,
    SUMMER_NBC_USD,
    SUMMER_SEP_CREDIT_DAY_USD,
    SUPPORTED_NEM_TIERS,
    SUPPORTED_RATE_PLANS,
    WINTER_BASELINE_CREDIT_USD,
    WINTER_FRC_AND_TAX_USD,
    WINTER_NBC_USD,
)

# Plan-specific 5-decimal gross retail rates ($/kWh).
# TOU-D-5-8PM matches fetch_sce_tou_rates.py BILL_VERIFIED_RATES verbatim.
PLAN_TARIFFS: dict[str, dict[str, Any]] = {
    PLAN_TOU_D_5_8PM: {
        "display_name": "SCE TOU-D-5-8PM (NEM 2.0 Bundled)",
        "peak_start_hour": 17,
        "peak_end_hour": 20,
        "has_baseline_credit": True,
        "daily_basic_charge_usd": DAILY_BASIC_CHARGE_USD,
        "summer_sep_credit_day_usd": SUMMER_SEP_CREDIT_DAY_USD,
        "baseline_credit_usd": WINTER_BASELINE_CREDIT_USD,
        "summer_baseline_credit_usd": SUMMER_BASELINE_CREDIT_USD,
        "non_bypassable_charges_usd": WINTER_NBC_USD,
        "summer_non_bypassable_charges_usd": SUMMER_NBC_USD,
        "fixed_recovery_and_tax_usd": WINTER_FRC_AND_TAX_USD,
        "summer_fixed_recovery_and_tax_usd": SUMMER_FRC_AND_TAX_USD,
        "summer_on_peak_gross": float(BILL_VERIFIED_RATES["summer_on_peak_gross"]),
        "summer_mid_peak_gross": float(BILL_VERIFIED_RATES["summer_mid_peak_gross"]),
        "summer_off_peak_gross": float(BILL_VERIFIED_RATES["summer_off_peak_gross"]),
        "winter_mid_peak_gross": float(BILL_VERIFIED_RATES["winter_mid_peak_gross"]),
        "winter_off_peak_gross": float(BILL_VERIFIED_RATES["winter_off_peak_gross"]),
        "winter_super_off_peak_gross": float(BILL_VERIFIED_RATES["winter_super_off_peak_gross"]),
    },
    PLAN_TOU_D_4_9PM: {
        "display_name": "SCE TOU-D-4-9PM (Bundled)",
        "peak_start_hour": 16,
        "peak_end_hour": 21,
        "has_baseline_credit": True,
        "daily_basic_charge_usd": DAILY_BASIC_CHARGE_USD,
        "summer_sep_credit_day_usd": SUMMER_SEP_CREDIT_DAY_USD,
        "baseline_credit_usd": WINTER_BASELINE_CREDIT_USD,
        "summer_baseline_credit_usd": SUMMER_BASELINE_CREDIT_USD,
        "non_bypassable_charges_usd": WINTER_NBC_USD,
        "summer_non_bypassable_charges_usd": SUMMER_NBC_USD,
        "fixed_recovery_and_tax_usd": WINTER_FRC_AND_TAX_USD,
        "summer_fixed_recovery_and_tax_usd": SUMMER_FRC_AND_TAX_USD,
        "summer_on_peak_gross": 0.59412,
        "summer_mid_peak_gross": 0.45184,
        "summer_off_peak_gross": 0.33418,
        "winter_mid_peak_gross": 0.50842,
        "winter_off_peak_gross": 0.36215,
        "winter_super_off_peak_gross": 0.32108,
    },
    PLAN_TOU_D_PRIME: {
        "display_name": "SCE TOU-D-PRIME (Bundled)",
        "peak_start_hour": 16,
        "peak_end_hour": 21,
        "has_baseline_credit": False,
        "daily_basic_charge_usd": DAILY_BASIC_CHARGE_USD,
        "summer_sep_credit_day_usd": SUMMER_SEP_CREDIT_DAY_USD,
        "baseline_credit_usd": 0.0,
        "summer_baseline_credit_usd": 0.0,
        "non_bypassable_charges_usd": WINTER_NBC_USD,
        "summer_non_bypassable_charges_usd": SUMMER_NBC_USD,
        "fixed_recovery_and_tax_usd": WINTER_FRC_AND_TAX_USD,
        "summer_fixed_recovery_and_tax_usd": SUMMER_FRC_AND_TAX_USD,
        "summer_on_peak_gross": 0.61248,
        "summer_mid_peak_gross": 0.39814,
        "summer_off_peak_gross": 0.26412,
        "winter_mid_peak_gross": 0.45190,
        "winter_off_peak_gross": 0.30145,
        "winter_super_off_peak_gross": 0.24892,
    },
}

# NEM 3.0 (Net Billing Tariff / ACC avoided-cost export credits, $/kWh)
NEM3_ACC_EXPORT_RATES: dict[str, float] = {
    "summer_on_peak": 0.58420,
    "summer_mid_peak": 0.18250,
    "summer_off_peak": 0.05480,
    "winter_mid_peak": 0.14120,
    "winter_off_peak": 0.06840,
    "winter_super_off_peak": 0.04120,
}

# HTML section markers on sce.com TOU overview page
_PLAN_HTML_MARKERS: dict[str, tuple[str, ...]] = {
    PLAN_TOU_D_5_8PM: ("accordionContainerBody67835", "TOU-D 5 PM to 8 PM", "TOU-D-5-8PM"),
    PLAN_TOU_D_4_9PM: ("TOU-D 4 PM to 9 PM", "TOU-D-4-9PM"),
    PLAN_TOU_D_PRIME: ("TOU-D-PRIME", "TOU-D Prime"),
}


def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> date:
    """Return the n-th (1-based) occurrence of weekday (0=Mon..6=Sun) in month."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (n - 1))


def _last_weekday_of_month(year: int, month: int, weekday: int) -> date:
    """Return the last occurrence of weekday (0=Mon..6=Sun) in month."""
    next_first = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    last_day = next_first - timedelta(days=1)
    offset = (last_day.weekday() - weekday) % 7
    return last_day - timedelta(days=offset)


def _observe_sunday_on_monday(d: date) -> date:
    """Per SCE tariff rule, holidays falling on Sunday are observed on Monday; Saturday stays Saturday."""
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def get_sce_holidays(year: int) -> set[date]:
    """Return all SCE-recognized TOU holidays observed within the given calendar year.

    Recognized holidays:
    - New Year's Day (Jan 1)
    - Presidents' Day / Washington's Birthday (3rd Monday in February)
    - Memorial Day (Last Monday in May)
    - Independence Day (Jul 4)
    - Labor Day (1st Monday in September)
    - Veterans Day (Nov 11)
    - Thanksgiving Day (4th Thursday in November)
    - Christmas Day (Dec 25)
    """
    holidays = {
        _observe_sunday_on_monday(date(year, 1, 1)),
        _nth_weekday_of_month(year, 2, 0, 3),
        _last_weekday_of_month(year, 5, 0),
        _observe_sunday_on_monday(date(year, 7, 4)),
        _nth_weekday_of_month(year, 9, 0, 1),
        _observe_sunday_on_monday(date(year, 11, 11)),
        _nth_weekday_of_month(year, 11, 3, 4),
        _observe_sunday_on_monday(date(year, 12, 25)),
    }
    return {h for h in holidays if h.year == year}


def is_sce_holiday(d: date) -> bool:
    """Return True if date d is an SCE-observed TOU holiday."""
    return d in get_sce_holidays(d.year)


def get_region_baseline_allowance(region: int) -> dict[str, float]:
    """Return daily baseline kWh allowance (summer/winter) for SCE baseline region 5..16."""
    if region < MIN_REGION or region > MAX_REGION:
        raise ValueError(f"Unsupported SCE baseline region {region}; expected {MIN_REGION}..{MAX_REGION}")
    return dict(REGION_BASELINE_ALLOWANCES[region])


def _strip_html(raw_html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&cent;", "¢")
        .replace("&#162;", "¢")
        .replace("&amp;", "&")
    )
    return re.sub(r"\s+", " ", text).strip()


def _extract_cents(section: str, label: str) -> float | None:
    pattern = rf"(?<!Super-){label}\s*:?\s*(\d+(?:\.\d+)?)\s*¢"
    match = re.search(pattern, section, re.IGNORECASE)
    if match:
        return round(float(match.group(1)) / 100.0, 4)
    return None


def build_tariff_table(
    rate_plan: str = DEFAULT_RATE_PLAN,
    region: int = DEFAULT_REGION,
    nem_tier: str = DEFAULT_NEM_TIER,
) -> dict[str, Any]:
    """Build a complete 5-decimal tariff dictionary for the configured plan, region, and NEM tier."""
    if rate_plan not in SUPPORTED_RATE_PLANS:
        raise ValueError(f"Unsupported rate_plan: {rate_plan}")
    if nem_tier not in SUPPORTED_NEM_TIERS:
        raise ValueError(f"Unsupported nem_tier: {nem_tier}")

    base = dict(PLAN_TARIFFS[rate_plan])
    allowance = get_region_baseline_allowance(region)

    summer_credit = float(base["summer_baseline_credit_usd"])
    winter_credit = float(base["baseline_credit_usd"])
    summer_nbc = float(base["summer_non_bypassable_charges_usd"])
    winter_nbc = float(base["non_bypassable_charges_usd"])

    result: dict[str, Any] = {
        "status": "live",
        "rate_plan_id": rate_plan,
        "rate_plan": base["display_name"],
        "source_url": SCE_TARIFF_URL,
        "region": region,
        "nem_tier": nem_tier,
        "peak_start_hour": base["peak_start_hour"],
        "peak_end_hour": base["peak_end_hour"],
        "has_baseline_credit": base["has_baseline_credit"],
        "daily_basic_charge_usd": float(base["daily_basic_charge_usd"]),
        "summer_sep_credit_day_usd": float(base["summer_sep_credit_day_usd"]),
        "baseline_credit_usd": winter_credit,
        "summer_baseline_credit_usd": summer_credit,
        "summer_baseline_allowance_kwh_day": allowance["summer"],
        "winter_baseline_allowance_kwh_day": allowance["winter"],
        "non_bypassable_charges_usd": winter_nbc,
        "summer_non_bypassable_charges_usd": summer_nbc,
        "fixed_recovery_and_tax_usd": float(base["fixed_recovery_and_tax_usd"]),
        "summer_fixed_recovery_and_tax_usd": float(base["summer_fixed_recovery_and_tax_usd"]),
        "drift_detected": False,
        "drift_details": {},
    }

    period_specs = (
        ("summer_on_peak", True),
        ("summer_mid_peak", True),
        ("summer_off_peak", True),
        ("winter_mid_peak", False),
        ("winter_off_peak", False),
        ("winter_super_off_peak", False),
    )

    for key, is_summer in period_specs:
        gross = round(float(base[f"{key}_gross"]), 5)
        credit = summer_credit if is_summer else winter_credit
        nbc = summer_nbc if is_summer else winter_nbc
        result[f"{key}_gross"] = gross
        result[key] = round(gross - credit, 5)
        if nem_tier == NEM_TIER_2:
            result[f"{key}_export"] = round(gross - nbc, 5)
        elif nem_tier == NEM_TIER_3:
            result[f"{key}_export"] = round(NEM3_ACC_EXPORT_RATES[key], 5)
        else:
            result[f"{key}_export"] = 0.0

    if rate_plan == PLAN_TOU_D_5_8PM and region == DEFAULT_REGION and nem_tier == NEM_TIER_2:
        for k in (
            "schedule_d_summer_tier1_net",
            "schedule_d_summer_tier2_gross",
            "schedule_d_winter_tier1_net",
            "schedule_d_winter_tier2_gross",
        ):
            result[k] = BILL_VERIFIED_RATES[k]

    return result


def parse_sce_html(
    html: str,
    rate_plan: str = DEFAULT_RATE_PLAN,
    region: int = DEFAULT_REGION,
    nem_tier: str = DEFAULT_NEM_TIER,
) -> dict[str, Any]:
    """Parse sce.com TOU overview HTML and detect drift against the 2026 summary baseline.

    Matches fetch_sce_tou_rates.py's parsing and delta-adjustment algorithm verbatim for TOU-D-5-8PM.
    """
    markers = _PLAN_HTML_MARKERS.get(rate_plan, ())
    idx = -1
    for marker in markers:
        idx = html.find(marker)
        if idx != -1:
            break
    if idx == -1:
        raise ValueError(f"Could not locate {rate_plan} section on SCE page")

    text = _strip_html(html[idx : idx + 20000])

    summer_idx = text.find("June - September")
    winter_idx = text.find("October - May")
    if summer_idx == -1 or winter_idx == -1:
        raise ValueError("Could not locate June-September / October-May sections")

    summer_text = text[summer_idx:winter_idx]
    winter_text = text[winter_idx : winter_idx + 2500]

    wknd_idx = summer_text.find("Weekend")
    summer_weekday_text = summer_text[:wknd_idx] if wknd_idx != -1 else summer_text
    summer_weekend_text = summer_text[wknd_idx:] if wknd_idx != -1 else summer_text

    swd_parts = summer_weekday_text.split("After Baseline Credit")
    swk_parts = summer_weekend_text.split("After Baseline Credit")
    win_parts = winter_text.split("After Baseline Credit")

    web_rates = {
        "summer_off_peak_gross": _extract_cents(swd_parts[0], "Off-Peak"),
        "summer_on_peak_gross": _extract_cents(swd_parts[0], "On-Peak"),
        "summer_mid_peak_gross": _extract_cents(swk_parts[0], "Mid-Peak"),
        "winter_off_peak_gross": _extract_cents(win_parts[0], "Off-Peak"),
        "winter_super_off_peak_gross": _extract_cents(win_parts[0], "Super-Off-Peak"),
        "winter_mid_peak_gross": _extract_cents(win_parts[0], "Mid-Peak"),
    }

    if any(v is None or not (0.05 <= v <= 2.50) for v in web_rates.values()):
        raise ValueError(f"Parsed rates failed validation: {web_rates}")

    result = build_tariff_table(rate_plan=rate_plan, region=region, nem_tier=nem_tier)
    result["last_fetched"] = datetime.now(timezone.utc).isoformat()
    result["web_summary_rates"] = dict(web_rates)

    baseline = SCE_WEB_SUMMARY_BASELINE[rate_plan]
    drift_details: dict[str, dict[str, float]] = {}

    for key, web_val in web_rates.items():
        assert web_val is not None
        base_web = baseline[key]
        delta = round(float(web_val) - base_web, 4)
        if abs(delta) >= 0.005:
            is_summer = key.startswith("summer_")
            nbc = (
                float(result["summer_non_bypassable_charges_usd"])
                if is_summer
                else float(result["non_bypassable_charges_usd"])
            )
            credit = (
                float(result["summer_baseline_credit_usd"])
                if is_summer
                else float(result["baseline_credit_usd"])
            )
            new_gross = round(float(result[key]) + delta, 5)
            result[key] = new_gross
            period_key = key.replace("_gross", "")
            result[period_key] = round(new_gross - credit, 5)
            if nem_tier == NEM_TIER_2:
                result[f"{period_key}_export"] = round(new_gross - nbc, 5)
            elif nem_tier == NEM_TIER_3:
                result[f"{period_key}_export"] = round(NEM3_ACC_EXPORT_RATES[period_key], 5)
            else:
                result[f"{period_key}_export"] = 0.0
            drift_details[key] = {
                "baseline_web": base_web,
                "live_web": float(web_val),
                "delta": delta,
                "adjusted_gross": new_gross,
            }

    result["drift_detected"] = bool(drift_details)
    result["drift_details"] = drift_details
    if drift_details:
        result["status"] = "drift_detected"
    return result


async def async_fetch_sce_tariff(
    session: aiohttp.ClientSession,
    rate_plan: str = DEFAULT_RATE_PLAN,
    region: int = DEFAULT_REGION,
    nem_tier: str = DEFAULT_NEM_TIER,
    url: str = SCE_TARIFF_URL,
) -> dict[str, Any]:
    """Fetch sce.com TOU overview page asynchronously with graceful verified fallback."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml",
    }
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with session.get(url, headers=headers, timeout=timeout) as resp:
            if resp.status != 200:
                raise ValueError(f"HTTP {resp.status} from SCE tariff page")
            html = await resp.text(encoding="utf-8", errors="ignore")
        return parse_sce_html(html, rate_plan=rate_plan, region=region, nem_tier=nem_tier)
    except Exception as exc:
        fallback = build_tariff_table(rate_plan=rate_plan, region=region, nem_tier=nem_tier)
        fallback["status"] = "fallback"
        fallback["last_fetched"] = datetime.now(timezone.utc).isoformat()
        fallback["fetch_error"] = str(exc)
        return fallback


@dataclass(frozen=True)
class TouPeriodEvaluation:
    """Resolved SCE TOU state for a single timestamp."""

    timestamp: datetime
    rate_plan: str
    region: int
    nem_tier: str
    season: str
    period: str
    period_key: str
    window_label: str
    is_weekend: bool
    is_holiday: bool
    is_peak: bool
    is_peak_window: bool
    gross_rate: float
    after_baseline_credit_rate: float
    export_credit_rate: float
    baseline_credit_rate: float
    daily_baseline_allowance_kwh: float
    non_bypassable_charges_rate: float
    fixed_recovery_and_tax_rate: float
    daily_base_charge: float
    summer_sep_credit_day: float


def _format_hour(hour: int) -> str:
    if hour == 0:
        return "12am"
    if hour < 12:
        return f"{hour}am"
    if hour == 12:
        return "12pm"
    return f"{hour - 12}pm"


def evaluate_tou_timestamp(
    dt: datetime,
    tariff: dict[str, Any],
    *,
    honor_holidays: bool = True,
) -> TouPeriodEvaluation:
    """Evaluate exact SCE TOU period and 5-decimal rates for a localized datetime."""
    rate_plan = str(tariff["rate_plan_id"])
    region = int(tariff["region"])
    nem_tier = str(tariff["nem_tier"])
    peak_start = int(tariff["peak_start_hour"])
    peak_end = int(tariff["peak_end_hour"])

    is_summer = dt.month in SUMMER_MONTHS
    season = SEASON_SUMMER if is_summer else SEASON_WINTER
    is_weekend = dt.weekday() >= 5
    holiday = honor_holidays and is_sce_holiday(dt.date())
    is_weekday_schedule = (not is_weekend) and (not holiday)
    h = dt.hour

    peak_span = f"{_format_hour(peak_start)}-{_format_hour(peak_end)}"

    if is_summer:
        if peak_start <= h < peak_end:
            if is_weekday_schedule:
                period = PERIOD_ON_PEAK
                period_key = "summer_on_peak"
                window_label = f"{peak_span} Weekday"
            else:
                period = PERIOD_MID_PEAK
                period_key = "summer_mid_peak"
                window_label = f"{peak_span} {'Holiday' if holiday else 'Weekend'}"
        else:
            period = PERIOD_OFF_PEAK
            period_key = "summer_off_peak"
            window_label = f"{_format_hour(peak_end)}-{_format_hour(peak_start)}"
    else:
        if peak_start <= h < peak_end:
            period = PERIOD_MID_PEAK
            period_key = "winter_mid_peak"
            window_label = peak_span
        elif 8 <= h < peak_start:
            period = PERIOD_SUPER_OFF_PEAK
            period_key = "winter_super_off_peak"
            window_label = f"8am-{_format_hour(peak_start)}"
        else:
            period = PERIOD_OFF_PEAK
            period_key = "winter_off_peak"
            window_label = f"{_format_hour(peak_end)}-8am"

    gross_rate = float(tariff[f"{period_key}_gross"])
    after_credit_rate = float(tariff[period_key])
    export_rate = float(tariff[f"{period_key}_export"])
    baseline_credit = float(
        tariff["summer_baseline_credit_usd"] if is_summer else tariff["baseline_credit_usd"]
    )
    daily_allowance = float(
        tariff["summer_baseline_allowance_kwh_day"]
        if is_summer
        else tariff["winter_baseline_allowance_kwh_day"]
    )
    nbc = float(
        tariff["summer_non_bypassable_charges_usd"]
        if is_summer
        else tariff["non_bypassable_charges_usd"]
    )
    frc_tax = float(
        tariff["summer_fixed_recovery_and_tax_usd"]
        if is_summer
        else tariff["fixed_recovery_and_tax_usd"]
    )

    return TouPeriodEvaluation(
        timestamp=dt,
        rate_plan=rate_plan,
        region=region,
        nem_tier=nem_tier,
        season=season,
        period=period,
        period_key=period_key,
        window_label=window_label,
        is_weekend=is_weekend,
        is_holiday=holiday,
        is_peak=(period == PERIOD_ON_PEAK),
        is_peak_window=(peak_start <= h < peak_end),
        gross_rate=gross_rate,
        after_baseline_credit_rate=after_credit_rate,
        export_credit_rate=export_rate,
        baseline_credit_rate=baseline_credit,
        daily_baseline_allowance_kwh=daily_allowance,
        non_bypassable_charges_rate=nbc,
        fixed_recovery_and_tax_rate=frc_tax,
        daily_base_charge=float(tariff["daily_basic_charge_usd"]),
        summer_sep_credit_day=float(tariff["summer_sep_credit_day_usd"]),
    )


def next_rate_change(
    dt: datetime,
    tariff: dict[str, Any],
    *,
    honor_holidays: bool = True,
) -> tuple[datetime, TouPeriodEvaluation]:
    """Return the next timestamp and evaluation where period or gross rate changes."""
    current = evaluate_tou_timestamp(dt, tariff, honor_holidays=honor_holidays)
    probe = dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    for _ in range(168):
        cand = evaluate_tou_timestamp(probe, tariff, honor_holidays=honor_holidays)
        if cand.period != current.period or cand.gross_rate != current.gross_rate:
            return probe, cand
        probe += timedelta(hours=1)
    return probe, evaluate_tou_timestamp(probe, tariff, honor_holidays=honor_holidays)


@dataclass
class BillingCycleSummary:
    """Billing-cycle cost and projection summary."""

    cycle_start: date
    cycle_end: date
    days_elapsed: int
    days_total: int
    import_kwh: float
    export_kwh: float
    net_kwh: float
    energy_cost_usd: float
    base_charges_usd: float
    baseline_credit_usd: float
    nbc_charges_usd: float
    net_cost_usd: float
    projected_bill_usd: float
    projected_net_kwh: float
    extra: dict[str, Any] = field(default_factory=dict)


def compute_billing_cycle_window(today: date, billing_cycle_day: int) -> tuple[date, date]:
    """Compute [cycle_start, cycle_end) dates for a given billing_cycle_day (1..28)."""
    if not 1 <= billing_cycle_day <= 28:
        raise ValueError(f"billing_cycle_day must be 1..28, got {billing_cycle_day}")

    if today.day >= billing_cycle_day:
        cycle_start = date(today.year, today.month, billing_cycle_day)
        if today.month == 12:
            cycle_end = date(today.year + 1, 1, billing_cycle_day)
        else:
            cycle_end = date(today.year, today.month + 1, billing_cycle_day)
    else:
        cycle_end = date(today.year, today.month, billing_cycle_day)
        if today.month == 1:
            cycle_start = date(today.year - 1, 12, billing_cycle_day)
        else:
            cycle_start = date(today.year, today.month - 1, billing_cycle_day)

    return cycle_start, cycle_end


def estimate_billing_cycle_cost(
    today: date,
    billing_cycle_day: int,
    tariff: dict[str, Any],
    import_kwh: float,
    export_kwh: float,
    tracked_energy_cost_usd: float | None = None,
    current_eval: TouPeriodEvaluation | None = None,
) -> BillingCycleSummary:
    """Compute current billing-cycle net cost and full-cycle projected bill."""
    cycle_start, cycle_end = compute_billing_cycle_window(today, billing_cycle_day)
    days_total = max(1, (cycle_end - cycle_start).days)
    days_elapsed = max(1, min(days_total, (today - cycle_start).days + 1))

    summer_days = 0
    winter_days = 0
    baseline_alloc_kwh = 0.0
    max_baseline_credit_usd = 0.0
    nbc_rate_sum = 0.0

    summer_alloc = float(tariff["summer_baseline_allowance_kwh_day"])
    winter_alloc = float(tariff["winter_baseline_allowance_kwh_day"])
    summer_cred = float(tariff["summer_baseline_credit_usd"])
    winter_cred = float(tariff["baseline_credit_usd"])
    summer_nbc = float(tariff["summer_non_bypassable_charges_usd"])
    winter_nbc = float(tariff["non_bypassable_charges_usd"])

    cur_d = cycle_start
    for _ in range(days_elapsed):
        is_summer = cur_d.month in SUMMER_MONTHS
        if is_summer:
            summer_days += 1
            day_alloc = summer_alloc
            day_cred = summer_cred
            nbc_rate_sum += summer_nbc
        else:
            winter_days += 1
            day_alloc = winter_alloc
            day_cred = winter_cred
            nbc_rate_sum += winter_nbc
        baseline_alloc_kwh += day_alloc
        max_baseline_credit_usd += day_alloc * day_cred
        cur_d += timedelta(days=1)

    daily_basic = float(tariff["daily_basic_charge_usd"])
    sep_credit_day = float(tariff["summer_sep_credit_day_usd"])
    base_charges_usd = round(days_elapsed * daily_basic + summer_days * sep_credit_day, 2)

    imp = max(0.0, float(import_kwh))
    exp = max(0.0, float(export_kwh))
    net_kwh = round(imp - exp, 2)

    if not tariff.get("has_baseline_credit", True) or net_kwh <= 0.0 or baseline_alloc_kwh <= 0.0:
        baseline_credit_usd = 0.0
    elif net_kwh >= baseline_alloc_kwh:
        baseline_credit_usd = round(-max_baseline_credit_usd, 2)
    else:
        baseline_credit_usd = round(-max_baseline_credit_usd * (net_kwh / baseline_alloc_kwh), 2)

    weighted_nbc_rate = nbc_rate_sum / days_elapsed
    nbc_charges_usd = round(
        imp * weighted_nbc_rate + max(0.0, net_kwh) * STATE_TAX_USD_PER_KWH, 2
    )

    if tracked_energy_cost_usd is not None:
        energy_cost_usd = round(tracked_energy_cost_usd, 2)
    else:
        if current_eval is not None:
            imp_rate = current_eval.gross_rate
            exp_rate = current_eval.export_credit_rate
        elif winter_days >= summer_days:
            imp_rate = float(tariff["winter_off_peak_gross"])
            exp_rate = float(tariff["winter_super_off_peak_export"])
        else:
            imp_rate = float(tariff["summer_off_peak_gross"])
            exp_rate = float(tariff["summer_off_peak_export"])
        energy_cost_usd = round(imp * imp_rate - exp * exp_rate, 2)

    net_cost_usd = round(
        energy_cost_usd + base_charges_usd + baseline_credit_usd + nbc_charges_usd, 2
    )

    # Project full cycle by scaling variable energy & NBC/baseline while computing exact full-cycle fixed days
    full_summer_days = 0
    full_d = cycle_start
    for _ in range(days_total):
        if full_d.month in SUMMER_MONTHS:
            full_summer_days += 1
        full_d += timedelta(days=1)

    full_base_charges = days_total * daily_basic + full_summer_days * sep_credit_day
    scale = days_total / days_elapsed
    projected_variable = (energy_cost_usd + baseline_credit_usd + nbc_charges_usd) * scale
    projected_bill_usd = round(full_base_charges + projected_variable, 2)
    projected_net_kwh = round(net_kwh * scale, 2)

    return BillingCycleSummary(
        cycle_start=cycle_start,
        cycle_end=cycle_end,
        days_elapsed=days_elapsed,
        days_total=days_total,
        import_kwh=round(imp, 2),
        export_kwh=round(exp, 2),
        net_kwh=net_kwh,
        energy_cost_usd=energy_cost_usd,
        base_charges_usd=base_charges_usd,
        baseline_credit_usd=baseline_credit_usd,
        nbc_charges_usd=nbc_charges_usd,
        net_cost_usd=net_cost_usd,
        projected_bill_usd=projected_bill_usd,
        projected_net_kwh=projected_net_kwh,
        extra={
            "baseline_alloc_kwh": round(baseline_alloc_kwh, 2),
            "max_baseline_credit_usd": round(max_baseline_credit_usd, 2),
            "weighted_nbc_rate": round(weighted_nbc_rate, 5),
        },
    )
