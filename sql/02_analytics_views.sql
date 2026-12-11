-- =============================================================================
-- Project 1: EVM & RA Billing Control Tower
-- Analytical Views using CTEs and Window Functions (SUM OVER, LAG, RANK)
-- =============================================================================

CREATE OR REPLACE VIEW vw_monthly_evm_s_curve AS
WITH project_contractor_map AS (
    SELECT DISTINCT
        project_id,
        contractor_id
    FROM fact_baseline_plan
),
monthly_baseline AS (
    SELECT
        project_id,
        date_id,
        month_date,
        SUM(planned_value) AS pv_monthly
    FROM fact_baseline_plan
    GROUP BY project_id, date_id, month_date
),
monthly_progress AS (
    SELECT
        project_id,
        date_id,
        month_date,
        SUM(earned_value) AS ev_monthly,
        SUM(actual_cost) AS ac_monthly
    FROM fact_physical_progress
    GROUP BY project_id, date_id, month_date
),
project_bac AS (
    SELECT
        project_id,
        SUM(planned_value) AS bac
    FROM fact_baseline_plan
    GROUP BY project_id
),
combined_monthly AS (
    SELECT
        b.project_id,
        pcm.contractor_id,
        b.date_id,
        b.month_date,
        b.pv_monthly,
        COALESCE(p.ev_monthly, 0.0) AS ev_monthly,
        COALESCE(p.ac_monthly, 0.0) AS ac_monthly,
        pb.bac
    FROM monthly_baseline b
    INNER JOIN project_contractor_map pcm
        ON b.project_id = pcm.project_id
    INNER JOIN project_bac pb
        ON b.project_id = pb.project_id
    LEFT JOIN monthly_progress p
        ON b.project_id = p.project_id
        AND b.date_id = p.date_id
),
cumulative_evm AS (
    SELECT
        cm.project_id,
        cm.contractor_id,
        cm.date_id,
        cm.month_date,
        cm.pv_monthly,
        cm.ev_monthly,
        cm.ac_monthly,
        cm.bac,
        SUM(cm.pv_monthly) OVER (
            PARTITION BY cm.project_id
            ORDER BY cm.month_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS pv_cum,
        SUM(cm.ev_monthly) OVER (
            PARTITION BY cm.project_id
            ORDER BY cm.month_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS ev_cum,
        SUM(cm.ac_monthly) OVER (
            PARTITION BY cm.project_id
            ORDER BY cm.month_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS ac_cum
    FROM combined_monthly cm
),
with_lags AS (
    SELECT
        ce.*,
        LAG(ce.ac_cum, 1, 0.0) OVER (
            PARTITION BY ce.project_id
            ORDER BY ce.month_date
        ) AS prev_ac_cum,
        LAG(ce.ev_cum, 1, 0.0) OVER (
            PARTITION BY ce.project_id
            ORDER BY ce.month_date
        ) AS prev_ev_cum
    FROM cumulative_evm ce
)
SELECT
    dp.project_id,
    dp.project_code,
    dp.project_name,
    dp.sector,
    dp.state_region,
    dc.contractor_id,
    dc.contractor_code,
    dc.contractor_name,
    dd.date_id,
    dd.month_date,
    dd.month_label,
    dd.fiscal_year,
    wl.bac,
    wl.pv_monthly,
    wl.ev_monthly,
    wl.ac_monthly,
    wl.pv_cum,
    wl.ev_cum,
    wl.ac_cum,
    wl.prev_ac_cum,
    wl.prev_ev_cum,
    (wl.ev_cum - wl.pv_cum) AS sv,
    (wl.ev_cum - wl.ac_cum) AS cv,
    CASE WHEN wl.pv_cum > 0 THEN wl.ev_cum / wl.pv_cum ELSE 1.0 END AS spi,
    CASE WHEN wl.ac_cum > 0 THEN wl.ev_cum / wl.ac_cum ELSE 1.0 END AS cpi,
    CASE
        WHEN wl.ac_cum > 0 AND wl.ev_cum > 0 THEN wl.bac / (wl.ev_cum / wl.ac_cum)
        ELSE wl.bac
    END AS eac,
    wl.bac - (
        CASE
            WHEN wl.ac_cum > 0 AND wl.ev_cum > 0 THEN wl.bac / (wl.ev_cum / wl.ac_cum)
            ELSE wl.bac
        END
    ) AS vac,
    CASE WHEN wl.bac > 0 THEN (wl.pv_cum / wl.bac) * 100.0 ELSE 0.0 END AS pct_planned,
    CASE WHEN wl.bac > 0 THEN (wl.ev_cum / wl.bac) * 100.0 ELSE 0.0 END AS pct_earned
FROM with_lags wl
INNER JOIN dim_project dp ON wl.project_id = dp.project_id
INNER JOIN dim_contractor dc ON wl.contractor_id = dc.contractor_id
INNER JOIN dim_date dd ON wl.date_id = dd.date_id;


CREATE OR REPLACE VIEW vw_billing_reconciliation AS
WITH monthly_billing AS (
    SELECT
        project_id,
        contractor_id,
        date_id,
        month_date,
        SUM(claimed_amount) AS claimed_amount,
        SUM(certified_amount) AS certified_amount,
        SUM(retention_amount) AS retention_amount,
        SUM(net_payable_amount) AS net_payable_amount,
        AVG(payment_cycle_days) AS avg_payment_cycle_days,
        MAX(payment_cycle_days) AS max_payment_cycle_days
    FROM fact_ra_billing
    GROUP BY project_id, contractor_id, date_id, month_date
),
monthly_ev AS (
    SELECT
        project_id,
        contractor_id,
        date_id,
        month_date,
        SUM(earned_value) AS earned_value,
        SUM(actual_cost) AS actual_cost
    FROM fact_physical_progress
    GROUP BY project_id, contractor_id, date_id, month_date
),
joined_data AS (
    SELECT
        mb.project_id,
        mb.contractor_id,
        mb.date_id,
        mb.month_date,
        mb.claimed_amount,
        mb.certified_amount,
        mb.retention_amount,
        mb.net_payable_amount,
        mb.avg_payment_cycle_days,
        mb.max_payment_cycle_days,
        COALESCE(me.earned_value, 0.0) AS earned_value,
        COALESCE(me.actual_cost, 0.0) AS actual_cost
    FROM monthly_billing mb
    LEFT JOIN monthly_ev me
        ON mb.project_id = me.project_id
        AND mb.contractor_id = me.contractor_id
        AND mb.date_id = me.date_id
),
cum_billing AS (
    SELECT
        jd.*,
        SUM(jd.claimed_amount) OVER (
            PARTITION BY jd.project_id, jd.contractor_id
            ORDER BY jd.month_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cum_claimed_amount,
        SUM(jd.certified_amount) OVER (
            PARTITION BY jd.project_id, jd.contractor_id
            ORDER BY jd.month_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cum_certified_amount,
        SUM(jd.earned_value) OVER (
            PARTITION BY jd.project_id, jd.contractor_id
            ORDER BY jd.month_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS cum_ev,
        AVG(jd.avg_payment_cycle_days) OVER (
            PARTITION BY jd.project_id, jd.contractor_id
            ORDER BY jd.month_date
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ) AS rolling_3m_payment_cycle_days
    FROM joined_data jd
),
with_lag AS (
    SELECT
        cb.*,
        (cb.cum_claimed_amount - cb.cum_ev) AS billing_to_progress_lag,
        LAG(cb.cum_claimed_amount - cb.cum_ev, 1, 0.0) OVER (
            PARTITION BY cb.project_id, cb.contractor_id
            ORDER BY cb.month_date
        ) AS prev_billing_to_progress_lag
    FROM cum_billing cb
)
SELECT
    dp.project_id,
    dp.project_code,
    dp.project_name,
    dp.sector,
    dc.contractor_id,
    dc.contractor_code,
    dc.contractor_name,
    dd.date_id,
    dd.month_date,
    dd.month_label,
    wl.claimed_amount,
    wl.certified_amount,
    (wl.claimed_amount - wl.certified_amount) AS claim_variance_amount,
    CASE
        WHEN wl.certified_amount > 0
        THEN ((wl.claimed_amount - wl.certified_amount) / wl.certified_amount) * 100.0
        ELSE 0.0
    END AS over_billing_pct,
    wl.retention_amount,
    wl.net_payable_amount,
    wl.earned_value,
    wl.cum_claimed_amount,
    wl.cum_certified_amount,
    wl.cum_ev,
    CASE
        WHEN wl.cum_certified_amount > 0
        THEN ((wl.cum_claimed_amount - wl.cum_certified_amount) / wl.cum_certified_amount) * 100.0
        ELSE 0.0
    END AS cum_over_billing_pct,
    wl.billing_to_progress_lag,
    wl.prev_billing_to_progress_lag,
    wl.avg_payment_cycle_days,
    wl.rolling_3m_payment_cycle_days,
    wl.max_payment_cycle_days,
    CASE WHEN wl.avg_payment_cycle_days > 45.0 THEN 1 ELSE 0 END AS is_payment_delayed
FROM with_lag wl
INNER JOIN dim_project dp ON wl.project_id = dp.project_id
INNER JOIN dim_contractor dc ON wl.contractor_id = dc.contractor_id
INNER JOIN dim_date dd ON wl.date_id = dd.date_id;


CREATE OR REPLACE VIEW vw_risk_watchlist AS
WITH latest_month AS (
    SELECT MAX(month_date) AS max_month_date
    FROM vw_monthly_evm_s_curve
),
project_billing_agg AS (
    SELECT
        project_id,
        AVG(avg_payment_cycle_days) AS avg_project_payment_cycle_days,
        MAX(over_billing_pct) AS peak_monthly_over_billing_pct
    FROM vw_billing_reconciliation
    GROUP BY project_id
),
latest_snapshot AS (
    SELECT
        e.project_id,
        e.project_code,
        e.project_name,
        e.sector,
        e.state_region,
        e.contractor_id,
        e.contractor_code,
        e.contractor_name,
        e.month_date AS as_of_month,
        e.bac,
        e.pv_cum,
        e.ev_cum,
        e.ac_cum,
        e.spi,
        e.cpi,
        e.sv,
        e.cv,
        e.eac,
        e.vac,
        b.cum_claimed_amount,
        b.cum_certified_amount,
        b.cum_over_billing_pct,
        b.billing_to_progress_lag,
        pba.avg_project_payment_cycle_days,
        pba.peak_monthly_over_billing_pct,
        CASE WHEN e.cpi < 0.90 THEN 1 ELSE 0 END AS is_cpi_breach,
        CASE WHEN e.spi < 0.85 THEN 1 ELSE 0 END AS is_spi_breach,
        CASE
            WHEN b.cum_over_billing_pct > 10.0 OR pba.peak_monthly_over_billing_pct > 10.0
            THEN 1 ELSE 0
        END AS is_overbilling_breach,
        CASE WHEN pba.avg_project_payment_cycle_days > 45.0 THEN 1 ELSE 0 END AS is_payment_delay_breach
    FROM vw_monthly_evm_s_curve e
    INNER JOIN latest_month lm
        ON e.month_date = lm.max_month_date
    INNER JOIN vw_billing_reconciliation b
        ON e.project_id = b.project_id
        AND e.month_date = b.month_date
    INNER JOIN project_billing_agg pba
        ON e.project_id = pba.project_id
),
scored AS (
    SELECT
        ls.*,
        (
            ls.is_cpi_breach
            + ls.is_spi_breach
            + ls.is_overbilling_breach
            + ls.is_payment_delay_breach
        ) AS breach_count,
        ROUND(
            GREATEST(0.0, (0.95 - ls.cpi) * 100.0)
            + GREATEST(0.0, (0.90 - ls.spi) * 100.0)
            + GREATEST(0.0, ls.cum_over_billing_pct * 1.5)
            + GREATEST(0.0, (ls.avg_project_payment_cycle_days - 35.0) * 0.5),
            2
        ) AS risk_score,
        TRIM(
            BOTH '; ' FROM CONCAT_WS(
                '; ',
                CASE WHEN ls.is_cpi_breach = 1 THEN 'CPI < 0.90' ELSE NULL END,
                CASE WHEN ls.is_spi_breach = 1 THEN 'SPI < 0.85' ELSE NULL END,
                CASE WHEN ls.is_overbilling_breach = 1 THEN 'Over-billing > 10%' ELSE NULL END,
                CASE WHEN ls.is_payment_delay_breach = 1 THEN 'Payment Cycle > 45d' ELSE NULL END
            )
        ) AS risk_flags
    FROM latest_snapshot ls
)
SELECT
    RANK() OVER (
        ORDER BY s.breach_count DESC, s.risk_score DESC, s.cpi ASC, s.spi ASC
    ) AS risk_rank,
    s.project_id,
    s.project_code,
    s.project_name,
    s.sector,
    s.state_region,
    s.contractor_id,
    s.contractor_code,
    s.contractor_name,
    s.as_of_month,
    s.bac,
    s.pv_cum,
    s.ev_cum,
    s.ac_cum,
    s.spi,
    s.cpi,
    s.sv,
    s.cv,
    s.eac,
    s.vac,
    s.cum_claimed_amount,
    s.cum_certified_amount,
    s.cum_over_billing_pct,
    s.peak_monthly_over_billing_pct,
    s.billing_to_progress_lag,
    s.avg_project_payment_cycle_days,
    s.is_cpi_breach,
    s.is_spi_breach,
    s.is_overbilling_breach,
    s.is_payment_delay_breach,
    s.breach_count,
    s.risk_score,
    CASE WHEN s.risk_flags = '' THEN 'On Track' ELSE s.risk_flags END AS risk_flags,
    CASE
        WHEN s.breach_count >= 2 OR s.cpi < 0.85 OR s.spi < 0.80 THEN 'RED'
        WHEN s.breach_count = 1 THEN 'AMBER'
        ELSE 'GREEN'
    END AS rag_status
FROM scored s;
