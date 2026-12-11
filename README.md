# CivicPulse — Phase 1: Data Foundation and Service Analytics

**CivicPulse Engineering** (`CivicPulse-Dev`) — *Data. Insight. Impact.*

[![CivicPulse CI](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/CivicPulse-Dev/civicpulse-service-analytics/actions/workflows/ci.yml)

**Release:** `v1.0.0` | **Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (`Public`, protected `main`) | **Program:** LogicVeda Data Science & Analytics Internship | **Client:** Vidarbha Urja Vitaran Limited (VUVL), Nagpur

---

## 1. Project Overview & Current Status

CivicPulse turns VUVL public electricity complaint docket exports into an auditable DuckDB-over-Parquet warehouse, standardized operational metrics, an interactive Streamlit dashboard, and an evidence-based findings report.

**Primary client question:**
> *"I need to know whether rural consumers wait longer than the standard allows, and where."*

**Current implementation status:**
- **Week 1 Foundation (Implemented & Merged on `main` `2b7fa11`):** Isolated Python `3.11+` `.venv`, pinned dependencies, one-command pipeline initialization stub (`python -m pipeline`), `pytest` verification suite (`7/7` synthetic tests), non-root `Dockerfile`, `.dockerignore`, `Makefile`, `.github/workflows/ci.yml`, and active `main` branch protection.
- **Open Week 1 Closure PRs:** `PR #4` (`docs/week1-post-merge-verification`, repository cleanup, governance controls, and client-doc handover) and teammate `PR #5` (`sulavthakuri43-patch-1`, `docs/design.md`).
- **Scheduled for Weeks 2–4 (Placeholders Only):** `ingest.py`, `validate.py`, `sql/` transformations/views, `metrics/`, `dashboard/`, and `reports/` are not yet implemented.

---

## 2. Technology Stack (Phase 1)

- **Runtime & Data:** Python `3.11+`, `pandas`, `pyarrow` (Parquet), `pandera`, `duckdb`
- **Dashboard & Packaging:** `streamlit`, `Docker`, `Makefile`
- **Testing & CI:** `pytest`, GitHub Actions (`CivicPulse CI / verify`)

---

## 3. Confirmed Team Members & Roles

| Team Member | GitHub | Confirmed Responsibilities | Target Areas |
| --- | --- | --- | --- |
| **Shailendra Dande** | `@imtherealsd` | Infrastructure, Warehouse, SQL & Analytical Measures | Week 1 setup, `sql/`, `metrics/` |
| **G Kula Theja** | `@Gkulatheja` | Data Loader, Ingestion, Validation & DQ Checks | `pipeline/ingest.py`, `pipeline/validate.py`, `tests/` |
| **Sulav Singh Thakuri** | `@sulavthakuri43` | Dashboard, Visualization & Findings Report | `dashboard/`, `reports/` |

---

## 4. Repository Structure

```text
civicpulse-service-analytics/
├── .github/                  # GitHub Actions CI workflow and PR template
├── pipeline/                 # Week 1 entrypoint (__main__.py) + Week 2 stubs (ingest.py, validate.py)
├── sql/                      # Reserved DuckDB DDL, transformations, and views (Weeks 2–3)
├── metrics/                  # Reserved centralized metric calculations (Week 3)
├── dashboard/                # Reserved Streamlit operations dashboard (Week 3)
├── notebooks/                # Exploratory analysis rules (no PII outputs)
├── reports/                  # Reserved management findings report (Week 4)
├── tests/                    # Automated Week 1 pytest suite and synthetic non-PII fixture
├── data/                     # Local raw, clean, quarantine, warehouse dirs (.gitkeep only)
├── docs/                     # Organized engineering, requirements, team, progress, governance, and client index
├── Dockerfile                # Reproducible non-root Python 3.11-slim image
├── .dockerignore             # Excludes Git, .venv, raw files, PDFs, ZIPs, docs, and tests
├── .gitignore                # Excludes .venv, PDFs, ZIPs, CSVs, Parquet, DuckDB, and secrets
├── Makefile                  # Working pipeline/test targets; safely guarded Week 2–3 targets
├── requirements.txt          # Pinned Phase 1 Python dependencies
├── CONTRIBUTING.md           # Protected-main PR workflow and data privacy checklist
└── README.md
```

---

## 5. Installation & Setup

Python **3.11 or higher** is required. Keep all raw exports, PDFs, and `.zip` archives outside Git tracking.

### Windows PowerShell

```powershell
uv venv --python 3.11 --seed .venv   # or: py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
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

---

## 6. Running the Pipeline & Tests

### Native Python Commands (Recommended on Windows when `make` is unavailable)

```bash
python -m pipeline
python -m pytest -q
```

### Using `make` (Linux / macOS / Windows with GNU Make)

```bash
make pipeline
make test
```

*(Future `Makefile` targets—`ingest`, `validate`, `warehouse`, `dashboard`, `rebuild`—intentionally exit nonzero until implemented in Weeks 2–3.)*

---

## 7. Docker Usage

Build and run the containerized Week 1 pipeline stub (non-root user `civicpulse` on `python:3.11-slim`):

```powershell
docker build -t civicpulse:dev .
docker run --rm civicpulse:dev
```

Run tests inside the container (PowerShell):

```powershell
docker run --rm -v "${PWD}\tests:/app/tests:ro" civicpulse:dev python -m pytest -v
```

*(On Linux/macOS replace `${PWD}\tests` with `$(pwd)/tests`.)*

---

## 8. Team Collaboration Workflow

- `main` is protected (`1` independent approving review + `verify` CI check required; direct pushes, force pushes, and deletions blocked).
- Work on short-lived task branches from your own GitHub account (`task/*`, `docs/*`, `chore/*`) and follow [CONTRIBUTING.md](CONTRIBUTING.md) and [.github/pull_request_template.md](.github/pull_request_template.md).

---

## 9. Documentation Navigation

Browse the full documentation map at [docs/README.md](docs/README.md):

- **Design (`docs/design/`):** [Architecture](docs/design/ARCHITECTURE.md) | [Warehouse Design](docs/design/WAREHOUSE_DESIGN.md) | [Data Quality Rules](docs/design/DATA_QUALITY_RULES.md) | [Metric Definitions](docs/design/METRIC_DEFINITIONS.md) *(note: teammate PR `#5` also proposes `docs/design.md`, pending team alignment before merge)*
- **Requirements (`docs/requirements/`):** [Project Overview](docs/requirements/PROJECT_OVERVIEW.md) | [Requirements Traceability](docs/requirements/REQUIREMENTS.md) | [Acceptance Criteria](docs/requirements/ACCEPTANCE_CRITERIA.md)
- **Team & Progress (`docs/team/`, `docs/progress/`):** [Team Workflow](docs/team/TEAM_WORKFLOW.md) | [Release Roadmap](docs/progress/RELEASE_ROADMAP.md) | [Week 1 Verification](docs/progress/WEEK_01_VERIFICATION.md)
- **Governance & Client Handover (`docs/governance/`, `docs/client/`):** [Document Control](docs/governance/DOCUMENT_CONTROL.md) | [Document Register](docs/governance/DOCUMENT_REGISTER.md) | [Changelog](docs/governance/CHANGELOG.md) | [Client Folder Notice](docs/client/README.md)

---

## 10. Confidentiality & Data Protection Rules

- **Never commit** raw CSV exports, `VUVL_dockets_*.zip`, client BRD/report-format PDFs, controlled `CP-P1-*-001` PDFs, `.parquet` files, `.duckdb` databases, or credentials (`.gitignore` enforces blanket `*.pdf` and `*.zip` rules).
- **Never expose** personal data (`CONSUMER_NAME`, `CONTACT`) outside protected local raw storage in logs, quarantine files, fixtures, notebooks, or screenshots.
- **PII-free does not mean non-confidential:** Internal VUVL deliverables and aggregate outputs require explicit authorization before external publication.
- Automated tests must run strictly against synthetic non-PII fixtures (`tests/fixtures/sample_dockets_synthetic.csv`).
