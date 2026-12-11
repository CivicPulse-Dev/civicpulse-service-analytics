# Project Overview — CivicPulse (Release v1.0.0)

## 1. Identity and Engagement

- **Product:** CivicPulse
- **Official Title:** CivicPulse Phase 1: Data Foundation and Service Analytics
- **Canonical Repository:** `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` (`CivicPulse-Dev` organization; migrated 10 Dec 2026 from personal repo `imtherealsd/civicpulse-service-analytics`)
- **Release:** `v1.0.0`
- **Program:** LogicVeda Engineering Internship (Data Science and Analytics)
- **Simulated Client:** Vidarbha Urja Vitaran Limited (VUVL), Nagpur
- **Client Contacts:**
  - Prakash Deshmukh — Chief Engineer, Consumer Services (Primary client contact via Team Workspace; BRD p. 2)
  - Rajan Iyer — Regulatory Compliance Officer (BRD p. 2)
  - Shilpa Wankhede — Call Centre Manager (BRD p. 2)
  - Tushar Gawande — IT Manager (BRD p. 4)
- **Mentor:** Chandan Mishra
- **Active Team (3 Contributors across 5 Functional Responsibilities — Confirmed via PR `#3`, 10 Dec 2026):**
  - Shailendra Dande (`@imtherealsd`) — Infrastructure, Data Warehouse, and Analytical Measures
  - G Kula Theja (`@Gkulatheja`) — Data Loader and Data Checks & Validation
  - Sulav Singh Thakuri (`@sulavthakuri43`) — Dashboard and Findings Report *(PR `#3` noted "or 4th member" on Report)*

## 2. Business Context

Vidarbha Urja Vitaran Limited distributes electricity to approximately 6.4 lakh consumers across Nagpur city and surrounding rural areas through **14 subdivisions** (BRD Section 2, p. 3). Consumer complaints arrive via central call centre phone, mobile app, missed call, and subdivision offices, and are recorded as dockets in a legacy system deployed in 2020.

Two operational drivers motivate Phase 1 (BRD Section 2, p. 3):

1. **Regulatory Reporting Readiness:** The electricity regulator requires subdivision-wise Standards of Performance (SoP) reporting starting April 2027, which VUVL currently compiles manually from paper registers that do not match the docket exports.
2. **Event Distortion & Compliance Visibility:** During the 2026 monsoon, over 9,000 dockets were logged in a single week from what field staff reported as eleven feeder faults. Management lacks visibility into restoration compliance across urban vs. rural consumers and cannot separate individual fuse-off calls from multi-consumer feeder faults or announced planned shutdowns.

## 3. Primary Client Question

> *"I need to know whether rural consumers wait longer than the standard allows, and where."*

Expanded in BRD Section 4 (p. 4):
> *"Are rural consumers waiting longer for restoration than the standard allows, in which subdivisions, and is the gap with urban consumers widening?"*

Release 1.0 must answer this question accurately, transparently, and reproducibly with evidence Mr. Deshmukh can present to the Managing Director.

## 4. Release 1.0 Scope

### Included (BRD Section 5.1, p. 4)
- Twelve monthly docket exports (`November 2025` to `October 2026`; 36,518 rows) plus `VUVL_dockets_targets.csv` (6 complaint natures)
- Idempotent, order-independent monthly ingestion with run logging and row reconciliation
- Structured validation and quarantine with explicit reason codes (zero silent drops/edits, zero PII outside raw files)
- DuckDB-over-Parquet warehouse with documented SQL transformations and daily analytical tables
- Centralized metric definitions covering docket volumes, restoration times, backlog aging, SoP compliance, and feeder-fault events
- Publicly accessible Streamlit operations dashboard (`<= 2s` filter response target)
- Management findings report (maximum 6 charts, 3 recommendations, methodology, limitations, compliance tables matching `VUVL_report_formats.pdf`)

### Excluded (BRD Section 5.2, p. 4; Annexure A.1, p. 12)
- Billing and new-connection complaints (identified by `NATURE` and excluded from all performance measures)
- Monetary compensation calculations (rules under revision)
- Forecasting / machine learning pipelines (`scikit-learn`, `LightGBM`, `MLflow` deferred to Release 2.0)
- Network and outage management telemetry (unavailable; only docket fields typed by agents exist)

## 5. Authoritative Resources Status

| Resource | Workspace Status | Notes |
| --- | --- | --- |
| `VidarbhaUrja-BRD-v1.0.pdf` | Present (12 pages) | Doc `LV/DEL/BRD/2026-122`, issued 24 Nov 2026 |
| `VUVL_report_formats.pdf` | Present (2 pages) | Weekly Docket Position & Monthly SoP Statement layouts |
| `VUVL_dockets_Nov25_Oct26.zip` | Present (13 CSVs) | 12 monthly files (36,518 rows) + `VUVL_dockets_targets.csv` |
| LogicVeda brief / Starter Kit / evaluation guide | Not in workspace | Requirements captured in project instructions; source docs absent |
| Client planned shutdown list | **Missing / Blocked** | Promised by 28 Nov 2026 (BRD Section 14, p. 10) |
| November 2026 monthly export | **Missing / Pending** | Expected 3 Dec 2026 (BRD Section 7.1 & 14) |
| Confirmed client clarifications / team decisions | **Owned by Teammates (`PR #5` / Client Handover)** | Shailendra's draft files removed on 12 Dec 2026; client-facing records belong to G Kula Theja & Sulav Singh Thakuri (`../client/README.md`) |
| Formal documentation suite (`CP-P1-SDD-001` .. `CP-P1-WPR-001`) | **`v0.1` (`7` PDFs) Stored Offline** | Restricted offline vault (`CivicPulse_Confidential/documentation/week-01/`); `CP-P1-CCR-001` & `CP-P1-DLG-001` withdrawn for handover (`../governance/DOCUMENT_REGISTER.md`) |
