# Dashboard (`dashboard/`)

Implemented Streamlit operations dashboard (`dashboard/app.py`) reading from the DuckDB warehouse via centralized helpers in [metrics/definitions.py](../metrics/definitions.py) (BRD `R25`–`R28`).

## Current Features (on `main`)

- **Headline KPIs:** Dockets received, Still open, and Within standard (%) — excluding dockets whose standard is not yet known (with explicit UI caption).
- **Subdivision Ranking:** Table sorted lowest within-standard (%) first showing `Subdivision`, `Area`, `Received`, `Open`, `Late`, and `Within standard (%)`.
- **Filters (Sidebar):** Date range (`Logged between`, extended to the reporting cutoff), `Category`, and `Subdivision`.
- **Trend Charts:** `Daily dockets logged` and `Backlog: dockets open at the end of each day` (reindexed to include quiet days as `0`).
- **Basic Guards:** Read-only DuckDB connections and clear messages for missing, invalid/incomplete, or empty databases.

## Local Startup (Synthetic Data Only)

On current **`main`**, generate the synthetic development database **before** starting Streamlit:

```bash
python -m pipeline.synthetic_dev_db
python -m streamlit run dashboard/app.py
```

By default, the app reads `data/warehouse/civicpulse_synthetic_dev.duckdb`. Override the path locally with the `CIVICPULSE_DB` environment variable only when pointing to another approved database.

**Verified synthetic demo figures** *(not client data)*:
- Default (unfiltered): `28` received, `7` still open, `52.0%` within standard
- Filtered (`NO SUPPLY` + `HINGNA`): `4` received, `1` still open, `50.0%` within standard

## Public Deployment Gate & Pending PR `#17`

- **Intended public deployment target:** Git-backed Streamlit hosting serving **wholly synthetic data only**.
- **Pending in [PR #17](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17):** Automatic first-start synthetic database creation, fail-closed public synthetic verification (ensuring unverified databases are rejected before business-data queries run), concurrency/failure handling, and matching regression tests.
- **Additional tests pending in [PR #18](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18):** AppTest assertions for unfiltered KPIs, combined filters, and lowest-first ranking order.
- **Docker limitation:** `.dockerignore` excludes `*.csv` and `tests/` (including `tests/fixtures/sample_targets_synthetic.csv`), so unmodified Docker builds do not support self-contained dashboard cold starts.

See [DASHBOARD_DATA_CONTRACT.md](../docs/DASHBOARD_DATA_CONTRACT.md) for the full warehouse-to-dashboard interface contract.
