# CivicPulse Phase 1 — Dashboard & Reporting Data Contract (Stage A Developer Handover)

- **Owner (Warehouse & Measures):** Shailendra Dande (`@imtherealsd`)
- **Consumer (Dashboard & Report):** Sulav Singh Thakuri (`@sulavthakuri43`)
- **Upstream Contract Basis:** PR `#6` (`ba5a2c4` `fct_dockets` schema), `VidarbhaUrja-BRD-v1.0.pdf`, `VUVL_report_formats.pdf`, and Stage A SQL/Python layers.
- **Status:** `STAGE A — VERIFIED ON SYNTHETIC FIXTURES` *(Full 12-month real VUVL build awaits corrected PR `#6`, PR `#4`/`#5`/`#7` merges, and open client confirmations).*

---

## 1. Available DuckDB Tables & SQL Views

The production/client Stage B warehouse uses `data/warehouse/civicpulse.duckdb`, while Stage A dashboard development uses the isolated, git-ignored synthetic database `data/warehouse/civicpulse_synthetic_dev.duckdb`. Do **not** compute compliance, restoration durations, medians, P90s, or feeder events directly inside `dashboard/` callbacks. Query either the Python helpers in [`metrics/definitions.py`](../metrics/definitions.py) or these DuckDB relations directly:

| Relation | Kind | Grain | Key Columns |
| --- | --- | --- | --- |
| `fct_dockets_enriched` | Table | `1` row per in-scope `docket_no` | `docket_no` (PK), `logged_at_ts`, `closed_at_ts`, `logged_date_key`, `logged_year_month`, `nature_canonical`, `subdivision_key`, `effective_area_class`, `area_class_source`, `feeder_key`, `event_id`, `cons_cat`, `is_planned_shutdown`, `shutdown_status`, `is_shift_change_close`, `shift_change_status`, `restoration_hours`, `allowed_hours`, `is_within_standard`, `sla_evaluation_status` |
| `fct_feeder_events` | Table | `1` row per known-feeder `NO SUPPLY` cluster | `event_id` (PK), `feeder_key`, `subdivision_key`, `effective_area_class`, `first_docket_ts`, `last_docket_ts`, `event_restored_ts`, `closed_docket_count`, `docket_count`, `event_duration_hours`, `allowed_hours`, `is_within_standard`, `has_inferred_dockets`, `event_status`, `rule_status` |
| `agg_daily_docket_position` | Table | `(date_key, subdivision_key, effective_area_class, nature_canonical)` | `opened_count`, `closed_count`, `still_open_eod_count`, `open_beyond_std_eod_count`, `open_unknown_std_eod_count`, `age_0_to_1d_count`, `age_1_to_3d_count`, `age_3_to_7d_count`, `age_over_7d_count`, `avg_open_age_hours`, `max_open_age_hours`, `as_of_cutoff_ts` |
| `dim_category`, `dim_subdivision`, `dim_calendar`, `dim_feeder`, `dim_planned_shutdown`, `ops_rule_config` | Dimension / Config | Master keys & active rule flags | `dim_subdivision.class_status` (`CONFIRMED` / `ASSUMED` / `OPEN` / `UNALLOCATED`); `ops_rule_config.rule_status` (`CONFIRMED` / `PROVISIONAL` / `BLOCKED`) |
| `vw_docket_kpi_summary` | View | `(effective_area_class, shift_change_variant)` | `ALL_EVALUATED` vs `EXCLUDING_SHIFT_CHANGE`: `volume_received`, `eligible_received_count`, `evaluated_closed_count`, `open_pending_evaluated_count`, `within_std_count`, `late_count`, `unknown_eligibility_count`, `excluded_shutdown_count`, `pct_within_std_of_received`, `pct_within_std_of_closed`, `median_restoration_hours`, `p90_restoration_hours` |
| `vw_subdivision_performance` | View | `(subdivision_key, effective_area_class)` | `volume_received`, `eligible_received_count`, `evaluated_closed_count`, `open_pending_evaluated_count`, `open_pending_count`, `within_std_count`, `late_count`, `unknown_eligibility_count`, `excluded_shutdown_count`, `pct_within_std_of_received`, `pct_within_std_of_closed`, `median_restoration_hours`, `p90_restoration_hours` |
| `vw_weekly_docket_position` | View | `(week_ending_date, subdivision_key)` | `week_start_date`, `week_ending_date`, `effective_week_end_date`, `effective_reporting_cutoff_ts`, `is_partial_week`, `as_of_cutoff_ts`, `brought_fwd`, `logged`, `closed`, `pending`, `beyond_std`, `unknown_std_pending`, `feeder_event_count` (`VUVL_report_formats.pdf` p. 1) |
| `vw_sop_monthly_statement` / `vw_sop_monthly_by_subdivision` | Views | Month × Nature (× Subdivision) | `total_logged_in_scope`, `received`, `eligible_received_count`, `evaluated_closed_count`, `within_std`, `late`, `pending`, `unknown_eligibility`, `excluded_shutdown`, `pct_within_std` (2 decimals, invariant month-end cut-off per `R23`) |
| `vw_feeder_event_kpis` | View | `(subdivision_key, effective_area_class)` | `event_count`, `linked_docket_count`, `eligible_event_count`, `unknown_eligibility_event_count`, `evaluated_restored_event_count`, `restored_event_count`, `open_partial_event_count`, `pct_events_within_std`, `pct_restored_events_within_std`, `median_event_duration_hours`, `p90_event_duration_hours` |
| `vw_missed_standard_dockets` | View | `1` row per missed-SLA closed docket | PII-free compensation audit list (`R21`): `docket_no`, `logged_year_month`, `subdivision_key`, `restoration_hours`, `allowed_hours`, `hours_beyond_standard` |

---

## 2. Centralized Python Functions (`metrics.definitions`)

All functions accept a `duckdb.DuckDBPyConnection` (read-only recommended for Streamlit):

- `compute_docket_kpis(conn, filters=QueryFilter(...))` → Returns dict with `volume_received`, `eligible_received_count`, `total_closed_count`, `open_pending_count`, `open_pending_evaluated_count`, `evaluated_closed_count`, `unknown_eligibility_count`, `excluded_shutdown_count`, `provisional_shutdown_unchecked_count`, `shift_change_close_count`, `unverified_timestamp_close_count`, `within_std_count`, `late_count`, `pct_within_std_of_received` (`1` decimal), `pct_within_std_of_closed` (`1` decimal), `median_restoration_hours` (`2` decimals), `p90_restoration_hours` (`2` decimals).
- `compute_urban_rural_comparison(conn, filters=...)` → Urban vs Rural vs `OPEN` vs `UNALLOCATED` breakdown with full denominator columns (`eligible_received_count`, `evaluated_closed_count`, `open_pending_evaluated_count`, `unknown_eligibility_count`, `excluded_shutdown_count`, `pct_within_std_of_received`, `pct_within_std_of_closed`).
- `compute_subdivision_ranking(conn, filters=...)` → Subdivision leaderboard ordered ascending by `pct_within_std_of_received`, exposing explicit denominators matching `vw_subdivision_performance`.
- `compute_daily_backlog_trend(conn, start_date=None, end_date=None, subdivisions=None, natures=None, area_classes=None, filters=None)` → Daily flow + EOD backlog + backlog age bands (`0–1d`, `1–3d`, `3–7d`, `>7d`), supporting `effective_area_class` filtering (including `AG_OVERRIDE -> RURAL`) and `QueryFilter` without double counting.
- `compute_weekly_docket_position(conn, week_ending_date=None, subdivision_key=None)` → Directly backs `VUVL_report_formats.pdf` p. 1, exposing `effective_week_end_date`, `effective_reporting_cutoff_ts`, `is_partial_week`, and `as_of_cutoff_ts` for partial weeks.
- `compute_sop_monthly_statement(conn, month=None, by_subdivision=False)` → Directly backs `VUVL_report_formats.pdf` p. 2 (`2` decimal `% within std.`).
- `compute_feeder_event_summary(conn, subdivision_key=None, effective_area_class=None)` → Feeder-fault event summary (`R16`), exposing `eligible_event_count`, `unknown_eligibility_event_count`, and `evaluated_restored_event_count`.
- `compute_missed_standard_list(conn, month=None, subdivision_key=None)` → PII-free breached dockets (`R21`).

### 2.1 SLA Percentage Denominators & Reconciliation

Every aggregate SLA table and KPI dictionary follows explicit non-overlapping denominator accounting (`volume_received` never silently absorbs unknown or excluded records into compliance percentages):

- `volume_received = eligible_received_count + unknown_eligibility_count + excluded_shutdown_count`
- `eligible_received_count = evaluated_closed_count + open_pending_evaluated_count`
- `evaluated_closed_count = within_std_count + late_count`
- **`pct_within_std_of_received`** (`1` decimal): `100.0 * within_std_count / NULLIF(eligible_received_count, 0)` — matches client VUVL `within_std / received` semantics while isolating `unknown_eligibility_count` (`OPEN`/`UNALLOCATED`) and `excluded_shutdown_count` (`R20`).
- **`pct_within_std_of_closed`** (`1` decimal): `100.0 * within_std_count / NULLIF(evaluated_closed_count, 0)` — closed-only compliance share.
- **Monthly SoP Statement (`pct_within_std`, `2` decimals):** `100.0 * within_std / NULLIF(received, 0)`, where `received` equals `eligible_received_count = within_std + late + pending` (`total_logged_in_scope = received + unknown_eligibility + excluded_shutdown`).
- **Feeder Events:** `pct_events_within_std` uses `eligible_event_count` (known area class, including `OPEN_PARTIAL`), while `pct_restored_events_within_std` uses `evaluated_restored_event_count`.

### 2.2 Supported `QueryFilter` Dimensions
- `start_date`, `end_date` (`YYYY-MM-DD` / `date`, inclusive on `logged_date_key`)
- `subdivisions` (`Sequence[str]`, e.g. `["HINGNA", "BUTIBORI", "UNALLOCATED"]`)
- `natures` (`Sequence[str]`, e.g. `["NO SUPPLY", "VOLTAGE"]`)
- `area_classes` (`Sequence[str]`, e.g. `["URBAN", "RURAL", "OPEN", "UNALLOCATED"]`)
- `shift_change_mode` (`"ALL_EVALUATED"` | `"EXCLUDING_SHIFT_CHANGE"`)
- `require_confirmed_shutdown_check` (`bool`, default `False` until planned shutdown list arrives)

---

## 3. Synthetic Development Database Setup & Query Examples

Generate the isolated, git-ignored synthetic DuckDB development database locally:

```bash
# 1. Synthetic-development mode (writes data/warehouse/civicpulse_synthetic_dev.duckdb with dev URBAN overrides)
python -m pipeline.synthetic_dev_db

# Refresh an existing verified synthetic DB safely via temporary-file swap
python -m pipeline.synthetic_dev_db --overwrite

# 2. Standalone warehouse CLI on a SEPARATE prepared DuckDB containing upstream `fct_dockets`
#    (do NOT point --db at civicpulse_synthetic_dev.duckdb; pass --timestamps-verified ONLY when timestamps are verified)
python -m pipeline.warehouse --db <separate_prepared_duckdb_path> --cutoff "2026-07-31 23:59:59"
```

- **Mode distinction (expected counts differ cleanly):**
  - **Synthetic-development mode (`pipeline.synthetic_dev_db`):** Explicitly sets dev-only provisional assumptions (`three_rural_assumed_only` + `BUTIBORI/HINGNA/KAMPTEE = RURAL`, `DHARAMPETH/SADAR = URBAN`) and verified synthetic timestamps (`19` evaluated closed, `3` unknown eligibility, `25` eligible received, `13` within standard = `52.0%`).
  - **Strict `confirmed_only` mode (`pipeline.warehouse --db <separate_db>`):** Keeps all `14` unconfirmed subdivisions `OPEN` (`AG` rural override preserved) — producing `2` evaluated closed (`AG` only) and `26` unknown eligibility on the same `28` synthetic rows, with `is_shift_change_close = NULL` (`UNVERIFIED_TIMESTAMPS`) unless `--timestamps-verified` is supplied.
  - **Assumed R19 scenario modes (`--classification-scenario three_rural_assumed_only | scenario_a_six_rural | scenario_b_three_rural`):** Tag assumed subdivisions `ASSUMED` / `SUBDIVISION_ASSUMED` and mark `r19_classification_scenario` `PROVISIONAL`.
- **Standalone CLI write behavior & prerequisites (`pipeline.warehouse`):** Requires an existing non-synthetic DuckDB containing a valid 14-column `fct_dockets` table; atomically drops and rebuilds only the `9` downstream warehouse tables and `7` views inside `BEGIN TRANSACTION ... COMMIT` (rolling back on error, preserving `fct_dockets` and ingestion logs, and refusing synthetic-dev DB targets).
- **Default dev output path (git-ignored):** `data/warehouse/civicpulse_synthetic_dev.duckdb`
- **Optional synthetic flags:** `--output <path>`, `--cutoff "YYYY-MM-DD HH:MM:SS"` (default `2026-07-31 23:59:59`), and `--overwrite` (required to replace an already-existing verified synthetic database).
- **Safety guard:** `pipeline.synthetic_dev_db` refuses reserved production paths (such as `data/warehouse/civicpulse.duckdb` or any `civicpulse.duckdb` filename) even with `--overwrite`, refuses any existing file not positively identified as a CivicPulse synthetic dev DB, and never blindly deletes existing DB or WAL files on failure.
- **Dataset contents:** `28` wholly synthetic dockets (`SYN-DEV-0001` through `SYN-DEV-0028`) across `2026-03`–`2026-07`, `8` feeder events, `207` daily docket rows across `(date_key, subdivision_key, effective_area_class, nature_canonical)`, all `6` canonical categories, `OPEN`/`CLOSED`/`IN PROGRESS` states, `AG` consumer overrides (`AG_OVERRIDE`), `6` shift-change closures (`00:00`/`08:00`/`16:00`), all `4` backlog age bands, and `NULL` planned-shutdown status (`UNKNOWN_SHUTDOWN_LIST_MISSING`).
- **Provisional dev-only overrides:** `pipeline/synthetic_dev_db.py` explicitly sets `classification_scenario="three_rural_assumed_only"` and `SYNTHETIC_DEV_SUBDIVISION_OVERRIDES` (`BUTIBORI/HINGNA/KAMPTEE = RURAL`, `DHARAMPETH/SADAR = URBAN`) solely so the dashboard UI can exercise `URBAN` vs `RURAL` vs `OPEN` filters and `28 / 7 / 52.0%` benchmarks safely before client confirmation arrives. Do not treat any of those subdivision classifications as client-confirmed.

```python
import duckdb
from metrics.definitions import (
    QueryFilter,
    compute_daily_backlog_trend,
    compute_docket_kpis,
    compute_feeder_event_summary,
    compute_missed_standard_list,
    compute_sop_monthly_statement,
    compute_subdivision_ranking,
    compute_urban_rural_comparison,
    compute_weekly_docket_position,
)

conn = duckdb.connect("data/warehouse/civicpulse_synthetic_dev.duckdb", read_only=True)

# 1. KPI summary cards (All evaluated vs excluding 00:00 / 08:00 / 16:00 batch closures)
kpi_all = compute_docket_kpis(conn)
kpi_no_sc = compute_docket_kpis(conn, QueryFilter(shift_change_mode="EXCLUDING_SHIFT_CHANGE"))

# 2. Date range + category + area filters
rural_no_supply = compute_docket_kpis(
    conn,
    QueryFilter(
        start_date="2026-04-01",
        end_date="2026-06-30",
        natures=["NO SUPPLY"],
        area_classes=["RURAL"],
        shift_change_mode="EXCLUDING_SHIFT_CHANGE",
    ),
)

# 3. Urban vs Rural comparison & subdivision ranking (keeps OPEN / UNALLOCATED explicit)
area_df = compute_urban_rural_comparison(conn)
ranking_df = compute_subdivision_ranking(conn)

# 4. Daily backlog trend with effective area-class filtering (includes AG rural overrides without double counting)
rural_trend_df = compute_daily_backlog_trend(
    conn,
    start_date="2026-07-01",
    end_date="2026-07-31",
    area_classes=["RURAL"],
)

# 5. Weekly stock-flow table (week_ending_date 2026-08-02 is flagged is_partial_week=True at cutoff 2026-07-31 23:59:59)
weekly_df = compute_weekly_docket_position(conn, week_ending_date="2026-08-02")

# 6. Monthly SoP statement (month-end freeze), feeder events, and missed-standard audit rows
apr_sop_df = compute_sop_monthly_statement(conn, month="2026-04")
feeder_df = compute_feeder_event_summary(conn)
missed_df = compute_missed_standard_list(conn)
```

```sql
-- 7. Pure SQL reproduction check (AC-03) with explicit SLA denominators
SELECT
    subdivision_key,
    effective_area_class,
    volume_received,
    eligible_received_count,
    evaluated_closed_count,
    within_std_count,
    unknown_eligibility_count,
    excluded_shutdown_count,
    pct_within_std_of_received,
    pct_within_std_of_closed
FROM vw_subdivision_performance
ORDER BY pct_within_std_of_received ASC NULLS LAST;
```

---

## 4. Known Dependencies, Provisional Behaviour & Integration Notes

1. **`OPEN` Subdivisions (No Written Client List Yet):** Under strict `confirmed_only`, all `14` subdivisions remain `effective_area_class = 'OPEN'` (`class_status = 'OPEN'`, `allowed_hours = NULL`, `sla_evaluation_status = 'UNKNOWN_AREA_CLASS'`) for non-`AG` dockets. When explicit provisional assumptions (`three_rural_assumed_only`, `scenario_a_six_rural`, `scenario_b_three_rural`) are selected, assumed subdivisions carry `class_status = 'ASSUMED'` and `area_class_source = 'SUBDIVISION_ASSUMED'`. Display `"Unclassified / Pending Client List"` for `OPEN` rather than guessing.
2. **Planned Shutdown List Missing (`R20`):** `is_planned_shutdown` is `NULL` (`EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED`) whenever `dim_planned_shutdown` is empty. Surface a provisional banner in the UI until the client shutdown schedule is loaded.
3. **Shift-Change Flag Guard:** `is_shift_change_close` remains `NULL` (`UNVERIFIED_TIMESTAMPS`) unless `timestamps_normalized_verified = TRUE` (pending PR `#6` August 2026 `+05:30` UTC→IST fix).
4. **Provisional Feeder Rules (`Open Points 2 & 3`):** Known-feeder clustering uses `30` min and `80%` closure threshold; blank-feeder attachment (`>= 20` dockets) is **disabled (`has_inferred_dockets = FALSE`)** until Mr. Iyer confirms exact wording.
5. **Backlog Age Bands & Month-End Freeze (`R23`):** `0–1d`, `1–3d`, `3–7d`, `>7d` bands are provisional per `PR #5` §6. Monthly SoP statements use `month_end_ts` freeze semantics so later closures do not alter closed monthly statements.
6. **Pending Week 3 Change Request:** No change-request specification is available locally (`AWAITING_RETRIEVAL_FROM_LOGICVEDA`). Schema/UI must avoid hardcoding unconfirmed regulatory assumptions.
7. **PII Guarantee:** Every warehouse table and SQL view contains zero `CONSUMER_NAME` or `CONTACT` fields (`docket_no` only). Still keep DuckDB/Parquet data outside public Git and confirm public Streamlit deployment data policy with mentor/client.
