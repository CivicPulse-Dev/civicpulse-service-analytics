"""Tests for the reproducible synthetic DuckDB development database generator."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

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
from pipeline.synthetic_dev_db import (
    SyntheticDatabaseError,
    generate_synthetic_dev_database,
    is_verified_synthetic_dev_database,
)


def test_synthetic_dev_database_supports_all_dashboard_queries(tmp_path: Path) -> None:
    """Synthetic dev DB builds cleanly and supports every required dashboard query dimension."""
    db_path, res = generate_synthetic_dev_database(output_db_path=tmp_path / "civicpulse_synthetic_dev.duckdb")
    assert db_path.is_file()
    assert is_verified_synthetic_dev_database(db_path) is True
    assert res.upstream_dockets_read == 28
    assert res.dockets_enriched_built == 28
    assert res.feeder_events_built >= 3
    assert res.unknown_eligibility_dockets >= 3  # SAONER, UMRED, UNALLOCATED
    assert res.open_pending_dockets >= 5

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        # 1. Overall KPIs & explicit SLA denominator reconciliation
        kpi_all = compute_docket_kpis(conn)
        kpi_no_sc = compute_docket_kpis(conn, QueryFilter(shift_change_mode="EXCLUDING_SHIFT_CHANGE"))
        assert kpi_all["volume_received"] == 28
        assert kpi_all["open_pending_count"] == 7
        assert kpi_all["pct_within_std_of_received"] == 52.0
        assert kpi_all["shift_change_close_count"] == 6
        assert kpi_no_sc["volume_received"] == 22

        # Verify dev DB explicitly marks its 5 assumed subdivisions ASSUMED (zero CONFIRMED)
        dim_sub = conn.execute(
            "SELECT subdivision_key, class_status FROM dim_subdivision"
        ).fetchdf().set_index("subdivision_key")
        for sub in ("BUTIBORI", "HINGNA", "KAMPTEE", "DHARAMPETH", "SADAR"):
            assert dim_sub.loc[sub, "class_status"] == "ASSUMED"
        assert int((dim_sub["class_status"] == "CONFIRMED").sum()) == 0
        assert conn.execute(
            "SELECT config_value, rule_status FROM ops_rule_config WHERE config_key = 'r19_classification_scenario'"
        ).fetchone() == ("three_rural_assumed_only", "PROVISIONAL")
        assert (
            kpi_all["eligible_received_count"]
            + kpi_all["unknown_eligibility_count"]
            + kpi_all["excluded_shutdown_count"]
            == kpi_all["volume_received"]
        )
        assert kpi_all["evaluated_closed_count"] == kpi_all["within_std_count"] + kpi_all["late_count"]
        assert kpi_all["eligible_received_count"] == (
            kpi_all["evaluated_closed_count"] + kpi_all["open_pending_evaluated_count"]
        )
        assert kpi_all["median_restoration_hours"] is not None
        assert kpi_all["p90_restoration_hours"] is not None

        # 2. Date range + category + area filters
        filtered = compute_docket_kpis(
            conn,
            QueryFilter(
                start_date="2026-05-01",
                end_date="2026-06-30",
                natures=["NO SUPPLY", "TRANSFORMER"],
                area_classes=["RURAL"],
            ),
        )
        assert filtered["volume_received"] > 0

        # 3. Urban vs rural + subdivision ranking + area-filtered trends + reports
        area_df = compute_urban_rural_comparison(conn)
        assert set(area_df["effective_area_class"]) == {"URBAN", "RURAL", "OPEN", "UNALLOCATED"}
        assert (
            area_df["eligible_received_count"]
            + area_df["unknown_eligibility_count"]
            + area_df["excluded_shutdown_count"]
            == area_df["volume_received"]
        ).all()

        ranking_df = compute_subdivision_ranking(conn)
        assert len(ranking_df) >= 7
        assert "eligible_received_count" in ranking_df.columns
        assert "evaluated_closed_count" in ranking_df.columns

        daily_df = compute_daily_backlog_trend(conn)
        assert not daily_df.empty
        assert (
            daily_df["age_0_to_1d_count"]
            + daily_df["age_1_to_3d_count"]
            + daily_df["age_3_to_7d_count"]
            + daily_df["age_over_7d_count"]
            == daily_df["still_open_eod_count"]
        ).all()

        # Area-filtered daily trend sums disjointly across all classes without double counting
        rural_daily = compute_daily_backlog_trend(conn, area_classes=["RURAL"])
        assert not rural_daily.empty
        disjoint_sum = sum(
            int(compute_daily_backlog_trend(conn, area_classes=[cls])["still_open_eod_count"].sum())
            for cls in ("URBAN", "RURAL", "OPEN", "UNALLOCATED")
        )
        assert disjoint_sum == int(daily_df["still_open_eod_count"].sum())

        weekly_df = compute_weekly_docket_position(conn)
        assert (weekly_df["brought_fwd"] + weekly_df["logged"] - weekly_df["closed"] == weekly_df["pending"]).all()
        partial_rows = weekly_df[weekly_df["week_ending_date"] == pd.Timestamp("2026-08-02")]
        assert not partial_rows.empty
        assert partial_rows["is_partial_week"].all()
        assert (partial_rows["effective_week_end_date"] == pd.Timestamp("2026-07-31")).all()

        sop_df = compute_sop_monthly_statement(conn)
        assert len(sop_df["logged_year_month"].unique()) == 5
        apr_meter = sop_df[(sop_df["logged_year_month"] == "2026-04") & (sop_df["nature_canonical"] == "METER")].iloc[0]
        assert int(apr_meter["pending"]) == 1  # SYN-DEV-0007 closed in May stays pending in April SoP

        assert not compute_feeder_event_summary(conn).empty
        assert not compute_missed_standard_list(conn).empty
    finally:
        conn.close()


def test_synthetic_dev_db_cli_runs_cleanly_and_requires_overwrite(tmp_path: Path) -> None:
    """Running CLI succeeds on fresh target, blocks accidental overwrite, and allows --overwrite."""
    out_db = tmp_path / "cli_dev.duckdb"
    proc = subprocess.run(
        [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(out_db)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "[SYNTHETIC_DEV_DB]" in proc.stdout
    assert out_db.is_file()

    blocked = subprocess.run(
        [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(out_db)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert blocked.returncode != 0
    assert "overwrite" in blocked.stderr.lower()

    refreshed = subprocess.run(
        [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(out_db), "--overwrite"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert refreshed.returncode == 0
    assert "[SYNTHETIC_DEV_DB] Created" in refreshed.stdout


def test_synthetic_dev_db_protects_reserved_non_synthetic_and_failed_targets(tmp_path: Path) -> None:
    """Refuse civicpulse.duckdb, arbitrary DBs/files even with --overwrite, and keep DB intact on build errors."""
    for sub in ("raw", "clean", "quarantine", "warehouse"):
        (tmp_path / "data" / sub).mkdir(parents=True, exist_ok=True)

    # 1. Reserved production/client path is always blocked, even if non-existent and overwrite=True
    reserved_prod = tmp_path / "data" / "warehouse" / "civicpulse.duckdb"
    with pytest.raises(SyntheticDatabaseError, match="reserved"):
        generate_synthetic_dev_database(
            output_db_path=reserved_prod,
            project_root=tmp_path,
            overwrite=True,
        )
    assert not reserved_prod.exists()

    # 2. Existing DuckDB with non-synthetic batch data must NEVER be overwritten even with overwrite=True
    real_like_db = tmp_path / "client_like.duckdb"
    real_conn = duckdb.connect(str(real_like_db))
    real_conn.execute(
        """
        CREATE TABLE ops_rule_config (config_key VARCHAR PRIMARY KEY, config_value VARCHAR);
        CREATE TABLE fct_dockets (
            docket_no VARCHAR PRIMARY KEY,
            source_file VARCHAR NOT NULL,
            load_batch_id VARCHAR NOT NULL
        );
        INSERT INTO ops_rule_config VALUES ('as_of_cutoff_ts', '2026-10-31 23:59:59');
        INSERT INTO fct_dockets VALUES ('VUVL-9001', 'REAL_VUVL_OCT.csv', 'prod_batch_1');
        """
    )
    real_conn.close()
    original_size = real_like_db.stat().st_size

    with pytest.raises(SyntheticDatabaseError, match="not positively identified"):
        generate_synthetic_dev_database(output_db_path=real_like_db, overwrite=True)
    assert real_like_db.stat().st_size == original_size

    # 3. Arbitrary non-DuckDB file + sibling WAL must NEVER be overwritten or deleted
    non_duckdb = tmp_path / "notes.duckdb"
    non_duckdb_wal = tmp_path / "notes.duckdb.wal"
    non_duckdb.write_bytes(b"important local content")
    non_duckdb_wal.write_bytes(b"preserve wal bytes")
    with pytest.raises(SyntheticDatabaseError, match="not positively identified"):
        generate_synthetic_dev_database(output_db_path=non_duckdb, overwrite=True)
    assert non_duckdb.read_bytes() == b"important local content"
    assert non_duckdb_wal.read_bytes() == b"preserve wal bytes"

    # 4. Failed temp build during explicit overwrite preserves existing verified synthetic DB cleanly
    syn_db = tmp_path / "safe_syn.duckdb"
    generate_synthetic_dev_database(output_db_path=syn_db)
    before_bytes = syn_db.read_bytes()
    with pytest.raises(Exception):
        generate_synthetic_dev_database(
            output_db_path=syn_db,
            as_of_cutoff="not-a-valid-timestamp",
            overwrite=True,
        )
    assert syn_db.read_bytes() == before_bytes
    assert not list(tmp_path.glob(".*.tmp.duckdb*"))
