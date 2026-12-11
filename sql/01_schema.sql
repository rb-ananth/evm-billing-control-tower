-- =============================================================================
-- Project 1: EVM & RA Billing Control Tower
-- ANSI / PostgreSQL-compatible Star Schema for DuckDB
-- =============================================================================

DROP VIEW IF EXISTS vw_risk_watchlist;
DROP VIEW IF EXISTS vw_billing_reconciliation;
DROP VIEW IF EXISTS vw_monthly_evm_s_curve;

DROP TABLE IF EXISTS fact_physical_progress;
DROP TABLE IF EXISTS fact_ra_billing;
DROP TABLE IF EXISTS fact_baseline_plan;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_work_category;
DROP TABLE IF EXISTS dim_contractor;
DROP TABLE IF EXISTS dim_project;

CREATE TABLE dim_project (
    project_id INTEGER PRIMARY KEY,
    project_code VARCHAR(32) NOT NULL UNIQUE,
    project_name VARCHAR(255) NOT NULL,
    sector VARCHAR(100) NOT NULL,
    state_region VARCHAR(100) NOT NULL,
    contract_value DOUBLE PRECISION NOT NULL CHECK (contract_value >= 0),
    start_date DATE NOT NULL,
    planned_end_date DATE NOT NULL,
    funding_agency VARCHAR(150) NOT NULL,
    project_manager VARCHAR(100) NOT NULL
);

CREATE TABLE dim_contractor (
    contractor_id INTEGER PRIMARY KEY,
    contractor_code VARCHAR(32) NOT NULL UNIQUE,
    contractor_name VARCHAR(255) NOT NULL,
    tier_grade VARCHAR(32) NOT NULL,
    registration_state VARCHAR(100) NOT NULL,
    years_experience INTEGER NOT NULL CHECK (years_experience >= 0),
    risk_profile VARCHAR(32) NOT NULL
);

CREATE TABLE dim_work_category (
    category_id INTEGER PRIMARY KEY,
    category_code VARCHAR(32) NOT NULL UNIQUE,
    category_name VARCHAR(150) NOT NULL,
    unit_of_measure VARCHAR(32) NOT NULL,
    discipline VARCHAR(100) NOT NULL
);

CREATE TABLE dim_date (
    date_id INTEGER PRIMARY KEY,
    month_date DATE NOT NULL UNIQUE,
    year_num INTEGER NOT NULL,
    quarter_num INTEGER NOT NULL,
    month_num INTEGER NOT NULL,
    month_label VARCHAR(16) NOT NULL,
    fiscal_year VARCHAR(16) NOT NULL
);

CREATE TABLE fact_baseline_plan (
    baseline_id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES dim_project(project_id),
    contractor_id INTEGER NOT NULL REFERENCES dim_contractor(contractor_id),
    category_id INTEGER NOT NULL REFERENCES dim_work_category(category_id),
    date_id INTEGER NOT NULL REFERENCES dim_date(date_id),
    month_date DATE NOT NULL,
    boq_unit_rate DOUBLE PRECISION NOT NULL CHECK (boq_unit_rate >= 0),
    planned_qty DOUBLE PRECISION NOT NULL CHECK (planned_qty >= 0),
    planned_value DOUBLE PRECISION NOT NULL CHECK (planned_value >= 0)
);

CREATE TABLE fact_ra_billing (
    bill_id INTEGER PRIMARY KEY,
    bill_number VARCHAR(64) NOT NULL,
    project_id INTEGER NOT NULL REFERENCES dim_project(project_id),
    contractor_id INTEGER NOT NULL REFERENCES dim_contractor(contractor_id),
    category_id INTEGER NOT NULL REFERENCES dim_work_category(category_id),
    date_id INTEGER NOT NULL REFERENCES dim_date(date_id),
    month_date DATE NOT NULL,
    claimed_qty DOUBLE PRECISION NOT NULL CHECK (claimed_qty >= 0),
    claimed_amount DOUBLE PRECISION NOT NULL CHECK (claimed_amount >= 0),
    certified_qty DOUBLE PRECISION NOT NULL CHECK (certified_qty >= 0),
    certified_amount DOUBLE PRECISION NOT NULL CHECK (certified_amount >= 0),
    retention_amount DOUBLE PRECISION NOT NULL CHECK (retention_amount >= 0),
    net_payable_amount DOUBLE PRECISION NOT NULL CHECK (net_payable_amount >= 0),
    bill_submitted_date DATE NOT NULL,
    payment_released_date DATE NOT NULL,
    payment_cycle_days INTEGER NOT NULL CHECK (payment_cycle_days >= 0),
    bill_status VARCHAR(32) NOT NULL,
    CHECK (certified_qty <= claimed_qty),
    CHECK (certified_amount <= claimed_amount)
);

CREATE TABLE fact_physical_progress (
    progress_id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES dim_project(project_id),
    contractor_id INTEGER NOT NULL REFERENCES dim_contractor(contractor_id),
    category_id INTEGER NOT NULL REFERENCES dim_work_category(category_id),
    date_id INTEGER NOT NULL REFERENCES dim_date(date_id),
    month_date DATE NOT NULL,
    actual_qty DOUBLE PRECISION NOT NULL CHECK (actual_qty >= 0),
    earned_value DOUBLE PRECISION NOT NULL CHECK (earned_value >= 0),
    actual_cost DOUBLE PRECISION NOT NULL CHECK (actual_cost >= 0),
    incremental_progress_pct DOUBLE PRECISION NOT NULL CHECK (incremental_progress_pct >= 0),
    cumulative_progress_pct DOUBLE PRECISION NOT NULL CHECK (
        cumulative_progress_pct >= 0 AND cumulative_progress_pct <= 100.0
    ),
    inspection_status VARCHAR(32) NOT NULL
);
