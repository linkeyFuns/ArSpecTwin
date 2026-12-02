from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest
from test_m2_forward_preview import _complete_report
from test_reduced_cr import (
    _atomic_snapshot,
    _rates,
    _synthetic_forward_instrument,
    _synthetic_forward_policy,
    _topology,
)
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import (
    M2SolverStressConfig,
    M2StressVariantConfig,
    build_m2_forward_ablation_overview,
    run_m2_forward_stress_audit,
    write_m2_forward_ablation_overview,
    write_m2_forward_stress_audit,
)
from arspectwin.simulate.m2_forward_overview import _percent_label


def _small_report(tmp_path: Path, *, include_ablation: bool) -> Path:
    variants = [M2StressVariantConfig(variant_id="baseline")]
    if include_ablation:
        variants.append(M2StressVariantConfig(
            variant_id="no_stepwise_4s_to_4p",
            process_overrides={"unknown_group": False},
        ))
    config = M2SolverStressConfig(
        schema_version="1.0.0",
        audit_id="synthetic-m2-overview-failure-test-only",
        validation_status="synthetic_software_test_only",
        reduced_field_Td=(1.0,),
        electron_density_m3=(1.0,),
        total_argon_density_m3=(1.0,),
        tracked_state_id="4p",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        variants=tuple(variants),
    )
    audit = run_m2_forward_stress_audit(
        config,
        policy=_synthetic_forward_policy(),
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        transitions=_atomic_snapshot().transitions,
        rate_snapshot=_rates(),
        instrument=_synthetic_forward_instrument(),
        source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 1001),
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )
    return write_m2_forward_stress_audit(audit, tmp_path / "small.json")


def test_overview_label_keeps_small_nonzero_reductions_visible() -> None:
    assert _percent_label(0.0) == "0.0%"
    assert _percent_label(1.44e-5) == "0.0014%"
    assert _percent_label(1e-10) == "1e-08%"
    assert _percent_label(-1e-10) == "-1e-08%"
    assert _percent_label(0.8467) == "84.7%"


def test_overview_covers_all_27_pairs_and_writes_hash_bound_outputs(tmp_path: Path) -> None:
    report_path = _complete_report(tmp_path)
    overview = build_m2_forward_ablation_overview(report_path)
    assert len(overview.rows) == 27
    assert overview.source_attempt_count == 54
    assert all(row.comparison_status == "paired_success" for row in overview.rows)
    assert all(row.relative_signal_reduction is not None for row in overview.rows)
    assert {row.reduced_field_Td for row in overview.rows} == {1.0, 3.0, 10.0}
    assert {row.electron_density_m3 for row in overview.rows} == {1e-6, 1.0, 1e6}
    assert {row.total_argon_density_m3 for row in overview.rows} == {1.0, 1e10, 1e20}
    output_directory = tmp_path / "overview"
    written = write_m2_forward_ablation_overview(overview, output_directory)
    with written.csv_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 27
    assert written.figure_path.stat().st_size > 1000
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_report_file_sha256"] == file_sha256(report_path)
    assert manifest["figure_file_sha256"] == file_sha256(written.figure_path)
    assert manifest["csv_file_sha256"] == file_sha256(written.csv_path)
    assert manifest["comparison_status_counts"]["paired_success"] == 27
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_forward_ablation_overview(overview, output_directory)


def test_overview_retains_failed_and_missing_variants(tmp_path: Path) -> None:
    failed_report = _small_report(tmp_path, include_ablation=True)
    failed = build_m2_forward_ablation_overview(failed_report)
    assert len(failed.rows) == 1
    row = failed.rows[0]
    assert row.comparison_status == "blocked"
    assert row.baseline_status == "success"
    assert row.ablated_status == "model_failed"
    assert row.ablated_reason_code == "kinetics_simulation_error"
    written = write_m2_forward_ablation_overview(failed, tmp_path / "failed-overview")
    with written.csv_path.open(newline="", encoding="utf-8") as stream:
        csv_row = next(csv.DictReader(stream))
    assert csv_row["ablated_status"] == "model_failed"
    assert csv_row["ablated_reason_code"] == "kinetics_simulation_error"

    missing_report = _small_report(tmp_path / "missing", include_ablation=False)
    missing = build_m2_forward_ablation_overview(missing_report)
    assert missing.rows[0].comparison_status == "missing_variant"
    assert missing.rows[0].ablated_attempt_index is None


def test_overview_cli_rejects_tampered_source_before_output(tmp_path: Path) -> None:
    report_path = _complete_report(tmp_path)
    output_directory = tmp_path / "blocked-overview"
    valid = CliRunner().invoke(
        app, ["simulate", "overview-m2-forward", str(report_path), str(output_directory)]
    )
    assert valid.exit_code == 0, valid.output
    assert "27 conditions" in valid.output
    assert (output_directory / "m2-ablation-overview.png").is_file()

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    payload["records"][0]["expected_signal_counts_sum"] += 1.0
    report_path.write_text(json.dumps(payload), encoding="utf-8")
    blocked_directory = tmp_path / "tampered-overview"
    blocked = CliRunner().invoke(
        app, ["simulate", "overview-m2-forward", str(report_path), str(blocked_directory)]
    )
    assert blocked.exit_code == 1
    assert "content hash mismatch" in blocked.output
    assert not blocked_directory.exists()
