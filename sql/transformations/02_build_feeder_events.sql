-- =============================================================================
-- Purpose: Group in-scope NO SUPPLY dockets on the same known FEEDER within
--          the configured inter-docket gap (default 30 minutes) into
--          deterministic feeder-fault events (`fct_feeder_events`).
-- Grain:   1 row per feeder-fault event (`event_id`).
-- Upstream Dependencies:
--   - fct_dockets (ingestion-owned)
--   - dim_feeder, dim_subdivision, dim_category, ops_rule_config
--   - _wh_build_params (TEMP TABLE: as_of_cutoff_ts, cluster_gap_minutes,
--     restored_threshold_pct)
-- Assumptions & Provisional Rules:
--   - Blank/UNKNOWN feeders NEVER cluster into shared events (Open Point 2).
--   - Blank-feeder inferred attachment (>= 20 dockets) is intentionally DISABLED
--     until client confirms exact wording (has_inferred_dockets = FALSE).
--   - Event restoration timestamp uses CEIL(threshold * docket_count) ordered
--     closures (default 0.80 per PR #5 Section 2.3), evaluated up to
--     as_of_cutoff_ts for deterministic rebuilds.
--   - Only dockets evaluated with non-planned-shutdown status (or provisional
--     when shutdown list missing) participate; any docket matched to an active
--     planned shutdown in dim_planned_shutdown is excluded (R20).
-- =============================================================================

DELETE FROM fct_feeder_events;

WITH params AS (
    SELECT
        as_of_cutoff_ts,
        cluster_gap_minutes,
        restored_threshold_pct,
        planned_shutdown_loaded
    FROM _wh_build_params
    LIMIT 1
),
eligible_ns AS (
    SELECT
        d.docket_no,
        d.logged_at_ts,
        CASE
            WHEN d.closed_at_ts IS NOT NULL AND d.closed_at_ts <= p.as_of_cutoff_ts
                THEN d.closed_at_ts
            ELSE NULL
        END AS effective_closed_at_ts,
        d.feeder_key,
        d.subdivision_key,
        CASE
            WHEN d.cons_cat = 'AG' THEN 'RURAL'
            ELSE COALESCE(s.area_class, 'OPEN')
        END AS effective_area_class
    FROM fct_dockets AS d
    CROSS JOIN params AS p
    JOIN dim_feeder AS f
      ON f.feeder_key = d.feeder_key
    JOIN dim_subdivision AS s
      ON s.subdivision_key = d.subdivision_key
    WHERE d.nature_canonical = 'NO SUPPLY'
      AND d.logged_at_ts <= p.as_of_cutoff_ts
      AND f.can_cluster_events = TRUE
      AND NOT (
          p.planned_shutdown_loaded = TRUE
          AND EXISTS (
              SELECT 1
              FROM dim_planned_shutdown AS ps
              WHERE ps.feeder_key = d.feeder_key
                AND d.logged_at_ts BETWEEN ps.shutdown_start_ts AND ps.shutdown_end_ts
          )
      )
),
gaps AS (
    SELECT
        *,
        LAG(logged_at_ts) OVER (PARTITION BY feeder_key ORDER BY logged_at_ts ASC, docket_no ASC) AS prev_logged_at_ts
    FROM eligible_ns
),
cluster_flags AS (
    SELECT
        g.*,
        CASE
            WHEN prev_logged_at_ts IS NULL THEN 1
            WHEN (EPOCH(g.logged_at_ts - g.prev_logged_at_ts) / 60.0) > p.cluster_gap_minutes THEN 1
            ELSE 0
        END AS is_new_cluster
    FROM gaps AS g
    CROSS JOIN params AS p
),
clustered AS (
    SELECT
        *,
        SUM(is_new_cluster) OVER (PARTITION BY feeder_key ORDER BY logged_at_ts ASC, docket_no ASC) AS feeder_cluster_seq
    FROM cluster_flags
),
numbered_closures AS (
    SELECT
        c.*,
        CASE
            WHEN c.effective_closed_at_ts IS NOT NULL THEN
                ROW_NUMBER() OVER (
                    PARTITION BY c.feeder_key, c.feeder_cluster_seq
                    ORDER BY
                        CASE WHEN c.effective_closed_at_ts IS NULL THEN 1 ELSE 0 END ASC,
                        c.effective_closed_at_ts ASC,
                        c.docket_no ASC
                )
            ELSE NULL
        END AS closure_rank
    FROM clustered AS c
),
cluster_summary AS (
    SELECT
        feeder_key,
        feeder_cluster_seq,
        'EVT|' || feeder_key || '|' || STRFTIME(MIN(logged_at_ts), '%Y%m%dT%H%M%S') || '|' || CAST(feeder_cluster_seq AS VARCHAR) AS event_id,
        CASE
            WHEN COUNT(DISTINCT CASE WHEN subdivision_key <> 'UNALLOCATED' THEN subdivision_key END) = 1
                THEN MAX(CASE WHEN subdivision_key <> 'UNALLOCATED' THEN subdivision_key END)
            ELSE MAX(subdivision_key)
        END AS subdivision_key,
        CASE
            WHEN COUNT(DISTINCT effective_area_class) = 1 THEN MAX(effective_area_class)
            WHEN MIN(effective_area_class) IN ('OPEN', 'UNALLOCATED') OR MAX(effective_area_class) IN ('OPEN', 'UNALLOCATED') THEN 'OPEN'
            ELSE 'MIXED'
        END AS effective_area_class,
        MIN(logged_at_ts) AS first_docket_ts,
        MAX(logged_at_ts) AS last_docket_ts,
        COUNT(*) AS docket_count,
        COUNT(effective_closed_at_ts) AS closed_docket_count,
        CAST(CEIL(MAX(p.restored_threshold_pct) * COUNT(*)) AS BIGINT) AS required_closed_count,
        MAX(p.restored_threshold_pct) AS restored_threshold_pct
    FROM numbered_closures
    CROSS JOIN params AS p
    GROUP BY feeder_key, feeder_cluster_seq
),
restored_lookup AS (
    SELECT
        nc.feeder_key,
        nc.feeder_cluster_seq,
        MAX(CASE WHEN nc.closure_rank = cs.required_closed_count THEN nc.effective_closed_at_ts END) AS event_restored_ts
    FROM numbered_closures AS nc
    JOIN cluster_summary AS cs
      ON cs.feeder_key = nc.feeder_key
     AND cs.feeder_cluster_seq = nc.feeder_cluster_seq
    GROUP BY nc.feeder_key, nc.feeder_cluster_seq
),
ns_target AS (
    SELECT urban_target_hrs, rural_target_hrs
    FROM dim_category
    WHERE canonical_nature = 'NO SUPPLY'
    LIMIT 1
)
INSERT INTO fct_feeder_events
SELECT
    cs.event_id,
    cs.feeder_key,
    cs.subdivision_key,
    cs.effective_area_class,
    cs.first_docket_ts,
    cs.last_docket_ts,
    rl.event_restored_ts,
    cs.closed_docket_count,
    cs.docket_count,
    CASE
        WHEN rl.event_restored_ts IS NOT NULL
            THEN EPOCH(rl.event_restored_ts - cs.first_docket_ts) / 3600.0
        ELSE NULL
    END AS event_duration_hours,
    CASE
        WHEN cs.effective_area_class = 'URBAN' THEN t.urban_target_hrs
        WHEN cs.effective_area_class = 'RURAL' THEN t.rural_target_hrs
        ELSE NULL
    END AS allowed_hours,
    CASE
        WHEN rl.event_restored_ts IS NOT NULL AND cs.effective_area_class IN ('URBAN', 'RURAL') THEN
            (EPOCH(rl.event_restored_ts - cs.first_docket_ts) / 3600.0) <=
            (CASE WHEN cs.effective_area_class = 'URBAN' THEN t.urban_target_hrs ELSE t.rural_target_hrs END)
        ELSE NULL
    END AS is_within_standard,
    FALSE AS has_inferred_dockets,
    cs.restored_threshold_pct,
    'PROVISIONAL_KNOWN_FEEDERS_ONLY' AS rule_status,
    CASE
        WHEN rl.event_restored_ts IS NOT NULL THEN 'RESTORED'
        ELSE 'OPEN_PARTIAL'
    END AS event_status
FROM cluster_summary AS cs
JOIN restored_lookup AS rl
  ON rl.feeder_key = cs.feeder_key
 AND rl.feeder_cluster_seq = cs.feeder_cluster_seq
CROSS JOIN ns_target AS t
ORDER BY cs.first_docket_ts, cs.event_id;
