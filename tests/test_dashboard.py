"""Tests for how the dashboard handles unusable databases."""

from pathlib import Path

import duckdb
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "dashboard" / "app.py")


def run_app(monkeypatch, db_path):
    """Run the dashboard against the given database file."""
    monkeypatch.setenv("CIVICPULSE_DB", str(db_path))
    return AppTest.from_file(APP).run(timeout=30)


def test_empty_table_shows_message(tmp_path, monkeypatch):
    db_path = tmp_path / "empty.duckdb"
    with duckdb.connect(str(db_path)) as conn:
        conn.execute("CREATE TABLE fct_dockets_enriched (logged_date_key DATE)")
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert "no dockets" in app.info[0].value


def test_missing_table_shows_error(tmp_path, monkeypatch):
    db_path = tmp_path / "incomplete.duckdb"
    duckdb.connect(str(db_path)).close()
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert "incomplete" in app.error[0].value


def test_missing_file_shows_error(tmp_path, monkeypatch):
    app = run_app(monkeypatch, tmp_path / "none.duckdb")
    assert not app.exception
    assert "No database" in app.error[0].value

def test_missing_column_shows_error(tmp_path, monkeypatch):
    db_path = tmp_path / "partial.duckdb"
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            "CREATE TABLE fct_dockets_enriched AS "
            "SELECT DATE '2026-07-01' AS logged_date_key"
        )
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert "incomplete" in app.error[0].value

