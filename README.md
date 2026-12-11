# CivicPulse — Phase 1: Data Foundation and Service Analytics

**CivicPulse Engineering** (`CivicPulse-Dev`) — *Data. Insight. Impact.*

[![CivicPulse CI](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml)

- **Release:** `v1.0.0` (Week 1 Foundation Merged on `main` `2b7fa11`; Governance Sync Open via `PR #4`)
- **Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (`Public`, protected `main`; legacy setup origin: `imtherealsd/civicpulse-service-analytics`)
- **Program:** LogicVeda Engineering Internship (Data Science and Analytics)
- **Client Engagement:** Vidarbha Urja Vitaran Limited (VUVL), Nagpur
- **Active Team:** 3 contributors (`Shailendra Dande` `@imtherealsd`, `G Kula Theja` `@Gkulatheja`, `Sulav Singh Thakuri` `@sulavthakuri43`)

## Overview

CivicPulse is a service analytics platform designed to turn electricity complaint docket exports into an auditable DuckDB-over-Parquet warehouse, standardized operational metrics, an interactive Streamlit dashboard, and an evidence-based findings report.

**Primary client question:**
> *"I need to know whether rural consumers wait longer than the standard allows, and where."*

This repository currently contains the **Week 1 foundation**: Python 3.11+ environment specification, reproducible pinned dependencies, Docker configuration, CI workflow, one-command pipeline initialization stub, automated Week 1 tests, and requirements/design/governance documentation. Full ingestion, validation, warehouse transformations, centralized metrics, and the dashboard are scheduled for Weeks 2–4.

## Team & Role Split

Agreed during the team call on **10 December 2026** (confirmed via PR `#3` commit `91f22de` / merge `5291c1b`):

| Role | Responsibility & Target Modules | Team Member | Status |
| :--- | :--- | :--- | :--- |
| **Loader** | Data ingestion, PII removal & deduplication (`pipeline/ingest.py` — planned Week 2) | **G Kula Theja** (`@Gkulatheja`) | Confirmed |
| **Checks** | Validation rules, quarantine logs & tests (`pipeline/validate.py`, `tests/`) | **G Kula Theja** (`@Gkulatheja`) | Confirmed |
| **Warehouse** | DuckDB SQL tables & feeder fault grouping (`sql/`, planned `pipeline/feeder_events.py` + Week 1 Infra) | **Shailendra Dande** (`@imtherealsd`) | Confirmed |
| **Measures** | Single-source metric & SLA formulas (`metrics/`, planned `metrics/definitions.py`) | **Shailendra Dande** (`@imtherealsd`) | Confirmed |
| **Dashboard** | Live Streamlit operations dashboard (`dashboard/`, planned `dashboard/app.py`) | **Sulav Singh Thakuri** (`@sulavthakuri43`) | Confirmed |
| **Report** | Automated SoP statements & Management Findings Report (`reports/`, `docs/`, planned `pipeline/reports.py`) | **Sulav Singh Thakuri** (`@sulavthakuri43`) *(or 4th member, per PR `#3`)* | Confirmed |

## Technology Stack (Phase 1)

- **Language:** Python 3.11+
- **Data Processing & Validation:** `pandas`, `pyarrow`, `pandera`
- **Warehouse & SQL:** `duckdb` over Parquet
- **Dashboard:** `streamlit`
- **Testing & CI:** `pytest`, GitHub Actions
- **Packaging & Automation:** `Dockerfile`, `Makefile`

## Repository Structure

```text
civicpulse-service-analytics/
├── .github/                  # GitHub Actions CI and pull request template
├── pipeline/                 # One-command pipeline stub and Week 2 placeholders
├── sql/                      # Reserved DDL, transformations, and views (Weeks 2-3)
├── metrics/                  # Reserved centralized metric layer (Week 3)
├── dashboard/                # Reserved Streamlit application (Week 3)
├── notebooks/                # Exploratory profiling rules (no PII outputs)
├── reports/                  # Reserved management findings report (Week 4)
├── tests/                    # Automated tests and synthetic non-PII fixtures
├── data/                     # Local raw, clean, quarantine, warehouse dirs (.gitkeep only)
├── docs/                     # Public engineering docs, README hub & governance/ register
├── Dockerfile
├── .dockerignore
├── .gitignore
├── Makefile
├── requirements.txt
├── CONTRIBUTING.md
└── README.md
```

## Setup and Installation

Python **3.11 or higher** is required. Keep confidential raw files (`data/raw/`, `.zip`, `.pdf`) outside Git.

### Windows PowerShell

```powershell
# Create an isolated Python 3.11+ virtual environment (example with Python launcher or uv)
uv venv --python 3.11 --seed .venv
# Or if Python 3.11+ is on PATH:
# py -3.11 -m venv .venv

# Activate the environment
.\.venv\Scripts\Activate.ps1

# Verify Python version and install pinned dependencies
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

### Linux and macOS

```bash
python3.11 -m venv .venv
source .venv/bin/activate

python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

## Running the Week 1 Pipeline Stub and Tests

### Native Python Commands (Recommended on Windows when `make` is unavailable)

```bash
python -m pipeline
python -m pytest -q
```

### Using `make` (Linux / macOS / Windows with GNU Make installed)

```bash
make pipeline
make test
```

Reserved future Makefile targets (currently exit nonzero until their assigned weeks):

- `make ingest` (Week 2)
- `make validate` (Week 2)
- `make warehouse` (Week 2)
- `make dashboard` (Week 3)
- `make rebuild` (Weeks 2–3)

## Docker Usage

Build and run the containerized Week 1 pipeline stub (requires a running Docker daemon; verified on Docker `29.10.1` with `Python 3.11.18` as non-root user `civicpulse`):

```bash
docker build -t civicpulse:dev .
docker run --rm civicpulse:dev
```

No raw client files, PDFs, credentials, or derived databases are copied into the Docker image (enforced via `.dockerignore`).

## Data Protection & Responsible Handling

- **Never commit** raw client CSVs, `VUVL_dockets_*.zip`, client PDFs, controlled `CP-P1-*-001` PDFs, `.parquet` files, `.duckdb` databases, or credentials (`.gitignore` enforces blanket `*.pdf` and `*.zip` exclusions; keep them enabled).
- **PII-free does not mean non-confidential:** Never expose consumer identifiers (`CONSUMER_NAME`, `CONTACT`) anywhere outside protected raw storage, and publish aggregate client figures only when explicitly authorized (`Q13`).
- Use `tests/fixtures/sample_dockets_synthetic.csv` (synthetic, non-PII records only) for automated testing.

## Documentation Index

Start at the [CivicPulse Documentation Hub](docs/README.md) or browse directly:

- **Governance & Control:** [Document Control Standard](docs/governance/DOCUMENT_CONTROL.md) | [Controlled Document Register](docs/governance/DOCUMENT_REGISTER.md) | [Documentation Changelog](docs/governance/CHANGELOG.md)
- **Engineering & Design:** [Project Overview](docs/PROJECT_OVERVIEW.md) | [Requirements Traceability](docs/REQUIREMENTS.md) | [System Architecture](docs/ARCHITECTURE.md) | [Preliminary Warehouse Design](docs/WAREHOUSE_DESIGN.md) | [Data Quality Rules & Reason Codes](docs/DATA_QUALITY_RULES.md) | [Proposed Metric Definitions](docs/METRIC_DEFINITIONS.md)
- **Collaboration & Verification:** [Client Clarification Questions](docs/CLIENT_QUESTIONS.md) | [Client Decisions Register](docs/CLIENT_DECISIONS.md) | [Team Collaboration Workflow](docs/TEAM_WORKFLOW.md) | [Acceptance Criteria Matrix](docs/ACCEPTANCE_CRITERIA.md) | [Release Roadmap](docs/RELEASE_ROADMAP.md) | [Week 1 Verification Report](docs/WEEK_01_VERIFICATION.md)

### Controlled Documentation Suite Inventory (`v0.1`, Offline Vault)

Stored outside public Git in `CivicPulse_Confidential/documentation/week-01/` (`Not for public GitHub`; **zero documents marked `APPROVED` without formal sign-off**):

| Document ID | Formal Document | Related Public Summary | Revision & Status |
| --- | --- | --- | --- |
| `CP-P1-SDD-001` | System Design Document (`6` pp.) | `docs/ARCHITECTURE.md`, `docs/WAREHOUSE_DESIGN.md`, `docs/DATA_QUALITY_RULES.md` | `v0.1` — `DRAFT` (Pending Day 7 approval) |
| `CP-P1-RRM-001` | Roles and Responsibility Matrix (`2` pp.) | `docs/TEAM_WORKFLOW.md` | `v0.1` — `DRAFT` (Updated in Markdown for `PR #3`) |
| `CP-P1-CCR-001` | Client Clarification Register (`3` pp.) | `docs/CLIENT_QUESTIONS.md` | `v0.1` — `DRAFT` (Pending client submission/reply) |
| `CP-P1-IVR-001` | Infrastructure Verification Report (`3` pp.) | `docs/WEEK_01_VERIFICATION.md` | `v0.1` — `DRAFT` (Evidence verified cleanly on `main`) |
| `CP-P1-MOM-001` | Minutes of Meeting (`2` pp.) | *Restricted template offline* | `v0.1` — `DRAFT` *(Template — not recorded)* |
| `CP-P1-DLG-001` | Decision Log (`3` pp.) | `docs/CLIENT_DECISIONS.md` | `v0.1` — `DRAFT` (`GD-01`..`GD-04` tracked) |
| `CP-P1-WPR-001` | Weekly Progress Report (`2` pp.) | `docs/RELEASE_ROADMAP.md`, `docs/WEEK_01_VERIFICATION.md` | `v0.1` — `DRAFT` (Pending Week 1 sign-offs) |
