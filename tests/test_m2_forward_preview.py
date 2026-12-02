from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from test_m2_forward_replay import _config_paths, _file_inputs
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
    build_m2_forward_pair_preview,
    run_m2_forward_stress_audit,
    run_m2_forward_stress_from_files,
    write_m2_forward_pair_preview,
    write_m2_forward_stress_audit,
)


def _complete_report(tmp_path: Path) -> Path:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    audit = run_m2_forward_stress_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    return write_m2_forward_stress_audit(audit, tmp_path / "forward.json")


def test_m2_forward_preview_selects_largest_count_contrast_and_writes_artifact(
    tmp_path: Path,
) -> None:
    report_path = _complete_report(tmp_path)
    preview = build_m2_forward_pair_preview(report_path)
    assert preview.eligible_pair_count == 27
    assert preview.skipped_pair_count == 0
    assert preview.baseline.expected_signal_counts_sum > preview.ablated.expected_signal_counts_sum
    assert preview.baseline.electron_density_m3 == 1.0
    assert preview.baseline.total_argon_density_m3 == 1e20
    assert len(preview.pixel_centers_m) == 16
    output_directory = tmp_path / "preview"
    written = write_m2_forward_pair_preview(preview, output_directory)
    assert written.figure_path.is_file()
    assert written.figure_path.stat().st_size > 1000
    with written.csv_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 16
    assert float(rows[0]["pixel_center_m"]) == pytest.approx(preview.pixel_centers_m[0])
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_report_file_sha256"] == file_sha256(report_path)
    assert manifest["figure_file_sha256"] == file_sha256(written.figure_path)
    assert manifest["csv_file_sha256"] == file_sha256(written.csv_path)
    assert manifest["baseline_attempt_index"] == preview.baseline.attempt_index
    assert manifest["ablated_attempt_index"] == preview.ablated.attempt_index
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_forward_pair_preview(preview, output_directory)


def test_m2_forward_preview_cli_from_validated_report(tmp_path: Path) -> None:
    report_path = _complete_report(tmp_path)
    output_directory = tmp_path / "cli-preview"
    result = CliRunner().invoke(
        app, ["simulate", "preview-m2-forward", str(report_path), str(output_directory)]
    )
    assert result.exit_code == 0, result.output
    assert "synthetic software test only" in result.output
    assert (output_directory / "m2-forward-pair.png").is_file()


def test_m2_forward_preview_rejects_corrupt_report_before_writing(tmp_path: Path) -> None:
    report_path = _complete_report(tmp_path)
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    payload["records"][0]["expected_linear_counts"][0] += 1.0
    report_path.write_text(json.dumps(payload), encoding="utf-8")
    output_directory = tmp_path / "blocked-preview"
    with pytest.raises(ValueError, match="content hash mismatch"):
        build_m2_forward_pair_preview(report_path)
    result = CliRunner().invoke(
        app, ["simulate", "preview-m2-forward", str(report_path), str(output_directory)]
    )
    assert result.exit_code == 1
    assert "content hash mismatch" in result.output
    assert not output_directory.exists()


def test_m2_forward_preview_rejects_when_no_successful_pair(tmp_path: Path) -> None:
    config = M2SolverStressConfig(
        schema_version="1.0.0",
        audit_id="synthetic-no-pair-test-only",
        validation_status="synthetic_software_test_only",
        reduced_field_Td=(1.0,),
        electron_density_m3=(1.0,),
        total_argon_density_m3=(1.0,),
        tracked_state_id="4p",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        variants=(
            M2StressVariantConfig(variant_id="baseline"),
            M2StressVariantConfig(
                variant_id="no_stepwise_4s_to_4p",
                process_overrides={"unknown_group": False},
            ),
        ),
    )
    import numpy as np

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
    report_path = write_m2_forward_stress_audit(audit, tmp_path / "no-pair.json")
    with pytest.raises(ValueError, match="no successful unsaturated"):
        build_m2_forward_pair_preview(report_path)
