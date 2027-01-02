# CivicPulse Documentation Hub

**Organization:** CivicPulse Engineering (`CivicPulse-Dev`) — *Data. Insight. Impact.*
**Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics`
**Program / Release:** LogicVeda Data Science & Analytics Internship (Team 16) | Release `v1.0.0` (Phase 1)
**Active Team:** Shailendra Dande (`@imtherealsd`), G Kula Theja (`@Gkulatheja`), Sulav Singh Thakuri (`@sulavthakuri43`)

---

## 1. Public Documentation Structure (`docs/`)

### Design & Data Contracts (`docs/design/`, `docs/`)
- [Release 1.0 Design Document](design.md) — Merged via PR `#5` (`b704f77`), authored by `@sulavthakuri43`
- [System Architecture](design/ARCHITECTURE.md) — Logical pipeline layers, privacy boundaries, `AD-01` organization migration
- [Warehouse Design](design/WAREHOUSE_DESIGN.md) — DuckDB tables, grains, keys, idempotency, and R19 scenario provenance (`DRAFT` — client rule confirmation open)
- [Data Quality Rules & Reason Codes](design/DATA_QUALITY_RULES.md) — Validation catalog & row disposition rules (`DRAFT` — historical design reference)
- [Metric Definitions](design/METRIC_DEFINITIONS.md) — Centralized SQL/Python metric contracts (`DRAFT` — client rule confirmation open)
- [Dashboard Data Contract](DASHBOARD_DATA_CONTRACT.md) — Read-only warehouse tables, centralized API functions, and SLA denominator semantics for dashboard consumers

### Requirements & Acceptance (`docs/requirements/`)
- [Project Overview](requirements/PROJECT_OVERVIEW.md) — Engagement scope, primary business question, authoritative resource status
- [Requirements Traceability](requirements/REQUIREMENTS.md) — `R1`–`R30` requirement traceability, BRD rules, and identified ambiguities
- [Acceptance Criteria](requirements/ACCEPTANCE_CRITERIA.md) — `AC-01`..`AC-08` traceability matrix, historical Week 1 checks, and final five-link submission checklist

### Team & Progress (`docs/team/`, `docs/progress/`)
- [Team Workflow & Responsibilities](team/TEAM_WORKFLOW.md) — Confirmed 3-member role split (`PR #3`), branch/PR rules, viva guide, and external peer-review log (Team No. 17)
- [Release Roadmap](progress/RELEASE_ROADMAP.md) — Weeks 1–4 milestones (`5 Dec 2026 – 5 Jan 2027`)
- [Week 4 Privacy & Reproducibility Verification](progress/WEEK_04_PRIVACY_REPRODUCIBILITY.md) — Historical `AC-04` (`9/9` passed on `40196db`), `AC-05` isolated rebuild evidence, and updated PR `#17`/`#18` merge status (`191c129`)
- [Week 1 Verification Report (Historical)](progress/WEEK_01_VERIFICATION.md) — Historical Week 1 `.venv`, Docker runtime, GitHub CI, and security baseline

### Governance & Client Handover (`docs/governance/`, `docs/client/`)
- [Document Control Standard](governance/DOCUMENT_CONTROL.md) — Status lifecycle, CivicPulse Engineering branding, confidentiality rules
- [Controlled Document Register](governance/DOCUMENT_REGISTER.md) — Index of public specs, withdrawn client drafts, and offline `v0.1` PDFs
- [Documentation Changelog](governance/CHANGELOG.md) — Chronological record of milestones, PRs, and documentation updates
- [Client Documentation Folder Notice](client/README.md) — Ownership handover notice reserving client clarifications & decisions for teammates

---

## 2. Module Documentation

- [Root Project README](../README.md) — Final Phase 1 showcase, architecture diagram, dashboard screenshots, quick start, and `CI #84` status
- [Dashboard README](../dashboard/README.md) — Implemented fail-closed Streamlit dashboard, automatic cold-start DB setup, and deployment status
- [Metrics README](../metrics/README.md) — Centralized `M-01`–`M-09` API, denominators, and assumptions
- [SQL README](../sql/README.md) — One-table-per-file DuckDB schema, transformations, and views
- [Reports README](../reports/README.md) — Findings-report scope and confidentiality rules

---

## 3. Confidential Document Vault (Offline Only)

All `7` formal Week 1 corporate PDF deliverables (`CP-P1-SDD-001` through `CP-P1-WPR-001`, Revision `v0.1`), original client source files, and approval/handover records remain strictly outside public Git in authorized offline confidential storage.
