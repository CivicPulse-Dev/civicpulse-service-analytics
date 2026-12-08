"""Week 1 verification tests for the CivicPulse pipeline initialization stub."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline.__main__ import (
    check_core_dependencies,
    check_python_version,
    check_workspace_directories,
    main,
)
from pipeline.config import CORE_DEPENDENCIES, WorkspacePaths
from pipeline.ingest import ingest_month
from pipeline.validate import validate_month


def test_python_version_check_accepts_3_11_and_rejects_older() -> None:
    """Verify interpreter check passes for 3.11+ and fails below 3.11."""
    assert check_python_version((3, 11, 0)).passed is True
    assert check_python_version((3, 12, 1)).passed is True
    older = check_python_version((3, 10, 11))
    assert older.passed is False
    assert "3.11+" in older.detail


def test_core_dependencies_check_passes_and_detects_missing() -> None:
    """Verify declared Phase 1 dependencies import cleanly and missing ones fail."""
    assert check_core_dependencies(CORE_DEPENDENCIES).passed is True
    missing = check_core_dependencies(("duckdb", "nonexistent_civicpulse_pkg_xyz"))
    assert missing.passed is False
    assert "nonexistent_civicpulse_pkg_xyz" in missing.detail


def test_pipeline_stub_runs_without_confidential_data(tmp_path: Path) -> None:
    """Pipeline stub succeeds in an empty workspace containing no client files."""
    for subdir in ("raw", "clean", "quarantine", "warehouse"):
        (tmp_path / "data" / subdir).mkdir(parents=True)

    exit_code = main(["--project-root", str(tmp_path)])
    assert exit_code == 0


def test_pipeline_stub_fails_when_required_dirs_missing(tmp_path: Path) -> None:
    """Pipeline stub exits nonzero when expected data directories are absent."""
    paths = WorkspacePaths.from_root(tmp_path)
    dir_check = check_workspace_directories(paths)
    assert dir_check.passed is False

    exit_code = main(["--project-root", str(tmp_path)])
    assert exit_code == 1


def test_pipeline_cli_entrypoint_subprocess(capsys: pytest.CaptureFixture[str]) -> None:
    """Running `python -m pipeline` prints expected header and exits with code 0."""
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


def test_week2_placeholders_raise_not_implemented(tmp_path: Path) -> None:
    """Week 2 extension stubs explicitly raise NotImplementedError rather than faking runs."""
    with pytest.raises(NotImplementedError):
        ingest_month(tmp_path / "missing.csv", "2025-11")
    with pytest.raises(NotImplementedError):
        validate_month(tmp_path / "staged.parquet", tmp_path / "quarantine")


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
