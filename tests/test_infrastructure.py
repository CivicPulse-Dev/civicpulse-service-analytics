"""Regression tests for CivicPulse CI/CD, Docker packaging, and data protection."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
IN_CONTAINER = Path("/.dockerenv").exists()


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


@pytest.mark.skipif(IN_CONTAINER, reason="Workflow config is intentionally excluded from runtime Docker image.")
def test_ci_workflow_uses_node24_actions_and_least_privilege() -> None:
    """Verify CI workflow uses Node 24 actions, read permissions, caching, and verify job."""
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.is_file()
    raw_text = ci_path.read_text(encoding="utf-8")

    # GitHub YAML rejects tab indentation.
    assert "\t" not in raw_text

    # Deprecated Node 20 action pins must not appear.
    assert "actions/checkout@v4" not in raw_text
    assert "actions/setup-python@v5" not in raw_text

    # Verified Node 24 action versions must be used.
    checkout_matches = re.findall(r"uses:\s*actions/checkout@v(\d+)", raw_text)
    setup_py_matches = re.findall(r"uses:\s*actions/setup-python@v(\d+)", raw_text)
    assert checkout_matches and all(int(v) >= 6 for v in checkout_matches)
    assert setup_py_matches and all(int(v) >= 6 for v in setup_py_matches)

    # Required branch-protection check name and security controls.
    assert re.search(r"(?m)^permissions:\s*$\n\s+contents:\s*read\b", raw_text)
    assert re.search(r"(?m)^  verify:\s*$", raw_text)
    assert 'cache: "pip"' in raw_text
    assert "cache-dependency-path: requirements.txt" in raw_text
    assert "python -m pip check" in raw_text
    assert "python -m pipeline" in raw_text
    assert "python -m pytest" in raw_text
    assert "docker build" in raw_text


@pytest.mark.skipif(IN_CONTAINER, reason="Dockerfile is intentionally excluded from runtime Docker image.")
def test_dockerfile_prepares_non_root_runtime_with_week3_dirs() -> None:
    """Verify Dockerfile copies sql/, metrics/, and dashboard/ and drops root privileges."""
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"(?m)^FROM python:3\.11-slim\s*$", dockerfile)
    assert "COPY pipeline ./pipeline" in dockerfile
    assert "COPY sql ./sql" in dockerfile
    assert "COPY metrics ./metrics" in dockerfile
    assert "COPY dashboard ./dashboard" in dockerfile
    assert "COPY data ./data" in dockerfile
    assert re.search(r"(?m)^USER civicpulse\s*$", dockerfile)
    assert 'CMD ["python", "-m", "pipeline"]' in dockerfile


@pytest.mark.skipif(IN_CONTAINER, reason="Ignore manifests are intentionally excluded from runtime Docker image.")
def test_gitignore_and_dockerignore_protect_confidential_artifacts() -> None:
    """Verify confidential client files, raw exports, secrets, and DBs are excluded."""
    gitignore_lines = {line.strip() for line in _read_lines(REPO_ROOT / ".gitignore")}
    dockerignore_lines = {line.strip() for line in _read_lines(REPO_ROOT / ".dockerignore")}

    required_shared = {
        ".venv/",
        "*.pdf",
        "*.zip",
        "*.csv",
        "*.parquet",
        "*.duckdb",
        "*.db",
        "*.sqlite",
        "*.pem",
        "*.key",
        ".env",
        ".env.*",
        "data/raw/*",
        "data/clean/*",
        "data/quarantine/*",
        "data/warehouse/*",
    }
    assert required_shared.issubset(gitignore_lines)
    assert required_shared.issubset(dockerignore_lines)
    assert "!tests/fixtures/*.csv" in gitignore_lines
    assert {".git/", ".github/", "docs/", "tests/", "notebooks/", "reports/"}.issubset(
        dockerignore_lines
    )


@pytest.mark.skipif(IN_CONTAINER, reason="Makefile is intentionally excluded from runtime Docker image.")
def test_makefile_keeps_unimplemented_week2_3_targets_guarded() -> None:
    """Verify reserved unimplemented targets stay disabled while AC-04/AC-05 targets invoke real CLIs."""
    makefile_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("ingest", "validate", "warehouse", "dashboard"):
        pattern = rf"(?ms)^{target}:\s*\n\t@?\$\(PYTHON\) -c .*sys\.exit\("
        assert re.search(pattern, makefile_text), f"Target {target!r} must exit nonzero while unimplemented."
    assert re.search(r"(?ms)^rebuild:\s*\n\t@?\$\(PYTHON\) -m pipeline\.rebuild\b", makefile_text)
    assert re.search(r"(?ms)^privacy:\s*\n\t@?\$\(PYTHON\) -m pipeline\.privacy\b", makefile_text)


@pytest.mark.skipif(
    not (REPO_ROOT / ".git").exists(),
    reason="Git repository metadata is intentionally absent inside runtime container.",
)
def test_git_index_contains_no_confidential_or_generated_data() -> None:
    """Verify no PDFs, ZIPs, DuckDB/Parquet files, secrets, or raw CSVs are tracked in Git."""
    proc = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    assert tracked

    forbidden_suffixes = (".pdf", ".zip", ".parquet", ".duckdb", ".db", ".sqlite", ".pem", ".key")
    for rel_path in tracked:
        lower = rel_path.lower()
        assert not lower.endswith(forbidden_suffixes), f"Forbidden tracked artifact: {rel_path}"
        if lower.endswith(".csv"):
            assert rel_path.startswith("tests/fixtures/"), f"Non-fixture CSV tracked: {rel_path}"
        assert ".env" not in Path(rel_path).name.lower() or Path(rel_path).name == ".env.example"


@pytest.mark.skipif(
    not (REPO_ROOT / ".git").exists(),
    reason="Git repository metadata is intentionally absent inside runtime container.",
)
def test_git_check_ignore_blocks_sensitive_and_generated_paths() -> None:
    """Verify git check-ignore actually matches confidential datasets, credentials, and DBs."""
    sensitive_samples = [
        "VidarbhaUrja-BRD-v1.0.pdf",
        "VUVL_report_formats.pdf",
        "VUVL_dockets_Nov25_Oct26.zip",
        "data/raw/VUVL_dockets_2025_11.csv",
        "data/clean/clean_dockets.parquet",
        "data/quarantine/quarantine_dockets.parquet",
        "data/warehouse/civicpulse.duckdb",
        "data/warehouse/civicpulse.duckdb.wal",
        ".env",
        ".env.local",
        "private.pem",
        "signing.p12",
        "service-credentials.json",
        ".secrets/api_key.txt",
        "archive.tar.gz",
    ]
    for sample in sensitive_samples:
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "check-ignore", "--quiet", sample],
            check=False,
        )
        assert proc.returncode == 0, f"Sensitive path is NOT ignored by .gitignore: {sample}"


@pytest.mark.skipif(not IN_CONTAINER, reason="Container runtime hygiene checks run inside Docker.")
def test_container_runs_non_root_with_clean_app_tree() -> None:
    """Verify containerized /app runs non-root with sql/, metrics/, and dashboard/ and zero leaked artifacts."""
    if hasattr(os, "geteuid"):
        assert os.geteuid() != 0

    for rel_dir in ("pipeline", "sql", "metrics", "dashboard", "data/raw", "data/clean", "data/quarantine", "data/warehouse"):
        assert (REPO_ROOT / rel_dir).is_dir()

    for forbidden_dir in (".git", ".github", ".venv", "docs", "notebooks", "reports"):
        assert not (REPO_ROOT / forbidden_dir).exists()

    for item in REPO_ROOT.rglob("*"):
        if not item.is_file() or "tests" in item.parts:
            continue
        assert item.suffix.lower() not in {".pdf", ".zip", ".csv", ".parquet", ".duckdb", ".db", ".sqlite"}
