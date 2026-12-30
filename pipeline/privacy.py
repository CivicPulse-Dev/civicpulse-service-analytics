"""Local privacy and PII verification checks for CivicPulse Phase 1 (AC-04).

Verifies that no consumer personal data (CONSUMER_NAME, CONTACT, phone numbers,
emails, or sensitive source values) appears outside raw source exports across:
- DuckDB analytical tables, views, ingestion tables, and quarantine tables
- Clean and quarantine Parquet files
- Generated pipeline logs, reports, and exported analytical artifacts
- Dashboard-visible analytical fields and SQL views
- Git-tracked project files

Security contract:
- Never prints or logs raw sensitive values detected during scans.
- Reports only artifact categories, file/object names, detector types, and counts.
- Clearly distinguishes schema column checks from content checks and marks
  absent/unscanned artifact categories as ``UNAVAILABLE`` rather than ``PASS``.
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
from typing import Iterable, Literal, Sequence

import duckdb
import pandas as pd
import pyarrow.parquet as pq

from pipeline.config import WorkspacePaths
from pipeline.warehouse import FORBIDDEN_PII_COLUMNS, KNOWN_VUVL_SUBDIVISIONS

PrivacyStatus = Literal["PASS", "FAIL", "UNAVAILABLE"]

EXTENDED_FORBIDDEN_PII_COLUMNS: frozenset[str] = frozenset(
    {col.lower() for col in FORBIDDEN_PII_COLUMNS}
    | {
        "consumer_phone",
        "phone_no",
        "mobile_no",
        "telephone",
        "email",
        "email_id",
        "consumer_email",
        "address",
        "consumer_address",
    }
)

# Exact 10-digit Indian mobile pattern (allows +91 prefix; rejects 12+ digit docket IDs & hex hashes).
PHONE_VALUE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])(?:\+91[\s-]?)?[6-9]\d{9}(?![A-Za-z0-9_])")
EMAIL_VALUE_PATTERN = re.compile(
    r"(?i)(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9._%+-])"
)
STRUCTURED_PII_PATTERN = re.compile(
    r"(?i)\b(?:consumer_name|contact|contact_no|phone_no|mobile_no|mobile|consumer_address)\b"
    r"\s*[:=]\s*(?!REDACTED\b|DROPPED\b|REMOVED\b|STRIPPED\b|NULL\b|NONE\b|<REDACTED>)"
    r"['\"]?[A-Za-z0-9+][^\r\n,;]{1,}"
)

FORBIDDEN_GIT_SUFFIXES: tuple[str, ...] = (
    ".pdf",
    ".zip",
    ".parquet",
    ".duckdb",
    ".db",
    ".sqlite",
    ".pem",
    ".key",
)

SCAN_ARTIFACT_SUFFIXES: frozenset[str] = frozenset(
    {".log", ".txt", ".csv", ".tsv", ".json", ".html", ".md"}
)

DOMAIN_EXCLUSION_WORDS: frozenset[str] = frozenset(
    {name.upper() for name in KNOWN_VUVL_SUBDIVISIONS}
    | {
        "NO SUPPLY",
        "LINE SNAPPED",
        "TRANSFORMER",
        "STREET LIGHT",
        "VOLTAGE",
        "METER",
        "BILLING",
        "NEW CONNECTION",
        "TESTING",
        "CLOSED",
        "OPEN",
        "URBAN",
        "RURAL",
        "UNALLOCATED",
        "UNKNOWN",
        "PENDING",
        "NONE",
        "NULL",
    }
)


class PrivacyVerificationError(RuntimeError):
    """Raised when AC-04 privacy verification detects PII exposure or missing required artifacts."""


@dataclass(frozen=True)
class ArtifactPrivacyCheck:
    """Result for one privacy verification artifact category (strictly non-PII metadata)."""

    category: str
    scope_type: Literal["schema", "content", "hygiene", "schema+content"]
    status: PrivacyStatus
    items_scanned: int
    findings_count: int
    detail: str


@dataclass(frozen=True)
class PrivacyVerificationReport:
    """Complete aggregate AC-04 privacy verification report."""

    checks: tuple[ArtifactPrivacyCheck, ...]
    passed: bool
    schema_findings: int
    content_findings: int
    hygiene_findings: int
    unavailable_categories: tuple[str, ...]


@dataclass(frozen=True)
class _SensitiveSourceIndex:
    """In-memory index of sensitive source phones and names (never serialized or printed)."""

    source_files_scanned: int
    normalized_phones: frozenset[str]
    normalized_names: frozenset[str]
    names_by_first_word: dict[str, tuple[str, ...]]


DIGIT_RUN_PATTERN = re.compile(r"\d[\d\s-]{6,15}\d")
ALPHA_WORD_PATTERN = re.compile(r"[a-z]+")


def _normalize_phone_digits(raw_value: object) -> str:
    if raw_value is None:
        return ""
    digits = re.sub(r"\D", "", str(raw_value))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) < 8 or len(set(digits)) == 1:
        return ""
    return digits


def _normalize_name(raw_value: object) -> str:
    if raw_value is None:
        return ""
    cleaned = " ".join(str(raw_value).strip().split())
    if len(cleaned) < 5:
        return ""
    upper = cleaned.upper()
    if upper in DOMAIN_EXCLUSION_WORDS:
        return ""
    if not re.search(r"[A-Za-z]", cleaned):
        return ""
    return cleaned.casefold()


def _load_sensitive_source_index(raw_dir: Path | None) -> _SensitiveSourceIndex | None:
    """Read raw CSV `CONSUMER_NAME`/`CONTACT` columns read-only in memory without logging values."""
    if raw_dir is None or not raw_dir.is_dir():
        return None
    csv_files = sorted(raw_dir.glob("*.csv"))
    if not csv_files:
        return None

    phones: set[str] = set()
    names: set[str] = set()
    for csv_file in csv_files:
        header_df = pd.read_csv(csv_file, nrows=0, dtype=str)
        target_cols = [
            col
            for col in header_df.columns
            if col.strip().upper() in {"CONSUMER_NAME", "CONTACT", "PHONE", "MOBILE"}
        ]
        if not target_cols:
            continue
        for chunk in pd.read_csv(
            csv_file,
            usecols=target_cols,
            dtype=str,
            keep_default_na=False,
            chunksize=10_000,
        ):
            for col in target_cols:
                upper_col = col.strip().upper()
                if upper_col == "CONSUMER_NAME":
                    for val in chunk[col]:
                        norm_name = _normalize_name(val)
                        if norm_name:
                            names.add(norm_name)
                else:
                    for val in chunk[col]:
                        norm_phone = _normalize_phone_digits(val)
                        if norm_phone:
                            phones.add(norm_phone)

    by_first_word: dict[str, list[str]] = {}
    for nm in names:
        m = ALPHA_WORD_PATTERN.search(nm)
        if m:
            by_first_word.setdefault(m.group(0), []).append(nm)

    return _SensitiveSourceIndex(
        source_files_scanned=len(csv_files),
        normalized_phones=frozenset(phones),
        normalized_names=frozenset(names),
        names_by_first_word={k: tuple(v) for k, v in by_first_word.items()},
    )


def _scan_text_series(
    values: Iterable[object],
    source_index: _SensitiveSourceIndex | None = None,
) -> tuple[int, int, int, int]:
    """Return aggregate counts `(phone_hits, email_hits, structured_hits, known_source_hits)`."""
    phone_hits = 0
    email_hits = 0
    structured_hits = 0
    known_hits = 0

    for val in values:
        if val is None or (isinstance(val, float) and pd.isna(val)):
            continue
        text = str(val)
        if not text:
            continue
        if PHONE_VALUE_PATTERN.search(text):
            phone_hits += 1
        if EMAIL_VALUE_PATTERN.search(text):
            email_hits += 1
        if STRUCTURED_PII_PATTERN.search(text):
            structured_hits += 1
        if source_index is not None:
            matched_known = False
            if source_index.normalized_phones and DIGIT_RUN_PATTERN.search(text):
                for raw_run in DIGIT_RUN_PATTERN.findall(text):
                    norm_run = _normalize_phone_digits(raw_run)
                    if norm_run and norm_run in source_index.normalized_phones:
                        matched_known = True
                        break
            if not matched_known and source_index.normalized_names:
                folded = " ".join(text.strip().split()).casefold()
                if folded in source_index.normalized_names:
                    matched_known = True
                else:
                    for word in set(ALPHA_WORD_PATTERN.findall(folded)):
                        for candidate in source_index.names_by_first_word.get(word, ()):
                            if candidate in folded:
                                matched_known = True
                                break
                        if matched_known:
                            break
            if matched_known:
                known_hits += 1

    return phone_hits, email_hits, structured_hits, known_hits


def _scan_duckdb(
    db_path: Path | None,
    source_index: _SensitiveSourceIndex | None,
) -> tuple[ArtifactPrivacyCheck, ArtifactPrivacyCheck, ArtifactPrivacyCheck | None]:
    """Check DuckDB `main` schema columns and table/view values strictly read-only."""
    if db_path is None:
        return (
            ArtifactPrivacyCheck("duckdb_schema", "schema", "UNAVAILABLE", 0, 0, "No --db path supplied"),
            ArtifactPrivacyCheck("duckdb_content", "content", "UNAVAILABLE", 0, 0, "No --db path supplied"),
            None,
        )
    resolved = db_path.resolve()
    if not resolved.is_file():
        return (
            ArtifactPrivacyCheck("duckdb_schema", "schema", "UNAVAILABLE", 0, 0, f"DB missing: {resolved.name}"),
            ArtifactPrivacyCheck("duckdb_content", "content", "UNAVAILABLE", 0, 0, f"DB missing: {resolved.name}"),
            None,
        )

    conn = duckdb.connect(str(resolved), read_only=True)
    try:
        objects = conn.execute(
            """
            SELECT table_name, table_type
            FROM information_schema.tables
            WHERE table_schema = 'main'
            ORDER BY table_name
            """
        ).fetchall()
        columns = conn.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'main'
            ORDER BY table_name, ordinal_position
            """
        ).fetchall()

        bad_cols = sorted(
            {
                f"{tbl}.{col}"
                for tbl, col, _ in columns
                if str(col).strip().lower() in EXTENDED_FORBIDDEN_PII_COLUMNS
            }
        )
        schema_check = ArtifactPrivacyCheck(
            category="duckdb_schema",
            scope_type="schema",
            status="FAIL" if bad_cols else "PASS",
            items_scanned=len(objects),
            findings_count=len(bad_cols),
            detail=(
                f"Forbidden PII column names in DuckDB objects: {bad_cols}"
                if bad_cols
                else f"0 forbidden PII columns across {len(objects)} tables/views"
            ),
        )

        # Scan base tables (views project base tables; scanning views covers computed projections too).
        total_phone = 0
        total_email = 0
        total_struct = 0
        total_known = 0
        bad_objects: set[str] = set()
        varchar_cols_by_obj: dict[str, list[str]] = {}
        for tbl, col, dtype in columns:
            if any(tok in str(dtype).upper() for tok in ("VARCHAR", "TEXT", "STRING", "CHAR")):
                varchar_cols_by_obj.setdefault(str(tbl), []).append(str(col))

        for tbl, _ in objects:
            cols = varchar_cols_by_obj.get(str(tbl), [])
            if not cols:
                continue
            quoted_cols = ", ".join(f'"{c}"' for c in cols)
            df = conn.execute(f'SELECT {quoted_cols} FROM "{tbl}"').fetchdf()
            for col in cols:
                ph, em, st, kn = _scan_text_series(df[col].tolist(), source_index)
                if ph or em or st or kn:
                    bad_objects.add(f"{tbl}.{col}")
                total_phone += ph
                total_email += em
                total_struct += st
                total_known += kn

        content_findings = total_phone + total_email + total_struct
        content_detail = (
            f"Detections across {sorted(bad_objects)}: phone={total_phone}, email={total_email}, structured={total_struct}"
            if content_findings
            else f"0 regex/structured PII matches across {len(objects)} DuckDB objects"
        )
        content_check = ArtifactPrivacyCheck(
            category="duckdb_content",
            scope_type="content",
            status="FAIL" if content_findings else "PASS",
            items_scanned=len(objects),
            findings_count=content_findings,
            detail=content_detail,
        )

        known_check = None
        if source_index is not None:
            known_check = ArtifactPrivacyCheck(
                category="known_source_values_duckdb",
                scope_type="content",
                status="FAIL" if total_known else "PASS",
                items_scanned=len(objects),
                findings_count=total_known,
                detail=(
                    f"Matched {total_known} known source PII field value(s) in {sorted(bad_objects)}"
                    if total_known
                    else f"0 matches against {source_index.source_files_scanned} source CSV(s)"
                ),
            )
        return schema_check, content_check, known_check
    finally:
        conn.close()


def _scan_parquet_dirs(
    clean_dir: Path | None,
    quarantine_dir: Path | None,
    source_index: _SensitiveSourceIndex | None,
) -> tuple[ArtifactPrivacyCheck, ArtifactPrivacyCheck | None]:
    """Scan clean and quarantine Parquet files for forbidden columns and PII content."""
    parquet_files: list[Path] = []
    for d in (clean_dir, quarantine_dir):
        if d is not None and d.is_dir():
            parquet_files.extend(sorted(d.glob("*.parquet")))

    if not parquet_files:
        return (
            ArtifactPrivacyCheck(
                category="parquet_outputs",
                scope_type="schema+content",
                status="UNAVAILABLE",
                items_scanned=0,
                findings_count=0,
                detail="0 Parquet files found in clean/quarantine directories",
            ),
            None,
        )

    schema_leaks: list[str] = []
    phone_hits = 0
    email_hits = 0
    struct_hits = 0
    known_hits = 0
    leaky_files: set[str] = set()

    for pq_path in parquet_files:
        schema = pq.read_schema(pq_path)
        for field_name in schema.names:
            if field_name.strip().lower() in EXTENDED_FORBIDDEN_PII_COLUMNS:
                schema_leaks.append(f"{pq_path.name}.{field_name}")
                leaky_files.add(pq_path.name)
        df = pd.read_parquet(pq_path)
        for col in df.columns:
            if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == object:
                ph, em, st, kn = _scan_text_series(df[col].tolist(), source_index)
                if ph or em or st or kn:
                    leaky_files.add(f"{pq_path.name}.{col}")
                phone_hits += ph
                email_hits += em
                struct_hits += st
                known_hits += kn

    findings = len(schema_leaks) + phone_hits + email_hits + struct_hits
    pq_check = ArtifactPrivacyCheck(
        category="parquet_outputs",
        scope_type="schema+content",
        status="FAIL" if findings else "PASS",
        items_scanned=len(parquet_files),
        findings_count=findings,
        detail=(
            f"Leaks in {sorted(leaky_files)}: schema={schema_leaks}, phone={phone_hits}, "
            f"email={email_hits}, structured={struct_hits}"
            if findings
            else f"0 schema or content PII findings across {len(parquet_files)} Parquet file(s)"
        ),
    )

    known_check = None
    if source_index is not None:
        known_check = ArtifactPrivacyCheck(
            category="known_source_values_parquet",
            scope_type="content",
            status="FAIL" if known_hits else "PASS",
            items_scanned=len(parquet_files),
            findings_count=known_hits,
            detail=(
                f"Matched {known_hits} known source PII value(s) in {sorted(leaky_files)}"
                if known_hits
                else f"0 known-source matches across {len(parquet_files)} Parquet file(s)"
            ),
        )
    return pq_check, known_check


def _scan_text_artifacts(
    artifact_paths: Sequence[Path],
    source_index: _SensitiveSourceIndex | None,
) -> tuple[ArtifactPrivacyCheck, ArtifactPrivacyCheck | None]:
    """Scan generated logs, reports, and exported artifacts without echoing matches."""
    files_to_scan: list[Path] = []
    for path in artifact_paths:
        resolved = path.resolve()
        if resolved.is_file():
            files_to_scan.append(resolved)
        elif resolved.is_dir():
            for candidate in sorted(resolved.rglob("*")):
                if not candidate.is_file():
                    continue
                if candidate.name in {".gitkeep", "README.md"}:
                    continue
                if candidate.suffix.lower() in SCAN_ARTIFACT_SUFFIXES or candidate.suffix.lower() == ".parquet":
                    files_to_scan.append(candidate)

    if not files_to_scan:
        return (
            ArtifactPrivacyCheck(
                category="logs_and_reports",
                scope_type="content",
                status="UNAVAILABLE",
                items_scanned=0,
                findings_count=0,
                detail="0 generated log, report, or export artifacts supplied/present",
            ),
            None,
        )

    phone_hits = 0
    email_hits = 0
    struct_hits = 0
    known_hits = 0
    flagged_files: set[str] = set()

    for file_path in files_to_scan:
        if file_path.suffix.lower() == ".parquet":
            df = pd.read_parquet(file_path)
            values: list[object] = []
            for col in df.columns:
                if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == object:
                    values.extend(df[col].tolist())
            ph, em, st, kn = _scan_text_series(values, source_index)
        else:
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
            ph, em, st, kn = _scan_text_series(lines, source_index)

        if ph or em or st or kn:
            flagged_files.add(file_path.name)
        phone_hits += ph
        email_hits += em
        struct_hits += st
        known_hits += kn

    findings = phone_hits + email_hits + struct_hits
    check = ArtifactPrivacyCheck(
        category="logs_and_reports",
        scope_type="content",
        status="FAIL" if findings else "PASS",
        items_scanned=len(files_to_scan),
        findings_count=findings,
        detail=(
            f"PII indicators in {sorted(flagged_files)}: phone={phone_hits}, email={email_hits}, structured={struct_hits}"
            if findings
            else f"0 PII content indicators across {len(files_to_scan)} log/report artifact(s)"
        ),
    )

    known_check = None
    if source_index is not None:
        known_check = ArtifactPrivacyCheck(
            category="known_source_values_artifacts",
            scope_type="content",
            status="FAIL" if known_hits else "PASS",
            items_scanned=len(files_to_scan),
            findings_count=known_hits,
            detail=(
                f"Matched {known_hits} known source PII value(s) in {sorted(flagged_files)}"
                if known_hits
                else f"0 known-source matches across {len(files_to_scan)} log/report artifact(s)"
            ),
        )
    return check, known_check


def _scan_dashboard_fields(project_root: Path) -> ArtifactPrivacyCheck:
    """Verify `dashboard/app.py` queries and exposed columns contain no forbidden PII fields."""
    app_path = project_root / "dashboard" / "app.py"
    if not app_path.is_file():
        return ArtifactPrivacyCheck(
            category="dashboard_fields",
            scope_type="schema",
            status="UNAVAILABLE",
            items_scanned=0,
            findings_count=0,
            detail="dashboard/app.py not present",
        )

    source_text = app_path.read_text(encoding="utf-8")
    tree = ast.parse(source_text, filename=str(app_path))
    string_literals = {
        node.value.strip().lower()
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    leaked = sorted(
        token
        for token in string_literals
        if token in EXTENDED_FORBIDDEN_PII_COLUMNS
        or any(
            re.search(rf"\b{re.escape(pii)}\b", token)
            for pii in EXTENDED_FORBIDDEN_PII_COLUMNS
        )
    )
    return ArtifactPrivacyCheck(
        category="dashboard_fields",
        scope_type="schema",
        status="FAIL" if leaked else "PASS",
        items_scanned=1,
        findings_count=len(leaked),
        detail=(
            f"Dashboard references forbidden PII field token(s): {leaked}"
            if leaked
            else "0 forbidden PII columns or SQL selectors referenced in dashboard/app.py"
        ),
    )


def _scan_git_tracked_files(project_root: Path) -> ArtifactPrivacyCheck:
    """Verify Git-tracked files contain zero confidential exports, DBs, secrets, or fixture PII."""
    if not (project_root / ".git").exists():
        return ArtifactPrivacyCheck(
            category="git_tracked_files",
            scope_type="hygiene",
            status="UNAVAILABLE",
            items_scanned=0,
            findings_count=0,
            detail=".git directory absent (runtime container or exported archive)",
        )

    proc = subprocess.run(
        ["git", "-C", str(project_root), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    violations: list[str] = []

    for rel in tracked:
        lower = rel.lower()
        name_lower = Path(rel).name.lower()
        if lower.endswith(FORBIDDEN_GIT_SUFFIXES):
            violations.append(f"forbidden_artifact:{rel}")
        elif lower.endswith(".csv") and not lower.startswith("tests/fixtures/"):
            violations.append(f"non_fixture_csv:{rel}")
        elif ".env" in name_lower and name_lower != ".env.example":
            violations.append(f"env_secret:{rel}")

        if lower.startswith("tests/fixtures/") and lower.endswith(".csv"):
            csv_path = project_root / rel
            if csv_path.is_file():
                df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
                for col in df.columns:
                    # Synthetic raw-input fixtures intentionally declare schema headers like CONSUMER_NAME/CONTACT
                    # with non-PII placeholders (tested in test_pipeline.py); scan cell values for actual PII leaks.
                    ph, em, st, _ = _scan_text_series(df[col].tolist(), None)
                    if ph or em or st:
                        violations.append(f"fixture_pii_val:{rel}.{col}")

    return ArtifactPrivacyCheck(
        category="git_tracked_files",
        scope_type="hygiene",
        status="FAIL" if violations else "PASS",
        items_scanned=len(tracked),
        findings_count=len(violations),
        detail=(
            f"Git hygiene violations: {violations[:10]}"
            if violations
            else f"0 confidential files, secrets, or fixture PII across {len(tracked)} tracked files"
        ),
    )


def run_privacy_verification(
    *,
    project_root: Path | None = None,
    db_path: Path | None = None,
    clean_dir: Path | None = None,
    quarantine_dir: Path | None = None,
    raw_dir: Path | None = None,
    artifact_paths: Sequence[Path] | None = None,
    require_db: bool = False,
    require_parquet: bool = False,
    require_reports_or_logs: bool = False,
    require_git: bool = False,
) -> PrivacyVerificationReport:
    """Execute multi-artifact AC-04 privacy checks and return aggregate results only."""
    paths = WorkspacePaths.from_root(project_root)
    source_index = _load_sensitive_source_index(raw_dir)

    checks: list[ArtifactPrivacyCheck] = []
    db_schema_chk, db_content_chk, db_known_chk = _scan_duckdb(db_path, source_index)
    checks.extend([db_schema_chk, db_content_chk])
    if db_known_chk is not None:
        checks.append(db_known_chk)

    pq_chk, pq_known_chk = _scan_parquet_dirs(clean_dir, quarantine_dir, source_index)
    checks.append(pq_chk)
    if pq_known_chk is not None:
        checks.append(pq_known_chk)

    default_artifacts = list(artifact_paths) if artifact_paths is not None else [
        paths.project_root / "reports",
        paths.project_root / "exports",
    ]
    art_chk, art_known_chk = _scan_text_artifacts(default_artifacts, source_index)
    checks.append(art_chk)
    if art_known_chk is not None:
        checks.append(art_known_chk)

    checks.append(_scan_dashboard_fields(paths.project_root))
    checks.append(_scan_git_tracked_files(paths.project_root))

    if source_index is None:
        checks.append(
            ArtifactPrivacyCheck(
                category="known_source_values",
                scope_type="content",
                status="UNAVAILABLE",
                items_scanned=0,
                findings_count=0,
                detail="No --raw-dir CSV files supplied; known source value cross-check not run",
            )
        )

    # Enforce explicit missing-artifact failures when callers require specific layers.
    required_unavailable_failures: list[ArtifactPrivacyCheck] = []
    for chk in checks:
        must_exist = (
            (require_db and chk.category in {"duckdb_schema", "duckdb_content"})
            or (require_parquet and chk.category == "parquet_outputs")
            or (require_reports_or_logs and chk.category == "logs_and_reports")
            or (require_git and chk.category == "git_tracked_files")
        )
        if must_exist and chk.status == "UNAVAILABLE":
            required_unavailable_failures.append(
                ArtifactPrivacyCheck(
                    category=chk.category,
                    scope_type=chk.scope_type,
                    status="FAIL",
                    items_scanned=chk.items_scanned,
                    findings_count=1,
                    detail=f"Required artifact unavailable: {chk.detail}",
                )
            )
        else:
            required_unavailable_failures.append(chk)

    final_checks = tuple(required_unavailable_failures)
    schema_findings = sum(
        c.findings_count for c in final_checks if c.status == "FAIL" and c.scope_type in {"schema", "schema+content"}
    )
    content_findings = sum(
        c.findings_count for c in final_checks if c.status == "FAIL" and c.scope_type == "content"
    )
    hygiene_findings = sum(
        c.findings_count for c in final_checks if c.status == "FAIL" and c.scope_type == "hygiene"
    )
    unavailable = tuple(c.category for c in final_checks if c.status == "UNAVAILABLE")
    passed = all(c.status != "FAIL" for c in final_checks)

    return PrivacyVerificationReport(
        checks=final_checks,
        passed=passed,
        schema_findings=schema_findings,
        content_findings=content_findings,
        hygiene_findings=hygiene_findings,
        unavailable_categories=unavailable,
    )


def build_parser() -> argparse.ArgumentParser:
    """Build CLI parser for local AC-04 privacy verification."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.privacy",
        description=(
            "Run local AC-04 privacy & PII checks across DuckDB, Parquet outputs, "
            "generated logs/reports, dashboard fields, and Git-tracked files without "
            "printing raw sensitive values."
        ),
    )
    parser.add_argument("--project-root", type=Path, default=None, help="Repository root override.")
    parser.add_argument("--db", type=Path, default=None, help="DuckDB database path (opened read-only).")
    parser.add_argument("--clean-dir", type=Path, default=None, help="Clean Parquet directory.")
    parser.add_argument("--quarantine-dir", type=Path, default=None, help="Quarantine Parquet directory.")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=None,
        help="Optional authorized local raw CSV directory for read-only known-source value verification.",
    )
    parser.add_argument(
        "--artifact",
        action="append",
        type=Path,
        default=None,
        help="Log, report, or export file/directory to scan (repeatable).",
    )
    parser.add_argument("--require-db", action="store_true", help="Fail if --db is missing or unavailable.")
    parser.add_argument(
        "--require-parquet",
        action="store_true",
        help="Fail if Parquet clean/quarantine files are absent.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute AC-04 privacy verification CLI and exit nonzero on confirmed violations."""
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    paths = WorkspacePaths.from_root(args.project_root)

    try:
        report = run_privacy_verification(
            project_root=paths.project_root,
            db_path=args.db,
            clean_dir=args.clean_dir or paths.clean_dir,
            quarantine_dir=args.quarantine_dir or paths.quarantine_dir,
            raw_dir=args.raw_dir,
            artifact_paths=args.artifact,
            require_db=args.require_db,
            require_parquet=args.require_parquet,
        )
    except (duckdb.Error, ValueError, OSError) as exc:
        print(f"[PRIVACY][FAIL] Verification aborted safely: {exc}", file=sys.stderr)
        return 1

    tag = "PASS" if report.passed else "FAIL"
    print(f"[PRIVACY][{tag}] checks={len(report.checks)} | unavailable={list(report.unavailable_categories)}")
    for chk in report.checks:
        print(
            f"  - [{chk.status}] {chk.category} ({chk.scope_type}): "
            f"items={chk.items_scanned}, findings={chk.findings_count} | {chk.detail}"
        )

    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
