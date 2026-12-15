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


def _deduplicate_candidates(
    candidate_df: pd.DataFrame,
    existing_dockets_df: pd.DataFrame,
    run_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deduplicate intra-file and cross-file DOCKET_NO records deterministically.

    Returns (accepted_new_rows_df, dedup_quarantine_rows_df).
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if candidate_df.empty:
        empty_q = pd.DataFrame(
            {
                col: pd.Series(dtype="int64" if col == "source_row_number" else "str")
                for col in QUARANTINE_COLUMNS
            }
        )
        return candidate_df.copy(), empty_q

    # Deterministic priority order so file load order never changes canonical winner
    work = candidate_df.copy()
    work["_mode_rank"] = work["mode_normalized"].map(lambda m: MODE_PRIORITY.get(m, 99))
    work = work.sort_values(
        by=["docket_no", "logged_at_ts", "_mode_rank", "source_file", "source_row_number"],
        kind="mergesort",
    ).reset_index(drop=True)

    existing_lookup: dict[str, dict[str, Any]] = {}
    if not existing_dockets_df.empty:
        for rec in existing_dockets_df.to_dict(orient="records"):
            existing_lookup[str(rec["docket_no"])] = rec

    accepted: list[dict[str, Any]] = []
    dedup_quarantine: list[dict[str, Any]] = []

    for rec in work.drop(columns=["_mode_rank"]).to_dict(orient="records"):
        dno = str(rec["docket_no"])
        if dno not in existing_lookup:
            existing_lookup[dno] = rec
            accepted.append(rec)
            continue

        winner = existing_lookup[dno]
        same_mode = str(winner["mode_normalized"]) == str(rec["mode_normalized"])
        if same_mode:
            reason_code = "DQ_DEDUP_CONFLICT"
            detail = (
                f"Duplicate DOCKET_NO '{dno}' with identical MODE='{rec['mode_normalized']}' "
                f"(canonical kept from {winner['source_file']}:{winner['source_row_number']})"
            )
        else:
            reason_code = "DQ_DEDUP_MULTI_CHANNEL"
            detail = (
                f"Secondary multi-channel duplicate for DOCKET_NO '{dno}' "
                f"(MODE='{rec['mode_normalized']}', primary MODE='{winner['mode_normalized']}' per BRD 11.7)"
            )

        dedup_quarantine.append(
            {
                "run_id": run_id,
                "source_file": str(rec["source_file"]),
                "source_row_number": int(rec["source_row_number"]),
                "docket_no": dno,
                "logged_at_raw": str(rec["logged_at_ts"]),
                "closed_at_raw": "" if pd.isna(rec["closed_at_ts"]) else str(rec["closed_at_ts"]),
                "nature_raw": str(rec["nature_canonical"]),
                "subdivision_raw": str(rec["subdivision_key"]),
                "status_raw": str(rec["status_normalized"]),
                "mode_raw": str(rec["mode_normalized"]),
                "reason_code": reason_code,
                "reason_detail": detail,
                "quarantined_at_ts": now_iso,
            }
        )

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
    return accepted_df, dedup_q_df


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

        # Idempotency check: has this exact source_file + SHA-256 already succeeded?
        prior = conn.execute(
            """
            SELECT rows_read
            FROM ops_pipeline_runs
            WHERE source_file = ? AND file_sha256 = ? AND status IN ('SUCCESS', 'IDEMPOTENT_NOOP')
            ORDER BY started_at_ts ASC
            LIMIT 1
            """,
            [source_file, file_hash],
        ).fetchone()

        if prior is not None:
            prior_rows_read = int(prior[0])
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
                    prior_rows_read,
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
                rows_set_aside=prior_rows_read,
                status="IDEMPOTENT_NOOP",
                notes=notes,
            )

        # Read raw CSV without modifying source (BRD Annexure A.2)
        raw_df = pd.read_csv(source_path, dtype=str, keep_default_na=False)
        outcome = validate_dataframe(raw_df, source_file=source_file, run_id=run_id)

        # If a revised file with the same source_file name arrived (new SHA-256), replace its prior rows atomically
        conn.execute("DELETE FROM fct_dockets WHERE source_file = ?", [source_file])
        conn.execute("DELETE FROM quarantine_dockets WHERE source_file = ?", [source_file])

        existing_dockets_df = conn.execute(
            "SELECT * FROM fct_dockets"
        ).fetchdf()

        accepted_df, dedup_q_df = _deduplicate_candidates(
            candidate_df=outcome.clean_df,
            existing_dockets_df=existing_dockets_df,
            run_id=run_id,
        )

        all_quarantine_df = pd.concat(
            [outcome.quarantine_df, dedup_q_df], ignore_index=True
        )

        rows_read = outcome.rows_read
        rows_loaded = len(accepted_df)
        rows_set_aside = len(all_quarantine_df)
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

        # Sync PII-free Parquet artifacts from authoritative DuckDB tables
        full_clean = conn.execute("SELECT * FROM fct_dockets ORDER BY logged_at_ts, docket_no").fetchdf()
        full_quarantine = conn.execute(
            "SELECT * FROM quarantine_dockets ORDER BY source_file, source_row_number"
        ).fetchdf()
        full_clean.to_parquet(paths.clean_dir / "clean_dockets.parquet", index=False)
        full_quarantine.to_parquet(paths.quarantine_dir / "quarantine_dockets.parquet", index=False)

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
    files = sorted(target_raw.glob("VUVL_dockets_20*.csv"), reverse=reverse_order)
    return [ingest_month(f, project_root=paths.project_root) for f in files]
