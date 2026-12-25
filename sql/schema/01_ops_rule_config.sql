-- =============================================================================
-- Purpose: DDL definition for CivicPulse Phase 1 rule governance and runtime
--          parameter table `ops_rule_config` in DuckDB.
-- Grain:   1 row per business/pipeline rule parameter key (`config_key`).
-- Upstream Dependencies:
--   - Populated by warehouse builder (`pipeline/warehouse.py`) from confirmed
--     and provisional build settings.
-- Assumptions & Provisional Rules:
--   - Explicitly records `rule_status` ('CONFIRMED', 'PROVISIONAL', 'BLOCKED')
--     for audit traceability (BRD Open Points 1-4 / PR #5 / PR #6).
-- =============================================================================

CREATE TABLE IF NOT EXISTS ops_rule_config (
    config_key VARCHAR PRIMARY KEY,
    config_value VARCHAR NOT NULL,
    value_type VARCHAR NOT NULL,
    rule_status VARCHAR NOT NULL CHECK (rule_status IN ('CONFIRMED', 'PROVISIONAL', 'BLOCKED')),
    source_reference VARCHAR NOT NULL,
    notes VARCHAR NOT NULL
);
