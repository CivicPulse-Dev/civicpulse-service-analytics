# SQL Directory

Week 3 DuckDB analytical warehouse layers (one SQL file per dimension, fact, and daily table):

- `schema/`: One DDL file per warehouse table in deterministic parent-to-child foreign-key order (`01_ops_rule_config.sql` through `09_agg_daily_docket_position.sql`).
- `transformations/`: Documented SQL transformations populating calendar, feeder, feeder-fault events, enriched docket facts, and daily EOD docket positions (`01a_populate_dim_calendar.sql`, `01b_populate_dim_feeder.sql`, `02_build_feeder_events.sql`, `03_build_fct_dockets_enriched.sql`, `04_build_agg_daily_docket_position.sql`).
- `views/`: Centralized analytical and regulatory reporting views (`01_vw_docket_kpi_summary.sql` through `05_vw_missed_standard_dockets.sql`).

Orchestrated deterministically via [warehouse.py](../pipeline/warehouse.py) (`python -m pipeline.warehouse --db <separate_prepared_duckdb> --cutoff "YYYY-MM-DD HH:MM:SS" --classification-scenario {confirmed_only,three_rural_assumed_only,scenario_a_six_rural,scenario_b_three_rural}`, preserving `fct_dockets` while rebuilding downstream tables/views; strict `confirmed_only` keeps all 14 unconfirmed subdivisions `OPEN` while `three_rural_assumed_only`, Scenario A, and Scenario B tag assumed subdivisions `ASSUMED` / `SUBDIVISION_ASSUMED`; pass `--timestamps-verified` only after verifying upstream timestamp normalization). See [DASHBOARD_DATA_CONTRACT.md](../docs/DASHBOARD_DATA_CONTRACT.md) and [WAREHOUSE_DESIGN.md](../docs/design/WAREHOUSE_DESIGN.md).
