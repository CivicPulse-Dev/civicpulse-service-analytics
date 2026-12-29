"""Read-only SQL acceptance audit and BRD parity checks for CivicPulse Phase 1.

Provides reproducible AC-03, AC-04 (schema-column check), and AC-06 parity
verification against a built DuckDB analytical warehouse without modifying data.

Scope distinction:
- Running against `pipeline.synthetic_dev_db` or synthetic fixtures verifies
  **synthetic acceptance logic only**.
- **Final client-data acceptance** requires running the verified end-to-end
  ingestion (`Raw CSVs -> Validation -> DuckDB -> Warehouse -> Audit`) once
  upstream ingestion and client rule confirmations are finalized.
"""

from __future__ import annotations

import argparse
import calendar
from dataclasses import dataclass, fields
from datetime import datetime
import math
from pathlib import Path
import re
from typing import Literal, Sequence

import duckdb
import pandas as pd

from metrics import (
    compute_docket_kpis,
    compute_feeder_event_summary,
    compute_sop_monthly_statement,
    compute_subdivision_ranking,
    compute_urban_rural_comparison,
    compute_weekly_docket_position,
)
from pipeline.warehouse import (
    FORBIDDEN_PII_COLUMNS,
    WarehouseBuildConfig,
    build_warehouse_on_connection,
)

FreezeStatus = Literal["PASS", "FAIL", "NOT RUN"]

REQUIRED_AUDIT_OBJECTS: tuple[str, ...] = (
    "fct_dockets_enriched",
    "fct_feeder_events",
    "agg_daily_docket_position",
    "vw_docket_kpi_summary",
    "vw_subdivision_performance",
    "vw_weekly_docket_position",
    "vw_sop_monthly_statement",
    "vw_sop_monthly_by_subdivision",
    "vw_feeder_event_kpis",
    "vw_missed_standard_dockets",
)


class AuditVerificationError(RuntimeError):
    """Raised when warehouse SQL parity, stock-flow, freeze, completeness, or PII checks fail."""


@dataclass(frozen=True)
class WarehouseAuditSummary:
    """Summary metrics reported by the read-only Week 4 SQL acceptance audit."""

    db_path: str
    volume_received: int
    evaluated_closed_count: int
    open_pending_count: int
    open_pending_evaluated_count: int
    within_std_count: int
    median_restoration_hours: float | None
    p90_restoration_hours: float | None
    weekly_rows_checked: int
    sop_rows_checked: int
    feeder_summary_rows_checked: int
    subdivision_rows_checked: int
    schema_pii_check: str
    month_freeze_status: FreezeStatus
    month_freeze_detail: str


def _values_equal(left: object, right: object, tol: float = 1e-6) -> bool:
    """Compare numeric/NULL metric values safely across pandas NaN/None and Python scalars."""
    left_na = left is None or (isinstance(left, float) and math.isnan(left)) or pd.isna(left)
    right_na = right is None or (isinstance(right, float) and math.isnan(right)) or pd.isna(right)
    if left_na and right_na:
        return True
    if left_na != right_na:
        return False
    if isinstance(left, (int, float)) or isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= tol
    return left == right


def _assert_no_pii_columns(conn: duckdb.DuckDBPyConnection) -> str:
    """Verify no forbidden PII column names appear anywhere in DuckDB `main` schema.

    Note: This validates schema column names (distinct from full value-content
    regex scans across arbitrary text fields).
    """
    cols = {
        str(r[0]).lower()
        for r in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'main'"
        ).fetchall()
    }
    forbidden_lower = {c.lower() for c in FORBIDDEN_PII_COLUMNS}
    leaked = sorted(forbidden_lower.intersection(cols))
    if leaked:
        raise AuditVerificationError(f"Forbidden PII column(s) exposed in DuckDB schema: {leaked}")
    return "PASS (schema column-name check; distinct from full value-content scan)"


def _assert_required_objects_and_non_empty(conn: duckdb.DuckDBPyConnection) -> None:
    """Fail if required tables/views are absent or warehouse fact tables are unexpectedly empty."""
    present = {
        str(r[0])
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
    }
    missing = [name for name in REQUIRED_AUDIT_OBJECTS if name not in present]
    if missing:
        raise AuditVerificationError(f"Warehouse missing required audit table(s)/view(s): {missing}")

    enriched_cnt = int(conn.execute("SELECT COUNT(*) FROM fct_dockets_enriched").fetchone()[0] or 0)
    if enriched_cnt <= 0:
        raise AuditVerificationError(
            "Warehouse table 'fct_dockets_enriched' is empty (0 rows); refusing silent PASS."
        )


def _assert_dataframe_parity(
    py_df: pd.DataFrame,
    sql_df: pd.DataFrame,
    *,
    key_cols: Sequence[str],
    metric_cols: Sequence[str],
    label: str,
) -> None:
    """Verify row-for-row SQL vs Python metric parity across matching analytical grains."""
    if len(py_df) != len(sql_df):
        raise AuditVerificationError(
            f"{label} row count mismatch: Python returned {len(py_df)}, SQL returned {len(sql_df)}."
        )
    py_sorted = py_df.sort_values(list(key_cols)).reset_index(drop=True)
    sql_sorted = sql_df.sort_values(list(key_cols)).reset_index(drop=True)

    for idx in range(len(py_sorted)):
        for kcol in key_cols:
            if py_sorted.loc[idx, kcol] != sql_sorted.loc[idx, kcol]:
                raise AuditVerificationError(
                    f"{label} key mismatch at row {idx} column '{kcol}'."
                )
        for mcol in metric_cols:
            if not _values_equal(py_sorted.loc[idx, mcol], sql_sorted.loc[idx, mcol]):
                raise AuditVerificationError(
                    f"{label} parity mismatch on metric '{mcol}' at row {idx}."
                )


def _assert_kpi_and_view_parity(conn: duckdb.DuckDBPyConnection) -> dict[str, object]:
    """Check Python-vs-SQL parity globally and at area-class / subdivision grain.

    Global median and P90 closure hours are evaluated directly on ungrouped
    `fct_dockets_enriched` rows (never by averaging subgroup percentiles).
    """
    py_kpis = compute_docket_kpis(conn)

    global_sql = conn.execute(
        """
        SELECT
            COUNT(*) AS volume_received,
            SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS eligible_received_count,
            SUM(CASE WHEN closed_at_ts IS NULL AND COALESCE(is_planned_shutdown, FALSE) = FALSE THEN 1 ELSE 0 END) AS open_pending_count,
            SUM(CASE WHEN closed_at_ts IS NULL AND COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS open_pending_evaluated_count,
            SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND closed_at_ts IS NOT NULL AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END) AS evaluated_closed_count,
            SUM(CASE WHEN sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unknown_eligibility_count,
            SUM(CASE WHEN sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excluded_shutdown_count,
            SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END) AS within_std_count,
            SUM(CASE WHEN is_within_standard IS FALSE THEN 1 ELSE 0 END) AS late_count,
            ROUND(
                100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE AND allowed_hours IS NOT NULL THEN 1 ELSE 0 END), 0),
                1
            ) AS pct_within_std_of_received,
            ROUND(
                100.0 * SUM(CASE WHEN is_within_standard IS TRUE THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN is_within_standard IS NOT NULL THEN 1 ELSE 0 END), 0),
                1
            ) AS pct_within_std_of_closed,
            ROUND(MEDIAN(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE THEN restoration_hours END), 2) AS median_restoration_hours,
            ROUND(QUANTILE_CONT(CASE WHEN COALESCE(is_planned_shutdown, FALSE) = FALSE THEN restoration_hours END, 0.90), 2) AS p90_restoration_hours
        FROM fct_dockets_enriched
        """
    ).fetchone()
    global_cols = (
        "volume_received",
        "eligible_received_count",
        "open_pending_count",
        "open_pending_evaluated_count",
        "evaluated_closed_count",
        "unknown_eligibility_count",
        "excluded_shutdown_count",
        "within_std_count",
        "late_count",
        "pct_within_std_of_received",
        "pct_within_std_of_closed",
        "median_restoration_hours",
        "p90_restoration_hours",
    )
    for col_name, sql_val in zip(global_cols, global_sql):
        py_val = py_kpis[col_name]
        expected_sql = (
            None
            if sql_val is None
            else (float(sql_val) if "pct_" in col_name or "_hours" in col_name else int(sql_val))
        )
        if not _values_equal(py_val, expected_sql):
            raise AuditVerificationError(f"Global KPI parity mismatch on '{col_name}'.")

    view_totals = conn.execute(
        """
        SELECT
            COALESCE(SUM(volume_received), 0),
            COALESCE(SUM(eligible_received_count), 0),
            COALESCE(SUM(evaluated_closed_count), 0),
            COALESCE(SUM(open_pending_evaluated_count), 0),
            COALESCE(SUM(unknown_eligibility_count), 0),
            COALESCE(SUM(excluded_shutdown_count), 0),
            COALESCE(SUM(within_std_count), 0),
            COALESCE(SUM(late_count), 0)
        FROM vw_docket_kpi_summary
        WHERE shift_change_variant = 'ALL_EVALUATED'
        """
    ).fetchone()
    additive_cols = (
        "volume_received",
        "eligible_received_count",
        "evaluated_closed_count",
        "open_pending_evaluated_count",
        "unknown_eligibility_count",
        "excluded_shutdown_count",
        "within_std_count",
        "late_count",
    )
    for col_name, sql_sum in zip(additive_cols, view_totals):
        if int(sql_sum or 0) != int(py_kpis[col_name]):
            raise AuditVerificationError(
                f"vw_docket_kpi_summary additive parity mismatch on '{col_name}'."
            )

    area_py = compute_urban_rural_comparison(conn)
    area_sql = conn.execute(
        """
        SELECT
            effective_area_class,
            volume_received,
            eligible_received_count,
            evaluated_closed_count,
            open_pending_evaluated_count,
            unknown_eligibility_count,
            excluded_shutdown_count,
            within_std_count,
            late_count,
            pct_within_std_of_received,
            pct_within_std_of_closed,
            median_restoration_hours,
            p90_restoration_hours
        FROM vw_docket_kpi_summary
        WHERE shift_change_variant = 'ALL_EVALUATED'
        """
    ).fetchdf()
    _assert_dataframe_parity(
        area_py,
        area_sql,
        key_cols=("effective_area_class",),
        metric_cols=(
            "volume_received",
            "eligible_received_count",
            "evaluated_closed_count",
            "open_pending_evaluated_count",
            "unknown_eligibility_count",
            "excluded_shutdown_count",
            "within_std_count",
            "late_count",
            "pct_within_std_of_received",
            "pct_within_std_of_closed",
            "median_restoration_hours",
            "p90_restoration_hours",
        ),
        label="Area-class KPI view parity",
    )

    subdiv_py = compute_subdivision_ranking(conn)
    subdiv_sql = conn.execute("SELECT * FROM vw_subdivision_performance").fetchdf()
    _assert_dataframe_parity(
        subdiv_py,
        subdiv_sql,
        key_cols=("subdivision_key", "effective_area_class"),
        metric_cols=(
            "volume_received",
            "eligible_received_count",
            "evaluated_closed_count",
            "open_pending_evaluated_count",
            "open_pending_count",
            "within_std_count",
            "late_count",
            "unknown_eligibility_count",
            "excluded_shutdown_count",
            "pct_within_std_of_received",
            "pct_within_std_of_closed",
            "median_restoration_hours",
            "p90_restoration_hours",
        ),
        label="Subdivision performance view parity",
    )

    return py_kpis


def verify_month_freeze(
    baseline_conn: duckdb.DuckDBPyConnection,
    updated_conn: duckdb.DuckDBPyConnection,
    month: str = "2026-04",
) -> None:
    """Verify prior month's SoP statement remains invariant when later months load (BRD R23 / AC-06)."""
    before = compute_sop_monthly_statement(baseline_conn, month=month).sort_values(
        ["logged_year_month", "nature_canonical"]
    ).reset_index(drop=True)
    after = compute_sop_monthly_statement(updated_conn, month=month).sort_values(
        ["logged_year_month", "nature_canonical"]
    ).reset_index(drop=True)
    if before.empty:
        raise AuditVerificationError(f"Baseline database contains no SoP statement rows for '{month}'.")
    if not before.equals(after):
        raise AuditVerificationError(
            f"Monthly SoP statement for '{month}' changed after subsequent load."
        )


def _verify_self_freeze_in_memory(
    conn: duckdb.DuckDBPyConnection,
    month: str,
) -> None:
    """Verify month-end cutoff invariance against an ephemeral in-memory baseline snapshot."""
    clean_month = month.strip()
    if not re.fullmatch(r"\d{4}-\d{2}", clean_month):
        raise AuditVerificationError(f"Invalid --freeze-month '{month}'; expected YYYY-MM.")
    year_num, mon_num = map(int, clean_month.split("-"))
    last_day = calendar.monthrange(year_num, mon_num)[1]
    cutoff_str = f"{year_num:04d}-{mon_num:02d}-{last_day:02d} 23:59:59"

    dockets_df = conn.execute(
        "SELECT * FROM fct_dockets WHERE logged_at_ts <= CAST(? AS TIMESTAMP)",
        [cutoff_str],
    ).fetchdf()
    if dockets_df.empty:
        raise AuditVerificationError(
            f"Database contains 0 upstream fct_dockets rows on or before '{cutoff_str}'."
        )

    targets_df = conn.execute(
        "SELECT canonical_nature AS NATURE, urban_target_hrs AS URBAN_HRS, rural_target_hrs AS RURAL_HRS "
        "FROM dim_category"
    ).fetchdf()
    subdiv_rows = conn.execute("SELECT subdivision_key, area_class FROM dim_subdivision").fetchall()
    subdivision_overrides = {
        str(k): str(v)
        for k, v in subdiv_rows
        if str(k) != "UNALLOCATED" and str(v) in {"URBAN", "RURAL", "OPEN"}
    }
    cfg_rows = conn.execute("SELECT config_key, config_value FROM ops_rule_config").fetchall()
    cfg_map = {str(k): str(v) for k, v in cfg_rows}

    shutdown_df: pd.DataFrame | None = None
    if cfg_map.get("planned_shutdown_loaded", "false").lower() == "true":
        shutdown_df = conn.execute("SELECT * FROM dim_planned_shutdown").fetchdf()

    wh_kwargs: dict[str, object] = {
        "as_of_cutoff": cutoff_str,
        "targets_df": targets_df,
        "subdivision_overrides": subdivision_overrides or None,
        "planned_shutdown_df": shutdown_df,
        "cluster_gap_minutes": float(cfg_map.get("feeder_cluster_gap_minutes", "30.0")),
        "event_restored_threshold_pct": float(cfg_map.get("event_restored_threshold_pct", "0.80")),
        "timestamps_normalized_verified": (
            cfg_map.get("timestamps_normalized_verified", "false").lower() == "true"
        ),
    }
    if any(f.name == "classification_scenario" for f in fields(WarehouseBuildConfig)):
        import pipeline.warehouse as wh_mod

        raw_scenario = cfg_map.get("r19_classification_scenario", "confirmed_only").strip().lower()
        allowed_scenarios = getattr(wh_mod, "R19_CLASSIFICATION_SCENARIOS", ("confirmed_only",))
        if raw_scenario in allowed_scenarios:
            wh_kwargs["classification_scenario"] = raw_scenario

    mem_conn = duckdb.connect(":memory:")
    try:
        mem_conn.register("_tmp_upstream", dockets_df)
        mem_conn.execute("CREATE TABLE fct_dockets AS SELECT * FROM _tmp_upstream")
        mem_conn.unregister("_tmp_upstream")
        build_warehouse_on_connection(
            mem_conn,
            WarehouseBuildConfig(**wh_kwargs),  # type: ignore[arg-type]
        )
        verify_month_freeze(mem_conn, conn, month=clean_month)
    finally:
        mem_conn.close()


def run_warehouse_audit(
    db_path: Path,
    *,
    baseline_db_path: Path | None = None,
    freeze_month: str = "2026-04",
    verify_self_freeze: bool = False,
    require_month_freeze: bool = False,
) -> WarehouseAuditSummary:
    """Run read-only AC-03/AC-04/AC-06 SQL parity and invariant checks against DuckDB."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Warehouse database not found: {resolved}")

    conn = duckdb.connect(str(resolved), read_only=True)
    try:
        _assert_required_objects_and_non_empty(conn)
        schema_pii_status = _assert_no_pii_columns(conn)

        py_kpis = _assert_kpi_and_view_parity(conn)

        weekly_df = compute_weekly_docket_position(conn)
        if weekly_df.empty:
            raise AuditVerificationError("Weekly docket position view returned 0 rows for non-empty warehouse.")
        mismatched = weekly_df[
            (weekly_df["brought_fwd"] + weekly_df["logged"] - weekly_df["closed"])
            != weekly_df["pending"]
        ]
        if not mismatched.empty:
            raise AuditVerificationError(
                f"Weekly stock-flow identity violated on {len(mismatched)} row(s)."
            )

        sop_df = compute_sop_monthly_statement(conn)
        if sop_df.empty:
            raise AuditVerificationError("Monthly SoP statement view returned 0 rows for non-empty warehouse.")
        bad_received = sop_df[
            (sop_df["within_std"] + sop_df["late"] + sop_df["pending"]) != sop_df["received"]
        ]
        bad_scope = sop_df[
            (sop_df["received"] + sop_df["unknown_eligibility"] + sop_df["excluded_shutdown"])
            != sop_df["total_logged_in_scope"]
        ]
        if not bad_received.empty or not bad_scope.empty:
            raise AuditVerificationError("Monthly SoP statement reconciliation identity failed.")

        feeder_df = compute_feeder_event_summary(conn)
        if not feeder_df.empty:
            bad_events = feeder_df[
                (feeder_df["within_std_event_count"] + feeder_df["late_event_count"])
                != feeder_df["evaluated_restored_event_count"]
            ]
            if not bad_events.empty:
                raise AuditVerificationError("Feeder event KPI reconciliation identity failed.")

        rank_df = compute_subdivision_ranking(conn)

        freeze_status: FreezeStatus = "NOT RUN"
        freeze_detail = "No --baseline-db provided"
        if baseline_db_path is not None:
            resolved_base = baseline_db_path.resolve()
            if not resolved_base.is_file():
                raise FileNotFoundError(f"Baseline database not found: {resolved_base}")
            base_conn = duckdb.connect(str(resolved_base), read_only=True)
            try:
                verify_month_freeze(base_conn, conn, month=freeze_month)
                freeze_status = "PASS"
                freeze_detail = f"Month '{freeze_month}' SoP statement matched baseline"
            finally:
                base_conn.close()
        elif verify_self_freeze:
            _verify_self_freeze_in_memory(conn, month=freeze_month)
            freeze_status = "PASS"
            freeze_detail = (
                f"Month '{freeze_month}' SoP matched ephemeral cutoff snapshot "
                "(self-contained; independent --baseline-db recommended for cross-load checks)"
            )
        elif require_month_freeze:
            raise AuditVerificationError(
                "Month-freeze acceptance check is required (--require-freeze); "
                "provide --baseline-db <april.duckdb> or --self-freeze."
            )

        return WarehouseAuditSummary(
            db_path=str(resolved),
            volume_received=int(py_kpis["volume_received"]),
            evaluated_closed_count=int(py_kpis["evaluated_closed_count"]),
            open_pending_count=int(py_kpis["open_pending_count"]),
            open_pending_evaluated_count=int(py_kpis["open_pending_evaluated_count"]),
            within_std_count=int(py_kpis["within_std_count"]),
            median_restoration_hours=py_kpis["median_restoration_hours"],
            p90_restoration_hours=py_kpis["p90_restoration_hours"],
            weekly_rows_checked=len(weekly_df),
            sop_rows_checked=len(sop_df),
            feeder_summary_rows_checked=len(feeder_df),
            subdivision_rows_checked=len(rank_df),
            schema_pii_check=schema_pii_status,
            month_freeze_status=freeze_status,
            month_freeze_detail=freeze_detail,
        )
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for the read-only Week 4 warehouse acceptance audit."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.audit",
        description=(
            "Run read-only AC-03 (SQL/Python parity), AC-04 (schema PII check), and "
            "AC-06 (stock-flow, SoP, feeder, and optional month-freeze) checks against DuckDB."
        ),
        epilog=(
            "Examples:\n"
            "  python -m pipeline.audit --db data/warehouse/civicpulse_synthetic_dev.duckdb --self-freeze --require-freeze\n"
            "  python -m pipeline.audit --db april_oct.duckdb --baseline-db april.duckdb --freeze-month 2026-04 --require-freeze\n\n"
            "Note: Auditing synthetic DBs validates logic only; final client acceptance requires Stage B raw-to-warehouse data."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--db", type=Path, required=True, help="Path to built DuckDB warehouse (opened read-only).")
    parser.add_argument(
        "--baseline-db",
        type=Path,
        default=None,
        help="Optional prior-month DuckDB snapshot (opened read-only) to verify monthly statement freeze invariance.",
    )
    parser.add_argument(
        "--freeze-month",
        type=str,
        default="2026-04",
        help="Target YYYY-MM month for freeze comparison (default: 2026-04).",
    )
    parser.add_argument(
        "--self-freeze",
        action="store_true",
        default=False,
        help="Verify month-end cutoff freeze using an in-memory snapshot when --baseline-db is omitted.",
    )
    parser.add_argument(
        "--require-freeze",
        action="store_true",
        default=False,
        help="Fail with nonzero exit if month-freeze verification did not run.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute read-only acceptance audit CLI and print concise pass/fail summary."""
    import sys

    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        summary = run_warehouse_audit(
            args.db,
            baseline_db_path=args.baseline_db,
            freeze_month=args.freeze_month,
            verify_self_freeze=args.self_freeze,
            require_month_freeze=args.require_freeze,
        )
    except (FileNotFoundError, AuditVerificationError, duckdb.Error, ValueError) as exc:
        print(f"[AUDIT][FAIL] month_freeze=FAIL_OR_ABORTED | {exc}", file=sys.stderr)
        return 1

    print(f"[AUDIT][PASS] {summary.db_path}")
    print(
        f"received={summary.volume_received} | closed_eval={summary.evaluated_closed_count} | "
        f"open_pending={summary.open_pending_count} | open_pending_eval={summary.open_pending_evaluated_count} | "
        f"within_std={summary.within_std_count} | median_hrs={summary.median_restoration_hours} | "
        f"p90_hrs={summary.p90_restoration_hours}"
    )
    print(
        f"weekly_rows={summary.weekly_rows_checked} | sop_rows={summary.sop_rows_checked} | "
        f"feeder_rows={summary.feeder_summary_rows_checked} | subdiv_rows={summary.subdivision_rows_checked} | "
        f"schema_pii={summary.schema_pii_check} | month_freeze={summary.month_freeze_status} ({summary.month_freeze_detail})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
