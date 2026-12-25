-- =============================================================================
-- Purpose: Centralized feeder-fault event KPI view (BRD R15-R17).
-- Grain:   1 row per (subdivision_key, effective_area_class).
-- Upstream Dependencies:
--   - fct_feeder_events
-- Assumptions & Provisional Rules:
--   - Covers known-feeder clusters only; blank-feeder attachment remains
--     disabled pending client confirmation (Open Point 2).
--   - Restoration threshold defaults to 80% closed dockets per PR #5 Section 2.3.
-- =============================================================================

CREATE OR REPLACE VIEW vw_feeder_event_kpis AS
SELECT
    subdivision_key,
    effective_area_class,
    COUNT(*) AS event_count,
    SUM(docket_count) AS linked_docket_count,
    SUM(CASE WHEN allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_event_count,
    SUM(CASE WHEN allowed_hours IS NULL THEN 1 ELSE 0 END) AS unknown_eligibility_event_count,
    SUM(CASE WHEN event_status = 'RESTORED' AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_restored_event_count,
    SUM(CASE WHEN event_status = 'RESTORED' THEN 1 ELSE 0 END) AS restored_event_count,
    SUM(CASE WHEN event_status = 'OPEN_PARTIAL' THEN 1 ELSE 0 END) AS open_partial_event_count,
    SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_event_count,
    SUM(CASE WHEN is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_event_count,
    ROUND(
        100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN allowed_hours IS NOT NULL THEN 1 ELSE 0 END), 0),
        1
    ) AS pct_events_within_std,
    ROUND(
        100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN is_within_standard IS NOT NULL THEN 1 ELSE 0 END), 0),
        1
    ) AS pct_restored_events_within_std,
    ROUND(MEDIAN(event_duration_hours), 2) AS median_event_duration_hours,
    ROUND(QUANTILE_CONT(event_duration_hours, 0.90), 2) AS p90_event_duration_hours
FROM fct_feeder_events
GROUP BY subdivision_key, effective_area_class
ORDER BY subdivision_key, effective_area_class;
