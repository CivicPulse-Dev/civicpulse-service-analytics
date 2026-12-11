# CivicPulse Documentation Hub

- **Organization:** CivicPulse Engineering (`CivicPulse-Dev`) — *Data. Insight. Impact.*
- **Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics`
- **Program / Release:** LogicVeda Data Science & Analytics Internship | Release `v1.0.0` (Phase 1)
- **Active Team:** Shailendra Dande (`@imtherealsd`), G Kula Theja (`@Gkulatheja`), Sulav Singh Thakuri (`@sulavthakuri43`)

---

## 1. Public Engineering Documentation (`docs/`)

| Document | Focus | Status |
| --- | --- | --- |
| [Project Overview](PROJECT_OVERVIEW.md) | Scope, primary question, contacts, and deliverables | `DRAFT` / `UNDER REVIEW` |
| [Requirements Traceability](REQUIREMENTS.md) | BRD & LogicVeda requirement mapping and ambiguities | `DRAFT` / `UNDER REVIEW` |
| [System Architecture](ARCHITECTURE.md) | Logical pipeline layers, privacy boundaries, AD-01 migration | `DRAFT` / `UNDER REVIEW` |
| [Preliminary Warehouse Design](WAREHOUSE_DESIGN.md) | Proposed 9 DuckDB tables, keys, grains, idempotency | `DRAFT` — Pending Day 7 approval |
| [Data Quality Rules](DATA_QUALITY_RULES.md) | Proposed 18 Pandera reason codes & deterministic disposition | `DRAFT` — Pending Day 7 approval |
| [Metric Definitions](METRIC_DEFINITIONS.md) | Proposed centralized SQL/Python metric contracts | `DRAFT` — Pending client `Q1`–`Q13` |
| [Client Questions](CLIENT_QUESTIONS.md) | Clarifications `Q1`–`Q13` awaiting submission & reply | `DRAFT` — Submission overdue |
| [Client Decisions](CLIENT_DECISIONS.md) | Baseline rules, governance log (`GD-01`..`GD-04`), pending replies | `DRAFT` / `UNDER REVIEW` |
| [Team Workflow](TEAM_WORKFLOW.md) | Confirmed 3-member split (`PR #3`), branch/PR rules, viva guide | `UNDER REVIEW` (`PR #4`) |
| [Acceptance Criteria](ACCEPTANCE_CRITERIA.md) | Release `AC-01`..`AC-08` matrix and submission checklist | `UNDER REVIEW` (`PR #4`) |
| [Release Roadmap](RELEASE_ROADMAP.md) | Weeks 1–4 milestones (`5 Dec 2026 – 5 Jan 2027`) | `UNDER REVIEW` (`PR #4`) |
| [Week 1 Verification Report](WEEK_01_VERIFICATION.md) | Local, Docker, GitHub CI, and closure evidence | `UNDER REVIEW` (`PR #4`) |

---

## 2. Document Governance & Control (`docs/governance/`)

- [Document Control Standard](governance/DOCUMENT_CONTROL.md) — Status lifecycle, CivicPulse brand palette, confidentiality rules
- [Controlled Document Register](governance/DOCUMENT_REGISTER.md) — Authoritative index of both public Markdown specs and offline `v0.1` controlled PDFs (`CP-P1-*-001`)
- [Documentation Changelog](governance/CHANGELOG.md) — Chronological revisions, `v0.1` PDF discrepancies, and Week 1 PR history

---

## 3. Confidential Document Vault (Offline Only)

All 7 formal Week 1 corporate PDF deliverables (`CP-P1-SDD-001` through `CP-P1-WPR-001`, Revision `v0.1`, dated `11 December 2026`), original client source files, and approval records are restricted (`Not for public GitHub`) and stored locally outside Git tracking in the protected `CivicPulse_Confidential/` vault alongside the source workspace.
