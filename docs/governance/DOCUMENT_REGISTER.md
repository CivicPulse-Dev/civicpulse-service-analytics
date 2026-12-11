# Controlled Document Register (`CivicPulse Phase 1 — v1.0.0`)

- **Updated:** `11 December 2026`
- **Applies To:** Offline controlled Week 1 PDF suite (`CivicPulse_Week1_Professional_Documentation.zip`) and public repository documentation (`docs/`).
- **Important:** Zero controlled `v0.1` PDFs are marked `APPROVED`; issuing a draft does not imply team, mentor, or client sign-off.

---

## 1. Formal Controlled PDF Suite (Offline Restricted Storage)

Location outside public Git: `CivicPulse_Confidential/documentation/week-01/` — Original archive hash verified (`SHA-256` prefix `117a116c...`, `281,523 B`, `7` PDFs, `21` pages total).

| Document ID | Title | Rev | Owner | Review Authority | Approval Authority | Classification | Lifecycle Status | Last Updated | Milestone | Discrepancy / Sync Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `CP-P1-SDD-001` | System Design Document (`6` pp.) | `v0.1` | Shailendra Dande | Team (`GT` / `ST`) | Chandan Mishra / Prakash Deshmukh | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Reconciled into public `WAREHOUSE_DESIGN.md`, `DATA_QUALITY_RULES.md`, `ARCHITECTURE.md`; Day 7 approval pending |
| `CP-P1-RRM-001` | Roles and Responsibility Matrix (`2` pp.) | `v0.1` | CivicPulse Team | Shailendra, Kula Theja, Sulav | All 3 active contributors | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | *Discrepancy:* states `GT`/`ST` unconfirmed; live PR `#3` (`5291c1b`) by `@Gkulatheja` + review by `@imtherealsd` confirmed team-call split (`10 Dec`), though `@sulavthakuri43` individual sign-off still pending |
| `CP-P1-CCR-001` | Client Clarification Register (`3` pp.) | `v0.1` | CivicPulse Team | Shailendra Dande | Prakash Deshmukh / Chandan Mishra | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Questions `Q1`–`Q13` aligned; Day 3 deadline passed; actual submission/client reply evidence pending |
| `CP-P1-IVR-001` | Infrastructure Verification Report (`3` pp.) | `v0.1` | Shailendra Dande | Team (`GT` / `ST`) | Independent Reviewer / Mentor | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Accurately cites `main` `2b7fa11`, `PR #2` (`41b4347`), `PR #4` (`346062f`), CI runs; extends cleanly with `PR #4` latest commit |
| `CP-P1-MOM-001` | Minutes of Meeting (`2` pp.) | `v0.1` | CivicPulse Team | Meeting Attendees | Chair / Attendees | **Confidential** (Offline Vault) | `DRAFT` *(Template)* | `2026-12-11` | Week 1 | Explicitly retains template status (*Not recorded*) until real meeting date/notes exist |
| `CP-P1-DLG-001` | Decision Log (`3` pp.) | `v0.1` | CivicPulse Team | CivicPulse Team | Respective Decision Authority | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Includes `CD-01`..`CD-10`, `GD-01`..`GD-04`, `AD-01`..`AD-02`; `GD-02` updated in Markdown to cite PR `#3` |
| `CP-P1-WPR-001` | Weekly Progress Report (`2` pp.) | `v0.1` | CivicPulse Team | Team / Mentor | Chandan Mishra | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Engineering readiness `PASS`; official Week 1 closure pending client/design/PR `#4` approvals |

---

## 2. Public Repository Engineering & Governance Docs (`docs/`)

Location: `https://github.com/CivicPulse-Dev/civicpulse-service-analytics/tree/main/docs` (sync updates staged on `docs/week1-post-merge-verification` via PR `#4`).

| File | Related Formal ID | Classification | Status | Notes |
| --- | --- | --- | --- | --- |
| `README.md` (Root) | *Project Entrypoint* | **Public** *(Sanitized Summary)* | `UNDER REVIEW` (`PR #4`) | Includes CivicPulse Engineering banner, passing CI badge, 3-member split, setup, Docker, data handling |
| `CONTRIBUTING.md` | *Workflow Policy* | **Public** | `RELEASED` (`2b7fa11` / Week 1) | Protected-`main` PR workflow and data-privacy checklist |
| `docs/README.md` | *Docs Hub* | **Public** *(Sanitized Summary)* | `UNDER REVIEW` (`PR #4`) | Index of public docs, governance register, and offline vault |
| `docs/governance/DOCUMENT_CONTROL.md` | *Governance Std* | **Public** | `UNDER REVIEW` (`PR #4`) | Status lifecycle, brand palette, confidentiality rules |
| `docs/governance/DOCUMENT_REGISTER.md` | *Controlled Index* | **Public** *(Sanitized Metadata)* | `UNDER REVIEW` (`PR #4`) | Tracks public Markdown docs and restricted `v0.1` PDFs |
| `docs/governance/CHANGELOG.md` | *History Log* | **Public** *(Sanitized History)* | `UNDER REVIEW` (`PR #4`) | Tracks Git baseline, PR `#1`–`#4`, and `v0.1` PDF discrepancies |
| `docs/WEEK_01_VERIFICATION.md` | `CP-P1-IVR-001` | **Public** *(Review pre-existing client refs)* | `UNDER REVIEW` (`PR #4`) | Runtime, Docker, `main` (`2b7fa11`) CI, and security evidence |
| `docs/TEAM_WORKFLOW.md` | `CP-P1-RRM-001` | **Public** | `UNDER REVIEW` (`PR #4`) | 3-member confirmed roles (`PR #3`), branch protection, viva prep |
| `docs/ACCEPTANCE_CRITERIA.md` | `CP-P1-SDD-001` / `WPR` | **Public** *(Contains client targets/refs — see Sec 9 review)* | `UNDER REVIEW` (`PR #4`) | `AC-01`..`AC-08` traceability matrix & 5-link checklist |
| `docs/RELEASE_ROADMAP.md` | `CP-P1-WPR-001` | **Public** | `UNDER REVIEW` (`PR #4`) | Weeks 1–4 deliverables & cohort/BRD schedule note |
| `docs/CLIENT_DECISIONS.md` | `CP-P1-DLG-001` | **Public** *(Contains client rule summary)* | `UNDER REVIEW` (`PR #4`) | Baseline business rules, `GD-01`..`GD-04`, `AD-01`..`AD-02`, pending `Q1`–`Q13` |
| `docs/CLIENT_QUESTIONS.md` | `CP-P1-CCR-001` | **Public** *(Contains empirical dataset counts — see Sec 9 review)* | `UNDER REVIEW` (`PR #4`) | Questions `Q1`–`Q13` & copy-ready workspace prompt |
| `docs/PROJECT_OVERVIEW.md` | `CP-P1-SDD-001` | **Public** *(Contains client names & volume summary)* | `DRAFT` (`2b7fa11`) | Engagement overview and authoritative resources status |
| `docs/REQUIREMENTS.md` | `CP-P1-SDD-001` | **Public** *(Contains client counts/BRD refs)* | `DRAFT` (`2b7fa11`) | `R1`–`R30` matrix, BRD rules, and identified ambiguities |
| `docs/ARCHITECTURE.md` | `CP-P1-SDD-001` | **Public** *(Updated on `PR #4`)* | `UNDER REVIEW` (`PR #4`) | Data flow, privacy boundaries, latency caveat, `AD-01` |
| `docs/WAREHOUSE_DESIGN.md` | `CP-P1-SDD-001` | **Public** *(Reconciled on `PR #4`)* | `UNDER REVIEW` (`PR #4`) | 9 proposed DuckDB tables, `UNKNOWN` feeder non-grouping, atomic partition replacement |
| `docs/DATA_QUALITY_RULES.md` | `CP-P1-SDD-001` | **Public** *(Reconciled on `PR #4`)* | `UNDER REVIEW` (`PR #4`) | 18 proposed reason codes & single terminal row disposition |
| `docs/METRIC_DEFINITIONS.md` | `CP-P1-SDD-001` | **Public** *(Reconciled on `PR #4`)* | `UNDER REVIEW` (`PR #4`) | Proposed `M-01`..`M-09` & `<= 2s` unmeasured target caveat |
