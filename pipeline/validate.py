"""Structured docket validation, normalization, and PII-free quarantine routing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa

EXPECTED_RAW_COLUMNS: list[str] = [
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

PII_COLUMNS: tuple[str, ...] = ("CONSUMER_NAME", "CONTACT")

QUARANTINE_COLUMNS: list[str] = [
    "run_id",
    "source_file",
    "source_row_number",
    "docket_no",
    "logged_at_raw",
    "closed_at_raw",
    "nature_raw",
    "subdivision_raw",
    "status_raw",
    "mode_raw",
    "reason_code",
    "reason_detail",
    "quarantined_at_ts",
]

CLEAN_COLUMNS: list[str] = [
    "docket_no",
    "logged_at_ts",
    "closed_at_ts",
    "logged_year_month",
    "nature_canonical",
    "subdivision_key",
    "status_normalized",
    "mode_normalized",
    "feeder_key",
    "cons_cat",
    "audit_flags",
    "source_file",
    "source_row_number",
    "load_batch_id",
]

NATURE_MAP: dict[str, str] = {
    "NO SUPPLY": "NO SUPPLY",
    "NO SUPPLY (FOC)": "NO SUPPLY",
    "NO SUPPLY - AREA": "NO SUPPLY",
    "SUPPLY FAILURE": "NO SUPPLY",
    "VOLTAGE": "VOLTAGE",
    "LOW VOLTAGE": "VOLTAGE",
    "VOLTAGE FLUCTUATION": "VOLTAGE",
    "METER": "METER",
    "METER FAULTY": "METER",
    "LINE SNAPPED": "LINE SNAPPED",
    "TRANSFORMER": "TRANSFORMER",
    "STREET LIGHT": "STREET LIGHT",
    "BILLING": "BILLING",
    "NEW CONNECTION": "NEW CONNECTION",
    "TEST": "TEST",
}

IN_SCOPE_NATURES: set[str] = {
    "NO SUPPLY",
    "VOLTAGE",
    "METER",
    "LINE SNAPPED",
    "TRANSFORMER",
    "STREET LIGHT",
}

OUT_OF_SCOPE_NATURES: set[str] = {"BILLING", "NEW CONNECTION"}

SUBDIVISION_MAP: dict[str, str] = {
    "BUTIBORI": "BUTIBORI",
    "DHARAMPETH": "DHARAMPETH",
    "DHARAMPETH S/DN": "DHARAMPETH",
    "GANDHIBAGH": "GANDHIBAGH",
    "HINGNA": "HINGNA",
    "HINGNA (R)": "HINGNA",
    "KAMPTEE": "KAMPTEE",
    "KAMPTI": "KAMPTEE",
    "KATOL": "KATOL",
    "MAHAL": "MAHAL",
    "MANEWADA": "MANEWADA",
    "NANDANVAN": "NANDANVAN",
    "SADAR": "SADAR",
    "SAONER": "SAONER",
    "SITABULDI": "SITABULDI",
    "TRIMURTI NAGAR": "TRIMURTI NAGAR",
    "UMRED": "UMRED",
}

ALLOWED_STATUSES: set[str] = {"OPEN", "IN PROGRESS", "CLOSED"}
ALLOWED_MODES: set[str] = {"APP", "CALL CENTRE", "MISSED CALL", "SUBDIVISION"}
ALLOWED_CONS_CATS: set[str] = {"RES", "COM", "IND", "AG"}

TIMESTAMP_FORMATS: tuple[str, ...] = (
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y %H:%M",
    "%d/%m/%y %I:%M %p",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
)

AUGUST_UTC_OFFSET = pd.Timedelta(hours=5, minutes=30)
SHIFT_CHANGE_HOURS: set[int] = {0, 8, 16}

CLEAN_DOCKETS_SCHEMA = pa.DataFrameSchema(
    columns={
        "docket_no": pa.Column(str, checks=pa.Check.str_length(min_value=1), nullable=False),
        "logged_at_ts": pa.Column("datetime64[ns]", nullable=False),
        "closed_at_ts": pa.Column("datetime64[ns]", nullable=True),
        "logged_year_month": pa.Column(
            str, checks=pa.Check.str_matches(r"^\d{4}-\d{2}$"), nullable=False
        ),
        "nature_canonical": pa.Column(
            str, checks=pa.Check.isin(sorted(IN_SCOPE_NATURES)), nullable=False
        ),
        "subdivision_key": pa.Column(
            str,
            checks=pa.Check.isin(sorted(set(SUBDIVISION_MAP.values()) | {"UNALLOCATED"})),
            nullable=False,
        ),
        "status_normalized": pa.Column(
            str, checks=pa.Check.isin(sorted(ALLOWED_STATUSES)), nullable=False
        ),
        "mode_normalized": pa.Column(
            str, checks=pa.Check.isin(sorted(ALLOWED_MODES)), nullable=False
        ),
        "feeder_key": pa.Column(str, checks=pa.Check.str_length(min_value=1), nullable=False),
        "cons_cat": pa.Column(
            str, checks=pa.Check.isin(sorted(ALLOWED_CONS_CATS | {"UNKNOWN"})), nullable=False
        ),
        "audit_flags": pa.Column(str, nullable=False),
        "source_file": pa.Column(str, nullable=False),
        "source_row_number": pa.Column(int, checks=pa.Check.ge(1), nullable=False),
        "load_batch_id": pa.Column(str, nullable=False),
    },
    strict=True,
)


@dataclass(frozen=True)
class ValidationOutcome:
    """Deterministic partition of raw rows into clean records and PII-free quarantine rows."""

    clean_df: pd.DataFrame
    quarantine_df: pd.DataFrame
    rows_read: int
    raw_lookup: dict[tuple[str, int], dict[str, str]]


def get_validation_contract() -> dict[str, str]:
    """Return metadata describing the Week 2 validation interface."""
    return {
        "stage": "validate",
        "status": "implemented",
        "target_milestone": "Week 2",
        "requirements": "R4, R5, R6, R7 (Pandera checks, reason codes, row reconciliation)",
    }


def parse_mixed_timestamp(raw_val: str | None) -> tuple[pd.Timestamp | None, bool]:
    """Parse timestamp across allowed VUVL export formats. Returns (Timestamp|None, is_valid)."""
    if raw_val is None:
        return None, True
    text = str(raw_val).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None, True
    for fmt in TIMESTAMP_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            return pd.Timestamp(dt), True
        except ValueError:
            continue
    return None, False


def _clean_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    text = str(val).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


def _extract_expected_month(source_file: str) -> str | None:
    stem = Path(source_file).stem
    parts = stem.split("_")
    if len(parts) >= 4 and parts[-2].isdigit() and parts[-1].isdigit():
        return f"{parts[-2]}-{parts[-1]}"
    return None


def _is_shift_change_close(ts: pd.Timestamp | None) -> bool:
    if ts is None or pd.isna(ts):
        return False
    return ts.hour in SHIFT_CHANGE_HOURS and ts.minute == 0 and ts.second == 0


def validate_dataframe(
    raw_df: pd.DataFrame,
    source_file: str,
    run_id: str,
) -> ValidationOutcome:
    """Strip PII in memory, validate every row, and partition into clean vs quarantine."""
    rows_read = len(raw_df)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Check raw headers BEFORE dropping PII columns so missing PII headers fail structurally
    actual_raw_cols = list(raw_df.columns)
    structural_mismatch = actual_raw_cols != EXPECTED_RAW_COLUMNS

    # Immediately strip PII columns in memory (BRD Annexure A.3)
    df = raw_df.drop(columns=[c for c in PII_COLUMNS if c in raw_df.columns], errors="ignore").copy()

    expected_month = _extract_expected_month(source_file)
    is_august_utc_file = expected_month == "2026-08"

    clean_records: list[dict[str, Any]] = []
    quarantine_records: list[dict[str, Any]] = []
    raw_lookup: dict[tuple[str, int], dict[str, str]] = {}

    def add_quarantine(row_num: int, row: pd.Series, code: str, detail: str) -> None:
        quarantine_records.append(
            {
                "run_id": run_id,
                "source_file": source_file,
                "source_row_number": row_num,
                "docket_no": _clean_str(row.get("DOCKET_NO")),
                "logged_at_raw": _clean_str(row.get("LOGGED_AT")),
                "closed_at_raw": _clean_str(row.get("CLOSED_AT")),
                "nature_raw": _clean_str(row.get("NATURE")),
                "subdivision_raw": _clean_str(row.get("SUBDIVISION")),
                "status_raw": _clean_str(row.get("STATUS")),
                "mode_raw": _clean_str(row.get("MODE")),
                "reason_code": code,
                "reason_detail": detail,
                "quarantined_at_ts": now_iso,
            }
        )

    for idx, row in df.iterrows():
        row_num = int(idx) + 1  # 1-based data row index
        raw_lookup[(source_file, row_num)] = {
            "logged_at_raw": _clean_str(row.get("LOGGED_AT")),
            "closed_at_raw": _clean_str(row.get("CLOSED_AT")),
            "nature_raw": _clean_str(row.get("NATURE")),
            "subdivision_raw": _clean_str(row.get("SUBDIVISION")),
            "status_raw": _clean_str(row.get("STATUS")),
            "mode_raw": _clean_str(row.get("MODE")),
        }

        if structural_mismatch:
            add_quarantine(
                row_num,
                row,
                "DQ_STRUCT_COLUMN_MISMATCH",
                f"Expected columns {EXPECTED_RAW_COLUMNS}, got {actual_raw_cols}",
            )
            continue

        docket_no = _clean_str(row.get("DOCKET_NO"))
        if not docket_no:
            add_quarantine(row_num, row, "DQ_REQ_MISSING_DOCKET_NO", "DOCKET_NO is null or blank")
            continue

        logged_raw = _clean_str(row.get("LOGGED_AT"))
        if not logged_raw:
            add_quarantine(row_num, row, "DQ_REQ_MISSING_LOGGED_AT", "LOGGED_AT is null or blank")
            continue

        logged_ts, logged_ok = parse_mixed_timestamp(logged_raw)
        closed_raw = _clean_str(row.get("CLOSED_AT"))
        closed_ts, closed_ok = parse_mixed_timestamp(closed_raw if closed_raw else None)

        if not logged_ok or logged_ts is None or not closed_ok:
            add_quarantine(
                row_num,
                row,
                "DQ_TYPE_INVALID_TIMESTAMP",
                f"Unparseable timestamp: LOGGED_AT='{logged_raw}', CLOSED_AT='{closed_raw}'",
            )
            continue

        audit_flags: list[str] = []
        if is_august_utc_file:
            logged_ts = logged_ts + AUGUST_UTC_OFFSET
            if closed_ts is not None:
                closed_ts = closed_ts + AUGUST_UTC_OFFSET
            audit_flags.append("CORR_AUG_UTC_TO_IST")

        nature_raw = _clean_str(row.get("NATURE"))
        nature_canon = NATURE_MAP.get(nature_raw.upper())
        if nature_canon is None:
            add_quarantine(
                row_num,
                row,
                "DQ_DOMAIN_UNKNOWN_NATURE",
                f"Unrecognized NATURE='{nature_raw}'",
            )
            continue

        if nature_canon == "TEST":
            add_quarantine(
                row_num,
                row,
                "DQ_EXCLUDE_TEST_ROW",
                "Excluded non-docket TEST record per BRD Sec 11.6",
            )
            continue

        if nature_canon in OUT_OF_SCOPE_NATURES:
            add_quarantine(
                row_num,
                row,
                "DQ_EXCLUDE_OUT_OF_SCOPE",
                f"Excluded out-of-scope NATURE='{nature_canon}' per BRD Sec 11.4",
            )
            continue

        subdiv_raw = _clean_str(row.get("SUBDIVISION"))
        if not subdiv_raw:
            subdiv_key = "UNALLOCATED"
            audit_flags.append("DQ_WARN_UNALLOCATED_SUBDIV")
        else:
            subdiv_key = SUBDIVISION_MAP.get(subdiv_raw.upper())
            if subdiv_key is None:
                add_quarantine(
                    row_num,
                    row,
                    "DQ_DOMAIN_UNKNOWN_SUBDIVISION",
                    f"Unrecognized SUBDIVISION='{subdiv_raw}'",
                )
                continue

        status_norm = _clean_str(row.get("STATUS")).upper()
        if status_norm not in ALLOWED_STATUSES:
            add_quarantine(
                row_num,
                row,
                "DQ_DOMAIN_UNKNOWN_STATUS",
                f"Unrecognized STATUS='{status_norm}'",
            )
            continue

        mode_norm = _clean_str(row.get("MODE")).upper()
        if mode_norm not in ALLOWED_MODES:
            add_quarantine(
                row_num,
                row,
                "DQ_DOMAIN_UNKNOWN_MODE",
                f"Unrecognized MODE='{mode_norm}'",
            )
            continue

        cons_cat_raw = _clean_str(row.get("CONS_CAT")).upper()
        if not cons_cat_raw:
            cons_cat = "UNKNOWN"
        elif cons_cat_raw in ALLOWED_CONS_CATS:
            cons_cat = cons_cat_raw
        else:
            add_quarantine(
                row_num,
                row,
                "DQ_DOMAIN_UNKNOWN_CONS_CAT",
                f"Unrecognized CONS_CAT='{cons_cat_raw}'",
            )
            continue

        if status_norm == "CLOSED" and closed_ts is None:
            add_quarantine(
                row_num,
                row,
                "DQ_LOGIC_STATUS_TS_CONFLICT",
                "STATUS is CLOSED but CLOSED_AT is blank",
            )
            continue

        if status_norm in {"OPEN", "IN PROGRESS"} and closed_ts is not None:
            add_quarantine(
                row_num,
                row,
                "DQ_LOGIC_STATUS_TS_CONFLICT",
                f"STATUS is {status_norm} but CLOSED_AT is populated ({closed_raw})",
            )
            continue

        if closed_ts is not None and closed_ts < logged_ts:
            add_quarantine(
                row_num,
                row,
                "DQ_LOGIC_CLOSED_BEFORE_LOGGED",
                f"CLOSED_AT ({closed_raw}) is earlier than LOGGED_AT ({logged_raw})",
            )
            continue

        if _is_shift_change_close(closed_ts):
            audit_flags.append("FLAG_SHIFT_CHANGE_CLOSE")

        feeder_raw = _clean_str(row.get("FEEDER")).upper()
        if not feeder_raw:
            feeder_key = "UNKNOWN"
            if nature_canon == "NO SUPPLY":
                audit_flags.append("DQ_WARN_MISSING_FEEDER")
        else:
            feeder_key = feeder_raw

        logged_ym = logged_ts.strftime("%Y-%m")
        if expected_month and logged_ym != expected_month:
            audit_flags.append("DQ_WARN_MONTH_MISMATCH")

        clean_records.append(
            {
                "docket_no": docket_no,
                "logged_at_ts": logged_ts.to_datetime64(),
                "closed_at_ts": closed_ts.to_datetime64() if closed_ts is not None else pd.NaT,
                "logged_year_month": logged_ym,
                "nature_canonical": nature_canon,
                "subdivision_key": subdiv_key,
                "status_normalized": status_norm,
                "mode_normalized": mode_norm,
                "feeder_key": feeder_key,
                "cons_cat": cons_cat,
                "audit_flags": "|".join(audit_flags),
                "source_file": source_file,
                "source_row_number": row_num,
                "load_batch_id": run_id,
            }
        )

    clean_df = pd.DataFrame(clean_records, columns=CLEAN_COLUMNS)
    if not clean_df.empty:
        clean_df["logged_at_ts"] = pd.to_datetime(clean_df["logged_at_ts"])
        clean_df["closed_at_ts"] = pd.to_datetime(clean_df["closed_at_ts"])
        clean_df["source_row_number"] = clean_df["source_row_number"].astype("int64")
        clean_df = CLEAN_DOCKETS_SCHEMA.validate(clean_df)
    else:
        clean_df = pd.DataFrame(
            {
                "docket_no": pd.Series(dtype="str"),
                "logged_at_ts": pd.Series(dtype="datetime64[ns]"),
                "closed_at_ts": pd.Series(dtype="datetime64[ns]"),
                "logged_year_month": pd.Series(dtype="str"),
                "nature_canonical": pd.Series(dtype="str"),
                "subdivision_key": pd.Series(dtype="str"),
                "status_normalized": pd.Series(dtype="str"),
                "mode_normalized": pd.Series(dtype="str"),
                "feeder_key": pd.Series(dtype="str"),
                "cons_cat": pd.Series(dtype="str"),
                "audit_flags": pd.Series(dtype="str"),
                "source_file": pd.Series(dtype="str"),
                "source_row_number": pd.Series(dtype="int64"),
                "load_batch_id": pd.Series(dtype="str"),
            }
        )

    quarantine_df = pd.DataFrame(quarantine_records, columns=QUARANTINE_COLUMNS)
    if quarantine_df.empty:
        quarantine_df = pd.DataFrame(
            {
                col: pd.Series(dtype="int64" if col == "source_row_number" else "str")
                for col in QUARANTINE_COLUMNS
            }
        )

    assert len(clean_df) + len(quarantine_df) == rows_read, (
        f"Row reconciliation failed for {source_file}: "
        f"{len(clean_df)} + {len(quarantine_df)} != {rows_read}"
    )
    return ValidationOutcome(
        clean_df=clean_df,
        quarantine_df=quarantine_df,
        rows_read=rows_read,
        raw_lookup=raw_lookup,
    )


def validate_month(staged_path: Path, quarantine_dir: Path) -> ValidationOutcome:
    """Validate a raw CSV or already-normalized Parquet file and write PII-free quarantine output."""
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"val_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

    if staged_path.suffix.lower() == ".parquet":
        parquet_df = pd.read_parquet(staged_path)
        if list(parquet_df.columns) == CLEAN_COLUMNS:
            validated_df = CLEAN_DOCKETS_SCHEMA.validate(parquet_df) if not parquet_df.empty else parquet_df
            empty_q = pd.DataFrame(
                {
                    col: pd.Series(dtype="int64" if col == "source_row_number" else "str")
                    for col in QUARANTINE_COLUMNS
                }
            )
            out_file = quarantine_dir / f"quarantine_{staged_path.stem}.parquet"
            empty_q.to_parquet(out_file, index=False)
            return ValidationOutcome(
                clean_df=validated_df,
                quarantine_df=empty_q,
                rows_read=len(validated_df),
                raw_lookup={},
            )
        raw_df = parquet_df
    else:
        raw_df = pd.read_csv(staged_path, dtype=str, keep_default_na=False)

    outcome = validate_dataframe(raw_df, source_file=staged_path.name, run_id=run_id)
    out_file = quarantine_dir / f"quarantine_{staged_path.stem}.parquet"
    outcome.quarantine_df.to_parquet(out_file, index=False)
    return outcome