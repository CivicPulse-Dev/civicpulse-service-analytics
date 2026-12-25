"""CivicPulse operations dashboard (synthetic data for now)."""

import sys
from pathlib import Path

import duckdb
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))

from metrics import compute_docket_kpis  # noqa: E402

DB_PATH = ROOT / "data" / "warehouse" / "civicpulse_synthetic_dev.duckdb"

st.set_page_config(page_title="CivicPulse", layout="wide")
st.title("CivicPulse: Restoration Performance")
st.warning("Synthetic test data. These are not client figures.")

if not DB_PATH.exists():
    st.error("No database. Run: python -m pipeline.synthetic_dev_db")
    st.stop()

with duckdb.connect(str(DB_PATH), read_only=True) as conn:
    kpis = compute_docket_kpis(conn)

received, open_now, within = st.columns(3)
received.metric("Dockets received", kpis["volume_received"])
open_now.metric("Still open", kpis["open_pending_count"])
pct = kpis["pct_within_std_of_received"]
within.metric("Within standard", "n/a" if pct is None else f"{pct:.1f}%")
st.caption("The percentage leaves out dockets whose standard is not yet known.")