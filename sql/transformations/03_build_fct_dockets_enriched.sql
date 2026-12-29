-- =============================================================================
-- Purpose: Build enriched fact table `fct_dockets_enriched` from upstream
--          `fct_dockets`, resolving consumer/subdivision area class, targets,
--          shift-change flags, planned shutdown state, and feeder event links.
-- Grain:   1 row per deduplicated in-scope docket (`docket_no`).
-- Upstream Dependencies:
--   - fct_dockets (ingestion-owned)
--   - dim_category, dim_subdivision, dim_calendar, dim_feeder
--   - fct_feeder_events, dim_planned_shutdown
--   - _wh_build_params (as_of_cutoff_ts, timestamps_normalized_verified,
--     planned_shutdown_loaded)
-- Assumptions & Provisional Rules:
--   - Agricultural consumers (CONS_CAT='AG') receive RURAL SLA (`AG_OVERRIDE_RURAL`;
--     preserved pending separate client provenance confirmation).
--   - Unconfirmed subdivisions under `confirmed_only` remain 'OPEN' with
--     allowed_hours = NULL and sla_evaluation_status = 'UNKNOWN_AREA_CLASS'
--     (team/mentor assumptions carry area_class_source = 'SUBDIVISION_ASSUMED').
--   - When planned_shutdown_loaded = FALSE, is_planned_shutdown stays NULL and
--     evaluated closed rows carry 'EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED'.
--   - Shift-change batch-closing flags (00:00, 08:00, 16:00) evaluate to NULL
--     ('UNVERIFIED_TIMESTAMPS') unless timestamps_normalized_verified = TRUE.
--   - Restoration duration respects explicit as_of_cutoff_ts: dockets closed
--     after as_of_cutoff_ts are treated as pending as of that cutoff (R23).
-- =============================================================================

DELETE FROM fct_dockets_enriched;

WITH params AS (
    SELECT
        as_of_cutoff_ts,
        timestamps_normalized_verified,
        planned_shutdown_loaded
    FROM _wh_build_params
    LIMIT 1
),
base AS (
    SELECT
        d.docket_no,
        d.logged_at_ts,
        CASE
            WHEN d.closed_at_ts IS NOT NULL AND d.closed_at_ts <= p.as_of_cutoff_ts
                THEN d.closed_at_ts
            ELSE NULL
        END AS effective_closed_at_ts,
        CAST(d.logged_at_ts AS DATE) AS logged_date_key,
        CASE
            WHEN d.closed_at_ts IS NOT NULL AND d.closed_at_ts <= p.as_of_cutoff_ts
                THEN CAST(d.closed_at_ts AS DATE)
            ELSE NULL
        END AS closed_date_key,
        d.logged_year_month,
        c.category_key,
        d.nature_canonical,
        d.subdivision_key,
        CASE
            WHEN d.closed_at_ts IS NOT NULL AND d.closed_at_ts <= p.as_of_cutoff_ts
                THEN d.status_normalized
            WHEN d.closed_at_ts IS NOT NULL AND d.closed_at_ts > p.as_of_cutoff_ts
                THEN 'OPEN'
            ELSE d.status_normalized
        END AS status_at_cutoff,
        d.mode_normalized,
        d.feeder_key,
        d.cons_cat,
        CASE
            WHEN d.cons_cat = 'AG' THEN 'RURAL'
            ELSE s.area_class
        END AS effective_area_class,
        CASE
            WHEN d.cons_cat = 'AG' THEN 'AG_OVERRIDE_RURAL'
            WHEN s.class_status = 'CONFIRMED' THEN 'SUBDIVISION_CONFIRMED'
            WHEN s.class_status = 'ASSUMED' THEN 'SUBDIVISION_ASSUMED'
            WHEN s.area_class = 'UNALLOCATED' THEN 'UNALLOCATED'
            ELSE 'SUBDIVISION_OPEN'
        END AS area_class_source,
        CASE
            WHEN p.planned_shutdown_loaded = FALSE THEN NULL
            WHEN d.feeder_key = 'UNKNOWN' THEN FALSE
            ELSE EXISTS (
                SELECT 1
                FROM dim_planned_shutdown AS ps
                WHERE ps.feeder_key = d.feeder_key
                  AND d.logged_at_ts BETWEEN ps.shutdown_start_ts AND ps.shutdown_end_ts
            )
        END AS is_planned_shutdown,
        CASE
            WHEN p.planned_shutdown_loaded = FALSE THEN 'UNKNOWN_SHUTDOWN_LIST_MISSING'
            WHEN d.feeder_key = 'UNKNOWN' THEN 'NOT_APPLICABLE_UNKNOWN_FEEDER'
            WHEN EXISTS (
                SELECT 1
                FROM dim_planned_shutdown AS ps
                WHERE ps.feeder_key = d.feeder_key
                  AND d.logged_at_ts BETWEEN ps.shutdown_start_ts AND ps.shutdown_end_ts
            ) THEN 'EXCLUDED_PLANNED_SHUTDOWN'
            ELSE 'EVALUATED_NO_MATCH'
        END AS shutdown_status,
        c.urban_target_hrs,
        c.rural_target_hrs,
        e.event_id,
        d.audit_flags,
        d.source_file,
        d.load_batch_id,
        p.timestamps_normalized_verified,
        p.planned_shutdown_loaded
    FROM fct_dockets AS d
    CROSS JOIN params AS p
    JOIN dim_category AS c
      ON c.canonical_nature = d.nature_canonical
    JOIN dim_subdivision AS s
      ON s.subdivision_key = d.subdivision_key
    LEFT JOIN fct_feeder_events AS e
      ON d.nature_canonical = 'NO SUPPLY'
     AND e.feeder_key = d.feeder_key
     AND d.logged_at_ts BETWEEN e.first_docket_ts AND e.last_docket_ts
    WHERE d.logged_at_ts <= p.as_of_cutoff_ts
),
evaluated AS (
    SELECT
        b.*,
        CASE
            WHEN b.effective_closed_at_ts IS NULL THEN NULL
            WHEN NOT b.timestamps_normalized_verified THEN NULL
            ELSE STRFTIME(b.effective_closed_at_ts, '%H:%M:%S') IN ('00:00:00', '08:00:00', '16:00:00')
        END AS is_shift_change_close,
        CASE
            WHEN b.effective_closed_at_ts IS NULL THEN 'NOT_CLOSED'
            WHEN NOT b.timestamps_normalized_verified THEN 'UNVERIFIED_TIMESTAMPS'
            WHEN STRFTIME(b.effective_closed_at_ts, '%H:%M:%S') IN ('00:00:00', '08:00:00', '16:00:00')
                THEN 'FLAG_SHIFT_CHANGE_CLOSE'
            ELSE 'REGULAR_CLOSE'
        END AS shift_change_status,
        CASE
            WHEN b.effective_closed_at_ts IS NOT NULL
                THEN EPOCH(b.effective_closed_at_ts - b.logged_at_ts) / 3600.0
            ELSE NULL
        END AS restoration_hours,
        CASE
            WHEN b.effective_area_class = 'URBAN' THEN b.urban_target_hrs
            WHEN b.effective_area_class = 'RURAL' THEN b.rural_target_hrs
            ELSE NULL
        END AS allowed_hours
    FROM base AS b
)
INSERT INTO fct_dockets_enriched
SELECT
    docket_no,
    logged_at_ts,
    effective_closed_at_ts AS closed_at_ts,
    logged_date_key,
    closed_date_key,
    logged_year_month,
    category_key,
    nature_canonical,
    subdivision_key,
    status_at_cutoff AS status_normalized,
    mode_normalized,
    feeder_key,
    cons_cat,
    effective_area_class,
    area_class_source,
    is_planned_shutdown,
    shutdown_status,
    is_shift_change_close,
    shift_change_status,
    CASE WHEN is_planned_shutdown IS TRUE THEN NULL ELSE event_id END AS event_id,
    restoration_hours,
    allowed_hours,
    CASE
        WHEN is_planned_shutdown IS TRUE THEN NULL
        WHEN effective_closed_at_ts IS NULL THEN NULL
        WHEN allowed_hours IS NULL THEN NULL
        ELSE restoration_hours <= allowed_hours
    END AS is_within_standard,
    CASE
        WHEN is_planned_shutdown IS TRUE THEN 'EXCLUDED_PLANNED_SHUTDOWN'
        WHEN effective_area_class IN ('OPEN', 'UNALLOCATED') THEN 'UNKNOWN_AREA_CLASS'
        WHEN allowed_hours IS NULL THEN 'UNKNOWN_TARGET_MISSING'
        WHEN effective_closed_at_ts IS NULL THEN 'OPEN_PENDING'
        WHEN planned_shutdown_loaded = FALSE THEN 'EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED'
        ELSE 'EVALUATED'
    END AS sla_evaluation_status,
    audit_flags,
    source_file,
    load_batch_id
FROM evaluated
ORDER BY logged_at_ts, docket_no;
