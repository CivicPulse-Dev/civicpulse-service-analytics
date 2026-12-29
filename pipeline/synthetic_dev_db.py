"""Reproducible synthetic DuckDB development database generator for dashboard prep.

Builds an isolated, wholly synthetic DuckDB database conforming to the
verified upstream `fct_dockets` schema and running the Stage A warehouse DDL,
transformations, and centralized views. Intended strictly for local dashboard
development while real client integration (Stage B) remains gated.

Usage:
    python -m pipeline.synthetic_dev_db
    python -m pipeline.synthetic_dev_db --output data/warehouse/civicpulse_synthetic_dev.duckdb
"""

from __future__ import annotations

import argparse
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import duckdb
import pandas as pd

from pipeline.config import WorkspacePaths
from pipeline.warehouse import (
    WarehouseBuildConfig,
    WarehouseBuildResult,
    build_warehouse_on_connection,
)

DEFAULT_DEV_DB_RELATIVE = Path("data") / "warehouse" / "civicpulse_synthetic_dev.duckdb"
DEFAULT_SYNTHETIC_CUTOFF = "2026-07-31 23:59:59"
DEFAULT_TARGETS_RELATIVE = Path("tests") / "fixtures" / "sample_targets_synthetic.csv"
SYNTHETIC_LOAD_BATCH_ID = "run_synthetic_dev_v1"
SYNTHETIC_MARKER_KEY = "civicpulse_synthetic_dev_db"
RESERVED_PRODUCTION_DB_NAMES: frozenset[str] = frozenset(
    {
        "civicpulse.duckdb",
        "civicpulse_prod.duckdb",
        "civicpulse_warehouse.duckdb",
    }
)


class SyntheticDatabaseError(RuntimeError):
    """Raised when synthetic database generation violates target safety or overwrite guards."""

# Explicit provisional subdivision assumptions used strictly in the synthetic dev DB
# so URBAN vs RURAL vs OPEN dashboard filters and benchmark KPIs (28 / 7 / 52.0%)
# can be exercised without relying on production defaults.
SYNTHETIC_DEV_SUBDIVISION_OVERRIDES: dict[str, str] = {
    "BUTIBORI": "RURAL",
    "HINGNA": "RURAL",
    "KAMPTEE": "RURAL",
    "DHARAMPETH": "URBAN",
    "SADAR": "URBAN",
}


def build_synthetic_upstream_dockets() -> pd.DataFrame:
    """Create a diverse, wholly synthetic dataset conforming to `fct_dockets`."""
    specs: list[tuple[str, str, str | None, str, str, str, str, str, str, str]] = [
        # --- March 2026 (prior month closed + 1 open carried across weeks) ---
        ("SYN-DEV-0001", "2026-03-05 09:00:00", "2026-03-05 11:30:00", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "F-SYN-HIN-01", "RES", ""),
        ("SYN-DEV-0002", "2026-03-10 10:00:00", "2026-03-10 13:30:00", "LINE SNAPPED", "DHARAMPETH", "CLOSED", "CALL CENTRE", "F-SYN-DHA-01", "COM", ""),
        ("SYN-DEV-0003", "2026-03-20 14:00:00", "2026-04-02 10:00:00", "TRANSFORMER", "BUTIBORI", "CLOSED", "SUBDIVISION", "F-SYN-BUT-01", "IND", ""),
        ("SYN-DEV-0004", "2026-03-28 08:00:00", "2026-03-28 16:00:00", "VOLTAGE", "KATOL", "CLOSED", "MISSED CALL", "UNKNOWN", "AG", ""),  # AG override on OPEN subdiv; 16:00 shift change
        # --- April 2026 (month-end freeze test: 0007 closes in May!) ---
        ("SYN-DEV-0005", "2026-04-02 10:00:00", "2026-04-02 14:00:00", "NO SUPPLY", "DHARAMPETH", "CLOSED", "APP", "F-SYN-DHA-01", "RES", ""),  # Exact 4.000h Urban SLA boundary
        ("SYN-DEV-0006", "2026-04-06 09:00:00", "2026-04-06 16:00:00", "NO SUPPLY", "SADAR", "CLOSED", "CALL CENTRE", "F-SYN-SAD-01", "RES", ""),  # 7h > 4h Urban breach + 16:00 shift change
        ("SYN-DEV-0007", "2026-04-29 18:00:00", "2026-05-03 10:00:00", "METER", "HINGNA", "CLOSED", "APP", "F-SYN-HIN-02", "RES", ""),  # Pending at Apr month-end, closed in May
        ("SYN-DEV-0008", "2026-04-15 11:00:00", "2026-04-16 00:00:00", "STREET LIGHT", "KAMPTEE", "CLOSED", "SUBDIVISION", "UNKNOWN", "RES", ""),  # 00:00 shift change
        # --- May 2026 (Feeder fault cluster #1 on F-SYN-BUT-02: 5 dockets, 4 closed -> RESTORED at 4th close; + AG on Urban) ---
        ("SYN-DEV-0009", "2026-05-12 10:00:00", "2026-05-12 12:00:00", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-SYN-BUT-02", "RES", ""),
        ("SYN-DEV-0010", "2026-05-12 10:15:00", "2026-05-12 13:00:00", "NO SUPPLY", "BUTIBORI", "CLOSED", "CALL CENTRE", "F-SYN-BUT-02", "RES", ""),
        ("SYN-DEV-0011", "2026-05-12 10:35:00", "2026-05-12 15:00:00", "NO SUPPLY", "BUTIBORI", "CLOSED", "APP", "F-SYN-BUT-02", "COM", ""),
        ("SYN-DEV-0012", "2026-05-12 10:50:00", "2026-05-12 18:00:00", "NO SUPPLY", "BUTIBORI", "CLOSED", "MISSED CALL", "F-SYN-BUT-02", "RES", ""),  # 4th closed = 18:00 (8.0h event duration)
        ("SYN-DEV-0013", "2026-05-12 11:05:00", None, "NO SUPPLY", "BUTIBORI", "OPEN", "APP", "F-SYN-BUT-02", "RES", ""),
        ("SYN-DEV-0014", "2026-05-18 07:00:00", "2026-05-18 19:00:00", "NO SUPPLY", "DHARAMPETH", "CLOSED", "APP", "F-SYN-DHA-02", "AG", ""),  # AG override on Urban -> 12h <= 24h RURAL SLA!
        ("SYN-DEV-0015", "2026-05-22 10:00:00", "2026-05-22 15:00:00", "LINE SNAPPED", "SAONER", "CLOSED", "CALL CENTRE", "F-SYN-SAO-01", "RES", ""),  # OPEN subdivision -> UNKNOWN_AREA_CLASS
        ("SYN-DEV-0016", "2026-05-25 14:00:00", "2026-05-25 16:00:00", "NO SUPPLY", "UNALLOCATED", "CLOSED", "MISSED CALL", "UNKNOWN", "COM", "DQ_WARN_UNALLOCATED_SUBDIV|DQ_WARN_MISSING_FEEDER"),
        # --- June 2026 (Feeder cluster #2 + monsoon spike + missed SLA + shift changes at 08:00) ---
        ("SYN-DEV-0017", "2026-06-14 05:00:00", "2026-06-14 08:00:00", "NO SUPPLY", "HINGNA", "CLOSED", "APP", "F-SYN-HIN-03", "RES", ""),  # 08:00 shift change
        ("SYN-DEV-0018", "2026-06-14 05:20:00", "2026-06-15 09:00:00", "NO SUPPLY", "HINGNA", "CLOSED", "CALL CENTRE", "F-SYN-HIN-03", "RES", ""),  # 28h > 24h Rural late
        ("SYN-DEV-0019", "2026-06-14 06:10:00", None, "NO SUPPLY", "HINGNA", "IN PROGRESS", "APP", "F-SYN-HIN-03", "RES", ""),  # >30m gap -> splits into OPEN_PARTIAL event
        ("SYN-DEV-0020", "2026-06-18 10:00:00", "2026-06-21 15:00:00", "TRANSFORMER", "KAMPTEE", "CLOSED", "SUBDIVISION", "F-SYN-KAM-01", "COM", ""),  # 77h > 48h Rural late
        ("SYN-DEV-0021", "2026-06-22 12:00:00", "2026-06-24 12:00:00", "STREET LIGHT", "SADAR", "CLOSED", "APP", "UNKNOWN", "RES", ""),  # 48h <= 72h Urban SLA
        ("SYN-DEV-0022", "2026-06-25 16:00:00", "2026-07-07 16:00:00", "VOLTAGE", "BUTIBORI", "CLOSED", "CALL CENTRE", "UNKNOWN", "IND", ""),  # 12d (288h) > 240h Rural late + 16:00 shift change
        # --- July 2026 (Backlog aging buckets at 2026-07-31 23:59:59: >7d, 3-7d, 1-3d, 0-1d + late Meter) ---
        ("SYN-DEV-0023", "2026-07-02 09:00:00", "2026-07-19 09:00:00", "METER", "HINGNA", "CLOSED", "APP", "UNKNOWN", "RES", ""),  # 408h > 360h Rural late
        ("SYN-DEV-0024", "2026-07-10 10:00:00", None, "NO SUPPLY", "BUTIBORI", "OPEN", "APP", "UNKNOWN", "RES", "DQ_WARN_MISSING_FEEDER"),  # Open 21.5d (>7d band, beyond 24h std)
        ("SYN-DEV-0025", "2026-07-26 10:00:00", None, "TRANSFORMER", "HINGNA", "IN PROGRESS", "CALL CENTRE", "F-SYN-HIN-01", "COM", ""),  # Open 5.5d (3-7d band, beyond 48h std)
        ("SYN-DEV-0026", "2026-07-29 12:00:00", None, "LINE SNAPPED", "DHARAMPETH", "OPEN", "APP", "F-SYN-DHA-02", "RES", ""),  # Open 2.5d (1-3d band, beyond 6h Urban std)
        ("SYN-DEV-0027", "2026-07-31 18:00:00", None, "NO SUPPLY", "KAMPTEE", "OPEN", "MISSED CALL", "F-SYN-KAM-02", "RES", ""),  # Open 6h (0-1d band, within 24h Rural std)
        ("SYN-DEV-0028", "2026-07-31 12:00:00", None, "VOLTAGE", "UMRED", "OPEN", "SUBDIVISION", "UNKNOWN", "RES", ""),  # OPEN subdivision pending backlog
    ]

    records: list[dict[str, object]] = []
    for idx, (
        dno,
        logged_at,
        closed_at,
        nature,
        subdiv,
        status,
        mode,
        feeder,
        cons_cat,
        flags,
    ) in enumerate(specs, start=1):
        ym = logged_at[:7]
        records.append(
            {
                "docket_no": dno,
                "logged_at_ts": logged_at,
                "closed_at_ts": closed_at,
                "logged_year_month": ym,
                "nature_canonical": nature,
                "subdivision_key": subdiv,
                "status_normalized": status,
                "mode_normalized": mode,
                "feeder_key": feeder,
                "cons_cat": cons_cat,
                "audit_flags": flags,
                "source_file": f"SYNTHETIC_VUVL_{ym.replace('-', '_')}.csv",
                "source_row_number": idx,
                "load_batch_id": SYNTHETIC_LOAD_BATCH_ID,
            }
        )

    df = pd.DataFrame(records)
    df["logged_at_ts"] = pd.to_datetime(df["logged_at_ts"])
    df["closed_at_ts"] = pd.to_datetime(df["closed_at_ts"])
    df["source_row_number"] = df["source_row_number"].astype("int64")
    return df


def _validate_target_path(target_db: Path, paths: WorkspacePaths) -> None:
    """Reject reserved production/client DB paths and directory targets."""
    reserved_canonical = (paths.warehouse_dir / "civicpulse.duckdb").resolve()
    if target_db == reserved_canonical or target_db.name.lower() in RESERVED_PRODUCTION_DB_NAMES:
        raise SyntheticDatabaseError(
            f"Refusing to target reserved CivicPulse production/client database path '{target_db}'."
        )
    if target_db.exists() and target_db.is_dir():
        raise SyntheticDatabaseError(
            f"Target path '{target_db}' is a directory, not a DuckDB file."
        )


def is_verified_synthetic_dev_database(db_path: Path) -> bool:
    """Positively identify an existing DuckDB file as a synthetic development database."""
    if not db_path.is_file() or db_path.stat().st_size == 0:
        return False
    conn: duckdb.DuckDBPyConnection | None = None
    try:
        conn = duckdb.connect(str(db_path), read_only=True)
        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
            ).fetchall()
        }
        if not {"fct_dockets", "ops_rule_config"}.issubset(tables):
            return False

        if "_synthetic_dev_metadata" in tables:
            meta_cnt = conn.execute(
                """
                SELECT COUNT(*)
                FROM _synthetic_dev_metadata
                WHERE marker_key = ?
                  AND generator_module = 'pipeline.synthetic_dev_db'
                  AND batch_id = ?
                """,
                [SYNTHETIC_MARKER_KEY, SYNTHETIC_LOAD_BATCH_ID],
            ).fetchone()[0]
            if int(meta_cnt or 0) != 1:
                return False

        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total_cnt,
                SUM(
                    CASE
                        WHEN load_batch_id = ?
                         AND docket_no LIKE 'SYN-DEV-%'
                         AND source_file LIKE 'SYNTHETIC_VUVL_%'
                            THEN 1
                        ELSE 0
                    END
                ) AS synthetic_cnt
            FROM fct_dockets
            """,
            [SYNTHETIC_LOAD_BATCH_ID],
        ).fetchone()
        total_cnt = int(counts[0] or 0)
        synthetic_cnt = int(counts[1] or 0)
        return total_cnt > 0 and synthetic_cnt == total_cnt
    except Exception:
        return False
    finally:
        if conn is not None:
            conn.close()


def _cleanup_temp_artifacts(tmp_db: Path) -> None:
    """Remove only temporary build files created during a failed/aborted generation."""
    tmp_wal = tmp_db.with_name(f"{tmp_db.name}.wal")
    for candidate in (tmp_wal, tmp_db):
        if candidate.exists():
            candidate.unlink()


def generate_synthetic_dev_database(
    output_db_path: Path | None = None,
    *,
    project_root: Path | None = None,
    as_of_cutoff: str = DEFAULT_SYNTHETIC_CUTOFF,
    overwrite: bool = False,
) -> tuple[Path, WarehouseBuildResult]:
    """Safely build an isolated synthetic DuckDB development warehouse via temp-file swap."""
    paths = WorkspacePaths.from_root(project_root)
    target_db = (output_db_path or (paths.project_root / DEFAULT_DEV_DB_RELATIVE)).resolve()
    _validate_target_path(target_db, paths)

    target_wal = target_db.with_name(f"{target_db.name}.wal")
    replacing_existing = target_db.exists()
    if replacing_existing:
        if not is_verified_synthetic_dev_database(target_db):
            raise SyntheticDatabaseError(
                f"Refusing to overwrite '{target_db}': file is not positively identified as a "
                "CivicPulse synthetic development database."
            )
        if not overwrite:
            raise SyntheticDatabaseError(
                f"Synthetic development database already exists at '{target_db}'. "
                "Pass overwrite=True (or --overwrite) to replace it."
            )
    elif target_wal.exists():
        raise SyntheticDatabaseError(
            f"Refusing to write '{target_db}': orphaned WAL file exists at '{target_wal}'."
        )

    target_db.parent.mkdir(parents=True, exist_ok=True)
    targets_path = paths.project_root / DEFAULT_TARGETS_RELATIVE
    upstream_df = build_synthetic_upstream_dockets()

    tmp_db = target_db.with_name(f".{target_db.stem}.{uuid.uuid4().hex}.tmp.duckdb")
    conn: duckdb.DuckDBPyConnection | None = None
    try:
        conn = duckdb.connect(str(tmp_db))
        conn.execute(
            """
            CREATE TABLE fct_dockets (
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
        conn.register("_tmp_syn_fct", upstream_df)
        conn.execute("INSERT INTO fct_dockets SELECT * FROM _tmp_syn_fct")
        conn.unregister("_tmp_syn_fct")

        result = build_warehouse_on_connection(
            conn,
            config=WarehouseBuildConfig(
                as_of_cutoff=as_of_cutoff,
                targets_path=targets_path,
                classification_scenario="three_rural_assumed_only",
                subdivision_overrides=SYNTHETIC_DEV_SUBDIVISION_OVERRIDES,
                planned_shutdown_df=None,
                timestamps_normalized_verified=True,
            ),
            project_root=paths.project_root,
        )

        conn.execute(
            """
            CREATE TABLE _synthetic_dev_metadata (
                marker_key VARCHAR PRIMARY KEY,
                generator_module VARCHAR NOT NULL,
                batch_id VARCHAR NOT NULL,
                created_utc TIMESTAMP NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO _synthetic_dev_metadata VALUES (?, ?, ?, ?)",
            [
                SYNTHETIC_MARKER_KEY,
                "pipeline.synthetic_dev_db",
                SYNTHETIC_LOAD_BATCH_ID,
                datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0),
            ],
        )
        conn.close()
        conn = None

        if not is_verified_synthetic_dev_database(tmp_db):
            raise SyntheticDatabaseError(
                f"Generated temporary database '{tmp_db}' failed synthetic verification."
            )
        tmp_wal = tmp_db.with_name(f"{tmp_db.name}.wal")
        if tmp_wal.exists():
            tmp_wal.unlink()

        if replacing_existing and target_wal.exists():
            target_wal.unlink()
        os.replace(tmp_db, target_db)
    except Exception:
        if conn is not None:
            conn.close()
            conn = None
        _cleanup_temp_artifacts(tmp_db)
        raise

    return (
        target_db,
        WarehouseBuildResult(
            db_path=str(target_db),
            as_of_cutoff_ts=result.as_of_cutoff_ts,
            upstream_dockets_read=result.upstream_dockets_read,
            dockets_enriched_built=result.dockets_enriched_built,
            feeder_events_built=result.feeder_events_built,
            daily_positions_built=result.daily_positions_built,
            evaluated_dockets=result.evaluated_dockets,
            unknown_eligibility_dockets=result.unknown_eligibility_dockets,
            excluded_shutdown_dockets=result.excluded_shutdown_dockets,
            open_pending_dockets=result.open_pending_dockets,
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    """Create CLI parser for generating the synthetic DuckDB dev database."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.synthetic_dev_db",
        description="Generate an isolated synthetic DuckDB warehouse for dashboard development.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Target DuckDB path (default: data/warehouse/civicpulse_synthetic_dev.duckdb).",
    )
    parser.add_argument(
        "--cutoff",
        type=str,
        default=DEFAULT_SYNTHETIC_CUTOFF,
        help="Explicit as-of reporting cutoff timestamp (YYYY-MM-DD HH:MM:SS).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        default=False,
        help="Explicitly authorize replacing an existing verified synthetic dev database.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run synthetic development database generation CLI."""
    import sys

    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        db_path, result = generate_synthetic_dev_database(
            output_db_path=args.output,
            as_of_cutoff=args.cutoff,
            overwrite=args.overwrite,
        )
    except SyntheticDatabaseError as exc:
        print(f"[SYNTHETIC_DEV_DB][BLOCKED] {exc}", file=sys.stderr)
        return 1

    print(f"[SYNTHETIC_DEV_DB] Created {db_path}")
    print(
        f"cutoff={result.as_of_cutoff_ts} | upstream={result.upstream_dockets_read} | "
        f"enriched={result.dockets_enriched_built} | events={result.feeder_events_built} | "
        f"daily_rows={result.daily_positions_built} | evaluated={result.evaluated_dockets} | "
        f"unknown_elig={result.unknown_eligibility_dockets} | open_pending={result.open_pending_dockets}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
