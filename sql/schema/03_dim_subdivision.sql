-- =============================================================================
-- Purpose: DDL definition for subdivision classification dimension
--          `dim_subdivision` in DuckDB (BRD R8, R19).
-- Grain:   1 row per canonical `subdivision_key` (including `UNALLOCATED`).
-- Upstream Dependencies:
--   - Upstream `fct_dockets` distinct subdivisions, confirmed client list
--     (`BUTIBORI`, `HINGNA`, `KAMPTEE`), and optional explicit overrides.
-- Assumptions & Provisional Rules:
--   - Confirmed rural subdivisions (`BUTIBORI`, `HINGNA`, `KAMPTEE`) carry
--     `class_status = 'CONFIRMED'`.
--   - Mentor-advised R19 assumption scenarios (Scenario A / Scenario B) or
--     explicit overrides carry `class_status = 'ASSUMED'` until written client
--     confirmation arrives (never represented as client-confirmed).
--   - Unclassified subdivisions default to `area_class = 'OPEN'` and
--     `class_status = 'OPEN'` (BRD Open Point 4 / PR #5 Section 2.4).
--   - Blank/missing raw subdivisions map to `UNALLOCATED` (BRD Section 11.5).
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_subdivision (
    subdivision_key VARCHAR PRIMARY KEY,
    subdivision_name VARCHAR NOT NULL,
    area_class VARCHAR NOT NULL CHECK (area_class IN ('URBAN', 'RURAL', 'OPEN', 'UNALLOCATED')),
    class_status VARCHAR NOT NULL CHECK (class_status IN ('CONFIRMED', 'ASSUMED', 'OPEN', 'UNALLOCATED')),
    source_reference VARCHAR NOT NULL
);
