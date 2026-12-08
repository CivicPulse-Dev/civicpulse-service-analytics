"""One-command CLI entrypoint for the CivicPulse Week 1 pipeline stub.

Usage:
    python -m pipeline
    python -m pipeline --project-root <path>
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
from pipeline.ingest import get_ingestion_contract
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
        f"Week 1 stub ready; Week 2 hooks registered ({ingest_meta['stage']}, {validate_meta['stage']})",
    )


def run_initialization_checks(project_root: Path | None = None) -> list[CheckResult]:
    """Run all Week 1 startup verification checks without touching client data."""
    paths = WorkspacePaths.from_root(project_root)
    return [
        check_python_version(),
        check_core_dependencies(),
        check_workspace_directories(paths),
        check_extension_points(),
    ]


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for the Week 1 pipeline stub."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline",
        description="CivicPulse Phase 1 Week 1 pipeline initialization stub.",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=None,
        help="Optional override for workspace root path verification.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute Week 1 pipeline initialization checks and return process exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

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
