# Metrics (`metrics/`)

Centralized, single-definition analytical calculations for CivicPulse Phase 1 (`metrics/definitions.py`, re-exported via `metrics/__init__.py`) ensuring consistent KPIs across SQL views, audits, and the Streamlit dashboard (BRD `R10`–`R17`).

## Exported Registry & Functions

- **Registry & Filter Dataclass:** `METRIC_REGISTRY` (`MetricDefinition`), `QueryFilter` (`start_date`, `end_date`, `subdivisions`, `natures`, `area_classes`, `shift_change_mode`, `require_confirmed_shutdown_check`).
- **Core Metric Functions:**
  - `compute_docket_kpis(conn, filters)` — Volume, open/closed counts, eligible received, evaluated closed, unknown eligibility, excluded shutdowns, shift-change counts, within-standard/late counts, `% within standard`, median & P90 restoration hours.
  - `compute_subdivision_ranking(conn, filters)` — Subdivision performance sorted lowest within-standard (%) first with deterministic tie-breaking.
  - `compute_daily_backlog_trend(conn, start_date, end_date, subdivisions, natures, ...)` — Daily opened, closed, and end-of-day backlog counts from `agg_daily_docket_position` (supporting effective area-class filtering without double counting).
  - `compute_weekly_docket_position(conn, ...)` — Weekly stock-flow position backed by `vw_weekly_docket_position`.
  - `compute_sop_monthly_statement(conn, month)` — Monthly SoP compliance statement backed by `vw_sop_monthly_statement`.
  - `compute_urban_rural_comparison(conn, filters)` — Area-class restoration comparison.
  - `compute_feeder_event_summary(conn, ...)` — Feeder-fault event KPIs backed by `vw_feeder_event_kpis`.
  - `compute_missed_standard_list(conn, ...)` — PII-free missed-standard dockets backed by `vw_missed_standard_dockets` (BRD `R21`).

## Metric Registry (`M-01`–`M-09`)

| ID | Measure |
| --- | --- |
| `M-01` | Complaint Volume (Received) |
| `M-02` | Open and Closed Docket Counts |
| `M-03` | Median Time to Restore |
| `M-04` | 90th Percentile Time to Restore |
| `M-05` | Open Backlog (EOD) |
| `M-06` | Open Backlog Age & Pending Beyond Standard |
| `M-07` | Share Closed Within Allowed Restoration Time |
| `M-08` | Feeder-Fault Event Count & Restoration Duration |
| `M-09` | Shift-Change Batch Closure Sensitivity Split |

## Denominator & Assumption Safeguards

- **Explicit SLA denominators:** Exposes `eligible_received_count`, `evaluated_closed_count`, `unknown_eligibility_count`, and `excluded_shutdown_count` alongside both `pct_within_std_of_received` and `pct_within_std_of_closed`. Zero denominators safely return `None`.
- **Unknown eligibility != breach:** Dockets with `OPEN` / `UNALLOCATED` subdivision classifications or missing targets stay categorized as `UNKNOWN_*` rather than being marked late.
- **Provisional business rules:** Urban/rural assignments (`R19`), planned shutdown exclusions (`R20`), and backlog age bands remain configurable/explicitly tagged until client confirmation.

See [METRIC_DEFINITIONS.md](../docs/design/METRIC_DEFINITIONS.md) and [DASHBOARD_DATA_CONTRACT.md](../docs/DASHBOARD_DATA_CONTRACT.md) for detailed formulas and SQL parity contracts.
