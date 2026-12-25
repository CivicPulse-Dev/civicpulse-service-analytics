"""Read-only SQL acceptance audit and BRD parity checks for CivicPulse Phase 1."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import duckdb

from metrics import (
    compute_docket_kpis,
    compute_feeder_event_summary,
    compute_sop_monthly_statement,
    compute_subdivision_ranking,
    compute_weekly_docket_position,
)
from pipeline.warehouse import FORBIDDEN_PII_COLUMNS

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
    """Raised when warehouse SQL parity, stock-flow, freeze, or PII checks fail."""


@dataclass(frozen=True)
class WarehouseAuditSummary:
    """Summary metrics reported by the read-only Week 4 SQL acceptance audit."""

    db_path: str
    volume_received: int
    evaluated_closed_count: int
    open_pending_evaluated_count: int
    within_std_count: int
    weekly_rows_checked: int
    sop_rows_checked: int
    feeder_summary_rows_checked: int
    subdivision_rows_checked: int


def _assert_no_pii_columns(conn: duckdb.DuckDBPyConnection) -> None:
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


def _assert_required_objects(conn: duckdb.DuckDBPyConnection) -> None:
    present = {
        str(r[0])
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
    }
    missing = [name for name in REQUIRED_AUDIT_OBJECTS if name not in present]
    if missing:
        raise AuditVerificationError(f"Warehouse missing required audit table(s)/view(s): {missing}")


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
            f"Monthly SoP statement for '{month}' changed after subsequent load:\n"
            f"BEFORE:\n{before}\nAFTER:\n{after}"
        )


def run_warehouse_audit(
    db_path: Path,
    *,
    baseline_db_path: Path | None = None,
    freeze_month: str = "2026-04",
) -> WarehouseAuditSummary:
    """Run read-only AC-03/AC-04/AC-06 SQL parity and invariant checks against DuckDB."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Warehouse database not found: {resolved}")

    conn = duckdb.connect(str(resolved), read_only=True)
    try:
        _assert_required_objects(conn)
        _assert_no_pii_columns(conn)

        py_kpis = compute_docket_kpis(conn)
        sql_totals = conn.execute(
            """
            SELECT
                COALESCE(SUM(volume_received), 0),
                COALESCE(SUM(evaluated_closed_count), 0),
                COALESCE(SUM(open_pending_evaluated_count), 0),
                COALESCE(SUM(within_std_count), 0)
            FROM vw_docket_kpi_summary
            WHERE shift_change_variant = 'ALL_EVALUATED'
            """
        ).fetchone()
        if tuple(int(x) for x in sql_totals) != (
            py_kpis["volume_received"],
            py_kpis["evaluated_closed_count"],
            py_kpis["open_pending_evaluated_count"],
            py_kpis["within_std_count"],
        ):
            raise AuditVerificationError(
                f"KPI summary parity mismatch between Python ({py_kpis}) and SQL view ({sql_totals})."
            )

        weekly_df = compute_weekly_docket_position(conn)
        if not weekly_df.empty:
            mismatched = weekly_df[
                (weekly_df["brought_fwd"] + weekly_df["logged"] - weekly_df["closed"])
                != weekly_df["pending"]
            ]
            if not mismatched.empty:
                raise AuditVerificationError(
                    f"Weekly stock-flow identity violated on {len(mismatched)} row(s)."
                )

        sop_df = compute_sop_monthly_statement(conn)
        if not sop_df.empty:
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

        if baseline_db_path is not None:
            resolved_base = baseline_db_path.resolve()
            if not resolved_base.is_file():
                raise FileNotFoundError(f"Baseline database not found: {resolved_base}")
            base_conn = duckdb.connect(str(resolved_base), read_only=True)
            try:
                verify_month_freeze(base_conn, conn, month=freeze_month)
            finally:
                base_conn.close()

        return WarehouseAuditSummary(
            db_path=str(resolved),
            volume_received=int(py_kpis["volume_received"]),
            evaluated_closed_count=int(py_kpis["evaluated_closed_count"]),
            open_pending_evaluated_count=int(py_kpis["open_pending_evaluated_count"]),
            within_std_count=int(py_kpis["within_std_count"]),
            weekly_rows_checked=len(weekly_df),
            sop_rows_checked=len(sop_df),
            feeder_summary_rows_checked=len(feeder_df),
            subdivision_rows_checked=len(rank_df),
        )
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.audit",
        description="Run read-only AC-03/AC-04/AC-06 SQL parity and BRD acceptance checks.",
    )
    parser.add_argument("--db", type=Path, required=True, help="Path to built DuckDB warehouse.")
    parser.add_argument(
        "--baseline-db",
        type=Path,
        default=None,
        help="Optional prior-month DuckDB snapshot to verify monthly statement freeze invariance.",
    )
    parser.add_argument(
        "--freeze-month",
        type=str,
        default="2026-04",
        help="Target YYYY-MM month for freeze comparison (default: 2026-04).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    import sys

    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        summary = run_warehouse_audit(
            args.db,
            baseline_db_path=args.baseline_db,
            freeze_month=args.freeze_month,
        )
    except (FileNotFoundError, AuditVerificationError, duckdb.Error, ValueError) as exc:
        print(f"[AUDIT][FAILED] {exc}", file=sys.stderr)
        return 1

    print(f"[AUDIT][PASS] {summary.db_path}")
    print(
        f"received={summary.volume_received} | closed_eval={summary.evaluated_closed_count} | "
        f"open_pending_eval={summary.open_pending_evaluated_count} | within_std={summary.within_std_count} | "
        f"weekly_rows={summary.weekly_rows_checked} | sop_rows={summary.sop_rows_checked} | "
        f"feeder_rows={summary.feeder_summary_rows_checked} | subdiv_rows={summary.subdivision_rows_checked}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
