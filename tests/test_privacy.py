"""Regression tests for AC-04 local privacy & PII verification (`pipeline.privacy`)."""

from __future__ import annotations

from pathlib import Path
import shutil

import duckdb
import pandas as pd

from pipeline.privacy import main as privacy_main, run_privacy_verification
from pipeline.synthetic_dev_db import generate_synthetic_dev_database


def _status_map(report) -> dict[str, str]:
    return {chk.category: chk.status for chk in report.checks}


def test_privacy_passes_clean_synthetic_warehouse_without_false_positives(tmp_path: Path) -> None:
    """Clean synthetic DuckDB + non-PII Parquet + numeric IDs/dates pass while missing logs stay UNAVAILABLE."""
    db_path = tmp_path / "clean_syn.duckdb"
    generate_synthetic_dev_database(output_db_path=db_path, project_root=Path(__file__).resolve().parent.parent)

    clean_dir = tmp_path / "clean"
    quar_dir = tmp_path / "quarantine"
    clean_dir.mkdir()
    quar_dir.mkdir()
    # Realistic 12-digit docket IDs, feeder codes, & SHA-256 hex digests must not trigger PII alerts.
    pd.DataFrame(
        {
            "docket_no": ["202604011234", "SYN-DEV-0001"],
            "logged_at_ts": ["2026-04-01 09:00:00", "2026-04-02 10:00:00"],
            "feeder_code": ["F-SYN-01", "F-SYN-02"],
            "file_sha256": [
                "a1b2c39876543210d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7",
                "9876543210abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            ],
        }
    ).to_parquet(clean_dir / "clean_dockets.parquet", index=False)
    pd.DataFrame(
        {
            "source_file": ["SYN_2026_04.csv"],
            "reason_code": ["DQ_EXCLUDE_TEST_ROW"],
            "detail": ["TESTING row excluded without printing CONTACT or CONSUMER_NAME"],
        }
    ).to_parquet(quar_dir / "quarantine_dockets.parquet", index=False)

    repo_root = Path(__file__).resolve().parent.parent
    report = run_privacy_verification(
        project_root=repo_root,
        db_path=db_path,
        clean_dir=clean_dir,
        quarantine_dir=quar_dir,
        require_db=True,
        require_parquet=True,
    )
    statuses = _status_map(report)
    assert report.passed is True
    assert statuses["duckdb_schema"] == "PASS"
    assert statuses["duckdb_content"] == "PASS"
    assert statuses["parquet_outputs"] == "PASS"
    assert statuses["dashboard_fields"] == "PASS"
    expected_git = "PASS" if (repo_root / ".git").exists() else "UNAVAILABLE"
    assert statuses["git_tracked_files"] == expected_git
    assert statuses["logs_and_reports"] == "UNAVAILABLE"
    assert statuses["known_source_values"] == "UNAVAILABLE"


def test_privacy_detects_leaks_across_db_parquet_logs_without_printing_raw_pii(
    tmp_path: Path, capsys
) -> None:
    """Deliberate PII leaks fail nonzero, catch known source values, and never echo raw secrets."""
    secret_name = "Zubenelgenubi Testpatron"
    secret_phone = "9876543219"
    secret_email = "patron.leak@example.org"

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    pd.DataFrame(
        {
            "DOCKET_NO": ["SYN-PII-1"],
            "CONSUMER_NAME": [secret_name],
            "CONTACT": [secret_phone],
        }
    ).to_csv(raw_dir / "VUVL_dockets_2026_04.csv", index=False)

    db_path = tmp_path / "leaky.duckdb"
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            "CREATE TABLE fct_dockets_enriched (docket_no VARCHAR, consumer_name VARCHAR, notes VARCHAR)"
        )
        conn.execute(
            "INSERT INTO fct_dockets_enriched VALUES (?, ?, ?)",
            ["SYN-PII-1", secret_name, f"Call +91-{secret_phone} or {secret_email}"],
        )

    clean_dir = tmp_path / "clean"
    quar_dir = tmp_path / "quarantine"
    clean_dir.mkdir()
    quar_dir.mkdir()
    pd.DataFrame({"docket_no": ["SYN-PII-1"], "contact": [secret_phone]}).to_parquet(
        clean_dir / "clean_dockets.parquet", index=False
    )

    report_file = tmp_path / "summary_report.md"
    report_file.write_text(f"Leaked contact record for {secret_name}\n", encoding="utf-8")

    exit_code = privacy_main(
        [
            "--db",
            str(db_path),
            "--clean-dir",
            str(clean_dir),
            "--quarantine-dir",
            str(quar_dir),
            "--raw-dir",
            str(raw_dir),
            "--artifact",
            str(report_file),
            "--require-db",
            "--require-parquet",
        ]
    )
    captured = capsys.readouterr()
    combined_output = captured.out + captured.err

    assert exit_code == 1
    assert "[PRIVACY][FAIL]" in combined_output
    assert "duckdb_schema" in combined_output
    assert "parquet_outputs" in combined_output
    assert secret_name not in combined_output
    assert secret_phone not in combined_output
    assert secret_email not in combined_output


def test_privacy_marks_missing_required_artifacts_as_fail(tmp_path: Path) -> None:
    """Missing DB/Parquet fail when required and report UNAVAILABLE when optional."""
    opt_report = run_privacy_verification(
        project_root=Path(__file__).resolve().parent.parent,
        db_path=tmp_path / "missing.duckdb",
        clean_dir=tmp_path / "empty_clean",
        quarantine_dir=tmp_path / "empty_quar",
    )
    assert opt_report.passed is True
    assert set(opt_report.unavailable_categories) >= {
        "duckdb_schema",
        "duckdb_content",
        "parquet_outputs",
        "logs_and_reports",
        "known_source_values",
    }

    req_report = run_privacy_verification(
        project_root=Path(__file__).resolve().parent.parent,
        db_path=tmp_path / "missing.duckdb",
        clean_dir=tmp_path / "empty_clean",
        quarantine_dir=tmp_path / "empty_quar",
        require_db=True,
        require_parquet=True,
    )
    assert req_report.passed is False
    statuses = _status_map(req_report)
    assert statuses["duckdb_schema"] == "FAIL"
    assert statuses["parquet_outputs"] == "FAIL"


def test_privacy_detects_forbidden_dashboard_column(tmp_path: Path) -> None:
    """A tampered dashboard referencing CONSUMER_NAME fails the dashboard_fields privacy check."""
    fake_root = tmp_path / "repo"
    (fake_root / "dashboard").mkdir(parents=True)
    shutil.copy2(
        Path(__file__).resolve().parent.parent / "dashboard" / "app.py",
        fake_root / "dashboard" / "app.py",
    )
    tampered = (fake_root / "dashboard" / "app.py").read_text(encoding="utf-8") + '\n_BAD = "CONSUMER_NAME"\n'
    (fake_root / "dashboard" / "app.py").write_text(tampered, encoding="utf-8")

    report = run_privacy_verification(project_root=fake_root)
    statuses = _status_map(report)
    assert report.passed is False
    assert statuses["dashboard_fields"] == "FAIL"
