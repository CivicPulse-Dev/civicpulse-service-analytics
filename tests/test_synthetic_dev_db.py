"""Tests for the reproducible synthetic DuckDB development database generator."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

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
from pipeline.synthetic_dev_db import generate_synthetic_dev_database


def test_synthetic_dev_database_supports_all_dashboard_queries(tmp_path: Path) -> None:
    """Synthetic dev DB builds cleanly and supports every required dashboard query dimension."""
    db_path, res = generate_synthetic_dev_database(output_db_path=tmp_path / "civicpulse_synthetic_dev.duckdb")
    assert db_path.is_file()
    assert res.upstream_dockets_read == 28
    assert res.dockets_enriched_built == 28
    assert res.feeder_events_built >= 3
    assert res.unknown_eligibility_dockets >= 3  # SAONER, UMRED, UNALLOCATED
    assert res.open_pending_dockets >= 5

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        # 1. Overall KPIs (all evaluated vs excluding shift change)
        kpi_all = compute_docket_kpis(conn)
        kpi_no_sc = compute_docket_kpis(conn, QueryFilter(shift_change_mode="EXCLUDING_SHIFT_CHANGE"))
        assert kpi_all["volume_received"] == 28
        assert kpi_all["shift_change_close_count"] == 6
        assert kpi_no_sc["volume_received"] == 22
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

        # 3. Urban vs rural + subdivision ranking + trends + reports
        area_df = compute_urban_rural_comparison(conn)
        assert set(area_df["effective_area_class"]) == {"URBAN", "RURAL", "OPEN", "UNALLOCATED"}

        ranking_df = compute_subdivision_ranking(conn)
        assert len(ranking_df) >= 7

        daily_df = compute_daily_backlog_trend(conn)
        assert not daily_df.empty
        assert (
            daily_df["age_0_to_1d_count"]
            + daily_df["age_1_to_3d_count"]
            + daily_df["age_3_to_7d_count"]
            + daily_df["age_over_7d_count"]
            == daily_df["still_open_eod_count"]
        ).all()

        weekly_df = compute_weekly_docket_position(conn)
        assert (weekly_df["brought_fwd"] + weekly_df["logged"] - weekly_df["closed"] == weekly_df["pending"]).all()

        sop_df = compute_sop_monthly_statement(conn)
        assert len(sop_df["logged_year_month"].unique()) == 5
        apr_meter = sop_df[(sop_df["logged_year_month"] == "2026-04") & (sop_df["nature_canonical"] == "METER")].iloc[0]
        assert int(apr_meter["pending"]) == 1  # SYN-DEV-0007 closed in May stays pending in April SoP

        assert not compute_feeder_event_summary(conn).empty
        assert not compute_missed_standard_list(conn).empty
    finally:
        conn.close()


def test_synthetic_dev_db_cli_runs_cleanly(tmp_path: Path) -> None:
    """Running `python -m pipeline.synthetic_dev_db --output ...` exits 0 without confidential data."""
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
