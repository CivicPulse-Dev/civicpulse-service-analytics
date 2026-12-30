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
from pipeline.warehouse import R19ClassificationScenario, WarehouseBuildConfig, build_warehouse_on_connection
from tests.test_warehouse import _create_upstream_fct_dockets, _row

TARGETS_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_targets_synthetic.csv"


def _build_fixture_db(
    rows: list[dict[str, object]],
    *,
    as_of_cutoff: str = "2026-10-31 23:59:59",
    classification_scenario: R19ClassificationScenario = "three_rural_assumed_only",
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
            classification_scenario=classification_scenario,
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


def test_sla_denominator_reconciliation_across_sql_and_python() -> None:
    """Explicitly reconcile received, eligible, closed, open, unknown, and shutdown denominators."""
    rows = [
        # Eligible RURAL (HINGNA): 1 within_std, 1 late, 1 open_pending_evaluated -> eligible_received=3, closed=2
        _row("E1", "2026-05-05 09:00:00", "2026-05-05 12:00:00", subdivision="HINGNA", feeder="F-E1", row_num=1),
        _row("E2", "2026-05-06 09:00:00", "2026-05-08 09:00:00", subdivision="HINGNA", feeder="F-E2", row_num=2),
        _row("E3", "2026-05-07 09:00:00", None, subdivision="HINGNA", status="OPEN", feeder="F-E3", row_num=3),
        # Unknown eligibility OPEN subdivision (SAONER, non-AG): 1 closed + 1 open -> unknown_eligibility=2
        _row("UNK1", "2026-05-08 09:00:00", "2026-05-08 11:00:00", subdivision="SAONER", feeder="F-U1", row_num=4),
        _row("UNK2", "2026-05-09 09:00:00", None, subdivision="SAONER", status="OPEN", feeder="F-U2", row_num=5),
        # Confirmed planned shutdown in HINGNA -> excluded_shutdown=1
        _row("SD1", "2026-05-10 10:30:00", "2026-05-10 11:30:00", subdivision="HINGNA", feeder="F-SD", row_num=6),
    ]
    shutdowns = pd.DataFrame(
        [
            {
                "shutdown_id": "PS-DENOM-1",
                "feeder_key": "F-SD",
                "subdivision_key": "HINGNA",
                "shutdown_start_ts": "2026-05-10 10:00:00",
                "shutdown_end_ts": "2026-05-10 12:00:00",
                "source_reference": "SYNTHETIC_SHUTDOWN_DENOM",
            }
        ]
    )
    conn = _build_fixture_db(rows, as_of_cutoff="2026-05-31 23:59:59", planned_shutdown_df=shutdowns)

    kpi = compute_docket_kpis(conn)
    assert kpi["volume_received"] == 6
    assert kpi["eligible_received_count"] == 3
    assert kpi["evaluated_closed_count"] == 2
    assert kpi["open_pending_evaluated_count"] == 1
    assert kpi["open_pending_count"] == 2  # E3 (evaluated) + UNK2 (unknown eligibility)
    assert kpi["within_std_count"] == 1
    assert kpi["late_count"] == 1
    assert kpi["unknown_eligibility_count"] == 2
    assert kpi["excluded_shutdown_count"] == 1
    assert (
        kpi["eligible_received_count"] + kpi["unknown_eligibility_count"] + kpi["excluded_shutdown_count"]
        == kpi["volume_received"]
    )
    assert kpi["eligible_received_count"] == kpi["evaluated_closed_count"] + kpi["open_pending_evaluated_count"]
    assert kpi["evaluated_closed_count"] == kpi["within_std_count"] + kpi["late_count"]
    assert kpi["pct_within_std_of_received"] == 33.3  # 1 / 3 * 100
    assert kpi["pct_within_std_of_closed"] == 50.0    # 1 / 2 * 100

    # Parity across SQL views vw_docket_kpi_summary, vw_subdivision_performance, and Python tables
    vw_kpi = conn.execute(
        "SELECT * FROM vw_docket_kpi_summary WHERE effective_area_class = 'RURAL' AND shift_change_variant = 'ALL_EVALUATED'"
    ).fetchdf().iloc[0]
    assert int(vw_kpi["eligible_received_count"]) == 3
    assert int(vw_kpi["evaluated_closed_count"]) == 2
    assert int(vw_kpi["excluded_shutdown_count"]) == 1
    assert float(vw_kpi["pct_within_std_of_received"]) == 33.3
    assert float(vw_kpi["pct_within_std_of_closed"]) == 50.0

    area_rural = compute_urban_rural_comparison(conn).set_index("effective_area_class").loc["RURAL"]
    assert int(area_rural["eligible_received_count"]) == 3
    assert int(area_rural["evaluated_closed_count"]) == 2
    assert float(area_rural["pct_within_std_of_closed"]) == 50.0

    rank_hingna = compute_subdivision_ranking(conn).set_index("subdivision_key").loc["HINGNA"]
    vw_hingna = conn.execute(
        "SELECT * FROM vw_subdivision_performance WHERE subdivision_key = 'HINGNA'"
    ).fetchdf().iloc[0]
    assert int(rank_hingna["eligible_received_count"]) == int(vw_hingna["eligible_received_count"]) == 3
    assert int(rank_hingna["evaluated_closed_count"]) == int(vw_hingna["evaluated_closed_count"]) == 2
    assert float(rank_hingna["pct_within_std_of_closed"]) == float(vw_hingna["pct_within_std_of_closed"]) == 50.0

    sop_may = compute_sop_monthly_statement(conn, month="2026-05").iloc[0]
    assert int(sop_may["total_logged_in_scope"]) == 6
    assert int(sop_may["received"]) == int(sop_may["eligible_received_count"]) == 3
    assert int(sop_may["evaluated_closed_count"]) == 2
    assert int(sop_may["unknown_eligibility"]) == 2
    assert int(sop_may["excluded_shutdown"]) == 1
    assert float(sop_may["pct_within_std"]) == 33.33

    feeder_kpis = compute_feeder_event_summary(conn).set_index("subdivision_key")
    assert int(feeder_kpis.loc["HINGNA", "eligible_event_count"]) == 3
    assert int(feeder_kpis.loc["HINGNA", "evaluated_restored_event_count"]) == 2
    assert int(feeder_kpis.loc["SAONER", "unknown_eligibility_event_count"]) == 2
    conn.close()


def test_daily_area_filter_ag_override_no_double_counting_and_partial_week_parity() -> None:
    """Validate daily effective_area_class filtering (incl. AG_OVERRIDE), SQL/Python parity, and partial weeks."""
    rows = [
        # DHARAMPETH RES -> URBAN (open from Apr 13 through cutoff Apr 17 15:00)
        _row("DU1", "2026-04-13 09:00:00", None, subdivision="DHARAMPETH", status="OPEN", cons_cat="RES", feeder="F-DU", row_num=1),
        # DHARAMPETH AG -> RURAL via AG_OVERRIDE (same subdivision, closes Apr 15 11:00)
        _row("DA1", "2026-04-13 10:00:00", "2026-04-15 11:00:00", subdivision="DHARAMPETH", cons_cat="AG", feeder="F-DA", row_num=2),
        # KATOL AG -> RURAL via AG_OVERRIDE inside an OPEN subdivision (open across cutoff Apr 17)
        _row("KA1", "2026-04-14 08:00:00", None, subdivision="KATOL", status="OPEN", cons_cat="AG", feeder="F-KA", row_num=3),
        # Full week prior docket on Apr 10 (week ending Apr 12) so full vs partial week flags are both tested
        _row("H0", "2026-04-10 09:00:00", None, subdivision="HINGNA", status="OPEN", cons_cat="RES", feeder="F-H0", row_num=4),
    ]
    conn = _build_fixture_db(
        rows,
        as_of_cutoff="2026-04-17 15:00:00",  # Friday mid-afternoon -> partial week for 2026-04-19!
        subdivision_overrides={"DHARAMPETH": "URBAN"},
    )

    rural_trend = compute_daily_backlog_trend(conn, area_classes=["RURAL"]).set_index("date_key")
    # Parity against direct SQL on fct_dockets_enriched for effective_area_class = 'RURAL'
    assert int(rural_trend.loc[pd.Timestamp("2026-04-13"), "opened_count"]) == 1   # DA1 only (not DU1!)
    assert int(rural_trend.loc[pd.Timestamp("2026-04-14"), "opened_count"]) == 1   # KA1 (AG override in KATOL)
    assert int(rural_trend.loc[pd.Timestamp("2026-04-14"), "still_open_eod_count"]) == 3  # H0 + DA1 + KA1
    assert int(rural_trend.loc[pd.Timestamp("2026-04-15"), "closed_count"]) == 1   # DA1 closed
    assert int(rural_trend.loc[pd.Timestamp("2026-04-17"), "still_open_eod_count"]) == 2  # H0 + KA1

    sql_rural_apr17 = conn.execute(
        """
        SELECT COUNT(*)
        FROM fct_dockets_enriched
        WHERE effective_area_class = 'RURAL'
          AND logged_at_ts <= TIMESTAMP '2026-04-17 15:00:00'
          AND (closed_at_ts IS NULL OR closed_at_ts > TIMESTAMP '2026-04-17 15:00:00')
        """
    ).fetchone()[0]
    assert int(rural_trend.loc[pd.Timestamp("2026-04-17"), "still_open_eod_count"]) == int(sql_rural_apr17)

    # Zero double counting: sum across disjoint effective_area_classes == unfiltered total for every day
    all_trend = compute_daily_backlog_trend(conn).set_index("date_key")
    urban_trend = compute_daily_backlog_trend(conn, area_classes=["URBAN"]).set_index("date_key")
    combined_eod = rural_trend["still_open_eod_count"].add(urban_trend["still_open_eod_count"], fill_value=0)
    assert (combined_eod == all_trend["still_open_eod_count"]).all()

    # Weekly position preserves brought_fwd + logged - closed = pending even for split-area DHARAMPETH
    weekly = compute_weekly_docket_position(conn)
    assert (weekly["brought_fwd"] + weekly["logged"] - weekly["closed"] == weekly["pending"]).all()

    full_wk = weekly[weekly["week_ending_date"] == pd.Timestamp("2026-04-12")].iloc[0]
    assert bool(full_wk["is_partial_week"]) is False
    assert pd.Timestamp(full_wk["effective_week_end_date"]) == pd.Timestamp("2026-04-12")
    assert pd.Timestamp(full_wk["effective_reporting_cutoff_ts"]) == pd.Timestamp("2026-04-12 23:59:59")

    part_wk = weekly[weekly["week_ending_date"] == pd.Timestamp("2026-04-19")]
    assert not part_wk.empty
    assert part_wk["is_partial_week"].all()
    assert (part_wk["effective_week_end_date"] == pd.Timestamp("2026-04-17")).all()
    assert (part_wk["effective_reporting_cutoff_ts"] == pd.Timestamp("2026-04-17 15:00:00")).all()
    assert (part_wk["as_of_cutoff_ts"] == pd.Timestamp("2026-04-17 15:00:00")).all()
    assert int(part_wk["subdivision_key"].eq("DHARAMPETH").sum()) == 1
    dhar_wk = part_wk[part_wk["subdivision_key"] == "DHARAMPETH"].iloc[0]
    assert int(dhar_wk["logged"]) == 2 and int(dhar_wk["closed"]) == 1 and int(dhar_wk["pending"]) == 1
    conn.close()


def test_query_filter_combinations_unverified_timestamps_and_shutdown_guards() -> None:
    """Verify QueryFilter across KPIs/trends, unverified shift-change guard, shutdown guard, and SQL parity."""
    rows = [
        _row("U1", "2026-06-10 08:00:00", "2026-06-10 16:00:00", subdivision="HINGNA", nature="NO SUPPLY", feeder="F-U1", row_num=1),  # 8h within 24h; 16:00 close
        _row("U2", "2026-06-11 09:00:00", "2026-06-13 09:00:00", subdivision="HINGNA", nature="NO SUPPLY", feeder="F-U2", row_num=2),  # 48h late
        _row("U3", "2026-06-12 09:00:00", "2026-06-12 11:00:00", subdivision="DHARAMPETH", nature="VOLTAGE", cons_cat="RES", feeder="F-U3", row_num=3),  # URBAN 2h within
        _row("U4", "2026-06-12 10:00:00", "2026-06-12 13:00:00", subdivision="DHARAMPETH", nature="VOLTAGE", cons_cat="AG", feeder="F-U4", row_num=4),   # AG_OVERRIDE RURAL 3h within
    ]
    # Build with timestamps_normalized_verified=False and empty planned_shutdown_df
    conn = _build_fixture_db(
        rows,
        as_of_cutoff="2026-06-30 23:59:59",
        subdivision_overrides={"DHARAMPETH": "URBAN"},
        planned_shutdown_df=None,
        timestamps_normalized_verified=False,
    )

    # 1. Unverified timestamps never exclude 16:00 closures even in EXCLUDING_SHIFT_CHANGE mode
    kpi_all = compute_docket_kpis(conn, QueryFilter(shift_change_mode="ALL_EVALUATED"))
    kpi_excl = compute_docket_kpis(conn, QueryFilter(shift_change_mode="EXCLUDING_SHIFT_CHANGE"))
    assert kpi_all["unverified_timestamp_close_count"] == 4
    assert kpi_all["shift_change_close_count"] == 0
    assert kpi_all["volume_received"] == kpi_excl["volume_received"] == 4
    assert kpi_all["provisional_shutdown_unchecked_count"] == 4

    # Parity with vw_docket_kpi_summary for BOTH variants on RURAL
    vw_excl = conn.execute(
        "SELECT volume_received, within_std_count, pct_within_std_of_received FROM vw_docket_kpi_summary "
        "WHERE effective_area_class = 'RURAL' AND shift_change_variant = 'EXCLUDING_SHIFT_CHANGE'"
    ).fetchone()
    rural_excl = compute_docket_kpis(conn, QueryFilter(area_classes=["RURAL"], shift_change_mode="EXCLUDING_SHIFT_CHANGE"))
    assert (rural_excl["volume_received"], rural_excl["within_std_count"], rural_excl["pct_within_std_of_received"]) == (
        int(vw_excl[0]), int(vw_excl[1]), float(vw_excl[2])
    )

    # 2. require_confirmed_shutdown_check=True with missing shutdown list yields zero evaluated rows
    req_chk = compute_docket_kpis(conn, QueryFilter(require_confirmed_shutdown_check=True))
    assert req_chk["volume_received"] == 0
    assert req_chk["pct_within_std_of_received"] is None
    assert req_chk["median_restoration_hours"] is None
    assert req_chk["p90_restoration_hours"] is None

    # 3. Deterministic tie-breaking on filtered compute_subdivision_ranking (DHARAMPETH RURAL before URBAN)
    ranked_dhar = compute_subdivision_ranking(conn, QueryFilter(subdivisions=["DHARAMPETH"], natures=["VOLTAGE"]))
    assert list(ranked_dhar["effective_area_class"]) == ["RURAL", "URBAN"]

    # 4. compute_daily_backlog_trend supports QueryFilter (positional & keyword) and rejects invalid modes
    qf_trend = QueryFilter(start_date="2026-06-11", end_date="2026-06-12", area_classes=["RURAL"])
    t_pos = compute_daily_backlog_trend(conn, qf_trend)
    t_kw = compute_daily_backlog_trend(conn, filters=qf_trend)
    pd.testing.assert_frame_equal(t_pos, t_kw)
    assert int(t_pos["opened_count"].sum()) == 2  # U2 (Jun 11) + U4 AG_OVERRIDE (Jun 12)

    with pytest.raises(ValueError, match="shift_change_mode"):
        compute_daily_backlog_trend(conn, filters=QueryFilter(shift_change_mode="EXCLUDING_SHIFT_CHANGE"))
    with pytest.raises(ValueError, match="require_confirmed_shutdown_check"):
        compute_daily_backlog_trend(conn, filters=QueryFilter(require_confirmed_shutdown_check=True))
    conn.close()
