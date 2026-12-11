# Power BI Semantic Layer — DAX Measures

These measures are designed for the Star Schema exported to `data/processed/*.csv` (`dim_project`, `dim_contractor`, `dim_work_category`, `dim_date`, `fact_baseline_plan`, `fact_physical_progress`, `fact_ra_billing`).

---

## 1. Core Earned Value Measures (Cumulative)

```dax
Planned Value (PV Monthly) :=
SUM( fact_baseline_plan[planned_value] )

Earned Value (EV Monthly) :=
SUM( fact_physical_progress[earned_value] )

Actual Cost (AC Monthly) :=
SUM( fact_physical_progress[actual_cost] )

Budget at Completion (BAC) :=
CALCULATE(
    SUM( fact_baseline_plan[planned_value] ),
    ALL( dim_date )
)

Cumulative PV :=
VAR MaxDate = MAX( dim_date[month_date] )
RETURN
CALCULATE(
    [Planned Value (PV Monthly)],
    FILTER(
        ALL( dim_date ),
        dim_date[month_date] <= MaxDate
    )
)

Cumulative EV :=
VAR MaxDate = MAX( dim_date[month_date] )
RETURN
CALCULATE(
    [Earned Value (EV Monthly)],
    FILTER(
        ALL( dim_date ),
        dim_date[month_date] <= MaxDate
    )
)

Cumulative AC :=
VAR MaxDate = MAX( dim_date[month_date] )
RETURN
CALCULATE(
    [Actual Cost (AC Monthly)],
    FILTER(
        ALL( dim_date ),
        dim_date[month_date] <= MaxDate
    )
)
```

---

## 2. EVM Indices, Variances & Forecasting

```dax
Schedule Variance (SV) :=
[Cumulative EV] - [Cumulative PV]

Cost Variance (CV) :=
[Cumulative EV] - [Cumulative AC]

SPI :=
DIVIDE( [Cumulative EV], [Cumulative PV], 1 )

CPI :=
DIVIDE( [Cumulative EV], [Cumulative AC], 1 )

Estimate at Completion (EAC) :=
VAR CurrentCPI = [CPI]
RETURN
IF(
    CurrentCPI > 0,
    DIVIDE( [BAC], CurrentCPI ),
    [BAC]
)

Variance at Completion (VAC) :=
[BAC] - [EAC]

Rolling 3M Burn Rate :=
VAR MaxDate = MAX( dim_date[month_date] )
RETURN
AVERAGEX(
    DATESINPERIOD( dim_date[month_date], MaxDate, -3, MONTH ),
    [Actual Cost (AC Monthly)]
)
```

---

## 3. RA Billing Audit & Governance Measures

```dax
Total Claimed Amount :=
SUM( fact_ra_billing[claimed_amount] )

Total Certified Amount :=
SUM( fact_ra_billing[certified_amount] )

Claim Variance Amount :=
[Total Claimed Amount] - [Total Certified Amount]

Over-Billing Variance % :=
DIVIDE( [Claim Variance Amount], [Total Certified Amount], 0 )

Cumulative Claimed :=
VAR MaxDate = MAX( dim_date[month_date] )
RETURN
CALCULATE(
    [Total Claimed Amount],
    FILTER( ALL( dim_date ), dim_date[month_date] <= MaxDate )
)

Billing-to-Progress Lag :=
[Cumulative Claimed] - [Cumulative EV]

Avg Payment Cycle Days :=
AVERAGE( fact_ra_billing[payment_cycle_days] )
```

---

## 4. Executive RAG Status Classification

```dax
RAG Status :=
VAR CurrentCPI = [CPI]
VAR CurrentSPI = [SPI]
VAR OverBill = [Over-Billing Variance %]
VAR PayDays = [Avg Payment Cycle Days]
VAR BreachCount =
    IF( CurrentCPI < 0.90, 1, 0 ) +
    IF( CurrentSPI < 0.85, 1, 0 ) +
    IF( OverBill > 0.10, 1, 0 ) +
    IF( PayDays > 45, 1, 0 )
RETURN
SWITCH(
    TRUE(),
    BreachCount >= 2 || CurrentCPI < 0.85 || CurrentSPI < 0.80, "RED",
    BreachCount = 1, "AMBER",
    "GREEN"
)
```
