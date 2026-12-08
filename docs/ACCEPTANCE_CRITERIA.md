# Acceptance Criteria & Final Delivery Checklist

## 1. Release 1.0 Acceptance Traceability Matrix

Statuses used: `PASS`, `FAIL`, `NOT TESTED`, `BLOCKED`, `NOT IMPLEMENTED`.

| ID | Criterion | Source | Responsible Component | Owner (Unassigned) | Verification Method | Evidence | Week 1 Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `AC-01` | Rows read equal rows loaded plus rows set aside for every file (36,518 total) | Dashboard, BRD R6 & Sec 12.1 | `pipeline/ingest.py`, `pipeline/validate.py` | TBD (Members 1–2) | Run-log SQL reconciliation + pytest assertion | *Pending Week 2 implementation* | `NOT IMPLEMENTED` |
| `AC-02` | Loading any month twice changes nothing (idempotent) | Dashboard, BRD R2 & Sec 12.2 | `pipeline/ingest.py`, `ops_pipeline_runs` | TBD (Member 1) | Load month twice, diff table counts & hashes | *Pending Week 2 implementation* | `NOT IMPLEMENTED` |
| `AC-03` | Three dashboard figures chosen at review reproduced via live SQL queries | Dashboard, BRD R28 & Sec 12.3 | `sql/views/`, `metrics/`, `dashboard/` | TBD (Members 3–4) | Execute central SQL views directly against DuckDB | *Pending Week 3 implementation* | `NOT IMPLEMENTED` |
| `AC-04` | No personal data (`CONSUMER_NAME`, `CONTACT`) appears outside raw files | Dashboard, BRD Sec 12.7 & A.3 | `.gitignore`, `pipeline/validate.py`, `dashboard/`, `reports/` | All members (lead: Member 2) | Automated PII column/regex scan across repo, clean/quarantine Parquet, DuckDB, and logs | Week 1 `.gitignore`, `.dockerignore`, and synthetic fixture check passed | `NOT IMPLEMENTED` *(Week 1 repo guards active; full pipeline scan pending Week 2)* |
| `AC-05` | Complete pipeline rebuilds from raw files on a clean machine with one command | Dashboard, BRD A.2 & Sec 12.8 | `pipeline/__main__.py`, `Dockerfile`, `Makefile` | TBD (Member 1) | Run `python -m pipeline` in clean environment/container | Week 1 stub runs cleanly; full rebuild pending Weeks 2–3 | `NOT IMPLEMENTED` |
| `AC-06` | Client BRD acceptance criteria pass (storm-day hand count, hand-calculated statement, April 2026 invariant after October load) | Dashboard, BRD R23 & Sec 12.4–12.6 | `sql/views/`, `fct_feeder_events`, `metrics/` | TBD (Member 3) | Manual reconciliation tests against BRD rules & `VUVL_report_formats.pdf` | *Blocked partly on client Q1–Q11; pending Weeks 2–3* | `BLOCKED` / `NOT IMPLEMENTED` |
| `AC-07` | Client's live Monday-review walkthrough (5 unshared questions) passes | Dashboard, BRD Sec 12.10 | `dashboard/`, `metrics/` | TBD (Member 4) | Live interactive session with Prakash Deshmukh | *Pending Week 3–4* | `NOT IMPLEMENTED` |
| `AC-08` | Every member presents and performs a live on-the-spot modification to their own code | Dashboard, BRD Sec 12, Evaluation Rules | All modules | All 4 members | Individual viva & live coding check during review | Week 1 prep guide documented in `TEAM_WORKFLOW.md` | `NOT TESTED` |

## 2. Week 1 Assigned Task Acceptance Criteria

| Criterion | Verification | Status |
| --- | --- | --- |
| Public GitHub repository opens in browser with `README.md` and `requirements.txt` | Local repo ready on `task/week1-project-setup`; remote GitHub creation & push pending manual action | `BLOCKED` (pending manual GitHub creation & push) |
| `python --version` in project environment reports Python 3.11+ | `.venv\Scripts\python.exe --version` -> verified locally (`3.11.15`) | `PASS` (after final verification run) |
| One-command pipeline stub prints status and exits without error | `python -m pipeline` -> verified locally and via `pytest` | `PASS` (after final verification run) |
| Lightweight `Dockerfile` using Python 3.11+ present | `Dockerfile` and `.dockerignore` created; local daemon execution depends on Docker Desktop status | See `WEEK_01_VERIFICATION.md` |

## 3. Final Submission Five-Link Checklist (Weeks 4 / 31 Dec 2026 – 5 Jan 2027)

*Do not generate or claim these final deliverables during Week 1.*

1. **Source Code:** Public team GitHub repository (`civicpulse-service-analytics`) with README, pinned requirements, clean commit history across >= 8 qualifying days per member, zero secrets, zero raw client data.
2. **Live Deployment:** Publicly accessible Streamlit dashboard URL (no mandatory sign-in) matching submitted source code, complying with client data-disclosure decision (`Q13`).
3. **Demo Video:** ~3–5 minute screen recording with voiceover demonstrating features, all acceptance criteria, and proof timestamps (target 4–5 min to satisfy both 3–5 min guide and <= 8 min BRD rule).
4. **Individual Feedback Video:** ~1–2 minute on-camera honest reflection submitted per participant.
5. **Project Report:** PDF or accessible Google Doc with member name, team, and project title on page 1, covering overview, stack, architecture, screenshots, functionality, individual contribution, and conclusion.
