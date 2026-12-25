# Release Roadmap (CivicPulse Phase 1 — v1.0.0)

## Schedule Baseline & Discrepancy Note

- **Active Cohort Platform Schedule:** **5 December 2026 – 5 January 2027** (Submission opens **31 December 2026**, final deadline **5 January 2027**).
- **BRD v1.0 Documented Dates (`VidarbhaUrja-BRD-v1.0.pdf` p. 2, p. 10):** Lists 25 Nov – 25 Dec 2026 with Week 1 dates 27 Nov / 1 Dec. This roadmap follows the active platform schedule (5 Dec – 5 Jan) while noting the BRD mismatch for mentor alignment.

## Milestones Overview

### Week 1: 5–11 December 2026 — Understand Brief and Set Up *(Current)*
- **Target completion:** 11 December 2026 (Day 7)
- **Deliverables:**
  - Canonical organization repository migrated (`CivicPulse-Dev/civicpulse-service-analytics`), Python 3.11+ `.venv`, pinned `requirements.txt`, `Dockerfile`, `.dockerignore`, `Makefile`, CI workflow, and passing Week 1 tests (`python -m pipeline`, `pytest`, Docker build/run).
  - Refreshed Week 1 PR `#2` (`task/week1-project-setup` → `main`) in **Public** `CivicPulse-Dev/civicpulse-service-analytics` reviewed/approved by `@Gkulatheja`, merged (`2b7fa11`), CI green (`48596177268`), and `main` branch protection enabled (`1` approval + `verify`). Governance cleanup & ownership handover open on `PR #4` (`docs/week1-post-merge-verification`); teammate design proposal open on `PR #5` (`docs/design.md`).
  - Client clarifications & reporting decisions formally handed over to designated team owners ([../client/README.md](../client/README.md)).
  - Team role split confirmed across all 5 responsibilities via `PR #3` (`5291c1b`, `74f5745`, 10–11 Dec 2026) and echoed in `PR #5`: Shailendra Dande (Infra + Warehouse + Measures), G Kula Theja (Loader + Checks), Sulav Singh Thakuri (Dashboard + Report).
  - Controlled Week 1 PDF package (`v0.1`) archived offline in `CivicPulse_Confidential/`; preliminary design docs (`../design/WAREHOUSE_DESIGN.md`, `../design/DATA_QUALITY_RULES.md`, and teammate `PR #5` `docs/design.md`) require team alignment and mentor/client approval prior to Week 2 execution.
  - Complete Cross-Team Code Review of **Team No. 17** once an official PR is opened.

### Week 2: 12–18 December 2026 — Load and Check the Data
- **Day 9 Milestone:** One month loaded end to end (`ingest` -> `validate` -> DuckDB warehouse + run log).
- **Day 13 Milestone:** All 12 months (`36,518` rows) loaded in any order with idempotency (`AC-02`), strict PII stripping (`AC-04`), and full `rows_read = rows_loaded + rows_set_aside` reconciliation (`AC-01`).
- Complete Cross-Team Code Review of **Team No. 17** and monthly data quality note (`R7`).

### Week 3: 19–25 December 2026 — Build Measures and Dashboard
- **Day 17 Milestone:** Centralized measures (`metrics/`, `sql/views/`) agreed with client and Streamlit dashboard live on a public URL (`<= 2s` filter response target).
- Implement feeder-fault clustering (`R15`–`R17`), planned shutdown exclusions (`R20`, once shutdown list arrives), Weekly Docket Position, and Monthly SoP Statement (`R22`–`R24`).
- **Expected Client Change Request (Week 3):** Respond within **2 working days** documenting proposed code/SQL changes, effort estimate, and delivery risks (do not invent the change request in advance).

### Week 4: 26 December 2026 – 5 January 2027 — Report, Change Request, and Release v1.0.0
- Implement approved Week 3 change request.
- Produce management findings report (max 6 charts, 3 evidence-based recommendations, explicit methodology/limitations answering Section 4's question).
- Run end-to-end clean-machine rebuild (`AC-05`), SQL audit checks (`AC-03`), live client walkthrough prep (`AC-07`), demo video, individual feedback video, and project report.
- **Submission Opens:** 31 December 2026 | **Final Deadline:** 5 January 2027.
