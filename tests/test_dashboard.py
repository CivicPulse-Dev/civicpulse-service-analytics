"""Tests for how the dashboard handles unusable databases."""

import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "dashboard" / "app.py")

def run_app(monkeypatch, db_path):
    """Run the dashboard against the given database file."""
    monkeypatch.setenv("CIVICPULSE_DB", str(db_path))
    return AppTest.from_file(APP).run(timeout=30)


def test_untrusted_empty_table_is_rejected(tmp_path, monkeypatch):
    db_path = tmp_path / "empty.duckdb"
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            "CREATE TABLE fct_dockets_enriched "
            "(logged_date_key DATE, nature_canonical VARCHAR, subdivision_key VARCHAR)"
        )
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert "synthetic" in app.error[0].value
    assert len(app.info) == 0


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


@pytest.fixture(scope="module")
def sample_db(tmp_path_factory):
    """Build the synthetic database once for the chart tests."""
    db_path = tmp_path_factory.mktemp("db") / "sample.duckdb"
    subprocess.run(
        [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(db_path)],
        cwd=ROOT,
        check=True,
    )
    return db_path


def chart_count(app):
    return len(app.get("vega_lite_chart"))


def test_both_trend_charts_are_shown(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    assert not app.exception
    assert chart_count(app) == 2


def test_quiet_day_keeps_its_backlog(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    day = date(2026, 3, 21)
    app.sidebar.date_input[0].set_value((day, day)).run(timeout=30)
    assert not app.exception
    assert app.metric[0].value == "0"
    assert chart_count(app) == 2


def test_filters_with_no_match_do_not_crash(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    day = date(2026, 3, 5)
    app.sidebar.date_input[0].set_value((day, day))
    app.sidebar.multiselect[0].select("METER")
    app.run(timeout=30)
    assert not app.exception
    assert app.metric[0].value == "0"


def shown_values(app):
    """Return the three headline figures as text."""
    return [metric.value for metric in app.metric]


def test_headline_figures_without_filters(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    assert shown_values(app) == ["28", "7", "52.0%"]


def test_category_and_subdivision_filters(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    app.sidebar.multiselect[0].select("NO SUPPLY")
    app.sidebar.multiselect[1].select("HINGNA")
    app.run(timeout=30)
    assert not app.exception
    assert shown_values(app) == ["4", "1", "50.0%"]


def test_ranking_lists_lowest_first(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    table = app.dataframe[0].value
    assert list(table["Subdivision"][:2]) == ["KAMPTEE", "HINGNA"]
    shown = table["Within standard (%)"]
    percentages = shown[shown != "n/a"].str.rstrip("%").astype(float)
    assert percentages.is_monotonic_increasing


def test_percentages_use_one_decimal_place(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    shown = app.dataframe[0].value["Within standard (%)"]
    assert shown.iloc[0] == "33.3%"
    assert "n/a" in list(shown)


def test_caption_states_what_percentage_is_out_of(sample_db, monkeypatch):
    app = run_app(monkeypatch, sample_db)
    assert "25 dockets" in app.caption[0].value
    assert "28 received" in app.caption[0].value







