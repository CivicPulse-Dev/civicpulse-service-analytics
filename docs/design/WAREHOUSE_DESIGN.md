# Preliminary Data Warehouse Design (PROPOSED)

- **Status:** `PROPOSED — Pending team design alignment (reconcile with teammate PR #5 docs/design.md) and mentor/client approval.`
> Do not execute full production ingestion or claim table approval until Week 2 authorization and team-confirmed client rules are finalized ([client/README.md](../client/README.md)).

## 1. Source Schema Observed (`VUVL_dockets_Nov25_Oct26.zip`)

Read-only inspection of the supplied archive confirmed:
- **12 monthly docket CSVs** (`VUVL_dockets_2025_11.csv` through `VUVL_dockets_2026_10.csv`), **36,518 rows total**, each with **11 columns**:
  `DOCKET_NO`, `LOGGED_AT`, `CLOSED_AT`, `NATURE`, `SUBDIVISION`, `STATUS`, `MODE`, `CONSUMER_NAME`, `CONTACT`, `FEEDER`, `CONS_CAT`.
- **1 targets lookup CSV** (`VUVL_dockets_targets.csv`), **6 rows**, **3 columns**:
  `NATURE`, `URBAN_HRS`, `RURAL_HRS`.

## 2. Raw-to-Clean Transformation Flow

1. **Raw Registration (`data/raw/`):** Read monthly CSVs without modifying source files (BRD Annexure A.2). Compute SHA-256 file hash and log load start in `ops_pipeline_runs`.
2. **PII Stripping & Sanitization:** Immediately drop `CONSUMER_NAME` and `CONTACT` and sanitize raw free-text/reason details prior to writing any clean Parquet, quarantine Parquet, or log artifact (BRD Annexure A.3; `CP-P1-SDD-001` §7.3). Retain only `docket_no`, `source_file`, and `source_row_number` in restricted audit outputs. Keep row-level datasets and DuckDB files outside public Git (*PII-free does not automatically mean non-confidential*).
3. **Parsing & Normalization:** Parse `LOGGED_AT` and `CLOSED_AT` across the three observed timestamp formats (`DD-MM-YYYY HH:MM`, `DD/MM/YY HH:MM AM/PM`, ISO-8601 `YYYY-MM-DDTHH:MM:SS`). Standardize casing/spelling for `NATURE`, `SUBDIVISION`, `STATUS`, and `CONS_CAT` per confirmed mappings.
4. **Validation & Disposition:** Run Pandera checks ([DATA_QUALITY_RULES.md](DATA_QUALITY_RULES.md)). Valid rows proceed to `data/clean/`; failing, test, out-of-scope, or duplicate rows are routed to `data/quarantine/` with explicit reason codes so `rows_read == rows_loaded + rows_set_aside` holds for every file (`R6`, `AC-01`).
5. **Warehouse Load (DuckDB over Parquet):** SQL scripts under `sql/schema/` and `sql/transformations/` build dimensions, facts, and daily snapshots in `data/warehouse/civicpulse.duckdb`.

## 3. Proposed DuckDB Tables (BRD R8, R9; Reconciled with `CP-P1-SDD-001`)

> **Design build & key rules (`CP-P1-SDD-001` §5):** Use stable canonical keys and build all dimension tables before dependent fact tables; confirm event relationship cardinality (`1:N`) and cross-file duplicate behavior prior to Week 2 execution.

### 3.1 Dimension Tables

#### `dim_subdivision`
- **Grain:** 1 row per canonical subdivision (14 VUVL subdivisions observed, plus `UNALLOCATED` per BRD 11.5).
- **Primary Key:** `subdivision_key` (surrogate integer or canonical code).
- **Proposed Columns:**
  - `subdivision_key` (`VARCHAR`, PK — e.g., `HINGNA`, `DHARAMPETH`, `UNALLOCATED`)
  - `subdivision_name` (`VARCHAR`, NOT NULL — canonical display name)
  - `area_class` (`VARCHAR`, NOT NULL — `URBAN`, `RURAL`, `MIXED_PENDING_Q4`, or `UNALLOCATED`)
  - `is_mixed_subdivision` (`BOOLEAN` — flags the 3 mixed subdivisions per BRD Open Point 4)
  - `circle_name` (`VARCHAR` — optional if client provides circle metadata; `VUVL_report_formats.pdf` p. 1 includes `Circle:`)

#### `dim_category`
- **Grain:** 1 row per canonical complaint nature (6 in-scope categories from `VUVL_dockets_targets.csv` plus `BILLING`, `NEW CONNECTION`, `TEST`).
- **Primary Key:** `category_key` (`VARCHAR`, PK — e.g., `NO_SUPPLY`, `LINE_SNAPPED`, `TRANSFORMER`, `VOLTAGE`, `METER`, `STREET_LIGHT`, `BILLING`, `NEW_CONNECTION`).
- **Proposed Columns:**
  - `category_key` (`VARCHAR`, PK)
  - `canonical_nature` (`VARCHAR`, NOT NULL — matches `VUVL_dockets_targets.csv` where applicable)
  - `report_label` (`VARCHAR` — regulatory label, e.g., `No supply (individual)` in `VUVL_report_formats.pdf` p. 2)
  - `urban_target_hrs` (`DOUBLE`, nullable for out-of-scope)
  - `rural_target_hrs` (`DOUBLE`, nullable for out-of-scope)
  - `is_in_scope` (`BOOLEAN`, NOT NULL — `FALSE` for `BILLING`, `NEW CONNECTION`, `TEST`)

#### `dim_calendar`
- **Grain:** 1 row per calendar date spanning `2025-11-01` through `2026-12-31` (extensible as new monthly files arrive).
- **Primary Key:** `date_key` (`DATE`, PK).
- **Proposed Columns:**
  - `date_key` (`DATE`, PK)
  - `year_month` (`VARCHAR` — `YYYY-MM`, e.g., `2025-11`)
  - `week_ending_date` (`DATE` — aligned to client weekly review cycle, pending confirmation)
  - `day_of_week` (`INTEGER`), `is_weekend` (`BOOLEAN`), `is_monsoon_season` (`BOOLEAN` — Jun–Sep flag)

#### `dim_feeder` (Proposed)
- **Grain:** 1 row per canonical feeder code (e.g., `F-BUT-01`, `F-DHA-01`) plus `UNKNOWN` for blank feeder records. **Critical rule:** `UNKNOWN` must **never** treat all missing feeder codes as one shared fault event (`BRD Open Point 2` pending team confirmation).
- **Primary Key:** `feeder_key` (`VARCHAR`, PK).
- **Proposed Columns:** `feeder_key`, `feeder_code`, `subdivision_key` (FK -> `dim_subdivision`, derived if 1:1).

#### `dim_planned_shutdown` (Proposed — **BLOCKED pending client shutdown list**)
- **Grain:** 1 row per announced planned feeder shutdown window (BRD R20, Section 14).
- **Primary Key:** `shutdown_id` (`VARCHAR`, PK).
- **Proposed Columns:** `shutdown_id`, `feeder_key` (FK), `subdivision_key` (FK), `shutdown_start_ts`, `shutdown_end_ts`, `source_reference`.

### 3.2 Fact Tables

#### `fct_dockets`
- **Grain:** 1 row per deduplicated canonical, in-scope complaint docket (`docket_no`), after applying BRD 11.7 multi-channel deduplication (zero PII columns).
- **Primary Key:** `docket_no` (`VARCHAR`, PK).
- **Foreign Keys:**
  - `subdivision_key` -> `dim_subdivision(subdivision_key)`
  - `category_key` -> `dim_category(category_key)`
  - `logged_date_key` -> `dim_calendar(date_key)`
  - `feeder_key` -> `dim_feeder(feeder_key)`
  - `event_id` -> `fct_feeder_events(event_id)` (nullable; populated for grouped no-supply events)
- **Proposed Columns:**
  - `docket_no`, `logged_at_ts`, `closed_at_ts`, `logged_year_month` (BRD 11.1), `status_normalized` (`CLOSED`, `OPEN`, `IN PROGRESS`), `primary_mode`, `channel_count`, `cons_cat` (`RES`, `COM`, `IND`, `AG`, `UNKNOWN`), `is_planned_shutdown` (`BOOLEAN`), `restoration_hours` (`DOUBLE`), `allowed_hours` (`DOUBLE`), `is_within_standard` (`BOOLEAN`), `source_file`, `load_batch_id`.

#### `fct_feeder_events` (Proposed — pending Open Points 2 & 3)
- **Grain:** 1 row per feeder-fault event grouping `NO SUPPLY` dockets on the same feeder within 30 minutes (BRD R15).
- **Primary Key:** `event_id` (`VARCHAR`, PK).
- **Foreign Keys:** `feeder_key` -> `dim_feeder`, `subdivision_key` -> `dim_subdivision`, `event_date_key` -> `dim_calendar`.
- **Proposed Columns:** `event_id`, `first_docket_ts`, `event_restored_ts` (definition pending Open Point 3), `docket_count`, `event_duration_hours`, `allowed_hours`, `is_within_standard`.

### 3.3 Daily Analytical & Operational Tables

#### `agg_daily_docket_position` (BRD R9)
- **Grain:** 1 row per `(date_key, subdivision_key, category_key)`.
- **Primary Key:** `(date_key, subdivision_key, category_key)`.
- **Proposed Columns:** `opened_count`, `closed_count`, `still_open_eod_count`, `open_beyond_std_eod_count`, `avg_open_age_hours`.

#### `ops_pipeline_runs` (BRD R3)
- **Grain:** 1 row per ingestion/pipeline execution per source file.
- **Primary Key:** `run_id` (`VARCHAR`, PK).
- **Columns:** `run_id`, `started_at_ts`, `finished_at_ts`, `duration_seconds`, `source_file`, `file_sha256`, `target_month`, `rows_read`, `rows_loaded`, `rows_set_aside`, `status`, `notes`.

## 4. Idempotency & Out-of-Order Monthly Loading Strategy (BRD R1, R2, R23)

- **Order-independent monthly loading (`R1`):** Each monthly file writes a self-contained partition keyed by `source_file` / `logged_year_month` before running warehouse SQL rebuilds. Loading `2026_07` before `2025_11` produces the exact same final state.
- **Idempotency & Corrected File Replacement (`R2`, `AC-02`, `CP-P1-SDD-001` §7.1):** `ops_pipeline_runs` tracks `file_sha256` alongside a deterministic partition/merge policy. Re-loading an identical file leaves business tables unchanged (recording a new operational log entry is allowed). When an authorized corrected monthly file arrives (`R2` *"lose no corrections"*), atomically replace affected partitions, recompute affected downstream facts, and preserve traceable version history.
- **Statement stability (`R23`, `AC-06`):** Because BRD 11.1 assigns a docket to the month in which it was logged (`LOGGED_AT`), and monthly SoP statements evaluate a fixed reporting cut-off (pending confirmed cut-off semantics with team/client), loading later months (e.g., October 2026) will not retroactively alter April 2026's historical monthly statement.

## 5. R19 Subdivision Classification Scenarios & Provenance (`pipeline.warehouse`)

Because direct client confirmation on the 14 subdivisions (`BRD Open Point 4` / `R19`) is unavailable (`BUTIBORI`, `HINGNA`, and `KAMPTEE` were confirmed by the team to be assumptions rather than a written client reply — `docs/design.md` §2.4 requires team alignment), the warehouse supports four explicit, auditable classification configurations via `--classification-scenario` and `WarehouseBuildConfig.classification_scenario` (recorded in `ops_rule_config` as `r19_classification_scenario` and per subdivision in `dim_subdivision`):

| Scenario Key | Rural Subdivisions | Urban Subdivisions | Provenance (`class_status` / `area_class_source`) | Unallocated & Unknowns |
| --- | --- | --- | --- | --- |
| `confirmed_only` *(strict baseline)* | None (`14` remain `OPEN`) | None (`14` remain `OPEN`) | All `14`: `OPEN` / `SUBDIVISION_OPEN` (`AG` consumer rural override preserved) | Preserved (`UNALLOCATED` / `OPEN`) |
| `three_rural_assumed_only` *(3-rural team assumption)* | `BUTIBORI`, `HINGNA`, `KAMPTEE` | None (`11` remain `OPEN`) | `3` rural: `ASSUMED` / `SUBDIVISION_ASSUMED`; other `11`: `OPEN` / `SUBDIVISION_OPEN` | Preserved (`UNALLOCATED` / `OPEN`) |
| `scenario_a_six_rural` *(primary assumption)* | `BUTIBORI`, `HINGNA`, `KAMPTEE`, `KATOL`, `SAONER`, `UMRED` | `DHARAMPETH`, `GANDHIBAGH`, `MAHAL`, `MANEWADA`, `NANDANVAN`, `SADAR`, `SITABULDI`, `TRIMURTI NAGAR` | All `14` (`6` rural + `8` urban): `ASSUMED` / `SUBDIVISION_ASSUMED` | Preserved (`UNALLOCATED` / `OPEN`) |
| `scenario_b_three_rural` *(sensitivity check)* | `BUTIBORI`, `HINGNA`, `KAMPTEE` | Remaining `11` recognized subdivisions (including `KATOL`, `SAONER`, `UMRED`) | All `14` (`3` rural + `11` urban): `ASSUMED` / `SUBDIVISION_ASSUMED` | Preserved (`UNALLOCATED` / `OPEN`) |

- **Agricultural override & planned shutdowns:** `CONS_CAT = 'AG'` continues receiving `effective_area_class = 'RURAL'` (`area_class_source = 'AG_OVERRIDE_RURAL'`, pending separate confirmation of its client provenance); `dim_planned_shutdown` (`R20`) and `blank_feeder_inference_enabled` (`Open Point 2`) remain provisional/disabled until confirmed data arrives.
- **Reproducible commands:**
  ```powershell
  python -m pipeline.warehouse --db <prepared_client.duckdb> --cutoff "2026-10-31 23:59:59" --targets <targets.csv> --timestamps-verified --classification-scenario confirmed_only
  python -m pipeline.warehouse --db <prepared_client.duckdb> --cutoff "2026-10-31 23:59:59" --targets <targets.csv> --timestamps-verified --classification-scenario three_rural_assumed_only
  python -m pipeline.warehouse --db <prepared_client.duckdb> --cutoff "2026-10-31 23:59:59" --targets <targets.csv> --timestamps-verified --classification-scenario scenario_a_six_rural
  python -m pipeline.warehouse --db <prepared_client.duckdb> --cutoff "2026-10-31 23:59:59" --targets <targets.csv> --timestamps-verified --classification-scenario scenario_b_three_rural
  ```
