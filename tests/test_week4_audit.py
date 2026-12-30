"""Week 4 synthetic acceptance audit tests covering AC-03, AC-04, and AC-06."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import unittest.mock as mock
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


def test_week4_audit_cli_passes_read_only_on_synthetic_dev_db(tmp_path: Path) -> None:
    syn_db = tmp_path / "syn_dev.duckdb"
    generate_synthetic_dev_database(output_db_path=syn_db)
    pre_hash = hashlib.sha256(syn_db.read_bytes()).hexdigest()

    orig_connect = duckdb.connect
    connect_ro_flags: list[object] = []

    def spy_connect(*args: object, **kwargs: object) -> duckdb.DuckDBPyConnection:
        connect_ro_flags.append(kwargs.get("read_only"))
        return orig_connect(*args, **kwargs)  # type: ignore[arg-type]

    with mock.patch("pipeline.audit.duckdb.connect", side_effect=spy_connect):
        summary = run_warehouse_audit(syn_db)

    assert connect_ro_flags == [True]
    assert hashlib.sha256(syn_db.read_bytes()).hexdigest() == pre_hash
    assert summary.month_freeze_status == "NOT RUN"
    assert "schema column-name check" in summary.schema_pii_check

    proc = subprocess.run(
        [sys.executable, "-m", "pipeline.audit", "--db", str(syn_db)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "[AUDIT][PASS]" in proc.stdout
    assert "received=28" in proc.stdout
    assert "month_freeze=NOT RUN" in proc.stdout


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
            subdivision_overrides={"BUTIBORI": "RURAL"},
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
            subdivision_overrides={"BUTIBORI": "RURAL"},
            timestamps_normalized_verified=True,
        ),
        db_path=oct_db,
    )

    summary = run_warehouse_audit(oct_db, baseline_db_path=april_db, freeze_month="2026-04")
    assert summary.volume_received == 7
    assert summary.sop_rows_checked == 3
    assert summary.month_freeze_status == "PASS"


def test_audit_rejects_missing_incomplete_empty_and_zero_denominator_edge_db(tmp_path: Path) -> None:
    """Missing, schema-incomplete, and 0-row warehouses fail; zero-denominator non-empty warehouse passes."""
    assert audit_main(["--db", str(tmp_path / "missing.duckdb")]) == 1

    incomplete_db = tmp_path / "incomplete.duckdb"
    duckdb.connect(str(incomplete_db)).close()
    with pytest.raises(AuditVerificationError, match="missing required audit"):
        run_warehouse_audit(incomplete_db)

    empty_rows_db = tmp_path / "zero_rows.duckdb"
    _create_upstream_db(empty_rows_db, [])
    build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_PATH,
            timestamps_normalized_verified=True,
        ),
        db_path=empty_rows_db,
    )
    with pytest.raises(AuditVerificationError, match="empty"):
        run_warehouse_audit(empty_rows_db)

    unknown_only_db = tmp_path / "unknown_only.duckdb"
    _create_upstream_db(
        unknown_only_db,
        [("UNK-01", "2026-04-10 09:00:00", None, "2026-04", "VOLTAGE", "KATOL", "OPEN", "APP", "UNKNOWN", "RES", "", "f.csv", 1, "b1")],
    )
    build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_PATH,
            timestamps_normalized_verified=True,
        ),
        db_path=unknown_only_db,
    )
    unk_summary = run_warehouse_audit(unknown_only_db)
    assert unk_summary.volume_received == 1
    assert unk_summary.evaluated_closed_count == 0
    assert unk_summary.median_restoration_hours is None
    assert unk_summary.p90_restoration_hours is None


def test_audit_detects_all_six_deliberate_corruption_scenarios(tmp_path: Path) -> None:
    """Confirm audit rejects PII leaks, KPI/stock-flow/SoP/feeder corruption, and month-freeze drift."""
    clean_db = tmp_path / "baseline.duckdb"
    generate_synthetic_dev_database(output_db_path=clean_db)

    # 1. Forbidden PII column leak
    pii_db = tmp_path / "bad_pii.duckdb"
    shutil.copy2(clean_db, pii_db)
    with duckdb.connect(str(pii_db)) as conn:
        conn.execute("ALTER TABLE fct_dockets ADD COLUMN CONSUMER_NAME VARCHAR DEFAULT 'REDACTED'")
    assert audit_main(["--db", str(pii_db)]) == 1
    with pytest.raises(AuditVerificationError, match="Forbidden PII"):
        run_warehouse_audit(pii_db)

    # 2. Corrupted KPI view breaking SQL/Python parity (percentiles)
    kpi_db = tmp_path / "bad_kpi.duckdb"
    shutil.copy2(clean_db, kpi_db)
    with duckdb.connect(str(kpi_db)) as conn:
        conn.execute("CREATE OR REPLACE TABLE _broken_kpi AS SELECT * FROM vw_docket_kpi_summary")
        conn.execute("UPDATE _broken_kpi SET median_restoration_hours = 999.99 WHERE shift_change_variant = 'ALL_EVALUATED'")
        conn.execute("CREATE OR REPLACE VIEW vw_docket_kpi_summary AS SELECT * FROM _broken_kpi")
    with pytest.raises(AuditVerificationError, match="parity mismatch"):
        run_warehouse_audit(kpi_db)

    # 3. Corrupted daily backlog breaking weekly stock-flow reconciliation
    stock_db = tmp_path / "bad_stock.duckdb"
    shutil.copy2(clean_db, stock_db)
    with duckdb.connect(str(stock_db)) as conn:
        conn.execute("UPDATE agg_daily_docket_position SET closed_count = closed_count + 5")
    with pytest.raises(AuditVerificationError, match="stock-flow identity violated"):
        run_warehouse_audit(stock_db)

    # 4. Corrupted Monthly SoP statement reconciliation
    sop_db = tmp_path / "bad_sop.duckdb"
    shutil.copy2(clean_db, sop_db)
    with duckdb.connect(str(sop_db)) as conn:
        conn.execute("CREATE OR REPLACE TABLE _broken_sop AS SELECT * FROM vw_sop_monthly_statement")
        conn.execute("UPDATE _broken_sop SET within_std = within_std + 10")
        conn.execute("CREATE OR REPLACE VIEW vw_sop_monthly_statement AS SELECT * FROM _broken_sop")
    with pytest.raises(AuditVerificationError, match="Monthly SoP"):
        run_warehouse_audit(sop_db)

    # 5. Corrupted feeder-event KPI view reconciliation
    feeder_db = tmp_path / "bad_feeder.duckdb"
    shutil.copy2(clean_db, feeder_db)
    with duckdb.connect(str(feeder_db)) as conn:
        conn.execute("CREATE OR REPLACE TABLE _broken_feeder AS SELECT * FROM vw_feeder_event_kpis")
        conn.execute("UPDATE _broken_feeder SET within_std_event_count = within_std_event_count + 3")
        conn.execute("CREATE OR REPLACE VIEW vw_feeder_event_kpis AS SELECT * FROM _broken_feeder")
    with pytest.raises(AuditVerificationError, match="Feeder event KPI"):
        run_warehouse_audit(feeder_db)

    # 6. Month-freeze invariant violation against baseline snapshot
    freeze_db = tmp_path / "bad_freeze.duckdb"
    shutil.copy2(clean_db, freeze_db)
    with duckdb.connect(str(freeze_db)) as conn:
        conn.execute(
            "UPDATE fct_dockets_enriched SET restoration_hours = 1.0, is_within_standard = TRUE WHERE logged_year_month = '2026-04'"
        )
    assert audit_main(["--db", str(freeze_db), "--baseline-db", str(clean_db), "--freeze-month", "2026-04"]) == 1
    with pytest.raises(AuditVerificationError, match="changed after subsequent load"):
        run_warehouse_audit(freeze_db, baseline_db_path=clean_db, freeze_month="2026-04")


def test_audit_require_freeze_and_self_freeze_behavior(tmp_path: Path) -> None:
    """Verify --require-freeze rejects NOT RUN and --self-freeze catches retroactive drift."""
    oct_db = tmp_path / "oct_self.duckdb"
    rows = [
        ("SF-01", "2026-04-10 09:00:00", "2026-04-10 11:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-SF-1", "RES", "", "f_apr.csv", 1, "b1"),
        ("SF-02", "2026-04-10 09:20:00", "2026-05-02 10:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-SF-1", "RES", "", "f_apr.csv", 2, "b1"),
        ("SF-03", "2026-10-12 08:00:00", "2026-10-12 12:00:00", "2026-10", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-SF-2", "RES", "", "f_oct.csv", 1, "b2"),
    ]
    _create_upstream_db(oct_db, rows)
    build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-10-31 23:59:59",
            targets_path=TARGETS_PATH,
            subdivision_overrides={"BUTIBORI": "RURAL"},
            timestamps_normalized_verified=True,
        ),
        db_path=oct_db,
    )
    pre_hash = hashlib.sha256(oct_db.read_bytes()).hexdigest()

    # 1. --require-freeze without baseline or --self-freeze fails cleanly instead of NOT RUN
    assert audit_main(["--db", str(oct_db), "--require-freeze"]) == 1

    # 2. --self-freeze + --require-freeze passes read-only without mutating oct_db
    summary = run_warehouse_audit(
        oct_db,
        freeze_month="2026-04",
        verify_self_freeze=True,
        require_month_freeze=True,
    )
    assert summary.month_freeze_status == "PASS"
    assert "ephemeral cutoff snapshot" in summary.month_freeze_detail
    assert hashlib.sha256(oct_db.read_bytes()).hexdigest() == pre_hash
    assert audit_main(["--db", str(oct_db), "--self-freeze", "--require-freeze", "--freeze-month", "2026-04"]) == 0

    # 3. Tampering closed 2026-04 enriched rows is caught by --self-freeze
    bad_self = tmp_path / "bad_self.duckdb"
    shutil.copy2(oct_db, bad_self)
    with duckdb.connect(str(bad_self)) as conn:
        conn.execute(
            "UPDATE fct_dockets_enriched SET restoration_hours = 999.0, is_within_standard = FALSE "
            "WHERE docket_no = 'SF-01'"
        )
    assert audit_main(["--db", str(bad_self), "--self-freeze", "--require-freeze", "--freeze-month", "2026-04"]) == 1


def test_audit_self_freeze_propagates_custom_and_open_subdivision_overrides(tmp_path: Path) -> None:
    """Verify --self-freeze preserves custom URBAN/RURAL/OPEN overrides from dim_subdivision."""
    custom_db = tmp_path / "custom_overrides_oct.duckdb"
    rows = [
        ("OV-01", "2026-04-10 09:00:00", "2026-04-10 15:00:00", "2026-04", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-OV-1", "RES", "", "f_apr.csv", 1, "b1"),
        ("OV-02", "2026-04-12 09:00:00", "2026-04-12 12:00:00", "2026-04", "NO SUPPLY", "KATOL", "CLOSED", "APP", "F-OV-2", "RES", "", "f_apr.csv", 2, "b1"),
        ("OV-03", "2026-10-05 09:00:00", "2026-10-05 11:00:00", "2026-10", "NO SUPPLY", "KATOL", "CLOSED", "APP", "F-OV-3", "RES", "", "f_oct.csv", 1, "b2"),
    ]
    _create_upstream_db(custom_db, rows)
    build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-10-31 23:59:59",
            targets_path=TARGETS_PATH,
            subdivision_overrides={"BUTIBORI": "OPEN", "HINGNA": "OPEN", "KAMPTEE": "OPEN", "KATOL": "URBAN"},
            timestamps_normalized_verified=True,
        ),
        db_path=custom_db,
    )

    summary = run_warehouse_audit(
        custom_db,
        freeze_month="2026-04",
        verify_self_freeze=True,
        require_month_freeze=True,
    )
    assert summary.month_freeze_status == "PASS"
    assert audit_main(["--db", str(custom_db), "--self-freeze", "--require-freeze", "--freeze-month", "2026-04"]) == 0
