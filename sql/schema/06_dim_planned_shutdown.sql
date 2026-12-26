-- =============================================================================
-- Purpose: DDL definition for announced planned feeder shutdown exclusion
--          table `dim_planned_shutdown` in DuckDB (BRD R20).
-- Grain:   1 row per announced planned feeder shutdown window (`shutdown_id`).
-- Upstream Dependencies:
--   - External client planned-shutdown schedule (`planned_shutdown_df`).
-- Assumptions & Provisional Rules:
--   - Remains empty until client supplies the planned shutdown log (R20); while
--     empty, `is_planned_shutdown` on enriched dockets stays `NULL`.
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_planned_shutdown (
    shutdown_id VARCHAR PRIMARY KEY,
    feeder_key VARCHAR NOT NULL,
    subdivision_key VARCHAR NOT NULL,
    shutdown_start_ts TIMESTAMP NOT NULL,
    shutdown_end_ts TIMESTAMP NOT NULL,
    source_reference VARCHAR NOT NULL,
    CHECK (shutdown_end_ts >= shutdown_start_ts)
);
