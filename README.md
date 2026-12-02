<p align="center">
  <img src="images/logo.png" alt="SCE TOU Rates & Solar Billing Logo" width="320" />
</p>

<h1 align="center">SCE Time-of-Use (TOU) Rates & Solar Billing</h1>

<p align="center">
  <a href="https://github.com/nertwork/ha-sce-tou/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/nertwork/ha-sce-tou/validate.yml?branch=main&label=HACS%20%26%20Hassfest&style=for-the-badge" alt="HACS & Hassfest" /></a>
  <a href="https://github.com/nertwork/ha-sce-tou/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/nertwork/ha-sce-tou/tests.yml?branch=main&label=pytest&style=for-the-badge" alt="Tests" /></a>
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge" alt="HACS" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg?style=for-the-badge" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=nertwork&repository=ha-sce-tou&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open a repository inside the Home Assistant Community Store." />
  </a>
</p>

A native Home Assistant HACS integration providing **5-decimal bill-verified Southern California Edison (SCE) Time-of-Use (TOU) rates**, NEM 2.0 / NEM 3.0 export credits, SCE holiday awareness, live `sce.com` tariff drift detection, and optional billing-cycle cost & projection tracking.

---

## Features

- **5-Decimal Bill-Verified Precision**: Built directly from verified 2026 SCE residential billing statements (`TOU-D-5-8PM`, `TOU-D-4-9PM`, and `TOU-D-PRIME`), including Delivery, Bundled Generation, Fixed Recovery Charge (FRC), California State Energy Surcharge (`$0.00030/kWh`), Non-Bypassable Charges (NBCs), Base Services Charge (`$0.79414/day`), and Summer Smart Energy Program (SEP) credit (`-$0.41000/day`).
- **NEM 2.0, NEM 3.0 (NBT/ACC), and Standard Support**:
  - **NEM 2.0 (`nem_2`)**: Retail TOU export credit minus seasonal Non-Bypassable Charges (`$0.00779/kWh` Summer, `$0.01164/kWh` Winter).
  - **NEM 3.0 (`nem_3`)**: Avoided-Cost Calculator (ACC) period valuation.
  - **Standard (`standard`)**: Non-solar mode (`$0.00000/kWh` export).
- **Full SCE Baseline Region Support (Regions 5–16)**: Accurate daily baseline allowances (`kWh/day`) per season and region (default Region 9: `19.3 kWh/day` Summer, `12.1 kWh/day` Winter).
- **Official SCE Holiday Calendar**: Automatically applies Weekend/Mid-Peak summer rates on SCE-observed holidays (New Year's Day, Presidents' Day, Memorial Day, Independence Day, Labor Day, Veterans Day, Thanksgiving Day, Christmas Day, including Sunday-to-Monday observance).
- **Live Tariff Drift Detection (`sce.com`)**: Polls SCE's published TOU overview every 12 hours, raises `binary_sensor.<name>_tariff_drift` if published summary rates shift by `>= $0.005/kWh`, and falls back seamlessly to verified local tables if `sce.com` is unreachable.
- **Optional Billing Cycle Reconciliation**: Bind your grid import and export `kWh` sensors to unlock `Billing Cycle Net Cost` and `Projected Bill` sensors aligned to your exact SCE billing cycle day (`1–28`).

---

## Installation

### Option 1: HACS (Recommended)

1. Click the **Open in HACS** button above, or in Home Assistant open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/nertwork/ha-sce-tou` with category **Integration**.
3. Search for **SCE Time-of-Use (TOU) Rates & Solar Billing** and install it.
4. Restart Home Assistant, then go to **Settings → Devices & Services → Add Integration → SCE Time-of-Use (TOU) Rates & Solar Billing**.

### Option 2: Manual Installation

1. Download or clone this repository.
2. Copy `custom_components/sce_tou` into your Home Assistant `/config/custom_components/sce_tou` directory.
3. Restart Home Assistant and add the integration via the UI.

---

## Configuration Options

All options are configurable during initial setup and editable anytime via **Configure (OptionsFlow)**:

| Option | Key | Default | Description |
| :--- | :--- | :--- | :--- |
| **Rate Plan** | `rate_plan` | `TOU-D-5-8PM` | `TOU-D-5-8PM`, `TOU-D-4-9PM`, or `TOU-D-PRIME` |
| **Baseline Region** | `region` | `9` | SCE Climate Baseline Region (`5`–`16`) |
| **Solar / NEM Tier** | `nem_tier` | `nem_2` | `nem_2`, `nem_3`, or `standard` |
| **Billing Cycle Day** | `billing_cycle_day` | `14` | Monthly SCE meter read day (`1`–`28`) |
| **Grid Import Sensor** | `import_sensor` | *(optional)* | Cumulative or daily `kWh` grid import entity (e.g., Rainforest Eagle / Powerwall) |
| **Grid Export Sensor** | `export_sensor` | *(optional)* | Cumulative or daily `kWh` grid export entity |

---

## Entity Reference

All entities are grouped under a single service device per config entry (`SCE <rate_plan> (Region <region>)`).

### Sensors

| Entity | Device Class / Unit | Description & Key Attributes |
| :--- | :--- | :--- |
| **Current Rate** | `USD/kWh` | Gross retail import rate (`5` decimal precision). Attributes: `after_baseline_credit_rate`, `export_credit_rate`, `baseline_credit_rate`, `non_bypassable_charges`, `fixed_recovery_and_tax`, `daily_base_charge`, `season`, `period`, `window`, `is_holiday`, `tariff_sync_status`. |
| **Current TOU Period** | — | Current active tier (`On-Peak`, `Mid-Peak`, `Off-Peak`, `Super Off-Peak`). Attributes: `window`, `is_peak`, `is_peak_window`, `is_weekend`, `is_holiday`, `rate_usd_per_kwh`, `export_rate_usd_per_kwh`. |
| **Export Credit Rate** | `USD/kWh` | Active solar export compensation rate (`nem_2`, `nem_3`, or `0.0` for `standard`). |
| **Baseline Credit Rate** | `USD/kWh` | Active baseline credit (`$0.10099/kWh` Summer / `$0.09101/kWh` Winter; `$0.00000` for `TOU-D-PRIME`). Attribute: `daily_baseline_allowance_kwh`. |
| **Daily Base Charge** | `USD/d` | Fixed Base Services Charge (`$0.79414/day`). Attributes: `summer_sep_credit_day_usd` (`-$0.41`), `effective_daily_charge_usd`. |
| **Next Rate Change** | `timestamp` | Exact timestamp of the next TOU tier/rate transition. Attributes: `next_period`, `next_window`, `next_rate_usd_per_kwh`, `minutes_until_change`. |
| **Season** | — | Active SCE tariff season (`Summer` Jun–Sep or `Winter` Oct–May). |
| **Billing Cycle Net Cost** *(conditional)* | `monetary` (`USD`) | Created when `import_sensor` or `export_sensor` is configured. Tracks cycle energy cost + base charges + baseline credit + NBCs. |
| **Projected Bill** *(conditional)* | `monetary` (`USD`) | Created when `import_sensor` or `export_sensor` is configured. Estimates end-of-cycle total bill from elapsed cycle pace. |

### Binary Sensors

| Entity | Device Class | Description |
| :--- | :--- | :--- |
| **Is Peak** | — | `on` during `On-Peak` (Summer non-holiday weekdays during peak window); `off` otherwise. |
| **Tariff Drift** | `problem` *(diagnostic)* | `on` if live `sce.com` overview rates shifted `>= $0.005/kWh` from the verified 2026 baseline. |

---

## Real-World Automation Examples

### 1. Tesla Powerwall — Force Self-Powered / Peak Discharge During On-Peak & Mid-Peak

```yaml
alias: "Energy - Powerwall Peak Arbitrage via SCE TOU"
trigger:
  - platform: state
    entity_id: sensor.sce_tou_d_5_8pm_region_9_current_tou_period
condition:
  - condition: template
    value_template: "{{ trigger.to_state.state not in ['unknown', 'unavailable'] }}"
action:
  - choose:
      - conditions:
          - condition: state
            entity_id: binary_sensor.sce_tou_d_5_8pm_region_9_is_peak
            state: "on"
        sequence:
          - action: select.select_option
            target:
              entity_id: select.home_energy_gateway_operation_mode
            data:
              option: autonomous
      - conditions:
          - condition: state
            entity_id: sensor.sce_tou_d_5_8pm_region_9_current_tou_period
            state: "Super Off-Peak"
        sequence:
          - action: select.select_option
            target:
              entity_id: select.home_energy_gateway_operation_mode
            data:
              option: self_consumption
```

### 2. Anker SOLIX Portable Power Stations — Dynamic Tariff Price Sync

```yaml
alias: "Energy - Sync Anker SOLIX TOU Tariff Price"
trigger:
  - platform: state
    entity_id: sensor.sce_tou_d_5_8pm_region_9_current_rate
condition:
  - condition: template
    value_template: "{{ is_number(states('sensor.sce_tou_d_5_8pm_region_9_current_rate')) }}"
action:
  - action: number.set_value
    target:
      entity_id:
        - number.solix_s2000_tariff_price_kwh
        - number.home_patch_panel_tariff_price_kwh
    data:
      value: "{{ states('sensor.sce_tou_d_5_8pm_region_9_current_rate') | float | round(5) }}"
```

### 3. EV Smart Charging — Charge Only in Winter Super Off-Peak or Summer Off-Peak

```yaml
alias: "EV - Enable Home Charger During Lowest SCE TOU Rate"
trigger:
  - platform: state
    entity_id: sensor.sce_tou_d_5_8pm_region_9_current_tou_period
action:
  - choose:
      - conditions:
          - condition: or
            conditions:
              - condition: state
                entity_id: sensor.sce_tou_d_5_8pm_region_9_current_tou_period
                state: "Super Off-Peak"
              - condition: and
                conditions:
                  - condition: state
                    entity_id: sensor.sce_tou_d_5_8pm_region_9_season
                    state: "Summer"
                  - condition: state
                    entity_id: sensor.sce_tou_d_5_8pm_region_9_current_tou_period
                    state: "Off-Peak"
        sequence:
          - action: switch.turn_on
            target:
              entity_id: switch.ev_wall_connector_charge_enable
    default:
      - action: switch.turn_off
        target:
          entity_id: switch.ev_wall_connector_charge_enable
```

---

## NEM 2.0 Billing Methodology (`TOU-D-5-8PM`, Region 9)

Each gross retail rate combines **Delivery + Bundled Generation + Fixed Recovery Charge (FRC) + CA State Tax (`$0.00030/kWh`) + Non-Bypassable Charges (NBCs)**:

| Season | Period | Window | Gross Import | After Baseline Credit | NEM 2.0 Export Credit |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Summer** *(Jun–Sep)* | **On-Peak** | 5 PM – 8 PM Weekdays | `$0.75028` | `$0.64929` | `$0.74249` |
| **Summer** *(Jun–Sep)* | **Mid-Peak** | 5 PM – 8 PM Weekends & Holidays | `$0.55011` | `$0.44912` | `$0.54232` |
| **Summer** *(Jun–Sep)* | **Off-Peak** | 8 PM – 5 PM Daily | `$0.35178` | `$0.25079` | `$0.34399` |
| **Winter** *(Oct–May)* | **Mid-Peak** | 5 PM – 8 PM Daily | `$0.57127` | `$0.48026` | `$0.55963` |
| **Winter** *(Oct–May)* | **Off-Peak** | 8 PM – 8 AM Daily | `$0.38833` | `$0.29732` | `$0.37669` |
| **Winter** *(Oct–May)* | **Super Off-Peak** | 8 AM – 5 PM Daily | `$0.33451` | `$0.24350` | `$0.32287` |

- **Fixed Charges**: `$0.79414/day` Base Services Charge (`-$0.41000/day` Summer SEP credit during Jun–Sep).
- **Baseline Credit**: Prorated against daily regional allowance (`19.3 kWh/day` Summer at `$0.10099/kWh`; `12.1 kWh/day` Winter at `$0.09101/kWh` in Region 9) when net cycle usage is positive.
- **NBCs & State Tax**: Applied to gross imports (`$0.00779/kWh` Summer / `$0.01164/kWh` Winter) plus `$0.00030/kWh` State Tax on positive net consumption.
