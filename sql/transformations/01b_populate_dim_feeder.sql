-- =============================================================================
-- Purpose: Populate `dim_feeder` deterministically from distinct feeder keys
--          observed in upstream `fct_dockets`.
-- Grain:   1 row per distinct `feeder_key` (always includes `'UNKNOWN'` with
--          `can_cluster_events = FALSE`).
-- Upstream Dependencies:
--   - `fct_dockets` (ingestion-owned)
-- Assumptions & Provisional Rules:
--   - Missing/unknown feeder codes (`'UNKNOWN'`) never cluster into shared
--     outage events (`Open Point 2` blank-feeder inference remains disabled).
-- =============================================================================

DELETE FROM dim_feeder;

WITH observed_feeders AS (
    SELECT
        feeder_key,
        CASE
            WHEN feeder_key = 'UNKNOWN' THEN 'UNALLOCATED'
            WHEN COUNT(DISTINCT CASE WHEN subdivision_key <> 'UNALLOCATED' THEN subdivision_key END) = 1
                THEN MAX(CASE WHEN subdivision_key <> 'UNALLOCATED' THEN subdivision_key END)
            ELSE 'UNALLOCATED'
        END AS inferred_subdivision_key
    FROM fct_dockets
    GROUP BY feeder_key
    UNION ALL
    SELECT 'UNKNOWN' AS feeder_key, 'UNALLOCATED' AS inferred_subdivision_key
    WHERE NOT EXISTS (SELECT 1 FROM fct_dockets WHERE feeder_key = 'UNKNOWN')
)
INSERT INTO dim_feeder
SELECT
    feeder_key,
    feeder_key AS feeder_code,
    inferred_subdivision_key AS subdivision_key,
    (feeder_key <> 'UNKNOWN') AS is_known_feeder,
    (feeder_key <> 'UNKNOWN') AS can_cluster_events
FROM observed_feeders
ORDER BY feeder_key;
