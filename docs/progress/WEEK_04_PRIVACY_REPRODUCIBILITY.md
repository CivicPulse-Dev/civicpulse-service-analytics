# Week 4 Privacy and Reproducibility Verification

- **Date:** 30 December 2026
- **Project:** CivicPulse Phase 1 — Data Foundation and Service Analytics (`v1.0.0`)
- **Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics`
- **Verified `main` Commit:** `40196db` (`40196dbe5ea8885d9b9696fc71ed3f6455f8bbcd`)
- **Owner:** Shailendra Dande (`@imtherealsd`) — Infrastructure, Warehouse, Measures & Integration
- **Acceptance Scope:** `AC-04` (No personal data outside raw files) and `AC-05` (Single-command clean rebuild)
- **Status:** **`PASS WITH CONDITIONS`** *(core pipeline privacy & rebuild verified on `main` @ `40196db`; PR `#17` & PR `#18` subsequently merged on `main` @ `191c129` — see Section 5 update; public Streamlit deployment still pending)*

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

### Synthetic Rebuild Command (Safe Isolated Paths, Public / CI-Safe)

> **Historical note (`40196db`):** Initial verification used disposable temp directories; for workspace safety, always pass explicit isolated `--db`, `--clean-dir`, `--quarantine-dir`, and `--summary-log` paths without `--overwrite` by default (default clean/quarantine directories resolve to shared workspace folders).

```bash
python -m pipeline.rebuild \
  --mode synthetic \
  --db data/warehouse/synthetic_rebuild/civicpulse_synthetic.duckdb \
  --clean-dir data/clean/synthetic_rebuild \
  --quarantine-dir data/quarantine/synthetic_rebuild \
  --summary-log logs/synthetic_rebuild_summary.json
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

## 5. Deployment Privacy Gate Update (Resolved on `main` @ `191c129`)

Historical `40196db` verification evidence in Sections 1–4 above is preserved unchanged. Subsequent integration status:

- **[PR #17](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17) (`46597ae` → merged as `2c7d0e6`):** **Merged** ([CI #83](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/53091656183) — `Success`). Implemented automatic first-start synthetic DB creation, `information_schema.columns`-only pre-check, single-row `_synthetic_dev_metadata` validation, `DESCRIBE` column-type + sorted-row comparison against a fresh reference DB across all four dashboard tables, and fail-closed rejection with zero ordinary analytics queries executed on untrusted databases.
- **[PR #18](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18) (`a10b7e3` → merged as `191c129`):** **Merged** ([CI #84](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/53092441156) — `Success`; host: `80 passed, 1 skipped`, Docker: `75 passed, 6 skipped`). Added regression tests for unfiltered KPIs, combined filters, and lowest-first subdivision ranking.
- **Public Deployment Status:** Still **pending** live Git-backed Streamlit Community Cloud provisioning and hosting environment confirmation (`CIVICPULSE_DB` unset, zero client data/secrets). Unmodified Docker cold-start hosting remains unsupported because `.dockerignore` excludes `*.csv` and `tests/`.
