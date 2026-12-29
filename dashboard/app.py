"""CivicPulse operations dashboard (synthetic data for now)."""

import os
import sys
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))
from dashboard.database import ensure_synthetic_database  # noqa: E402
from metrics import (  # noqa: E402
    QueryFilter,
    compute_daily_backlog_trend,
    compute_docket_kpis,
    compute_subdivision_ranking,
)
from pipeline.synthetic_dev_db import is_verified_synthetic_dev_database  # noqa: E402

DEFAULT_DB = ROOT / "data" / "warehouse" / "civicpulse_synthetic_dev.duckdb"
DB_PATH = Path(os.environ.get("CIVICPULSE_DB", DEFAULT_DB))


def check_database():
    """Stop with a clear message if the database is unusable or empty."""
    try:
        with duckdb.connect(str(DB_PATH), read_only=True) as conn:
            query = "SELECT COUNT(logged_date_key) FROM fct_dockets_enriched"
            count = conn.execute(query).fetchone()[0]
            if count > 0:
                # Try every query once, so a missing column or table shows up here.
                options(conn, "nature_canonical")
                options(conn, "subdivision_key")
                compute_docket_kpis(conn)
                compute_subdivision_ranking(conn)
                compute_daily_backlog_trend(conn)
    except duckdb.Error:
        st.error("The database is invalid or incomplete. Please rebuild it.")
        st.stop()
    if count == 0:
        st.info("The database has no dockets yet.")
        st.stop()


def options(conn, column):
    """Return the sorted distinct values of one docket column."""
    query = f"SELECT DISTINCT {column} FROM fct_dockets_enriched ORDER BY 1"
    return [row[0] for row in conn.execute(query).fetchall()]


st.set_page_config(page_title="CivicPulse", layout="wide")
st.title("CivicPulse: Restoration Performance")
st.warning("Synthetic test data. These are not client figures.")

# A fresh server has no database, so build the synthetic one on first start.
if DB_PATH == DEFAULT_DB and not ensure_synthetic_database(DB_PATH):
    st.error("The synthetic database could not be built. Please reload the page.")
    st.stop()

if not DB_PATH.exists():
    st.error("No database. Run: python -m pipeline.synthetic_dev_db")
    st.stop()

check_database()
if not is_verified_synthetic_dev_database(DB_PATH):
    st.error("Only the verified synthetic database can be shown here.")
    st.stop()

with duckdb.connect(str(DB_PATH), read_only=True) as conn:
    first, last = conn.execute(
        "SELECT MIN(logged_date_key), MAX(logged_date_key) FROM fct_dockets_enriched"
    ).fetchone()
    cutoff = conn.execute(
        "SELECT CAST(MAX(as_of_cutoff_ts) AS DATE) FROM agg_daily_docket_position"
    ).fetchone()[0]
    last = max(last, cutoff)  # keep quiet days up to the reporting cutoff

    st.sidebar.header("Filters")
    dates = st.sidebar.date_input(
        "Logged between", (first, last), min_value=first, max_value=last
    )
    natures = st.sidebar.multiselect("Category", options(conn, "nature_canonical"))
    subdivisions = st.sidebar.multiselect(
        "Subdivision", options(conn, "subdivision_key")
    )

    if len(dates) != 2:
        st.info("Choose both a start date and an end date.")
        st.stop()

    filters = QueryFilter(
        start_date=dates[0],
        end_date=dates[1],
        natures=natures,
        subdivisions=subdivisions,
    )
    kpis = compute_docket_kpis(conn, filters)
    ranking = compute_subdivision_ranking(conn, filters)
    trend = compute_daily_backlog_trend(
        conn, dates[0], dates[1], subdivisions, natures
    )

received, open_now, within = st.columns(3)
received.metric("Dockets received", kpis["volume_received"])
open_now.metric("Still open", kpis["open_pending_count"])
pct = kpis["pct_within_std_of_received"]
within.metric("Within standard", "n/a" if pct is None else f"{pct:.1f}%")
st.caption("The percentage leaves out dockets whose standard is not yet known.")

st.subheader("Subdivision ranking (lowest within standard first)")

columns = {
    "subdivision_key": "Subdivision",
    "effective_area_class": "Area",
    "volume_received": "Received",
    "open_pending_count": "Open",
    "late_count": "Late",
    "pct_within_std_of_received": "Within standard (%)",
}
table = ranking[list(columns)].rename(columns=columns)
st.dataframe(table, hide_index=True)

# The daily table has no row for a quiet day, so add those days as zero.
days = pd.date_range(dates[0], dates[1])
trend["date_key"] = pd.to_datetime(trend["date_key"]).dt.normalize()
daily = trend.set_index("date_key").reindex(days, fill_value=0)
st.subheader("Daily dockets logged")
st.line_chart(daily["opened_count"], y_label="Dockets logged")
st.subheader("Backlog: dockets open at the end of each day")
st.caption(
    "Includes dockets logged before the start date, so it can differ "
    "from 'Still open' above."
)
st.line_chart(daily["still_open_eod_count"], y_label="Open dockets")

