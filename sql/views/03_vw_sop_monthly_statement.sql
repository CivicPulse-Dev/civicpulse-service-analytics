-- =============================================================================
-- Purpose: Standards of Performance Monthly Statement views matching
--          VUVL_report_formats.pdf (p. 2) and BRD R22-R24, including invariant
--          month-end closure snapshots (`month_end_ts`) so loading later
--          months never alters prior monthly statements (BRD R23).
-- Grain:
--   - vw_sop_monthly_statement:      1 row per (logged_year_month, nature_canonical)
--   - vw_sop_monthly_by_subdivision: 1 row per (logged_year_month, subdivision_key, effective_area_class, nature_canonical)
-- Upstream Dependencies:
--   - fct_dockets_enriched, dim_category, ops_rule_config
-- Assumptions & Provisional Rules:
--   - Uses month-end snapshot status: dockets closed AFTER month_end_ts are
--     reported as `pending` in their logged month (R23 / PR #5 Section 6).
--   - % within std. = ROUND(100.0 * within_std / NULLIF(received_eligible, 0), 2)
--     per VUVL_report_formats.pdf (p. 2) and BRD Section 11.8.
--   - Dockets with unknown allowed_hours (e.g., OPEN subdivisions) and confirmed
--     planned shutdowns are tracked explicitly in `unknown_eligibility` and
--     `excluded_shutdown`, separate from `received_eligible`.
-- =============================================================================

CREATE OR REPLACE VIEW vw_sop_monthly_statement AS
WITH cutoff AS (
    SELECT CAST(config_value AS TIMESTAMP) AS as_of_cutoff_ts
    FROM ops_rule_config
    WHERE config_key = 'as_of_cutoff_ts'
    LIMIT 1
),
monthly_status AS (
    SELECT
        f.logged_year_month,
        f.nature_canonical,
        c.report_label,
        f.allowed_hours,
        f.is_planned_shutdown,
        f.restoration_hours,
        f.closed_at_ts,
        LEAST(
            CAST(LAST_DAY(STRPTIME(f.logged_year_month || '-01', '%Y-%m-%d')::DATE) AS TIMESTAMP)
            + INTERVAL '23 hours 59 minutes 59.999999 seconds',
            co.as_of_cutoff_ts
        ) AS month_end_ts
    FROM fct_dockets_enriched AS f
    JOIN dim_category AS c
      ON c.category_key = f.category_key
    CROSS JOIN cutoff AS co
),
classified AS (
    SELECT
        logged_year_month,
        nature_canonical,
        report_label,
        CASE
            WHEN is_planned_shutdown IS TRUE THEN 'EXCLUDED_SHUTDOWN'
            WHEN allowed_hours IS NULL THEN 'UNKNOWN_ELIGIBILITY'
            WHEN closed_at_ts IS NULL OR closed_at_ts > month_end_ts THEN 'PENDING'
            WHEN restoration_hours <= allowed_hours THEN 'WITHIN_STD'
            ELSE 'LATE'
        END AS sop_bucket
    FROM monthly_status
)
SELECT
    logged_year_month,
    nature_canonical,
    report_label,
    COUNT(*) AS total_logged_in_scope,
    SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE', 'PENDING') THEN 1 ELSE 0 END) AS received,
    SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE', 'PENDING') THEN 1 ELSE 0 END) AS eligible_received_count,
    SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE') THEN 1 ELSE 0 END) AS evaluated_closed_count,
    SUM(CASE WHEN sop_bucket = 'WITHIN_STD' THEN 1 ELSE 0 END) AS within_std,
    SUM(CASE WHEN sop_bucket = 'LATE' THEN 1 ELSE 0 END) AS late,
    SUM(CASE WHEN sop_bucket = 'PENDING' THEN 1 ELSE 0 END) AS pending,
    SUM(CASE WHEN sop_bucket = 'UNKNOWN_ELIGIBILITY' THEN 1 ELSE 0 END) AS unknown_eligibility,
    SUM(CASE WHEN sop_bucket = 'EXCLUDED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown,
    ROUND(
        100.0 * SUM(CASE WHEN sop_bucket = 'WITHIN_STD' THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE', 'PENDING') THEN 1 ELSE 0 END), 0),
        2
    ) AS pct_within_std
FROM classified
GROUP BY logged_year_month, nature_canonical, report_label
ORDER BY logged_year_month, nature_canonical;

CREATE OR REPLACE VIEW vw_sop_monthly_by_subdivision AS
WITH cutoff AS (
    SELECT CAST(config_value AS TIMESTAMP) AS as_of_cutoff_ts
    FROM ops_rule_config
    WHERE config_key = 'as_of_cutoff_ts'
    LIMIT 1
),
monthly_status AS (
    SELECT
        f.logged_year_month,
        f.subdivision_key,
        f.effective_area_class,
        f.nature_canonical,
        f.allowed_hours,
        f.is_planned_shutdown,
        f.restoration_hours,
        f.closed_at_ts,
        LEAST(
            CAST(LAST_DAY(STRPTIME(f.logged_year_month || '-01', '%Y-%m-%d')::DATE) AS TIMESTAMP)
            + INTERVAL '23 hours 59 minutes 59.999999 seconds',
            co.as_of_cutoff_ts
        ) AS month_end_ts
    FROM fct_dockets_enriched AS f
    CROSS JOIN cutoff AS co
),
classified AS (
    SELECT
        logged_year_month,
        subdivision_key,
        effective_area_class,
        nature_canonical,
        CASE
            WHEN is_planned_shutdown IS TRUE THEN 'EXCLUDED_SHUTDOWN'
            WHEN allowed_hours IS NULL THEN 'UNKNOWN_ELIGIBILITY'
            WHEN closed_at_ts IS NULL OR closed_at_ts > month_end_ts THEN 'PENDING'
            WHEN restoration_hours <= allowed_hours THEN 'WITHIN_STD'
            ELSE 'LATE'
        END AS sop_bucket
    FROM monthly_status
)
SELECT
    logged_year_month,
    subdivision_key,
    effective_area_class,
    nature_canonical,
    COUNT(*) AS total_logged_in_scope,
    SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE', 'PENDING') THEN 1 ELSE 0 END) AS received,
    SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE', 'PENDING') THEN 1 ELSE 0 END) AS eligible_received_count,
    SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE') THEN 1 ELSE 0 END) AS evaluated_closed_count,
    SUM(CASE WHEN sop_bucket = 'WITHIN_STD' THEN 1 ELSE 0 END) AS within_std,
    SUM(CASE WHEN sop_bucket = 'LATE' THEN 1 ELSE 0 END) AS late,
    SUM(CASE WHEN sop_bucket = 'PENDING' THEN 1 ELSE 0 END) AS pending,
    SUM(CASE WHEN sop_bucket = 'UNKNOWN_ELIGIBILITY' THEN 1 ELSE 0 END) AS unknown_eligibility,
    SUM(CASE WHEN sop_bucket = 'EXCLUDED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown,
    ROUND(
        100.0 * SUM(CASE WHEN sop_bucket = 'WITHIN_STD' THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN sop_bucket IN ('WITHIN_STD', 'LATE', 'PENDING') THEN 1 ELSE 0 END), 0),
        2
    ) AS pct_within_std
FROM classified
GROUP BY logged_year_month, subdivision_key, effective_area_class, nature_canonical
ORDER BY logged_year_month, subdivision_key, nature_canonical;
