"""Single-command reproducible pipeline rebuild orchestrator for CivicPulse (AC-05).

Executes the full analytical pipeline into an isolated staging workspace and
promotes validated outputs atomically only when every stage passes:
1. Source input validation (files present, SHA-256 read-only pre-hash)
2. Ingestion and data-quality checks (upstream PR #6 or injected callback)
3. DuckDB and Parquet reconciliation
4. Analytical warehouse construction (confirmed vs explicit opt-in rules)
5. Centralized analytical measures verification (`metrics`)
6. Read-only acceptance audit (PR #13 `pipeline.audit` or injected callback)
7. Local multi-artifact privacy verification (`pipeline.privacy`)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, fields
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Callable, Literal, Mapping, Sequence
import uuid

import duckdb
import pandas as pd

from metrics import (
    QueryFilter,
    compute_daily_backlog_trend,
    compute_docket_kpis,
    compute_feeder_event_summary,
    compute_missed_standard_list,
    compute_sop_monthly_statement,
    compute_subdivision_ranking,
    compute_urban_rural_comparison,
    compute_weekly_docket_position,
)
from pipeline.config import WorkspacePaths
from pipeline.ingest import get_ingestion_contract
from pipeline.privacy import PrivacyVerificationReport, run_privacy_verification
from pipeline.synthetic_dev_db import DEFAULT_SYNTHETIC_CUTOFF
from pipeline.warehouse import (
    WarehouseBuildConfig,
    WarehouseBuildResult,
    build_warehouse,
    validate_upstream_fct_dockets,
)

RebuildMode = Literal["synthetic", "client"]
IngestFn = Callable[[Path, Path], object]
AuditFn = Callable[[Path, Path | None, str], object]

ALLOWED_CLASSIFICATION_SCENARIOS: tuple[str, ...] = (
    "confirmed_only",
    "three_rural_assumed_only",
    "scenario_a_six_rural",
    "scenario_b_three_rural",
)

DEFAULT_SYNTHETIC_REBUILD_DB_NAME = "civicpulse_synthetic_rebuild.duckdb"
PROTECTED_SYNTHETIC_DEV_DB_NAME = "civicpulse_synthetic_dev.duckdb"

SYNTHETIC_TARGETS_ROWS: list[dict[str, object]] = [
    {"NATURE": "NO SUPPLY", "URBAN_HRS": 4, "RURAL_HRS": 24},
    {"NATURE": "LINE SNAPPED", "URBAN_HRS": 6, "RURAL_HRS": 24},
    {"NATURE": "TRANSFORMER", "URBAN_HRS": 24, "RURAL_HRS": 48},
    {"NATURE": "VOLTAGE", "URBAN_HRS": 240, "RURAL_HRS": 240},
    {"NATURE": "METER", "URBAN_HRS": 168, "RURAL_HRS": 360},
    {"NATURE": "STREET LIGHT", "URBAN_HRS": 72, "RURAL_HRS": 168},
]

SYNTHETIC_RAW_COLUMNS: tuple[str, ...] = (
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
)


class RebuildPipelineError(RuntimeError):
    """Raised cleanly when any AC-05 rebuild preflight, stage, or safety guard fails."""


@dataclass(frozen=True)
class RebuildSummary:
    """Auditable non-PII summary of a completed single-command pipeline rebuild."""

    mode: RebuildMode
    db_path: str
    clean_parquet_path: str
    quarantine_parquet_path: str
    summary_log_path: str
    as_of_cutoff_ts: str
    source_files_checked: int
    fct_dockets_rows: int
    quarantine_rows: int
    enriched_rows: int
    feeder_events_rows: int
    daily_position_rows: int
    evaluated_closed_count: int
    within_std_count: int
    privacy_status: str
    timestamps_verified: bool
    classification_scenario: str = "confirmed_only"


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65_536)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _snapshot_source_hashes(files: Sequence[Path]) -> dict[Path, str]:
    return {f.resolve(): _sha256_file(f) for f in sorted(files)}


def _verify_sources_unchanged(before: Mapping[Path, str]) -> None:
    for path, digest in before.items():
        if not path.is_file():
            raise RebuildPipelineError(f"Source file disappeared during rebuild: {path.name}")
        if _sha256_file(path) != digest:
            raise RebuildPipelineError(f"Source file was modified during rebuild (forbidden): {path.name}")


def _write_synthetic_raw_bundle(raw_dir: Path, targets_path: Path) -> list[Path]:
    """Generate deterministic multi-month synthetic raw VUVL CSVs (including fake PII columns)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    targets_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(SYNTHETIC_TARGETS_ROWS).to_csv(targets_path, index=False)

    # Wholly fictional non-real records across 2026-04 and 2026-07 (tests quarantine + April + cutoff).
    apr_rows = [
        ("SYN-REB-202604-001", "2026-04-02 09:00:00", "2026-04-02 11:00:00", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "Synthetic Patron One", "9000000001", "F-SYN-HIN-01", "RES"),
        ("SYN-REB-202604-002", "2026-04-02 09:10:00", "2026-04-02 12:00:00", "NO SUPPLY", "HINGNA", "CLOSED", "CALL CENTRE", "Synthetic Patron Two", "9000000002", "F-SYN-HIN-01", "RES"),
        ("SYN-REB-202604-003", "2026-04-10 10:00:00", "2026-04-12 10:00:00", "VOLTAGE", "DHARAMPETH", "CLOSED", "APP", "Synthetic Patron Three", "9000000003", "F-SYN-DHA-01", "COM"),
        ("SYN-REB-202604-004", "2026-04-20 14:00:00", "", "METER", "BUTIBORI", "OPEN", "WEB", "Synthetic Patron Four", "9000000004", "F-SYN-BUT-01", "AG"),
        ("SYN-REB-202604-TEST", "2026-04-25 11:00:00", "2026-04-25 12:00:00", "TEST", "HINGNA", "CLOSED", "APP", "Synthetic Test User", "9000000005", "F-SYN-HIN-01", "RES"),
    ]
    jul_rows = [
        ("SYN-REB-202607-001", "2026-07-10 08:00:00", "2026-07-10 11:00:00", "LINE SNAPPED", "SADAR", "CLOSED", "CALL CENTRE", "Synthetic Patron Six", "9000000006", "F-SYN-SAD-01", "RES"),
        ("SYN-REB-202607-002", "2026-07-15 09:00:00", "2026-07-17 15:00:00", "NO SUPPLY", "KAMPTEE", "CLOSED", "APP", "Synthetic Patron Seven", "9000000007", "F-SYN-KAM-01", "RES"),
        ("SYN-REB-202607-003", "2026-07-28 18:00:00", "", "TRANSFORMER", "KATOL", "OPEN", "WEB", "Synthetic Patron Eight", "9000000008", "F-SYN-KAT-01", "RES"),
        ("SYN-REB-202607-BILL", "2026-07-29 10:00:00", "2026-07-29 11:00:00", "BILLING", "SADAR", "CLOSED", "APP", "Synthetic Out Of Scope", "9000000009", "", "RES"),
    ]

    files: list[Path] = []
    for fname, rows in (
        ("VUVL_dockets_2026_04.csv", apr_rows),
        ("VUVL_dockets_2026_07.csv", jul_rows),
    ):
        out_csv = raw_dir / fname
        pd.DataFrame(rows, columns=SYNTHETIC_RAW_COLUMNS).to_csv(out_csv, index=False)
        files.append(out_csv)
    return files


def _resolve_ingest_fn(custom_ingest_fn: IngestFn | None) -> IngestFn:
    if custom_ingest_fn is not None:
        return custom_ingest_fn
    contract = get_ingestion_contract()
    if contract.get("status") == "not_implemented_week1_placeholder":
        raise RebuildPipelineError(
            "Stage 2 (Ingestion) aborted: pipeline.ingest is still the Week 1 placeholder stub "
            "(pending integration of PR #6). No partial outputs were created."
        )
    from pipeline.ingest import ingest_all_months

    return lambda r_dir, root_dir: ingest_all_months(raw_dir=r_dir, project_root=root_dir)


def _resolve_audit_fn(custom_audit_fn: AuditFn | None) -> AuditFn:
    if custom_audit_fn is not None:
        return custom_audit_fn
    try:
        audit_mod = importlib.import_module("pipeline.audit")
    except ModuleNotFoundError as exc:
        raise RebuildPipelineError(
            "Stage 6 (Acceptance Audit) aborted: pipeline.audit is unavailable "
            "(pending integration of PR #13). No partial outputs were promoted."
        ) from exc

    run_audit = getattr(audit_mod, "run_warehouse_audit", None)
    if run_audit is None:
        raise RebuildPipelineError("pipeline.audit does not expose run_warehouse_audit.")
    return lambda db_p, base_p, m: run_audit(db_p, baseline_db_path=base_p, freeze_month=m)


def _validate_target_paths(
    *,
    mode: RebuildMode,
    target_db: Path,
    clean_dir: Path,
    quarantine_dir: Path,
    overwrite: bool,
) -> None:
    if target_db.name == PROTECTED_SYNTHETIC_DEV_DB_NAME:
        raise RebuildPipelineError(
            f"Refusing to target protected dev database '{PROTECTED_SYNTHETIC_DEV_DB_NAME}'."
        )
    if mode == "client" and "synthetic" in target_db.name.lower():
        raise RebuildPipelineError(
            f"Client mode cannot target synthetic database name '{target_db.name}'."
        )
    if mode == "synthetic" and target_db.name == "civicpulse.duckdb":
        raise RebuildPipelineError(
            "Synthetic mode must not overwrite client/production database name 'civicpulse.duckdb'."
        )

    clean_pq = clean_dir / "clean_dockets.parquet"
    quar_pq = quarantine_dir / "quarantine_dockets.parquet"
    wal_file = target_db.with_name(f"{target_db.name}.wal")

    if wal_file.exists():
        raise RebuildPipelineError(f"Refusing rebuild while WAL file exists at '{wal_file}'.")

    existing = [p for p in (target_db, clean_pq, quar_pq) if p.exists()]
    if existing and not overwrite:
        names = ", ".join(p.name for p in existing)
        raise RebuildPipelineError(
            f"Target output(s) already exist ({names}); pass --overwrite to perform a safe staged replacement."
        )


def _load_json_overrides(path: Path | None) -> dict[str, str] | None:
    if path is None:
        return None
    if not path.is_file():
        raise RebuildPipelineError(f"Subdivision overrides file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise RebuildPipelineError("Subdivision overrides JSON must map SUBDIVISION -> URBAN|RURAL|OPEN.")
    return {str(k): str(v) for k, v in raw.items()}


def _load_planned_shutdown_csv(path: Path | None) -> pd.DataFrame | None:
    if path is None:
        return None
    if not path.is_file():
        raise RebuildPipelineError(f"Planned shutdown CSV not found: {path}")
    return pd.read_csv(path)


def _atomic_copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst.with_name(f".{dst.name}.{uuid.uuid4().hex}.tmp")
    try:
        shutil.copy2(src, tmp_dst)
        tmp_dst.replace(dst)
    finally:
        if tmp_dst.exists():
            tmp_dst.unlink(missing_ok=True)


def run_rebuild(
    *,
    mode: RebuildMode,
    project_root: Path | None = None,
    raw_dir: Path | None = None,
    targets_path: Path | None = None,
    output_db_path: Path | None = None,
    clean_dir: Path | None = None,
    quarantine_dir: Path | None = None,
    summary_log_path: Path | None = None,
    as_of_cutoff: str | None = None,
    timestamps_verified: bool | None = None,
    classification_scenario: str = "confirmed_only",
    subdivision_overrides: Mapping[str, str] | None = None,
    planned_shutdown_df: pd.DataFrame | None = None,
    baseline_db_path: Path | None = None,
    freeze_month: str = "2026-04",
    overwrite: bool = False,
    ingest_fn: IngestFn | None = None,
    audit_fn: AuditFn | None = None,
) -> RebuildSummary:
    """Run all 7 AC-05 rebuild stages in isolated staging and promote outputs atomically."""
    paths = WorkspacePaths.from_root(project_root)

    if mode not in {"synthetic", "client"}:
        raise RebuildPipelineError(f"Unsupported rebuild mode: {mode!r}")

    normalized_scenario = str(classification_scenario or "confirmed_only").strip().lower()
    if normalized_scenario not in ALLOWED_CLASSIFICATION_SCENARIOS:
        raise RebuildPipelineError(
            f"Unsupported classification_scenario '{classification_scenario}'. "
            f"Allowed: {ALLOWED_CLASSIFICATION_SCENARIOS}"
        )

    supports_r19_scenario = any(
        f.name == "classification_scenario" for f in fields(WarehouseBuildConfig)
    )
    if normalized_scenario != "confirmed_only" and not supports_r19_scenario:
        raise RebuildPipelineError(
            f"Selected classification_scenario '{normalized_scenario}' requires R19 warehouse support "
            "(pending feat/week4-r19-classification-sensitivity integration)."
        )

    if mode == "client":
        if raw_dir is None:
            raise RebuildPipelineError("Client mode requires explicit --raw-dir.")
        if targets_path is None:
            raise RebuildPipelineError("Client mode requires explicit --targets.")
        if not as_of_cutoff:
            raise RebuildPipelineError("Client mode requires explicit --cutoff (YYYY-MM-DD HH:MM:SS).")
        effective_cutoff = as_of_cutoff
        effective_ts_verified = bool(timestamps_verified) if timestamps_verified is not None else False
        effective_overrides = subdivision_overrides
        default_db = paths.warehouse_dir / "civicpulse.duckdb"
    else:
        effective_cutoff = as_of_cutoff or DEFAULT_SYNTHETIC_CUTOFF
        effective_ts_verified = True if timestamps_verified is None else bool(timestamps_verified)
        effective_overrides = subdivision_overrides
        default_db = paths.warehouse_dir / DEFAULT_SYNTHETIC_REBUILD_DB_NAME

    target_db = (output_db_path or default_db).resolve()
    target_clean_dir = (clean_dir or paths.clean_dir).resolve()
    target_quar_dir = (quarantine_dir or paths.quarantine_dir).resolve()
    target_log = (
        summary_log_path or (target_db.parent / f"{target_db.stem}_rebuild_summary.json")
    ).resolve()

    _validate_target_paths(
        mode=mode,
        target_db=target_db,
        clean_dir=target_clean_dir,
        quarantine_dir=target_quar_dir,
        overwrite=overwrite,
    )

    ingest_runner = _resolve_ingest_fn(ingest_fn)
    audit_runner = _resolve_audit_fn(audit_fn)

    with tempfile.TemporaryDirectory(prefix="civicpulse_rebuild_") as stage_tmp:
        stage_root = Path(stage_tmp)
        for sub in ("raw", "clean", "quarantine", "warehouse"):
            (stage_root / "data" / sub).mkdir(parents=True, exist_ok=True)
        stage_logs_dir = stage_root / "logs"
        stage_logs_dir.mkdir(parents=True, exist_ok=True)

        # Stage 1: Source input validation & read-only checksum snapshot
        if mode == "synthetic" and raw_dir is None:
            stage_raw_dir = stage_root / "data" / "raw"
            effective_targets = (
                targets_path.resolve()
                if targets_path is not None
                else (stage_root / "synthetic_targets.csv")
            )
            if targets_path is None:
                source_csvs = _write_synthetic_raw_bundle(stage_raw_dir, effective_targets)
            else:
                if not effective_targets.is_file():
                    raise RebuildPipelineError(f"Targets file not found: {effective_targets}")
                source_csvs = _write_synthetic_raw_bundle(
                    stage_raw_dir, stage_root / "_unused_targets.csv"
                )
        else:
            assert raw_dir is not None
            stage_raw_dir = raw_dir.resolve()
            if not stage_raw_dir.is_dir():
                raise RebuildPipelineError(f"Raw CSV directory not found: {stage_raw_dir}")
            source_csvs = sorted(stage_raw_dir.glob("VUVL_dockets_20*.csv"))
            if not source_csvs:
                raise RebuildPipelineError(
                    f"No monthly CSV files (VUVL_dockets_20*.csv) found in '{stage_raw_dir}'."
                )
            effective_targets = (
                targets_path.resolve()
                if targets_path is not None
                else (stage_raw_dir / "VUVL_dockets_targets.csv")
            )
            if not effective_targets.is_file():
                raise RebuildPipelineError(f"SLA targets CSV not found: {effective_targets}")

        source_hashes = _snapshot_source_hashes([*source_csvs, effective_targets])

        # Stage 2: Ingestion & data-quality checks
        ingest_runner(stage_raw_dir, stage_root)

        staged_db = stage_root / "data" / "warehouse" / "civicpulse.duckdb"
        staged_clean_pq = stage_root / "data" / "clean" / "clean_dockets.parquet"
        staged_quar_pq = stage_root / "data" / "quarantine" / "quarantine_dockets.parquet"

        if not staged_db.is_file():
            raise RebuildPipelineError(f"Stage 2 did not produce expected DuckDB file: {staged_db}")

        # Validate upstream 14-column contract & Stage 3 DuckDB/Parquet reconciliation
        if not staged_clean_pq.is_file() or not staged_quar_pq.is_file():
            raise RebuildPipelineError(
                "Stage 3 failed: clean_dockets.parquet or quarantine_dockets.parquet missing in staging."
            )

        with duckdb.connect(str(staged_db), read_only=True) as conn:
            upstream_count = validate_upstream_fct_dockets(conn)
            quar_count = int(conn.execute("SELECT COUNT(*) FROM quarantine_dockets").fetchone()[0] or 0)
            db_docket_nos = {
                str(r[0]) for r in conn.execute("SELECT docket_no FROM fct_dockets").fetchall()
            }

        clean_pq_df = pd.read_parquet(staged_clean_pq)
        quar_pq_df = pd.read_parquet(staged_quar_pq)
        if len(clean_pq_df) != upstream_count or set(clean_pq_df["docket_no"].astype(str)) != db_docket_nos:
            raise RebuildPipelineError(
                f"Stage 3 mismatch: DuckDB fct_dockets ({upstream_count}) != clean_dockets.parquet ({len(clean_pq_df)})."
            )
        if len(quar_pq_df) != quar_count:
            raise RebuildPipelineError(
                f"Stage 3 mismatch: DuckDB quarantine_dockets ({quar_count}) != quarantine_dockets.parquet ({len(quar_pq_df)})."
            )

        # Stage 4: Warehouse construction
        wh_kwargs: dict[str, object] = {
            "as_of_cutoff": effective_cutoff,
            "targets_path": effective_targets,
            "subdivision_overrides": effective_overrides,
            "planned_shutdown_df": planned_shutdown_df,
            "timestamps_normalized_verified": effective_ts_verified,
        }
        if supports_r19_scenario:
            wh_kwargs["classification_scenario"] = normalized_scenario
        wh_result: WarehouseBuildResult = build_warehouse(
            WarehouseBuildConfig(**wh_kwargs),  # type: ignore[arg-type]
            db_path=staged_db,
            project_root=paths.project_root,
        )

        # Stage 5: Centralized analytical measures verification
        with duckdb.connect(str(staged_db), read_only=True) as conn:
            kpis = compute_docket_kpis(conn, QueryFilter())
            if int(kpis["volume_received"]) != wh_result.dockets_enriched_built:
                raise RebuildPipelineError(
                    "Stage 5 failed: centralized KPI volume_received != enriched docket count."
                )
            if (
                int(kpis["within_std_count"]) + int(kpis["late_count"])
                != int(kpis["evaluated_closed_count"])
            ):
                raise RebuildPipelineError("Stage 5 failed: SLA denominator reconciliation mismatch.")
            compute_urban_rural_comparison(conn)
            compute_subdivision_ranking(conn)
            compute_daily_backlog_trend(conn)
            compute_weekly_docket_position(conn)
            compute_sop_monthly_statement(conn)
            compute_feeder_event_summary(conn)
            compute_missed_standard_list(conn)

        # Stage 6: Read-only acceptance audit
        audit_runner(staged_db, baseline_db_path, freeze_month)

        # Write non-PII staged summary artifact so Stage 7 scans the generated log too
        staged_log = stage_logs_dir / "rebuild_summary.json"
        payload = {
            "mode": mode,
            "classification_scenario": normalized_scenario,
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "as_of_cutoff_ts": wh_result.as_of_cutoff_ts,
            "source_files_checked": len(source_csvs),
            "fct_dockets_rows": upstream_count,
            "quarantine_rows": quar_count,
            "enriched_rows": wh_result.dockets_enriched_built,
            "feeder_events_rows": wh_result.feeder_events_built,
            "daily_position_rows": wh_result.daily_positions_built,
            "evaluated_closed_count": int(kpis["evaluated_closed_count"]),
            "within_std_count": int(kpis["within_std_count"]),
            "timestamps_verified": effective_ts_verified,
        }
        staged_log.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        # Stage 7: AC-04 Privacy verification (strictly aggregate checks)
        privacy_report: PrivacyVerificationReport = run_privacy_verification(
            project_root=paths.project_root,
            db_path=staged_db,
            clean_dir=stage_root / "data" / "clean",
            quarantine_dir=stage_root / "data" / "quarantine",
            raw_dir=stage_raw_dir,
            artifact_paths=[staged_log],
            require_db=True,
            require_parquet=True,
            require_reports_or_logs=True,
        )
        if not privacy_report.passed:
            failed = [c.category for c in privacy_report.checks if c.status == "FAIL"]
            raise RebuildPipelineError(
                f"Stage 7 (Privacy verification) failed in categories: {failed}; aborting promotion."
            )

        # Confirm source files remained completely untouched (BRD Annexure A.2)
        _verify_sources_unchanged(source_hashes)

        # Clean up any DuckDB WAL before atomic copy
        staged_wal = staged_db.with_name(f"{staged_db.name}.wal")
        if staged_wal.exists():
            staged_wal.unlink()

        # Promote staged artifacts atomically only after ALL 7 stages pass
        _atomic_copy_file(staged_clean_pq, target_clean_dir / "clean_dockets.parquet")
        _atomic_copy_file(staged_quar_pq, target_quar_dir / "quarantine_dockets.parquet")
        _atomic_copy_file(staged_db, target_db)
        _atomic_copy_file(staged_log, target_log)

    return RebuildSummary(
        mode=mode,
        db_path=str(target_db),
        clean_parquet_path=str(target_clean_dir / "clean_dockets.parquet"),
        quarantine_parquet_path=str(target_quar_dir / "quarantine_dockets.parquet"),
        summary_log_path=str(target_log),
        as_of_cutoff_ts=wh_result.as_of_cutoff_ts,
        source_files_checked=len(source_csvs),
        fct_dockets_rows=upstream_count,
        quarantine_rows=quar_count,
        enriched_rows=wh_result.dockets_enriched_built,
        feeder_events_rows=wh_result.feeder_events_built,
        daily_position_rows=wh_result.daily_positions_built,
        evaluated_closed_count=int(kpis["evaluated_closed_count"]),
        within_std_count=int(kpis["within_std_count"]),
        privacy_status="PASS",
        timestamps_verified=effective_ts_verified,
        classification_scenario=normalized_scenario,
    )


def build_parser() -> argparse.ArgumentParser:
    """Create CLI parser for AC-05 single-command pipeline rebuild."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.rebuild",
        description=(
            "Single-command CivicPulse Phase 1 rebuild: validates source inputs, runs ingestion "
            "& DQ checks, reconciles DuckDB/Parquet, builds the warehouse, checks centralized "
            "measures, runs acceptance audit, and enforces AC-04 privacy verification."
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("synthetic", "client"),
        required=True,
        help="Explicit execution mode ('synthetic' uses non-real test inputs; 'client' requires explicit paths).",
    )
    parser.add_argument("--project-root", type=Path, default=None, help="Repository root override.")
    parser.add_argument("--raw-dir", type=Path, default=None, help="Read-only raw CSV directory.")
    parser.add_argument("--targets", type=Path, default=None, help="SLA targets CSV path.")
    parser.add_argument("--db", type=Path, default=None, help="Output DuckDB database path.")
    parser.add_argument("--clean-dir", type=Path, default=None, help="Output clean Parquet directory.")
    parser.add_argument(
        "--quarantine-dir",
        type=Path,
        default=None,
        help="Output quarantine Parquet directory.",
    )
    parser.add_argument("--summary-log", type=Path, default=None, help="Non-PII JSON rebuild log output path.")
    parser.add_argument("--cutoff", type=str, default=None, help="Reporting cutoff (YYYY-MM-DD HH:MM:SS).")
    parser.add_argument(
        "--timestamps-verified",
        action="store_true",
        default=None,
        help="Explicitly confirm upstream timestamp normalization (shift-change evaluation).",
    )
    parser.add_argument(
        "--classification-scenario",
        choices=ALLOWED_CLASSIFICATION_SCENARIOS,
        default="confirmed_only",
        help=(
            "R19 subdivision classification mode (default: 'confirmed_only' strict baseline; "
            "'three_rural_assumed_only' 3 rural assumed / 11 OPEN; "
            "'scenario_a_six_rural' primary assumption; 'scenario_b_three_rural' sensitivity)."
        ),
    )
    parser.add_argument(
        "--subdivision-overrides-json",
        type=Path,
        default=None,
        help="Optional JSON mapping subdivision area-class overrides.",
    )
    parser.add_argument(
        "--planned-shutdown-csv",
        type=Path,
        default=None,
        help="Optional planned feeder shutdown CSV.",
    )
    parser.add_argument(
        "--baseline-db",
        type=Path,
        default=None,
        help="Optional baseline DuckDB for month-end freeze audit.",
    )
    parser.add_argument("--freeze-month", type=str, default="2026-04", help="Freeze YYYY-MM (default: 2026-04).")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        default=False,
        help="Allow staged atomic replacement of existing output DB/Parquet files.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute single-command rebuild CLI and return clear exit codes."""
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        overrides = _load_json_overrides(args.subdivision_overrides_json)
        shutdown_df = _load_planned_shutdown_csv(args.planned_shutdown_csv)
        summary = run_rebuild(
            mode=args.mode,
            project_root=args.project_root,
            raw_dir=args.raw_dir,
            targets_path=args.targets,
            output_db_path=args.db,
            clean_dir=args.clean_dir,
            quarantine_dir=args.quarantine_dir,
            summary_log_path=args.summary_log,
            as_of_cutoff=args.cutoff,
            timestamps_verified=args.timestamps_verified,
            classification_scenario=args.classification_scenario,
            subdivision_overrides=overrides,
            planned_shutdown_df=shutdown_df,
            baseline_db_path=args.baseline_db,
            freeze_month=args.freeze_month,
            overwrite=args.overwrite,
        )
    except Exception as exc:
        print(f"[REBUILD][FAIL] {exc}", file=sys.stderr)
        return 1

    print(
        f"[REBUILD][PASS] mode={summary.mode} | scenario={summary.classification_scenario} | "
        f"db={summary.db_path}"
    )
    print(
        f"cutoff={summary.as_of_cutoff_ts} | sources={summary.source_files_checked} | "
        f"fct_dockets={summary.fct_dockets_rows} | quarantine={summary.quarantine_rows} | "
        f"enriched={summary.enriched_rows} | events={summary.feeder_events_rows} | "
        f"daily_rows={summary.daily_position_rows} | closed_eval={summary.evaluated_closed_count} | "
        f"within_std={summary.within_std_count} | privacy={summary.privacy_status}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
