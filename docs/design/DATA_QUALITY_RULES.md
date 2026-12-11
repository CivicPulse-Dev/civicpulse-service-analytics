# Data Quality Rules & Row-Check Reason Codes (PROPOSED)

> **Status:** `PROPOSED — Pending team design alignment (with teammate PR #5 docs/design.md) and mentor/client approval.`

## 1. Empirical Observations from Read-Only Inspection

Read-only schema profiling across `VUVL_dockets_Nov25_Oct26.zip` (36,518 rows across 12 CSVs; no PII printed or persisted) confirmed the following data patterns referenced in BRD Section 8 (p. 8) and Annexure B (p. 12):

1. **Duplicate `DOCKET_NO` records:** 711 duplicate docket groups differ by `MODE` (addressed by BRD 11.7), while **354 groups share the same `MODE`** and **119 groups differ on non-mode fields** (e.g., timestamps or attributes).
2. **Mixed timestamp formats:** Three formats appear (`DD-MM-YYYY HH:MM`, `DD/MM/YY HH:MM AM/PM`, ISO-8601 `YYYY-MM-DDTHH:MM:SS`), with **0 unparseable timestamp strings** across all 36,518 rows.
3. **August 2026 shift (`VUVL_dockets_2026_08.csv`):** Complaint volume by hour peaks between 11:00 and 17:00 with lowest activity at 19:00–23:00, shifted approximately 5.5 hours earlier than adjacent months (`2026_07`, `2026_09`), consistent with a UTC export instead of IST (`+05:30`). Pending confirmation from Tushar Gawande (`Open Point 6`).
4. **Negative durations:** **313 rows** have `CLOSED_AT < LOGGED_AT`.
5. **Status vs. closure timestamp:** **0 rows** have `CLOSED` status without `CLOSED_AT`, and **0 rows** have `OPEN` / `IN PROGRESS` status with a populated `CLOSED_AT`. Mixed casing exists (`CLOSED`/`closed`, `OPEN`/`open`, `IN PROGRESS`/`in progress`).
6. **Complaint `NATURE` variants (18 raw strings):** Includes spelling variants (`NO SUPPLY`, `NO SUPPLY (FOC)`, `No Supply`, `No Supply - Area`, `Supply failure`, `LOW VOLTAGE`, `VOLTAGE`, `Voltage`, `Voltage fluctuation`, `METER`, `METER FAULTY`, `Meter`, `LINE SNAPPED`, `TRANSFORMER`, `STREET LIGHT`), out-of-scope categories (`BILLING`: 3,550; `NEW CONNECTION`: 1,303), and test entries (`TEST`: 119).
7. **Subdivision variants & blanks:** 20 non-blank strings map to 14 subdivisions (e.g., `DHARAMPETH` / `DHARAMPETH S/DN` / `Dharampeth`, `HINGNA` / `Hingna` / `Hingna (R)`, `KAMPTEE` / `KAMPTI` / `Kamptee`) plus **1,472 blank rows (~4.0%)**.
8. **Missing feeder codes:** Blank on **11,200 of 22,742** no-supply-like rows (~49.2%).
9. **Consumer category blanks:** **754 blank rows** alongside `RES`, `COM`, `IND`, `AG`.
10. **Filename month vs. `LOGGED_AT` month:** **4 rows** fall outside the filename's calendar month.

## 2. Proposed Validation & Quarantine Rules (Pandera)

Every source row enters validation and receives **one deterministic terminal disposition** (`LOADED`, `LOADED_WITH_NORMALIZATION`, or `SET_ASIDE` in quarantine), even if multiple check reasons are recorded, so that `rows_read = rows_loaded + rows_set_aside` holds for every file (`BRD R6`, `AC-01`, `CP-P1-SDD-001` §6). On file-level `DQ_STRUCT_COLUMN_MISMATCH` rejection, explicitly account for all readable rows or log a file-level blocked count in `ops_pipeline_runs`. **No PII (`CONSUMER_NAME`, `CONTACT`) is written to quarantine outputs, and raw reason text is sanitized before persistence.**

| Reason Code | Check Layer | Condition | Proposed Disposition | BRD Ref |
| --- | --- | --- | --- | --- |
| `DQ_STRUCT_COLUMN_MISMATCH` | Structural | Missing or extra CSV columns vs. expected 11-column contract | Quarantine (set aside) | R4, R5 |
| `DQ_REQ_MISSING_DOCKET_NO` | Required field | `DOCKET_NO` is null or blank | Quarantine (set aside) | R4, R5 |
| `DQ_REQ_MISSING_LOGGED_AT` | Required field | `LOGGED_AT` is null or blank | Quarantine (set aside) | R4, R5 |
| `DQ_TYPE_INVALID_TIMESTAMP` | Data type | `LOGGED_AT` or non-blank `CLOSED_AT` fails all 3 allowed timestamp formats | Quarantine (set aside) | R4, Sec 8 |
| `DQ_DOMAIN_UNKNOWN_NATURE` | Valid value | `NATURE` not in approved normalization map or targets list | Quarantine (set aside) | R4, R5 |
| `DQ_DOMAIN_UNKNOWN_SUBDIVISION` | Valid value | Non-blank `SUBDIVISION` not in approved 14-subdivision alias map | Quarantine (set aside) | R4, R5 |
| `DQ_DOMAIN_UNKNOWN_STATUS` | Valid value | Normalized `STATUS` not in `{OPEN, IN PROGRESS, CLOSED}` | Quarantine (set aside) | R4, Sec 8 |
| `DQ_DOMAIN_UNKNOWN_MODE` | Valid value | `MODE` not in `{APP, CALL CENTRE, MISSED CALL, SUBDIVISION}` | Quarantine (set aside) | Sec 8 |
| `DQ_DOMAIN_UNKNOWN_CONS_CAT` | Valid value | Non-blank `CONS_CAT` not in `{RES, COM, IND, AG}` | Quarantine (set aside) | Sec 8 |
| `DQ_LOGIC_CLOSED_BEFORE_LOGGED` | Logical sense | `CLOSED_AT < LOGGED_AT` | Quarantine (set aside) — pending rule confirmation | R4, R5 |
| `DQ_LOGIC_STATUS_TS_CONFLICT` | Logical sense | `STATUS == CLOSED` with null `CLOSED_AT`, or `OPEN`/`IN PROGRESS` with `CLOSED_AT` | Quarantine (set aside) | R4, R5 |
| `DQ_EXCLUDE_TEST_ROW` | Business rule | `NATURE == 'TEST'` (non-docket test records) | Quarantine / Exclude (`set_aside`) | Rule 11.6 |
| `DQ_EXCLUDE_OUT_OF_SCOPE` | Business rule | `NATURE` in `{BILLING, NEW CONNECTION}` | Quarantine / Exclude (`set_aside`) | Rule 11.4 |
| `DQ_DEDUP_MULTI_CHANNEL` | Business rule | Secondary row for duplicate `DOCKET_NO` across distinct `MODE`s | Set aside as deduped secondary record (Rule 11.7) | Rule 11.7 |
| `DQ_DEDUP_CONFLICT` | Logical sense | Duplicate `DOCKET_NO` with same `MODE` or conflicting timestamps/attributes | Quarantine (pending rule confirmation) | Sec 8 |
| `DQ_WARN_UNALLOCATED_SUBDIV` | Business rule | Blank `SUBDIVISION` | **Load** under `"Unallocated"` with audit flag | Rule 11.5 |
| `DQ_WARN_MISSING_FEEDER` | Completeness | Blank `FEEDER` on `NO SUPPLY` docket | **Load** with `feeder_key = 'UNKNOWN'` (flag for R15) | Open Pt 2 |
| `DQ_WARN_MONTH_MISMATCH` | Audit flag | `LOGGED_AT` month differs from source filename month | Assign month via `LOGGED_AT` (Rule 11.1) + audit flag | Rule 11.1 |

## 3. Quarantine Output Schema (PII-Free)

`data/quarantine/quarantine_dockets.parquet` (and monthly summary note per `R7`) will store only:
- `run_id`, `source_file`, `source_row_number`, `docket_no`, `logged_at_raw`, `closed_at_raw`, `nature_raw`, `subdivision_raw`, `status_raw`, `mode_raw`, `reason_code`, `reason_detail`, `quarantined_at_ts`.
- **Explicitly excluded columns:** `CONSUMER_NAME`, `CONTACT`.
