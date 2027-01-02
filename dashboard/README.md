# Dashboard (`dashboard/`)

Implemented **fail-closed** Streamlit operations dashboard (`dashboard/app.py`, `dashboard/database.py`) reading from DuckDB via centralized helpers in [metrics/definitions.py](../metrics/definitions.py) (BRD `R25`–`R28`).

## Current Features (on `main` @ `191c129`)

- **Automatic First-Start Synthetic Setup:** On a clean server without an existing DB file, `ensure_synthetic_database()` invokes `python -m pipeline.synthetic_dev_db` with retry/concurrency handling.
- **Fail-Closed Public Synthetic Trust Gate:**
  - `check_schema()` inspects `information_schema.columns` only (zero business-data rows read) before calling `is_trusted_database()`.
  - `is_trusted_database()` enforces exactly one `_synthetic_dev_metadata` marker row and compares `DESCRIBE` column types plus sorted rows across `fct_dockets_enriched`, `agg_daily_docket_position`, `dim_subdivision`, and `dim_category` against a freshly generated reference database.
  - Untrusted, tampered, incomplete, empty untrusted, and corrupt databases fail closed without exposing analytics or overwriting existing files.
- **Headline KPIs:** Dockets received, Still open, and Within standard (%) — explicitly excluding dockets whose standard is not yet known.
- **Subdivision Ranking:** Lowest within-standard (%) first showing `Subdivision`, `Area`, `Received`, `Open`, `Late`, and `Within standard (%)`.
- **Interactive Filters:** Date range (`Logged between`, extended to the reporting cutoff), `Category`, and `Subdivision`.
- **Trend Charts:** `Daily dockets logged` and `Backlog: dockets open at the end of each day` (quiet days filled with zero).

## Local Startup (Synthetic Data Only)

```bash
python -m streamlit run dashboard/app.py
```

No separate database-creation command is required on first start (`dashboard/app.py` builds and verifies `data/warehouse/civicpulse_synthetic_dev.duckdb` automatically). Optional `CIVICPULSE_DB` overrides must still pass full synthetic trust verification.

**Verified synthetic demonstration figures** *(not client data)*:
- Default (unfiltered): `28` received, `7` still open, `52.0%` within standard
- Filtered (`NO SUPPLY` + `HINGNA`): `4` received, `1` still open, `50.0%` within standard

## Deployment Status & Limitations

- **Public dashboard deployment pending — synthetic-only demonstration verified locally.**
- **Supported public method:** Git-backed **Streamlit Community Cloud** hosting from `main` (`dashboard/app.py`, Python `3.11+`, `CIVICPULSE_DB` unset, zero client data or secrets uploaded).
- **Docker cold-start limitation:** `.dockerignore` excludes `*.csv` and `tests/` (including `tests/fixtures/sample_targets_synthetic.csv`), so unmodified Docker builds do not support self-contained dashboard cold starts.

## Automated Tests

- `tests/test_dashboard.py` — Unfiltered KPIs, combined filters, lowest-first ranking, empty-filter safety, missing/invalid/untrusted empty DB handling (merged via PRs `#17` and `#18`).
- `tests/test_database.py` — Cold start, generation failure, race recovery, non-synthetic rejection, 9 tamper/type/metadata cases, pre-trust query blocking, and reference-build failure handling (merged via PR `#17`).

See [DASHBOARD_DATA_CONTRACT.md](../docs/DASHBOARD_DATA_CONTRACT.md) for the warehouse-to-dashboard interface contract.
