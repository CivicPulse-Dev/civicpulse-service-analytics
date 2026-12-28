-- =============================================================================
-- Purpose: DDL definition for canonical complaint category SLA target table
--          `dim_category` in DuckDB (BRD R8, R18).
-- Grain:   1 row per canonical complaint nature (`category_key` /
--          `canonical_nature`).
-- Upstream Dependencies:
--   - Target SLA hours CSV (`VUVL_dockets_targets.csv` or synthetic fixture).
-- Assumptions & Provisional Rules:
--   - Stores both `urban_target_hrs` and `rural_target_hrs` cleanly so
--     agricultural overrides (`AG_OVERRIDE -> RURAL`) apply rural targets.
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_category (
    category_key VARCHAR PRIMARY KEY,
    canonical_nature VARCHAR NOT NULL UNIQUE,
    report_label VARCHAR NOT NULL,
    urban_target_hrs DOUBLE NOT NULL CHECK (urban_target_hrs > 0),
    rural_target_hrs DOUBLE NOT NULL CHECK (rural_target_hrs > 0),
    is_in_scope BOOLEAN NOT NULL,
    target_source VARCHAR NOT NULL
);
