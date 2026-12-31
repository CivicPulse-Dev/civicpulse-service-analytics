"""Tests for first-start creation of the synthetic database."""

import subprocess

import duckdb
import pytest

import metrics
from dashboard import database
from test_dashboard import run_app


def test_cold_start_creates_verified_database(tmp_path):
    assert database.ensure_synthetic_database(tmp_path / "new.duckdb")


def test_generation_failure_returns_false(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "generator")

    monkeypatch.setattr(database.subprocess, "run", fail)
    assert not database.ensure_synthetic_database(tmp_path / "x.duckdb", wait_seconds=0)


def test_race_succeeds_when_other_process_builds_it(tmp_path, monkeypatch):
    real_run = subprocess.run

    def build_then_fail(*args, **kwargs):
        real_run(*args, **kwargs)  # the other visitor finishes the file
        raise subprocess.CalledProcessError(1, "generator")

    monkeypatch.setattr(database.subprocess, "run", build_then_fail)
    assert database.ensure_synthetic_database(tmp_path / "race.duckdb", wait_seconds=0)


def test_non_synthetic_database_is_rejected(tmp_path, monkeypatch):
    db_path = tmp_path / "other.duckdb"
    database.ensure_synthetic_database(db_path)
    with duckdb.connect(str(db_path)) as conn:
        conn.execute("UPDATE _synthetic_dev_metadata SET batch_id = 'client'")
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert "synthetic" in app.error[0].value
    assert len(app.metric) == 0

@pytest.mark.parametrize(
    "change",
    [
        "UPDATE fct_dockets_enriched SET nature_canonical = 'CHANGED'",
        "UPDATE agg_daily_docket_position SET opened_count = opened_count + 1",
        "DROP TABLE _synthetic_dev_metadata",
        "INSERT INTO _synthetic_dev_metadata "
        "SELECT * REPLACE ('second' AS marker_key) FROM _synthetic_dev_metadata",
        "DELETE FROM fct_dockets_enriched WHERE docket_no IN "
        "(SELECT MIN(docket_no) FROM fct_dockets_enriched)",
        "INSERT INTO agg_daily_docket_position "
        "SELECT * REPLACE ('INJECTED' AS nature_canonical) "
        "FROM agg_daily_docket_position LIMIT 1",
        "UPDATE dim_subdivision SET source_reference = 'changed'",
        "UPDATE dim_category SET report_label = 'changed'",
        "ALTER TABLE agg_daily_docket_position ALTER opened_count TYPE HUGEINT",
    ],
)
def test_changed_derived_table_is_rejected(tmp_path, monkeypatch, change):
    db_path = tmp_path / "changed.duckdb"
    database.ensure_synthetic_database(db_path)
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(change)
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert "synthetic" in app.error[0].value
    assert len(app.metric) == 0


def test_no_figures_are_queried_before_trust(tmp_path, monkeypatch):
    db_path = tmp_path / "untrusted.duckdb"
    database.ensure_synthetic_database(db_path)
    with duckdb.connect(str(db_path)) as conn:
        conn.execute("DROP TABLE _synthetic_dev_metadata")
    calls = []
    monkeypatch.setattr(metrics, "compute_docket_kpis", lambda *a: calls.append(a))
    app = run_app(monkeypatch, db_path)
    assert not app.exception
    assert calls == []


def test_reference_build_failure_is_not_trusted(tmp_path, monkeypatch):
    db_path = tmp_path / "good.duckdb"
    database.ensure_synthetic_database(db_path)
    database.reference_rows.cache_clear()
    monkeypatch.setattr(database, "ensure_synthetic_database", lambda path: False)
    assert not database.is_trusted_database(db_path)
