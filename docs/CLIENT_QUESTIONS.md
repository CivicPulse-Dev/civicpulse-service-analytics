# Client Clarification Questions

> **URGENT STATUS FLAG:** Per BRD Section 13 (p. 10) and Week 1 task guidelines, the first list of questions was due by **Day 3 (7 December 2026)** (and BRD milestone 27 Nov 2026). As of **10 December 2026 (Day 6)**, this milestone is **overdue** and should be sent immediately through the LogicVeda Team Workspace to Prakash Deshmukh (`PD`).  
> Do not fabricate answers or assume unconfirmed rules.

## 1. Copy-Ready First Question List (For LogicVeda Team Workspace)

```text
Subject: CivicPulse Release 1.0 — Week 1 Clarification Questions (VUVL)

Dear Mr. Deshmukh and Team,

We have reviewed VidarbhaUrja-BRD-v1.0.pdf, VUVL_report_formats.pdf, and the schema of VUVL_dockets_Nov25_Oct26.zip. Before finalizing our warehouse schema and validation rules for Week 2 loading, could you please confirm the following prioritized questions?

1. [P1 - Q1 / Open Point 1] Restoration vs. Closure Time: BRD Section 3.1/7.4 notes clerks often close dockets in batches at shift end. Should we treat `CLOSED_AT` as restoration time with an explicit caveat, or apply an adjustment rule?
2. [P1 - Q4 / Open Point 4] Urban vs. Rural Subdivision Classification: Which of the 14 subdivisions (and specifically which 3 are "mixed") count as Urban vs. Rural? Should `Hingna (R)` be treated as a separate rural reporting slice or merged into `HINGNA`?
3. [P1 - Q5 / Open Point 5] Agricultural Consumer Standard: Do `CONS_CAT = AG` (and blank `CONS_CAT`) dockets always follow the Rural SoP limit regardless of subdivision?
4. [P1 - Q11 / Open Point 6] August 2026 Timestamp Shift: In `VUVL_dockets_2026_08.csv`, complaint hours appear shifted ~5.5 hours earlier than July/September (matching UTC vs. IST). Can Mr. Gawande confirm whether August 2026 was exported in UTC so we may apply an audited +05:30 rule?
5. [P1 - Q10] Planned Shutdown List & Nov 2026 File: BRD Section 14 mentions a planned shutdown list (due 28 Nov) and a November 2026 export (due 3 Dec). When will these files be uploaded to the Team Workspace?
6. [P1 - Q6 & Q7] Negative Durations & Duplicate Dockets: We observed 313 rows with `CLOSED_AT < LOGGED_AT`, 354 duplicate `DOCKET_NO` groups sharing the same `MODE`, and 119 groups with conflicting non-mode fields. Should these be quarantined, or kept under a specific tie-breaker rule?
7. [P2 - Q2 & Q3 / Open Points 2–3] Feeder Events: Approximately 49% of no-supply dockets lack a `FEEDER` code—should they remain individual events? Also, what threshold defines "most dockets closed" for event restoration time (e.g., 80%, 90%, or median/last)?
8. [P2 - Q8 & Q9] Monthly Statement Cut-off & Denominator: In `VUVL_report_formats.pdf`, `% within std.` equals `Within std. / Received` (treating `Pending` in the denominator), and a docket reopened or closed in a later month could affect earlier figures unless cut at month-end. Please confirm the exact snapshot date/rule so April 2026 never changes when October loads (R23).

Thank you,
CivicPulse Team
```

---

## 2. Full Traceable Question Register

| Question ID | Priority | Source Reference | Question | Why Clarification Is Necessary | Implementation Impact | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `Q1` | P1 (Overdue 1 Dec) | BRD Sec 3.1 p. 4, R12 p. 6, Open Pt 1 p. 10 | Can `CLOSED_AT` be used directly as restoration time despite end-of-shift batch closures, or is another timestamp/adjustment needed? | Only `LOGGED_AT` and `CLOSED_AT` exist in the CSV exports; batch closing inflates restoration hours. | Affects `restoration_hours`, `M-03`, `M-04`, `M-07`, and report caveats. | **Open — Overdue** |
| `Q2` | P2 (Overdue 2 Dec) | BRD R15 p. 6, Open Pt 2 p. 10, Zip inspection | How should the ~49% of no-supply dockets with blank `FEEDER` (11,200 of 22,742 rows) be treated in feeder-fault event clustering? | Grouping requires matching `FEEDER` within 30 minutes; blank feeders cannot be matched reliably without a rule. | Determines `fct_feeder_events` clustering logic and event vs. docket metrics (`R16`). | **Open — Overdue** |
| `Q3` | P2 (Overdue 2 Dec) | BRD R17 p. 6, Open Pt 3 p. 10 | What exact threshold defines when "most" dockets in a feeder event count as closed (e.g., 75%, 80%, 90%, or last non-outlier)? | "Most" is undefined and directly shifts event restoration duration. | Controls `event_restored_ts` in `fct_feeder_events` and `M-09`. | **Open — Overdue** |
| `Q4` | P1 (Overdue 2 Dec) | BRD R19 p. 7, Open Pt 4 p. 10, Zip inspection | Which of the 14 subdivisions are Urban, Rural, or the 3 "mixed" ones, and how are the 3 mixed subdivisions classified (`Hingna (R)` vs `HINGNA`, etc.)? | `VUVL_dockets_targets.csv` specifies `URBAN_HRS` and `RURAL_HRS`, but no subdivision classification table was provided. | Blocks `dim_subdivision.area_class` and primary urban vs. rural comparison (`R13`). | **Open — Overdue** |
| `Q5` | P1 (Overdue 4 Dec) | BRD Open Pt 5 p. 10, Zip inspection | Do `CONS_CAT = AG` dockets follow the Rural standard even inside urban/mixed subdivisions, and how are the 754 blank `CONS_CAT` rows classified? | Agricultural feeders/consumers may exist in mixed areas and affect SoP limit lookup. | Determines `allowed_hours` lookup rule in `fct_dockets`. | **Open — Overdue** |
| `Q6` | P1 | BRD R4/R5 p. 5, Sec 8 p. 8, Zip inspection | How should the 313 rows where `CLOSED_AT < LOGGED_AT` be treated (quarantined with `DQ_LOGIC_CLOSED_BEFORE_LOGGED` or corrected)? | Negative restoration duration violates logical consistency (`R4`) and distorts median/percentile stats. | Determines quarantine vs. load rule and AC-01 row counts. | **Open — Immediate** |
| `Q7` | P1 | BRD Rule 11.7 p. 9, Sec 8 p. 8, Zip inspection | Rule 11.7 merges duplicate `DOCKET_NO` across two `MODE`s; how should the 354 duplicate groups with the **same `MODE`** and 119 groups with **conflicting timestamps/fields** be handled? | Unclear which record wins (`min LOGGED_AT`, `max CLOSED_AT`, or quarantine conflict). | Controls `fct_dockets` primary-key deduplication (`docket_no`). | **Open — Immediate** |
| `Q8` | P1 | BRD R22–R23 p. 7, Rule 11.1/11.9 p. 9, Format p. 2 | For the Monthly SoP Statement ("submitted by 15th of following month"), what is the exact cut-off date for `Within std.` / `Late` / `Pending` so April 2026 never changes when October loads? | Dockets closed after month-end or reopened (`Rule 11.9`) would shift prior-month counts if evaluated dynamically without a month-end snapshot rule. | Governs `R23` and `AC-06` SQL snapshot logic. | **Open — Immediate** |
| `Q9` | P2 | `VUVL_report_formats.pdf` p. 2, BRD R22 | In `VUVL_report_formats.pdf` p. 2, `% within std.` equals `Within std. / Received` (`7963/9412 = 84.60%`). Should dashboard/statement compliance always use `Received` (including `Pending`) as denominator? | Standardizing denominator prevents mismatch between dashboard and regulatory statement (`R10`, BRD Sec 9). | Governs centralized `M-07` formula in `metrics/`. | **Open** |
| `Q10` | P1 (Blocked) | BRD R20 p. 7, Sec 14 p. 10 | When will the planned feeder shutdown list (due 28 Nov) and the November 2026 export (due 3 Dec) be supplied? | Missing files prevent implementing/verifying `R20` (planned shutdown exclusion) and post-Oct incremental loading. | Blocks `dim_planned_shutdown` and new-month load verification. | **Open — Blocked** |
| `Q11` | P1 (Before loading) | BRD Sec 8 p. 8, Open Pt 6 p. 10, Zip inspection | Can TG confirm why `VUVL_dockets_2026_08.csv` timestamps appear shifted ~5.5 hours earlier (UTC vs. IST)? | Applying an unconfirmed `+05:30` offset violates "no silent corrections" without client verification. | Determines timestamp normalization for August 2026. | **Open — Immediate** |
| `Q12` | P2 | BRD R4–R6 p. 5, Sec 8 p. 8, Zip inspection | Should canonical mappings for the 18 raw `NATURE` labels (e.g., `No Supply - Area`, `NO SUPPLY (FOC)`, `LOW VOLTAGE`) and 20 `SUBDIVISION` spellings (`KAMPTI`, `DHARAMPETH S/DN`) be approved as drafted in `DATA_QUALITY_RULES.md`? Also, do `TEST` and `BILLING`/`NEW CONNECTION` rows count inside `rows_set_aside` for `AC-01`? | Ensures row-by-row reconciliation matches client expectations (`BRD Sec 10`). | Finalizes `dim_category`, `dim_subdivision`, and `R6` reconciliation report. | **Open** |
| `Q13` | P2 | BRD Sec 12 p. 9, Annexure A.3 p. 12, Project Sec 12/20 | Is publishing a public Streamlit dashboard containing **aggregate, PII-free** VUVL subdivision metrics permitted for evaluation, or should public deployment use synthetic/anonymized data? Also, does `CivicPulse-Dev/civicpulse-service-analytics` need to be public for LogicVeda evaluation or may it remain private during development? | Public URL and public repo visibility are specified for evaluation without login, while BRD marks client materials confidential and the migrated organization repository is currently private. | Determines repository visibility setting, LogicVeda contribution tracking, and Week 3–4 deployment dataset configuration. | **Open** |
