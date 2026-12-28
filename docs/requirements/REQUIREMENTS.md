# Requirements Traceability & Ambiguity Log

Every functional, regulatory, and engineering requirement below is traced to the supplied source documents (`VidarbhaUrja-BRD-v1.0.pdf`, `VUVL_report_formats.pdf`, and the LogicVeda Phase 1 instructions).

## 1. Functional Requirements (BRD Section 7, pp. 5–7)

| Ref | Requirement Summary | Raised By | Priority | Source | Planned Phase / Module | Week 1 Status |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | Load 12 monthly files, one command per month, in any order | SW | M | BRD 7.1, p. 5 | Week 2 / `pipeline/ingest.py` | Stub placeholder + design |
| R2 | Reloading a month creates no duplicates and loses no corrections | LV | M | BRD 7.1, p. 5 | Week 2 / `pipeline/ingest.py` | Designed (`WAREHOUSE_DESIGN.md`) |
| R3 | Run log per load: file, rows read, loaded, set aside, time taken | TG | M | BRD 7.1, p. 5 | Week 2 / `ops_pipeline_runs` | Designed (`WAREHOUSE_DESIGN.md`) |
| R4 | Check every row for structure, valid values, and sense | RI | M | BRD 7.2, p. 5 | Week 2 / `pipeline/validate.py` | Rules drafted (`DATA_QUALITY_RULES.md`) |
| R5 | Quarantine failing rows with reason code; no silent drop/correction | RI | M | BRD 7.2, p. 5 | Week 2 / `data/quarantine/` | Reason codes drafted |
| R6 | Row reconciliation: `rows_read = rows_loaded + rows_set_aside` | LV | M | BRD 7.2, p. 5 | Week 2 / `pipeline/validate.py` | Designed + AC-01 mapped |
| R7 | Monthly data quality note: counts by reason code with examples (no PII) | TG | S | BRD 7.2, p. 5 | Week 2 / `reports/` | Designed |
| R8 | Tables for complaints, categories, subdivisions, calendar in SQL | LV | M | BRD 7.3, p. 6 | Week 2 / `sql/` | Preliminary schema proposed |
| R9 | Daily table: opened, closed, still open at EOD by category & subdivision | SW | M | BRD 7.3, p. 6 | Week 2 / `agg_daily_docket_position` | Preliminary schema proposed |
| R10 | Each measure defined once and computed in one place | PD | M | BRD 7.3, p. 6 | Week 3 / `metrics/` | Catalog drafted (`METRIC_DEFINITIONS.md`) |
| R11 | Dockets logged, closed, open by day, nature, and subdivision | SW | M | BRD 7.4, p. 6 | Week 3 / `metrics/` | Drafted |
| R12 | Time to restore: median and 90th percentile in hours | PD | M | BRD 7.4, p. 6 | Week 3 / `metrics/` | Drafted (blocked on Open Point 1) |
| R13 | Share restored within standard (urban and rural separately) | RI | M | BRD 7.4, p. 6 | Week 3 / `metrics/` | Drafted (blocked on Open Points 4–5) |
| R14 | Open dockets at end of each day and backlog age | SW | M | BRD 7.4, p. 6 | Week 3 / `metrics/` | Drafted |
| R15 | Group `NO SUPPLY` dockets on same feeder within 30 min as one event | SW | M | BRD 7.5, p. 6 | Week 2–3 / `fct_feeder_events` | Drafted (blocked on Open Point 2) |
| R16 | Show every measure by dockets and by events | PD | M | BRD 7.5, p. 6 | Week 3 / `metrics/` & `dashboard/` | Drafted |
| R17 | Event restoration time: first docket to time most dockets closed | PD | S | BRD 7.5, p. 6 | Week 3 / `metrics/` | Drafted (blocked on Open Point 3) |
| R18 | Complaint nature allowed hours (urban/rural) from targets file | RI | M | BRD 7.6, p. 7 | Week 2 / `dim_category` | Verified in `VUVL_dockets_targets.csv` |
| R19 | Classify each subdivision as urban or rural | RI | M | BRD 7.6, p. 7 | Week 2 / `dim_subdivision` | Blocked on Open Point 4 (3 mixed) |
| R20 | Mark and exclude dockets during planned feeder shutdowns | RI | M | BRD 7.6, p. 7 | Week 2 / `dim_planned_shutdown` | Blocked: shutdown list missing |
| R21 | List of dockets missing standard by subdivision and month (no PII) | PD | M | BRD 7.6, p. 7 | Week 3 / `sql/views/` | Designed |
| R22 | Monthly SoP statement matching `VUVL_report_formats.pdf` p. 2 | RI | M | BRD 7.7, p. 7 | Week 3 / `sql/views/` | Format mapped |
| R23 | Prior month's statement must not change when later months load | RI | M | BRD 7.7, p. 7 | Week 2–3 / ingestion & views | Designed (snapshot/month-cut rule) |
| R24 | Same monthly SoP figures broken down by subdivision | PD | S | BRD 7.7, p. 7 | Week 3 / `sql/views/` | Designed |
| R25 | Web-accessible dashboard with date, category, subdivision filters | PD | M | BRD 7.8, p. 7 | Week 3 / `dashboard/` | Planned |
| R26 | Ranked subdivision table, daily trend, and backlog trend | SW | M | BRD 7.8, p. 7 | Week 3 / `dashboard/` | Planned |
| R27 | Dashboard filter update latency `<= 2 seconds` | PD | S | BRD 7.8, p. 7 | Week 3 / `dashboard/` | Pre-aggregated DuckDB views planned |
| R28 | Every dashboard figure reproducible by a visible SQL query | LV | M | BRD 7.8, p. 7 | Week 3 / `sql/views/` | Central SQL design planned |
| R29 | Management findings report: at most 6 charts and 3 recommendations | PD | M | BRD 7.9, p. 7 | Week 4 / `reports/` | Planned |
| R30 | Direct answer to Section 4 question with evidence and limits | PD | M | BRD 7.9, p. 7 | Week 4 / `reports/` | Planned |

*Priority codes (BRD Section 7, p. 5): `M` = Must have for acceptance, `S` = Should have, `C` = Could have.*

## 2. Agreed Client Business Rules (BRD Section 11, p. 9)

1. A docket belongs to the month in which it was logged (`LOGGED_AT`).
2. The restoration clock starts when the docket is logged and runs 24x7.
3. No-supply standards: 4 hours (urban), 24 hours (rural); other limits come from `VUVL_dockets_targets.csv`.
4. `BILLING` and `NEW CONNECTION` dockets are identified by `NATURE` and excluded from every measure (also BRD 5.2, p. 4).
5. A docket with blank/missing `SUBDIVISION` is reported under `"Unallocated"`, not dropped.
6. Rows with `NATURE = 'TEST'` are not dockets.
7. The same complaint logged through two `MODE` channels (`DOCKET_NO` duplicate) is counted as one docket.
8. Percentages are displayed to 1 decimal place on the dashboard; the Monthly SoP Statement uses 2 decimal places (`84.60`, `72.51` in `VUVL_report_formats.pdf` p. 2).
9. A reopened docket retains its original `LOGGED_AT` timestamp.
10. Nothing in the raw files is ever modified (BRD Annexure A.2, p. 12).

## 3. Report Formats Required (`VUVL_report_formats.pdf`)

- **Weekly Docket Position (Page 1):** Header (`Week ending`, `Circle`); columns (`Subdivision`, `Brought fwd`, `Logged`, `Closed`, `Pending`, `Beyond std.`, `Remarks`); footer note: *"Feeder faults of the week to be listed in remarks."*
- **Standards of Performance: Monthly Statement (Page 2):** Header (`Month`, `Licensee: Vidarbha Urja Vitaran Limited`); columns (`Nature of complaint`, `Received`, `Within std.`, `Late`, `Pending`, `% within std.`); footer note: *"To be submitted by the 15th of the following month."*

## 4. Non-Negotiable LogicVeda Rules (BRD Annexure A, p. 12)

- **A.1 Technology:** Python 3.11+, DuckDB over Parquet, Polars or pandas, pandera or Great Expectations, Streamlit, Docker, GitHub Actions. No forecasting/ML in Release 1.0.
- **A.2 Reproducibility:** Single-command rebuild from unmodified raw files; every correction codified with a documented reason; clean-machine verification.
- **A.3 Personal Data:** `CONSUMER_NAME` and `CONTACT` must never appear outside `data/raw/` (never in warehouse, quarantine exports, dashboard, reports, logs, screenshots, or Git).
- **A.4 Working Practice:** One shared repository, reviewed PRs from individual GitHub accounts, CI automated tests on every PR, decision log in repo.

## 5. Identified Ambiguities, Contradictions, and Missing Resources

1. **Schedule Contradiction (BRD vs. Internship Platform):**
   - `VidarbhaUrja-BRD-v1.0.pdf` (Section 2 p. 2, Section 13 p. 10) lists an internship period of **25 Nov – 25 Dec 2026**, design due **1 Dec**, all 12 months loaded **7 Dec**, submissions opening **20 Dec**, and Release 1.0 on **25 Dec 2026**.
   - The active LogicVeda cohort instructions specify **Week 1: 5–11 Dec 2026**, **Week 2: 12–18 Dec**, **Week 3: 19–25 Dec**, **Week 4: 26 Dec 2026 – 5 Jan 2027**, submissions opening **31 Dec 2026**, and final deadline **5 Jan 2027**.
   - *Action:* Follow the active 5 Dec 2026 – 5 Jan 2027 platform schedule while raising schedule alignment with the mentor.
2. **Demo Video Length Contradiction:**
   - BRD Annexure A.4 (p. 12) specifies *"8 minutes at most"*; Section 20 of the submission guide specifies *"Approximately 3–5 minutes"*.
   - *Action:* Target 4–5 minutes so both limits are satisfied cleanly.
3. **Unresolved Data & Business Semantics (BRD Section 15 + Zip Inspection):**
   - Missing client **planned shutdown list** (was due 28 Nov 2026 per BRD Section 14) blocks full implementation of R20.
   - Missing **November 2026 export** (expected 3 Dec 2026 per BRD Section 14) prevents testing post-Oct load yet.
   - **August 2026 timestamp shift:** Inspection of `VUVL_dockets_2026_08.csv` shows peak complaint hours shifted to 11:00–17:00 and low-volume night hours shifted to 19:00–23:00 (consistent with a `-5:30` UTC shift compared to `2026_07` and `2026_09`). Awaiting TG confirmation before applying any correction rule.
   - **Duplicate `DOCKET_NO` beyond multi-channel:** Inspection shows 711 duplicate groups across distinct `MODE`s (covered by BRD 11.7), plus **354 duplicate groups sharing the same `MODE`** and **119 groups with differing timestamps/attributes**.
   - **313 rows where `CLOSED_AT < LOGGED_AT`**, **4 rows where `LOGGED_AT` month disagrees with filename**, **11,200 no-supply rows missing `FEEDER`**, and **18 `NATURE` / 20 non-blank `SUBDIVISION` raw variants** require confirmed team/client resolution prior to Week 2 loading (see [../client/README.md](../client/README.md) and open teammate PR `#5`).
4. **Missing Starter Kit / Brief Files:**
   - Separate LogicVeda brief, Starter Kit, roadmap, and evaluation documents were not included in the workspace directory; requirements from the master instructions are tracked here until copies are provided.
