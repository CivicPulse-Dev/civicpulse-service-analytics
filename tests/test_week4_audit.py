"""Week 4 synthetic acceptance audit tests covering AC-03, AC-04, and AC-06."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from metrics import compute_sop_monthly_statement
from pipeline.audit import AuditVerificationError, main as audit_main, run_warehouse_audit
from pipeline.synthetic_dev_db import generate_synthetic_dev_database
from pipeline.warehouse import UPSTREAM_FCT_DOCKETS_COLUMNS, WarehouseBuildConfig, build_warehouse

TARGETS_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_targets_synthetic.csv"


def _create_upstream_db(db_path: Path, rows: list[tuple[object, ...]]) -> None:
    cols = ", ".join(f"{name} {dtype}" for name, dtype in UPSTREAM_FCT_DOCKETS_COLUMNS.items())
    df = pd.DataFrame(rows, columns=list(UPSTREAM_FCT_DOCKETS_COLUMNS))
    df["logged_at_ts"] = pd.to_datetime(df["logged_at_ts"])
    df["closed_at_ts"] = pd.to_datetime(df["closed_at_ts"])
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(f"CREATE TABLE fct_dockets ({cols});")
        conn.register("_tmp_rows", df)
        conn.execute("INSERT INTO fct_dockets SELECT * FROM _tmp_rows")
        conn.unregister("_tmp_rows")


def test_week4_audit_cli_passes_on_synthetic_dev_db(tmp_path: Path) -> None:
    syn_db = tmp_path / "syn_dev.duckdb"
    generate_synthetic_dev_database(output_db_path=syn_db)

    proc = subprocess.run(
        [sys.executable, "-m", "pipeline.audit", "--db", str(syn_db)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "[AUDIT][PASS]" in proc.stdout
    assert "received=28" in proc.stdout


def test_ac06_storm_day_hand_count_and_april_invariant_after_october_load(tmp_path: Path) -> None:
    """Verify hand-calculated storm-day feeder event, April SoP statement, and Oct-load freeze."""
    april_db = tmp_path / "april_build.duckdb"
    oct_db = tmp_path / "oct_build.duckdb"

    # BUTIBORI is confirmed RURAL: NO SUPPLY SLA = 24h, METER SLA = 360h (15 days).
    # ST-06 takes 17.5 days (420h > 360h) so it is genuinely LATE.
    april_rows = [
        ("ST-01", "2026-04-10 09:00:00", "2026-04-10 11:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-STORM-01", "RES", "", "f_apr.csv", 1, "b_apr"),
        ("ST-02", "2026-04-10 09:05:00", "2026-04-10 12:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-STORM-01", "RES", "", "f_apr.csv", 2, "b_apr"),
        ("ST-03", "2026-04-10 09:10:00", "2026-04-10 13:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-STORM-01", "RES", "", "f_apr.csv", 3, "b_apr"),
        ("ST-04", "2026-04-10 09:15:00", "2026-04-10 15:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-STORM-01", "RES", "", "f_apr.csv", 4, "b_apr"),
        ("ST-05", "2026-04-10 09:20:00", None, "2026-04", "NO SUPPLY", "BUTIBORI", "OPEN", "APP", "F-STORM-01", "RES", "", "f_apr.csv", 5, "b_apr"),
        ("ST-06", "2026-04-05 10:00:00", "2026-04-22 22:00:00", "2026-04", "METER", "BUTIBORI", "CLOSED", "APP", "F-BUT-02", "RES", "", "f_apr.csv", 6, "b_apr"),
    ]
    _create_upstream_db(april_db, april_rows)
    build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_PATH,
            timestamps_normalized_verified=True,
        ),
        db_path=april_db,
    )

    with duckdb.connect(str(april_db), read_only=True) as conn:
        events = conn.execute(
            "SELECT docket_count, closed_docket_count, event_duration_hours, is_within_standard FROM fct_feeder_events"
        ).fetchall()
        assert len(events) == 1
        assert events[0][0] == 5
        assert events[0][1] == 4
        assert abs(float(events[0][2]) - 6.0) < 1e-6
        assert events[0][3] is True

        apr_sop = compute_sop_monthly_statement(conn, month="2026-04").set_index("nature_canonical")
        assert int(apr_sop.loc["NO SUPPLY", "received"]) == 5
        assert int(apr_sop.loc["NO SUPPLY", "within_std"]) == 4
        assert int(apr_sop.loc["NO SUPPLY", "pending"]) == 1
        assert float(apr_sop.loc["NO SUPPLY", "pct_within_std"]) == 80.00
        assert int(apr_sop.loc["METER", "late"]) == 1
        assert float(apr_sop.loc["METER", "pct_within_std"]) == 0.00

    oct_rows = [
        *april_rows[:4],
        ("ST-05", "2026-04-10 09:20:00", "2026-05-02 10:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-STORM-01", "RES", "", "f_apr.csv", 5, "b_apr"),
        april_rows[5],
        ("OCT-01", "2026-10-12 08:00:00", "2026-10-12 12:00:00", "2026-10", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-BUT-03", "RES", "", "f_oct.csv", 1, "b_oct"),
    ]
    _create_upstream_db(oct_db, oct_rows)
    build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-10-31 23:59:59",
            targets_path=TARGETS_PATH,
            timestamps_normalized_verified=True,
        ),
        db_path=oct_db,
    )

    summary = run_warehouse_audit(oct_db, baseline_db_path=april_db, freeze_month="2026-04")
    assert summary.volume_received == 7
    assert summary.sop_rows_checked == 3


def test_week4_audit_fails_cleanly_on_missing_db_and_empty_schema(tmp_path: Path) -> None:
    assert audit_main(["--db", str(tmp_path / "missing.duckdb")]) == 1

    empty_db = tmp_path / "empty.duckdb"
    duckdb.connect(str(empty_db)).close()
    with pytest.raises(AuditVerificationError):
        run_warehouse_audit(empty_db)
