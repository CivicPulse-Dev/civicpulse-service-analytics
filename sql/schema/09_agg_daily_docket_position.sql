-- =============================================================================
-- Purpose: DDL definition for daily end-of-day analytical aggregate table
--          `agg_daily_docket_position` in DuckDB (BRD R9, R11, R14).
-- Grain:   1 row per `(date_key, subdivision_key, effective_area_class,
--          nature_canonical)`.
-- Upstream Dependencies:
--   - `dim_calendar`, `dim_subdivision`, `fct_dockets_enriched`
--   - Populated by `sql/transformations/04_build_agg_daily_docket_position.sql`.
-- Assumptions & Provisional Rules:
--   - Partitioning by `effective_area_class` preserves `AG_OVERRIDE -> RURAL`
--     area filtering without double counting across subdivision totals.
--   - Backlog aging bands (`0-1d`, `1-3d`, `3-7d`, `>7d`) remain provisional
--     per PR #5 Section 6.
-- =============================================================================

CREATE TABLE IF NOT EXISTS agg_daily_docket_position (
    date_key DATE NOT NULL REFERENCES dim_calendar(date_key),
    subdivision_key VARCHAR NOT NULL REFERENCES dim_subdivision(subdivision_key),
    effective_area_class VARCHAR NOT NULL CHECK (effective_area_class IN ('URBAN', 'RURAL', 'OPEN', 'UNALLOCATED')),
    nature_canonical VARCHAR NOT NULL,
    opened_count BIGINT NOT NULL,
    closed_count BIGINT NOT NULL,
    still_open_eod_count BIGINT NOT NULL,
    open_beyond_std_eod_count BIGINT NOT NULL,
    open_unknown_std_eod_count BIGINT NOT NULL,
    age_0_to_1d_count BIGINT NOT NULL,
    age_1_to_3d_count BIGINT NOT NULL,
    age_3_to_7d_count BIGINT NOT NULL,
    age_over_7d_count BIGINT NOT NULL,
    avg_open_age_hours DOUBLE,
    max_open_age_hours DOUBLE,
    as_of_cutoff_ts TIMESTAMP NOT NULL,
    PRIMARY KEY (date_key, subdivision_key, effective_area_class, nature_canonical)
);
