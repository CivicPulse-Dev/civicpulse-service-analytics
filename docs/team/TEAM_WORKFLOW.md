# Team Collaboration Workflow, Role Allocation & Individual Evaluation Guide

## 1. Team Role Allocation (3 Active Contributors Across 5 Functional Responsibilities)

The active CivicPulse team consists of **3 contributors** covering all **5 functional responsibilities**:

| Team Member | Confirmed Functional Responsibilities | Primary Modules & Planned Targets | Allocation Status |
| --- | --- | --- | --- |
| **Shailendra Dande** (`@imtherealsd`) | **Infrastructure + 3. Data Warehouse + 4. Analytical Measures** | GitHub/CI/Docker/pipeline stub, `sql/schema/`, `sql/transformations/`, `sql/views/`, `metrics/`, DuckDB star schema, daily table, feeder-fault clustering (planned `pipeline/feeder_events.py`), single-source metrics (planned `metrics/definitions.py`) | **Confirmed (`PR #3`, 10 Dec 2026)** |
| **G Kula Theja** (`@Gkulatheja`) | **1. Data Loader + 2. Data Checks & Validation** | `pipeline/ingest.py`, `pipeline/validate.py`, Pandera checks, quarantine Parquet, PII stripping, deduplication, and `tests/` | **Confirmed (`PR #3`, 10 Dec 2026)** |
| **Sulav Singh Thakuri** (`@sulavthakuri43`) | **5. Dashboard & Findings Report** | `dashboard/` (planned `dashboard/app.py`), automated SoP statements & Management Findings Report (`reports/`, `docs/`, planned `pipeline/reports.py`; `PR #3` noted *"or 4th member"* on Report) | **Confirmed (`PR #3`, 10 Dec 2026)** |

> *Governance note:* Team role split was agreed on the 10 December 2026 team call, documented in `PR #3` (`91f22de`, `5291c1b`, and `74f5745`) by `@Gkulatheja`, formally approved on `PR #3` by `@imtherealsd` (`#pullrequestreview-6283733033`), and echoed in `PR #5` (`docs/design.md` §8) by `@sulavthakuri43`. Client clarification/decision documentation belongs exclusively to teammate owners (`G Kula Theja` / `Sulav Singh Thakuri` — see [client/README.md](../client/README.md)); Shailendra's earlier client draft files were withdrawn on `12 Dec 2026`. Prospective Weeks 2–4 filenames remain unimplemented until their scheduled weeks.

## 2. Git & GitHub Collaboration Rules (BRD Annexure A.4)

- Canonical organization repository: `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (**Public** repository; `main` branch protected).
- Every contributor works from **their own GitHub account** so commits reflect genuine individual authorship.
- Protect `main` (active classic branch protection rule: require pull request + `1` required approval + `verify` CI check; force pushes and branch deletions blocked). **No direct commits to `main`.**
- Use short-lived task branches:
  - `task/week1-project-setup`
  - `task/data-ingestion`
  - `task/data-validation`
  - `task/warehouse`
  - `task/metrics`
  - `task/dashboard-reporting`
- Never force-push `main`, rewrite shared history, commit raw data, or fabricate commits.
- Open every PR using [.github/pull_request_template.md](../../.github/pull_request_template.md).

## 3. Individual Evaluation & Viva Preparation (Week 1 Setup Task)

LogicVeda evaluates individual contributions across live presentation (50 marks), monthly test (20), project submission (10), GitHub contributions (10; requires >= 8 qualifying days with >= 10 lines of own non-doc/non-data code), and attendance/consistency (10).

### File-by-File Walkthrough for the Week 1 Setup Owner

| File | Purpose & Key Decisions |
| --- | --- |
| [pipeline/__main__.py](../../pipeline/__main__.py) | CLI entrypoint (`python -m pipeline`) returning `0` on valid environment checks and `1` on failures; modular check functions make unit testing and Week 2 extension straightforward. |
| [pipeline/config.py](../../pipeline/config.py) | Centralizes `REQUIRED_PYTHON_VERSION = (3, 11)`, `CORE_DEPENDENCIES`, and `WorkspacePaths` so paths are never hardcoded in multiple files. |
| [pipeline/ingest.py](../../pipeline/ingest.py), [pipeline/validate.py](../../pipeline/validate.py) | Explicit Week 2 extension points raising `NotImplementedError` rather than pretending later stages exist. |
| [requirements.txt](../../requirements.txt) | Exact pinned dependency versions (`duckdb==2.0.1`, `pandas==3.1.2`, `pandera==0.36.0`, `pyarrow==26.0.1`, `streamlit==1.68.0`, `pytest==9.2.0`) generated from a clean Python 3.11.15 `.venv`. |
| [Dockerfile](../../Dockerfile) & [.dockerignore](../../.dockerignore) | Uses `python:3.11-slim`, installs pinned `requirements.txt`, drops root privileges (`USER civicpulse`), excludes `.git/`, `.venv/`, raw zips/CSVs/PDFs, and defaults to `python -m pipeline`. |
| [Makefile](../../Makefile) | Exposes working `pipeline` and `test` targets while explicitly failing reserved Week 2–3 targets (`ingest`, `validate`, `warehouse`, `dashboard`, `rebuild`) with nonzero exit until implemented. |
| [tests/test_pipeline.py](../../tests/test_pipeline.py) | Verifies Python 3.11+ gating, dependency checks, missing-directory failure path, empty-workspace execution (no confidential files needed), `NotImplementedError` contracts, and synthetic non-PII fixture schema. |
| [.github/workflows/ci.yml](../../.github/workflows/ci.yml) | Runs `pip check`, `python -m pipeline`, and `python -m pytest -q` on Python 3.11 on every push and PR. |
| [.gitignore](../../.gitignore) | Blocks `.venv/`, raw client zip/CSVs, confidential PDFs, `.parquet`, and `.duckdb` files from Git while keeping `tests/fixtures/*.csv` and `.gitkeep` structure markers. |

### Essential Commands the Owner Should Know

```powershell
# Activate isolated environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Verify interpreter, dependency graph, pipeline stub, and tests
python --version
python -m pip check
python -m pipeline
python -m pytest -v

# Check repo cleanliness before staging/committing
git status
```

### Sample Viva Questions

1. **Why create `.venv` with Python 3.11.15 when the system `python` is 3.10.11?** Because Phase 1 requires Python 3.11+ (BRD Annexure A.1), and modifying the global Windows Python could break other system tools.
2. **How do you prevent confidential client files or PII from entering Git or Docker?** `.gitignore` excludes `VidarbhaUrja-BRD-v1.0.pdf`, `VUVL_report_formats.pdf`, `*.zip`, `data/raw/*`, `*.csv` (except `tests/fixtures/*.csv`), `*.parquet`, and `*.duckdb`; `.dockerignore` mirrors those exclusions so Docker builds never include client exports.
3. **Why do `ingest_month` and `validate_month` raise `NotImplementedError` instead of returning `True`?** To uphold honesty and Week 1 scope discipline—future stages are explicitly unimplemented until Week 2 and cannot emit false-positive success.
4. **Why does `python -m pipeline` accept `--project-root`?** It decouples path verification from the module installation folder so automated tests can verify both clean-room execution and missing-directory error handling (`exit 1`) using `tmp_path`.

### Suggested Live Modification Practice Exercises

1. Add a `--verbose` or `--json` flag to `pipeline/__main__.py` and write a corresponding unit test in `tests/test_pipeline.py`.
2. Add a check verifying `sql/` and `tests/fixtures/` exist inside `check_workspace_directories` (or a new check function) and test its failure path.
3. Add a unit test ensuring `.gitignore` ignores `*.duckdb` and `VUVL_dockets_*.zip` patterns cleanly.

## 4. Cross-Team Code Review Plan — Team No. 17 (Weeks 1–2)

Each of the **3 active team members** must review **Team No. 17** during Weeks 1–2:
1. Open 1 actual pull request in Team No. 17's repository (`pranavingole1425/CivicPulse-Phase-1-Data-Foundation-and-Service-Analytics`).
2. Read the changed code thoroughly (do not rubber-stamp).
3. Leave at least **2 meaningful, constructive technical comments**.
4. Record the PR link and genuine review findings below.

### Review Checklist for Team No. 17
- [ ] Code uses Python 3.11+ and pinned dependencies without global environment assumptions.
- [ ] `.gitignore` and `.dockerignore` exclude raw client data, confidential PDFs, `.parquet`, and `.duckdb`.
- [ ] No PII (`CONSUMER_NAME`, `CONTACT`) appears in fixtures, logs, or docs.
- [ ] Pipeline/tests run independently without requiring confidential client data.
- [ ] Placeholder targets/modules do not claim unimplemented features succeed.

### Team No. 17 Review Log (Blocked — No Open PR on Team 17 Repo Yet)

*Preliminary read-only branch comparison review (`main...develop`, commit `18ada0ce`) was completed by Shailendra Dande with draft comments prepared; official PR posting remains blocked until Team No. 17 opens a pull request.*

| Team Member | PR Link Reviewed | Date | Comments Left (>= 2) | Genuine Findings Summary | Status |
| --- | --- | --- | --- | --- | --- |
| Shailendra Dande | *Blocked (0 PRs on Team 17 repo)* | 2026-12-08 *(prelim)* | 0 posted (4 drafted) | Preliminary `main...develop` audit complete; awaiting Team 17 PR | Blocked (no PR) |
| G Kula Theja | *Pending Team 17 PR* | — | — | — | Not started |
| Sulav Singh Thakuri | *Pending Team 17 PR* | — | — | — | Not started |
