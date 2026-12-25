"""Verification tests for the CivicPulse ingestion, validation, and warehouse pipeline."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from pipeline.__main__ import (
    check_core_dependencies,
    check_python_version,
    check_workspace_directories,
    main,
)
from pipeline.config import CORE_DEPENDENCIES, WorkspacePaths
from pipeline.ingest import ingest_all_months, ingest_month
from pipeline.validate import validate_dataframe, validate_month

RAW_HEADER = [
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


def _setup_workspace(tmp_path: Path) -> WorkspacePaths:
    for subdir in ("raw", "clean", "quarantine", "warehouse"):
        (tmp_path / "data" / subdir).mkdir(parents=True, exist_ok=True)
    return WorkspacePaths.from_root(tmp_path)


def _write_csv(path: Path, rows: list[list[str]], header: list[str] = RAW_HEADER) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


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


def test_ingest_all_missing_raw_dir_exits_nonzero(tmp_path: Path) -> None:
    missing_dir = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        ingest_all_months(raw_dir=missing_dir, project_root=tmp_path)
    exit_code = main(["ingest-all", "--raw-dir", str(missing_dir), "--project-root", str(tmp_path)])
    assert exit_code == 1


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
    _write_csv(csv_path, rows)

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


def test_repeat_load_idempotency_and_revert_behavior(tmp_path: Path) -> None:
    """Repeat load returns IDEMPOTENT_NOOP with 0 set_aside; reverting v1 -> v2 -> v1 restores v1."""
    paths = _setup_workspace(tmp_path)
    target_csv = paths.raw_dir / "VUVL_dockets_2025_11.csv"

    v1_rows = [
        ["DOC-3001", "10-11-2025 10:00", "10-11-2025 11:00", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "P1", "111", "F-1", "RES"],
    ]
    v2_rows = [
        ["DOC-3001", "10-11-2025 10:00", "10-11-2025 11:00", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "P1", "111", "F-1", "RES"],
        ["DOC-3002", "11-11-2025 10:00", "11-11-2025 11:00", "METER", "KATOL", "CLOSED", "APP", "P2", "222", "F-2", "COM"],
    ]

    _write_csv(target_csv, v1_rows)
    first = ingest_month(target_csv, project_root=tmp_path)
    assert first.status == "SUCCESS"
    assert first.rows_loaded == 1

    # Repeat v1 -> IDEMPOTENT_NOOP with rows_set_aside == 0
    repeat = ingest_month(target_csv, project_root=tmp_path)
    assert repeat.status == "IDEMPOTENT_NOOP"
    assert repeat.rows_loaded == 0
    assert repeat.rows_set_aside == 0

    # Revise to v2 -> 2 rows
    _write_csv(target_csv, v2_rows)
    revised = ingest_month(target_csv, project_root=tmp_path)
    assert revised.status == "SUCCESS"
    assert revised.rows_loaded == 2

    # Revert back to v1 -> must NOT false-trigger IDEMPOTENT_NOOP; must restore 1 row
    _write_csv(target_csv, v1_rows)
    reverted = ingest_month(target_csv, project_root=tmp_path)
    assert reverted.status == "SUCCESS"
    assert reverted.rows_loaded == 1

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    dockets = [r[0] for r in conn.execute("SELECT docket_no FROM fct_dockets").fetchall()]
    noop_aside = conn.execute(
        "SELECT rows_set_aside FROM ops_pipeline_runs WHERE status = 'IDEMPOTENT_NOOP'"
    ).fetchone()[0]
    conn.close()

    assert dockets == ["DOC-3001"]
    assert noop_aside == 0


def test_cross_file_duplicate_winner_is_order_independent_and_preserves_raw_strings(
    tmp_path: Path,
) -> None:
    """APP beats CALL CENTRE with identical LOGGED_AT regardless of forward or --reverse load."""
    header = RAW_HEADER
    nov_rows = [
        ["DOC-2001", "30-11-2025 23:50", "01-12-2025 01:10", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "PII_1", "111", "F-1", "RES"],
        ["DOC-2002", "15-11-2025 10:00", "", "VOLTAGE", "KATOL", "OPEN", "CALL CENTRE", "PII_2", "222", "F-2", "COM"],
    ]
    dec_rows = [
        ["DOC-2001", "30/11/2025 23:50", "01/12/2025 01:10", "NO SUPPLY", "HINGNA", "CLOSED", "CALL CENTRE", "PII_1", "111", "F-1", "RES"],
        ["DOC-2003", "05-12-2025 14:20", "05-12-2025 16:00", "METER", "MAHAL", "CLOSED", "APP", "PII_3", "333", "F-3", "RES"],
    ]

    for idx, reverse in enumerate((False, True)):
        sub_root = tmp_path / f"run_{idx}"
        paths = _setup_workspace(sub_root)
        _write_csv(paths.raw_dir / "VUVL_dockets_2025_11.csv", nov_rows, header)
        _write_csv(paths.raw_dir / "VUVL_dockets_2025_12.csv", dec_rows, header)

        results = ingest_all_months(project_root=sub_root, reverse_order=reverse)
        assert len(results) == 2

        conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
        winner_mode = conn.execute(
            "SELECT mode_normalized FROM fct_dockets WHERE docket_no = 'DOC-2001'"
        ).fetchone()[0]
        quar_row = conn.execute(
            "SELECT reason_code, logged_at_raw, mode_raw FROM quarantine_dockets WHERE docket_no = 'DOC-2001'"
        ).fetchone()
        total_rows, unique_dockets = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT docket_no) FROM fct_dockets"
        ).fetchone()
        conn.close()

        assert total_rows == 3
        assert unique_dockets == 3
        assert winner_mode == "APP"
        assert quar_row == ("DQ_DEDUP_MULTI_CHANNEL", "30/11/2025 23:50", "CALL CENTRE")


def test_august_2026_utc_to_ist_shift_and_shift_change_flag(tmp_path: Path) -> None:
    """August 2026 file shifts LOGGED_AT and CLOSED_AT by +05:30 and flags 00:00/08:00/16:00 closes."""
    paths = _setup_workspace(tmp_path)
    aug_csv = paths.raw_dir / "VUVL_dockets_2026_08.csv"
    rows = [
        # 2026-07-31 19:00 UTC -> 2026-08-01 00:30 IST (belongs to August, no month mismatch!)
        # 2026-08-01 02:30 UTC -> 2026-08-01 08:00 IST (exact shift-change close!)
        ["DOC-AUG-1", "31-07-2026 19:00", "01-08-2026 02:30", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "P1", "111", "F-1", "RES"],
    ]
    _write_csv(aug_csv, rows)

    res = ingest_month(aug_csv, project_root=tmp_path)
    assert res.rows_loaded == 1

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    row = conn.execute(
        "SELECT logged_at_ts, closed_at_ts, logged_year_month, audit_flags FROM fct_dockets"
    ).fetchone()
    conn.close()

    assert str(row[0]) == "2026-08-01 00:30:00"
    assert str(row[1]) == "2026-08-01 08:00:00"
    assert row[2] == "2026-08"
    assert "CORR_AUG_UTC_TO_IST" in row[3]
    assert "FLAG_SHIFT_CHANGE_CLOSE" in row[3]
    assert "DQ_WARN_MONTH_MISMATCH" not in row[3]


def test_all_dq_validation_branches_and_parquet_validation(tmp_path: Path) -> None:
    """Exercise all DQ_* branches and validate_month on clean_dockets.parquet."""
    paths = _setup_workspace(tmp_path)

    # 1. Structural mismatch (missing PII columns)
    bad_struct_df = pd.DataFrame([{"DOCKET_NO": "D1", "LOGGED_AT": "01-11-2025 10:00"}])
    out_struct = validate_dataframe(bad_struct_df, "VUVL_dockets_2025_11.csv", "r1")
    assert list(out_struct.quarantine_df["reason_code"]) == ["DQ_STRUCT_COLUMN_MISMATCH"]

    # 2. Row-level DQ branches
    edge_rows = [
        ["", "01-11-2025 10:00", "", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
        ["D-MISS-TS", "", "", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
        ["D-BAD-TS", "not-a-date", "", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
        ["D-BAD-NAT", "01-11-2025 10:00", "", "ALIEN_ISSUE", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
        ["D-BAD-SUB", "01-11-2025 10:00", "", "NO SUPPLY", "UNKNOWN_TOWN", "OPEN", "APP", "P", "1", "F1", "RES"],
        ["D-BAD-ST", "01-11-2025 10:00", "", "NO SUPPLY", "HINGNA", "PENDING_X", "APP", "P", "1", "F1", "RES"],
        ["D-BAD-MD", "01-11-2025 10:00", "", "NO SUPPLY", "HINGNA", "OPEN", "PIGEON", "P", "1", "F1", "RES"],
        ["D-BAD-CAT", "01-11-2025 10:00", "", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "VIP"],
        ["D-ST-CON1", "01-11-2025 10:00", "", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "P", "1", "F1", "RES"],
        ["D-ST-CON2", "01-11-2025 10:00", "01-11-2025 11:00", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
        # Valid row with d/m/yyyy H:MM format and cross-month timestamp -> DQ_WARN_MONTH_MISMATCH
        ["D-OK-WARN", "1/12/2025 9:05", "", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
        # Same-mode duplicate -> DQ_DEDUP_CONFLICT
        ["D-OK-WARN", "1/12/2025 9:05", "", "NO SUPPLY", "HINGNA", "OPEN", "APP", "P", "1", "F1", "RES"],
    ]
    csv_path = paths.raw_dir / "VUVL_dockets_2025_11.csv"
    _write_csv(csv_path, edge_rows)

    res = ingest_month(csv_path, project_root=tmp_path)
    assert res.rows_read == 12
    assert res.rows_loaded == 1
    assert res.rows_set_aside == 11

    conn = duckdb.connect(str(paths.warehouse_dir / "civicpulse.duckdb"), read_only=True)
    flags = conn.execute("SELECT audit_flags FROM fct_dockets WHERE docket_no = 'D-OK-WARN'").fetchone()[0]
    reasons = set(r[0] for r in conn.execute("SELECT reason_code FROM quarantine_dockets").fetchall())
    conn.close()

    assert "DQ_WARN_MONTH_MISMATCH" in flags
    assert reasons == {
        "DQ_REQ_MISSING_DOCKET_NO",
        "DQ_REQ_MISSING_LOGGED_AT",
        "DQ_TYPE_INVALID_TIMESTAMP",
        "DQ_DOMAIN_UNKNOWN_NATURE",
        "DQ_DOMAIN_UNKNOWN_SUBDIVISION",
        "DQ_DOMAIN_UNKNOWN_STATUS",
        "DQ_DOMAIN_UNKNOWN_MODE",
        "DQ_DOMAIN_UNKNOWN_CONS_CAT",
        "DQ_LOGIC_STATUS_TS_CONFLICT",
        "DQ_DEDUP_CONFLICT",
    }

    # 3. Validate clean_dockets.parquet directly without structural mismatch
    pq_outcome = validate_month(paths.clean_dir / "clean_dockets.parquet", paths.quarantine_dir)
    assert pq_outcome.rows_read == 1
    assert len(pq_outcome.quarantine_df) == 0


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

    assert reader.fieldnames == RAW_HEADER
    assert len(rows) == 4
    assert all(row["DOCKET_NO"].startswith("SYN-") for row in rows)
    assert all(row["CONSUMER_NAME"].startswith("SYNTHETIC_") for row in rows)