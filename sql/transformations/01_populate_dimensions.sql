-- =============================================================================
-- Purpose: Populate dim_calendar and dim_feeder deterministically from
--          upstream fct_dockets and staging build parameters.
-- Grain:
--   - dim_calendar: 1 row per continuous calendar DATE spanning all observed
--     logged/closed dates and the explicit as_of_cutoff_ts.
--   - dim_feeder:   1 row per distinct feeder_key in fct_dockets (always
--     including 'UNKNOWN' with can_cluster_events = FALSE).
-- Upstream Dependencies:
--   - fct_dockets (ingestion-owned)
--   - _wh_build_params (TEMP TABLE populated by warehouse orchestrator with
--     column as_of_cutoff_ts TIMESTAMP)
-- Assumptions & Provisional Rules:
--   - Missing feeder code ('UNKNOWN') never clusters into shared fault events.
--   - Calendar bounds derive strictly from data and explicit cutoff (no CURRENT_DATE).
-- =============================================================================

DELETE FROM dim_calendar;

WITH bounds AS (
    SELECT
        COALESCE(
            MIN(CAST(logged_at_ts AS DATE)),
            CAST((SELECT as_of_cutoff_ts FROM _wh_build_params LIMIT 1) AS DATE)
        ) AS min_date,
        GREATEST(
            COALESCE(MAX(CAST(logged_at_ts AS DATE)), DATE '2025-11-01'),
            COALESCE(MAX(CAST(closed_at_ts AS DATE)), DATE '2025-11-01'),
            CAST((SELECT as_of_cutoff_ts FROM _wh_build_params LIMIT 1) AS DATE)
        ) AS max_date
    FROM fct_dockets
),
dates AS (
    SELECT UNNEST(GENERATE_SERIES(min_date, max_date, INTERVAL 1 DAY))::DATE AS date_key
    FROM bounds
)
INSERT INTO dim_calendar
SELECT
    date_key,
    EXTRACT(YEAR FROM date_key)::INTEGER AS year_num,
    EXTRACT(MONTH FROM date_key)::INTEGER AS month_num,
    STRFTIME(date_key, '%Y-%m') AS year_month,
    DATE_TRUNC('week', date_key)::DATE AS week_start_date,
    (DATE_TRUNC('week', date_key) + INTERVAL 6 DAY)::DATE AS week_ending_date,
    ISODOW(date_key)::INTEGER AS day_of_week,
    ISODOW(date_key) IN (6, 7) AS is_weekend,
    EXTRACT(MONTH FROM date_key) IN (6, 7, 8, 9) AS is_monsoon_season
FROM dates
ORDER BY date_key;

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
