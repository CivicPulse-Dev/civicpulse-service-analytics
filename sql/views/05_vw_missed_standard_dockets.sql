-- =============================================================================
-- Purpose: PII-free audit list of closed dockets exceeding their applicable
--          restoration SLA standard by subdivision and month (BRD R21).
-- Grain:   1 row per missed-standard docket_no.
-- Upstream Dependencies:
--   - fct_dockets_enriched
-- Assumptions & Provisional Rules:
--   - Contains zero consumer PII (docket_no and operational attributes only).
--   - Excludes dockets matching confirmed planned shutdowns (is_planned_shutdown = TRUE).
--   - Includes provisional status column when shutdown list is unavailable.
-- =============================================================================

CREATE OR REPLACE VIEW vw_missed_standard_dockets AS
SELECT
    docket_no,
    logged_year_month,
    subdivision_key,
    effective_area_class,
    area_class_source,
    nature_canonical,
    cons_cat,
    feeder_key,
    event_id,
    logged_at_ts,
    closed_at_ts,
    ROUND(restoration_hours, 2) AS restoration_hours,
    allowed_hours,
    ROUND(restoration_hours - allowed_hours, 2) AS hours_beyond_standard,
    is_shift_change_close,
    shift_change_status,
    shutdown_status,
    sla_evaluation_status,
    source_file
FROM fct_dockets_enriched
WHERE is_within_standard IS FALSE
ORDER BY logged_year_month, subdivision_key, hours_beyond_standard DESC, docket_no;
