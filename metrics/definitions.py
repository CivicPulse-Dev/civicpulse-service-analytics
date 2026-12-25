"""Single authoritative analytical measures registry and DuckDB query layer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal, Sequence

import duckdb
import pandas as pd

ShiftChangeMode = Literal["ALL_EVALUATED", "EXCLUDING_SHIFT_CHANGE"]


@dataclass(frozen=True)
class MetricDefinition:
    """Formal specification for a centralized CivicPulse Phase 1 measure."""

    metric_id: str
    name: str
    numerator: str
    denominator: str
    eligibility: str
    null_handling: str
    unit: str
    rounding_policy: str
    confirmation_status: Literal["CONFIRMED", "PROVISIONAL", "CONDITIONAL"]
    source_relation: str


METRIC_REGISTRY: dict[str, MetricDefinition] = {
    "M-01": MetricDefinition(
        metric_id="M-01",
        name="Complaint Volume (Received)",
        numerator="COUNT(DISTINCT docket_no) logged within [start_date, end_date] up to as_of_cutoff_ts",
        denominator="N/A (count)",
        eligibility="In-scope deduplicated dockets in fct_dockets_enriched (TEST, BILLING, NEW CONNECTION excluded upstream)",
        null_handling="Returns 0 when filtered slice is empty",
        unit="dockets",
        rounding_policy="Integer",
        confirmation_status="CONFIRMED",
        source_relation="fct_dockets_enriched / vw_docket_kpi_summary",
    ),
    "M-02": MetricDefinition(
        metric_id="M-02",
        name="Open and Closed Docket Counts",
        numerator="Count with closed_at_ts IS NULL (open at cutoff) vs closed_at_ts IS NOT NULL (closed at cutoff)",
        denominator="N/A (counts)",
        eligibility="In-scope deduplicated dockets logged <= as_of_cutoff_ts",
        null_handling="Returns 0 when empty",
        unit="dockets",
        rounding_policy="Integer",
        confirmation_status="CONFIRMED",
        source_relation="fct_dockets_enriched / agg_daily_docket_position",
    ),
    "M-03": MetricDefinition(
        metric_id="M-03",
        name="Median Time to Restore",
        numerator="MEDIAN(restoration_hours) = MEDIAN(EPOCH(closed_at_ts - logged_at_ts) / 3600.0)",
        denominator="N/A (quantile)",
        eligibility="Closed dockets excluding confirmed planned shutdowns (optional shift-change exclusion variant)",
        null_handling="Returns None when no closed non-shutdown dockets exist",
        unit="hours",
        rounding_policy="2 decimal places",
        confirmation_status="CONDITIONAL",
        source_relation="fct_dockets_enriched / vw_docket_kpi_summary",
    ),
    "M-04": MetricDefinition(
        metric_id="M-04",
        name="90th Percentile Time to Restore",
        numerator="QUANTILE_CONT(restoration_hours, 0.90)",
        denominator="N/A (quantile)",
        eligibility="Closed dockets excluding confirmed planned shutdowns (optional shift-change exclusion variant)",
        null_handling="Returns None when no closed non-shutdown dockets exist",
        unit="hours",
        rounding_policy="2 decimal places",
        confirmation_status="CONDITIONAL",
        source_relation="fct_dockets_enriched / vw_docket_kpi_summary",
    ),
    "M-05": MetricDefinition(
        metric_id="M-05",
        name="Open Backlog (EOD)",
        numerator="Count where logged_at_ts <= EOD AND (closed_at_ts IS NULL OR closed_at_ts > EOD)",
        denominator="N/A (point-in-time stock)",
        eligibility="All in-scope dockets logged by calendar EOD <= as_of_cutoff_ts",
        null_handling="Returns 0 on days with zero open backlog",
        unit="dockets",
        rounding_policy="Integer",
        confirmation_status="CONFIRMED",
        source_relation="agg_daily_docket_position",
    ),
    "M-06": MetricDefinition(
        metric_id="M-06",
        name="Open Backlog Age & Pending Beyond Standard",
        numerator="Elapsed hours (EPOCH(EOD - logged_at_ts) / 3600.0); bucket counts (0-1d, 1-3d, 3-7d, >7d) & > allowed_hours",
        denominator="N/A (age stats and counts)",
        eligibility="EOD open backlog; beyond-standard evaluates only non-shutdown rows with known allowed_hours",
        null_handling="avg_open_age_hours / max_open_age_hours return None when backlog=0; unknown standards isolated in open_unknown_std_eod_count",
        unit="hours / dockets",
        rounding_policy="Hours to 2 decimal places; counts as integers",
        confirmation_status="PROVISIONAL",
        source_relation="agg_daily_docket_position",
    ),
    "M-07": MetricDefinition(
        metric_id="M-07",
        name="Share Closed Within Allowed Restoration Time",
        numerator="100.0 * within_std_count",
        denominator=(
            "pct_within_std_of_received uses eligible_received_count "
            "(non-shutdown & known allowed_hours = within_std_count + late_count + open_pending_evaluated_count); "
            "pct_within_std_of_closed uses evaluated_closed_count (= within_std_count + late_count); "
            "Monthly Statement pct_within_std uses received (= eligible_received_count = within_std + late + pending)"
        ),
        eligibility=(
            "Excludes confirmed planned shutdowns (excluded_shutdown_count) and OPEN/UNALLOCATED area classes "
            "or missing standards (unknown_eligibility_count); reconciles: "
            "volume_received = eligible_received_count + unknown_eligibility_count + excluded_shutdown_count"
        ),
        null_handling="NULLIF(denominator, 0) returns None when eligible denominator is 0",
        unit="percent (%)",
        rounding_policy="1 decimal place for dashboard (BRD 11.8); 2 decimal places for Monthly SoP Statement (VUVL_report_formats.pdf p. 2)",
        confirmation_status="CONDITIONAL",
        source_relation="fct_dockets_enriched / vw_docket_kpi_summary / vw_subdivision_performance / vw_sop_monthly_statement",
    ),
    "M-08": MetricDefinition(
        metric_id="M-08",
        name="Feeder-Fault Event Count & Restoration Duration",
        numerator="COUNT(event_id); duration EPOCH(event_restored_ts - first_docket_ts) / 3600.0 at CEIL(0.80 * docket_count) closed",
        denominator=(
            "pct_events_within_std uses eligible_event_count (known allowed_hours, including open_partial events); "
            "pct_restored_events_within_std uses evaluated_restored_event_count (restored with known allowed_hours); "
            "unknown_eligibility_event_count tracks OPEN/UNALLOCATED events"
        ),
        eligibility="Non-UNKNOWN FEEDER NO SUPPLY dockets grouped by 30-min inter-arrival gap; excludes planned shutdowns; blank-feeder inference disabled",
        null_handling="Open/partial events (<80% closed) retain event_restored_ts = NULL and are omitted from duration quantiles",
        unit="events / hours / percent (%)",
        rounding_policy="Hours to 2 decimals; percentages to 1 decimal",
        confirmation_status="PROVISIONAL",
        source_relation="fct_feeder_events / vw_feeder_event_kpis",
    ),
    "M-09": MetricDefinition(
        metric_id="M-09",
        name="Shift-Change Batch Closure Sensitivity Split",
        numerator="Recomputes M-03, M-04, and M-07 under ALL_EVALUATED vs EXCLUDING_SHIFT_CHANGE (closed at 00:00, 08:00, 16:00)",
        denominator="Respects active shift-change filter",
        eligibility="Evaluates shift-change only when timestamps_normalized_verified = TRUE in ops_rule_config",
        null_handling="When unverified upstream timestamps exist, is_shift_change_close stays NULL (not treated as TRUE or FALSE mismatch)",
        unit="hours / percent (%) / dockets",
        rounding_policy="Same as M-03, M-04, M-07",
        confirmation_status="CONFIRMED",
        source_relation="vw_docket_kpi_summary / fct_dockets_enriched",
    ),
}


@dataclass(frozen=True)
class QueryFilter:
    """Standard filter dimensions exposed cleanly to downstream dashboard/report consumers."""

    start_date: date | str | None = None
    end_date: date | str | None = None
    subdivisions: Sequence[str] | None = None
    natures: Sequence[str] | None = None
    area_classes: Sequence[str] | None = None
    shift_change_mode: ShiftChangeMode = "ALL_EVALUATED"
    require_confirmed_shutdown_check: bool = False


def _build_where_clause(
    filters: QueryFilter,
    alias: str = "f",
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    prefix = f"{alias}." if alias else ""

    if filters.start_date is not None:
        clauses.append(f"{prefix}logged_date_key >= CAST(? AS DATE)")
        params.append(str(filters.start_date))
    if filters.end_date is not None:
        clauses.append(f"{prefix}logged_date_key <= CAST(? AS DATE)")
        params.append(str(filters.end_date))
    if filters.subdivisions:
        norms = [s.strip().upper() for s in filters.subdivisions if s.strip()]
        if norms:
            placeholders = ", ".join("?" for _ in norms)
            clauses.append(f"{prefix}subdivision_key IN ({placeholders})")
            params.extend(norms)
    if filters.natures:
        norms = [n.strip().upper() for n in filters.natures if n.strip()]
        if norms:
            placeholders = ", ".join("?" for _ in norms)
            clauses.append(f"{prefix}nature_canonical IN ({placeholders})")
            params.extend(norms)
    if filters.area_classes:
        norms = [a.strip().upper() for a in filters.area_classes if a.strip()]
        if norms:
            placeholders = ", ".join("?" for _ in norms)
            clauses.append(f"{prefix}effective_area_class IN ({placeholders})")
            params.extend(norms)

    if filters.shift_change_mode == "EXCLUDING_SHIFT_CHANGE":
        clauses.append(f"COALESCE({prefix}is_shift_change_close, FALSE) = FALSE")
    elif filters.shift_change_mode != "ALL_EVALUATED":
        raise ValueError(f"Unsupported shift_change_mode: {filters.shift_change_mode!r}")

    if filters.require_confirmed_shutdown_check:
        clauses.append(f"{prefix}is_planned_shutdown IS NOT NULL")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _round_or_none(val: object, digits: int) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    return round(float(val), digits)


def compute_docket_kpis(
    conn: duckdb.DuckDBPyConnection,
    filters: QueryFilter | None = None,
) -> dict[str, object]:
    """Compute centralized docket KPIs from `fct_dockets_enriched`."""
    active_filters = filters or QueryFilter()
    where_sql, params = _build_where_clause(active_filters, alias="f")

    row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS volume_received,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_received_count,
            SUM(CASE WHEN f.closed_at_ts IS NOT NULL THEN 1 ELSE 0 END) AS total_closed_count,
            SUM(CASE WHEN f.closed_at_ts IS NULL AND COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN 1 ELSE 0 END) AS open_pending_count,
            SUM(CASE WHEN f.closed_at_ts IS NULL AND COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS open_pending_evaluated_count,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.closed_at_ts IS NOT NULL AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_closed_count,
            SUM(CASE WHEN f.sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unknown_eligibility_count,
            SUM(CASE WHEN f.sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown_count,
            SUM(CASE WHEN f.sla_evaluation_status = 'EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED' THEN 1 ELSE 0 END) AS provisional_shutdown_unchecked_count,
            SUM(CASE WHEN f.is_shift_change_close IS TRUE THEN 1 ELSE 0 END) AS shift_change_close_count,
            SUM(CASE WHEN f.shift_change_status = 'UNVERIFIED_TIMESTAMPS' THEN 1 ELSE 0 END) AS unverified_timestamp_close_count,
            SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_count,
            SUM(CASE WHEN f.is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_count,
            100.0 * SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END), 0) AS pct_within_std_of_received,
            100.0 * SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN f.is_within_standard IS NOT NULL THEN 1 ELSE 0 END), 0) AS pct_within_std_of_closed,
            MEDIAN(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN f.restoration_hours END) AS median_restoration_hours,
            QUANTILE_CONT(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN f.restoration_hours END, 0.90) AS p90_restoration_hours
        FROM fct_dockets_enriched AS f
        {where_sql}
        """,
        params,
    ).fetchone()

    return {
        "shift_change_mode": active_filters.shift_change_mode,
        "volume_received": int(row[0] or 0),
        "eligible_received_count": int(row[1] or 0),
        "total_closed_count": int(row[2] or 0),
        "open_pending_count": int(row[3] or 0),
        "open_pending_evaluated_count": int(row[4] or 0),
        "evaluated_closed_count": int(row[5] or 0),
        "unknown_eligibility_count": int(row[6] or 0),
        "excluded_shutdown_count": int(row[7] or 0),
        "provisional_shutdown_unchecked_count": int(row[8] or 0),
        "shift_change_close_count": int(row[9] or 0),
        "unverified_timestamp_close_count": int(row[10] or 0),
        "within_std_count": int(row[11] or 0),
        "late_count": int(row[12] or 0),
        "pct_within_std_of_received": _round_or_none(row[13], 1),
        "pct_within_std_of_closed": _round_or_none(row[14], 1),
        "median_restoration_hours": _round_or_none(row[15], 2),
        "p90_restoration_hours": _round_or_none(row[16], 2),
    }


def compute_urban_rural_comparison(
    conn: duckdb.DuckDBPyConnection,
    filters: QueryFilter | None = None,
) -> pd.DataFrame:
    """Compare restoration performance across area_class (`URBAN`, `RURAL`, `OPEN`, `UNALLOCATED`)."""
    active_filters = filters or QueryFilter()
    where_sql, params = _build_where_clause(active_filters, alias="f")

    return conn.execute(
        f"""
        SELECT
            f.effective_area_class,
            COUNT(*) AS volume_received,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_received_count,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.closed_at_ts IS NOT NULL AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_closed_count,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.closed_at_ts IS NULL AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS open_pending_evaluated_count,
            SUM(CASE WHEN f.sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unknown_eligibility_count,
            SUM(CASE WHEN f.sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown_count,
            SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_count,
            SUM(CASE WHEN f.is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_count,
            ROUND(
                100.0 * SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END), 0),
                1
            ) AS pct_within_std_of_received,
            ROUND(
                100.0 * SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN f.is_within_standard IS NOT NULL THEN 1 ELSE 0 END), 0),
                1
            ) AS pct_within_std_of_closed,
            ROUND(
                MEDIAN(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN f.restoration_hours END),
                2
            ) AS median_restoration_hours,
            ROUND(
                QUANTILE_CONT(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN f.restoration_hours END, 0.90),
                2
            ) AS p90_restoration_hours
        FROM fct_dockets_enriched AS f
        {where_sql}
        GROUP BY f.effective_area_class
        ORDER BY f.effective_area_class
        """,
        params,
    ).fetchdf()


def compute_subdivision_ranking(
    conn: duckdb.DuckDBPyConnection,
    filters: QueryFilter | None = None,
) -> pd.DataFrame:
    """Rank subdivisions cleanly by SLA compliance, median/P90 hours, and backlog."""
    active_filters = filters or QueryFilter()
    where_sql, params = _build_where_clause(active_filters, alias="f")

    return conn.execute(
        f"""
        SELECT
            f.subdivision_key,
            f.effective_area_class,
            COUNT(*) AS volume_received,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_received_count,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.closed_at_ts IS NOT NULL AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_closed_count,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.closed_at_ts IS NULL AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS open_pending_evaluated_count,
            SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.closed_at_ts IS NULL THEN 1 ELSE 0 END) AS open_pending_count,
            SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_count,
            SUM(CASE WHEN f.is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_count,
            SUM(CASE WHEN f.sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unknown_eligibility_count,
            SUM(CASE WHEN f.sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown_count,
            ROUND(
                100.0 * SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE AND f.allowed_hours IS NOT NULL THEN 1 ELSE 0 END), 0),
                1
            ) AS pct_within_std_of_received,
            ROUND(
                100.0 * SUM(CASE WHEN f.is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN f.is_within_standard IS NOT NULL THEN 1 ELSE 0 END), 0),
                1
            ) AS pct_within_std_of_closed,
            ROUND(
                MEDIAN(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN f.restoration_hours END),
                2
            ) AS median_restoration_hours,
            ROUND(
                QUANTILE_CONT(CASE WHEN COALESCE(f.is_planned_shutdown, FALSE) = FALSE THEN f.restoration_hours END, 0.90),
                2
            ) AS p90_restoration_hours
        FROM fct_dockets_enriched AS f
        {where_sql}
        GROUP BY f.subdivision_key, f.effective_area_class
        ORDER BY pct_within_std_of_received ASC NULLS LAST, late_count DESC, f.subdivision_key, f.effective_area_class
        """,
        params,
    ).fetchdf()


def compute_daily_backlog_trend(
    conn: duckdb.DuckDBPyConnection,
    start_date: date | str | QueryFilter | None = None,
    end_date: date | str | None = None,
    subdivisions: Sequence[str] | None = None,
    natures: Sequence[str] | None = None,
    area_classes: Sequence[str] | None = None,
    filters: QueryFilter | None = None,
) -> pd.DataFrame:
    """Return daily opened, closed, EOD backlog, beyond-standard, and provisional age bands."""
    if isinstance(start_date, QueryFilter):
        if filters is not None:
            raise ValueError("Pass either positional `QueryFilter` or keyword `filters`, not both.")
        filters = start_date
        start_date = None

    if filters is not None:
        if filters.shift_change_mode != "ALL_EVALUATED":
            raise ValueError(
                "compute_daily_backlog_trend aggregates EOD open/closed flows and does not support "
                f"shift_change_mode={filters.shift_change_mode!r}."
            )
        if filters.require_confirmed_shutdown_check:
            raise ValueError(
                "compute_daily_backlog_trend does not support require_confirmed_shutdown_check=True; "
                "use fct_dockets_enriched KPIs or vw_docket_kpi_summary instead."
            )
        start_date = filters.start_date if start_date is None else start_date
        end_date = filters.end_date if end_date is None else end_date
        subdivisions = filters.subdivisions if subdivisions is None else subdivisions
        natures = filters.natures if natures is None else natures
        area_classes = filters.area_classes if area_classes is None else area_classes

    clauses: list[str] = []
    params: list[object] = []
    if start_date is not None:
        clauses.append("date_key >= CAST(? AS DATE)")
        params.append(str(start_date))
    if end_date is not None:
        clauses.append("date_key <= CAST(? AS DATE)")
        params.append(str(end_date))
    if subdivisions:
        norms = [s.strip().upper() for s in subdivisions if s.strip()]
        if norms:
            clauses.append(f"subdivision_key IN ({', '.join('?' for _ in norms)})")
            params.extend(norms)
    if natures:
        norms = [n.strip().upper() for n in natures if n.strip()]
        if norms:
            clauses.append(f"nature_canonical IN ({', '.join('?' for _ in norms)})")
            params.extend(norms)
    if area_classes:
        norms = [a.strip().upper() for a in area_classes if a.strip()]
        if norms:
            clauses.append(f"effective_area_class IN ({', '.join('?' for _ in norms)})")
            params.extend(norms)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(
        f"""
        SELECT
            date_key,
            SUM(opened_count) AS opened_count,
            SUM(closed_count) AS closed_count,
            SUM(still_open_eod_count) AS still_open_eod_count,
            SUM(open_beyond_std_eod_count) AS open_beyond_std_eod_count,
            SUM(open_unknown_std_eod_count) AS open_unknown_std_eod_count,
            SUM(age_0_to_1d_count) AS age_0_to_1d_count,
            SUM(age_1_to_3d_count) AS age_1_to_3d_count,
            SUM(age_3_to_7d_count) AS age_3_to_7d_count,
            SUM(age_over_7d_count) AS age_over_7d_count,
            ROUND(
                SUM(COALESCE(avg_open_age_hours, 0.0) * still_open_eod_count)
                / NULLIF(SUM(still_open_eod_count), 0),
                2
            ) AS avg_open_age_hours,
            ROUND(MAX(max_open_age_hours), 2) AS max_open_age_hours
        FROM agg_daily_docket_position
        {where_sql}
        GROUP BY date_key
        ORDER BY date_key
        """,
        params,
    ).fetchdf()


def compute_weekly_docket_position(
    conn: duckdb.DuckDBPyConnection,
    week_ending_date: date | str | None = None,
    subdivision_key: str | None = None,
) -> pd.DataFrame:
    """Query `vw_weekly_docket_position` matching VUVL Weekly Docket Position format (p. 1)."""
    clauses: list[str] = []
    params: list[object] = []
    if week_ending_date is not None:
        clauses.append("week_ending_date = CAST(? AS DATE)")
        params.append(str(week_ending_date))
    if subdivision_key is not None:
        clauses.append("subdivision_key = ?")
        params.append(subdivision_key.strip().upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(
        f"SELECT * FROM vw_weekly_docket_position {where_sql}",
        params,
    ).fetchdf()


def compute_sop_monthly_statement(
    conn: duckdb.DuckDBPyConnection,
    month: str | None = None,
    by_subdivision: bool = False,
) -> pd.DataFrame:
    """Query centralized invariant Monthly SoP statement views (2-decimal percentages per BRD 11.8)."""
    view_name = "vw_sop_monthly_by_subdivision" if by_subdivision else "vw_sop_monthly_statement"
    if month is not None:
        return conn.execute(
            f"SELECT * FROM {view_name} WHERE logged_year_month = ?",
            [month.strip()],
        ).fetchdf()
    return conn.execute(f"SELECT * FROM {view_name}").fetchdf()


def compute_feeder_event_summary(
    conn: duckdb.DuckDBPyConnection,
    subdivision_key: str | None = None,
    effective_area_class: str | None = None,
) -> pd.DataFrame:
    """Query centralized feeder-fault event KPIs from `vw_feeder_event_kpis`."""
    clauses: list[str] = []
    params: list[object] = []
    if subdivision_key is not None:
        clauses.append("subdivision_key = ?")
        params.append(subdivision_key.strip().upper())
    if effective_area_class is not None:
        clauses.append("effective_area_class = ?")
        params.append(effective_area_class.strip().upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(f"SELECT * FROM vw_feeder_event_kpis {where_sql}", params).fetchdf()


def compute_missed_standard_list(
    conn: duckdb.DuckDBPyConnection,
    month: str | None = None,
    subdivision_key: str | None = None,
) -> pd.DataFrame:
    """Return PII-free missed-standard dockets from `vw_missed_standard_dockets` (BRD R21)."""
    clauses: list[str] = []
    params: list[object] = []
    if month is not None:
        clauses.append("logged_year_month = ?")
        params.append(month.strip())
    if subdivision_key is not None:
        clauses.append("subdivision_key = ?")
        params.append(subdivision_key.strip().upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(f"SELECT * FROM vw_missed_standard_dockets {where_sql}", params).fetchdf()
