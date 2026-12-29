-- =============================================================================
-- Purpose: DDL definition for subdivision classification dimension
--          `dim_subdivision` in DuckDB (BRD R8, R19).
-- Grain:   1 row per canonical `subdivision_key` (including `UNALLOCATED`).
-- Upstream Dependencies:
--   - Upstream `fct_dockets` distinct subdivisions and explicit R19 scenarios /
--     overrides (no subdivisions are currently client-confirmed in writing).
-- Assumptions & Provisional Rules:
--   - `class_status = 'CONFIRMED'` is reserved strictly for subdivisions backed
--     by written client confirmation (none hardcoded currently).
--   - Team/mentor R19 assumptions (`three_rural_assumed_only`, Scenario A,
--     Scenario B) or explicit overrides carry `class_status = 'ASSUMED'` until
--     written client confirmation arrives.
--   - Unclassified subdivisions default to `area_class = 'OPEN'` and
--     `class_status = 'OPEN'` (BRD Open Point 4).
--   - Blank/missing raw subdivisions map to `UNALLOCATED` (BRD Section 11.5).
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_subdivision (
    subdivision_key VARCHAR PRIMARY KEY,
    subdivision_name VARCHAR NOT NULL,
    area_class VARCHAR NOT NULL CHECK (area_class IN ('URBAN', 'RURAL', 'OPEN', 'UNALLOCATED')),
    class_status VARCHAR NOT NULL CHECK (class_status IN ('CONFIRMED', 'ASSUMED', 'OPEN', 'UNALLOCATED')),
    source_reference VARCHAR NOT NULL
);
