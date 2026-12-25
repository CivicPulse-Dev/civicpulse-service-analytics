# CivicPulse Release 1.0: Design Document (Team 16)

Client: Vidarbha Urja Vitaran Limited. Reference: BRD LV/DEL/BRD/2026-122, v1.0.
Status: draft for mentor approval. Owner of this document: Sulav Singh Thakuri.

## 1. Purpose and scope

This document describes how Team 16 will build Release 1.0 of the CivicPulse service analytics platform. It covers the twelve monthly docket files (November 2025 to October 2026), checking and organising the data, agreed measures, feeder events, the standard, the monthly statement, a dashboard and a findings report.

Out of scope: billing and new-connection complaints, compensation amounts, forecasting, and network data.

The client's question: are rural consumers waiting longer for restoration than the standard allows, in which subdivisions, and is the gap with urban consumers widening?

## 2. Client decisions and assumptions

These come from Mr. Deshmukh's written replies to our Week 1 questions.

1. **Closure time as restoration time.** We use the closure time, as it is the only source. A docket closed exactly at a shift change (00:00, 08:00, 16:00 local time) is flagged. The share restored within the standard is reported both with and without the flagged dockets. No average lag is stated as fact.
2. **Dockets with no feeder code.** Attach to an event only if it is in the same subdivision, falls within that event's time window, and the event already has at least 20 dockets. Otherwise it counts as an individual fault. Attached dockets carry a "feeder inferred" flag. They are not left out of event counts.
3. **Event restored.** An event is restored when 80% of its dockets are closed, measured from its first docket. The 80% is a single setting.
4. **Urban or rural class.** Hingna, Kamptee and Butibori are rural. The other 11 subdivisions are marked OPEN until the client sends a written list. No class is applied to them in the meantime.
5. **Agricultural consumers.** Category AG follows the rural standard, whatever the subdivision.
6. **August 2026 file.** Exported in UTC. Add 5 hours 30 minutes to LOGGED_AT and CLOSED_AT for that file only. The raw file is unchanged and the correction is a documented rule in the loader.

Pending confirmations:

- Point 2: the exact wording (the window runs from the first to the last docket with a feeder code, and the count of 20 uses only those dockets) is being confirmed by Mr. Iyer. The rule is not built until then.
- Point 4: written classes for the remaining 11 subdivisions, from Mr. Iyer.
- Point 6: the client is checking that every row in the August file is affected and that no other month differs. We will also verify this across all 12 files.

## 3. How each column is handled

Raw files are never edited. All handling is done by documented rules in the loader, and each rule has a reason code (section 4). Dates are parsed day-first using explicit formats, never guessed.

| Column | Handling |
|---|---|
| DOCKET_NO | Key. A number logged through two channels is one docket: keep the earliest LOGGED_AT, set the other aside (REJ_DUPLICATE_DOCKET) |
| LOGGED_AT | Parsed from four known formats (dd-mm-yyyy HH:MM, d/m/yyyy H:MM, dd/mm/yy hh:mm AM/PM, ISO yyyy-mm-ddTHH:MM:SS). August: add 5h30. A docket belongs to the month of its corrected LOGGED_AT. A date that matches no format is set aside (REJ_BAD_DATE) |
| CLOSED_AT | Blank means open. Same parsing and August correction. Earlier than LOGGED_AT or in the future: set aside. Exactly 00:00, 08:00 or 16:00 (after the August fix): flagged |
| NATURE | Standardised to the names in the targets file. TEST rows, billing and new-connection rows, and unknown names are set aside |
| SUBDIVISION | Short and long forms mapped to one name. Blank becomes "Unallocated" |
| STATUS | Standardised to upper case |
| MODE | Kept as information. Used to recognise duplicates |
| CONSUMER_NAME, CONTACT | Dropped at load. Never written to any table, log, report or screenshot |
| FEEDER | Blank on no-supply dockets is flagged and handled by the event rule (section 2, decision 2) |
| CONS_CAT | RES, COM, IND, AG. AG always follows the rural standard. Blank is flagged and the subdivision's class is used (assumption to confirm) |

A docket reopened by the consumer keeps its original logging time (business rule 9). How a reopened docket appears in the data will be checked when the files are profiled.

## 4. Row checks and reason codes

Every row of every file ends in exactly one of three outcomes: **loaded**, **loaded with a stated correction**, or **set aside with a reason code**. No row is dropped and none is silently changed. For every file, rows read = rows loaded + rows set aside. Checks run in this order: structure and date parsing, corrections, rejections.

| Code | Meaning (one line) | Outcome |
|---|---|---|
| CORR_AUG_UTC_TO_IST | August file times are in UTC, so 5h30 is added to LOGGED_AT and CLOSED_AT | Loaded with correction |
| CORR_NATURE_STANDARDISED | Several spellings of one category are mapped to the standard name in the targets file | Loaded with correction |
| CORR_STATUS_STANDARDISED | STATUS in mixed case is standardised to upper case | Loaded with correction |
| CORR_SUBDIVISION_STANDARDISED | Short and long subdivision forms are mapped to one standard name | Loaded with correction |
| CORR_SUBDIVISION_UNALLOCATED | SUBDIVISION is blank, so the docket is reported under "Unallocated" (business rule 5) | Loaded with correction |
| FLAG_FEEDER_BLANK | No-supply docket with a blank feeder code, handled by the event rule | Loaded, flagged |
| FLAG_CONS_CAT_BLANK | CONS_CAT is blank, so the subdivision's class is used | Loaded, flagged |
| FLAG_SHIFT_CHANGE_CLOSE | Closed exactly at 00:00, 08:00 or 16:00 (after the August fix), reported with and without | Loaded, flagged |
| REJ_TEST_ROW | NATURE is TEST, so the row is not a docket (business rule 6) | Set aside |
| REJ_OUT_OF_SCOPE_NATURE | Billing or new-connection complaint, excluded from every measure (business rule 4) | Set aside |
| REJ_DUPLICATE_DOCKET | Same DOCKET_NO logged through two modes, so one row is kept (business rule 7) | Set aside |
| REJ_CLOSED_BEFORE_OPENED | CLOSED_AT is earlier than LOGGED_AT, so it is set aside and not corrected | Set aside |
| REJ_CLOSED_IN_FUTURE | CLOSED_AT is later than the date the pipeline is run | Set aside |
| REJ_BAD_DATE | A date that matches none of the known formats | Set aside |
| REJ_MISSING_KEY | DOCKET_NO or LOGGED_AT is missing | Set aside |
| REJ_UNKNOWN_NATURE | Category not in the targets file after standardising | Set aside |
| REJ_UNKNOWN_SUBDIVISION | Subdivision not recognised after standardising | Set aside |
| REJ_BAD_STRUCTURE | Row has the wrong number of columns | Set aside |

Assumptions pending client confirmation: that a docket closed before it was opened is set aside entirely (and not loaded as open), and that a blank CONS_CAT uses the subdivision's class.

## 5. Tables

The pipeline reads the raw files and writes Parquet files, queried through DuckDB. SQL is documented in the repository. Loading a month replaces that month's rows inside one transaction, so loading it twice changes nothing (R2).

### Raw
- **raw_dockets**: rows as received, one per source row, with CONSUMER_NAME and CONTACT dropped at ingest. Columns: file, source_row, docket_no, logged_at_text, closed_at_text, nature, subdivision, status, mode, feeder, cons_cat.

### Rejects
- **rejects**: every set-aside row, with no personal data. Columns: file, source_row, docket_no, reason_code.

### Run log
- **run_log**: one row per load (R3). Columns: file, rows_read, rows_loaded, rows_set_aside, started_at, seconds_taken.

### Fact tables
- **fact_complaints**: one row per valid docket. Columns: docket_no (key), logged_at, closed_at, nature_key, subdivision_key, area_class (urban or rural), cons_cat, feeder_code, event_id, flags, hours_to_close, within_standard.
- **fact_events**: one row per feeder event (R15 to R17). Columns: event_id, feeder_code, subdivision_key, first_docket_at, last_docket_at, restored_at (80% closed), docket_count, has_inferred_dockets.

### Dimension tables
- **dim_nature**: time allowed per category (R18), from the targets file. Columns: nature, urban_hrs, rural_hrs.
- **dim_subdivision**: one row per subdivision (R19). Columns: subdivision_key, name, class (rural, urban or OPEN), class_status (confirmed or open). Starts with Hingna, Kamptee and Butibori as rural and confirmed. The other 11 stay OPEN.
- **dim_calendar**: Columns: date, month, week.

### Daily table
- **daily_summary**: opened, closed and open at end of day (R9). Columns: date, nature_key, subdivision_key, opened, closed, open_at_end.

### Settings
- **config**: restored_pct = 80, min_dockets_for_inferred_attach = 20.

Area class is decided per docket, and AG consumers are always rural.

## 6. Measures

Each measure is defined once, as one SQL view in the metrics folder, and reused by the dashboard, the weekly position and the monthly statement (R10). The clock runs from LOGGED_AT to CLOSED_AT, 24 hours a day (business rule 2). Every measure excludes TEST rows, duplicates, out-of-scope natures and dockets raised during a planned shutdown of their feeder (R20).

| Measure | Definition |
|---|---|
| Dockets logged, closed, open | Counts by day, nature and subdivision (R11) |
| Time to restore | Median and 90th percentile of hours from LOGGED_AT to CLOSED_AT, shown with and without dockets flagged as closed at a shift change (R12) |
| Share restored within standard | Dockets closed within the hours allowed for their nature and area class, divided by dockets received. Urban and rural shown separately (R13) |
| Open backlog and age | Dockets still open at the end of each day, in age bands of up to 1 day, 1 to 3 days, 3 to 7 days, and over 7 days (R14) |
| Events | Count of events, and restoration time from the first docket to the moment 80% of its dockets are closed (R15 to R17). Every measure can be shown by dockets and by events (R16) |
| Missed-standard list | Dockets that missed the standard, by subdivision and month (R21) |
| Weekly docket position | By subdivision: brought forward, logged, closed, pending, pending beyond the standard |
| Monthly statement | By nature: received, within standard, late, pending at month end, percentage within standard |

Percentages are shown to one decimal place, and to two in the statement (business rule 8). A month's statement is built from closure status as at the end of that month and stored, so it does not change when later months are loaded (R23).

Assumptions to confirm with the client: the age bands, the use of month-end closure status for the statement, and that pending dockets are not counted as late.

## 7. Risks and open points

| Risk or open point | Impact | Response |
|---|---|---|
| Closure time is entered in batches, so it is later than the real restoration | Restoration looks slower than it was | Flag shift-change closures, report with and without them, call closure time an upper bound, state no average lag as fact |
| Urban or rural class of 11 subdivisions not yet confirmed | Standard cannot be applied to them | Marked OPEN in dim_subdivision. No class is guessed. Waiting for Mr. Iyer's written list |
| Feeder rule wording to be confirmed by Mr. Iyer | Event counts could change | Rule is not built until confirmed. The threshold of 20 sits in the config table |
| Other months may also be in UTC | Dockets in the wrong month and wrong hours | Check all twelve files for first and last timestamps and closing-time patterns before loading |
| Planned shutdown list | R20 cannot be applied without it | Confirm it was received (due 28 November). Until then, shutdown exclusion is not applied |
| Date formats are ambiguous (day-first or month-first) | Dockets in the wrong month | Explicit formats only, with tests, and any unmatched date is set aside |
| Row totals must reconcile (36,518 rows in all) | Acceptance point 1 fails | Run log and a test for rows read = loaded + set aside, for every file |
| Personal data (names and phone numbers) | Breach of Annexure A.3 | Dropped at load, and a test that no such column exists in any output |
| Dashboard speed (2 seconds) | Fails R27 | Pre-aggregated tables in DuckDB over Parquet |
| One team member has not yet responded | Workload on the other three | Roles shared across the active members. Status reported in the Friday note |

Status of the BRD open points: 1 answered, 2 answered with wording pending, 3 answered, 4 partly answered (3 of 14 confirmed), 5 answered, 6 answered with checks pending.

## 8. Roles and plan

| Role | Owner |
|---|---|
| Loader | G Kula Theja |
| Checks | G Kula Theja |
| Warehouse (tables) | Shailendra Dande |
| Measures | Shailendra Dande |
| Dashboard and report | Sulav Singh Thakuri |

| When | Milestone |
|---|---|
| 12 to 18 Dec | Load and check the data: one month end to end, then all twelve with the run log reconciled |
| 19 to 25 Dec | Build measures and dashboard. The client's change request arrives, and we reply within two working days with what changes, the effort and the risk |
| 26 Dec to 6 Jan | Findings report, release and submission. Submissions open on 1 Jan |

Working practice: one repository, every change through a reviewed pull request, tests for every validation rule and measure, a decision log kept in the repository, and a status note to the mentor every Friday. One team member has not yet responded, so the work is planned for three active members.
