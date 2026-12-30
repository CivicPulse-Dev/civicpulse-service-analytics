# Documentation & Governance Changelog

Maintains an auditable timeline across repository milestones, Pull Requests, controlled PDF deliveries, and ownership handovers.

---

## [Week 4 R19 Classification Scenarios & Provenance Correction] — 29 December 2026 (`feat/week4-r19-classification-sensitivity`)

### Added & Corrected
- Implemented four configurable `R19` subdivision classification presets in [pipeline/warehouse.py](../../pipeline/warehouse.py) (`--classification-scenario`: `confirmed_only`, `three_rural_assumed_only`, `scenario_a_six_rural`, `scenario_b_three_rural`) to separate strict client-confirmed rules from team/mentor assumptions without hardcoding assumptions inside `metrics/` or `dashboard/`.
- Corrected provenance per teammate clarification (`29 Dec`): `BUTIBORI`, `HINGNA`, and `KAMPTEE` are team assumptions (not a written client reply). Removed unsupported `"Client reply (PR #5 Section 2.4)"` claims from `pipeline/warehouse.py` and docs; strict `confirmed_only` now keeps all `14` unconfirmed subdivisions `OPEN`, while `three_rural_assumed_only`, Scenario A, and Scenario B tag all assumed subdivisions `class_status = 'ASSUMED'` / `area_class_source = 'SUBDIVISION_ASSUMED'` and `ops_rule_config.rule_status = 'PROVISIONAL'`.
- Preserved `CONS_CAT = 'AG'` rural override (`AG_OVERRIDE_RURAL`), `UNALLOCATED` handling, `80%` feeder closure threshold, `R20` planned-shutdown guards, and explicit synthetic-dev assumptions in [pipeline/synthetic_dev_db.py](../../pipeline/synthetic_dev_db.py) (`28 / 7 / 52.0%`).

---

## [Week 1 Closure Cleanup & Ownership Handover] — 12 December 2026 (`PR #4` local updates)

### Client Documentation Handover
- Removed Shailendra-prepared `docs/CLIENT_QUESTIONS.md` and `docs/CLIENT_DECISIONS.md` via `git rm` after verifying Git history showed zero teammate commits to either file.
- Added [docs/client/README.md](../client/README.md) reserving client clarifications, decisions, and communications for designated teammates (**G Kula Theja** `@Gkulatheja` and **Sulav Singh Thakuri** `@sulavthakuri43`) without reproducing draft client questions or decisions.
- Marked offline `v0.1` drafts `CP-P1-CCR-001` and `CP-P1-DLG-001` as `SUPERSEDED` *(Withdrawn — Reserved for Teammate Handover)* in [DOCUMENT_REGISTER.md](DOCUMENT_REGISTER.md) and offline `CivicPulse_Confidential/approvals/CLIENT_DOCUMENTATION_HANDOVER.md`, preserving original PDFs intact.
- Preserved necessary engineering governance decisions (`AD-01` repository migration, `GD-03` Public visibility & `main` branch protection, `GD-02` confirmed team role split via `PR #3`) inside [ARCHITECTURE.md](../design/ARCHITECTURE.md), [TEAM_WORKFLOW.md](../team/TEAM_WORKFLOW.md), and this changelog.

### Repository Reorganization & Teammate Preservation
- Reorganized `docs/` cleanly via `git mv` into `design/`, `requirements/`, `team/`, `progress/`, `governance/`, and `client/`.
- Streamlined root [README.md](../../README.md) and updated all cross-links in `pipeline/`, `dashboard/`, `metrics/`, `sql/`, `.github/`, and `docs/`.
- Inspected and preserved open teammate **PR `#5`** (`sulavthakuri43-patch-1`, `71dee5c`, introducing `docs/design.md`) and `docs/team-role-split` (`74f5745`); documented design/schema/reason-code overlaps between `docs/design/` and `PR #5` for team reconciliation prior to Week 2.

---

## [Week 1 Governance & Controlled PDF Integration] — 11 December 2026 (`PR #4` @ `48775d3`)

### Added
- Created offline protected vault `CivicPulse_Confidential/` outside Git holding all `7` corporate-standard `v0.1` PDFs (`CP-P1-SDD-001`..`CP-P1-WPR-001`), original archives (`SHA-256` verified), pre-migration Git bundle snapshot, and `approvals/` documentation.
- Created public governance suite: [docs/README.md](../README.md), [DOCUMENT_CONTROL.md](DOCUMENT_CONTROL.md), [DOCUMENT_REGISTER.md](DOCUMENT_REGISTER.md), and this [CHANGELOG.md](CHANGELOG.md).

### Reconciled (`CP-P1-SDD-001` v0.1 → Public Design Docs)
- Updated [ARCHITECTURE.md](../design/ARCHITECTURE.md), [WAREHOUSE_DESIGN.md](../design/WAREHOUSE_DESIGN.md), [DATA_QUALITY_RULES.md](../design/DATA_QUALITY_RULES.md), and [METRIC_DEFINITIONS.md](../design/METRIC_DEFINITIONS.md): recorded `Public` repo & `main` protection, dimension-before-fact ordering, `UNKNOWN` feeder non-grouping, atomic corrected-partition replacement, single terminal row disposition (`rows_read == rows_loaded + rows_set_aside`), `DQ_STRUCT_COLUMN_MISMATCH` file-level accounting, and unmeasured `<= 2s` latency target caveat.
- Recorded `v0.1` PDF discrepancy cleanly (`CP-P1-RRM-001`, `CP-P1-DLG-001`, `CP-P1-WPR-001` marked roles pending while `PR #3` `5291c1b` / `74f5745` + `#pullrequestreview-6283733033` + `PR #5` §8 recorded the 3-member roles).

---

## [Public Release & Foundation Merge] — 10 December 2026 (`main` @ `2b7fa11`)

- **Organization Migration & Cleanup (`98d722c`):** Canonical remote migrated from `imtherealsd/civicpulse-service-analytics` (`legacy-origin`) to `CivicPulse-Dev/civicpulse-service-analytics` (`origin`); stale caches cleaned; `.gitignore` strengthened with `*.pdf`.
- **PR Governance (`PR #1` → `PR #2`):** Superseded `PR #1`; set repo description, `9` topics, labels, and milestone; `PR #3` (`5291c1b`) merged team role split (`@Gkulatheja`, approved by `@imtherealsd`); `origin/main` merged cleanly into `task/week1-project-setup` (`41b4347`).
- **Visibility, Protection & Merge:** Repository made **Public** with authorization; classic branch protection enabled on `main` (`1` required approval, `verify` check required, force pushes/deletions blocked); `@Gkulatheja` approved & merged `PR #2` into `main` (`2b7fa11`); post-merge `main` CI (`48596177268`), local `.venv`, and Docker checks passed.
- **Post-Merge Documentation Sync Opened (`PR #4` @ `346062f`):** Branch `docs/week1-post-merge-verification` opened cleanly respecting protected `main`.

---

## [Initial Week 1 Seed & Setup] — 8 December 2026 (`6d46627` → `b34d823`)

- Seeded `main` (`6d46627`) and built Week 1 Python `3.11.15` environment, pinned `requirements.txt`, `Dockerfile` (non-root `civicpulse`), `.dockerignore`, `Makefile`, `pipeline/` stub, `tests/test_pipeline.py` (`7` tests on synthetic fixture), `.github/workflows/ci.yml`, and Week 1 foundation specs (`4b6c7b0`, `b34d823`).
