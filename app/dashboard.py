"""Live 2-page Streamlit + Plotly Control Tower querying DuckDB analytical views."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "evm_warehouse.duckdb"

st.set_page_config(
    page_title="EVM & RA Billing Control Tower",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl=300)
def load_view(query: str) -> pd.DataFrame:
    """Execute a read-only SQL query against the DuckDB warehouse."""
    if not DB_PATH.exists():
        st.error(f"DuckDB warehouse not found at `{DB_PATH}`. Run `python run_pipeline.py` first.")
        st.stop()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        return con.execute(query).fetchdf()
    finally:
        con.close()


def _apply_filters(
    df: pd.DataFrame, sectors: list[str], contractors: list[str], projects: list[str]
) -> pd.DataFrame:
    """Filter a view dataframe by selected sidebar dimensions."""
    filtered = df.copy()
    if sectors and "sector" in filtered.columns:
        filtered = filtered[filtered["sector"].isin(sectors)]
    if contractors and "contractor_name" in filtered.columns:
        filtered = filtered[filtered["contractor_name"].isin(contractors)]
    if projects and "project_name" in filtered.columns:
        filtered = filtered[filtered["project_name"].isin(projects)]
    return filtered


def render_page_evm(
    evm_df: pd.DataFrame,
    cat_df: pd.DataFrame,
    watchlist_df: pd.DataFrame,
) -> None:
    """Render Page 1: Portfolio EVM S-Curve & Health."""
    st.title("Portfolio EVM S-Curve & Health")
    st.caption(
        "Real-time Earned Value Management monitoring across public-sector civil infrastructure "
        "packages (values in INR Lakhs; 100 Lakhs = 1 Crore)."
    )

    if evm_df.empty:
        st.warning("No records match the active filters.")
        return

    latest_month = evm_df["month_date"].max()
    latest_df = evm_df[evm_df["month_date"] == latest_month]

    total_bac = float(latest_df["bac"].sum())
    total_pv = float(latest_df["pv_cum"].sum())
    total_ev = float(latest_df["ev_cum"].sum())
    total_ac = float(latest_df["ac_cum"].sum())
    port_spi = total_ev / total_pv if total_pv > 0 else 1.0
    port_cpi = total_ev / total_ac if total_ac > 0 else 1.0
    port_eac = total_bac / port_cpi if port_cpi > 0 else total_bac
    port_vac = total_bac - port_eac

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total BAC", f"₹{total_bac / 100:,.0f} Cr")
    c2.metric(
        "Cumulative EV",
        f"₹{total_ev / 100:,.0f} Cr",
        f"{(total_ev / total_bac * 100):.1f}% Earned",
    )
    c3.metric("Portfolio SPI", f"{port_spi:.3f}", f"{port_spi - 1.0:+.3f} vs 1.00")
    c4.metric("Portfolio CPI", f"{port_cpi:.3f}", f"{port_cpi - 1.0:+.3f} vs 1.00")
    c5.metric("Forecast EAC", f"₹{port_eac / 100:,.0f} Cr")
    c6.metric("Forecast VAC", f"₹{port_vac / 100:,.0f} Cr", delta_color="normal")

    st.divider()

    col_left, col_right = st.columns([1.35, 1.0])

    with col_left:
        st.subheader("Portfolio Cumulative S-Curve (PV vs. EV vs. AC)")
        curve_df = (
            evm_df.groupby("month_date", as_index=False)[["pv_cum", "ev_cum", "ac_cum"]]
            .sum()
            .sort_values("month_date")
        )
        fig_scurve = go.Figure()
        fig_scurve.add_trace(
            go.Scatter(
                x=curve_df["month_date"],
                y=curve_df["pv_cum"],
                name="Planned Value (PV)",
                line=dict(color="#64748B", width=2.5, dash="dash"),
            )
        )
        fig_scurve.add_trace(
            go.Scatter(
                x=curve_df["month_date"],
                y=curve_df["ev_cum"],
                name="Earned Value (EV)",
                line=dict(color="#059669", width=3),
            )
        )
        fig_scurve.add_trace(
            go.Scatter(
                x=curve_df["month_date"],
                y=curve_df["ac_cum"],
                name="Actual Cost (AC)",
                line=dict(color="#DC2626", width=3),
            )
        )
        fig_scurve.update_layout(
            height=410,
            margin=dict(l=10, r=10, t=20, b=10),
            xaxis_title="Reporting Month",
            yaxis_title="Cumulative Value (INR Lakhs)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            hovermode="x unified",
        )
        st.plotly_chart(fig_scurve, use_container_width=True)

    with col_right:
        st.subheader("Project Health Quadrant (SPI vs. CPI)")
        rag_colors = {"GREEN": "#16A34A", "AMBER": "#D97706", "RED": "#DC2626"}
        fig_quad = px.scatter(
            watchlist_df,
            x="spi",
            y="cpi",
            size="bac",
            color="rag_status",
            color_discrete_map=rag_colors,
            hover_name="project_name",
            hover_data={
                "contractor_name": True,
                "spi": ":.3f",
                "cpi": ":.3f",
                "bac": ":,.0f",
                "risk_flags": True,
            },
            text="project_code",
        )
        fig_quad.add_vline(
            x=0.85, line_dash="dot", line_color="#DC2626", annotation_text="SPI=0.85"
        )
        fig_quad.add_hline(
            y=0.90, line_dash="dot", line_color="#DC2626", annotation_text="CPI=0.90"
        )
        fig_quad.update_traces(textposition="top center")
        fig_quad.update_layout(
            height=410,
            margin=dict(l=10, r=10, t=20, b=10),
            xaxis_title="Schedule Performance Index (SPI)",
            yaxis_title="Cost Performance Index (CPI)",
            legend_title="RAG",
        )
        st.plotly_chart(fig_quad, use_container_width=True)

    st.subheader("Work Category Cost & Value Breakdown")
    cat_melted = cat_df.melt(
        id_vars=["category_name"],
        value_vars=["planned_value", "earned_value", "actual_cost"],
        var_name="Metric",
        value_name="Amount (INR Lakhs)",
    )
    fig_cat = px.bar(
        cat_melted,
        x="Amount (INR Lakhs)",
        y="category_name",
        color="Metric",
        barmode="group",
        orientation="h",
        color_discrete_map={
            "planned_value": "#64748B",
            "earned_value": "#059669",
            "actual_cost": "#DC2626",
        },
    )
    fig_cat.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10), yaxis_title="")
    st.plotly_chart(fig_cat, use_container_width=True)


def render_page_billing(billing_df: pd.DataFrame, watchlist_df: pd.DataFrame) -> None:
    """Render Page 2: Contractor Billing Audit & Risk Watchlist."""
    st.title("Contractor Billing Audit & Risk Watchlist")
    st.caption(
        "Reconciling contractor RA bill claims against engineer-certified quantities, physical EV, "
        "and 45-day payment SLA governance."
    )

    if billing_df.empty:
        st.warning("No billing records match the active filters.")
        return

    tot_claimed = float(billing_df["claimed_amount"].sum())
    tot_certified = float(billing_df["certified_amount"].sum())
    tot_variance = tot_claimed - tot_certified
    overbill_pct = (tot_variance / tot_certified * 100.0) if tot_certified > 0 else 0.0
    avg_pay_days = float(billing_df["avg_payment_cycle_days"].mean())

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Total Claimed", f"₹{tot_claimed:,.0f} L")
    k2.metric("Total Certified", f"₹{tot_certified:,.0f} L")
    k3.metric("Disallowed Variance", f"₹{tot_variance:,.0f} L")
    k4.metric("Over-Billing %", f"{overbill_pct:.1f}%", "Threshold: 10%")
    k5.metric("Avg Payment Cycle", f"{avg_pay_days:.1f} days", "SLA: 45 days")

    st.divider()

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Monthly Claimed vs. Certified RA Billing")
        m_bill = (
            billing_df.groupby("month_date", as_index=False)[
                ["claimed_amount", "certified_amount", "claim_variance_amount"]
            ]
            .sum()
            .sort_values("month_date")
        )
        fig_bill = go.Figure()
        fig_bill.add_trace(
            go.Bar(
                x=m_bill["month_date"],
                y=m_bill["claimed_amount"],
                name="Claimed Amount",
                marker_color="#F59E0B",
            )
        )
        fig_bill.add_trace(
            go.Bar(
                x=m_bill["month_date"],
                y=m_bill["certified_amount"],
                name="Certified Amount",
                marker_color="#0F766E",
            )
        )
        fig_bill.update_layout(
            barmode="group",
            height=380,
            margin=dict(l=10, r=10, t=20, b=10),
            xaxis_title="Month",
            yaxis_title="Amount (INR Lakhs)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        )
        st.plotly_chart(fig_bill, use_container_width=True)

    with col2:
        st.subheader("Contractor Over-Billing % & Payment Cycle SLA")
        ctr_summary = billing_df.groupby("contractor_name", as_index=False).agg(
            claimed=("claimed_amount", "sum"),
            certified=("certified_amount", "sum"),
            avg_pay_days=("avg_payment_cycle_days", "mean"),
        )
        ctr_summary["over_billing_pct"] = (
            (ctr_summary["claimed"] - ctr_summary["certified"]) / ctr_summary["certified"] * 100.0
        )
        fig_sla = px.bar(
            ctr_summary.sort_values("avg_pay_days", ascending=True),
            x="avg_pay_days",
            y="contractor_name",
            orientation="h",
            color="over_billing_pct",
            color_continuous_scale="YlOrRd",
            labels={
                "avg_pay_days": "Avg Payment Cycle (Days)",
                "contractor_name": "",
                "over_billing_pct": "Over-Billing %",
            },
        )
        fig_sla.add_vline(
            x=45,
            line_dash="dash",
            line_color="#DC2626",
            annotation_text="45d SLA",
            annotation_position="bottom right",
        )
        fig_sla.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_sla, use_container_width=True)

    st.subheader("Ranked Exception Queue (`vw_risk_watchlist`)")
    rag_filter = st.multiselect(
        "Filter by RAG Status",
        options=["RED", "AMBER", "GREEN"],
        default=["RED", "AMBER", "GREEN"],
    )
    wl_show = watchlist_df[watchlist_df["rag_status"].isin(rag_filter)].sort_values("risk_rank")
    display_cols = [
        "risk_rank",
        "rag_status",
        "project_code",
        "project_name",
        "contractor_name",
        "spi",
        "cpi",
        "cum_over_billing_pct",
        "billing_to_progress_lag",
        "avg_project_payment_cycle_days",
        "risk_score",
        "risk_flags",
    ]
    styled_df = wl_show[display_cols].rename(
        columns={
            "risk_rank": "Rank",
            "rag_status": "RAG",
            "project_code": "Code",
            "project_name": "Project",
            "contractor_name": "Contractor",
            "spi": "SPI",
            "cpi": "CPI",
            "cum_over_billing_pct": "Over-Bill %",
            "billing_to_progress_lag": "Billing Lag (L)",
            "avg_project_payment_cycle_days": "Pay Cycle (d)",
            "risk_score": "Risk Score",
            "risk_flags": "Exception Flags",
        }
    )
    st.dataframe(
        styled_df.style.format(
            {
                "SPI": "{:.3f}",
                "CPI": "{:.3f}",
                "Over-Bill %": "{:.1f}%",
                "Billing Lag (L)": "₹{:,.1f}",
                "Pay Cycle (d)": "{:.1f}",
                "Risk Score": "{:.1f}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


def main() -> None:
    """Entry point for the Streamlit Control Tower app."""
    evm_raw = load_view("SELECT * FROM vw_monthly_evm_s_curve ORDER BY project_id, month_date")
    billing_raw = load_view(
        "SELECT * FROM vw_billing_reconciliation ORDER BY project_id, month_date"
    )
    watchlist_raw = load_view("SELECT * FROM vw_risk_watchlist ORDER BY risk_rank")
    cat_raw = load_view(
        """
        SELECT
            dp.sector,
            dp.project_name,
            dc.contractor_name,
            wc.category_name,
            SUM(fb.planned_value) AS planned_value,
            SUM(fp.earned_value) AS earned_value,
            SUM(fp.actual_cost) AS actual_cost
        FROM fact_baseline_plan fb
        JOIN dim_project dp ON fb.project_id = dp.project_id
        JOIN dim_contractor dc ON fb.contractor_id = dc.contractor_id
        JOIN dim_work_category wc ON fb.category_id = wc.category_id
        JOIN fact_physical_progress fp
            ON fb.project_id = fp.project_id
            AND fb.category_id = fp.category_id
            AND fb.date_id = fp.date_id
        GROUP BY dp.sector, dp.project_name, dc.contractor_name, wc.category_name
        """
    )

    st.sidebar.header("Control Tower Navigation")
    page = st.sidebar.radio(
        "Select View",
        options=[
            "Page 1: Portfolio EVM S-Curve & Health",
            "Page 2: Contractor Billing Audit & Risk Watchlist",
        ],
    )

    st.sidebar.divider()
    st.sidebar.header("Portfolio Filters")
    all_sectors = sorted(evm_raw["sector"].unique().tolist())
    all_contractors = sorted(evm_raw["contractor_name"].unique().tolist())
    all_projects = sorted(evm_raw["project_name"].unique().tolist())

    sel_sectors = st.sidebar.multiselect("Sector", all_sectors, default=all_sectors)
    sel_contractors = st.sidebar.multiselect("Contractor", all_contractors, default=all_contractors)
    sel_projects = st.sidebar.multiselect("Project", all_projects, default=all_projects)

    evm_f = _apply_filters(evm_raw, sel_sectors, sel_contractors, sel_projects)
    billing_f = _apply_filters(billing_raw, sel_sectors, sel_contractors, sel_projects)
    watchlist_f = _apply_filters(watchlist_raw, sel_sectors, sel_contractors, sel_projects)
    cat_f = (
        _apply_filters(cat_raw, sel_sectors, sel_contractors, sel_projects)
        .groupby("category_name", as_index=False)[["planned_value", "earned_value", "actual_cost"]]
        .sum()
    )

    if page.startswith("Page 1"):
        render_page_evm(evm_f, cat_f, watchlist_f)
    else:
        render_page_billing(billing_f, watchlist_f)


if __name__ == "__main__":
    main()
