-- =============================================================================
-- Purpose: DDL definitions for CivicPulse Phase 1 warehouse configuration and
--          dimension tables in DuckDB.
-- Grain:
--   - ops_rule_config:      1 row per business/pipeline rule parameter key
--   - dim_category:         1 row per canonical complaint nature
--   - dim_subdivision:      1 row per canonical subdivision (+ UNALLOCATED)
--   - dim_calendar:         1 row per calendar date
--   - dim_feeder:           1 row per feeder_key (+ UNKNOWN)
--   - dim_planned_shutdown: 1 row per announced planned feeder shutdown window
-- Upstream Dependencies:
--   - Target SLA hours CSV (supplied externally or via synthetic test fixture)
--   - Confirmed client classifications (PR #5 / BRD Section 11 & Section 15)
-- Assumptions & Provisional Rules:
--   - Does NOT create or alter upstream ingestion table fct_dockets.
--   - Remaining 11 subdivisions default to area_class='OPEN' until written
--     client confirmation is provided (BRD Open Point 4 / PR #5 Section 2.4).
--   - dim_planned_shutdown remains empty until client supplies schedule (R20).
-- =============================================================================

CREATE TABLE IF NOT EXISTS ops_rule_config (
    config_key VARCHAR PRIMARY KEY,
    config_value VARCHAR NOT NULL,
    value_type VARCHAR NOT NULL,
    rule_status VARCHAR NOT NULL CHECK (rule_status IN ('CONFIRMED', 'PROVISIONAL', 'BLOCKED')),
    source_reference VARCHAR NOT NULL,
    notes VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_category (
    category_key VARCHAR PRIMARY KEY,
    canonical_nature VARCHAR NOT NULL UNIQUE,
    report_label VARCHAR NOT NULL,
    urban_target_hrs DOUBLE NOT NULL CHECK (urban_target_hrs > 0),
    rural_target_hrs DOUBLE NOT NULL CHECK (rural_target_hrs > 0),
    is_in_scope BOOLEAN NOT NULL,
    target_source VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_subdivision (
    subdivision_key VARCHAR PRIMARY KEY,
    subdivision_name VARCHAR NOT NULL,
    area_class VARCHAR NOT NULL CHECK (area_class IN ('URBAN', 'RURAL', 'OPEN', 'UNALLOCATED')),
    class_status VARCHAR NOT NULL CHECK (class_status IN ('CONFIRMED', 'OPEN', 'UNALLOCATED')),
    source_reference VARCHAR NOT NULL
);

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

CREATE TABLE IF NOT EXISTS dim_feeder (
    feeder_key VARCHAR PRIMARY KEY,
    feeder_code VARCHAR NOT NULL,
    subdivision_key VARCHAR NOT NULL,
    is_known_feeder BOOLEAN NOT NULL,
    can_cluster_events BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_planned_shutdown (
    shutdown_id VARCHAR PRIMARY KEY,
    feeder_key VARCHAR NOT NULL,
    subdivision_key VARCHAR NOT NULL,
    shutdown_start_ts TIMESTAMP NOT NULL,
    shutdown_end_ts TIMESTAMP NOT NULL,
    source_reference VARCHAR NOT NULL,
    CHECK (shutdown_end_ts >= shutdown_start_ts)
);
