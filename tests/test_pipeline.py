"""Verification tests for the CivicPulse ingestion, validation, and warehouse pipeline."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from pipeline.__main__ import (
    check_core_dependencies,
    check_python_version,
    check_workspace_directories,
    main,
)
from pipeline.config import CORE_DEPENDENCIES, WorkspacePaths
from pipeline.ingest import ingest_all_months, ingest_month
from pipeline.validate import validate_month


def _setup_workspace(tmp_path: Path) -> WorkspacePaths:
    for subdir in ("raw", "clean", "quarantine", "warehouse"):
        (tmp_path / "data" / subdir).mkdir(parents=True, exist_ok=True)
    return WorkspacePaths.from_root(tmp_path)


def test_python_version_check_accepts_3_11_and_rejects_older() -> None:
    assert check_python_version((3, 11, 0)).passed is True
    assert check_python_version((3, 12, 1)).passed is True
    older = check_python_version((3, 10, 11))
    assert older.passed is False
    assert "3.11+" in older.detail


def test_core_dependencies_check_passes_and_detects_missing() -> None:
    assert check_core_dependencies(CORE_DEPENDENCIES).passed is True
    missing = check_core_dependencies(("duckdb", "nonexistent_civicpulse_pkg_xyz"))
    assert missing.passed is False
    assert "nonexistent_civicpulse_pkg_xyz" in missing.detail


def test_pipeline_stub_runs_without_confidential_data(tmp_path: Path) -> None:
    _setup_workspace(tmp_path)
    exit_code = main(["--project-root", str(tmp_path)])
    assert exit_code == 0


def test_pipeline_stub_fails_when_required_dirs_missing(tmp_path: Path) -> None:
    paths = WorkspacePaths.from_root(tmp_path)
    dir_check = check_workspace_directories(paths)
    assert dir_check.passed is False

    exit_code = main(["--project-root", str(tmp_path)])
    assert exit_code == 1


def test_pipeline_cli_entrypoint_subprocess(capsys: pytest.CaptureFixture[str]) -> None:
    _ = capsys
    result = subprocess.run(
        [sys.executable, "-m", "pipeline"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "CivicPulse" in result.stdout
    assert "Release v1.0.0" in result.stdout
    assert "[OK] Python environment" in result.stdout
    assert "Week 1 pipeline stub completed successfully." in result.stdout


def test_ingest_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ingest_month(tmp_path / "missing.csv", "2025-11")


def test_single_month_ingest_reconciles_rows_and_quarantines_without_pii(tmp_path: Path) -> None:
    """Single file load reconciles rows_read == rows_loaded + rows_set_aside,
    routes bad/test/out-of-scope rows with explicit reason codes, and strips all PII."""
    paths = _setup_workspace(tmp_path)
    csv_path = paths.raw_dir / "VUVL_dockets_2025_11.csv"

    rows = [
        ["DOC-1001", "18-11-2025 17:41", "18-11-2025 19:10", "No Supply - Area", "Dharampeth", "closed", "App", "Alice Doe", "9999999991", "F-01", "RES"],
        ["DOC-1002", "13/11/25 05:54 PM", "", "LOW VOLTAGE", "", "OPEN", "CALL CENTRE", "Bob Doe", "9999999992", "", "COM"],
        ["DOC-1003", "2025-11-15T10:00:00", "2025-11-15T11:00:00", "TEST", "HINGNA", "CLOSED", "APP", "Test User", "9999999993", "F-02", "RES"],
        ["DOC-1004", "16-11-2025 09:00", "16-11-2025 10:00", "BILLING", "KATOL", "CLOSED", "SUBDIVISION", "Charlie Doe", "9999999994", "F-03", "RES"],
        ["DOC-1005", "17-11-2025 12:00", "17-11-2025 11:00", "METER", "SADAR", "CLOSED", "MISSED CALL", "Dana Doe", "9999999995", "F-04", "IND"],
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION",
            "STATUS", "MODE", "CONSUMER_NAME", "CONTACT", "FEEDER", "CONS_CAT",
        ])
        writer.writerows(rows)

    res = ingest_month(csv_path, project_root=tmp_path)
    assert res.status == "SUCCESS"
    assert res.rows_read == 5
    assert res.rows_loaded == 2
    assert res.rows_set_aside == 3
    assert res.rows_read == res.rows_loaded + res.rows_set_aside

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    try:
        clean_df = conn.execute("SELECT * FROM fct_dockets").fetchdf()
        quar_df = conn.execute("SELECT * FROM quarantine_dockets").fetchdf()
        run_df = conn.execute("SELECT * FROM ops_pipeline_runs").fetchdf()
    finally:
        conn.close()

    assert len(clean_df) == 2
    assert set(clean_df["subdivision_key"]) == {"DHARAMPETH", "UNALLOCATED"}
    assert "CONSUMER_NAME" not in clean_df.columns
    assert "CONTACT" not in clean_df.columns
    assert "CONSUMER_NAME" not in quar_df.columns
    assert "CONTACT" not in quar_df.columns
    assert set(quar_df["reason_code"]) == {
        "DQ_EXCLUDE_TEST_ROW",
        "DQ_EXCLUDE_OUT_OF_SCOPE",
        "DQ_LOGIC_CLOSED_BEFORE_LOGGED",
    }
    assert len(run_df) == 1
    assert int(run_df.loc[0, "rows_read"]) == int(run_df.loc[0, "rows_loaded"]) + int(run_df.loc[0, "rows_set_aside"])


def test_repeat_load_idempotency_leaves_row_counts_unchanged(tmp_path: Path) -> None:
    """Loading the same monthly file twice leaves fct_dockets and quarantine_dockets unchanged."""
    paths = _setup_workspace(tmp_path)
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "sample_dockets_synthetic.csv"
    target_csv = paths.raw_dir / "VUVL_dockets_2025_11.csv"
    target_csv.write_bytes(fixture_path.read_bytes())

    first = ingest_month(target_csv, project_root=tmp_path)
    assert first.status == "SUCCESS"

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    clean_count_1 = conn.execute("SELECT COUNT(*) FROM fct_dockets").fetchone()[0]
    quar_count_1 = conn.execute("SELECT COUNT(*) FROM quarantine_dockets").fetchone()[0]
    conn.close()

    second = ingest_month(target_csv, project_root=tmp_path)
    assert second.status == "IDEMPOTENT_NOOP"
    assert second.rows_loaded == 0

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    clean_count_2 = conn.execute("SELECT COUNT(*) FROM fct_dockets").fetchone()[0]
    quar_count_2 = conn.execute("SELECT COUNT(*) FROM quarantine_dockets").fetchone()[0]
    run_count = conn.execute("SELECT COUNT(*) FROM ops_pipeline_runs").fetchone()[0]
    conn.close()

    assert clean_count_2 == clean_count_1
    assert quar_count_2 == quar_count_1
    assert run_count == 2


def test_out_of_order_multi_month_load_has_zero_duplicate_dockets(tmp_path: Path) -> None:
    """Loading multiple monthly files in reverse order produces zero duplicate DOCKET_NOs."""
    paths = _setup_workspace(tmp_path)
    header = [
        "DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION",
        "STATUS", "MODE", "CONSUMER_NAME", "CONTACT", "FEEDER", "CONS_CAT",
    ]
    nov_csv = paths.raw_dir / "VUVL_dockets_2025_11.csv"
    dec_csv = paths.raw_dir / "VUVL_dockets_2025_12.csv"

    with nov_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerow(["DOC-2001", "30-11-2025 23:50", "01-12-2025 01:10", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "PII_1", "111", "F-1", "RES"])
        w.writerow(["DOC-2002", "15-11-2025 10:00", "", "VOLTAGE", "KATOL", "OPEN", "CALL CENTRE", "PII_2", "222", "F-2", "COM"])

    with dec_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerow(["DOC-2001", "30-11-2025 23:50", "01-12-2025 01:10", "NO SUPPLY", "HINGNA", "CLOSED", "CALL CENTRE", "PII_1", "111", "F-1", "RES"])
        w.writerow(["DOC-2003", "05-12-2025 14:20", "05-12-2025 16:00", "METER", "MAHAL", "CLOSED", "APP", "PII_3", "333", "F-3", "RES"])

    results = ingest_all_months(project_root=tmp_path, reverse_order=True)
    assert len(results) == 2

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    total_rows, unique_dockets = conn.execute(
        "SELECT COUNT(*), COUNT(DISTINCT docket_no) FROM fct_dockets"
    ).fetchone()
    dedup_reasons = [
        r[0] for r in conn.execute("SELECT reason_code FROM quarantine_dockets").fetchall()
    ]
    conn.close()

    assert total_rows == 3
    assert unique_dockets == 3
    assert dedup_reasons == ["DQ_DEDUP_MULTI_CHANNEL"]


def test_validate_month_writes_quarantine_parquet(tmp_path: Path) -> None:
    paths = _setup_workspace(tmp_path)
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "sample_dockets_synthetic.csv"
    outcome = validate_month(fixture_path, paths.quarantine_dir)
    assert outcome.rows_read == 4
    assert (paths.quarantine_dir / "quarantine_sample_dockets_synthetic.parquet").is_file()


def test_synthetic_fixture_has_expected_columns_and_no_real_pii() -> None:
    """Verify synthetic test fixture matches raw schema header without personal data."""
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "sample_dockets_synthetic.csv"
    assert fixture_path.is_file()

    with fixture_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    expected_cols = [
        "DOCKET_NO",
        "LOGGED_AT",
        "CLOSED_AT",
        "NATURE",
        "SUBDIVISION",
        "STATUS",
        "MODE",
        "CONSUMER_NAME",
        "CONTACT",
        "FEEDER",
        "CONS_CAT",
    ]
    assert reader.fieldnames == expected_cols
    assert len(rows) == 4
    assert all(row["DOCKET_NO"].startswith("SYN-") for row in rows)
    assert all(row["CONSUMER_NAME"].startswith("SYNTHETIC_") for row in rows)
