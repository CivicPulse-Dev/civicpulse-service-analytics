-- =============================================================================
-- Purpose: DDL definition for feeder-fault outage cluster fact table
--          `fct_feeder_events` in DuckDB (BRD R15-R17).
-- Grain:   1 row per grouped known-feeder `NO SUPPLY` outage event (`event_id`).
-- Upstream Dependencies:
--   - Dimensions: `dim_feeder`, `dim_subdivision`
--   - Populated by `sql/transformations/02_build_feeder_events.sql`.
-- Assumptions & Provisional Rules:
--   - Built before `fct_dockets_enriched` so foreign-key references remain
--     consistent across deterministic rebuilds.
--   - Known-feeder 30-min clustering & provisional 80% closure threshold;
--     blank-feeder inference (`>= 20` dockets) remains disabled (`Open Point 2`).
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
