# Documentation & Governance Changelog

Maintains an auditable timeline across repository milestones, Pull Requests, controlled PDF package deliveries, and tracked discrepancies.

---

## [Week 1 Closure Sync] — 11 December 2026 (`PR #4` extended)

### Added
- Created offline protected vault `CivicPulse_Confidential/` outside Git tracking holding all `7` corporate-standard `v0.1` PDFs (`CP-P1-SDD-001` through `CP-P1-WPR-001`), original archives (`SHA-256` verified), pre-migration Git bundle snapshot, and `approvals/` placeholder.
- Created public governance suite: [docs/README.md](../README.md), [DOCUMENT_CONTROL.md](DOCUMENT_CONTROL.md), [DOCUMENT_REGISTER.md](DOCUMENT_REGISTER.md), and this [CHANGELOG.md](CHANGELOG.md).

### Reconciled (`CP-P1-SDD-001` v0.1 → Public Design Docs)
- Updated [ARCHITECTURE.md](../ARCHITECTURE.md): recorded `10 Dec 2026` visibility switch to **Public**, active `main` branch protection, and clarified `<= 2s` filter latency (`R27`) is an unmeasured design target pending Week 3 benchmarking.
- Updated [WAREHOUSE_DESIGN.md](../WAREHOUSE_DESIGN.md): documented `CP-P1-SDD-001` refinements—stable canonical keys, building dimensions before dependent facts, `UNKNOWN` feeder non-grouping (missing feeder codes never merged into one fault event), atomic partition replacement with traceable version history for corrected files, and explicit `PII-free != non-confidential` safeguard.
- Updated [DATA_QUALITY_RULES.md](../DATA_QUALITY_RULES.md): added deterministic single terminal row disposition rule (`rows_read == rows_loaded + rows_set_aside`) and explicit file-level accounting / blocked count for `DQ_STRUCT_COLUMN_MISMATCH`.
- Updated [METRIC_DEFINITIONS.md](../METRIC_DEFINITIONS.md): clarified unmeasured `<= 2s` latency target and explicit non-hardcoded unresolved rules (`Q1`–`Q13`).
- Updated [CLIENT_DECISIONS.md](../CLIENT_DECISIONS.md) & [CLIENT_QUESTIONS.md](../CLIENT_QUESTIONS.md): aligned `GD-03`, `GD-04`, `AD-02`, and `Q13` (repo is now Public; client aggregate disclosure & LogicVeda org tracking remain open).
- Updated [README.md](../../README.md) & [WEEK_01_VERIFICATION.md](../WEEK_01_VERIFICATION.md): added **CivicPulse Engineering** (*Data. Insight. Impact.*) header, live passing GitHub Actions CI badge, controlled doc inventory, and `11 Dec 2026` closure assessment.

### Recorded `v0.1` PDF Discrepancies (Original PDFs Retained Untouched)
- **`CP-P1-RRM-001`, `CP-P1-DLG-001` (`GD-02`), `CP-P1-WPR-001` (`v0.1`, 11 Dec):** State that `GT`/`ST` role allocations are *awaiting confirmation* with no signed allocation record. **Live GitHub state:** Team call agreement (`10 Dec 2026`) was documented in PR `#3` (`91f22de` / `5291c1b`) by `@Gkulatheja` and formally approved (`#pullrequestreview-6283733033`) by `@imtherealsd`, while individual GitHub confirmation from `@sulavthakuri43` remains pending. Original `v0.1` PDFs are preserved unmodified until `v0.2` revision after PR `#4` and teammate/client sign-off.
- **`CP-P1-IVR-001` (`v0.1`, 11 Dec):** Accurately captures `main` `2b7fa11`, merged `PR #2` (`41b4347`), CI runs (`48596177268`, `48600652808`), and open `PR #4` (`346062f`); superseded in Markdown verification once the new doc-sync commit pushes to `PR #4`.

---

## [Public Release & Foundation Merge] — 10 December 2026 (`main` @ `2b7fa11`)

- **Organization Migration & Cleanup (`98d722c`):** Canonical remote migrated from `imtherealsd/civicpulse-service-analytics` (`legacy-origin`) to `CivicPulse-Dev/civicpulse-service-analytics` (`origin`); stale test/bytecode caches cleaned; `.gitignore` strengthened with `*.pdf`.
- **PR Governance Cleanup (`PR #1` → `PR #2`):** Superseded `PR #1` (which carried noisy close/reopen timeline event); configured repository About description, `9` topics, labels (`infrastructure`, `documentation`, `week-1`), and milestone `Week 1 — Engineering Foundation`.
- **Role Confirmation & Conflict Resolution (`PR #3` `5291c1b` → `41b4347`):** `@Gkulatheja` merged team role split (`PR #3`), `@imtherealsd` approved `PR #3`, and `origin/main` was merged cleanly into `task/week1-project-setup` (`41b4347`).
- **Visibility & Branch Protection:** Repository made **Public** with explicit user authorization; classic branch protection enabled on `main` (`1` required approval, `verify` CI check required, force pushes and deletions blocked).
- **Week 1 Foundation Merged (`PR #2` → `2b7fa11`):** `@Gkulatheja` approved (`2` `APPROVED` reviews) and merged `PR #2` into `main` at `2b7fa11`; post-merge CI (`48596177268`), local `.venv` (`7 passed`), and Docker `civicpulse:dev` (`7 passed`) passed.
- **Post-Merge Documentation Sync Opened (`PR #4` @ `346062f`):** Branch `docs/week1-post-merge-verification` created respecting protected `main`; `CivicPulse CI / verify (pull_request)` passed (`48600652808`).

---

## [Initial Week 1 Seed & Setup] — 8 December 2026 (`6d46627` → `b34d823`)

- Seeded `main` with `.gitignore` and empty `data/*/.gitkeep` structure (`6d46627`).
- Built initial Week 1 Python `3.11.15` environment, pinned `requirements.txt`, `Dockerfile` (non-root `civicpulse`), `.dockerignore`, `Makefile`, `pipeline/` stub, `tests/test_pipeline.py` (`7 passed` synthetic fixture), `.github/workflows/ci.yml`, and Week 1 design/requirements Markdown suite (`4b6c7b0`, `b34d823`).
