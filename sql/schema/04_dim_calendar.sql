-- =============================================================================
-- Purpose: DDL definition for continuous calendar dimension `dim_calendar` in
--          DuckDB supporting daily EOD snapshots and ISO weekly reports (R8).
-- Grain:   1 row per calendar date (`date_key`).
-- Upstream Dependencies:
--   - Populated by `sql/transformations/01a_populate_dim_calendar.sql`.
-- Assumptions & Provisional Rules:
--   - Uses ISO calendar weeks (Monday `week_start_date` to Sunday
--     `week_ending_date`) and explicit `as_of_cutoff_ts` bounds (no system clock).
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_calendar (
    date_key DATE PRIMARY KEY,
    year_num INTEGER NOT NULL,
    month_num INTEGER NOT NULL,
    year_month VARCHAR NOT NULL,
    week_start_date DATE NOT NULL,
    week_ending_date DATE NOT NULL,
    day_of_week INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL,
    is_monsoon_season BOOLEAN NOT NULL
);
