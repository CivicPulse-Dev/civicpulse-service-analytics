-- =============================================================================
-- Purpose: DDL definition for enriched consumer docket fact table
--          `fct_dockets_enriched` in DuckDB (BRD R8, R10-R13, R18-R24).
-- Grain:   1 row per deduplicated in-scope complaint docket (`docket_no`).
-- Upstream Dependencies:
--   - Ingestion-owned table: `fct_dockets`
--   - Dimensions & parent fact: `dim_calendar`, `dim_category`, `dim_subdivision`,
--     `dim_feeder`, `fct_feeder_events`
--   - Populated by `sql/transformations/03_build_fct_dockets_enriched.sql`.
-- Assumptions & Provisional Rules:
--   - Does NOT modify upstream `fct_dockets`.
--   - `is_planned_shutdown` and `is_shift_change_close` remain nullable
--     BOOLEANs so unevaluated/unverified states stay explicitly `NULL` (`R20` /
--     PR #5 Section 2.6).
--   - Contains zero consumer PII (`CONSUMER_NAME`, `CONTACT` excluded).
-- =============================================================================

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
