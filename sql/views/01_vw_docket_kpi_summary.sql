-- =============================================================================
-- Purpose: Centralized analytical KPI views across evaluated dockets,
--          excluding confirmed planned shutdowns from SLA denominators and
--          comparing ALL_EVALUATED vs EXCLUDING_SHIFT_CHANGE (R10-R13, R26).
-- Grain:
--   - vw_docket_kpi_summary:      1 row per (effective_area_class, shift_change_variant)
--   - vw_subdivision_performance: 1 row per (subdivision_key, effective_area_class)
-- Upstream Dependencies:
--   - fct_dockets_enriched
-- Assumptions & Provisional Rules:
--   - Excluded dockets (is_planned_shutdown = TRUE) and unknown-area-class
--     dockets (allowed_hours IS NULL) are counted separately so compliance
--     shares never silently assume classifications for OPEN subdivisions.
--   - Dashboard compliance percentages round to 1 decimal place (BRD 11.8);
--     zero denominators yield NULL rather than 0.0.
--   - Explicit SLA denominator reconciliation:
--       volume_received = eligible_received_count + unknown_eligibility_count + excluded_shutdown_count
--       eligible_received_count = evaluated_closed_count + open_pending_evaluated_count
--       evaluated_closed_count  = within_std_count + late_count
--       pct_within_std_of_received = within_std_count / eligible_received_count
--       pct_within_std_of_closed   = within_std_count / evaluated_closed_count
--   - EXCLUDING_SHIFT_CHANGE omits dockets where is_shift_change_close IS TRUE
--     and leaves non-closed/verified rows evaluated cleanly.
-- =============================================================================

CREATE OR REPLACE VIEW vw_docket_kpi_summary AS
WITH variants AS (
    SELECT 'ALL_EVALUATED' AS shift_change_variant
    UNION ALL
    SELECT 'EXCLUDING_SHIFT_CHANGE' AS shift_change_variant
),
filtered AS (
    SELECT
        v.shift_change_variant,
        f.*
    FROM variants AS v
    CROSS JOIN fct_dockets_enriched AS f
    WHERE v.shift_change_variant = 'ALL_EVALUATED'
       OR COALESCE(f.is_shift_change_close, FALSE) = FALSE
)
SELECT
    effective_area_class,
    shift_change_variant,
    COUNT(*) AS volume_received,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_received_count,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND closed_at_ts IS NOT NULL AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_closed_count,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND closed_at_ts IS NULL AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS open_pending_evaluated_count,
    SUM(CASE WHEN sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unknown_eligibility_count,
    SUM(CASE WHEN sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown_count,
    SUM(CASE WHEN sla_evaluation_status = 'EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED' THEN 1 ELSE 0 END) AS provisional_shutdown_unchecked_count,
    SUM(CASE WHEN is_shift_change_close IS TRUE THEN 1 ELSE 0 END) AS shift_change_close_count,
    SUM(CASE WHEN shift_change_status = 'UNVERIFIED_TIMESTAMPS' THEN 1 ELSE 0 END) AS unverified_timestamp_close_count,
    SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_count,
    SUM(CASE WHEN is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_count,
    ROUND(
        100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
        / NULLIF(
            SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END),
            0
        ),
        1
    ) AS pct_within_std_of_received,
    ROUND(
        100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
        / NULLIF(
            SUM(CASE WHEN is_within_standard IS NOT NULL THEN 1 ELSE 0 END),
            0
        ),
        1
    ) AS pct_within_std_of_closed,
    ROUND(
        MEDIAN(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE THEN restoration_hours END),
        2
    ) AS median_restoration_hours,
    ROUND(
        QUANTILE_CONT(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE THEN restoration_hours END, 0.90),
        2
    ) AS p90_restoration_hours
FROM filtered
GROUP BY effective_area_class, shift_change_variant
ORDER BY effective_area_class, shift_change_variant;

CREATE OR REPLACE VIEW vw_subdivision_performance AS
SELECT
    subdivision_key,
    effective_area_class,
    COUNT(*) AS volume_received,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_received_count,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND closed_at_ts IS NOT NULL AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_closed_count,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND closed_at_ts IS NULL AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS open_pending_evaluated_count,
    SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND closed_at_ts IS NULL THEN 1 ELSE 0 END) AS open_pending_count,
    SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_count,
    SUM(CASE WHEN is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_count,
    SUM(CASE WHEN sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unknown_eligibility_count,
    SUM(CASE WHEN sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown_count,
    ROUND(
        100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
        / NULLIF(
            SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END),
            0
        ),
        1
    ) AS pct_within_std_of_received,
    ROUND(
        100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
        / NULLIF(
            SUM(CASE WHEN is_within_standard IS NOT NULL THEN 1 ELSE 0 END),
            0
        ),
        1
    ) AS pct_within_std_of_closed,
    ROUND(
        MEDIAN(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE THEN restoration_hours END),
        2
    ) AS median_restoration_hours,
    ROUND(
        QUANTILE_CONT(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE THEN restoration_hours END, 0.90),
        2
    ) AS p90_restoration_hours
FROM fct_dockets_enriched
GROUP BY subdivision_key, effective_area_class
ORDER BY pct_within_std_of_received ASC NULLS LAST, late_count DESC, subdivision_key, effective_area_class;
