# CivicPulse Documentation Hub

**Organization:** CivicPulse Engineering (`CivicPulse-Dev`) — *Data. Insight. Impact.*
**Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics`
**Program / Release:** LogicVeda Data Science & Analytics Internship | Release `v1.0.0` (Phase 1)
**Active Team:** Shailendra Dande (`@imtherealsd`), G Kula Theja (`@Gkulatheja`), Sulav Singh Thakuri (`@sulavthakuri43`)

---

## 1. Public Documentation Structure (`docs/`)

### Design (`docs/design/`)
- [System Architecture](design/ARCHITECTURE.md) — Logical pipeline layers, privacy boundaries, `AD-01` organization migration
- [Preliminary Warehouse Design](design/WAREHOUSE_DESIGN.md) — Proposed DuckDB tables, grains, keys, and idempotency (`DRAFT` — Pending design alignment & approval)
- [Data Quality Rules & Reason Codes](design/DATA_QUALITY_RULES.md) — Proposed validation catalog & row disposition rules (`DRAFT` — Pending alignment & approval)
- [Metric Definitions](design/METRIC_DEFINITIONS.md) — Proposed centralized SQL/Python metric contracts (`DRAFT` — Pending client rule confirmation)
- *(Teammate PR `#5` on branch `sulavthakuri43-patch-1` also introduces `docs/design.md` by Sulav Singh Thakuri — open for team reconciliation before merge.)*

### Requirements & Acceptance (`docs/requirements/`)
- [Project Overview](requirements/PROJECT_OVERVIEW.md) — Engagement scope, primary business question, authoritative resource status
- [Requirements Traceability](requirements/REQUIREMENTS.md) — `R1`–`R30` requirement traceability, BRD rules, and identified ambiguities
- [Acceptance Criteria](requirements/ACCEPTANCE_CRITERIA.md) — `AC-01`..`AC-08` traceability matrix, Week 1 checks, and final submission checklist

### Team & Progress (`docs/team/`, `docs/progress/`)
- [Team Workflow & Responsibilities](team/TEAM_WORKFLOW.md) — Confirmed 3-member role split (`PR #3`), branch/PR rules, viva guide, Team No. 17 review log
- [Release Roadmap](progress/RELEASE_ROADMAP.md) — Weeks 1–4 milestones (`5 Dec 2026 – 5 Jan 2027`)
- [Week 1 Verification Report](progress/WEEK_01_VERIFICATION.md) — Local `.venv`, Docker runtime, GitHub CI, and security checks
- [Week 4 Privacy & Reproducibility Verification](progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md) — `AC-04` (`9/9` passed), `AC-05` isolated rebuild evidence on `main` (`40196db`), and pending PR `#17` gate

### Governance & Client Handover (`docs/governance/`, `docs/client/`)
- [Document Control Standard](governance/DOCUMENT_CONTROL.md) — Status lifecycle, CivicPulse Engineering branding, confidentiality rules
- [Controlled Document Register](governance/DOCUMENT_REGISTER.md) — Index of public specs, withdrawn client drafts, and offline `v0.1` PDFs
- [Documentation Changelog](governance/CHANGELOG.md) — Chronological record of milestones, PRs `#1`–`#5`, and doc updates
- [Client Documentation Folder Notice](client/README.md) — Ownership handover notice reserving client clarifications & decisions for teammates

---

## 2. Confidential Document Vault (Offline Only)

All `7` formal Week 1 corporate PDF deliverables (`CP-P1-SDD-001` through `CP-P1-WPR-001`, Revision `v0.1`, dated `11 December 2026`), original client source files, and approval/handover records remain strictly outside public Git in `D:\Logic Veda Projects\CivicPulse_Confidential\`.
