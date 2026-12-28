# Controlled Document Register (`CivicPulse Phase 1 — v1.0.0`)

- **Updated:** `12 December 2026`
- **Applies To:** Offline controlled Week 1 PDF suite (`CivicPulse_Week1_Professional_Documentation.zip`) and organized public repository documentation (`docs/`).
- **Important:** Zero `v0.1` PDFs or Week 1 designs are marked `APPROVED`.

---

## 1. Formal Controlled PDF Suite (Offline Restricted Storage)

Location outside public Git: `CivicPulse_Confidential/documentation/week-01/` (`SHA-256` prefix `117a116c...`, `281,523 B`, `7` PDFs, `21` pages total).

| Document ID | Title | Rev | Owner | Review Authority | Approval Authority | Classification | Status | Updated | Milestone | Handover / Discrepancy Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `CP-P1-SDD-001` | System Design Document (`6` pp.) | `v0.1` | Shailendra Dande | Team (`GT` / `ST`) | Chandan Mishra / Prakash Deshmukh | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Reconciled into `docs/design/*.md`; needs team alignment with Sulav's `PR #5` (`docs/design.md`) & Day 7 approval |
| `CP-P1-RRM-001` | Roles and Responsibility Matrix (`2` pp.) | `v0.1` | CivicPulse Team | Shailendra, Kula Theja, Sulav | All 3 active contributors | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | `v0.1` states `GT`/`ST` unconfirmed; `PR #3` (`5291c1b`, `74f5745`) & `PR #5` §8 list agreed 3-member roles; individual sign-offs open |
| `CP-P1-CCR-001` | Client Clarification Register (`3` pp.) | `v0.1` | *Withdrawn (`SD` -> `GT`/`ST`)* | G Kula Theja / Sulav Singh Thakuri | Client / Teammate Owners | **Confidential** (Offline Vault) | `SUPERSEDED` *(Withdrawn — Handover)* | `2026-12-12` | Week 1 | Author-prepared draft withdrawn/reserved for teammate handover; public `CLIENT_QUESTIONS.md` removed; original PDF preserved unmodified |
| `CP-P1-IVR-001` | Infrastructure Verification Report (`3` pp.) | `v0.1` | Shailendra Dande | Team (`GT` / `ST`) | Independent Reviewer / Mentor | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Baseline evidence for `main` `2b7fa11`, `PR #2`, `PR #4` (`346062f`); extended locally in `docs/progress/WEEK_01_VERIFICATION.md` |
| `CP-P1-MOM-001` | Minutes of Meeting (`2` pp.) | `v0.1` | CivicPulse Team | Meeting Attendees | Chair / Attendees | **Confidential** (Offline Vault) | `DRAFT` *(Template)* | `2026-12-11` | Week 1 | Retained strictly as template (*Not recorded*) until dated meeting records exist |
| `CP-P1-DLG-001` | Decision Log (`3` pp.) | `v0.1` | *Withdrawn (`SD` -> `GT`/`ST`)* | G Kula Theja / Sulav Singh Thakuri | Client / Teammate Owners | **Confidential** (Offline Vault) | `SUPERSEDED` *(Withdrawn — Handover)* | `2026-12-12` | Week 1 | Client-decision portion withdrawn for teammate handover; public `CLIENT_DECISIONS.md` removed; pure engineering governance preserved in repo docs |
| `CP-P1-WPR-001` | Weekly Progress Report (`2` pp.) | `v0.1` | CivicPulse Team | Team / Mentor | Chandan Mishra | **Confidential** (Offline Vault) | `DRAFT` | `2026-12-11` | Week 1 | Engineering readiness `PASS`; Week 1 closure pending PR `#4`/`#5` & design approval |

---

## 2. Public Repository Documentation (`docs/` & Root)

| Path | Related Ref | Owner | Classification | Status | Notes |
| --- | --- | --- | --- | --- | --- |
| `README.md` | *Root Entrypoint* | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Streamlined onboarding, CI badge, confirmed roles, simplified structure, confidentiality rules |
| `CONTRIBUTING.md` | *Workflow Policy* | Shailendra Dande | **Public** | `RELEASED` (`2b7fa11` / updated `PR #4`) | Protected `main` PR rules & privacy checklist |
| `docs/README.md` | *Docs Hub* | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Documentation index across `design/`, `requirements/`, `team/`, `progress/`, `governance/`, `client/` |
| `docs/design.md` *(PR `#5`)* | `CP-P1-SDD-001` | **Sulav Singh Thakuri** | **Public** | `UNDER REVIEW` (`PR #5`) | Open teammate PR on `sulavthakuri43-patch-1`; preserved unmodified pending team alignment |
| `docs/design/ARCHITECTURE.md` | `CP-P1-SDD-001` | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Architecture, PII boundaries, `AD-01` repository migration & governance |
| `docs/design/WAREHOUSE_DESIGN.md` | `CP-P1-SDD-001` | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Proposed DuckDB tables & idempotency (requires alignment with `PR #5` `docs/design.md`) |
| `docs/design/DATA_QUALITY_RULES.md` | `CP-P1-SDD-001` | G Kula Theja / Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Proposed `DQ_*` catalog & row disposition (requires alignment with `PR #5` `CORR_*`/`FLAG_*`/`REJ_*`) |
| `docs/design/METRIC_DEFINITIONS.md` | `CP-P1-SDD-001` | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Proposed centralized SQL/Python measures & unresolved rule dependencies |
| `docs/requirements/PROJECT_OVERVIEW.md` | *Requirements* | CivicPulse Team | **Public** | `UNDER REVIEW` (`PR #4`) | Client context, scope, authoritative resource inventory |
| `docs/requirements/REQUIREMENTS.md` | *Requirements* | CivicPulse Team | **Public** | `UNDER REVIEW` (`PR #4`) | `R1`–`R30`, BRD rules, and identified ambiguities |
| `docs/requirements/ACCEPTANCE_CRITERIA.md` | *Acceptance* | CivicPulse Team | **Public** | `UNDER REVIEW` (`PR #4`) | `AC-01`..`AC-08` matrix, Week 1 criteria, and 5-link delivery checklist |
| `docs/team/TEAM_WORKFLOW.md` | `CP-P1-RRM-001` | CivicPulse Team | **Public** | `UNDER REVIEW` (`PR #4`) | Confirmed 3-member roles, protected-`main` rules, viva guide, Team No. 17 review log |
| `docs/progress/RELEASE_ROADMAP.md` | `CP-P1-WPR-001` | CivicPulse Team | **Public** | `UNDER REVIEW` (`PR #4`) | Weeks 1–4 milestones (`5 Dec 2026 – 5 Jan 2027`) |
| `docs/progress/WEEK_01_VERIFICATION.md` | `CP-P1-IVR-001` | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Week 1 verification evidence, ownership handover, and closure assessment |
| `docs/governance/DOCUMENT_CONTROL.md` | *Governance* | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Status lifecycle, branding palette, confidentiality policy |
| `docs/governance/DOCUMENT_REGISTER.md` | *Governance* | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Controlled register of offline `v0.1` PDFs & public Markdown docs |
| `docs/governance/CHANGELOG.md` | *Governance* | Shailendra Dande | **Public** | `UNDER REVIEW` (`PR #4`) | Chronological history across PRs `#1`–`#5` and cleanup milestones |
| `docs/client/README.md` | *Client Handover* | **G Kula Theja / Sulav Singh Thakuri** | **Public** | `UNDER REVIEW` (`PR #4`) | Ownership notice reserving client clarifications & decisions strictly for teammates |
