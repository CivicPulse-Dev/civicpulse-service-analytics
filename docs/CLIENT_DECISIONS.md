# Client Decisions Register

Tracks confirmed client rules from authoritative documents and formal answers received through the LogicVeda Team Workspace. **No unconfirmed answers are recorded as decided.**

## 1. Baseline Rules Already Agreed in BRD v1.0 (23–24 November 2026)

| Decision ID | Source | Confirmed Rule | Operational Impact |
| --- | --- | --- | --- |
| `CD-01` | BRD Sec 11.1, p. 9 | A docket belongs to the month in which it was logged (`LOGGED_AT`). | Month attribution and statement cut-off anchor on `LOGGED_AT`. |
| `CD-02` | BRD Sec 11.2, p. 9 | Restoration clock starts at `LOGGED_AT` and runs 24x7. | No business-hours masking in restoration duration calculations. |
| `CD-03` | BRD Sec 11.3, p. 9 & `VUVL_dockets_targets.csv` | SoP limits: No-supply 4 hrs urban / 24 hrs rural; remaining limits come from `VUVL_dockets_targets.csv`. | `dim_category` stores official urban/rural thresholds. |
| `CD-04` | BRD Sec 5.2 p. 4 & Sec 11.4 p. 9 | `BILLING` and `NEW CONNECTION` dockets are identified by `NATURE` and excluded from all performance measures. | Excluded from numerator/denominator metrics; accounted for in load disposition. |
| `CD-05` | BRD Sec 11.5, p. 9 | Blank `SUBDIVISION` dockets are reported under `"Unallocated"`, not dropped. | Retained in `fct_dockets` with `subdivision_key = 'UNALLOCATED'`. |
| `CD-06` | BRD Sec 11.6, p. 9 | Rows with `NATURE = 'TEST'` are not dockets. | Excluded / set aside with `DQ_EXCLUDE_TEST_ROW`. |
| `CD-07` | BRD Sec 11.7, p. 9 | Same complaint logged through two `MODE` channels is one docket. | Multi-channel duplicates deduplicated to 1 canonical `docket_no`. |
| `CD-08` | BRD Sec 11.8, p. 9 | Dashboard percentages use 1 decimal place; Monthly SoP statement uses 2 decimal places. | Formatting separated at presentation/view layer without altering stored precision. |
| `CD-09` | BRD Sec 11.9, p. 9 | Reopened dockets retain original `LOGGED_AT`. | No clock reset on reopening. |
| `CD-10` | BRD Sec 11.10, p. 9 & Annexure A.2 | Raw files are never altered. | All normalizations live strictly in versioned code. |

## 2. Pending Decisions Log (Awaiting Client / Mentor Replies)

| Question Ref | Topic | Proposed Default (Unapproved) | Date Raised | Client Reply | Status |
| --- | --- | --- | --- | --- | --- |
| `Q1` | Closure time vs. restoration time | Use `CLOSED_AT` with explicit caveat | Pending submission | *Not yet answered* | **Pending** |
| `Q2` | Blank `FEEDER` on ~49% no-supply rows | Keep blank-feeder rows as singleton events | Pending submission | *Not yet answered* | **Pending** |
| `Q3` | "Most dockets closed" event rule | Pending threshold (e.g., 80% or 90%) | Pending submission | *Not yet answered* | **Pending** |
| `Q4` | Urban / Rural / 3 mixed subdivisions | Pending official 14-subdivision mapping | Pending submission | *Not yet answered* | **Pending** |
| `Q5` | Agricultural (`AG`) & blank `CONS_CAT` limits | Pending confirmation on `AG -> rural` rule | Pending submission | *Not yet answered* | **Pending** |
| `Q6` | 313 rows with `CLOSED_AT < LOGGED_AT` | Quarantine via `DQ_LOGIC_CLOSED_BEFORE_LOGGED` | Pending submission | *Not yet answered* | **Pending** |
| `Q7` | Same-mode & conflicting duplicate `DOCKET_NO` | Quarantine conflicts / keep deterministic rule | Pending submission | *Not yet answered* | **Pending** |
| `Q8` | Monthly statement snapshot cut-off (`R23`) | Month-end snapshot / logged-month freeze | Pending submission | *Not yet answered* | **Pending** |
| `Q9` | Monthly SoP denominator (`Received` vs closed) | `Within std. / Received` matching PDF sample | Pending submission | *Not yet answered* | **Pending** |
| `Q10` | Missing shutdown list & Nov 2026 file | Mark `R20` blocked until delivered | Pending submission | *Not yet answered* | **Blocked** |
| `Q11` | August 2026 ~5.5 hr timestamp shift | Await TG confirmation before `+05:30` rule | Pending submission | *Not yet answered* | **Pending** |
| `Q12` | Canonical `NATURE`/`SUBDIVISION` maps & `AC-01` buckets | Proposed mapping in `DATA_QUALITY_RULES.md` | Pending submission | *Not yet answered* | **Pending** |
| `Q13` | Public dashboard data disclosure permissions | Publish PII-free aggregates if authorized | Pending submission | *Not yet answered* | **Pending** |

## 3. Governance & Engineering Decisions

| Decision ID | Date | Topic | Recorded Decision / Constraints | Status |
| --- | --- | --- | --- | --- |
| `GD-01` | 2026-12-10 | Canonical organization repository migration | Canonical `origin` migrated from `https://github.com/imtherealsd/civicpulse-service-analytics` (`legacy-origin`) to `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` via GitHub Importer (commit history preserved; open PR #1, CI history, and branch protection not imported). Repository is currently **private**; confirm public visibility requirement and LogicVeda organization commit tracking before submission. | **Implemented (Remote Migrated; PR/Visibility Pending)** |
| `GD-02` | 2026-12-10 | Active 3-member team role allocation | Team size updated from 4 to 3 active contributors covering all 5 functional responsibilities. **Shailendra Dande**: Infrastructure + Data Warehouse + Analytical Measures (confirmed). **G Kula Theja** & **Sulav Singh Thakuri**: remaining pairs (`Loader + Checks` and `Dashboard + Report`) **awaiting explicit confirmation**. | **Partially Confirmed** |
