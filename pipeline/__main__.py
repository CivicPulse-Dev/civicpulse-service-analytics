"""CLI entrypoint for the CivicPulse Phase 1 data pipeline.

Usage:
    python -m pipeline
    python -m pipeline ingest --file data/raw/VUVL_dockets_2025_11.csv
    python -m pipeline ingest-all
"""

from __future__ import annotations

import argparse
import importlib
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from pipeline.config import (
    APP_NAME,
    CORE_DEPENDENCIES,
    PROJECT_TITLE,
    RELEASE_VERSION,
    REQUIRED_PYTHON_VERSION,
    WorkspacePaths,
)
from pipeline.ingest import get_ingestion_contract, ingest_all_months, ingest_month
from pipeline.validate import get_validation_contract


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single initialization check."""

    name: str
    passed: bool
    detail: str


def check_python_version(
    version_info: tuple[int, int, int] | None = None,
) -> CheckResult:
    """Verify the active Python interpreter meets the 3.11+ requirement."""
    current = version_info or (
        sys.version_info.major,
        sys.version_info.minor,
        sys.version_info.micro,
    )
    version_str = f"{current[0]}.{current[1]}.{current[2]}"
    required_str = f"{REQUIRED_PYTHON_VERSION[0]}.{REQUIRED_PYTHON_VERSION[1]}+"
    passed = current[:2] >= REQUIRED_PYTHON_VERSION
    if passed:
        return CheckResult("Python environment", True, f"Python {version_str}")
    return CheckResult(
        "Python environment",
        False,
        f"Python {version_str} detected; {required_str} is required",
    )


def check_core_dependencies(
    dependencies: Sequence[str] = CORE_DEPENDENCIES,
) -> CheckResult:
    """Verify required Phase 1 libraries can be imported."""
    missing: list[str] = []
    for package_name in dependencies:
        try:
            importlib.import_module(package_name)
        except ImportError:
            missing.append(package_name)

    if not missing:
        return CheckResult(
            "Core dependencies",
            True,
            ", ".join(dependencies),
        )
    return CheckResult(
        "Core dependencies",
        False,
        f"missing or unimportable packages: {', '.join(missing)}",
    )


def check_workspace_directories(paths: WorkspacePaths) -> CheckResult:
    """Verify required repository data directories exist."""
    missing_dirs = [
        label for label, directory in paths.required_data_dirs() if not directory.is_dir()
    ]
    if not missing_dirs:
        return CheckResult(
            "Workspace directories",
            True,
            ", ".join(label for label, _ in paths.required_data_dirs()),
        )
    return CheckResult(
        "Workspace directories",
        False,
        f"missing required directories: {', '.join(missing_dirs)}",
    )


def check_extension_points() -> CheckResult:
    """Confirm Week 2 ingestion and validation extension contracts load cleanly."""
    ingest_meta = get_ingestion_contract()
    validate_meta = get_validation_contract()
    return CheckResult(
        "Pipeline initialization",
        True,
        f"Hooks registered ({ingest_meta['stage']}:{ingest_meta['status']}, {validate_meta['stage']}:{validate_meta['status']})",
    )


def run_initialization_checks(project_root: Path | None = None) -> list[CheckResult]:
    """Run startup verification checks without touching client data."""
    paths = WorkspacePaths.from_root(project_root)
    return [
        check_python_version(),
        check_core_dependencies(),
        check_workspace_directories(paths),
        check_extension_points(),
    ]


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for the CivicPulse pipeline."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline",
        description="CivicPulse Phase 1 data ingestion and validation pipeline.",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=None,
        help="Optional override for workspace root path verification.",
    )
    subparsers = parser.add_subparsers(dest="command")

    ingest_parser = subparsers.add_parser("ingest", help="Ingest a single monthly docket CSV.")
    ingest_parser.add_argument("--file", type=Path, required=True, help="Path to monthly CSV file.")
    ingest_parser.add_argument("--month", type=str, default=None, help="Optional YYYY-MM label.")
    ingest_parser.add_argument("--project-root", type=Path, default=None, help="Workspace root.")

    all_parser = subparsers.add_parser("ingest-all", help="Ingest all monthly CSVs in data/raw.")
    all_parser.add_argument("--raw-dir", type=Path, default=None, help="Raw directory path.")
    all_parser.add_argument("--reverse", action="store_true", help="Load in reverse order.")
    all_parser.add_argument("--project-root", type=Path, default=None, help="Workspace root.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute pipeline CLI command and return process exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "ingest":
        try:
            res = ingest_month(args.file, month_label=args.month, project_root=args.project_root)
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(
            f"[{res.status}] {res.source_file} | run_id={res.run_id} | "
            f"read={res.rows_read} loaded={res.rows_loaded} set_aside={res.rows_set_aside}"
        )
        return 0

    if args.command == "ingest-all":
        try:
            results = ingest_all_months(
                raw_dir=args.raw_dir,
                project_root=args.project_root,
                reverse_order=args.reverse,
            )
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        total_read = sum(r.rows_read for r in results)
        total_loaded = sum(r.rows_loaded for r in results)
        total_aside = sum(r.rows_set_aside for r in results)
        for r in results:
            print(
                f"[{r.status}] {r.source_file}: read={r.rows_read}, "
                f"loaded={r.rows_loaded}, set_aside={r.rows_set_aside}"
            )
        print(
            f"\nTotal across {len(results)} files: read={total_read}, "
            f"loaded={total_loaded}, set_aside={total_aside}"
        )
        return 0

    print(APP_NAME)
    print(PROJECT_TITLE)
    print(f"Release {RELEASE_VERSION}")
    print()

    results = run_initialization_checks(project_root=args.project_root)
    all_passed = all(result.passed for result in results)

    for result in results:
        tag = "OK" if result.passed else "FAIL"
        print(f"[{tag}] {result.name} ({result.detail})")

    print()
    if all_passed:
        print("Week 1 pipeline stub completed successfully.")
        return 0

    print("Week 1 pipeline stub failed initialization checks.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())