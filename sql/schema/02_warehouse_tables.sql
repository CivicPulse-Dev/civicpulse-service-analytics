-- =============================================================================
-- Purpose: DDL definitions for downstream analytical fact and daily summary
--          tables built from ingestion-owned fct_dockets.
-- Grain:
--   - fct_feeder_events:          1 row per grouped NO SUPPLY feeder fault event
--   - fct_dockets_enriched:       1 row per deduplicated in-scope docket_no
--   - agg_daily_docket_position:  1 row per (date_key, subdivision_key, effective_area_class, nature_canonical)
-- Upstream Dependencies:
--   - Ingestion-owned table: fct_dockets (MUST exist prior to warehouse build)
--   - Dimension & config tables in sql/schema/01_dimensions.sql
-- Assumptions & Provisional Rules:
--   - Builds dimensions and events before fct_dockets_enriched so foreign-key
--     relationships remain consistent across full rebuilds.
--   - is_planned_shutdown and is_shift_change_close are nullable BOOLEANs so
--     unevaluated/unverified states remain explicitly NULL rather than FALSE.
-- =============================================================================

CREATE TABLE IF NOT EXISTS fct_feeder_events (
    event_id VARCHAR PRIMARY KEY,
    feeder_key VARCHAR NOT NULL REFERENCES dim_feeder(feeder_key),
    subdivision_key VARCHAR NOT NULL REFERENCES dim_subdivision(subdivision_key),
    effective_area_class VARCHAR NOT NULL CHECK (effective_area_class IN ('URBAN', 'RURAL', 'OPEN', 'UNALLOCATED', 'MIXED')),
    first_docket_ts TIMESTAMP NOT NULL,
    last_docket_ts TIMESTAMP NOT NULL,
    event_restored_ts TIMESTAMP,
    closed_docket_count BIGINT NOT NULL,
    docket_count BIGINT NOT NULL CHECK (docket_count >= 1),
    event_duration_hours DOUBLE,
    allowed_hours DOUBLE,
    is_within_standard BOOLEAN,
    has_inferred_dockets BOOLEAN NOT NULL,
    restored_threshold_pct DOUBLE NOT NULL,
    rule_status VARCHAR NOT NULL,
    event_status VARCHAR NOT NULL CHECK (event_status IN ('RESTORED', 'OPEN_PARTIAL'))
);

CREATE TABLE IF NOT EXISTS fct_dockets_enriched (
    docket_no VARCHAR PRIMARY KEY,
    logged_at_ts TIMESTAMP NOT NULL,
    closed_at_ts TIMESTAMP,
    logged_date_key DATE NOT NULL REFERENCES dim_calendar(date_key),
    closed_date_key DATE,
    logged_year_month VARCHAR NOT NULL,
    category_key VARCHAR NOT NULL REFERENCES dim_category(category_key),
    nature_canonical VARCHAR NOT NULL,
    subdivision_key VARCHAR NOT NULL REFERENCES dim_subdivision(subdivision_key),
    status_normalized VARCHAR NOT NULL,
    mode_normalized VARCHAR NOT NULL,
    feeder_key VARCHAR NOT NULL REFERENCES dim_feeder(feeder_key),
    cons_cat VARCHAR NOT NULL,
    effective_area_class VARCHAR NOT NULL CHECK (effective_area_class IN ('URBAN', 'RURAL', 'OPEN', 'UNALLOCATED')),
    area_class_source VARCHAR NOT NULL,
    is_planned_shutdown BOOLEAN,
    shutdown_status VARCHAR NOT NULL,
    is_shift_change_close BOOLEAN,
    shift_change_status VARCHAR NOT NULL,
    event_id VARCHAR REFERENCES fct_feeder_events(event_id),
    restoration_hours DOUBLE,
    allowed_hours DOUBLE,
    is_within_standard BOOLEAN,
    sla_evaluation_status VARCHAR NOT NULL,
    audit_flags VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    load_batch_id VARCHAR NOT NULL
);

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
