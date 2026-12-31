# CivicPulse — Phase 1: Data Foundation and Service Analytics

**CivicPulse Engineering** (`CivicPulse-Dev`) — *Data. Insight. Impact.*

[![CivicPulse CI](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml)

**Release:** `v1.0.0` | **Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (`Public`, protected `main`) | **Program:** LogicVeda Data Science & Analytics Internship | **Simulated Client:** Vidarbha Urja Vitaran Limited (VUVL), Nagpur

---

## 1. Project Introduction

**CivicPulse** is an electricity service restoration and complaint-docket analytics platform built to transform monthly complaint exports into an auditable analytical warehouse, standardized Standards of Performance (SoP) measures, and an interactive operational dashboard.

**Primary client question:**
> *"I need to know whether rural consumers wait longer than the standard allows, and where."*

### Confidentiality Boundary

This repository supports **two strictly separated workflows**:
- **Authorized private client-data workflow (local/offline only):** Raw monthly exports, personal consumer fields (`CONSUMER_NAME`, `CONTACT`), generated DuckDB/Parquet files, and client PDFs remain outside Git tracking and public deployment environments.
- **Public synthetic demonstration workflow:** Automated tests, CI, quick-start commands, and the planned public Streamlit demonstration run exclusively on wholly synthetic, non-PII datasets (`tests/fixtures/` and `pipeline.synthetic_dev_db`). Real client data never enters public Git or public hosting.

---

## 2. Project Status (Week 4 — Verified on `main` @ `59c898f`)

| PR | Scope | Status on GitHub | Merge Commit (`main`) |
| --- | --- | --- | --- |
| [PR #5](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/5) | Release 1.0 design document (`docs/design.md`) | **Merged** | `b704f77` |
| [PR #6](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/6) | Monthly ingestion, Pandera validation, PII-free quarantine, idempotency | **Merged** | `1fe6928` |
| [PR #16](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/16) | R19 subdivision classification sensitivity scenarios & `ASSUMED` provenance | **Merged** | `899db13` |
| [PR #15](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/15) | `AC-04` privacy verification (`pipeline.privacy`) & `AC-05` single-command rebuild (`pipeline.rebuild`) | **Merged** | `ede9657` |
| [PR #13](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/13) | Read-only SQL parity & month-freeze acceptance audit (`pipeline.audit`) | **Merged** | `40196db` |
| [PR #19](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/19) | Week 4 `AC-04` / `AC-05` verification note (`docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md`) | **Merged** | `59c898f` |
| [PR #17](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17) | Public deployment first-start DB builder & synthetic-only guard | **Open** *(pending final privacy hardening review)* | — |
| [PR #18](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18) | Additional dashboard KPI, filter, and ranking regression tests *(stacked on `task/deploy`)* | **Open** *(approved; awaiting PR `#17` merge & retarget to `main`)* | — |

> Functional items in **PR `#17`** (automatic cold-start DB creation and strict public synthetic trust gating) and **PR `#18`** are **not yet on `main`** and are excluded from `main` capability claims below.

---

## 3. Implemented Capabilities (on `main`)

| Layer | Implemented on `main` | Key Module(s) |
| --- | --- | --- |
| **Ingestion & Idempotency** | Monthly CSV ingestion, SHA-256 run tracking, order-independent cross-file deduplication, atomic DuckDB transactions, August 2026 UTC-to-IST normalization | `pipeline/ingest.py` |
| **Validation & Quarantine** | Pandera schema validation, mixed timestamp parsing, required PII-header checks, shift-change closure flagging, PII-free quarantine Parquet with reason codes | `pipeline/validate.py` |
| **Parquet & DuckDB Warehouse** | Clean & quarantine Parquet outputs; documented one-table-per-file SQL schema (`9` tables), transformations (`5`), and reporting views (`5`); feeder-fault event clustering | `sql/`, `pipeline/warehouse.py`, `pipeline/feeder_events.py` |
| **Centralized Measures & SoP** | Single-source Python/SQL metric definitions (`M-01`–`M-09`), explicit SLA denominators, unknown-eligibility separation, shift-change sensitivity, monthly SoP & weekly stock-flow views | `metrics/definitions.py` |
| **R19 Sensitivity Scenarios** | Configurable classification scenarios (`confirmed_only`, `three_rural_assumed_only`, `scenario_a_six_rural`, `scenario_b_three_rural`) with explicit `CONFIRMED` / `ASSUMED` / `OPEN` provenance | `pipeline/warehouse.py`, `sql/schema/03_dim_subdivision.sql` |
| **Dashboard (Local Synthetic)** | Headline KPIs, lowest-first subdivision ranking, date/category/subdivision filters, daily logged and EOD backlog trend charts, missing/incomplete DB checks | `dashboard/app.py`, `pipeline/synthetic_dev_db.py` |
| **Reproducibility & Privacy** | Single-command staged rebuild (`synthetic` and `client` modes), multi-artifact PII verification CLI (`9` checks across schema/content/known-source/hygiene), read-only SQL parity & month-freeze audit | `pipeline/rebuild.py`, `pipeline/privacy.py`, `pipeline/audit.py` |
| **Testing & CI** | Automated `pytest` suite (`9` test modules) and GitHub Actions (`verify`: dependency check, pipeline check, pytest, Docker build/non-root/exclusion verification) | `tests/`, `.github/workflows/ci.yml` |

**Pending / Not Yet on `main`:**
- First-start synthetic DB auto-generation & strict public-deployment trust verification ([PR `#17`](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/17))
- Additional dashboard headline/filter/ranking AppTest assertions ([PR `#18`](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/pull/18))
- Final public Streamlit deployment URL and final management findings report (`reports/`)

---

## 4. System Architecture

```mermaid
flowchart TB
    subgraph PRIV["Authorized Private Local Boundary (Never Committed or Deployed)"]
        RAW["Raw Monthly Docket CSVs\n(Contains PII: CONSUMER_NAME, CONTACT)"]
        TARGETS["SLA Targets CSV"]
    end

    subgraph SYN["Public Synthetic Boundary (CI & Local Demo)"]
        SYNGEN["Synthetic Fixtures & Dev DB Generator\n(tests/fixtures/, pipeline.synthetic_dev_db)"]
    end

    subgraph PIPE["Data Processing Pipeline (pipeline/)"]
        ING["Ingestion & SHA-256 Tracking\n(pipeline/ingest.py)"]
        VAL["Pandera Validation & PII Stripping\n(pipeline/validate.py)"]
        QUAR["PII-Free Quarantine Parquet\n(data/quarantine/)"]
        CLEAN["Clean Docket Parquet\n(data/clean/)"]
    end

    subgraph WH["Analytical Layer (sql/, pipeline/, metrics/)"]
        DDB["DuckDB Warehouse\n9 Tables, 5 Transformations, 5 Views\n(R19 Scenarios & Feeder Events)"]
        MET["Centralized Metrics Layer\n(metrics/definitions.py: M-01 to M-09)"]
    end

    subgraph VER["Verification & Governance"]
        PRV["AC-04 Privacy Verification\n(pipeline/privacy.py)"]
        AUD["Read-Only Parity & Freeze Audit\n(pipeline/audit.py)"]
        REB["AC-05 Single-Command Rebuild\n(pipeline/rebuild.py)"]
    end

    subgraph UI["Presentation (Synthetic Only for Public Hosting)"]
        DASH["Streamlit Operations Dashboard\n(dashboard/app.py)"]
    end

    RAW -. "authorized local mode only" .-> ING
    TARGETS -. "local SLA config" .-> DDB
    SYNGEN --> ING
    SYNGEN --> DDB

    ING --> VAL
    VAL --> CLEAN
    VAL --> QUAR
    CLEAN --> DDB
    DDB --> MET
    MET --> DASH

    REB --> ING
    REB --> DDB
    REB --> PRV
    AUD --> DDB
    PRV --> CLEAN
    PRV --> QUAR
    PRV --> DDB
```

---

## 5. Technology Stack

- **Language & Core Data:** Python `3.11+` | `pandas` `3.1.2` | `pyarrow` `26.0.1` (Parquet) | `pandera` `0.36.0`
- **Warehouse & Analytics:** `duckdb` `2.0.1` | SQL (star schema, transformations, reporting views)
- **Visualization:** `streamlit` `1.68.0` | `altair` `6.4.0`
- **Quality & Automation:** `pytest` `9.2.0` | `Docker` (`python:3.11-slim`, non-root) | GitHub Actions (`CivicPulse CI / verify`)

Exact pinned versions are declared in [requirements.txt](requirements.txt).

---

## 6. Installation & Quick Start

Python **3.11 or higher** is required. All examples below use **synthetic-only data** and safe repository-relative or disposable paths.

### 1. Clone and Create Virtual Environment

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

### 2. Install & Verify Dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

### 3. Run Pipeline Initialization vs. Full Synthetic Rebuild

- **Quick environment & workspace check** (does not build DuckDB):
  ```bash
  python -m pipeline
  ```
- **Generate the synthetic development DuckDB database** (required before starting `dashboard/app.py` on current `main` until PR `#17` merges):
  ```bash
  python -m pipeline.synthetic_dev_db
  ```
- **Run the full single-command synthetic rebuild (`AC-05`)** across ingestion, validation, warehouse build, metrics, and privacy verification:
  ```bash
  python -m pipeline.rebuild --mode synthetic --overwrite
  ```

### 4. Start the Local Streamlit Dashboard (Synthetic Data)

```bash
python -m streamlit run dashboard/app.py
```

*(Optionally point to another generated synthetic database using `CIVICPULSE_DB`.)*

### 5. Run Verification Commands

```bash
# Automated test suite
python -m pytest -q

# Privacy check (repo-only scan; add --db, --clean-dir, --quarantine-dir, --raw-dir for artifact scans)
python -m pipeline.privacy

# Read-only SQL parity & self-freeze audit against the generated synthetic DB
python -m pipeline.audit --db data/warehouse/civicpulse_synthetic_dev.duckdb --self-freeze
```

> **Note on `Makefile` targets:** `make pipeline`, `make test`, `make rebuild`, `make privacy`, `make docker-build`, `make docker-run`, `make docker-test`, and `make clean` are wired. The `ingest`, `validate`, `warehouse`, and `dashboard` targets in `Makefile` remain **intentionally guarded** placeholders; invoke the Python module commands above directly.

---

## 7. Dashboard Overview (Synthetic Demonstration)

The local Streamlit dashboard ([dashboard/app.py](dashboard/app.py)) consumes centralized helpers from [metrics/definitions.py](metrics/definitions.py) over read-only DuckDB connections:

- **Headline KPIs:** Dockets received, Still open, and Within standard (%) — with explicit notice that percentages exclude dockets whose standard is not yet known.
- **Subdivision Ranking:** Sorted lowest within-standard (%) first to spotlight priority areas.
- **Interactive Filters:** Logged date range (through the reporting cutoff), complaint category, and subdivision.
- **Trend Charts:** Daily dockets logged and end-of-day open backlog (filling quiet days with zero).

**Verified synthetic demonstration figures** *(not client data)*:

| Filter Selection | Dockets Received | Still Open | Within Standard |
| --- | --- | --- | --- |
| Default (all synthetic records) | `28` | `7` | `52.0%` |
| `NO SUPPLY` + `HINGNA` | `4` | `1` | `50.0%` |

*(Screenshots are deferred until PR `#17` merges so published visuals match `main` directly.)*

---

## 8. Testing & Verification (`main` @ `59c898f`)

Latest post-merge GitHub Actions run — **[CivicPulse CI #76](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/runs/52901443128)** (`Success`):
- **Host automated suite:** `62 passed, 1 skipped` *(local Windows host runs skip `test_container_runs_non_root_with_clean_app_tree` when Docker daemon is unavailable)*
- **Container test suite:** `57 passed, 6 skipped`
- **Checks covered:** Python `3.11`, `pip check`, `python -m pipeline`, `pytest`, Docker image build, non-root execution, and `.dockerignore` confidential-file exclusions.

Open PR test counts and pre-release simulations are tracked separately in [docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md](docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md) and PR reviews, not counted as current `main` results.

---

## 9. Privacy & Reproducibility (`AC-04` & `AC-05`)

Full verification details and links are maintained in [docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md](docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md):

- **`AC-04` (Historical full verification on `main` `40196db`):** **`9/9` checks passed, `0` findings** across DuckDB schema/content, known-source CSV cross-checks, clean & quarantine Parquet files, rebuild summary JSON, `dashboard/app.py`, and tracked Git files. *(Note: running `python -m pipeline.privacy` without `--db` / Parquet / `--raw-dir` performs a limited repo-and-dashboard scan and reports unavailable data artifact categories explicitly.)*
- **`AC-05` (Isolated single-command rebuild on `main` `40196db`):** Rebuilt April baseline (`6` files) and full 12-month client-mode dataset (`12` files) from scratch in isolated temporary directories with raw archive `SHA-256` unchanged, read-only audit database `SHA-256` unchanged, and matched-baseline April month-freeze `PASS` across all four R19 scenarios (`confirmed_only`, `three_rural_assumed_only`, `scenario_a_six_rural`, `scenario_b_three_rural`).
- **Open business-rule assumptions:** Official urban/rural subdivision list (`R19`), planned feeder shutdown register (`R20`), and provisional backlog age-band definitions remain pending client confirmation and are explicitly labeled as `OPEN` or `ASSUMED` in warehouse configuration.

---

## 10. Deployment Status

- **Intended public hosting:** Git-backed Streamlit hosting serving **wholly synthetic data only** (no login gate, no client DB, no `CIVICPULSE_DB` secret pointing to private storage).
- **Current status:** **Pending** completion of the **PR `#17`** privacy-hardening review gate, merge to `main`, and verification of the hosting environment. No live public URL is published yet.
- **Docker cold-start limitation:** `.dockerignore` intentionally excludes `*.csv` and `tests/` (including `tests/fixtures/sample_targets_synthetic.csv`), so the unmodified `Dockerfile` is verified for pipeline/test execution but does **not** support self-contained dashboard cold-start deployment.

---

## 11. Repository Structure

```text
civicpulse-service-analytics/
├── .github/                  # CI workflow (ci.yml) and PR template
├── dashboard/                # Implemented Streamlit dashboard (app.py) and module README
├── data/                     # Local raw, clean, quarantine, warehouse dirs (.gitkeep only)
├── docs/                     # Architecture, design, data contract, requirements, progress, governance
├── metrics/                  # Centralized analytical measures (definitions.py, __init__.py)
├── notebooks/                # Exploratory notebook policy README (no PII outputs)
├── pipeline/                 # Ingestion, validation, warehouse, feeder events, metrics/audit/privacy/rebuild CLIs
│   ├── __main__.py           # `python -m pipeline` initialization check
│   ├── audit.py              # Read-only SQL parity & month-freeze audit
│   ├── config.py             # Workspace path definitions
│   ├── feeder_events.py      # Feeder-fault event clustering logic
│   ├── ingest.py             # Monthly CSV ingestion, dedup, SHA-256 run tracking
│   ├── privacy.py            # AC-04 multi-artifact PII verification CLI
│   ├── rebuild.py            # AC-05 single-command staged rebuild CLI
│   ├── synthetic_dev_db.py   # Wholly synthetic DuckDB warehouse generator
│   ├── validate.py           # Pandera validation, timestamp normalization, quarantine
│   └── warehouse.py          # DuckDB schema/transformation/view orchestrator & R19 scenarios
├── reports/                  # Findings-report guide & confidentiality rules (final report pending)
├── sql/                      # One-file-per-table DuckDB SQL (9 schema, 5 transformations, 5 views)
├── tests/                    # Automated pytest suite (9 modules) and synthetic non-PII fixtures
├── Dockerfile                # Non-root Python 3.11-slim container image
├── .dockerignore             # Excludes Git, .venv, raw files, CSVs, PDFs, ZIPs, docs, tests
├── .gitignore                # Blocks raw exports, PDFs, ZIPs, Parquet, DuckDB, secrets, logs
├── Makefile                  # Working infra targets; ingest/validate/warehouse/dashboard guarded
├── requirements.txt          # Pinned Phase 1 dependencies
├── CONTRIBUTING.md           # Protected-main PR workflow and privacy checklist
└── README.md
```

---

## 12. Team & Contributions (LogicVeda Team 16)

| Team Member | GitHub | Confirmed Responsibilities | Primary Modules |
| --- | --- | --- | --- |
| **Shailendra Dande** | [@imtherealsd](https://github.com/imtherealsd) | Infrastructure, Warehouse, SQL, Analytical Measures & Integration | `pipeline/{warehouse,feeder_events,synthetic_dev_db,privacy,rebuild,audit}.py`, `sql/`, `metrics/`, `.github/`, `Dockerfile`, `docs/` |
| **G Kula Theja** | [@Gkulatheja](https://github.com/Gkulatheja) | Data Loader, Ingestion, Validation & Data Quality | `pipeline/{ingest,validate,__main__}.py`, `tests/test_pipeline.py` |
| **Sulav Singh Thakuri** | [@sulavthakuri43](https://github.com/sulavthakuri43) | Dashboard, Visualization & Findings Report | `dashboard/`, `docs/design.md`, `tests/test_dashboard.py`, `reports/` |

*(Note: References to **Team No. 17** in [docs/team/TEAM_WORKFLOW.md](docs/team/TEAM_WORKFLOW.md) and historical Week 1 logs refer to the separate peer-review team, not CivicPulse Team 16.)*

---

## 13. Documentation & Governance

Full index: [docs/README.md](docs/README.md)

- **Architecture & Contracts:** [System Architecture](docs/design/ARCHITECTURE.md) | [Release 1.0 Design (`docs/design.md`)](docs/design.md) | [Warehouse Design](docs/design/WAREHOUSE_DESIGN.md) | [Data Quality Rules](docs/design/DATA_QUALITY_RULES.md) | [Metric Definitions](docs/design/METRIC_DEFINITIONS.md) | [Dashboard Data Contract](docs/DASHBOARD_DATA_CONTRACT.md)
- **Requirements & Acceptance:** [Project Overview](docs/requirements/PROJECT_OVERVIEW.md) | [Requirements Traceability](docs/requirements/REQUIREMENTS.md) | [Acceptance Criteria](docs/requirements/ACCEPTANCE_CRITERIA.md)
- **Progress & Verification:** [Release Roadmap](docs/progress/RELEASE_ROADMAP.md) | [Week 4 Privacy & Reproducibility Verification](docs/progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md) | [Week 1 Verification (Historical)](docs/progress/WEEK_01_VERIFICATION.md)
- **Collaboration & Governance:** [Contributing Guide](CONTRIBUTING.md) | [Team Workflow](docs/team/TEAM_WORKFLOW.md) | [Document Control](docs/governance/DOCUMENT_CONTROL.md) | [Document Register](docs/governance/DOCUMENT_REGISTER.md) | [Changelog](docs/governance/CHANGELOG.md) | [Client Folder Notice](docs/client/README.md)
