"""Make sure the public dashboard only ever uses a synthetic database."""

import subprocess
import sys
import time
from pathlib import Path

import tempfile
from functools import lru_cache
import duckdb

from pipeline.synthetic_dev_db import is_verified_synthetic_dev_database

ROOT = Path(__file__).resolve().parent.parent


def ensure_synthetic_database(db_path, attempts=3, wait_seconds=2):
    """Build the synthetic database if needed. Return True only if verified."""
    command = [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(db_path)]
    for _ in range(attempts):
        if is_verified_synthetic_dev_database(db_path):
            return True
        try:
            subprocess.run(command, cwd=ROOT, check=True)
        except (subprocess.CalledProcessError, OSError):
            # Another visitor may be building it right now, so wait and recheck.
            time.sleep(wait_seconds)
    return is_verified_synthetic_dev_database(db_path)

# Every table the dashboard reads figures from.
USED_TABLES = (
    "fct_dockets_enriched",
    "agg_daily_docket_position",
    "dim_subdivision",
    "dim_category",
)


def table_contents(db_path, table):
    """Return one table's column types and its rows in a fixed order."""
    with duckdb.connect(str(db_path), read_only=True) as conn:
        columns = conn.execute(f"DESCRIBE {table}").fetchall()
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY ALL").fetchall()
    return columns, rows


@lru_cache(maxsize=1)
def reference_rows():
    """Build a fresh synthetic database once and remember its tables."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "reference.duckdb"
        if not ensure_synthetic_database(path):
            raise RuntimeError("Could not build the reference database.")
        return {table: table_contents(path, table) for table in USED_TABLES}


def is_trusted_database(db_path):
    """True only if every table used matches freshly generated synthetic data."""
    if not is_verified_synthetic_dev_database(db_path):
        return False
    try:
        _, marker = table_contents(db_path, "_synthetic_dev_metadata")
        if len(marker) != 1:  # exactly one synthetic marker row
            return False
        expected = reference_rows()
        return all(table_contents(db_path, t) == expected[t] for t in USED_TABLES)
    except (duckdb.Error, RuntimeError):
        return False
