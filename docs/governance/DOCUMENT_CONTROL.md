# Document Control Standard

- **Issuing Organization:** CivicPulse Engineering (`CivicPulse-Dev`)
- **Tagline:** *Data. Insight. Impact.*
- **Scope:** Governance rules for all public Markdown specifications and restricted corporate PDF deliverables across CivicPulse Phase 1 (`Release v1.0.0`).

---

## 1. Controlled Status Lifecycle

Every controlled document must use strictly one of the following statuses:

`DRAFT` → `UNDER REVIEW` → `APPROVED` → `RELEASED` → `SUPERSEDED`

- **`DRAFT`**: Initial authored version (`v0.1`) or template; not yet reviewed or signed off.
- **`UNDER REVIEW`**: Submitted for team peer review (e.g., open Pull Request) or mentor/client technical review.
- **`APPROVED`**: Recorded with verifiable review/approval evidence (`CP-P1-*-001` Approval Record signed or explicit client/mentor reply logged). **Creating a PDF or passing CI never implies approval.**
- **`RELEASED`**: Baseline frozen and linked to a verified milestone release (`v1.0.0`).
- **`SUPERSEDED`**: Replaced by a newer approved revision or formally withdrawn for teammate handover (historical artifact retained offline unmodified for auditability; see `approvals/CLIENT_DOCUMENTATION_HANDOVER.md`).

---

## 2. CivicPulse Brand & Formatting Baseline

Applied consistently across controlled PDF deliverables and governance headings:

| Brand Element | Standard Value |
| --- | --- |
| Organization Display Name | `CivicPulse Engineering` |
| Tagline | `Data. Insight. Impact.` |
| Midnight (Primary Header / Dark) | `#0B1526` |
| Pulse Blue (Accent / Rules) | `#38BDF8` |
| Deep Navy (Table Headers / Callouts) | `#14283E` |
| Cloud White (Light Surface / Rows) | `#F8FAFC` |

---

## 3. Naming & Revision Rules

- **Controlled Document ID Convention:** `CP-P1-<CODE>-<NNN>`
  - `SDD` System Design Document | `RRM` Roles and Responsibility Matrix | `CCR` Client Clarification Register
  - `IVR` Infrastructure Verification Report | `MOM` Minutes of Meeting | `DLG` Decision Log | `WPR` Weekly Progress Report
- **Revision Policy:** Minor review/clarification updates remain `v0.x` until formally approved (`v1.0`). Existing controlled revisions (`v0.1`) must never be silently overwritten; discrepancies are logged in [CHANGELOG.md](CHANGELOG.md) and bumped only in a tracked revision.
- **Meeting Minutes Rule:** `CP-P1-MOM-001` remains a controlled template until real meeting date, attendees, decisions, and recorder identity are supplied.

---

## 4. Confidentiality & Public Repository Policy

Because `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` is **Public**:

1. **Blanket PDF/Archive Exclusions Stay Enabled:** `.gitignore` blocks `*.pdf` and `*.zip`, and `.dockerignore` prevents confidential artifacts from entering container builds. Never remove `*.pdf` from `.gitignore`.
2. **Offline Confidential Storage:** All 7 corporate PDFs (`v0.1`, classified *Confidential — Project Team / Authorized Reviewers / Not for public GitHub*), original client source documents, raw/clean/quarantine data exports, and signed approval records stay outside Git under `CivicPulse_Confidential/`.
3. **PII-Free Does Not Equal Publicly Approved:** Aggregate operational statistics and client-specific business details require explicit client/mentor authorization (`Q13`) before external disclosure. New public documentation updates must prefer sanitized engineering summaries over raw client figures.
4. **History Remediation Rule:** If confidential material was already committed prior to visibility change, report affected files and commits transparently without rewriting shared Git history unless explicitly authorized.
