"""Centralized feeder-fault event query helpers backed by DuckDB warehouse tables."""

from __future__ import annotations

import duckdb
import pandas as pd


def get_feeder_event_rule_config(conn: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """Return active feeder clustering and restoration rule settings from `ops_rule_config`."""
    rows = conn.execute(
        """
        SELECT config_key, config_value
        FROM ops_rule_config
        WHERE config_key IN (
            'feeder_cluster_gap_minutes',
            'event_restored_threshold_pct',
            'blank_feeder_inference_enabled'
        )
        ORDER BY config_key
        """
    ).fetchall()
    return {str(k): str(v) for k, v in rows}


def query_feeder_events(
    conn: duckdb.DuckDBPyConnection,
    subdivision_key: str | None = None,
    only_restored: bool = False,
) -> pd.DataFrame:
    """Fetch deterministic feeder-fault events from `fct_feeder_events` without duplicating SQL."""
    clauses: list[str] = []
    params: list[object] = []
    if subdivision_key is not None:
        clauses.append("subdivision_key = ?")
        params.append(subdivision_key.strip().upper())
    if only_restored:
        clauses.append("event_status = 'RESTORED'")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(
        f"""
        SELECT
            event_id,
            feeder_key,
            subdivision_key,
            effective_area_class,
            first_docket_ts,
            last_docket_ts,
            event_restored_ts,
            closed_docket_count,
            docket_count,
            ROUND(event_duration_hours, 2) AS event_duration_hours,
            allowed_hours,
            is_within_standard,
            has_inferred_dockets,
            restored_threshold_pct,
            rule_status,
            event_status
        FROM fct_feeder_events
        {where_sql}
        ORDER BY first_docket_ts, event_id
        """,
        params,
    ).fetchdf()


def query_feeder_event_kpis(
    conn: duckdb.DuckDBPyConnection,
    subdivision_key: str | None = None,
    effective_area_class: str | None = None,
) -> pd.DataFrame:
    """Query centralized feeder-event KPI aggregates from `vw_feeder_event_kpis`."""
    clauses: list[str] = []
    params: list[object] = []
    if subdivision_key is not None:
        clauses.append("subdivision_key = ?")
        params.append(subdivision_key.strip().upper())
    if effective_area_class is not None:
        clauses.append("effective_area_class = ?")
        params.append(effective_area_class.strip().upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(
        f"SELECT * FROM vw_feeder_event_kpis {where_sql}",
        params,
    ).fetchdf()
