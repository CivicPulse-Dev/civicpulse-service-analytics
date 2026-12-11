# Proposed Analytical Metric Definitions (PROPOSED)

> **Status:** `PROPOSED — Pending client clarification and Week 3 agreement (BRD R10).`  
> Every measure will be defined once in `metrics/` and backed by documented SQL views in `sql/views/`.

## 1. Scope & Denominator Baseline

- **Included population:** Deduplicated `fct_dockets` rows excluding `TEST` (BRD 11.6), `BILLING`, and `NEW CONNECTION` (BRD 11.4), and excluding rows quarantined for structural/logical errors.
- **Month attribution:** Assigned by `LOGGED_AT` calendar month (BRD 11.1).
- **Clock basis:** 24 hours/day, 7 days/week starting at `LOGGED_AT` (BRD 11.2).
- **Planned shutdown exclusion (R20):** Dockets logged during a confirmed planned feeder shutdown window are flagged (`is_planned_shutdown = TRUE`) and excluded from restoration compliance denominators (blocked until client supplies shutdown list).
- **Precision (BRD 11.8):** Dashboard percentages formatted to **1 decimal place**; Monthly SoP statement percentages formatted to **2 decimal places** (e.g., `84.60`, `72.51` in `VUVL_report_formats.pdf` p. 2).
- **Target vs. Measured Caveat (`CP-P1-SDD-001` §7.2):** The `<= 2s` dashboard filter latency requirement (`R27`) is an unmeasured design target until Week 3 benchmarks execute, and all unresolved business rules (`Q1`–`Q13`) remain explicit, configurable, and unapproved.

## 2. Restoration Standards (`VUVL_dockets_targets.csv`)

| Canonical Nature | Urban Target (Hours) | Rural Target (Hours) |
| --- | --- | --- |
| `NO SUPPLY` | 4 | 24 |
| `LINE SNAPPED` | 6 | 24 |
| `TRANSFORMER` | 24 | 48 |
| `VOLTAGE` | 240 | 240 |
| `METER` | 168 | 360 |
| `STREET LIGHT` | 72 | 168 |

*Dependency:* Mixed subdivisions (`Open Point 4`) and agricultural consumers in urban/mixed subdivisions (`Open Point 5`) require client confirmation before finalizing target lookup per docket.

## 3. Core Measures Catalog (BRD R11–R17, Section 9)

| Metric ID | Measure Name | Proposed Definition / Formula | Granularity | Open Dependencies |
| --- | --- | --- | --- | --- |
| `M-01` | Docket Volume (Logged / Received) | `COUNT(DISTINCT docket_no)` logged in period | Day / Week / Month x Nature x Subdivision | Duplicate resolution (`Q7`) |
| `M-02` | Dockets Closed | `COUNT(DISTINCT docket_no)` closed in period (with `status = CLOSED`) | Day / Week / Month x Subdivision | `Q1` (closure vs restoration time) |
| `M-03` | Median Time to Restore (hrs) | `MEDIAN((closed_at_ts - logged_at_ts) in hours)` for closed in-scope dockets | Urban vs Rural x Subdivision x Nature | `Q1`, `Q11` (Aug 2026 shift) |
| `M-04` | 90th Percentile Time to Restore (hrs) | `PERCENTILE_CONT(0.90)` of restoration hours for closed in-scope dockets | Urban vs Rural x Subdivision x Nature | `Q1`, `Q11` |
| `M-05` | Open Backlog (EOD / Pending) | Count of in-scope dockets logged `<= EOD` and not closed by `EOD` | Daily EOD (`agg_daily_docket_position`) | `Q8` (month-end cutoff) |
| `M-06` | Open Backlog Age & Pending Beyond Std | Hours elapsed from `logged_at_ts` to `reference_eod_ts`; count exceeding `allowed_hours` | Daily EOD / Weekly position | `Q4`, `Q5` |
| `M-07` | Share Restored Within Standard (%) | `within_std_count / compliance_denominator * 100` (check whether denominator is `Received` per `VUVL_report_formats.pdf` p. 2!) | Urban vs Rural x Subdivision x Nature | **Verify denominator in `VUVL_report_formats.pdf`** (`Q9`) |
| `M-08` | Feeder-Fault Event Count (R15) | Clusters of `NO SUPPLY` dockets on same non-blank `FEEDER` within 30 minutes | Feeder x Subdivision x Day/Week/Month | `Q2` (blank feeders on ~49% rows) |
| `M-09` | Event Time to Restore (R17) | Elapsed hours from event's first docket to when "most" dockets are closed | Feeder event | `Q3` (definition of "most") |

*Note on `M-07` (`VUVL_report_formats.pdf` p. 2 check):* In the supplied Monthly Statement sample (`No supply (individual)`: `Received = 9,412`, `Within std. = 7,963`, `Late = 1,301`, `Pending = 148`, `% within std. = 84.60`), note that `7963 + 1301 + 148 = 9412`, and `7963 / 9412 = 84.6048% ≈ 84.60%` (whereas `7963 / (7963 + 1301) = 85.96%`). Similarly for Voltage: `802 + 266 + 38 = 1106`, and `802 / 1106 = 72.5136% ≈ 72.51%`. Therefore the client's existing Monthly Statement divides `Within std.` by **`Received`** (counting still-pending dockets as not-yet-within-standard), NOT by closed dockets only! This critical observation is flagged in `CLIENT_QUESTIONS.md` (`Q9`) for explicit confirmation.
