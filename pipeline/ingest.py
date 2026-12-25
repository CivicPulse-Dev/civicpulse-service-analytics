"""Idempotent, order-independent monthly docket ingestion into Parquet and DuckDB."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from pipeline.config import WorkspacePaths
from pipeline.validate import CLEAN_COLUMNS, QUARANTINE_COLUMNS, validate_dataframe

MODE_PRIORITY: dict[str, int] = {
    "APP": 1,
    "CALL CENTRE": 2,
    "MISSED CALL": 3,
    "SUBDIVISION": 4,
}


@dataclass(frozen=True)
class IngestRunResult:
    """Summary of a single-file ingestion run."""

    run_id: str
    source_file: str
    file_sha256: str
    rows_read: int
    rows_loaded: int
    rows_set_aside: int
    status: str
    notes: str


def get_ingestion_contract() -> dict[str, str]:
    """Return metadata describing the Week 2 ingestion interface."""
    return {
        "stage": "ingest",
        "status": "implemented",
        "target_milestone": "Week 2",
        "requirements": "R1, R2, R3 (idempotent monthly load and run logging)",
    }


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a raw source file without altering it."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _init_warehouse(conn: duckdb.DuckDBPyConnection) -> None:
    """Create warehouse operational, clean fact, and PII-free quarantine tables if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ops_pipeline_runs (
            run_id VARCHAR PRIMARY KEY,
            started_at_ts TIMESTAMP,
            finished_at_ts TIMESTAMP,
            duration_seconds DOUBLE,
            source_file VARCHAR,
            file_sha256 VARCHAR,
            target_month VARCHAR,
            rows_read BIGINT,
            rows_loaded BIGINT,
            rows_set_aside BIGINT,
            status VARCHAR,
            notes VARCHAR
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS fct_dockets (
            docket_no VARCHAR PRIMARY KEY,
            logged_at_ts TIMESTAMP NOT NULL,
            closed_at_ts TIMESTAMP,
            logged_year_month VARCHAR NOT NULL,
            nature_canonical VARCHAR NOT NULL,
            subdivision_key VARCHAR NOT NULL,
            status_normalized VARCHAR NOT NULL,
            mode_normalized VARCHAR NOT NULL,
            feeder_key VARCHAR NOT NULL,
            cons_cat VARCHAR NOT NULL,
            audit_flags VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            source_row_number BIGINT NOT NULL,
            load_batch_id VARCHAR NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quarantine_dockets (
            run_id VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            source_row_number BIGINT NOT NULL,
            docket_no VARCHAR,
            logged_at_raw VARCHAR,
            closed_at_raw VARCHAR,
            nature_raw VARCHAR,
            subdivision_raw VARCHAR,
            status_raw VARCHAR,
            mode_raw VARCHAR,
            reason_code VARCHAR NOT NULL,
            reason_detail VARCHAR NOT NULL,
            quarantined_at_ts VARCHAR NOT NULL
        );
        """
    )


def _winner_key(rec: dict[str, Any]) -> tuple[pd.Timestamp, int, str, int]:
    """Deterministic ordering tuple: earliest logged_at_ts, then MODE_PRIORITY, file, row."""
    logged_ts = pd.Timestamp(rec["logged_at_ts"])
    mode_rank = MODE_PRIORITY.get(str(rec["mode_normalized"]), 99)
    return (logged_ts, mode_rank, str(rec["source_file"]), int(rec["source_row_number"]))


def _lookup_disk_raw_row(
    raw_dir: Path | None,
    source_file: str,
    source_row_number: int,
) -> dict[str, str]:
    """Read original un-normalized CSV strings for a displaced row from disk if available."""
    if raw_dir is None:
        return {}
    candidate_path = raw_dir / source_file
    if not candidate_path.is_file():
        return {}
    df = pd.read_csv(candidate_path, dtype=str, keep_default_na=False)
    idx = source_row_number - 1
    if idx < 0 or idx >= len(df):
        return {}
    row = df.iloc[idx]
    return {
        "logged_at_raw": str(row.get("LOGGED_AT", "")).strip(),
        "closed_at_raw": str(row.get("CLOSED_AT", "")).strip(),
        "nature_raw": str(row.get("NATURE", "")).strip(),
        "subdivision_raw": str(row.get("SUBDIVISION", "")).strip(),
        "status_raw": str(row.get("STATUS", "")).strip(),
        "mode_raw": str(row.get("MODE", "")).strip(),
    }


def _make_dedup_quarantine_row(
    loser: dict[str, Any],
    winner: dict[str, Any],
    run_id: str,
    now_iso: str,
    raw_lookup: dict[tuple[str, int], dict[str, str]],
    raw_dir: Path | None = None,
) -> dict[str, Any]:
    dno = str(loser["docket_no"])
    same_mode = str(winner["mode_normalized"]) == str(loser["mode_normalized"])
    if same_mode:
        reason_code = "DQ_DEDUP_CONFLICT"
        detail = (
            f"Duplicate DOCKET_NO '{dno}' with identical MODE='{loser['mode_normalized']}' "
            f"(canonical kept from {winner['source_file']}:{winner['source_row_number']})"
        )
    else:
        reason_code = "DQ_DEDUP_MULTI_CHANNEL"
        detail = (
            f"Secondary multi-channel duplicate for DOCKET_NO '{dno}' "
            f"(MODE='{loser['mode_normalized']}', primary MODE='{winner['mode_normalized']}' per BRD 11.7)"
        )

    raw_vals = raw_lookup.get((str(loser["source_file"]), int(loser["source_row_number"])))
    if not raw_vals:
        raw_vals = _lookup_disk_raw_row(
            raw_dir=raw_dir,
            source_file=str(loser["source_file"]),
            source_row_number=int(loser["source_row_number"]),
        )

    return {
        "run_id": run_id,
        "source_file": str(loser["source_file"]),
        "source_row_number": int(loser["source_row_number"]),
        "docket_no": dno,
        "logged_at_raw": raw_vals.get("logged_at_raw", str(loser["logged_at_ts"])),
        "closed_at_raw": raw_vals.get(
            "closed_at_raw", "" if pd.isna(loser["closed_at_ts"]) else str(loser["closed_at_ts"])
        ),
        "nature_raw": raw_vals.get("nature_raw", str(loser["nature_canonical"])),
        "subdivision_raw": raw_vals.get("subdivision_raw", str(loser["subdivision_key"])),
        "status_raw": raw_vals.get("status_raw", str(loser["status_normalized"])),
        "mode_raw": raw_vals.get("mode_raw", str(loser["mode_normalized"])),
        "reason_code": reason_code,
        "reason_detail": detail,
        "quarantined_at_ts": now_iso,
    }


def _deduplicate_candidates(
    candidate_df: pd.DataFrame,
    existing_dockets_df: pd.DataFrame,
    run_id: str,
    raw_lookup: dict[tuple[str, int], dict[str, str]] | None = None,
    raw_dir: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Deduplicate intra-file and cross-file DOCKET_NO records deterministically.

    Returns (accepted_new_rows_df, dedup_quarantine_rows_df, displaced_existing_docket_nos).
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lookup = raw_lookup or {}

    if candidate_df.empty:
        empty_q = pd.DataFrame(
            {
                col: pd.Series(dtype="int64" if col == "source_row_number" else "str")
                for col in QUARANTINE_COLUMNS
            }
        )
        return candidate_df.copy(), empty_q, []

    work = candidate_df.copy()
    work["_mode_rank"] = work["mode_normalized"].map(lambda m: MODE_PRIORITY.get(m, 99))
    work = work.sort_values(
        by=["docket_no", "logged_at_ts", "_mode_rank", "source_file", "source_row_number"],
        kind="mergesort",
    ).reset_index(drop=True)

    existing_lookup: dict[str, dict[str, Any]] = {}
    existing_source_set: set[str] = set()
    if not existing_dockets_df.empty:
        for rec in existing_dockets_df.to_dict(orient="records"):
            dno = str(rec["docket_no"])
            existing_lookup[dno] = rec
            existing_source_set.add(dno)

    accepted_by_dno: dict[str, dict[str, Any]] = {}
    displaced_dnos: set[str] = set()
    dedup_quarantine: list[dict[str, Any]] = []

    for rec in work.drop(columns=["_mode_rank"]).to_dict(orient="records"):
        dno = str(rec["docket_no"])
        if dno not in existing_lookup:
            existing_lookup[dno] = rec
            accepted_by_dno[dno] = rec
            continue

        current_winner = existing_lookup[dno]
        if _winner_key(rec) < _winner_key(current_winner):
            if dno in existing_source_set and dno not in displaced_dnos:
                displaced_dnos.add(dno)
            existing_lookup[dno] = rec
            accepted_by_dno[dno] = rec
            dedup_quarantine.append(
                _make_dedup_quarantine_row(
                    loser=current_winner,
                    winner=rec,
                    run_id=run_id,
                    now_iso=now_iso,
                    raw_lookup=lookup,
                    raw_dir=raw_dir,
                )
            )
        else:
            dedup_quarantine.append(
                _make_dedup_quarantine_row(
                    loser=rec,
                    winner=current_winner,
                    run_id=run_id,
                    now_iso=now_iso,
                    raw_lookup=lookup,
                    raw_dir=raw_dir,
                )
            )

    accepted = list(accepted_by_dno.values())
    accepted_df = (
        pd.DataFrame(accepted, columns=CLEAN_COLUMNS)
        if accepted
        else candidate_df.iloc[0:0].copy()
    )
    if not accepted_df.empty:
        accepted_df["logged_at_ts"] = pd.to_datetime(accepted_df["logged_at_ts"])
        accepted_df["closed_at_ts"] = pd.to_datetime(accepted_df["closed_at_ts"])
        accepted_df["source_row_number"] = accepted_df["source_row_number"].astype("int64")

    dedup_q_df = (
        pd.DataFrame(dedup_quarantine, columns=QUARANTINE_COLUMNS)
        if dedup_quarantine
        else pd.DataFrame(
            {
                col: pd.Series(dtype="int64" if col == "source_row_number" else "str")
                for col in QUARANTINE_COLUMNS
            }
        )
    )
    return accepted_df, dedup_q_df, sorted(displaced_dnos)


def _already_ingested(
    conn: duckdb.DuckDBPyConnection,
    source_file: str,
    file_hash: str,
) -> int | None:
    """Return prior rows_read ONLY if the latest active SUCCESS run for source_file matches file_hash."""
    latest_success = conn.execute(
        """
        SELECT file_sha256, rows_read
        FROM ops_pipeline_runs
        WHERE source_file = ? AND status = 'SUCCESS'
        ORDER BY started_at_ts DESC
        LIMIT 1
        """,
        [source_file],
    ).fetchone()
    if latest_success is not None and str(latest_success[0]) == file_hash:
        return int(latest_success[1])
    return None


def ingest_month(
    source_path: Path,
    month_label: str | None = None,
    project_root: Path | None = None,
) -> IngestRunResult:
    """Ingest a single monthly CSV idempotently into Parquet and DuckDB."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Source file not found: {source_path}")

    paths = WorkspacePaths.from_root(project_root)
    for _, directory in paths.required_data_dirs():
        directory.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now(timezone.utc)
    run_id = f"run_{started_at.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"
    source_file = source_path.name
    file_hash = compute_sha256(source_path)
    target_month = month_label or source_path.stem.replace("VUVL_dockets_", "").replace("_", "-")

    db_path = paths.warehouse_dir / "civicpulse.duckdb"
    conn = duckdb.connect(str(db_path))
    try:
        _init_warehouse(conn)

        prior_rows_read = _already_ingested(conn, source_file=source_file, file_hash=file_hash)
        if prior_rows_read is not None:
            finished_at = datetime.now(timezone.utc)
            duration = (finished_at - started_at).total_seconds()
            notes = (
                f"Idempotent repeat load skipped for {source_file} (sha256={file_hash[:12]}...); "
                "table row counts unchanged."
            )
            conn.execute(
                """
                INSERT INTO ops_pipeline_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run_id,
                    started_at.replace(tzinfo=None),
                    finished_at.replace(tzinfo=None),
                    duration,
                    source_file,
                    file_hash,
                    target_month,
                    prior_rows_read,
                    0,
                    0,
                    "IDEMPOTENT_NOOP",
                    notes,
                ],
            )
            return IngestRunResult(
                run_id=run_id,
                source_file=source_file,
                file_sha256=file_hash,
                rows_read=prior_rows_read,
                rows_loaded=0,
                rows_set_aside=0,
                status="IDEMPOTENT_NOOP",
                notes=notes,
            )

        # Read raw CSV without modifying source (BRD Annexure A.2)
        raw_df = pd.read_csv(source_path, dtype=str, keep_default_na=False)
        outcome = validate_dataframe(raw_df, source_file=source_file, run_id=run_id)

        conn.execute("BEGIN TRANSACTION")
        try:
            # Replace any prior rows belonging to this source_file (handles revised file drops/updates)
            conn.execute("DELETE FROM fct_dockets WHERE source_file = ?", [source_file])
            conn.execute("DELETE FROM quarantine_dockets WHERE source_file = ?", [source_file])

            existing_dockets_df = conn.execute("SELECT * FROM fct_dockets").fetchdf()

            accepted_df, dedup_q_df, displaced_dnos = _deduplicate_candidates(
                candidate_df=outcome.clean_df,
                existing_dockets_df=existing_dockets_df,
                run_id=run_id,
                raw_lookup=outcome.raw_lookup,
                raw_dir=source_path.parent,
            )

            if displaced_dnos:
                placeholders = ", ".join(["?"] * len(displaced_dnos))
                conn.execute(
                    f"DELETE FROM fct_dockets WHERE docket_no IN ({placeholders})",
                    displaced_dnos,
                )

            all_quarantine_df = pd.concat(
                [outcome.quarantine_df, dedup_q_df], ignore_index=True
            )

            rows_read = outcome.rows_read
            rows_loaded = len(accepted_df)
            # Reconcile this file's rows (excluding cross-file rows displaced from earlier files)
            displaced_count = len(displaced_dnos)
            rows_set_aside = len(all_quarantine_df) - displaced_count
            assert rows_read == rows_loaded + rows_set_aside, (
                f"Run reconciliation mismatch: {rows_read} != {rows_loaded} + {rows_set_aside}"
            )

            if not accepted_df.empty:
                conn.register("accepted_view", accepted_df)
                conn.execute("INSERT INTO fct_dockets SELECT * FROM accepted_view")
                conn.unregister("accepted_view")

            if not all_quarantine_df.empty:
                conn.register("quarantine_view", all_quarantine_df)
                conn.execute("INSERT INTO quarantine_dockets SELECT * FROM quarantine_view")
                conn.unregister("quarantine_view")

            finished_at = datetime.now(timezone.utc)
            duration = (finished_at - started_at).total_seconds()
            notes = f"Loaded {rows_loaded} clean dockets; set aside {rows_set_aside} rows."

            conn.execute(
                """
                INSERT INTO ops_pipeline_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run_id,
                    started_at.replace(tzinfo=None),
                    finished_at.replace(tzinfo=None),
                    duration,
                    source_file,
                    file_hash,
                    target_month,
                    rows_read,
                    rows_loaded,
                    rows_set_aside,
                    "SUCCESS",
                    notes,
                ],
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

        # Sync PII-free Parquet artifacts from authoritative DuckDB tables
        full_clean = conn.execute(
            "SELECT * FROM fct_dockets ORDER BY logged_at_ts, docket_no"
        ).fetchdf()
        full_quarantine = conn.execute(
            "SELECT * FROM quarantine_dockets ORDER BY source_file, source_row_number"
        ).fetchdf()
        full_clean.to_parquet(paths.clean_dir / "clean_dockets.parquet", index=False)
        full_quarantine.to_parquet(paths.quarantine_dir / "quarantine_dockets.parquet", index=False)

        return IngestRunResult(
            run_id=run_id,
            source_file=source_file,
            file_sha256=file_hash,
            rows_read=rows_read,
            rows_loaded=rows_loaded,
            rows_set_aside=rows_set_aside,
            status="SUCCESS",
            notes=notes,
        )
    finally:
        conn.close()


def ingest_all_months(
    raw_dir: Path | None = None,
    project_root: Path | None = None,
    reverse_order: bool = False,
) -> list[IngestRunResult]:
    """Ingest all monthly docket CSVs (`VUVL_dockets_20*.csv`) in any order."""
    paths = WorkspacePaths.from_root(project_root)
    target_raw = raw_dir or paths.raw_dir
    if not target_raw.is_dir():
        raise FileNotFoundError(f"Raw directory not found: {target_raw}")
    files = sorted(target_raw.glob("VUVL_dockets_20*.csv"), reverse=reverse_order)
    return [ingest_month(f, project_root=paths.project_root) for f in files]