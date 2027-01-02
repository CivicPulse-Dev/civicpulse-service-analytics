# CivicPulse — Electricity Service Restoration & Complaint Analytics

**CivicPulse Engineering** (`CivicPulse-Dev`) — *Data. Insight. Impact.*

[![CivicPulse CI](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml)

**Release:** `v1.0.0` (Phase 1 Complete on `main`) | **Repository:** [CivicPulse-Dev/civicpulse-service-analytics](https://github.com/CivicPulse-Dev/civicpulse-service-analytics) | **Program:** LogicVeda Data Science & Analytics Internship (Team 16)

> **CivicPulse** converts monthly electricity complaint docket exports into an auditable DuckDB-over-Parquet analytical warehouse, centralized Standards of Performance (SoP) measures, automated privacy & SQL parity audits, and a fail-closed synthetic-only Streamlit dashboard.

---

## 1. Project Overview & Problem Statement

Public electricity utilities must measure restoration performance reliably across urban and rural feeders without exposing consumer personal information.

**Primary client question (simulated client: Vidarbha Urja Vitaran Limited, Nagpur):**
> *"I need to know whether rural consumers wait longer than the standard allows, and where."*

CivicPulse Phase 1 solves this with **two strictly separated environments**:
- **Authorized private client-data workflow (local/offline only):** Raw monthly exports, personal fields (`CONSUMER_NAME`, `CONTACT`), generated DuckDB/Parquet files, and internal PDFs remain strictly outside Git and public hosting.
- **Public synthetic demonstration workflow:** Automated tests, CI, quick-start commands, and the planned public Streamlit demonstration run exclusively on wholly synthetic, non-PII datasets with runtime provenance verification.

---

## 2. Key Implemented Features (`main` @ `191c129`)

| Layer | Capabilities Merged on `main` | Primary Modules |
| --- | --- | --- |
| **Ingestion & Idempotency** | Monthly CSV ingestion, SHA-256 run tracking, order-independent cross-file deduplication, atomic DuckDB transactions, August 2026 UTC→IST normalization | `pipeline/ingest.py` |
| **Validation & Quarantine** | Pandera schema checks, mixed timestamp parsing, required PII-header checks, shift-change closure flagging, PII-free quarantine Parquet with reason codes | `pipeline/validate.py` |
| **Warehouse & Events** | Clean/quarantine Parquet, one-table-per-file DuckDB SQL (`9` schema tables, `5` transformations, `5` views), feeder-fault event clustering | `sql/`, `pipeline/warehouse.py`, `pipeline/feeder_events.py` |
| **Centralized Measures & SoP** | Single-source Python/SQL registry (`M-01`–`M-09`), explicit SLA denominators, unknown-eligibility separation, shift-change sensitivity, monthly SoP & weekly stock-flow views | `metrics/definitions.py` |
| **R19 Sensitivity Scenarios** | Configurable classification scenarios (`confirmed_only`, `three_rural_assumed_only`, `scenario_a_six_rural`, `scenario_b_three_rural`) with `CONFIRMED` / `ASSUMED` / `OPEN` provenance | `pipeline/warehouse.py`, `sql/schema/03_dim_subdivision.sql` |
| **Fail-Closed Dashboard** | Automatic first-start synthetic DB build, schema-only pre-check, full table/type/row provenance verification against fresh reference DB before analytics queries, headline KPIs, filters, lowest-first ranking, daily & backlog trend charts | `dashboard/app.py`, `dashboard/database.py`, `pipeline/synthetic_dev_db.py` |
| **Privacy, Audit & Rebuild** | `AC-04` multi-artifact PII verification CLI (`9` checks across schema/content/known-source/hygiene), read-only SQL parity & month-freeze audit, `AC-05` single-command staged rebuild | `pipeline/privacy.py`, `pipeline/audit.py`, `pipeline/rebuild.py` |
| **Testing & CI** | `10` automated `pytest` modules (`80` host / `75` Docker passing on `CI #84`), non-root `Dockerfile`, `.dockerignore` exclusions, GitHub Actions `verify` gate | `tests/`, `.github/workflows/ci.yml` |

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph PRIV["Private authorized environment"]
        RAW["Client exports"]
        ING["Ingestion and validation"]
        PDB["Private Parquet and DuckDB"]
        INT["Internal analytics and reporting"]
        RAW --> ING --> PDB --> INT
    end

    subgraph SYN["Synthetic demonstration environment"]
        FIX["Synthetic fixtures"]
        GEN["Synthetic database generation"]
        SDB["Separate synthetic warehouse"]
        DASH["Synthetic dashboard"]
        FIX --> GEN --> SDB --> DASH
    end

    VER["Privacy and acceptance verification"]
    HOST["Public hosting - pending"]

    PDB -.-> VER
    SDB -.-> VER
    DASH --> HOST
```

*Detailed schema, data-quality, and metric design specifications live in [docs/design/ARCHITECTURE.md](docs/design/ARCHITECTURE.md) and [docs/design.md](docs/design.md).*

---

## 4. Data Processing & Analytics Workflow

1. **Ingest & Deduplicate (`pipeline/ingest.py`):** Tracks monthly CSVs by SHA-256 hash inside `ops_pipeline_runs`, resolves cross-file duplicate dockets deterministically (order-independent), and commits atomically to DuckDB.
2. **Validate & Strip PII (`pipeline/validate.py`):** Applies Pandera rules, normalizes mixed timestamps (including August 2026 UTC→IST), flags shift-change closures, removes `CONSUMER_NAME` and `CONTACT`, and routes invalid/duplicate records to PII-free quarantine Parquet with reason codes.
3. **Build Warehouse (`pipeline/warehouse.py`, `sql/`):** Populates `dim_*`, `fct_feeder_events`, `fct_dockets_enriched`, `agg_daily_docket_position`, and `vw_*` reporting views with configurable R19 subdivision scenarios.
4. **Compute Centralized Measures (`metrics/definitions.py`):** Single-source calculations shared by SQL views, parity audits, and the Streamlit dashboard.
5. **Verify (`pipeline/privacy.py`, `pipeline/audit.py`, `pipeline/rebuild.py`):** Checks privacy across artifacts, validates Python-vs-SQL parity & month-freeze invariants strictly read-only, and orchestrates single-command rebuilds.

---

## 5. Technology Stack

- **Language & Data:** Python `3.11+` | `pandas` `3.1.2` | `pyarrow` `26.0.1` | `pandera` `0.36.0`
- **Warehouse & Analytics:** `duckdb` `2.0.1` | SQL (dimensions, facts, daily snapshot, views)
- **Visualization:** `streamlit` `1.68.0` | `altair` `6.4.0`
- **Testing & Automation:** `pytest` `9.2.0` | `Docker` (`python:3.11-slim`, non-root) | GitHub Actions (`CivicPulse CI / verify`)

Exact pinned versions: [requirements.txt](requirements.txt).

---

## 6. Dashboard Showcase *(Wholly Synthetic Data)*

All screenshots below were captured directly from **`main` (`191c129`)** running locally on synthetic data generated automatically by `pipeline.synthetic_dev_db`.

### Desktop Overview — Headline KPIs & Lowest-First Subdivision Ranking
![CivicPulse Desktop Overview — synthetic data KPIs and subdivision ranking](docs/assets/screenshots/dashboard-overview.png)

### Combined Filter — `NO SUPPLY` + `HINGNA`
![CivicPulse Filtered Dashboard — NO SUPPLY and HINGNA synthetic results](docs/assets/screenshots/dashboard-filtered.png)

### Daily Complaint & End-of-Day Backlog Trends
![CivicPulse Daily Dockets Logged Trend](docs/assets/screenshots/dashboard-daily-trends.png)
![CivicPulse End-of-Day Open Backlog Trend](docs/assets/screenshots/dashboard-backlog-trend.png)

### Mobile Responsive View (`390×844`)
<img src="docs/assets/screenshots/dashboard-mobile.png" alt="CivicPulse Mobile Responsive View — synthetic data" width="320" />

### Verified Synthetic KPI Demonstration *(Not Client Data)*

| Filter Selection | Dockets Received | Still Open | Within Standard |
| --- | --- | --- | --- |
| Default (all synthetic records) | `28` | `7` | `52.0%` |
| `NO SUPPLY` + `HINGNA` | `4` | `1` | `50.0%` |

*(Unmatched filter combinations return `0` / `0` / `n/a` cleanly; percentages explicitly exclude dockets whose standard is not yet known.)*

---

## 7. Data Privacy & Confidentiality Safeguards

- **Zero PII outside raw files (`AC-04`):** `pipeline/validate.py` strips consumer names and contacts; `.gitignore` and `.dockerignore` block raw CSVs, `.zip` archives, `.pdf` files, `.parquet`, `.duckdb`, `.env`, and credentials.
- **Fail-closed public dashboard (`PR #17`):** Inspects `information_schema.columns` only before running `is_trusted_database()`, which checks single-row `_synthetic_dev_metadata` and compares `DESCRIBE` column types plus sorted row contents for all 4 dashboard-consumed tables against a freshly generated synthetic reference DB. Untrusted, tampered, or empty untrusted databases execute **`0` ordinary analytics queries** and render no data-dependent disclosures.
- **Verified historical `AC-04` & `AC-05` evidence (`main` @ `40196db`):** Full verification with isolated raw/DB/Parquet/summary artifacts passed **`9/9` privacy checks (`0` findings)**, preserved raw archive & read-only audit `SHA-256` hashes, and passed matched-baseline April month-freeze checks across all four R19 scenarios. *(Note: running `python -m pipeline.privacy` without `--db` / Parquet / `--raw-dir` performs a limited repo-and-dashboard scan only and reports data artifact categories as `UNAVAILABLE`.)*

See [docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md](docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md).

---

## 8. Installation & Quick Start

Python **3.11 or higher** is required. All examples use **synthetic data only** and safe git-ignored paths.

```bash
git clone https://github.com/CivicPulse-Dev/civicpulse-service-analytics.git
cd civicpulse-service-analytics
```

**Windows (PowerShell):**
```powershell
uv venv --python 3.11 --seed .venv   # or: py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

**Install & verify dependencies:**
```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

**Launch the synthetic dashboard (auto-creates and verifies synthetic DB on first start):**
```bash
python -m streamlit run dashboard/app.py
```

**Optional CLI checks & isolated single-command synthetic rebuild (`AC-05`):**
```bash
# Quick environment and workspace check (does not build DuckDB)
python -m pipeline

# Standalone synthetic dev database generator (optional; dashboard creates it automatically on first start)
python -m pipeline.synthetic_dev_db

# Full isolated single-command synthetic rebuild (safe git-ignored paths; no --overwrite by default)
python -m pipeline.rebuild \
  --mode synthetic \
  --db data/warehouse/synthetic_rebuild/civicpulse_synthetic.duckdb \
  --clean-dir data/clean/synthetic_rebuild \
  --quarantine-dir data/quarantine/synthetic_rebuild \
  --summary-log logs/synthetic_rebuild_summary.json

# Automated tests, repo-only privacy scan, and read-only audit
python -m pytest -q
python -m pipeline.privacy
python -m pipeline.audit --db data/warehouse/synthetic_rebuild/civicpulse_synthetic.duckdb --self-freeze
```

> **Note on `Makefile` targets:** `make pipeline`, `make test`, `make rebuild`, `make privacy`, `make docker-build`, `make docker-run`, `make docker-test`, and `make clean` are active. `ingest`, `validate`, `warehouse`, and `dashboard` remain intentionally guarded targets; use the Python module commands above directly.

---

## 9. Test Coverage & Verification Results (`main` @ `191c129`)

Latest post-merge GitHub Actions run — **[CivicPulse CI #84](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/53092441156)** (`Success`, `2m 40s`):

| Suite | Result | Details |
| --- | --- | --- |
| **GitHub Actions Host Suite** | **`80 passed, 1 skipped`** (`35.45s`) | `pip check`, `python -m pipeline`, all `10` pytest modules (Docker test skipped on host step) |
| **GitHub Actions Docker Suite** | **`75 passed, 6 skipped`** (`44.75s`) | Non-root `civicpulse` container, `.dockerignore` exclusions verified |

*(Separately, local Windows host runs skip `test_container_runs_non_root_with_clean_app_tree` when Docker Desktop is not running.)*

### Integrated Release PR History

| PR | Scope | Status | Merge Commit (`main`) |
| --- | --- | --- | --- |
| [PR #5](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/5) | Release 1.0 design document (`docs/design.md`) | **Merged** | `b704f77` |
| [PR #6](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/6) | Monthly loader, validation, PII-free quarantine, idempotency | **Merged** | `1fe6928` |
| [PR #16](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/16) | R19 classification sensitivity scenarios & `ASSUMED` provenance | **Merged** | `899db13` |
| [PR #15](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/15) | `AC-04` privacy verification & `AC-05` single-command rebuild | **Merged** | `ede9657` |
| [PR #13](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/13) | Read-only SQL parity & month-freeze audit | **Merged** | `40196db` |
| [PR #19](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/19) | Week 4 privacy & reproducibility verification note | **Merged** | `59c898f` |
| [PR #17](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17) | First-start synthetic DB build & fail-closed trust gate | **Merged** | `2c7d0e6` |
| [PR #18](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18) | Dashboard KPI, filter & lowest-first ranking regression tests | **Merged** | `191c129` |
| [PR #20](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/20) | Final README, visual showcase & release docs refresh | **Open** *(awaiting `@Gkulatheja` approval)* | — |

---

## 10. Deployment Status

> **Public dashboard deployment pending — synthetic-only demonstration verified locally.**

- **Supported public method:** Git-backed **Streamlit Community Cloud** hosting from `main` (entrypoint `dashboard/app.py`, Python `3.11+`, `CIVICPULSE_DB` left unset, zero client files/secrets uploaded). No live public URL is published yet.
- **Docker cold-start limitation:** `.dockerignore` excludes `*.csv` and `tests/` (including `tests/fixtures/sample_targets_synthetic.csv`), so the unmodified `Dockerfile` supports pipeline/test execution only, **not** self-contained dashboard cold starts.

---

## 11. Repository Structure

```text
civicpulse-service-analytics/
├── .github/                  # GitHub Actions CI (ci.yml) and PR template
├── dashboard/                # Streamlit app (app.py), synthetic trust gate (database.py), README
├── data/                     # Local raw, clean, quarantine, warehouse dirs (.gitkeep only)
├── docs/                     # Architecture, design, data contract, requirements, progress, governance
│   └── assets/screenshots/   # Verified synthetic-only dashboard showcase PNGs
├── metrics/                  # Centralized analytical measures (definitions.py, __init__.py)
├── notebooks/                # Exploratory notebook policy (no PII outputs)
├── pipeline/                 # Ingestion, validation, warehouse, events, audit, privacy, rebuild, synthetic DB
├── reports/                  # Findings-report requirements & confidentiality rules (final report pending)
├── sql/                      # One-table-per-file DuckDB SQL (9 schema, 5 transformations, 5 views)
├── tests/                    # Automated pytest suite (10 modules) and synthetic non-PII fixtures
├── Dockerfile                # Non-root Python 3.11-slim image (pipeline & CI tests)
├── .dockerignore             # Excludes Git, .venv, CSVs, PDFs, ZIPs, docs, tests, logs
├── .gitignore                # Blocks raw exports, PDFs, ZIPs, Parquet, DuckDB, secrets, logs
├── Makefile                  # Active infra targets; ingest/validate/warehouse/dashboard guarded
├── requirements.txt          # Pinned Phase 1 dependencies
├── CONTRIBUTING.md           # Protected-main PR workflow and privacy checklist
└── README.md
```

---

## 12. Team Members & Contributions (LogicVeda Team 16)

| Team Member | GitHub | Confirmed Responsibilities | Primary Modules |
| --- | --- | --- | --- |
| **Shailendra Dande** | [@imtherealsd](https://github.com/imtherealsd) | Infrastructure, Warehouse, SQL, Analytical Measures & Integration | `pipeline/{warehouse,feeder_events,synthetic_dev_db,privacy,rebuild,audit}.py`, `sql/`, `metrics/`, `.github/`, `Dockerfile`, `docs/` |
| **G Kula Theja** | [@Gkulatheja](https://github.com/Gkulatheja) | Data Loader, Ingestion, Validation & Data Quality | `pipeline/{ingest,validate,__main__}.py`, `tests/test_pipeline.py` |
| **Sulav Singh Thakuri** | [@sulavthakuri43](https://github.com/sulavthakuri43) | Dashboard, Visualization, Deployment & Findings Report | `dashboard/`, `docs/design.md`, `tests/{test_dashboard,test_database}.py`, `reports/` |

*(Note: References to **Team No. 17** in [docs/team/TEAM_WORKFLOW.md](docs/team/TEAM_WORKFLOW.md) and historical logs refer to the external peer-review team, not CivicPulse Team 16.)*

---

## 13. Documentation Links

Full index: [docs/README.md](docs/README.md)

- **Design & Contracts:** [Architecture](docs/design/ARCHITECTURE.md) | [Release 1.0 Design](docs/design.md) | [Warehouse Design](docs/design/WAREHOUSE_DESIGN.md) | [Data Quality Rules](docs/design/DATA_QUALITY_RULES.md) | [Metric Definitions](docs/design/METRIC_DEFINITIONS.md) | [Dashboard Data Contract](docs/DASHBOARD_DATA_CONTRACT.md)
- **Requirements & Acceptance:** [Project Overview](docs/requirements/PROJECT_OVERVIEW.md) | [Requirements](docs/requirements/REQUIREMENTS.md) | [Acceptance Criteria](docs/requirements/ACCEPTANCE_CRITERIA.md)
- **Verification & Roadmap:** [Week 4 Privacy & Reproducibility](docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md) | [Release Roadmap](docs/progress/RELEASE_ROADMAP.md) | [Week 1 Verification (Historical)](docs/progress/WEEK_01_VERIFICATION.md)
- **Governance:** [Contributing](CONTRIBUTING.md) | [Team Workflow](docs/team/TEAM_WORKFLOW.md) | [Document Control](docs/governance/DOCUMENT_CONTROL.md) | [Document Register](docs/governance/DOCUMENT_REGISTER.md) | [Changelog](docs/governance/CHANGELOG.md) | [Client Folder Notice](docs/client/README.md)

---

## 14. Known Limitations & Future Scope

- **Pending client business rules (explicitly marked `OPEN` / `ASSUMED`):** Official urban/rural subdivision list (`R19`), planned feeder shutdown register (`R20`), and provisional backlog age-band definitions.
- **Pending final submission deliverables:** Public Streamlit Cloud URL, final management findings report (`reports/`), demo video, and individual reflection videos (deadline: **5 January 2027**).
- **Operational polish & future scope:** Add `tests/fixtures/sample_targets_synthetic.csv` packaging only if containerized dashboard hosting is later required; refine minor chart y-axis left padding on desktop; evaluate loader edge-case recovery enhancements tracked after `PR #6`; add post-October monthly exports when supplied by client.
