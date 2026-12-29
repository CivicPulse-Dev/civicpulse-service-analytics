"""Warehouse orchestration and upstream contract validation for CivicPulse Phase 1."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, Mapping, Sequence

import duckdb
import pandas as pd

from pipeline.config import WorkspacePaths

UPSTREAM_FCT_DOCKETS_COLUMNS: dict[str, str] = {
    "docket_no": "VARCHAR",
    "logged_at_ts": "TIMESTAMP",
    "closed_at_ts": "TIMESTAMP",
    "logged_year_month": "VARCHAR",
    "nature_canonical": "VARCHAR",
    "subdivision_key": "VARCHAR",
    "status_normalized": "VARCHAR",
    "mode_normalized": "VARCHAR",
    "feeder_key": "VARCHAR",
    "cons_cat": "VARCHAR",
    "audit_flags": "VARCHAR",
    "source_file": "VARCHAR",
    "source_row_number": "BIGINT",
    "load_batch_id": "VARCHAR",
}

FORBIDDEN_PII_COLUMNS: frozenset[str] = frozenset(
    {"CONSUMER_NAME", "CONTACT", "consumer_name", "contact", "phone", "mobile"}
)

ASSUMED_RURAL_SUBDIVISIONS: tuple[str, ...] = ("BUTIBORI", "HINGNA", "KAMPTEE")
KNOWN_VUVL_SUBDIVISIONS: tuple[str, ...] = (
    "BUTIBORI",
    "DHARAMPETH",
    "GANDHIBAGH",
    "HINGNA",
    "KAMPTEE",
    "KATOL",
    "MAHAL",
    "MANEWADA",
    "NANDANVAN",
    "SADAR",
    "SAONER",
    "SITABULDI",
    "TRIMURTI NAGAR",
    "UMRED",
)

R19ClassificationScenario = Literal[
    "confirmed_only",
    "three_rural_assumed_only",
    "scenario_a_six_rural",
    "scenario_b_three_rural",
]
R19_CLASSIFICATION_SCENARIOS: tuple[str, ...] = (
    "confirmed_only",
    "three_rural_assumed_only",
    "scenario_a_six_rural",
    "scenario_b_three_rural",
)

THREE_RURAL_ASSUMED_SUBDIVISIONS: tuple[str, ...] = ASSUMED_RURAL_SUBDIVISIONS
SCENARIO_A_RURAL_SUBDIVISIONS: tuple[str, ...] = (
    "BUTIBORI",
    "HINGNA",
    "KAMPTEE",
    "KATOL",
    "SAONER",
    "UMRED",
)
SCENARIO_A_URBAN_SUBDIVISIONS: tuple[str, ...] = tuple(
    sub for sub in KNOWN_VUVL_SUBDIVISIONS if sub not in SCENARIO_A_RURAL_SUBDIVISIONS
)
SCENARIO_B_RURAL_SUBDIVISIONS: tuple[str, ...] = ASSUMED_RURAL_SUBDIVISIONS
SCENARIO_B_URBAN_SUBDIVISIONS: tuple[str, ...] = tuple(
    sub for sub in KNOWN_VUVL_SUBDIVISIONS if sub not in SCENARIO_B_RURAL_SUBDIVISIONS
)


def resolve_r19_classification_overrides(
    scenario: str | None = "confirmed_only",
) -> dict[str, str]:
    """Return canonical R19 subdivision area-class mappings for a named scenario."""
    key = (scenario or "confirmed_only").strip().lower()
    if key not in R19_CLASSIFICATION_SCENARIOS:
        raise WarehouseContractError(
            f"Unsupported R19 classification_scenario '{scenario}'. "
            f"Allowed: {R19_CLASSIFICATION_SCENARIOS}"
        )
    if key == "confirmed_only":
        return {}
    if key == "three_rural_assumed_only":
        return {sub: "RURAL" for sub in THREE_RURAL_ASSUMED_SUBDIVISIONS}
    if key == "scenario_a_six_rural":
        mapping = {sub: "RURAL" for sub in SCENARIO_A_RURAL_SUBDIVISIONS}
        mapping.update({sub: "URBAN" for sub in SCENARIO_A_URBAN_SUBDIVISIONS})
        return mapping
    mapping = {sub: "RURAL" for sub in SCENARIO_B_RURAL_SUBDIVISIONS}
    mapping.update({sub: "URBAN" for sub in SCENARIO_B_URBAN_SUBDIVISIONS})
    return mapping

CANONICAL_REPORT_LABELS: dict[str, str] = {
    "NO SUPPLY": "No supply (individual)",
    "LINE SNAPPED": "Line snapped",
    "TRANSFORMER": "Transformer failure",
    "VOLTAGE": "Voltage",
    "METER": "Meter complaint",
    "STREET LIGHT": "Street light",
}

WAREHOUSE_SCHEMA_SCRIPTS: tuple[str, ...] = (
    "schema/01_ops_rule_config.sql",
    "schema/02_dim_category.sql",
    "schema/03_dim_subdivision.sql",
    "schema/04_dim_calendar.sql",
    "schema/05_dim_feeder.sql",
    "schema/06_dim_planned_shutdown.sql",
    "schema/07_fct_feeder_events.sql",
    "schema/08_fct_dockets_enriched.sql",
    "schema/09_agg_daily_docket_position.sql",
)

WAREHOUSE_TRANSFORMATION_SCRIPTS: tuple[str, ...] = (
    "transformations/01a_populate_dim_calendar.sql",
    "transformations/01b_populate_dim_feeder.sql",
    "transformations/02_build_feeder_events.sql",
    "transformations/03_build_fct_dockets_enriched.sql",
    "transformations/04_build_agg_daily_docket_position.sql",
)

WAREHOUSE_VIEW_SCRIPTS: tuple[str, ...] = (
    "views/01_vw_docket_kpi_summary.sql",
    "views/02_vw_weekly_docket_position.sql",
    "views/03_vw_sop_monthly_statement.sql",
    "views/04_vw_feeder_event_kpis.sql",
    "views/05_vw_missed_standard_dockets.sql",
)


class WarehouseContractError(ValueError):
    """Raised when the upstream ingestion table or target inputs violate warehouse contracts."""


@dataclass(frozen=True)
class WarehouseBuildConfig:
    """Explicit configuration for deterministic, reproducible warehouse builds."""

    as_of_cutoff: datetime | str
    targets_path: Path | None = None
    targets_df: pd.DataFrame | None = None
    classification_scenario: R19ClassificationScenario = "confirmed_only"
    subdivision_overrides: Mapping[str, str] | None = None
    planned_shutdown_df: pd.DataFrame | None = None
    cluster_gap_minutes: float = 30.0
    event_restored_threshold_pct: float = 0.80
    timestamps_normalized_verified: bool = False
    blank_feeder_inference_enabled: bool = False
    client_change_request_status: str = "AWAITING_RETRIEVAL_FROM_LOGICVEDA"

    def normalized_cutoff_timestamp(self) -> datetime:
        """Parse explicit reporting cutoff without falling back to system clock."""
        if isinstance(self.as_of_cutoff, datetime):
            return self.as_of_cutoff.replace(tzinfo=None)
        text = str(self.as_of_cutoff).strip()
        if not text:
            raise WarehouseContractError("as_of_cutoff must be a non-empty timestamp string.")
        return pd.Timestamp(text).to_pydatetime().replace(tzinfo=None)

    def resolved_classification_scenario(self) -> R19ClassificationScenario:
        """Validate and normalize the configured R19 classification scenario name."""
        name = str(self.classification_scenario).strip().lower()
        if name not in R19_CLASSIFICATION_SCENARIOS:
            raise WarehouseContractError(
                f"Unsupported R19 classification_scenario '{self.classification_scenario}'. "
                f"Allowed: {R19_CLASSIFICATION_SCENARIOS}"
            )
        return name  # type: ignore[return-value]

    def effective_subdivision_overrides(self) -> dict[str, str]:
        """Combine scenario presets with any explicit custom overrides, validating entries."""
        merged = resolve_r19_classification_overrides(self.resolved_classification_scenario())
        for raw_key, raw_val in (self.subdivision_overrides or {}).items():
            key = str(raw_key).strip().upper()
            val = str(raw_val).strip().upper()
            if key == "UNALLOCATED" and val != "UNALLOCATED":
                raise WarehouseContractError("Cannot override UNALLOCATED away from UNALLOCATED.")
            merged[key] = val
        return merged


@dataclass(frozen=True)
class WarehouseBuildResult:
    """Auditable summary counts returned after a transactional warehouse build."""

    db_path: str
    as_of_cutoff_ts: str
    upstream_dockets_read: int
    dockets_enriched_built: int
    feeder_events_built: int
    daily_positions_built: int
    evaluated_dockets: int
    unknown_eligibility_dockets: int
    excluded_shutdown_dockets: int
    open_pending_dockets: int


def _normalize_category_key(canonical_nature: str) -> str:
    return "_".join(canonical_nature.strip().upper().split())


def load_category_targets(
    config: WarehouseBuildConfig,
    paths: WorkspacePaths,
) -> pd.DataFrame:
    """Load and validate urban/rural restoration standard hours without hardcoding secrets."""
    if config.targets_df is not None:
        df = config.targets_df.copy()
        source_tag = "caller_supplied_dataframe"
    else:
        target_file = config.targets_path or (paths.raw_dir / "VUVL_dockets_targets.csv")
        if not target_file.is_file():
            raise FileNotFoundError(
                f"Targets lookup CSV not found at '{target_file}'. Pass config.targets_path or config.targets_df."
            )
        df = pd.read_csv(target_file, dtype=str, keep_default_na=False)
        source_tag = target_file.name

    required_cols = {"NATURE", "URBAN_HRS", "RURAL_HRS"}
    missing = required_cols - set(df.columns)
    if missing:
        raise WarehouseContractError(
            f"Targets input ({source_tag}) missing required columns: {sorted(missing)}"
        )

    cleaned = pd.DataFrame(
        {
            "canonical_nature": df["NATURE"].astype(str).str.strip().str.upper(),
            "urban_target_hrs": pd.to_numeric(df["URBAN_HRS"], errors="coerce"),
            "rural_target_hrs": pd.to_numeric(df["RURAL_HRS"], errors="coerce"),
        }
    )
    if cleaned.empty or cleaned["canonical_nature"].eq("").any():
        raise WarehouseContractError("Targets input must contain non-empty NATURE entries.")
    if cleaned[["urban_target_hrs", "rural_target_hrs"]].isna().any().any():
        raise WarehouseContractError("Targets input contains non-numeric URBAN_HRS or RURAL_HRS.")
    if (cleaned["urban_target_hrs"] <= 0).any() or (cleaned["rural_target_hrs"] <= 0).any():
        raise WarehouseContractError("Target hours must be strictly positive.")

    cleaned["category_key"] = cleaned["canonical_nature"].map(_normalize_category_key)
    cleaned["report_label"] = cleaned["canonical_nature"].map(
        lambda name: CANONICAL_REPORT_LABELS.get(name, name.title())
    )
    cleaned["is_in_scope"] = True
    cleaned["target_source"] = source_tag
    return cleaned[
        [
            "category_key",
            "canonical_nature",
            "report_label",
            "urban_target_hrs",
            "rural_target_hrs",
            "is_in_scope",
            "target_source",
        ]
    ].drop_duplicates(subset=["canonical_nature"])


def validate_upstream_fct_dockets(conn: duckdb.DuckDBPyConnection) -> int:
    """Validate that ingestion-owned `fct_dockets` satisfies the Stage A contract."""
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
    }
    if "fct_dockets" not in tables:
        raise WarehouseContractError(
            "Upstream ingestion table 'fct_dockets' does not exist in DuckDB warehouse."
        )

    desc_rows = conn.execute("DESCRIBE fct_dockets").fetchall()
    actual_types = {str(r[0]): str(r[1]).upper() for r in desc_rows}

    pii_found = FORBIDDEN_PII_COLUMNS.intersection(actual_types.keys())
    if pii_found:
        raise WarehouseContractError(
            f"Upstream 'fct_dockets' contains forbidden PII column(s): {sorted(pii_found)}"
        )

    missing_cols = [col for col in UPSTREAM_FCT_DOCKETS_COLUMNS if col not in actual_types]
    if missing_cols:
        raise WarehouseContractError(
            f"Upstream 'fct_dockets' missing required contract column(s): {missing_cols}"
        )

    for col in ("logged_at_ts", "closed_at_ts"):
        if "TIMESTAMP" not in actual_types[col]:
            raise WarehouseContractError(
                f"Upstream column 'fct_dockets.{col}' must be TIMESTAMP, got '{actual_types[col]}'."
            )

    total_rows, distinct_keys, null_keys = conn.execute(
        """
        SELECT
            COUNT(*),
            COUNT(DISTINCT docket_no),
            SUM(CASE WHEN docket_no IS NULL OR TRIM(docket_no) = '' THEN 1 ELSE 0 END)
        FROM fct_dockets
        """
    ).fetchone()

    if int(null_keys or 0) > 0:
        raise WarehouseContractError(
            f"Upstream 'fct_dockets' contains {null_keys} row(s) with NULL or blank docket_no."
        )
    if int(total_rows) != int(distinct_keys):
        raise WarehouseContractError(
            f"Upstream 'fct_dockets' violates unique primary key: {total_rows} rows vs {distinct_keys} distinct docket_no."
        )

    required_non_null = (
        "logged_at_ts",
        "logged_year_month",
        "nature_canonical",
        "subdivision_key",
        "status_normalized",
        "feeder_key",
        "cons_cat",
    )
    for col in required_non_null:
        null_cnt = conn.execute(f"SELECT COUNT(*) FROM fct_dockets WHERE {col} IS NULL").fetchone()[0]
        if int(null_cnt) > 0:
            raise WarehouseContractError(
                f"Upstream 'fct_dockets.{col}' has {null_cnt} unexpected NULL value(s)."
            )

    return int(total_rows)


def _build_subdivision_df(
    conn: duckdb.DuckDBPyConnection,
    overrides: Mapping[str, str] | None,
    *,
    scenario: R19ClassificationScenario = "confirmed_only",
) -> pd.DataFrame:
    observed = {
        str(r[0]).strip().upper()
        for r in conn.execute("SELECT DISTINCT subdivision_key FROM fct_dockets").fetchall()
        if r[0] is not None and str(r[0]).strip() != ""
    }
    override_norm = {k.strip().upper(): v.strip().upper() for k, v in (overrides or {}).items()}
    allowed_classes = {"URBAN", "RURAL", "OPEN", "UNALLOCATED"}
    for key, val in override_norm.items():
        if val not in allowed_classes:
            raise WarehouseContractError(
                f"Invalid area_class '{val}' for subdivision '{key}'. Allowed: {sorted(allowed_classes)}"
            )
        if key == "UNALLOCATED" and val != "UNALLOCATED":
            raise WarehouseContractError("Cannot override UNALLOCATED away from UNALLOCATED.")

    preset_map = resolve_r19_classification_overrides(scenario)
    all_keys = sorted(set(KNOWN_VUVL_SUBDIVISIONS) | {"UNALLOCATED"} | observed | set(override_norm))
    rows: list[dict[str, str]] = []
    for key in all_keys:
        if key == "UNALLOCATED":
            area_class = "UNALLOCATED"
            status = "UNALLOCATED"
            ref = "BRD Section 11.5 (Blank subdivision mapped to Unallocated)"
        elif key in override_norm:
            area_class = override_norm[key]
            if area_class in {"URBAN", "RURAL"}:
                status = "ASSUMED"
                if scenario == "three_rural_assumed_only" and preset_map.get(key) == area_class:
                    ref = (
                        "Assumed (3 rural subdivisions: BUTIBORI, HINGNA, KAMPTEE — "
                        "team assumption pending written client classification; BRD Open Point 4)"
                    )
                elif scenario in {"scenario_a_six_rural", "scenario_b_three_rural"} and preset_map.get(key) == area_class:
                    desc = (
                        "Scenario A primary assumption (6 rural / 8 urban)"
                        if scenario == "scenario_a_six_rural"
                        else "Scenario B sensitivity assumption (3 rural / 11 urban)"
                    )
                    ref = f"Assumed (R19 {desc} — mentor-advised pending client confirmation)"
                else:
                    ref = "Assumed (Configured subdivision override — unconfirmed by client)"
            elif area_class == "UNALLOCATED":
                status = "UNALLOCATED"
                ref = "Configured UNALLOCATED mapping"
            else:
                status = "OPEN"
                ref = "Awaiting written client classification (BRD Open Point 4)"
        else:
            area_class = "OPEN"
            status = "OPEN"
            ref = "Awaiting written client classification (BRD Open Point 4)"

        rows.append(
            {
                "subdivision_key": key,
                "subdivision_name": key.title() if key != "UNALLOCATED" else "Unallocated",
                "area_class": area_class,
                "class_status": status,
                "source_reference": ref,
            }
        )
    return pd.DataFrame(rows)


def _execute_sql_file(conn: duckdb.DuckDBPyConnection, sql_path: Path) -> None:
    if not sql_path.is_file():
        raise FileNotFoundError(f"Expected warehouse SQL script not found: {sql_path}")
    sql_text = sql_path.read_text(encoding="utf-8")
    conn.execute(sql_text)


def build_warehouse_on_connection(
    conn: duckdb.DuckDBPyConnection,
    config: WarehouseBuildConfig,
    project_root: Path | None = None,
) -> WarehouseBuildResult:
    """Validate upstream `fct_dockets` and build warehouse schema, facts, daily tables, and views."""
    if config.blank_feeder_inference_enabled:
        raise NotImplementedError(
            "Blank-feeder inferred event attachment (>= 20 dockets) is unconfirmed (Open Point 2) "
            "and must remain disabled until written client confirmation is received."
        )
    if config.cluster_gap_minutes <= 0:
        raise WarehouseContractError("cluster_gap_minutes must be strictly positive.")
    if not (0.0 < config.event_restored_threshold_pct <= 1.0):
        raise WarehouseContractError("event_restored_threshold_pct must be in (0, 1].")

    paths = WorkspacePaths.from_root(project_root)
    cutoff_dt = config.normalized_cutoff_timestamp()
    scenario_name = config.resolved_classification_scenario()
    effective_overrides = config.effective_subdivision_overrides()
    has_custom_overrides = bool(config.subdivision_overrides)
    upstream_rows = validate_upstream_fct_dockets(conn)
    targets_df = load_category_targets(config, paths)
    subdiv_df = _build_subdivision_df(conn, effective_overrides, scenario=scenario_name)

    # Verify all upstream canonical natures exist in targets lookup
    upstream_natures = {
        str(r[0])
        for r in conn.execute("SELECT DISTINCT nature_canonical FROM fct_dockets").fetchall()
    }
    missing_targets = upstream_natures - set(targets_df["canonical_nature"])
    if missing_targets:
        raise WarehouseContractError(
            f"Upstream fct_dockets references nature(s) missing from targets lookup: {sorted(missing_targets)}"
        )

    planned_shutdown_loaded = config.planned_shutdown_df is not None
    shutdown_df: pd.DataFrame | None = None
    if planned_shutdown_loaded:
        shutdown_df = config.planned_shutdown_df.copy()
        expected_ps = {
            "shutdown_id",
            "feeder_key",
            "subdivision_key",
            "shutdown_start_ts",
            "shutdown_end_ts",
            "source_reference",
        }
        missing_ps = expected_ps - set(shutdown_df.columns)
        if missing_ps:
            raise WarehouseContractError(
                f"planned_shutdown_df missing required column(s): {sorted(missing_ps)}"
            )
        shutdown_df["shutdown_start_ts"] = pd.to_datetime(shutdown_df["shutdown_start_ts"])
        shutdown_df["shutdown_end_ts"] = pd.to_datetime(shutdown_df["shutdown_end_ts"])

    config_rows = pd.DataFrame(
        [
            {
                "config_key": "as_of_cutoff_ts",
                "config_value": cutoff_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "value_type": "TIMESTAMP",
                "rule_status": "CONFIRMED",
                "source_reference": "Explicit warehouse build cutoff parameter",
                "notes": "No implicit CURRENT_TIMESTAMP/system-clock cutoffs used.",
            },
            {
                "config_key": "feeder_cluster_gap_minutes",
                "config_value": str(config.cluster_gap_minutes),
                "value_type": "DOUBLE",
                "rule_status": "CONFIRMED",
                "source_reference": "BRD R15 (30-minute window)",
                "notes": "Max gap between consecutive NO SUPPLY dockets on same known feeder.",
            },
            {
                "config_key": "event_restored_threshold_pct",
                "config_value": str(config.event_restored_threshold_pct),
                "value_type": "DOUBLE",
                "rule_status": "PROVISIONAL",
                "source_reference": "Client reply in PR #5 Section 2.3 (80%)",
                "notes": "Fraction of closed dockets determining event restoration timestamp.",
            },
            {
                "config_key": "blank_feeder_inference_enabled",
                "config_value": "false",
                "value_type": "BOOLEAN",
                "rule_status": "BLOCKED",
                "source_reference": "BRD Open Point 2 / PR #5 Section 2",
                "notes": "Disabled pending written confirmation of >=20 known-feeder window rule.",
            },
            {
                "config_key": "timestamps_normalized_verified",
                "config_value": str(config.timestamps_normalized_verified).lower(),
                "value_type": "BOOLEAN",
                "rule_status": "CONFIRMED" if config.timestamps_normalized_verified else "BLOCKED",
                "source_reference": "PR #5 Section 2.6 / PR #6 review",
                "notes": "Gates shift-change batch closure evaluation (00:00, 08:00, 16:00).",
            },
            {
                "config_key": "planned_shutdown_loaded",
                "config_value": str(planned_shutdown_loaded).lower(),
                "value_type": "BOOLEAN",
                "rule_status": "CONFIRMED" if planned_shutdown_loaded else "BLOCKED",
                "source_reference": "BRD R20 / Section 14",
                "notes": "Missing shutdown data keeps is_planned_shutdown NULL (never auto-FALSE).",
            },
            {
                "config_key": "r19_classification_scenario",
                "config_value": scenario_name if (scenario_name != "confirmed_only" or not has_custom_overrides) else "custom_overrides",
                "value_type": "VARCHAR",
                "rule_status": "CONFIRMED" if (scenario_name == "confirmed_only" and not has_custom_overrides) else "PROVISIONAL",
                "source_reference": "BRD Open Point 4 / Mentor-advised R19 scenarios (unconfirmed pending written client list)",
                "notes": (
                    "Strict confirmed_only keeps all 14 unconfirmed subdivisions OPEN; "
                    "three_rural_assumed_only, scenario_a_six_rural, and scenario_b_three_rural "
                    "apply ASSUMED/PROVISIONAL classifications pending written client confirmation."
                ),
            },
            {
                "config_key": "client_change_request_status",
                "config_value": config.client_change_request_status,
                "value_type": "VARCHAR",
                "rule_status": "BLOCKED",
                "source_reference": "BRD Section 13 (Week 3 expected CR)",
                "notes": "Change request unavailable locally; awaiting retrieval from LogicVeda.",
            },
        ]
    )

    params_df = pd.DataFrame(
        [
            {
                "as_of_cutoff_ts": cutoff_dt,
                "cluster_gap_minutes": float(config.cluster_gap_minutes),
                "restored_threshold_pct": float(config.event_restored_threshold_pct),
                "timestamps_normalized_verified": bool(config.timestamps_normalized_verified),
                "planned_shutdown_loaded": bool(planned_shutdown_loaded),
            }
        ]
    )

    conn.execute("BEGIN TRANSACTION")
    try:
        # Drop views and downstream tables in dependency order so DuckDB FK indexes reset cleanly on rebuild
        for view_name in (
            "vw_missed_standard_dockets",
            "vw_feeder_event_kpis",
            "vw_sop_monthly_by_subdivision",
            "vw_sop_monthly_statement",
            "vw_weekly_docket_position",
            "vw_subdivision_performance",
            "vw_docket_kpi_summary",
        ):
            conn.execute(f"DROP VIEW IF EXISTS {view_name}")

        for tbl in (
            "agg_daily_docket_position",
            "fct_dockets_enriched",
            "fct_feeder_events",
            "dim_planned_shutdown",
            "dim_feeder",
            "dim_calendar",
            "dim_subdivision",
            "dim_category",
            "ops_rule_config",
        ):
            conn.execute(f"DROP TABLE IF EXISTS {tbl}")

        for script_rel in WAREHOUSE_SCHEMA_SCRIPTS:
            _execute_sql_file(conn, paths.sql_dir / script_rel)

        conn.register("_tmp_config", config_rows)
        conn.execute("INSERT INTO ops_rule_config SELECT * FROM _tmp_config")
        conn.unregister("_tmp_config")

        conn.register("_tmp_targets", targets_df)
        conn.execute("INSERT INTO dim_category SELECT * FROM _tmp_targets")
        conn.unregister("_tmp_targets")

        conn.register("_tmp_subdiv", subdiv_df)
        conn.execute("INSERT INTO dim_subdivision SELECT * FROM _tmp_subdiv")
        conn.unregister("_tmp_subdiv")

        if shutdown_df is not None and not shutdown_df.empty:
            conn.register("_tmp_shutdown", shutdown_df[
                [
                    "shutdown_id",
                    "feeder_key",
                    "subdivision_key",
                    "shutdown_start_ts",
                    "shutdown_end_ts",
                    "source_reference",
                ]
            ])
            conn.execute("INSERT INTO dim_planned_shutdown SELECT * FROM _tmp_shutdown")
            conn.unregister("_tmp_shutdown")

        conn.register("_tmp_params", params_df)
        conn.execute(
            "CREATE OR REPLACE TEMP TABLE _wh_build_params AS SELECT * FROM _tmp_params"
        )
        conn.unregister("_tmp_params")

        for script_rel in (
            *WAREHOUSE_TRANSFORMATION_SCRIPTS,
            *WAREHOUSE_VIEW_SCRIPTS,
        ):
            _execute_sql_file(conn, paths.sql_dir / script_rel)

        conn.execute("DROP TABLE IF EXISTS _wh_build_params")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    summary = conn.execute(
        """
        SELECT
            COUNT(*) AS enriched_cnt,
            SUM(CASE WHEN sla_evaluation_status IN ('EVALUATED', 'EVALUATED_PROVISIONAL_SHUTDOWN_UNCHECKED') THEN 1 ELSE 0 END) AS eval_cnt,
            SUM(CASE WHEN sla_evaluation_status IN ('UNKNOWN_AREA_CLASS', 'UNKNOWN_TARGET_MISSING') THEN 1 ELSE 0 END) AS unk_cnt,
            SUM(CASE WHEN sla_evaluation_status = 'EXCLUDED_PLANNED_SHUTDOWN' THEN 1 ELSE 0 END) AS excl_cnt,
            SUM(CASE WHEN sla_evaluation_status = 'OPEN_PENDING' THEN 1 ELSE 0 END) AS open_cnt
        FROM fct_dockets_enriched
        """
    ).fetchone()
    evt_cnt = conn.execute("SELECT COUNT(*) FROM fct_feeder_events").fetchone()[0]
    daily_cnt = conn.execute("SELECT COUNT(*) FROM agg_daily_docket_position").fetchone()[0]

    return WarehouseBuildResult(
        db_path="<in-memory>",
        as_of_cutoff_ts=cutoff_dt.strftime("%Y-%m-%d %H:%M:%S"),
        upstream_dockets_read=upstream_rows,
        dockets_enriched_built=int(summary[0] or 0),
        feeder_events_built=int(evt_cnt or 0),
        daily_positions_built=int(daily_cnt or 0),
        evaluated_dockets=int(summary[1] or 0),
        unknown_eligibility_dockets=int(summary[2] or 0),
        excluded_shutdown_dockets=int(summary[3] or 0),
        open_pending_dockets=int(summary[4] or 0),
    )


def build_warehouse(
    config: WarehouseBuildConfig,
    db_path: Path | None = None,
    project_root: Path | None = None,
) -> WarehouseBuildResult:
    """Build DuckDB warehouse layers cleanly on an existing ingestion database file."""
    paths = WorkspacePaths.from_root(project_root)
    target_db = db_path or (paths.warehouse_dir / "civicpulse.duckdb")
    if not target_db.is_file():
        raise FileNotFoundError(
            f"Warehouse DuckDB database not found at '{target_db}'. Upstream ingestion must run first."
        )

    conn = duckdb.connect(str(target_db))
    try:
        res = build_warehouse_on_connection(conn, config=config, project_root=paths.project_root)
        return WarehouseBuildResult(
            db_path=str(target_db),
            as_of_cutoff_ts=res.as_of_cutoff_ts,
            upstream_dockets_read=res.upstream_dockets_read,
            dockets_enriched_built=res.dockets_enriched_built,
            feeder_events_built=res.feeder_events_built,
            daily_positions_built=res.daily_positions_built,
            evaluated_dockets=res.evaluated_dockets,
            unknown_eligibility_dockets=res.unknown_eligibility_dockets,
            excluded_shutdown_dockets=res.excluded_shutdown_dockets,
            open_pending_dockets=res.open_pending_dockets,
        )
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    """Create CLI parser for executing the analytical warehouse build on an existing DuckDB."""
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.warehouse",
        description=(
            "Build and populate CivicPulse analytical DuckDB warehouse tables and views "
            "from a separate existing DuckDB file containing upstream `fct_dockets`. "
            "Atomically drops and rebuilds downstream warehouse tables and views only "
            "(leaving `fct_dockets` and ingestion logs intact) under configured classification rules."
        ),
    )
    parser.add_argument(
        "--db",
        type=Path,
        required=True,
        help="Path to an existing DuckDB file containing upstream `fct_dockets` (cannot be a synthetic_dev_db target).",
    )
    parser.add_argument(
        "--cutoff",
        type=str,
        required=True,
        help="Explicit as-of reporting cutoff timestamp (YYYY-MM-DD HH:MM:SS).",
    )
    parser.add_argument(
        "--targets",
        type=Path,
        default=None,
        help="Optional SLA targets CSV (defaults to tests/fixtures/sample_targets_synthetic.csv when available).",
    )
    parser.add_argument(
        "--timestamps-verified",
        action="store_true",
        default=False,
        help="Enable shift-change evaluation ONLY when upstream timestamp normalization (incl. Aug UTC->IST) is verified.",
    )
    parser.add_argument(
        "--classification-scenario",
        choices=R19_CLASSIFICATION_SCENARIOS,
        default="confirmed_only",
        help=(
            "R19 subdivision classification mode: 'confirmed_only' (strict baseline, all 14 OPEN), "
            "'three_rural_assumed_only' (BUTIBORI/HINGNA/KAMPTEE assumed RURAL, 11 OPEN), "
            "'scenario_a_six_rural' (6 rural / 8 urban assumed), or "
            "'scenario_b_three_rural' (3 rural / 11 urban assumed)."
        ),
    )
    return parser


def _assert_not_synthetic_dev_db(db_path: Path) -> None:
    """Protect synthetic-dev override DBs from unintended overwrites by confirmed-rules CLI builds."""
    if not db_path.is_file():
        return
    try:
        with duckdb.connect(str(db_path), read_only=True) as check_conn:
            has_marker = (
                check_conn.execute(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.tables
                    WHERE table_schema = 'main'
                      AND table_name = '_synthetic_dev_metadata'
                    """
                ).fetchone()[0]
                > 0
            )
    except duckdb.Error as exc:
        raise WarehouseContractError(f"Unable to open DuckDB file '{db_path}': {exc}") from exc

    if has_marker:
        raise WarehouseContractError(
            f"Refusing to run confirmed-rules warehouse CLI on synthetic dev database '{db_path}'. "
            "Use 'python -m pipeline.synthetic_dev_db --overwrite' for synthetic-development mode, "
            "or pass a separate prepared DuckDB path."
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Run analytical warehouse build CLI cleanly against a prepared DuckDB file."""
    import sys

    args = build_parser().parse_args(list(argv) if argv is not None else None)
    paths = WorkspacePaths.from_root(None)
    default_targets = paths.project_root / "tests" / "fixtures" / "sample_targets_synthetic.csv"
    targets_path = args.targets
    if targets_path is None and default_targets.is_file():
        targets_path = default_targets

    resolved_db = args.db.resolve()
    try:
        _assert_not_synthetic_dev_db(resolved_db)
        res = build_warehouse(
            config=WarehouseBuildConfig(
                as_of_cutoff=args.cutoff,
                targets_path=targets_path,
                classification_scenario=args.classification_scenario,
                timestamps_normalized_verified=args.timestamps_verified,
            ),
            db_path=resolved_db,
        )
    except (FileNotFoundError, WarehouseContractError, NotImplementedError, ValueError, duckdb.Error) as exc:
        print(f"[WAREHOUSE][FAILED] {exc}", file=sys.stderr)
        return 1

    print(f"[WAREHOUSE] Built {res.db_path}")
    print(
        f"cutoff={res.as_of_cutoff_ts} | scenario={args.classification_scenario} | "
        f"timestamps_verified={args.timestamps_verified} | "
        f"upstream={res.upstream_dockets_read} | enriched={res.dockets_enriched_built} | "
        f"events={res.feeder_events_built} | daily_rows={res.daily_positions_built} | "
        f"evaluated={res.evaluated_dockets} | unknown_elig={res.unknown_eligibility_dockets} | "
        f"excluded={res.excluded_shutdown_dockets} | open_pending={res.open_pending_dockets}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
