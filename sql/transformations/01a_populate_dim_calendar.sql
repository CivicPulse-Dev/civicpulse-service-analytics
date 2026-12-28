-- =============================================================================
-- Purpose: Populate `dim_calendar` deterministically from upstream
--          `fct_dockets` bounds and explicit `as_of_cutoff_ts`.
-- Grain:   1 row per continuous calendar DATE spanning all observed
--          logged/closed dates and `as_of_cutoff_ts`.
-- Upstream Dependencies:
--   - `fct_dockets` (ingestion-owned)
--   - `_wh_build_params` (TEMP TABLE providing `as_of_cutoff_ts`)
-- Assumptions & Provisional Rules:
--   - Calendar bounds derive strictly from data and explicit cutoff (never
--     `CURRENT_DATE` / system clock).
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
