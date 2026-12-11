"""Automated SQL & EVM reconciliation validation suite."""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "evm_warehouse.duckdb"


@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    """Open read-only connection to the built DuckDB warehouse."""
    if not DB_PATH.exists():
        pytest.fail(f"Warehouse not found at {DB_PATH}. Run run_pipeline.py first.")
    conn = duckdb.connect(str(DB_PATH), read_only=True)
    yield conn
    conn.close()


def test_dimension_and_fact_counts(con: duckdb.DuckDBPyConnection) -> None:
    """Verify expected star schema scale: 12 projects, 6 contractors, 8 categories, 24 months."""
    assert con.execute("SELECT COUNT(*) FROM dim_project").fetchone()[0] == 12
    assert con.execute("SELECT COUNT(*) FROM dim_contractor").fetchone()[0] == 6
    assert con.execute("SELECT COUNT(*) FROM dim_work_category").fetchone()[0] == 8
    assert con.execute("SELECT COUNT(*) FROM dim_date").fetchone()[0] == 24
    expected_fact_rows = 12 * 8 * 24
    assert (
        con.execute("SELECT COUNT(*) FROM fact_baseline_plan").fetchone()[0] == expected_fact_rows
    )
    assert con.execute("SELECT COUNT(*) FROM fact_ra_billing").fetchone()[0] == expected_fact_rows
    assert (
        con.execute("SELECT COUNT(*) FROM fact_physical_progress").fetchone()[0]
        == expected_fact_rows
    )


def test_no_negative_budgets_quantities_or_amounts(con: duckdb.DuckDBPyConnection) -> None:
    """Ensure all financial budgets, quantities, costs, and durations are non-negative."""
    checks = [
        ("dim_project", ["contract_value"]),
        ("fact_baseline_plan", ["boq_unit_rate", "planned_qty", "planned_value"]),
        (
            "fact_ra_billing",
            [
                "claimed_qty",
                "claimed_amount",
                "certified_qty",
                "certified_amount",
                "retention_amount",
                "net_payable_amount",
                "payment_cycle_days",
            ],
        ),
        (
            "fact_physical_progress",
            [
                "actual_qty",
                "earned_value",
                "actual_cost",
                "incremental_progress_pct",
                "cumulative_progress_pct",
            ],
        ),
    ]
    for table, cols in checks:
        for col in cols:
            neg_count = con.execute(f"SELECT COUNT(*) FROM {table} WHERE {col} < 0").fetchone()[0]
            assert neg_count == 0, f"Found {neg_count} negative rows in {table}.{col}"


def test_cumulative_progress_bounds_and_monotonicity(con: duckdb.DuckDBPyConnection) -> None:
    """Verify cumulative progress stays within [0, 100]% and never decreases over time."""
    df = con.execute(
        """
        SELECT project_id, category_id, month_date, cumulative_progress_pct
        FROM fact_physical_progress
        ORDER BY project_id, category_id, month_date
        """
    ).fetchdf()

    assert (df["cumulative_progress_pct"] >= 0.0).all()
    assert (df["cumulative_progress_pct"] <= 100.0).all()

    diffs = df.groupby(["project_id", "category_id"])["cumulative_progress_pct"].diff().dropna()
    assert (diffs >= -1e-9).all(), "Cumulative physical progress decreased in at least one period"


def test_certified_never_exceeds_claimed(con: duckdb.DuckDBPyConnection) -> None:
    """Ensure certified quantities and amounts never exceed contractor claimed values."""
    bad_qty = con.execute(
        "SELECT COUNT(*) FROM fact_ra_billing WHERE certified_qty > claimed_qty + 1e-9"
    ).fetchone()[0]
    bad_amt = con.execute(
        "SELECT COUNT(*) FROM fact_ra_billing WHERE certified_amount > claimed_amount + 1e-9"
    ).fetchone()[0]
    assert bad_qty == 0, f"Found {bad_qty} rows where certified_qty > claimed_qty"
    assert bad_amt == 0, f"Found {bad_amt} rows where certified_amount > claimed_amount"


def test_evm_formula_accuracy(con: duckdb.DuckDBPyConnection) -> None:
    """Verify exact mathematical accuracy of SV, CV, SPI, CPI, EAC, and VAC in SQL view."""
    df = con.execute("SELECT * FROM vw_monthly_evm_s_curve").fetchdf()
    assert len(df) == 12 * 24

    np.testing.assert_allclose(df["sv"], df["ev_cum"] - df["pv_cum"], rtol=1e-6, atol=1e-4)
    np.testing.assert_allclose(df["cv"], df["ev_cum"] - df["ac_cum"], rtol=1e-6, atol=1e-4)

    pos_pv = df["pv_cum"] > 0
    np.testing.assert_allclose(
        df.loc[pos_pv, "spi"],
        df.loc[pos_pv, "ev_cum"] / df.loc[pos_pv, "pv_cum"],
        rtol=1e-6,
        atol=1e-6,
    )

    pos_ac = df["ac_cum"] > 0
    np.testing.assert_allclose(
        df.loc[pos_ac, "cpi"],
        df.loc[pos_ac, "ev_cum"] / df.loc[pos_ac, "ac_cum"],
        rtol=1e-6,
        atol=1e-6,
    )

    pos_ev_ac = (df["ev_cum"] > 0) & (df["ac_cum"] > 0)
    expected_eac = df.loc[pos_ev_ac, "bac"] / df.loc[pos_ev_ac, "cpi"]
    np.testing.assert_allclose(df.loc[pos_ev_ac, "eac"], expected_eac, rtol=1e-6, atol=1e-4)
    np.testing.assert_allclose(df["vac"], df["bac"] - df["eac"], rtol=1e-6, atol=1e-4)


def test_billing_reconciliation_and_domain_anomalies(con: duckdb.DuckDBPyConnection) -> None:
    """Verify billing view identities and confirm expected domain anomalies are surfaced."""
    billing_df = con.execute("SELECT * FROM vw_billing_reconciliation").fetchdf()
    np.testing.assert_allclose(
        billing_df["claim_variance_amount"],
        billing_df["claimed_amount"] - billing_df["certified_amount"],
        rtol=1e-6,
        atol=1e-4,
    )
    np.testing.assert_allclose(
        billing_df["billing_to_progress_lag"],
        billing_df["cum_claimed_amount"] - billing_df["cum_ev"],
        rtol=1e-6,
        atol=1e-4,
    )

    watchlist = con.execute("SELECT * FROM vw_risk_watchlist ORDER BY risk_rank").fetchdf()
    assert len(watchlist) == 12
    assert list(watchlist["risk_rank"].astype(int).unique())[:3] == [1, 2, 3]

    # Verify injected domain anomalies across contractors
    delayed_contractors = watchlist.loc[watchlist["spi"] < 0.85, "contractor_code"].nunique()
    overrun_contractors = watchlist.loc[watchlist["cpi"] < 0.90, "contractor_code"].nunique()
    overbilling_contractors = watchlist.loc[
        watchlist["cum_over_billing_pct"] > 10.0, "contractor_code"
    ].nunique()
    delayed_payment_projects = (watchlist["avg_project_payment_cycle_days"] > 45.0).sum()

    assert delayed_contractors >= 2, "Expected at least 2 delayed contractors (SPI < 0.85)"
    assert overrun_contractors >= 2, "Expected at least 2 cost-overrun contractors (CPI < 0.90)"
    assert overbilling_contractors >= 2, "Expected at least 2 over-billing contractors (> 10%)"
    assert delayed_payment_projects >= 2, "Expected projects with > 45 day payment cycle"

    # Confirm healthy benchmark contractors are GREEN
    healthy = watchlist[watchlist["contractor_code"].isin(["CTR-01", "CTR-06"])]
    assert (healthy["rag_status"] == "GREEN").all()
    assert pd.api.types.is_numeric_dtype(watchlist["risk_score"])
