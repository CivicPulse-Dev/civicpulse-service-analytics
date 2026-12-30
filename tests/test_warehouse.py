"""Synthetic DuckDB tests for CivicPulse Stage A warehouse schema and rules."""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from pipeline.warehouse import (
    ASSUMED_RURAL_SUBDIVISIONS,
    WAREHOUSE_SCHEMA_SCRIPTS,
    WAREHOUSE_TRANSFORMATION_SCRIPTS,
    WAREHOUSE_VIEW_SCRIPTS,
    WarehouseBuildConfig,
    WarehouseContractError,
    build_warehouse,
    build_warehouse_on_connection,
    validate_upstream_fct_dockets,
)

TARGETS_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_targets_synthetic.csv"


def _create_upstream_fct_dockets(conn: duckdb.DuckDBPyConnection, rows: list[dict[str, object]]) -> None:
    conn.execute(
        """
        CREATE TABLE fct_dockets (
            docket_no VARCHAR PRIMARY KEY,
            logged_at_ts TIMESTAMP NOT NULL,
            closed_at_ts TIMESTAMP,
            logged_year_month VARCHAR NOT NULL,
            nature_canonical VARCHAR NOT NULL,
            subdivision_key VARCHAR NOT NULL,
            status_normalized VARCHAR NOT NULL,
            mode_normalized VARCHAR NOT NULL,
            feeder_key VARCHAR NOT NULL,
            cons_cat VARCHAR NOT NULL,
            audit_flags VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            source_row_number BIGINT NOT NULL,
            load_batch_id VARCHAR NOT NULL
        );
        """
    )
    if rows:
        df = pd.DataFrame(rows)
        df["logged_at_ts"] = pd.to_datetime(df["logged_at_ts"])
        df["closed_at_ts"] = pd.to_datetime(df["closed_at_ts"])
        df["source_row_number"] = df["source_row_number"].astype("int64")
        conn.register("_tmp_up", df)
        conn.execute("INSERT INTO fct_dockets SELECT * FROM _tmp_up")
        conn.unregister("_tmp_up")


def _row(
    docket_no: str,
    logged_at: str,
    closed_at: str | None = None,
    nature: str = "NO SUPPLY",
    subdivision: str = "HINGNA",
    status: str | None = None,
    mode: str = "APP",
    feeder: str = "F-SYN-01",
    cons_cat: str = "RES",
    row_num: int = 1,
) -> dict[str, object]:
    ym = logged_at[:7]
    resolved_status = status or ("CLOSED" if closed_at else "OPEN")
    return {
        "docket_no": docket_no,
        "logged_at_ts": logged_at,
        "closed_at_ts": closed_at,
        "logged_year_month": ym,
        "nature_canonical": nature,
        "subdivision_key": subdivision,
        "status_normalized": resolved_status,
        "mode_normalized": mode,
        "feeder_key": feeder,
        "cons_cat": cons_cat,
        "audit_flags": "",
        "source_file": f"SYN_{ym.replace('-', '_')}.csv",
        "source_row_number": row_num,
        "load_batch_id": "run_syn_01",
    }


def test_upstream_contract_rejects_missing_table_bad_types_and_pii() -> None:
    """Warehouse fails with clear errors when upstream contract is broken or exposes PII."""
    conn = duckdb.connect(":memory:")
    with pytest.raises(WarehouseContractError, match="does not exist"):
        validate_upstream_fct_dockets(conn)

    # Missing required columns + PII column present
    conn.execute("CREATE TABLE fct_dockets (docket_no VARCHAR, CONSUMER_NAME VARCHAR)")
    with pytest.raises(WarehouseContractError, match="forbidden PII"):
        validate_upstream_fct_dockets(conn)

    # Non-TIMESTAMP logged_at_ts rejected
    conn.execute("DROP TABLE fct_dockets")
    conn.execute(
        """
        CREATE TABLE fct_dockets (
            docket_no VARCHAR, logged_at_ts VARCHAR, closed_at_ts TIMESTAMP,
            logged_year_month VARCHAR, nature_canonical VARCHAR, subdivision_key VARCHAR,
            status_normalized VARCHAR, mode_normalized VARCHAR, feeder_key VARCHAR,
            cons_cat VARCHAR, audit_flags VARCHAR, source_file VARCHAR,
            source_row_number BIGINT, load_batch_id VARCHAR
        )
        """
    )
    with pytest.raises(WarehouseContractError, match="must be TIMESTAMP"):
        validate_upstream_fct_dockets(conn)
    conn.close()


def test_blank_feeder_inference_and_invalid_overrides_fail_explicitly() -> None:
    """Unconfirmed blank-feeder inference and invalid subdivision classes raise clear errors."""
    conn = duckdb.connect(":memory:")
    _create_upstream_fct_dockets(conn, [_row("SYN-1", "2026-04-01 10:00:00", "2026-04-01 12:00:00")])

    with pytest.raises(NotImplementedError, match="Open Point 2"):
        build_warehouse_on_connection(
            conn,
            WarehouseBuildConfig(
                as_of_cutoff="2026-04-30 23:59:59",
                targets_path=TARGETS_FIXTURE,
                blank_feeder_inference_enabled=True,
            ),
        )

    with pytest.raises(WarehouseContractError, match="Invalid area_class"):
        build_warehouse_on_connection(
            conn,
            WarehouseBuildConfig(
                as_of_cutoff="2026-04-30 23:59:59",
                targets_path=TARGETS_FIXTURE,
                subdivision_overrides={"SADAR": "SEMI_URBAN"},
            ),
        )
    conn.close()


def test_deterministic_rebuild_area_class_sla_boundaries_and_ag_override() -> None:
    """Verify strict OPEN default vs explicit assumed overrides, AG rural override, SLA boundaries, and idempotency."""
    conn = duckdb.connect(":memory:")
    rows = [
        # Assumed RURAL (HINGNA via three_rural_assumed_only): 24h limit for NO SUPPLY -> 24.000h is within standard
        _row("D-RUR-EXACT", "2026-04-01 10:00:00", "2026-04-02 10:00:00", subdivision="HINGNA", feeder="F-HIN-01", row_num=1),
        # Assumed URBAN override (DHARAMPETH): 4h limit -> 4.000h within, 4.100h late
        _row("D-URB-EXACT", "2026-04-01 10:00:00", "2026-04-01 14:00:00", subdivision="DHARAMPETH", feeder="F-DHA-01", row_num=2),
        _row("D-URB-LATE", "2026-04-01 10:00:00", "2026-04-01 14:06:00", subdivision="DHARAMPETH", feeder="F-DHA-02", row_num=3),
        # AG override on URBAN override subdivision -> gets RURAL 24h limit (closes in 10h -> within!)
        _row("D-AG-URB", "2026-04-01 10:00:00", "2026-04-01 20:00:00", subdivision="DHARAMPETH", cons_cat="AG", feeder="F-DHA-03", row_num=4),
        # AG override on OPEN subdivision (SADAR) -> gets RURAL 24h limit
        _row("D-AG-OPEN", "2026-04-01 10:00:00", "2026-04-02 12:00:00", subdivision="SADAR", cons_cat="AG", feeder="F-SAD-01", row_num=5),
        # Non-AG on OPEN subdivision (SADAR) -> remains UNKNOWN_AREA_CLASS
        _row("D-RES-OPEN", "2026-04-01 10:00:00", "2026-04-01 11:00:00", subdivision="SADAR", cons_cat="RES", feeder="F-SAD-02", row_num=6),
        # Blank subdivision mapped to UNALLOCATED -> remains UNKNOWN_AREA_CLASS
        _row("D-UNALLOC", "2026-04-01 10:00:00", "2026-04-01 11:00:00", subdivision="UNALLOCATED", cons_cat="COM", feeder="UNKNOWN", row_num=7),
    ]
    _create_upstream_fct_dockets(conn, rows)

    cfg = WarehouseBuildConfig(
        as_of_cutoff=datetime(2026, 4, 30, 23, 59, 59),
        targets_path=TARGETS_FIXTURE,
        classification_scenario="three_rural_assumed_only",
        subdivision_overrides={"DHARAMPETH": "URBAN"},
        timestamps_normalized_verified=True,
    )
    res1 = build_warehouse_on_connection(conn, cfg)
    snap1 = conn.execute("SELECT * FROM fct_dockets_enriched ORDER BY docket_no").fetchdf()
    res2 = build_warehouse_on_connection(conn, cfg)
    snap2 = conn.execute("SELECT * FROM fct_dockets_enriched ORDER BY docket_no").fetchdf()

    pd.testing.assert_frame_equal(snap1, snap2)
    assert res1 == res2
    assert res1.dockets_enriched_built == 7
    assert res1.unknown_eligibility_dockets == 2  # D-RES-OPEN & D-UNALLOC

    by_id = snap1.set_index("docket_no")
    assert by_id.loc["D-RUR-EXACT", "effective_area_class"] == "RURAL"
    assert bool(by_id.loc["D-RUR-EXACT", "is_within_standard"]) is True

    assert by_id.loc["D-URB-EXACT", "allowed_hours"] == 4.0
    assert bool(by_id.loc["D-URB-EXACT", "is_within_standard"]) is True
    assert bool(by_id.loc["D-URB-LATE", "is_within_standard"]) is False

    assert by_id.loc["D-AG-URB", "effective_area_class"] == "RURAL"
    assert by_id.loc["D-AG-URB", "area_class_source"] == "AG_OVERRIDE_RURAL"
    assert by_id.loc["D-AG-URB", "allowed_hours"] == 24.0
    assert bool(by_id.loc["D-AG-URB", "is_within_standard"]) is True

    assert by_id.loc["D-AG-OPEN", "effective_area_class"] == "RURAL"
    assert bool(by_id.loc["D-AG-OPEN", "is_within_standard"]) is False  # 26h > 24h

    for unk_id in ("D-RES-OPEN", "D-UNALLOC"):
        assert pd.isna(by_id.loc[unk_id, "allowed_hours"])
        assert pd.isna(by_id.loc[unk_id, "is_within_standard"])
        assert by_id.loc[unk_id, "sla_evaluation_status"] == "UNKNOWN_AREA_CLASS"
        # Missing shutdown list keeps is_planned_shutdown NULL (never auto-FALSE)
        assert pd.isna(by_id.loc[unk_id, "is_planned_shutdown"])
        assert by_id.loc[unk_id, "shutdown_status"] == "UNKNOWN_SHUTDOWN_LIST_MISSING"

    # Unconfirmed assumptions carry ASSUMED provenance; remaining subdivisions stay OPEN
    dim_sub = conn.execute(
        "SELECT subdivision_key, area_class, class_status FROM dim_subdivision"
    ).fetchdf().set_index("subdivision_key")
    assert (dim_sub.loc["HINGNA", "area_class"], dim_sub.loc["HINGNA", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_sub.loc["KAMPTEE", "area_class"], dim_sub.loc["KAMPTEE", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_sub.loc["BUTIBORI", "area_class"], dim_sub.loc["BUTIBORI", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_sub.loc["DHARAMPETH", "area_class"], dim_sub.loc["DHARAMPETH", "class_status"]) == ("URBAN", "ASSUMED")
    assert dim_sub.loc["SADAR", "area_class"] == "OPEN"
    assert dim_sub.loc["KATOL", "area_class"] == "OPEN"
    conn.close()


def test_planned_shutdown_and_shift_change_guards() -> None:
    """Verify NULL vs TRUE/FALSE planned shutdown states and timestamp-verification gating."""
    conn = duckdb.connect(":memory:")
    rows = [
        _row("PS-IN", "2026-04-05 10:30:00", "2026-04-05 16:00:00", subdivision="HINGNA", feeder="F-HIN-1", row_num=1),
        _row("PS-OUT", "2026-04-05 14:00:00", "2026-04-05 16:00:00", subdivision="HINGNA", feeder="F-HIN-1", row_num=2),
        _row("SC-8AM", "2026-04-06 06:00:00", "2026-04-06 08:00:00", subdivision="HINGNA", feeder="F-HIN-2", row_num=3),
    ]
    _create_upstream_fct_dockets(conn, rows)

    # Pass 1: timestamps_normalized_verified=False and no shutdown schedule
    build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="three_rural_assumed_only",
            timestamps_normalized_verified=False,
        ),
    )
    unver = conn.execute("SELECT docket_no, is_planned_shutdown, is_shift_change_close, shift_change_status, sla_evaluation_status FROM fct_dockets_enriched ORDER BY docket_no").fetchdf().set_index("docket_no")
    assert unver["is_planned_shutdown"].isna().all()
    assert unver["is_shift_change_close"].isna().all()
    assert (unver["shift_change_status"] == "UNVERIFIED_TIMESTAMPS").all()
    assert (unver["sla_evaluation_status"] == "EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED").all()

    # Pass 2: Verified normalized timestamps AND supplied shutdown window
    ps_df = pd.DataFrame(
        [
            {
                "shutdown_id": "SD-001",
                "feeder_key": "F-HIN-1",
                "subdivision_key": "HINGNA",
                "shutdown_start_ts": "2026-04-05 10:00:00",
                "shutdown_end_ts": "2026-04-05 12:00:00",
                "source_reference": "SYNTHETIC_MAINT_LOG",
            }
        ]
    )
    build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="three_rural_assumed_only",
            planned_shutdown_df=ps_df,
            timestamps_normalized_verified=True,
        ),
    )
    ver = conn.execute("SELECT docket_no, is_planned_shutdown, is_within_standard, sla_evaluation_status, is_shift_change_close, event_id FROM fct_dockets_enriched ORDER BY docket_no").fetchdf().set_index("docket_no")
    assert bool(ver.loc["PS-IN", "is_planned_shutdown"]) is True
    assert pd.isna(ver.loc["PS-IN", "is_within_standard"])
    assert pd.isna(ver.loc["PS-IN", "event_id"])
    assert ver.loc["PS-IN", "sla_evaluation_status"] == "EXCLUDED_PLANNED_SHUTDOWN"

    assert bool(ver.loc["PS-OUT", "is_planned_shutdown"]) is False
    assert ver.loc["PS-OUT", "sla_evaluation_status"] == "EVALUATED"
    assert bool(ver.loc["PS-OUT", "is_shift_change_close"]) is True  # 16:00:00

    assert bool(ver.loc["SC-8AM", "is_shift_change_close"]) is True  # 08:00:00
    assert bool(ver.loc["PS-IN", "is_shift_change_close"]) is True   # 16:00:00
    conn.close()


def test_feeder_event_clustering_boundaries_and_80_pct_restoration() -> None:
    """Verify 30-min clustering boundary, UNKNOWN isolation, 80% CEIL restoration, and zero duplicate fan-out."""
    conn = duckdb.connect(":memory:")
    rows = [
        # Cluster 1 on F-BUT-01 (5 dockets spaced <= 30 min): CEIL(0.80 * 5) = 4th closed timestamp is restored ts
        _row("C1-1", "2026-06-10 10:00:00", "2026-06-10 11:00:00", subdivision="BUTIBORI", feeder="F-BUT-01", row_num=1),
        _row("C1-2", "2026-06-10 10:30:00", "2026-06-10 12:00:00", subdivision="BUTIBORI", feeder="F-BUT-01", row_num=2),  # exact 30m -> same cluster
        _row("C1-3", "2026-06-10 10:45:00", "2026-06-10 13:00:00", subdivision="BUTIBORI", feeder="F-BUT-01", row_num=3),
        _row("C1-4", "2026-06-10 11:00:00", "2026-06-10 14:00:00", subdivision="BUTIBORI", feeder="F-BUT-01", row_num=4),  # 4th close = 14:00 (4.0h from 10:00)
        _row("C1-5", "2026-06-10 11:10:00", None, subdivision="BUTIBORI", feeder="F-BUT-01", row_num=5),
        # Cluster 2 on F-BUT-01 (starts 31 min after C1-5 -> splits into separate event, only 1 of 2 closed -> OPEN_PARTIAL)
        _row("C2-1", "2026-06-10 11:41:00", "2026-06-10 15:00:00", subdivision="BUTIBORI", feeder="F-BUT-01", row_num=6),
        _row("C2-2", "2026-06-10 11:50:00", None, subdivision="BUTIBORI", feeder="F-BUT-01", row_num=7),
        # Blank/UNKNOWN feeder dockets within 5 min must NEVER cluster
        _row("UNK-1", "2026-06-10 10:02:00", "2026-06-10 10:30:00", subdivision="BUTIBORI", feeder="UNKNOWN", row_num=8),
        _row("UNK-2", "2026-06-10 10:05:00", "2026-06-10 10:40:00", subdivision="BUTIBORI", feeder="UNKNOWN", row_num=9),
    ]
    _create_upstream_fct_dockets(conn, rows)
    res = build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-06-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="three_rural_assumed_only",
            timestamps_normalized_verified=True,
        ),
    )

    assert res.feeder_events_built == 2
    assert res.dockets_enriched_built == 9  # Zero join fan-out!

    events = conn.execute("SELECT * FROM fct_feeder_events ORDER BY first_docket_ts").fetchdf()
    assert list(events["docket_count"]) == [5, 2]
    assert list(events["event_status"]) == ["RESTORED", "OPEN_PARTIAL"]
    assert list(events["has_inferred_dockets"]) == [False, False]
    assert events.loc[0, "event_duration_hours"] == pytest.approx(4.0)
    assert bool(events.loc[0, "is_within_standard"]) is True
    assert pd.isna(events.loc[1, "event_restored_ts"])

    # Confirm UNKNOWN feeder dockets have NULL event_id and no PII in warehouse tables
    unk_events = conn.execute("SELECT event_id FROM fct_dockets_enriched WHERE feeder_key = 'UNKNOWN'").fetchall()
    assert all(row[0] is None for row in unk_events)
    for tbl in ("fct_dockets_enriched", "fct_feeder_events", "agg_daily_docket_position"):
        cols = {str(r[0]).lower() for r in conn.execute(f"DESCRIBE {tbl}").fetchall()}
        assert not ({"consumer_name", "contact", "phone", "mobile"} & cols)
    conn.close()


def test_file_db_rebuild_cutoff_isolation_and_duplicate_key_guard(tmp_path: Path) -> None:
    """Verify file-backed build_warehouse enforces cutoff visibility and duplicate PK rejection."""
    db_file = tmp_path / "data" / "warehouse" / "civicpulse.duckdb"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    for sub in ("raw", "clean", "quarantine"):
        (tmp_path / "data" / sub).mkdir(parents=True, exist_ok=True)

    conn = duckdb.connect(str(db_file))
    _create_upstream_fct_dockets(
        conn,
        [
            # Closed AFTER cutoff -> visible as OPEN/OPEN_PENDING at cutoff
            _row("CUT-OPEN", "2026-04-28 10:00:00", "2026-05-02 12:00:00", subdivision="HINGNA", row_num=1),
            # Logged AFTER cutoff -> completely excluded from cutoff snapshot
            _row("CUT-AFTER", "2026-05-01 09:00:00", "2026-05-01 11:00:00", subdivision="HINGNA", row_num=2),
        ],
    )
    conn.close()

    res = build_warehouse(
        config=WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="three_rural_assumed_only",
            timestamps_normalized_verified=True,
        ),
        db_path=db_file,
    )
    assert res.upstream_dockets_read == 2
    assert res.dockets_enriched_built == 1
    assert res.open_pending_dockets == 1

    # Duplicate PK without PRIMARY KEY index triggers WarehouseContractError
    dup_conn = duckdb.connect(":memory:")
    dup_conn.execute(
        """
        CREATE TABLE fct_dockets (
            docket_no VARCHAR, logged_at_ts TIMESTAMP, closed_at_ts TIMESTAMP,
            logged_year_month VARCHAR, nature_canonical VARCHAR, subdivision_key VARCHAR,
            status_normalized VARCHAR, mode_normalized VARCHAR, feeder_key VARCHAR,
            cons_cat VARCHAR, audit_flags VARCHAR, source_file VARCHAR,
            source_row_number BIGINT, load_batch_id VARCHAR
        )
        """
    )
    dup_df = pd.DataFrame(
        [
            _row("DUP-1", "2026-04-01 10:00:00", "2026-04-01 12:00:00", row_num=1),
            _row("DUP-1", "2026-04-01 10:05:00", "2026-04-01 12:05:00", row_num=2),
        ]
    )
    dup_df["logged_at_ts"] = pd.to_datetime(dup_df["logged_at_ts"])
    dup_df["closed_at_ts"] = pd.to_datetime(dup_df["closed_at_ts"])
    dup_conn.register("_d", dup_df)
    dup_conn.execute("INSERT INTO fct_dockets SELECT * FROM _d")
    with pytest.raises(WarehouseContractError, match="unique primary key"):
        validate_upstream_fct_dockets(dup_conn)
    dup_conn.close()


def test_sql_directory_has_one_ddl_file_per_table_and_cli_builds_warehouse(tmp_path: Path) -> None:
    """Verify one-table-per-file SQL schema/transformations layout and Stage A `python -m pipeline.warehouse` CLI."""
    sql_dir = Path(__file__).resolve().parent.parent / "sql"
    schema_files = sorted(p.name for p in (sql_dir / "schema").glob("*.sql"))
    expected_schema = [Path(rel).name for rel in WAREHOUSE_SCHEMA_SCRIPTS]
    assert schema_files == expected_schema
    assert len(schema_files) == 9

    for rel in WAREHOUSE_SCHEMA_SCRIPTS:
        text = (sql_dir / rel).read_text(encoding="utf-8")
        create_matches = re.findall(r"\bCREATE\s+TABLE\b", text, flags=re.IGNORECASE)
        assert len(create_matches) == 1, f"{rel} should define exactly 1 table"
        assert "Purpose:" in text and "Grain:" in text

    transform_files = sorted(p.name for p in (sql_dir / "transformations").glob("*.sql"))
    assert transform_files == sorted(Path(rel).name for rel in WAREHOUSE_TRANSFORMATION_SCRIPTS)

    view_files = sorted(p.name for p in (sql_dir / "views").glob("*.sql"))
    assert view_files == sorted(Path(rel).name for rel in WAREHOUSE_VIEW_SCRIPTS)

    # Standalone Stage A CLI execution on an isolated prepared DuckDB containing upstream fct_dockets + ingestion table
    cli_db = tmp_path / "stage_a_cli.duckdb"
    conn = duckdb.connect(str(cli_db))
    _create_upstream_fct_dockets(
        conn,
        [
            _row("CLI-1", "2026-04-05 09:00:00", "2026-04-05 16:00:00", subdivision="HINGNA", feeder="F-CLI-1", row_num=1),
            _row("CLI-2", "2026-04-05 09:10:00", None, subdivision="HINGNA", status="OPEN", feeder="F-CLI-1", row_num=2),
        ],
    )
    conn.execute("CREATE TABLE ops_pipeline_runs (run_id VARCHAR PRIMARY KEY); INSERT INTO ops_pipeline_runs VALUES ('r1');")
    conn.close()

    # Default run keeps timestamps_verified=False -> is_shift_change_close remains NULL (UNVERIFIED_TIMESTAMPS)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.warehouse",
            "--db",
            str(cli_db),
            "--cutoff",
            "2026-04-30 23:59:59",
            "--targets",
            str(TARGETS_FIXTURE),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "[WAREHOUSE] Built" in proc.stdout
    assert "timestamps_verified=False" in proc.stdout

    with duckdb.connect(str(cli_db), read_only=True) as check_conn:
        sc_status = check_conn.execute(
            "SELECT shift_change_status, is_shift_change_close FROM fct_dockets_enriched WHERE docket_no = 'CLI-1'"
        ).fetchone()
        assert sc_status == ("UNVERIFIED_TIMESTAMPS", None)
        assert check_conn.execute("SELECT COUNT(*) FROM ops_pipeline_runs").fetchone()[0] == 1
        assert check_conn.execute("SELECT COUNT(*) FROM fct_dockets").fetchone()[0] == 2

    # Missing DB & corrupt DB both fail cleanly with non-zero exit without altering target files
    missing_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.warehouse",
            "--db",
            str(tmp_path / "does_not_exist.duckdb"),
            "--cutoff",
            "2026-04-30 23:59:59",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing_proc.returncode == 1
    assert "[WAREHOUSE][FAILED]" in missing_proc.stderr

    bad_db = tmp_path / "corrupt.duckdb"
    bad_db.write_bytes(b"not a valid duckdb")
    bad_proc = subprocess.run(
        [sys.executable, "-m", "pipeline.warehouse", "--db", str(bad_db), "--cutoff", "2026-04-30 23:59:59"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_proc.returncode == 1
    assert bad_db.read_bytes() == b"not a valid duckdb"

    # Refuses running confirmed-rules CLI directly on a synthetic-dev DB generated by pipeline.synthetic_dev_db
    syn_proc = subprocess.run(
        [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(tmp_path / "syn_guard.duckdb")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert syn_proc.returncode == 0
    blocked_syn = subprocess.run(
        [sys.executable, "-m", "pipeline.warehouse", "--db", str(tmp_path / "syn_guard.duckdb"), "--cutoff", "2026-07-31 23:59:59"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert blocked_syn.returncode == 1
    assert "synthetic dev database" in blocked_syn.stderr

    # Verify all 9 warehouse tables and 7 views exist cleanly after CLI build
    with duckdb.connect(str(cli_db), read_only=True) as check_conn:
        objs = {
            (r[0], r[1])
            for r in check_conn.execute(
                "SELECT table_name, table_type FROM information_schema.tables WHERE table_schema = 'main'"
            ).fetchall()
        }
    expected_tables = {
        "fct_dockets",
        "ops_rule_config",
        "dim_category",
        "dim_subdivision",
        "dim_calendar",
        "dim_feeder",
        "dim_planned_shutdown",
        "fct_feeder_events",
        "fct_dockets_enriched",
        "agg_daily_docket_position",
    }
    expected_views = {
        "vw_docket_kpi_summary",
        "vw_subdivision_performance",
        "vw_weekly_docket_position",
        "vw_sop_monthly_statement",
        "vw_sop_monthly_by_subdivision",
        "vw_feeder_event_kpis",
        "vw_missed_standard_dockets",
    }
    assert expected_tables.issubset({name for name, typ in objs if typ == "BASE TABLE"})
    assert expected_views.issubset({name for name, typ in objs if typ == "VIEW"})


def test_r19_classification_scenarios_provenance_ag_override_and_parity() -> None:
    """Verify strict confirmed_only, 3-rural assumption, Scenario A, and Scenario B provenance & parity."""
    from metrics import compute_docket_kpis, compute_urban_rural_comparison
    from pipeline.warehouse import (
        SCENARIO_A_RURAL_SUBDIVISIONS,
        SCENARIO_A_URBAN_SUBDIVISIONS,
        SCENARIO_B_URBAN_SUBDIVISIONS,
    )

    assert len(ASSUMED_RURAL_SUBDIVISIONS) == 3
    assert len(SCENARIO_A_RURAL_SUBDIVISIONS) == 6
    assert len(SCENARIO_A_URBAN_SUBDIVISIONS) == 8
    assert len(SCENARIO_B_URBAN_SUBDIVISIONS) == 11

    conn = duckdb.connect(":memory:")
    rows = [
        _row("R-BUT", "2026-04-01 09:00:00", "2026-04-01 19:00:00", subdivision="BUTIBORI", feeder="F-BUT-1", row_num=1),
        _row("R-KAT-RES", "2026-04-02 09:00:00", "2026-04-02 19:00:00", subdivision="KATOL", feeder="F-KAT-1", row_num=2),
        _row("R-SAO-RES", "2026-04-03 09:00:00", "2026-04-03 19:00:00", subdivision="SAONER", feeder="F-SAO-1", row_num=3),
        _row("R-UMR-RES", "2026-04-04 09:00:00", "2026-04-04 19:00:00", subdivision="UMRED", feeder="F-UMR-1", row_num=4),
        _row("R-KAT-AG", "2026-04-05 09:00:00", "2026-04-05 19:00:00", subdivision="KATOL", cons_cat="AG", feeder="F-KAT-2", row_num=5),
        _row("R-DHA-RES", "2026-04-06 09:00:00", "2026-04-06 19:00:00", subdivision="DHARAMPETH", feeder="F-DHA-1", row_num=6),
        _row("R-UNAL", "2026-04-07 09:00:00", "2026-04-07 19:00:00", subdivision="UNALLOCATED", feeder="UNKNOWN", row_num=7),
        _row("R-UNK", "2026-04-08 09:00:00", "2026-04-08 19:00:00", subdivision="NEW_UNKNOWN_DIV", feeder="F-UNK-1", row_num=8),
    ]
    _create_upstream_fct_dockets(conn, rows)

    # 1. Strict confirmed_only baseline: all 14 unconfirmed subdivisions stay OPEN;
    # only R-KAT-AG (AG_OVERRIDE_RURAL) evaluates cleanly and 7 remain unknown.
    res_base = build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="confirmed_only",
            timestamps_normalized_verified=True,
        ),
    )
    assert res_base.evaluated_dockets == 1
    assert res_base.unknown_eligibility_dockets == 7
    dim_base = conn.execute(
        "SELECT subdivision_key, area_class, class_status, source_reference FROM dim_subdivision"
    ).fetchdf().set_index("subdivision_key")
    assert (dim_base.loc["BUTIBORI", "area_class"], dim_base.loc["BUTIBORI", "class_status"]) == ("OPEN", "OPEN")
    assert "Client reply" not in " ".join(dim_base["source_reference"].tolist())
    assert int((dim_base["class_status"] == "CONFIRMED").sum()) == 0
    cfg_base = conn.execute(
        "SELECT config_value, rule_status FROM ops_rule_config WHERE config_key = 'r19_classification_scenario'"
    ).fetchone()
    assert cfg_base == ("confirmed_only", "CONFIRMED")

    # 2. Explicit 3-rural team assumption (`three_rural_assumed_only`): BUTIBORI/HINGNA/KAMPTEE are RURAL (ASSUMED),
    # remaining 11 stay OPEN -> R-BUT + R-KAT-AG evaluate (2 evaluated, 6 unknown).
    res_3r = build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="three_rural_assumed_only",
            timestamps_normalized_verified=True,
        ),
    )
    assert res_3r.evaluated_dockets == 2
    assert res_3r.unknown_eligibility_dockets == 6
    dim_3r = conn.execute(
        "SELECT subdivision_key, area_class, class_status, source_reference FROM dim_subdivision"
    ).fetchdf().set_index("subdivision_key")
    for r_sub in ASSUMED_RURAL_SUBDIVISIONS:
        assert (dim_3r.loc[r_sub, "area_class"], dim_3r.loc[r_sub, "class_status"]) == ("RURAL", "ASSUMED")
        assert "Client reply" not in str(dim_3r.loc[r_sub, "source_reference"])
    assert (dim_3r.loc["KATOL", "area_class"], dim_3r.loc["KATOL", "class_status"]) == ("OPEN", "OPEN")
    facts_3r = conn.execute(
        "SELECT docket_no, area_class_source FROM fct_dockets_enriched"
    ).fetchdf().set_index("docket_no")
    assert facts_3r.loc["R-BUT", "area_class_source"] == "SUBDIVISION_ASSUMED"
    assert facts_3r.loc["R-KAT-AG", "area_class_source"] == "AG_OVERRIDE_RURAL"
    assert facts_3r.loc["R-KAT-RES", "area_class_source"] == "SUBDIVISION_OPEN"
    cfg_3r = conn.execute(
        "SELECT config_value, rule_status FROM ops_rule_config WHERE config_key = 'r19_classification_scenario'"
    ).fetchone()
    assert cfg_3r == ("three_rural_assumed_only", "PROVISIONAL")

    # 3. Scenario A (6 rural / 8 urban): ALL classified subdivisions carry ASSUMED / SUBDIVISION_ASSUMED,
    # UNALLOCATED & NEW_UNKNOWN_DIV stay OPEN/UNALLOCATED.
    res_a = build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="scenario_a_six_rural",
            timestamps_normalized_verified=True,
        ),
    )
    assert res_a.evaluated_dockets == 6
    assert res_a.unknown_eligibility_dockets == 2

    dim_a = conn.execute("SELECT subdivision_key, area_class, class_status, source_reference FROM dim_subdivision").fetchdf().set_index("subdivision_key")
    assert (dim_a.loc["BUTIBORI", "area_class"], dim_a.loc["BUTIBORI", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_a.loc["KATOL", "area_class"], dim_a.loc["KATOL", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_a.loc["SAONER", "area_class"], dim_a.loc["SAONER", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_a.loc["UMRED", "area_class"], dim_a.loc["UMRED", "class_status"]) == ("RURAL", "ASSUMED")
    assert (dim_a.loc["DHARAMPETH", "area_class"], dim_a.loc["DHARAMPETH", "class_status"]) == ("URBAN", "ASSUMED")
    assert (dim_a.loc["UNALLOCATED", "area_class"], dim_a.loc["UNALLOCATED", "class_status"]) == ("UNALLOCATED", "UNALLOCATED")
    assert (dim_a.loc["NEW_UNKNOWN_DIV", "area_class"], dim_a.loc["NEW_UNKNOWN_DIV", "class_status"]) == ("OPEN", "OPEN")
    assert "Client reply" not in " ".join(dim_a["source_reference"].tolist())
    assert int((dim_a["class_status"] == "CONFIRMED").sum()) == 0

    facts_a = conn.execute(
        "SELECT docket_no, effective_area_class, area_class_source, is_within_standard FROM fct_dockets_enriched"
    ).fetchdf().set_index("docket_no")
    assert facts_a.loc["R-BUT", "area_class_source"] == "SUBDIVISION_ASSUMED"
    assert facts_a.loc["R-KAT-RES", "area_class_source"] == "SUBDIVISION_ASSUMED"
    assert bool(facts_a.loc["R-KAT-RES", "is_within_standard"]) is True
    assert facts_a.loc["R-KAT-AG", "area_class_source"] == "AG_OVERRIDE_RURAL"
    assert bool(facts_a.loc["R-DHA-RES", "is_within_standard"]) is False

    cfg_a = conn.execute(
        "SELECT config_value, rule_status FROM ops_rule_config WHERE config_key = 'r19_classification_scenario'"
    ).fetchone()
    assert cfg_a == ("scenario_a_six_rural", "PROVISIONAL")

    kpis_a = compute_docket_kpis(conn)
    assert kpis_a["evaluated_closed_count"] == 6
    assert kpis_a["within_std_count"] == 5  # R-BUT + R-KAT-RES + R-SAO-RES + R-UMR-RES + R-KAT-AG
    assert kpis_a["late_count"] == 1  # R-DHA-RES
    area_a = compute_urban_rural_comparison(conn).set_index("effective_area_class")
    assert int(area_a.loc["RURAL", "within_std_count"]) == 5
    assert int(area_a.loc["URBAN", "late_count"]) == 1

    # 4. Scenario B (3 rural / 11 urban): KATOL/SAONER/UMRED RES flip to URBAN (4h -> 10h late),
    # while R-KAT-AG stays RURAL (24h -> 10h within std)!
    res_b = build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff="2026-04-30 23:59:59",
            targets_path=TARGETS_FIXTURE,
            classification_scenario="scenario_b_three_rural",
            timestamps_normalized_verified=True,
        ),
    )
    assert res_b.evaluated_dockets == 6
    kpis_b = compute_docket_kpis(conn)
    assert kpis_b["within_std_count"] == 2  # R-BUT + R-KAT-AG only!
    assert kpis_b["late_count"] == 4  # R-KAT-RES, R-SAO-RES, R-UMR-RES, R-DHA-RES

    facts_b = conn.execute(
        "SELECT docket_no, effective_area_class, area_class_source, allowed_hours, is_within_standard FROM fct_dockets_enriched"
    ).fetchdf().set_index("docket_no")
    assert facts_b.loc["R-BUT", "area_class_source"] == "SUBDIVISION_ASSUMED"
    assert facts_b.loc["R-KAT-AG", "effective_area_class"] == "RURAL"
    assert facts_b.loc["R-KAT-AG", "area_class_source"] == "AG_OVERRIDE_RURAL"
    assert bool(facts_b.loc["R-KAT-AG", "is_within_standard"]) is True
    assert facts_b.loc["R-KAT-RES", "effective_area_class"] == "URBAN"
    assert float(facts_b.loc["R-KAT-RES", "allowed_hours"]) == 4.0

    # 4. Guard invalid scenario and UNALLOCATED override
    with pytest.raises(WarehouseContractError, match="Unsupported R19 classification_scenario"):
        build_warehouse_on_connection(
            conn,
            WarehouseBuildConfig(
                as_of_cutoff="2026-04-30 23:59:59",
                targets_path=TARGETS_FIXTURE,
                classification_scenario="invalid_scenario",  # type: ignore[arg-type]
            ),
        )
    with pytest.raises(WarehouseContractError, match="UNALLOCATED"):
        build_warehouse_on_connection(
            conn,
            WarehouseBuildConfig(
                as_of_cutoff="2026-04-30 23:59:59",
                targets_path=TARGETS_FIXTURE,
                subdivision_overrides={"UNALLOCATED": "RURAL"},
            ),
        )
    conn.close()


def test_r19_scenario_month_end_freeze_and_cli_flag(tmp_path: Path) -> None:
    """Verify April SoP invariance under identical scenario configs and CLI --classification-scenario."""
    import shutil
    import subprocess
    import sys

    apr_db = tmp_path / "apr.duckdb"
    oct_db = tmp_path / "oct.duckdb"

    with duckdb.connect(str(apr_db)) as c1:
        _create_upstream_fct_dockets(
            c1,
            [
                _row("FRZ-1", "2026-04-15 10:00:00", "2026-07-02 10:00:00", subdivision="KATOL", feeder="F-KAT-1", row_num=1),
                _row("FRZ-2", "2026-04-16 10:00:00", "2026-04-16 15:00:00", subdivision="KATOL", feeder="F-KAT-2", row_num=2),
            ],
        )
    shutil.copy2(apr_db, oct_db)

    p1 = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.warehouse",
            "--db",
            str(apr_db),
            "--cutoff",
            "2026-04-30 23:59:59",
            "--targets",
            str(TARGETS_FIXTURE),
            "--classification-scenario",
            "scenario_a_six_rural",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p1.returncode == 0, p1.stderr
    assert "scenario=scenario_a_six_rural" in p1.stdout

    p2 = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.warehouse",
            "--db",
            str(oct_db),
            "--cutoff",
            "2026-10-31 23:59:59",
            "--targets",
            str(TARGETS_FIXTURE),
            "--classification-scenario",
            "scenario_a_six_rural",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p2.returncode == 0, p2.stderr

    with duckdb.connect(str(apr_db), read_only=True) as ca, duckdb.connect(str(oct_db), read_only=True) as co:
        sop_a = ca.execute(
            "SELECT * FROM vw_sop_monthly_statement WHERE logged_year_month = '2026-04' ORDER BY nature_canonical"
        ).fetchdf()
        sop_o = co.execute(
            "SELECT * FROM vw_sop_monthly_statement WHERE logged_year_month = '2026-04' ORDER BY nature_canonical"
        ).fetchdf()
        pd.testing.assert_frame_equal(sop_a, sop_o)
