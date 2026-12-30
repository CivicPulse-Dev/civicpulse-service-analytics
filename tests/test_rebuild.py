"""Regression tests for AC-05 single-command pipeline rebuild (`pipeline.rebuild`)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from pipeline.rebuild import RebuildPipelineError, main as rebuild_main, run_rebuild
from pipeline.warehouse import WarehouseContractError

REPO_ROOT = Path(__file__).resolve().parent.parent


def _test_ingest_csvs(raw_dir: Path, stage_root: Path) -> None:
    """Deterministic local test loader that strips CONSUMER_NAME/CONTACT into DuckDB + Parquet."""
    rows_clean: list[dict[str, object]] = []
    rows_quar: list[dict[str, object]] = []

    for csv_path in sorted(raw_dir.glob("VUVL_dockets_20*.csv")):
        df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
        for idx, rec in enumerate(df.to_dict(orient="records"), start=1):
            nature = str(rec["NATURE"]).strip().upper()
            dno = str(rec["DOCKET_NO"]).strip()
            if nature in {"BILLING", "TEST"} or "TEST" in dno:
                rows_quar.append(
                    {
                        "source_file": csv_path.name,
                        "source_row_number": idx,
                        "reason_code": "DQ_EXCLUDE_OUT_OF_SCOPE" if nature == "BILLING" else "DQ_EXCLUDE_TEST_ROW",
                        "detail": "Excluded synthetic row without consumer PII",
                    }
                )
                continue
            logged = pd.Timestamp(rec["LOGGED_AT"]).to_pydatetime()
            closed = pd.Timestamp(rec["CLOSED_AT"]).to_pydatetime() if str(rec["CLOSED_AT"]).strip() else None
            rows_clean.append(
                {
                    "docket_no": dno,
                    "logged_at_ts": logged,
                    "closed_at_ts": closed,
                    "logged_year_month": logged.strftime("%Y-%m"),
                    "nature_canonical": nature,
                    "subdivision_key": str(rec["SUBDIVISION"]).strip().upper(),
                    "status_normalized": str(rec["STATUS"]).strip().upper(),
                    "mode_normalized": str(rec["MODE"]).strip().upper(),
                    "feeder_key": str(rec["FEEDER"]).strip() or None,
                    "cons_cat": str(rec["CONS_CAT"]).strip().upper(),
                    "audit_flags": "NONE",
                    "source_file": csv_path.name,
                    "source_row_number": idx,
                    "load_batch_id": "test_rebuild_batch",
                }
            )

    clean_df = pd.DataFrame(rows_clean)
    quar_df = pd.DataFrame(
        rows_quar,
        columns=["source_file", "source_row_number", "reason_code", "detail"],
    )
    if quar_df.empty:
        quar_df = quar_df.astype(
            {
                "source_file": "object",
                "source_row_number": "int64",
                "reason_code": "object",
                "detail": "object",
            }
        )
    db_path = stage_root / "data" / "warehouse" / "civicpulse.duckdb"
    clean_pq = stage_root / "data" / "clean" / "clean_dockets.parquet"
    quar_pq = stage_root / "data" / "quarantine" / "quarantine_dockets.parquet"

    with duckdb.connect(str(db_path)) as conn:
        conn.register("clean_view", clean_df)
        conn.execute("CREATE TABLE fct_dockets AS SELECT * FROM clean_view")
        conn.unregister("clean_view")
        conn.register("quar_view", quar_df)
        conn.execute("CREATE TABLE quarantine_dockets AS SELECT * FROM quar_view")
        conn.unregister("quar_view")

    clean_df.to_parquet(clean_pq, index=False)
    quar_df.to_parquet(quar_pq, index=False)


def _test_noop_audit(db_path: Path, baseline_db: Path | None, freeze_month: str) -> None:
    """Test-only structural and SQL/Python parity audit helper (mirrors AC-03/AC-06)."""
    from metrics import compute_docket_kpis

    with duckdb.connect(str(db_path), read_only=True) as conn:
        enriched_cnt = conn.execute("SELECT COUNT(*) FROM fct_dockets_enriched").fetchone()[0]
        assert enriched_cnt > 0
        py_kpis = compute_docket_kpis(conn)
        sql_row = conn.execute(
            "SELECT COALESCE(SUM(volume_received), 0), "
            "COALESCE(SUM(evaluated_closed_count), 0), "
            "COALESCE(SUM(within_std_count), 0) "
            "FROM vw_docket_kpi_summary WHERE shift_change_variant = 'ALL_EVALUATED'"
        ).fetchone()
        assert sql_row is not None
        assert int(sql_row[0]) == int(py_kpis["volume_received"])
        assert int(sql_row[1]) == int(py_kpis["evaluated_closed_count"])
        assert int(sql_row[2]) == int(py_kpis["within_std_count"])
        if baseline_db is not None:
            assert baseline_db.is_file()


def test_rebuild_fails_loudly_when_week1_ingest_stub_is_active(tmp_path: Path, monkeypatch) -> None:
    """When ingestion is the Week 1 stub, rebuild exits nonzero without partial artifacts."""
    out_db = tmp_path / "out" / "rebuild.duckdb"
    monkeypatch.setattr(
        "pipeline.rebuild.get_ingestion_contract",
        lambda: {"stage": "ingest", "status": "not_implemented_week1_placeholder"},
    )
    exit_code = rebuild_main(
        [
            "--mode",
            "synthetic",
            "--db",
            str(out_db),
            "--clean-dir",
            str(tmp_path / "clean"),
            "--quarantine-dir",
            str(tmp_path / "quarantine"),
            "--summary-log",
            str(tmp_path / "summary.json"),
        ]
    )
    assert exit_code == 1
    assert not out_db.exists()


def test_rebuild_client_mode_rejects_missing_inputs_and_synthetic_targets(tmp_path: Path) -> None:
    """Client mode requires explicit paths and rejects synthetic DB filenames."""
    missing_raw = tmp_path / "missing_raw"
    targets = tmp_path / "targets.csv"
    targets.write_text("NATURE,URBAN_HRS,RURAL_HRS\nNO SUPPLY,4,24\n", encoding="utf-8")

    with pytest.raises(RebuildPipelineError, match="Raw CSV directory not found"):
        run_rebuild(
            mode="client",
            project_root=REPO_ROOT,
            raw_dir=missing_raw,
            targets_path=targets,
            output_db_path=tmp_path / "civicpulse.duckdb",
            clean_dir=tmp_path / "clean",
            quarantine_dir=tmp_path / "quarantine",
            as_of_cutoff="2026-07-31 23:59:59",
            ingest_fn=_test_ingest_csvs,
            audit_fn=_test_noop_audit,
        )

    with pytest.raises(RebuildPipelineError, match="synthetic database name"):
        run_rebuild(
            mode="client",
            project_root=REPO_ROOT,
            raw_dir=tmp_path,
            targets_path=targets,
            output_db_path=tmp_path / "civicpulse_synthetic_custom.duckdb",
            clean_dir=tmp_path / "clean",
            quarantine_dir=tmp_path / "quarantine",
            as_of_cutoff="2026-07-31 23:59:59",
            ingest_fn=_test_ingest_csvs,
            audit_fn=_test_noop_audit,
        )


def test_rebuild_end_to_end_seven_stages_overwrite_and_repeat_consistency(tmp_path: Path) -> None:
    """Full 7-stage synthetic rebuild produces reproducible, PII-free outputs and guards overwrites."""
    out_db = tmp_path / "warehouse" / "syn_rebuild.duckdb"
    clean_dir = tmp_path / "clean"
    quar_dir = tmp_path / "quarantine"
    log_path = tmp_path / "rebuild_summary.json"

    first = run_rebuild(
        mode="synthetic",
        project_root=REPO_ROOT,
        output_db_path=out_db,
        clean_dir=clean_dir,
        quarantine_dir=quar_dir,
        summary_log_path=log_path,
        ingest_fn=_test_ingest_csvs,
        audit_fn=_test_noop_audit,
    )
    assert first.fct_dockets_rows == 7
    assert first.quarantine_rows == 2
    assert first.enriched_rows == 7
    assert first.privacy_status == "PASS"
    assert out_db.is_file()
    assert (clean_dir / "clean_dockets.parquet").is_file()
    assert (quar_dir / "quarantine_dockets.parquet").is_file()
    assert log_path.is_file()

    # Overwrite protection blocks blind replacement without overwrite=True.
    with pytest.raises(RebuildPipelineError, match="pass --overwrite"):
        run_rebuild(
            mode="synthetic",
            project_root=REPO_ROOT,
            output_db_path=out_db,
            clean_dir=clean_dir,
            quarantine_dir=quar_dir,
            summary_log_path=log_path,
            overwrite=False,
            ingest_fn=_test_ingest_csvs,
            audit_fn=_test_noop_audit,
        )

    # Repeat rebuild with overwrite=True yields identical counts cleanly.
    second = run_rebuild(
        mode="synthetic",
        project_root=REPO_ROOT,
        output_db_path=out_db,
        clean_dir=clean_dir,
        quarantine_dir=quar_dir,
        summary_log_path=log_path,
        overwrite=True,
        ingest_fn=_test_ingest_csvs,
        audit_fn=_test_noop_audit,
    )
    assert second.fct_dockets_rows == first.fct_dockets_rows
    assert second.enriched_rows == first.enriched_rows
    assert second.within_std_count == first.within_std_count


def test_rebuild_aborts_on_failure_and_pii_leak_preserving_existing_outputs(tmp_path: Path) -> None:
    """Failure in warehouse, audit, or privacy stage never overwrites pre-existing valid outputs."""
    out_db = tmp_path / "warehouse" / "syn_rebuild.duckdb"
    clean_dir = tmp_path / "clean"
    quar_dir = tmp_path / "quarantine"
    log_path = tmp_path / "rebuild_summary.json"

    baseline = run_rebuild(
        mode="synthetic",
        project_root=REPO_ROOT,
        output_db_path=out_db,
        clean_dir=clean_dir,
        quarantine_dir=quar_dir,
        summary_log_path=log_path,
        ingest_fn=_test_ingest_csvs,
        audit_fn=_test_noop_audit,
    )
    before_bytes = out_db.read_bytes()

    # 1. Simulate Stage 7 PII leak injected during Stage 2 ingestion -> must abort before promotion!
    def _leaky_ingest(raw_dir: Path, stage_root: Path) -> None:
        _test_ingest_csvs(raw_dir, stage_root)
        db_p = stage_root / "data" / "warehouse" / "civicpulse.duckdb"
        with duckdb.connect(str(db_p)) as conn:
            conn.execute("UPDATE fct_dockets SET feeder_key = '9000000001' WHERE docket_no = 'SYN-REB-202604-001'")

    with pytest.raises(RebuildPipelineError, match="Privacy verification"):
        run_rebuild(
            mode="synthetic",
            project_root=REPO_ROOT,
            output_db_path=out_db,
            clean_dir=clean_dir,
            quarantine_dir=quar_dir,
            summary_log_path=log_path,
            overwrite=True,
            ingest_fn=_leaky_ingest,
            audit_fn=_test_noop_audit,
        )
    assert out_db.read_bytes() == before_bytes

    # 2. Simulate Stage 6 audit failure -> must abort before promotion!
    def _failing_audit(*_args) -> None:
        raise RuntimeError("Deliberate audit mismatch")

    with pytest.raises(RuntimeError, match="Deliberate audit mismatch"):
        run_rebuild(
            mode="synthetic",
            project_root=REPO_ROOT,
            output_db_path=out_db,
            clean_dir=clean_dir,
            quarantine_dir=quar_dir,
            summary_log_path=log_path,
            overwrite=True,
            ingest_fn=_test_ingest_csvs,
            audit_fn=_failing_audit,
        )
    assert out_db.read_bytes() == before_bytes

    # 3. Verify read-only custom raw source CSVs remain untouched even on contract failure.
    raw_dir = tmp_path / "raw_ro"
    raw_dir.mkdir()
    targets = tmp_path / "targets_ro.csv"
    pd.DataFrame([{"NATURE": "NO SUPPLY", "URBAN_HRS": 4, "RURAL_HRS": 24}]).to_csv(
        targets, index=False
    )
    csv_file = raw_dir / "VUVL_dockets_2026_04.csv"
    csv_file.write_text(
        "DOCKET_NO,LOGGED_AT,CLOSED_AT,NATURE,SUBDIVISION,STATUS,MODE,CONSUMER_NAME,CONTACT,FEEDER,CONS_CAT\n"
        "SYN-RO-1,2026-04-01 09:00:00,2026-04-01 10:00:00,NO SUPPLY,HINGNA,CLOSED,APP,Pat RO,9111111111,F-1,RES\n",
        encoding="utf-8",
    )
    raw_before = csv_file.read_bytes()

    def _bad_contract_ingest(r_dir: Path, stage_root: Path) -> None:
        _test_ingest_csvs(r_dir, stage_root)
        db_p = stage_root / "data" / "warehouse" / "civicpulse.duckdb"
        with duckdb.connect(str(db_p)) as conn:
            conn.execute("ALTER TABLE fct_dockets DROP COLUMN cons_cat")

    with pytest.raises(WarehouseContractError):
        run_rebuild(
            mode="client",
            project_root=REPO_ROOT,
            raw_dir=raw_dir,
            targets_path=targets,
            output_db_path=tmp_path / "client_ro.duckdb",
            clean_dir=clean_dir,
            quarantine_dir=quar_dir,
            as_of_cutoff="2026-04-30 23:59:59",
            overwrite=True,
            ingest_fn=_bad_contract_ingest,
            audit_fn=_test_noop_audit,
        )
    assert csv_file.read_bytes() == raw_before

    # 4. Simulate missing Parquet output in Stage 3 -> must fail cleanly without creating target DB.
    def _missing_parquet_ingest(r_dir: Path, stage_root: Path) -> None:
        _test_ingest_csvs(r_dir, stage_root)
        (stage_root / "data" / "clean" / "clean_dockets.parquet").unlink()

    missing_pq_db = tmp_path / "warehouse" / "never_created.duckdb"
    with pytest.raises(RebuildPipelineError, match="Stage 3 failed"):
        run_rebuild(
            mode="synthetic",
            project_root=REPO_ROOT,
            output_db_path=missing_pq_db,
            clean_dir=tmp_path / "clean_never",
            quarantine_dir=tmp_path / "quar_never",
            summary_log_path=tmp_path / "never.json",
            ingest_fn=_missing_parquet_ingest,
            audit_fn=_test_noop_audit,
        )
    assert not missing_pq_db.exists()
    assert baseline.fct_dockets_rows == 7


def test_rebuild_classification_scenario_default_validation_and_forwarding(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify safe default confirmed_only, invalid scenario rejection, and R19 forwarding."""
    from dataclasses import dataclass, fields
    from pipeline.warehouse import WarehouseBuildConfig

    # 1. Invalid scenario name is rejected explicitly
    with pytest.raises(RebuildPipelineError, match="Unsupported classification_scenario"):
        run_rebuild(
            mode="synthetic",
            project_root=REPO_ROOT,
            output_db_path=tmp_path / "bad_scen.duckdb",
            clean_dir=tmp_path / "clean",
            quarantine_dir=tmp_path / "quar",
            classification_scenario="bogus_scenario",
            ingest_fn=_test_ingest_csvs,
            audit_fn=_test_noop_audit,
        )

    # 2. Safe default is confirmed_only (never silently enables unconfirmed overrides)
    default_summary = run_rebuild(
        mode="synthetic",
        project_root=REPO_ROOT,
        output_db_path=tmp_path / "default_scen.duckdb",
        clean_dir=tmp_path / "clean_def",
        quarantine_dir=tmp_path / "quar_def",
        summary_log_path=tmp_path / "default_summary.json",
        ingest_fn=_test_ingest_csvs,
        audit_fn=_test_noop_audit,
    )
    assert default_summary.classification_scenario == "confirmed_only"

    # 3. Non-default scenarios fail loudly if WarehouseBuildConfig lacks R19 support,
    # and forward cleanly when WarehouseBuildConfig exposes classification_scenario.
    has_r19 = any(f.name == "classification_scenario" for f in fields(WarehouseBuildConfig))
    if not has_r19:
        with pytest.raises(RebuildPipelineError, match="requires R19 warehouse support"):
            run_rebuild(
                mode="synthetic",
                project_root=REPO_ROOT,
                output_db_path=tmp_path / "needs_r19.duckdb",
                clean_dir=tmp_path / "clean_need",
                quarantine_dir=tmp_path / "quar_need",
                classification_scenario="scenario_a_six_rural",
                ingest_fn=_test_ingest_csvs,
                audit_fn=_test_noop_audit,
            )

        captured_configs: list[object] = []

        @dataclass(frozen=True)
        class _R19MockConfig:
            as_of_cutoff: object
            targets_path: object = None
            subdivision_overrides: object = None
            planned_shutdown_df: object = None
            timestamps_normalized_verified: bool = False
            classification_scenario: str = "confirmed_only"

        def _fake_build_wh(cfg, db_path, project_root=None):
            captured_configs.append(cfg)
            return build_warehouse(
                WarehouseBuildConfig(
                    as_of_cutoff=cfg.as_of_cutoff,
                    targets_path=cfg.targets_path,
                    subdivision_overrides=cfg.subdivision_overrides,
                    planned_shutdown_df=cfg.planned_shutdown_df,
                    timestamps_normalized_verified=cfg.timestamps_normalized_verified,
                ),
                db_path=db_path,
                project_root=project_root,
            )

        from pipeline.warehouse import build_warehouse

        monkeypatch.setattr("pipeline.rebuild.WarehouseBuildConfig", _R19MockConfig)
        monkeypatch.setattr("pipeline.rebuild.build_warehouse", _fake_build_wh)
        for scen in ("three_rural_assumed_only", "scenario_a_six_rural", "scenario_b_three_rural"):
            captured_configs.clear()
            scen_summary = run_rebuild(
                mode="synthetic",
                project_root=REPO_ROOT,
                output_db_path=tmp_path / f"fwd_{scen}.duckdb",
                clean_dir=tmp_path / f"clean_fwd_{scen}",
                quarantine_dir=tmp_path / f"quar_fwd_{scen}",
                summary_log_path=tmp_path / f"fwd_summary_{scen}.json",
                classification_scenario=scen,
                ingest_fn=_test_ingest_csvs,
                audit_fn=_test_noop_audit,
            )
            assert scen_summary.classification_scenario == scen
            assert captured_configs[0].classification_scenario == scen
    else:
        for scen in ("three_rural_assumed_only", "scenario_a_six_rural", "scenario_b_three_rural"):
            scen_db = tmp_path / f"real_{scen}.duckdb"
            scen_sum = run_rebuild(
                mode="synthetic",
                project_root=REPO_ROOT,
                output_db_path=scen_db,
                clean_dir=tmp_path / f"clean_{scen}",
                quarantine_dir=tmp_path / f"quar_{scen}",
                summary_log_path=tmp_path / f"sum_{scen}.json",
                classification_scenario=scen,
                ingest_fn=_test_ingest_csvs,
                audit_fn=_test_noop_audit,
            )
            assert scen_sum.classification_scenario == scen
