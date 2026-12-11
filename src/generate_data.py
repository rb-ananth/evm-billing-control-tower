"""Generate synthetic 24-month public-sector construction EVM and RA billing data."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

PROJECTS_SPEC = [
    (
        "PRJ-01",
        "NH-48 Six-Laning Corridor",
        "Highways",
        "Maharashtra",
        420.0,
        "NHAI",
        "A. Deshmukh",
        1,
    ),
    (
        "PRJ-02",
        "Metro Line-4 Elevated Viaduct",
        "Urban Transit",
        "Maharashtra",
        680.0,
        "MMRDA",
        "R. Kulkarni",
        2,
    ),
    (
        "PRJ-03",
        "Cauvery Bulk Water Transmission",
        "Water Supply",
        "Karnataka",
        310.0,
        "AMRUT 2.0",
        "S. Nair",
        3,
    ),
    (
        "PRJ-04",
        "Smart City Stormwater Spine",
        "Stormwater & Drainage",
        "Tamil Nadu",
        195.0,
        "Smart Cities Mission",
        "K. Sundaram",
        4,
    ),
    (
        "PRJ-05",
        "District Super-Specialty Hospital",
        "Healthcare Infra",
        "Gujarat",
        240.0,
        "State Health Mission",
        "P. Patel",
        5,
    ),
    (
        "PRJ-06",
        "Sabarmati Riverfront Embankment",
        "Irrigation & Flood",
        "Gujarat",
        285.0,
        "State Water Board",
        "M. Shah",
        6,
    ),
    (
        "PRJ-07",
        "Jaipur Ring Road ROB Package-2",
        "Rail Overbridges",
        "Rajasthan",
        215.0,
        "Ministry of Railways",
        "V. Rathore",
        1,
    ),
    (
        "PRJ-08",
        "Kanpur Trunk Sewer & STP Civil",
        "Water Supply",
        "Uttar Pradesh",
        360.0,
        "Namami Gange",
        "N. Verma",
        2,
    ),
    (
        "PRJ-09",
        "Chennai Port Freight Access Road",
        "Highways",
        "Tamil Nadu",
        390.0,
        "NHAI",
        "D. Krishnan",
        3,
    ),
    (
        "PRJ-10",
        "Bengaluru Peripheral Grid Substation",
        "Power Infra",
        "Karnataka",
        175.0,
        "KPTCL",
        "H. Gowda",
        4,
    ),
    (
        "PRJ-11",
        "Lucknow Arterial Flyover & Slip",
        "Urban Transit",
        "Uttar Pradesh",
        330.0,
        "State PWD",
        "R. Tiwari",
        5,
    ),
    (
        "PRJ-12",
        "Pune Ring Road Tunnel Approach",
        "Highways",
        "Maharashtra",
        510.0,
        "MSRDC",
        "S. Joshi",
        6,
    ),
]

CONTRACTORS_SPEC = [
    ("CTR-01", "Apex Civil Infra Ltd", "Tier-1", "Maharashtra", 24, "Low"),
    ("CTR-02", "Deccan Earthworks & Roads", "Tier-1", "Telangana", 18, "High - Schedule & Billing"),
    (
        "CTR-03",
        "Horizon Bridges & Structures",
        "Tier-2",
        "Karnataka",
        14,
        "High - Cost & Payment Lag",
    ),
    (
        "CTR-04",
        "Kaveri Urban Utilities Pvt Ltd",
        "Tier-2",
        "Tamil Nadu",
        12,
        "Medium - Over-Billing",
    ),
    (
        "CTR-05",
        "Vindhya Infrastructure Corp",
        "Tier-2",
        "Uttar Pradesh",
        11,
        "Critical - Multi-Risk",
    ),
    ("CTR-06", "Sahyadri Buildcon Pvt Ltd", "Tier-1", "Gujarat", 21, "Low"),
]

# Contractor anomaly profiles: (spi_factor, cpi_factor, claim_overbill_range, pay_days_range)
CONTRACTOR_PROFILES: dict[int, tuple[float, float, tuple[float, float], tuple[int, int]]] = {
    1: (1.02, 1.01, (1.00, 1.03), (24, 34)),  # Healthy benchmark
    2: (0.78, 0.96, (1.14, 1.24), (32, 42)),  # Delayed (SPI < 0.85) + Over-billing (> 10%)
    3: (0.95, 0.83, (1.01, 1.04), (50, 66)),  # Cost overrun (CPI < 0.90) + Payment delay (> 45d)
    4: (0.96, 0.97, (1.15, 1.22), (28, 39)),  # Over-billing / front-loading (> 10%)
    5: (0.75, 0.80, (1.18, 1.28), (49, 68)),  # Multi-breach: SPI < 0.85, CPI < 0.90, Overbill, >45d
    6: (1.01, 1.02, (1.00, 1.02), (22, 32)),  # Healthy benchmark
}

WORK_CATEGORIES_SPEC = [
    ("CAT-01", "Site Clearing & Earthwork", "CUM", "Earthworks", 450.0, 0.12, "early"),
    ("CAT-02", "Plain & Reinforced Concrete (RCC)", "CUM", "Structural", 7800.0, 0.24, "mid"),
    ("CAT-03", "Structural Steel & Reinforcement", "MT", "Structural", 74000.0, 0.16, "mid"),
    ("CAT-04", "Bituminous Pavement & Wearing Coat", "SQM", "Pavement", 1650.0, 0.14, "mid_late"),
    ("CAT-05", "Stormwater & Subsurface Drainage", "RM", "Hydraulics", 4200.0, 0.10, "early_mid"),
    ("CAT-06", "Culverts, Piers & Retaining Walls", "CUM", "Structural", 9200.0, 0.11, "mid"),
    ("CAT-07", "MEP, Lighting & Utility Shifting", "LS", "Utilities", 125000.0, 0.08, "late"),
    ("CAT-08", "Finishing & Road Safety Furniture", "KM", "Finishing", 185000.0, 0.05, "late"),
]


def _phase_weights(n_months: int, phase_type: str) -> np.ndarray:
    """Return normalized 24-month S-curve distribution weights for a work phase."""
    t = np.linspace(0.0, 1.0, n_months)
    centers = {
        "early": 0.24,
        "early_mid": 0.36,
        "mid": 0.50,
        "mid_late": 0.66,
        "late": 0.80,
    }
    spreads = {
        "early": 0.16,
        "early_mid": 0.18,
        "mid": 0.20,
        "mid_late": 0.18,
        "late": 0.15,
    }
    mu = centers[phase_type]
    sigma = spreads[phase_type]
    raw = np.exp(-0.5 * ((t - mu) / sigma) ** 2) + 0.05
    return raw / raw.sum()


def _build_month_dates(
    start_year: int = 2024, start_month: int = 1, n_months: int = 24
) -> list[date]:
    """Generate consecutive first-of-month dates."""
    dates: list[date] = []
    year, month = start_year, start_month
    for _ in range(n_months):
        dates.append(date(year, month, 1))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return dates


def generate_datasets(output_dir: Path, seed: int = 42) -> dict[str, pd.DataFrame]:
    """Generate all star-schema dimension and fact tables and export CSVs."""
    rng = np.random.default_rng(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    month_dates = _build_month_dates(2024, 1, 24)

    # 1. dim_project (contract_value stored in INR Lakhs for intuitive civil infra scale)
    dim_project = pd.DataFrame(
        [
            {
                "project_id": idx,
                "project_code": code,
                "project_name": name,
                "sector": sector,
                "state_region": region,
                "contract_value": round(val_cr * 100.0, 2),  # INR Lakhs (1 Cr = 100 Lakhs)
                "start_date": month_dates[0],
                "planned_end_date": date(2025, 12, 31),
                "funding_agency": agency,
                "project_manager": pm,
            }
            for idx, (code, name, sector, region, val_cr, agency, pm, _) in enumerate(
                PROJECTS_SPEC, start=1
            )
        ]
    )

    # 2. dim_contractor
    dim_contractor = pd.DataFrame(
        [
            {
                "contractor_id": idx,
                "contractor_code": code,
                "contractor_name": name,
                "tier_grade": tier,
                "registration_state": state,
                "years_experience": exp,
                "risk_profile": risk,
            }
            for idx, (code, name, tier, state, exp, risk) in enumerate(CONTRACTORS_SPEC, start=1)
        ]
    )

    # 3. dim_work_category
    dim_work_category = pd.DataFrame(
        [
            {
                "category_id": idx,
                "category_code": code,
                "category_name": name,
                "unit_of_measure": uom,
                "discipline": disc,
            }
            for idx, (code, name, uom, disc, _, _, _) in enumerate(WORK_CATEGORIES_SPEC, start=1)
        ]
    )

    # 4. dim_date
    dim_date_rows = []
    for d in month_dates:
        date_id = int(d.strftime("%Y%m%d"))
        fy_start = d.year if d.month >= 4 else d.year - 1
        dim_date_rows.append(
            {
                "date_id": date_id,
                "month_date": d,
                "year_num": d.year,
                "quarter_num": (d.month - 1) // 3 + 1,
                "month_num": d.month,
                "month_label": d.strftime("%b %Y"),
                "fiscal_year": f"FY{fy_start}-{str(fy_start + 1)[-2:]}",
            }
        )
    dim_date = pd.DataFrame(dim_date_rows)

    # 5-7. Facts: fact_baseline_plan, fact_physical_progress, fact_ra_billing
    baseline_rows: list[dict] = []
    progress_rows: list[dict] = []
    billing_rows: list[dict] = []

    baseline_id = 1
    progress_id = 1
    bill_id = 1

    phase_curves = {
        idx: _phase_weights(len(month_dates), phase_type)
        for idx, (_, _, _, _, _, _, phase_type) in enumerate(WORK_CATEGORIES_SPEC, start=1)
    }

    for proj_idx, (p_code, _, _, _, val_cr, _, _, contractor_id) in enumerate(
        PROJECTS_SPEC, start=1
    ):
        # Convert contract value to INR Lakhs to keep unit rates & amounts consistent
        project_bac_lakhs = val_cr * 100.0
        spi_base, cpi_base, overbill_rng, pay_days_rng = CONTRACTOR_PROFILES[contractor_id]

        # Slight project-level variance while staying faithful to contractor anomaly profile
        proj_spi = spi_base * rng.uniform(0.97, 1.03)
        proj_cpi = cpi_base * rng.uniform(0.97, 1.03)

        for cat_idx, (_, _, _, _, base_rate_inr, cat_share, _) in enumerate(
            WORK_CATEGORIES_SPEC, start=1
        ):
            # Convert BOQ unit rate to INR Lakhs/unit for clean financial reconciliation
            boq_rate_lakhs = round((base_rate_inr * rng.uniform(0.94, 1.06)) / 100000.0, 5)
            cat_budget_lakhs = project_bac_lakhs * cat_share
            total_planned_qty = round(cat_budget_lakhs / boq_rate_lakhs, 2)
            weights = phase_curves[cat_idx]

            # Split planned quantities cleanly so sum equals total_planned_qty
            monthly_planned_qtys = np.round(total_planned_qty * weights, 3)
            monthly_planned_qtys[-1] = max(
                0.0, round(total_planned_qty - monthly_planned_qtys[:-1].sum(), 3)
            )
            exact_total_qty = float(monthly_planned_qtys.sum())

            cum_actual_qty = 0.0
            for m_idx, d in enumerate(month_dates):
                date_id = int(d.strftime("%Y%m%d"))
                p_qty = float(monthly_planned_qtys[m_idx])
                p_val = round(p_qty * boq_rate_lakhs, 4)

                baseline_rows.append(
                    {
                        "baseline_id": baseline_id,
                        "project_id": proj_idx,
                        "contractor_id": contractor_id,
                        "category_id": cat_idx,
                        "date_id": date_id,
                        "month_date": d,
                        "boq_unit_rate": boq_rate_lakhs,
                        "planned_qty": p_qty,
                        "planned_value": p_val,
                    }
                )
                baseline_id += 1

                # Physical progress execution with realistic monthly noise & cumulative <= 100% cap
                exec_factor = proj_spi * rng.uniform(0.90, 1.10)
                raw_actual_qty = round(p_qty * exec_factor, 3)
                remaining_qty = max(0.0, round(exact_total_qty - cum_actual_qty, 3))
                actual_qty = min(raw_actual_qty, remaining_qty)
                cum_actual_qty = round(cum_actual_qty + actual_qty, 3)

                earned_value = round(actual_qty * boq_rate_lakhs, 4)
                monthly_cpi = max(0.60, proj_cpi * rng.uniform(0.93, 1.07))
                actual_cost = round(earned_value / monthly_cpi, 4) if earned_value > 0 else 0.0

                inc_pct = (
                    round((actual_qty / exact_total_qty) * 100.0, 4) if exact_total_qty > 0 else 0.0
                )
                cum_pct = min(
                    100.0,
                    round((cum_actual_qty / exact_total_qty) * 100.0, 4)
                    if exact_total_qty > 0
                    else 0.0,
                )

                insp_status = (
                    "NCR Raised" if monthly_cpi < 0.85 and rng.random() < 0.25 else "Approved"
                )
                progress_rows.append(
                    {
                        "progress_id": progress_id,
                        "project_id": proj_idx,
                        "contractor_id": contractor_id,
                        "category_id": cat_idx,
                        "date_id": date_id,
                        "month_date": d,
                        "actual_qty": actual_qty,
                        "earned_value": earned_value,
                        "actual_cost": actual_cost,
                        "incremental_progress_pct": inc_pct,
                        "cumulative_progress_pct": cum_pct,
                        "inspection_status": insp_status,
                    }
                )
                progress_id += 1

                # RA Billing generation (certified <= claimed strictly enforced)
                certified_qty = actual_qty
                certified_amount = round(certified_qty * boq_rate_lakhs, 4)

                claim_mult = rng.uniform(overbill_rng[0], overbill_rng[1])
                # Slight front-loading accentuation in early-to-mid months for over-billers
                if overbill_rng[0] > 1.10 and m_idx < 14:
                    claim_mult += 0.03

                claimed_qty = max(certified_qty, round(certified_qty * claim_mult, 3))
                claimed_amount = max(certified_amount, round(claimed_qty * boq_rate_lakhs, 4))

                retention_amount = round(certified_amount * 0.05, 4)
                net_payable_amount = max(0.0, round(certified_amount - retention_amount, 4))

                pay_days = int(rng.integers(pay_days_rng[0], pay_days_rng[1] + 1))
                # Bill submitted ~5 days after month start + 30 days (end of month + 5 days)
                submitted_dt = d + timedelta(days=32)
                released_dt = submitted_dt + timedelta(days=pay_days)

                overbill_pct = (
                    ((claimed_amount - certified_amount) / certified_amount) * 100.0
                    if certified_amount > 0
                    else 0.0
                )
                if overbill_pct > 10.0:
                    bill_status = "Disputed / Part-Certified"
                elif pay_days > 45:
                    bill_status = "Paid - Delayed"
                else:
                    bill_status = "Certified & Paid"

                billing_rows.append(
                    {
                        "bill_id": bill_id,
                        "bill_number": f"RA-{p_code}-{d.strftime('%Y%m')}-C{cat_idx:02d}",
                        "project_id": proj_idx,
                        "contractor_id": contractor_id,
                        "category_id": cat_idx,
                        "date_id": date_id,
                        "month_date": d,
                        "claimed_qty": claimed_qty,
                        "claimed_amount": claimed_amount,
                        "certified_qty": certified_qty,
                        "certified_amount": certified_amount,
                        "retention_amount": retention_amount,
                        "net_payable_amount": net_payable_amount,
                        "bill_submitted_date": submitted_dt,
                        "payment_released_date": released_dt,
                        "payment_cycle_days": pay_days,
                        "bill_status": bill_status,
                    }
                )
                bill_id += 1

    datasets = {
        "dim_project": dim_project,
        "dim_contractor": dim_contractor,
        "dim_work_category": dim_work_category,
        "dim_date": dim_date,
        "fact_baseline_plan": pd.DataFrame(baseline_rows),
        "fact_ra_billing": pd.DataFrame(billing_rows),
        "fact_physical_progress": pd.DataFrame(progress_rows),
    }

    for table_name, df in datasets.items():
        df.to_csv(output_dir / f"{table_name}.csv", index=False)

    return datasets


def main() -> None:
    """CLI entry point for generating EVM and RA billing datasets."""
    project_root = Path(__file__).resolve().parent.parent
    processed_dir = project_root / "data" / "processed"
    datasets = generate_datasets(processed_dir, seed=42)
    for name, df in datasets.items():
        print(f"Exported {name}: {len(df):,} rows -> {processed_dir / f'{name}.csv'}")


if __name__ == "__main__":
    main()
