# System Architecture (Phase 1)

## 1. Architectural Principles

- **Immutability of raw data:** Original CSV exports inside `VUVL_dockets_Nov25_Oct26.zip` (and future monthly files) are read-only inputs in `data/raw/`. Every normalization or exclusion is implemented in code with an explicit reason (BRD Annexure A.2).
- **Strict PII boundary:** `CONSUMER_NAME` and `CONTACT` are never written outside `data/raw/`. Stripping occurs at the clean/quarantine boundary before any Parquet write or DuckDB load (BRD Annexure A.3).
- **Single-command reproducibility:** One entrypoint (`python -m pipeline`) validates the runtime in Week 1 and will orchestrate clean rebuilds from raw files in Weeks 2–3 (`AC-05`).
- **Centralized metric calculation:** Measures are defined once in SQL/Python under `metrics/` and `sql/views/`, never duplicated inside Streamlit callbacks or report scripts (BRD R10, R28).

## 2. Logical Data Flow

```text
data/raw/ (read-only CSVs + targets, contains PII — NEVER committed)
   │
   ▼  [Week 2: pipeline/ingest.py] — manifest check, idempotent file registration
   │
   ▼  [Week 2: pipeline/validate.py] — Pandera schema + DQ rules + PII stripping
   ├──► data/quarantine/ (PII-free rejected/excluded rows + reason codes + audit log)
   └──► data/clean/      (PII-free standardized monthly Parquet partitions)
           │
           ▼  [Week 2: sql/schema/ & sql/transformations/] — DuckDB warehouse build
        data/warehouse/civicpulse.duckdb
           │   (dims, fct_dockets, fct_feeder_events, agg_daily_docket_position, ops_pipeline_runs)
           │
           ├──► [Week 3: sql/views/ & metrics/] — centralized SoP & weekly views
           │       ├──► [Week 3: dashboard/] — Streamlit UI (<= 2s filter target)
           │       └──► [Week 4: reports/]   — findings report & monthly DQ note
```

## 3. Week 1 Foundation vs. Later Phases

| Layer | Week 1 Status (Implemented Now) | Weeks 2–4 Target |
| --- | --- | --- |
| Entrypoint & CLI | `pipeline/__main__.py` checks Python 3.11+, dependencies, directories, and extension hooks | Subcommands / full orchestration (`ingest` -> `validate` -> `warehouse`) |
| Environment & Packaging | `.venv` (Python 3.11.15), pinned `requirements.txt`, `Dockerfile`, `.dockerignore`, `Makefile` | Containerized reproducible runs |
| Ingestion & Validation | Documented placeholders (`pipeline/ingest.py`, `pipeline/validate.py`), proposed DQ catalog | Idempotent monthly loader, Pandera checks, quarantine Parquet, run logs |
| Warehouse & SQL | `sql/` directory placeholders + proposed schema (`WAREHOUSE_DESIGN.md`) | DuckDB tables, daily snapshots, feeder event clustering |
| Metrics & Dashboard | `metrics/`, `dashboard/` placeholders + proposed definitions | Single-source metrics module, Streamlit app deployed on public URL |
| Testing & CI | `tests/test_pipeline.py` (synthetic fixture), `.github/workflows/ci.yml` | Full DQ, idempotency, reconciliation, and PII-leakage tests |

## 4. Performance & Privacy Design

- **Dashboard latency (`R27`, `<= 2s` design target):** Pre-aggregating `agg_daily_docket_position` and `fct_feeder_events` inside DuckDB is designed to support fast Streamlit filtering without scanning raw CSVs per interaction (`<= 2s` is an unmeasured design target pending Week 3 benchmarking, not a verified runtime result).
- **Public Deployment Privacy (`PII-free != non-confidential`):** Because the Streamlit app must be publicly accessible without sign-in while client data is confidential, deployment strategy must be explicitly confirmed with the mentor and client via designated team owners ([client/README.md](../client/README.md)): publish only authorized PII-free aggregate datasets or anonymized/synthetic data.

## 5. Governance & Repository Migration Decision (`AD-01`)

- **Decision Date:** 10 December 2026
- **Migration:** Canonical team remote migrated from `https://github.com/imtherealsd/civicpulse-service-analytics` (`legacy-origin`, retained read-only for traceability) to `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (`origin`), imported via GitHub Importer with 100% commit hash parity (`main` at `6d46627`, `task/week1-project-setup` at `b34d823`).
- **Governance Resolution (10–11 Dec 2026):**
  - Historical PR `#1` on `CivicPulse-Dev` was cleanly superseded by refreshed PR `#2` (`task/week1-project-setup` → `main`), which incorporated teammate PR `#3` (`5291c1b`) and was approved by `@Gkulatheja` and merged into `main` (`2b7fa11`).
  - With explicit owner authorization, repository visibility was changed from Private to **Public**, unlocking active classic branch protection on `main` (`1` required approval, required `verify` CI status check, force pushes and branch deletions blocked) while leaving LogicVeda organization contribution tracking and aggregate data disclosure (`Q13`) pending mentor/client confirmation.
