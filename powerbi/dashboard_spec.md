# Power BI 2-Page Dashboard Specification

## 1. Star Schema Data Model & Relationships

Import all 7 CSVs from `data/processed/` into Power BI Desktop and configure the following `1-to-Many` single-direction relationships (`Dimensions -> Facts`):

| Dimension Table | Key Column | Fact Table | Foreign Key | Cardinality |
|---|---|---|---|---|
| `dim_project` | `project_id` | `fact_baseline_plan` | `project_id` | 1 : * |
| `dim_project` | `project_id` | `fact_physical_progress` | `project_id` | 1 : * |
| `dim_project` | `project_id` | `fact_ra_billing` | `project_id` | 1 : * |
| `dim_contractor` | `contractor_id` | `fact_baseline_plan` | `contractor_id` | 1 : * |
| `dim_contractor` | `contractor_id` | `fact_physical_progress` | `contractor_id` | 1 : * |
| `dim_contractor` | `contractor_id` | `fact_ra_billing` | `contractor_id` | 1 : * |
| `dim_work_category` | `category_id` | `fact_baseline_plan` | `category_id` | 1 : * |
| `dim_work_category` | `category_id` | `fact_physical_progress` | `category_id` | 1 : * |
| `dim_work_category` | `category_id` | `fact_ra_billing` | `category_id` | 1 : * |
| `dim_date` | `date_id` | `fact_baseline_plan` | `date_id` | 1 : * |
| `dim_date` | `date_id` | `fact_physical_progress` | `date_id` | 1 : * |
| `dim_date` | `date_id` | `fact_ra_billing` | `date_id` | 1 : * |

*Mark `dim_date` as the Date Table using `dim_date[month_date]`.*

---

## 2. Page 1 — Portfolio EVM S-Curve & Health

**Target Audience:** Program Directors, Chief Engineers, State Infra Oversight Committee

### Layout Grid (16:9 Canvas)
- **Top Slicer Bar:** `dim_project[sector]`, `dim_project[state_region]`, `dim_project[project_name]`, `dim_date[fiscal_year]`
- **KPI Card Strip (Top Row, 6 cards):**
  1. `Budget at Completion (BAC)`
  2. `Cumulative EV` (with `% Earned` callout)
  3. `Portfolio SPI` (conditional color: `< 0.85` Red, `0.85–0.95` Amber, `>= 0.95` Green)
  4. `Portfolio CPI` (conditional color: `< 0.90` Red, `0.90–0.97` Amber, `>= 0.97` Green)
  5. `Estimate at Completion (EAC)`
  6. `Variance at Completion (VAC)`
- **Main Left Visual (60% width):** **EVM Cumulative S-Curve (Line Chart)**
  - X-Axis: `dim_date[month_date]`
  - Y-Axis: `[Cumulative PV]` (Dashed Slate), `[Cumulative EV]` (Solid Emerald), `[Cumulative AC]` (Solid Coral)
- **Main Right Visual (40% width):** **Project Health Quadrant (Scatter Chart)**
  - Details: `dim_project[project_code]`
  - X-Axis: `[SPI]` (Constant reference line at `0.85`)
  - Y-Axis: `[CPI]` (Constant reference line at `0.90`)
  - Size: `[BAC]`
  - Legend: `[RAG Status]`
- **Bottom Visual:** **Work Category Burn & Earned Value Variance (Clustered Bar Chart)**
  - Y-Axis: `dim_work_category[category_name]`
  - Values: `[Planned Value (PV Monthly)]`, `[Earned Value (EV Monthly)]`, `[Actual Cost (AC Monthly)]`

---

## 3. Page 2 — Contractor Billing Audit & Risk Watchlist

**Target Audience:** Quantity Surveyors (QS), Finance Controllers, Internal Audit

### Layout Grid (16:9 Canvas)
- **Top Slicer Bar:** `dim_contractor[contractor_name]`, `dim_project[project_name]`, `fact_ra_billing[bill_status]`
- **KPI Card Strip (Top Row, 5 cards):**
  1. `Total Claimed Amount`
  2. `Total Certified Amount`
  3. `Claim Variance Amount` (Disallowed / Over-billed)
  4. `Over-Billing Variance %` (Threshold alert `> 10%`)
  5. `Avg Payment Cycle Days` (SLA threshold `> 45 days`)
- **Middle Left Visual (50% width):** **Claimed vs. Certified RA Billing Trend (Combo Chart)**
  - X-Axis: `dim_date[month_label]`
  - Columns: `[Total Claimed Amount]`, `[Total Certified Amount]`
  - Line: `[Over-Billing Variance %]`
- **Middle Right Visual (50% width):** **Contractor Payment Cycle SLA & Billing-to-Progress Lag**
  - Clustered Bar: `dim_contractor[contractor_name]` vs `[Avg Payment Cycle Days]` with 45-day SLA constant line
- **Bottom Visual (Full Width):** **Ranked Risk Watchlist Matrix**
  - Rows: `dim_project[project_code]`, `dim_project[project_name]`, `dim_contractor[contractor_name]`
  - Values: `[SPI]`, `[CPI]`, `[Over-Billing Variance %]`, `[Billing-to-Progress Lag]`, `[Avg Payment Cycle Days]`, `[RAG Status]`
  - Conditional Formatting: Background color pill on `[RAG Status]` (`RED` = `#FEE2E2` / `#B91C1C`, `AMBER` = `#FEF3C7` / `#B45309`, `GREEN` = `#DCFCE7` / `#15803D`).
