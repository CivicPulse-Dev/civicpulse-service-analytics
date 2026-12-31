# Week 4 Privacy and Reproducibility Verification

- **Date:** 30 December 2026
- **Project:** CivicPulse Phase 1 — Data Foundation and Service Analytics (`v1.0.0`)
- **Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics`
- **Verified `main` Commit:** `40196db` (`40196dbe5ea8885d9b9696fc71ed3f6455f8bbcd`)
- **Owner:** Shailendra Dande (`@imtherealsd`) — Infrastructure, Warehouse, Measures & Integration
- **Acceptance Scope:** `AC-04` (No personal data outside raw files) and `AC-05` (Single-command clean rebuild)
- **Status:** **`PASS WITH CONDITIONS`** *(core pipeline privacy & rebuild verified on `main`; public dashboard deployment hardening pending on PR `#17`)*

> **Confidentiality Note:** This document contains verification metadata, commands, and aggregate pass/fail outcomes only. No confidential client records, PII, credentials, or local filesystem paths are included.

---

## 1. Integrated Pull Requests & CI Evidence

All four core Week 4 integration PRs were merged into protected `main` via standard merge commits in dependency order with passing `CivicPulse CI` (`verify`) checks:

| PR | Scope | Merge Commit (`main`) | Post-Merge CI Run |
| --- | --- | --- | --- |
| [PR #6](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/6) | Loader, validation, PII-free quarantine, idempotency | `1fe6928` | [Run 52748567625](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52748567625) — `Success` |
| [PR #16](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/16) | R19 subdivision classification scenarios & `ASSUMED` provenance | `899db13` | [Run 52749271526](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52749271526) — `Success` |
| [PR #15](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/15) | `AC-04` privacy verification (`pipeline.privacy`) & `AC-05` rebuild (`pipeline.rebuild`) | `ede9657` (`6c03e36` head) | [Run 52750138319](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52750138319) — `Success` |
| [PR #13](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/13) | Read-only SQL parity & month-freeze audit (`pipeline.audit`) | `40196db` (`f1efa54` head) | [Run 52750913103](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52750913103) — `Success` |

Pre-merge PR `verify` CI runs also passed for **PR `#15`** ([52552023805](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52552023805), [52552035723](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52552035723)) and **PR `#13`** ([52552024030](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52552024030), [52552036951](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52552036951)).

---

## 2. `AC-04` — Privacy Verification Results (`9/9` Passed, `0` Findings)

Executed `pipeline.privacy` (`run_privacy_verification` with `require_db=True`, `require_parquet=True`, `require_git=True`, and read-only in-memory known-source cross-checks against the authorized raw directory) on the isolated `main` (`40196db`) rebuild artifacts:

- **Overall Result:** **`PASS`** (`9/9` checks passed, `schema_findings=0`, `content_findings=0`, `hygiene_findings=0`, `unavailable_categories=[]`)

| Check Category | Scope | Items Scanned | Findings | Status |
| --- | --- | --- | --- | --- |
| `duckdb_schema` | `schema` | `19` DuckDB tables/views | `0` | `PASS` |
| `duckdb_content` | `content` | `19` DuckDB objects | `0` | `PASS` |
| `known_source_values_duckdb` | `content` | `19` DuckDB objects vs. `13` source CSVs | `0` | `PASS` |
| `parquet_outputs` | `schema+content` | `2` Parquet files (clean & quarantine) | `0` | `PASS` |
| `known_source_values_parquet` | `content` | `2` Parquet files | `0` | `PASS` |
| `logs_and_reports` | `content` | `1` non-PII rebuild summary JSON | `0` | `PASS` |
| `known_source_values_artifacts` | `content` | `1` non-PII rebuild summary JSON | `0` | `PASS` |
| `dashboard_fields` | `schema` | `dashboard/app.py` | `0` | `PASS` |
| `git_tracked_files` | `hygiene` | `83` tracked files on `40196db` | `0` | `PASS` |

Standalone CLI usage (using repository-relative or authorized private paths):

```bash
python -m pipeline.privacy \
  --db <path-to-warehouse.duckdb> \
  --clean-dir <path-to-clean-parquet-dir> \
  --quarantine-dir <path-to-quarantine-parquet-dir> \
  --raw-dir <optional-authorized-raw-csv-dir> \
  --require-db \
  --require-parquet
```

---

## 3. `AC-05` — Single-Command Rebuild from Scratch (Isolated Database)

The single-command rebuild entrypoint (`pipeline.rebuild`) executes ingestion, validation, quarantine export, DuckDB warehouse build, centralized metrics evaluation, and automated `AC-04` privacy verification atomically without modifying source exports.

### Synthetic Rebuild Command (Public / CI-Safe)

```bash
python -m pipeline.rebuild \
  --mode synthetic \
  --db <isolated-output.duckdb> \
  --overwrite
```

### Authorized Isolated Client-Mode Rebuild Pattern

```bash
python -m pipeline.rebuild \
  --mode client \
  --raw-dir <authorized-raw-csv-dir> \
  --targets <sla-targets-csv> \
  --db <isolated-output.duckdb> \
  --clean-dir <isolated-clean-dir> \
  --quarantine-dir <isolated-quarantine-dir> \
  --cutoff "2026-10-31 23:59:59" \
  --timestamps-verified \
  --classification-scenario confirmed_only \
  --baseline-db <isolated-april-baseline.duckdb> \
  --freeze-month 2026-04 \
  --overwrite
```

### Isolated Rebuild Evidence on `main` (`40196db`)

- **Rebuilt from scratch in a clean isolated temporary worktree and disposable DuckDB/Parquet directories** (without touching the raw archive or any shared database):
  - **April Baseline (`2025-11` through `2026-04`):** `6` source files processed, clean & quarantine Parquet outputs built, warehouse and daily position tables built, `privacy_status=PASS`.
  - **Full 12-Month Client-Mode Rebuild (`confirmed_only`):** `12` source files processed, clean & quarantine Parquet outputs built, enriched fact / feeder events / daily position tables populated, `privacy_status=PASS`.
  - **Source & Read-Only Invariance:** Original raw archive `SHA-256` remained unchanged after execution; `pipeline.audit` opened DuckDB strictly read-only with database `SHA-256` unchanged (`PASS`).
  - **Matched-Baseline Month Freeze & R19 Scenarios:** All four classification scenarios (`confirmed_only`, `three_rural_assumed_only`, `scenario_a_six_rural`, `scenario_b_three_rural`) passed both matched April baseline freeze (`base_freeze=PASS`) and self-freeze (`self_freeze=PASS`).
  - *(Note: Client-specific row counts and analytical KPI totals are intentionally omitted from this public document.)*

---

## 4. Automated Regression Suite on `main` (`40196db`)

| Check | Result | Notes |
| --- | --- | --- |
| `python -m pip check` | `PASS` | No broken requirements |
| `python -m pipeline` | `PASS` | Exit code `0` (`ingest:implemented`, `validate:implemented`) |
| `python -m pytest -v` | **`62 passed, 1 skipped`** (`79.53s`) | `tests/test_infrastructure.py::test_container_runs_non_root_with_clean_app_tree` skipped locally (Docker daemon unavailable on Windows host); Linux container build & non-root checks passed in GitHub Actions [Run 52750913103](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52750913103) |

---

## 5. Pending Gate — Public Deployment Privacy Hardening ([PR #17](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17))

Public dashboard deployment remains gated on **PR `#17`** (`task/deploy` @ `6f9c740`):

- **Open Review:** [`REQUEST_CHANGES` review #6559897559](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17#pullrequestreview-6559897559) requires:
  1. Verifying synthetic provenance **before** executing dashboard analytical queries in `dashboard/app.py`.
  2. Extending synthetic-only validation to derived/aggregated tables actually consumed by the dashboard (`fct_dockets_enriched`, `agg_daily_docket_position`, `dim_subdivision`, `dim_category`, and mandatory `_synthetic_dev_metadata`).
  3. Permanent regression tests covering derived-table contamination, plus explicit documentation of Git-backed Streamlit hosting vs. `.dockerignore` exclusions.
- **Reference Patch:** A minimal, conflict-free patch addressing these items was shared for author review in [PR #17 comment #8220589550](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17#issuecomment-8220589550) (verified in isolation on `6f9c740`: `44 passed, 1 skipped`, including `test_derived_table_contamination_is_rejected_before_queries` and `test_tampered_daily_aggregate_is_rejected`).
- **Stacked Follow-Up:** [PR #18](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18) (`a10b7e3`, dashboard filter/ranking tests) is [approved](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18#pullrequestreview-6559917232) and awaits PR `#17` merging before retargeting to `main` for `pull_request` CI.
