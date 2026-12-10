# Acceptance Criteria & Final Delivery Checklist

## 1. Release 1.0 Acceptance Traceability Matrix

Statuses used: `PASS`, `FAIL`, `NOT TESTED`, `BLOCKED`, `NOT IMPLEMENTED`.

| ID | Criterion | Source | Responsible Component | Owner | Verification Method | Evidence | Week 1 Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `AC-01` | Rows read equal rows loaded plus rows set aside for every file (36,518 total) | Dashboard, BRD R6 & Sec 12.1 | `pipeline/ingest.py`, `pipeline/validate.py` | G Kula Theja (`@Gkulatheja`) | Run-log SQL reconciliation + pytest assertion | *Pending Week 2 implementation* | `NOT IMPLEMENTED` |
| `AC-02` | Loading any month twice changes nothing (idempotent) | Dashboard, BRD R2 & Sec 12.2 | `pipeline/ingest.py`, `ops_pipeline_runs` | G Kula Theja (`@Gkulatheja`) | Load month twice, diff table counts & hashes | *Pending Week 2 implementation* | `NOT IMPLEMENTED` |
| `AC-03` | Three dashboard figures chosen at review reproduced via live SQL queries | Dashboard, BRD R28 & Sec 12.3 | `sql/views/`, `metrics/`, `dashboard/` | Shailendra Dande (Warehouse & Measures) + Sulav Singh Thakuri (Dashboard) | Execute central SQL views directly against DuckDB | *Pending Week 3 implementation* | `NOT IMPLEMENTED` |
| `AC-04` | No personal data (`CONSUMER_NAME`, `CONTACT`) appears outside raw files | Dashboard, BRD Sec 12.7 & A.3 | `.gitignore`, `.dockerignore`, `pipeline/validate.py`, `dashboard/`, `reports/` | All 3 active members (G Kula Theja, Shailendra Dande, Sulav Singh Thakuri) | Automated PII column/regex scan across repo, Docker image, Parquets, DuckDB, and logs | Week 1 `.gitignore`, `.dockerignore`, Docker `/app` inspection, and synthetic fixture check passed | `NOT IMPLEMENTED` *(Week 1 repo & image guards verified; full pipeline scan pending Week 2)* |
| `AC-05` | Complete pipeline rebuilds from raw files on a clean machine with one command | Dashboard, BRD A.2 & Sec 12.8 | `pipeline/__main__.py`, `Dockerfile`, `Makefile` | Shailendra Dande (Infra) + G Kula Theja (Loader) | Run `python -m pipeline` in clean environment/container | Week 1 stub verified locally and in Docker (`civicpulse:dev`); full rebuild pending Weeks 2–3 | `NOT IMPLEMENTED` |
| `AC-06` | Client BRD acceptance criteria pass (storm-day hand count, hand-calculated statement, April 2026 invariant after October load) | Dashboard, BRD R23 & Sec 12.4–12.6 | `sql/views/`, `fct_feeder_events`, `metrics/` | Shailendra Dande (Warehouse & Measures) | Manual reconciliation tests against BRD rules & `VUVL_report_formats.pdf` | *Blocked partly on client Q1–Q11; pending Weeks 2–3* | `BLOCKED` / `NOT IMPLEMENTED` |
| `AC-07` | Client's live Monday-review walkthrough (5 unshared questions) passes | Dashboard, BRD Sec 12.10 | `dashboard/`, `metrics/` | Sulav Singh Thakuri (Dashboard) + Shailendra Dande (Measures) | Live interactive session with Prakash Deshmukh | *Pending Week 3–4* | `NOT IMPLEMENTED` |
| `AC-08` | Every member presents and performs a live on-the-spot modification to their own code | Dashboard, BRD Sec 12, Evaluation Rules | All modules | All 3 active members | Individual viva & live coding check during review | Week 1 prep guide documented in `TEAM_WORKFLOW.md` | `NOT TESTED` |

## 2. Week 1 Assigned Task Acceptance Criteria

| Criterion | Verification | Status |
| --- | --- | --- |
| Public GitHub repository opens in browser with `README.md` and `requirements.txt` | Migrated to `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (currently **private**). PR `#3` added `README.md` to `main` (`5291c1b`); refreshed Week 1 PR `#2` (`task/week1-project-setup` → `main`) is open with green CI and awaiting independent teammate review/merge so full project files & `requirements.txt` appear on `main`. | `BLOCKED` (private repo + PR `#2` awaiting teammate review/merge into `main`) |
| `python --version` in project environment reports Python 3.11+ | `.venv\Scripts\python.exe --version` -> `Python 3.11.15`; Docker `civicpulse:dev` -> `Python 3.11.18` | `PASS` |
| One-command pipeline stub prints status and exits without error | `python -m pipeline` -> `exit 0` locally and inside `civicpulse:dev`; `pytest` `7 passed` | `PASS` |
| Lightweight `Dockerfile` using Python 3.11+ included | `Dockerfile` (`python:3.11-slim`, non-root `civicpulse` user) built (`exit 0`) and executed (`exit 0`) | `PASS` |

## 3. Final Submission Five-Link Checklist (Weeks 4 / 31 Dec 2026 – 5 Jan 2027)

*Do not generate or claim these final deliverables during Week 1.*

1. **Source Code:** Team GitHub repository (`https://github.com/CivicPulse-Dev/civicpulse-service-analytics` — confirm **public** visibility and LogicVeda organization-tracking recognition) with README, pinned requirements, clean commit history across >= 8 qualifying days per member, zero secrets, zero raw client data.
2. **Live Deployment:** Publicly accessible Streamlit dashboard URL (no mandatory sign-in) matching submitted source code, complying with client data-disclosure decision (`Q13`).
3. **Demo Video:** ~3–5 minute screen recording with voiceover demonstrating features, all acceptance criteria, and proof timestamps (target 4–5 min to satisfy both 3–5 min guide and <= 8 min BRD rule).
4. **Individual Feedback Video:** ~1–2 minute on-camera honest reflection submitted per participant.
5. **Project Report:** PDF or accessible Google Doc with member name, team, and project title on page 1, covering overview, stack, architecture, screenshots, functionality, individual contribution, and conclusion.
