# EVM & Contractor RA Billing Control Tower

An end-to-end SQL warehouse, Power BI semantic layer, and live Streamlit Control Tower for monitoring public-sector civil infrastructure portfolios using **Earned Value Management (EVM)** and **Running Account (RA) billing reconciliation**.

---

## Architecture

```mermaid
flowchart LR
    A[src/generate_data.py<br/>24M / 12 Projects / 6 Contractors] --> B[data/processed/*.csv<br/>Power BI Import Layer]
    B --> C[src/db_loader.py<br/>sql/01_schema.sql]
    C --> D[(DuckDB Star Schema<br/>evm_warehouse.duckdb)]
    D --> E[sql/02_analytics_views.sql<br/>CTEs + Window Functions]
    E --> F[tests/test_reconciliation.py<br/>Automated Audit Suite]
    E --> G[app/dashboard.py<br/>2-Page Streamlit Control Tower]
    B --> H[powerbi/dax_measures.md<br/>& dashboard_spec.md]
```

---

## Key Capabilities

1. **ANSI/PostgreSQL-Compatible Star Schema (`sql/01_schema.sql`)**:
   - **Dimensions:** `dim_project`, `dim_contractor`, `dim_work_category`, `dim_date`
   - **Facts:** `fact_baseline_plan`, `fact_ra_billing`, `fact_physical_progress`
   - Enforces non-negative budgets/quantities, `certified <= claimed`, and `cumulative_progress_pct <= 100%`.

2. **Analytical SQL Views (`sql/02_analytics_views.sql`)**:
   - `vw_monthly_evm_s_curve`: Cumulative PV, EV, AC, SPI, CPI, SV, CV, EAC (`BAC / CPI`), and VAC using `SUM() OVER` and `LAG()`.
   - `vw_billing_reconciliation`: Claimed vs. certified variance, over-billing %, cumulative billing-to-progress lag, and rolling 3-month payment cycle days.
   - `vw_risk_watchlist`: `RANK() OVER`-ordered exception queue flagging `CPI < 0.90`, `SPI < 0.85`, over-billing variance `> 10%`, and payment cycles `> 45 days`.

3. **Power BI Handoff (`powerbi/`)**:
   - Ready-to-paste DAX measures (`powerbi/dax_measures.md`) and a 2-page visual & relationship blueprint (`powerbi/dashboard_spec.md`).

4. **Live 2-Page Streamlit + Plotly Control Tower (`app/dashboard.py`)**:
   - **Page 1:** Portfolio EVM S-Curve, SPI-vs-CPI Health Quadrant, and Work Category Burn Breakdown.
   - **Page 2:** Claimed vs. Certified Reconciliation, Contractor Payment SLA Tracker, and Interactive RAG Watchlist.

---

## Portfolio Snapshot (24-Month Run)

- **Total BAC:** ₹411,000.03 Lakhs (12 projects across 6 contractors & 8 work categories)
- **Portfolio SPI / CPI:** `0.8933` / `0.9288` (Forecast EAC: ₹442,522.05 Lakhs)
- **Risk Distribution:** 6 RED, 2 AMBER, 4 GREEN packages surfaced in `vw_risk_watchlist`

---

## Dashboard Preview

### Page 1: Portfolio EVM S-Curve & Health
![Portfolio EVM S-Curve and Health](assets/page1_overview.png)

### Page 2: Contractor Billing Audit & Risk Watchlist
![Contractor Billing Audit and Risk Watchlist](assets/page2_audit.png)

---

## Quickstart

```bash
cd evm-billing-control-tower
source .venv/bin/activate
python run_pipeline.py
streamlit run app/dashboard.py
```

### Run Validation & Linter

```bash
pytest -v
ruff check .
```
