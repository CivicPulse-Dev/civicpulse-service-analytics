-- =============================================================================
-- Purpose: DDL definition for feeder dimension `dim_feeder` in DuckDB supporting
--          known-feeder outage event clustering (BRD R15-R17).
-- Grain:   1 row per canonical `feeder_key` (always includes `'UNKNOWN'`).
-- Upstream Dependencies:
--   - Populated by `sql/transformations/01b_populate_dim_feeder.sql` from
--     upstream `fct_dockets`.
-- Assumptions & Provisional Rules:
--   - `'UNKNOWN'` feeder carries `can_cluster_events = FALSE` so blank/unknown
--     feeders never cluster into shared feeder-fault events (`Open Point 2`).
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_feeder (
    feeder_key VARCHAR PRIMARY KEY,
    feeder_code VARCHAR NOT NULL,
    subdivision_key VARCHAR NOT NULL,
    is_known_feeder BOOLEAN NOT NULL,
    can_cluster_events BOOLEAN NOT NULL
);
