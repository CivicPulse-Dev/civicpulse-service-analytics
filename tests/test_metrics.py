"""Synthetic DuckDB tests for CivicPulse centralized analytical measures."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from metrics.definitions import (
    METRIC_REGISTRY,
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
from pipeline.feeder_events import get_feeder_event_rule_config, query_feeder_events
from pipeline.warehouse import WarehouseBuildConfig, build_warehouse_on_connection
from tests.test_warehouse import _create_upstream_fct_dockets, _row

TARGETS_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_targets_synthetic.csv"


def _build_fixture_db(
    rows: list[dict[str, object]],
    *,
    as_of_cutoff: str = "2026-10-31 23:59:59",
    subdivision_overrides: dict[str, str] | None = None,
    planned_shutdown_df: pd.DataFrame | None = None,
    timestamps_normalized_verified: bool = True,
) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    _create_upstream_fct_dockets(conn, rows)
    build_warehouse_on_connection(
        conn,
        WarehouseBuildConfig(
            as_of_cutoff=as_of_cutoff,
            targets_path=TARGETS_FIXTURE,
            subdivision_overrides=subdivision_overrides,
            planned_shutdown_df=planned_shutdown_df,
            timestamps_normalized_verified=timestamps_normalized_verified,
        ),
    )
    return conn


def test_metric_registry_documents_all_core_measures() -> None:
    """Central metric registry documents numerator, denominator, nulls, units, and rounding."""
    assert set(METRIC_REGISTRY.keys()) == {f"M-0{i}" for i in range(1, 10)}
    for mdef in METRIC_REGISTRY.values():
        assert mdef.numerator and mdef.denominator and mdef.eligibility
        assert mdef.null_handling and mdef.unit and mdef.rounding_policy


def test_empty_dataset_and_zero_denominator_safety() -> None:
    """Measures handle empty warehouses and filtered slices cleanly without division-by-zero."""
    conn = _build_fixture_db([])
    kpis = compute_docket_kpis(conn)
    assert kpis["volume_received"] == 0
    assert kpis["open_pending_count"] == 0
    assert kpis["pct_within_std_of_received"] is None
    assert kpis["pct_within_std_of_closed"] is None
    assert kpis["median_restoration_hours"] is None
    assert kpis["p90_restoration_hours"] is None
    assert compute_urban_rural_comparison(conn).empty
    assert compute_sop_monthly_statement(conn).empty
    assert compute_weekly_docket_position(conn).empty
    conn.close()


def test_median_p90_shift_change_sensitivity_and_sql_view_parity() -> None:
    """Verify exact Median, P90, shift-change split, and 1:1 parity with centralized SQL views."""
    # Durations in RURAL (HINGNA, NO SUPPLY 24h limit): 2h, 4h, 6h, 10h, 30h (30h closes at 16:00:00 shift change)
    rows = [
        _row("M1", "2026-07-01 09:00:00", "2026-07-01 11:00:00", feeder="F-1", row_num=1),  # 2h
        _row("M2", "2026-07-01 09:00:00", "2026-07-01 13:00:00", feeder="F-2", row_num=2),  # 4h
        _row("M3", "2026-07-01 09:00:00", "2026-07-01 15:00:00", feeder="F-3", row_num=3),  # 6h
        _row("M4", "2026-07-01 09:00:00", "2026-07-01 19:00:00", feeder="F-4", row_num=4),  # 10h
        _row("M5", "2026-07-01 10:00:00", "2026-07-02 16:00:00", feeder="F-5", row_num=5),  # 30h, 16:00 shift change (LATE)
    ]
    conn = _build_fixture_db(rows, as_of_cutoff="2026-07-31 23:59:59")

    kpi_all = compute_docket_kpis(conn, QueryFilter(shift_change_mode="ALL_EVALUATED"))
    assert kpi_all["volume_received"] == 5
    assert kpi_all["within_std_count"] == 4
    assert kpi_all["late_count"] == 1
    assert kpi_all["pct_within_std_of_received"] == 80.0
    assert kpi_all["median_restoration_hours"] == 6.0
    assert kpi_all["p90_restoration_hours"] == 22.0  # 0.90*(5-1)=3.6 -> 10 + 0.6*(30-10) = 22.0
    assert kpi_all["shift_change_close_count"] == 1

    kpi_no_sc = compute_docket_kpis(conn, QueryFilter(shift_change_mode="EXCLUDING_SHIFT_CHANGE"))
    assert kpi_no_sc["volume_received"] == 4
    assert kpi_no_sc["pct_within_std_of_received"] == 100.0
    assert kpi_no_sc["median_restoration_hours"] == 5.0  # median(2,4,6,10) = 5.0

    # Parity check against SQL view vw_docket_kpi_summary
    view_df = conn.execute(
        "SELECT * FROM vw_docket_kpi_summary WHERE effective_area_class = 'RURAL' AND shift_change_variant = 'ALL_EVALUATED'"
    ).fetchdf()
    assert float(view_df.loc[0, "median_restoration_hours"]) == kpi_all["median_restoration_hours"]
    assert float(view_df.loc[0, "p90_restoration_hours"]) == kpi_all["p90_restoration_hours"]
    assert float(view_df.loc[0, "pct_within_std_of_received"]) == kpi_all["pct_within_std_of_received"]

    # Missed standard R21 list returns only M5 without any PII columns
    missed = compute_missed_standard_list(conn)
    assert list(missed["docket_no"]) == ["M5"]
    assert missed.loc[0, "hours_beyond_standard"] == 6.0
    conn.close()


def test_monthly_sop_statement_month_end_freeze_reproducibility() -> None:
    """Loading May+ closures later never changes April's historical Monthly SoP statement (R23)."""
    apr_only = [
        _row("APR-WIN", "2026-04-10 10:00:00", "2026-04-10 14:00:00", subdivision="HINGNA", feeder="F-1", row_num=1),
        _row("APR-LATE", "2026-04-11 10:00:00", "2026-04-13 10:00:00", subdivision="HINGNA", feeder="F-2", row_num=2),
        # Pending at end of April 2026 (closed in May or still open during April run)
        _row("APR-PEND", "2026-04-29 18:00:00", None, subdivision="HINGNA", status="OPEN", feeder="F-3", row_num=3),
    ]
    conn_apr = _build_fixture_db(apr_only, as_of_cutoff="2026-04-30 23:59:59")
    sop_apr = compute_sop_monthly_statement(conn_apr, month="2026-04")
    conn_apr.close()

    # Later October rebuild where APR-PEND actually closed on 2026-05-05 (beyond April month_end!)
    after_oct = [
        _row("APR-WIN", "2026-04-10 10:00:00", "2026-04-10 14:00:00", subdivision="HINGNA", feeder="F-1", row_num=1),
        _row("APR-LATE", "2026-04-11 10:00:00", "2026-04-13 10:00:00", subdivision="HINGNA", feeder="F-2", row_num=2),
        _row("APR-PEND", "2026-04-29 18:00:00", "2026-05-05 09:00:00", subdivision="HINGNA", status="CLOSED", feeder="F-3", row_num=3),
        _row("OCT-1", "2026-10-05 09:00:00", "2026-10-05 11:00:00", subdivision="BUTIBORI", feeder="F-4", row_num=1),
    ]
    conn_oct = _build_fixture_db(after_oct, as_of_cutoff="2026-10-31 23:59:59")
    sop_apr_after = compute_sop_monthly_statement(conn_oct, month="2026-04")
    conn_oct.close()

    pd.testing.assert_frame_equal(sop_apr, sop_apr_after)
    assert int(sop_apr.loc[0, "received"]) == 3
    assert int(sop_apr.loc[0, "within_std"]) == 1
    assert int(sop_apr.loc[0, "late"]) == 1
    assert int(sop_apr.loc[0, "pending"]) == 1
    # Statement uses 2 decimal places per VUVL_report_formats.pdf p. 2 (1 / 3 * 100 = 33.33)
    assert float(sop_apr.loc[0, "pct_within_std"]) == 33.33


def test_weekly_stock_flow_daily_age_bands_and_urban_rural_ranking() -> None:
    """Verify brought_fwd + logged - closed == pending, age bands sum, and urban vs rural comparison."""
    rows = [
        # Mon 2026-04-06: logged 2 (1 closes Wed Apr 8, 1 stays open across Sunday Apr 12)
        _row("W1", "2026-04-06 10:00:00", "2026-04-08 12:00:00", subdivision="HINGNA", feeder="F-H1", row_num=1),
        _row("W2", "2026-04-06 11:00:00", None, subdivision="HINGNA", status="IN PROGRESS", feeder="F-H2", row_num=2),
        # Urban confirmed override on DHARAMPETH
        _row("U1", "2026-04-13 09:00:00", "2026-04-13 11:00:00", subdivision="DHARAMPETH", feeder="F-D1", row_num=3),
    ]
    conn = _build_fixture_db(
        rows,
        as_of_cutoff="2026-04-19 23:59:59",
        subdivision_overrides={"DHARAMPETH": "URBAN"},
    )

    weekly = compute_weekly_docket_position(conn)
    assert not weekly.empty
    assert (weekly["brought_fwd"] + weekly["logged"] - weekly["closed"] == weekly["pending"]).all()

    daily = compute_daily_backlog_trend(conn)
    age_sum = (
        daily["age_0_to_1d_count"]
        + daily["age_1_to_3d_count"]
        + daily["age_3_to_7d_count"]
        + daily["age_over_7d_count"]
    )
    assert (age_sum == daily["still_open_eod_count"]).all()

    comp = compute_urban_rural_comparison(conn).set_index("effective_area_class")
    assert set(comp.index) == {"RURAL", "URBAN"}
    assert len(compute_subdivision_ranking(conn)) == 2
    assert not compute_feeder_event_summary(conn).empty
    assert "feeder_cluster_gap_minutes" in get_feeder_event_rule_config(conn)
    assert len(query_feeder_events(conn, subdivision_key="HINGNA")) == 2
    conn.close()
