"""Test-only inputs for a pre-experiment M1 spectrum preview; no measured data."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.instrument import GeneralSpectrometerConfig
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate import (
    build_m1_simulation_preview,
    evaluate_m1_simulation_baseline,
    summarize_m1_preview_lines,
    validate_m1_simulation_preview_artifact,
    write_m1_simulation_baseline_audit,
    write_m1_simulation_preview,
)
from arspectwin.simulate.grid_convergence import (
    M1GridConvergenceError,
    run_m1_source_grid_convergence,
)


def _file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _inputs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    source = SourceRecord(
        source_id="synthetic-preview-test-only",
        source_version="test-only",
        access_date=date(2026, 9, 15),
        source_hash="sha256:" + "0" * 64,
        license_status="reviewed",
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-preview-atomic-test-only",
        sources=(source,),
        levels=(
            AtomicLevel(
                level_id="lower", species="synthetic test only", display_name="lower",
                energy_eV=0.0, degeneracy=1, source_id=source.source_id,
            ),
            AtomicLevel(
                level_id="upper", species="synthetic test only", display_name="upper",
                energy_eV=2.0, degeneracy=3, source_id=source.source_id,
            ),
        ),
        transitions=(Transition(
            transition_id="synthetic-660-line-test-only",
            upper_level_id="upper", lower_level_id="lower",
            wavelength_nm=660.0, observed_wavelength_nm=660.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=1e6, source_id=source.source_id,
        ),),
    )
    atomic_path = tmp_path / "synthetic-atomic.yaml"
    atomic_path.write_text(
        yaml.safe_dump(snapshot.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    selection_path = tmp_path / "synthetic-selection.yaml"
    selection_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "selection_id": "synthetic-preview-selection-test-only",
        "source_snapshot_id": snapshot.snapshot_id,
        "review_status": "synthetic_test_only",
        "nominal_ilsf_fwhm_nm": 0.5,
        "minimum_separation_fwhm": 1.0,
        "lines": [{
            "observed_wavelength_nm": 660.0,
            "role": "synthetic_software_test",
            "rationale": "test only",
        }],
    }, sort_keys=False), encoding="utf-8")
    instrument = GeneralSpectrometerConfig(
        schema_version="1.0.0", model_id="synthetic-preview-instrument-test-only",
        simulation_assumption_only=True, wavelength_medium=WavelengthMedium.AIR,
        wavelength_min_nm=645.0, wavelength_max_nm=675.0, pixel_count=30,
        ilsf_wavelength_nm=(645.0, 675.0), ilsf_fwhm_nm=(0.5, 0.5),
        ilsf_lorentz_fraction=(0.0, 0.0),
        response_wavelength_nm=(645.0, 675.0), relative_response=(1.0, 1.0),
        exposure_s=0.2, conversion_counts_m2_sr_per_joule=2e8,
        dark_rate_counts_s=0.0, read_noise_std_counts=0.0,
        full_well_counts=60000.0, adc_bits=16, nonlinearity_curvature=0.0,
    )
    instrument_path = tmp_path / "synthetic-instrument.yaml"
    instrument_path.write_text(
        yaml.safe_dump(instrument.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    config_path = tmp_path / "synthetic-preview-config.yaml"
    config_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "preview_id": "synthetic-m1-preview-test-only",
        "validation_status": "synthetic_test_only",
        "source_wavelength_min_nm": 645.0,
        "source_wavelength_max_nm": 675.0,
        "source_grid_points": 3001,
        "plot_wavelength_min_nm": 650.0,
        "plot_wavelength_max_nm": 670.0,
        "excitation_temperature_eV": 1.0,
        "total_upper_column_density_m2": 1e7,
        "intrinsic_gaussian_sigma_m": 0.05e-9,
        "intrinsic_lorentz_hwhm_m": 0.0,
    }, sort_keys=False), encoding="utf-8")
    return config_path, atomic_path, selection_path, instrument_path


def test_m1_preview_writes_viewable_non_overwriting_hash_bound_artifact(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    output = tmp_path / "preview-result"
    written = write_m1_simulation_preview(preview, output)

    assert written.figure_path.is_file()
    assert written.arrays_path.is_file()
    assert written.manifest_path.is_file()
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "simulation_assumptions_only"
    assert manifest["atomic_snapshot_file_sha256"] == _file_hash(atomic_path)
    assert manifest["line_selection_file_sha256"] == _file_hash(selection_path)
    assert manifest["instrument_config_file_sha256"] == _file_hash(instrument_path)
    assert manifest["preview_config_file_sha256"] == _file_hash(config_path)
    assert manifest["arrays_file_sha256"] == _file_hash(written.arrays_path)
    assert manifest["figure_file_sha256"] == _file_hash(written.figure_path)
    assert manifest["stochastic_detector_enabled"] is False
    assert manifest["assumptions"]["curve_out_of_bounds_policy"] == "error"
    throughput = manifest["spectral_throughput_audit"]
    assert throughput["source_spectral_integral_W_m2_sr"] > 0.0
    assert throughput["response_weighted_spectral_integral_W_m2_sr"] > 0.0
    assert throughput["broadened_spectral_integral_W_m2_sr"] > 0.0
    assert throughput["detector_band_spectral_integral_W_m2_sr"] > 0.0
    assert throughput["expected_total_counts_sum"] == pytest.approx(
        float(np.sum(preview.detector.expected_linear_counts)), rel=1e-12
    )
    validated = validate_m1_simulation_preview_artifact(output)
    assert validated.preview_id == "synthetic-m1-preview-test-only"
    assert validated.source_grid_points == 3001
    assert validated.pixel_count == 30
    assert validated.selected_line_count == 1
    with np.load(written.arrays_path) as arrays:
        assert arrays["source_wavelength_m"].shape == (3001,)
        assert arrays["pixel_centers_m"].shape == (30,)
        assert np.all(np.isfinite(arrays["detector_counts"]))
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_simulation_preview(preview, output)
    manifest["spectral_throughput_audit"]["expected_total_counts_sum"] *= 1.01
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="throughput audit is inconsistent"):
        validate_m1_simulation_preview_artifact(output)


def test_m1_preview_line_summary_uses_validated_saved_radiance(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    preview = build_m1_simulation_preview(*paths)
    written = write_m1_simulation_preview(preview, tmp_path / "line-summary-preview")

    summary = summarize_m1_preview_lines(written.output_directory)
    assert summary.preview_id == "synthetic-m1-preview-test-only"
    assert summary.manifest_file_hash == _file_hash(written.manifest_path)
    assert len(summary.lines) == 1
    line = summary.lines[0]
    assert line.transition_id == "synthetic-660-line-test-only"
    assert line.wavelength_nm == pytest.approx(660.0)
    assert line.integrated_radiance_W_m2_sr == pytest.approx(
        preview.intrinsic.integrated_line_radiance_W_m2_sr[0]
    )
    assert line.fraction_of_total_line_radiance == pytest.approx(1.0)

    result = CliRunner().invoke(
        app, ["simulate", "inspect-preview-lines", str(written.output_directory)]
    )
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert "integrated_radiance_W_m2_sr" in result.output
    assert "synthetic-660-line-test-only" in result.output

    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="arrays hash"):
        summarize_m1_preview_lines(written.output_directory)


def test_m1_preview_validator_keeps_legacy_manifest_compatibility(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    written = write_m1_simulation_preview(preview, tmp_path / "legacy-preview")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = "1.0.0"
    del manifest["spectral_throughput_audit"]
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    validated = validate_m1_simulation_preview_artifact(written.output_directory)
    assert validated.preview_id == "synthetic-m1-preview-test-only"


def _write_synthetic_baseline_inputs(
    tmp_path: Path,
    manifest: dict[str, object],
) -> tuple[Path, Path]:
    noise_path = tmp_path / "noise-audit.yaml"
    noise_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "audit_id": "synthetic-baseline-noise-test-only",
        "validation_status": "synthetic_software_test_only",
        "mean_counts_levels": [0.0, 10.0],
        "read_noise_std_counts": 1.0,
        "samples_per_level": 2000,
        "seed": 17,
        "z_score_limit": 100.0,
    }, sort_keys=False), encoding="utf-8")
    assumptions = manifest["assumptions"]
    assert isinstance(assumptions, dict)
    policy_path = tmp_path / "baseline-policy.yaml"
    policy_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "policy_id": "synthetic-m1-baseline-policy-test-only",
        "validation_status": "simulation_software_regression_only",
        "expected_preview_id": manifest["preview_id"],
        "expected_preview_manifest_schema_version": manifest["schema_version"],
        "expected_atomic_snapshot_file_sha256": manifest["atomic_snapshot_file_sha256"],
        "expected_line_selection_file_sha256": manifest["line_selection_file_sha256"],
        "expected_instrument_config_file_sha256": manifest["instrument_config_file_sha256"],
        "expected_preview_config_file_sha256": manifest["preview_config_file_sha256"],
        "expected_noise_audit_config_file_sha256": _file_hash(noise_path),
        "expected_source_grid_points": assumptions["source_grid_points"],
        "expected_pixel_count": 30,
        "expected_selected_line_count": 1,
        "maximum_saturated_pixel_count": 0,
        "maximum_bad_pixel_count": 0,
        "require_grid_convergence": False,
        "maximum_grid_relative_l1_difference": 1e-3,
        "maximum_grid_peak_relative_difference": 1e-3,
        "maximum_throughput_ratio_deviation_from_unity": 1e-10,
        "required_curve_out_of_bounds_policy": "error",
        "require_detector_noise_moment_pass": True,
    }, sort_keys=False), encoding="utf-8")
    return policy_path, noise_path


def test_m1_baseline_freeze_checks_every_stage_and_writes_non_overwriting_audit(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    written = write_m1_simulation_preview(preview, tmp_path / "preview-for-baseline")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    policy_path, noise_path = _write_synthetic_baseline_inputs(tmp_path, manifest)
    audit = evaluate_m1_simulation_baseline(
        policy_path, written.output_directory, noise_path
    )
    assert audit.status == "passed"
    assert len(audit.records) == 8
    assert all(record.status == "passed" for record in audit.records)
    report_path = tmp_path / "baseline-audit.json"
    write_m1_simulation_baseline_audit(audit, report_path)
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["status"] == "passed"
    assert payload["policy_file_sha256"] == _file_hash(policy_path)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_simulation_baseline_audit(audit, report_path)
    cli_report = tmp_path / "baseline-cli-audit.json"
    result = CliRunner().invoke(app, [
        "simulate",
        "audit-m1-baseline",
        str(policy_path),
        str(written.output_directory),
        str(noise_path),
        str(cli_report),
    ])
    assert result.exit_code == 0, result.output
    assert "M1 simulation baseline: passed" in result.output
    assert cli_report.is_file()


def test_m1_baseline_freeze_retains_identity_failure_and_other_checks(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    written = write_m1_simulation_preview(preview, tmp_path / "preview-for-failure")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    policy_path, noise_path = _write_synthetic_baseline_inputs(tmp_path, manifest)
    policy = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    policy["expected_instrument_config_file_sha256"] = "sha256:" + "f" * 64
    policy_path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")
    audit = evaluate_m1_simulation_baseline(
        policy_path, written.output_directory, noise_path
    )
    assert audit.status == "failed"
    assert len(audit.records) == 8
    identity = next(record for record in audit.records if record.check_id == "source_identity")
    assert identity.status == "failed"
    assert identity.reason_code == "source_identity_mismatch"
    assert any(record.status == "passed" for record in audit.records)


def test_m1_preview_tail_control_is_explicit_and_hash_bound(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    instrument_payload = yaml.safe_load(instrument_path.read_text(encoding="utf-8"))
    instrument_payload["ilsf_lorentz_fraction"] = [0.5, 0.5]
    instrument_path.write_text(
        yaml.safe_dump(instrument_payload, sort_keys=False), encoding="utf-8"
    )
    legacy = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    config_payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config_payload["max_ilsf_truncated_mass_fraction"] = 1e-3
    config_path.write_text(yaml.safe_dump(config_payload, sort_keys=False), encoding="utf-8")
    controlled = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    assert controlled.detector.expected_linear_counts.sum() > (
        1.005 * legacy.detector.expected_linear_counts.sum()
    )
    written = write_m1_simulation_preview(controlled, tmp_path / "controlled-preview")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["assumptions"]["max_ilsf_truncated_mass_fraction"] == 1e-3
    validated = validate_m1_simulation_preview_artifact(written.output_directory)
    assert validated.selected_line_count == 1
    manifest["assumptions"]["max_ilsf_truncated_mass_fraction"] = 0.0
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="truncated-mass"):
        validate_m1_simulation_preview_artifact(written.output_directory)


def test_m1_preview_refines_actual_spectrum_until_pixel_counts_converge(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["source_grid_points"] = 301
    payload["grid_convergence_relative_tolerance"] = 1e-3
    payload["max_grid_refinements"] = 3
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    assert preview.grid_convergence is not None
    assert preview.grid_convergence.status == "converged"
    assert preview.intrinsic.wavelength_m.size > 301
    assert preview.grid_convergence.records[0].source_grid_points == 301
    assert preview.grid_convergence.records[-1].source_grid_points == (
        preview.intrinsic.wavelength_m.size
    )
    assert preview.grid_convergence.records[-1].relative_l1_signal_count_difference <= 1e-3
    written = write_m1_simulation_preview(preview, tmp_path / "refined-preview")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["assumptions"]["initial_source_grid_points"] == 301
    assert manifest["assumptions"]["source_grid_points"] == preview.intrinsic.wavelength_m.size
    assert manifest["grid_convergence"]["status"] == "converged"
    assert validate_m1_simulation_preview_artifact(written.output_directory).source_grid_points == (
        preview.intrinsic.wavelength_m.size
    )
    finer_payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    finer_payload["source_grid_points"] = 2 * (preview.intrinsic.wavelength_m.size - 1) + 1
    finer_payload["grid_convergence_relative_tolerance"] = None
    finer_payload["max_grid_refinements"] = 0
    config_path.write_text(yaml.safe_dump(finer_payload, sort_keys=False), encoding="utf-8")
    finer = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    reference = finer.detector.expected_linear_counts
    difference = np.abs(reference - preview.detector.expected_linear_counts)
    assert float(np.sum(difference) / np.sum(reference)) <= 1e-3
    manifest["grid_convergence"]["records"][-1]["source_grid_points"] += 1
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="grid-convergence records"):
        validate_m1_simulation_preview_artifact(written.output_directory)


def test_m1_preview_nonconvergence_retains_attempts_and_blocks_output(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["source_grid_points"] = 31
    payload["grid_convergence_relative_tolerance"] = 1e-6
    payload["max_grid_refinements"] = 1
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    with pytest.raises(M1GridConvergenceError) as captured:
        build_m1_simulation_preview(config_path, atomic_path, selection_path, instrument_path)
    audit = captured.value.audit
    assert audit.status == "not_converged"
    assert [record.source_grid_points for record in audit.records] == [31, 61]
    assert not audit.records[-1].resolution_ok


def test_m1_grid_refinement_exception_retains_failed_attempt(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )

    def failed_evaluator(_grid: np.ndarray) -> tuple[object, object]:
        raise RuntimeError("synthetic refinement failure test only")

    audit = run_m1_source_grid_convergence(
        preview.intrinsic.wavelength_m,
        preview.intrinsic,
        preview.detector,
        failed_evaluator,  # type: ignore[arg-type]
        relative_tolerance=1e-3,
        minimum_required_resolution_m=0.05e-9,
        maximum_refinements=1,
        dark_counts=0.0,
    )
    assert audit.status == "refinement_error"
    assert [record.status for record in audit.records] == ["baseline", "simulation_error"]
    assert audit.records[-1].reason_code == "refinement_simulation_error"
    assert "synthetic refinement failure" in audit.records[-1].error_message


def test_m1_preview_does_not_claim_convergence_without_detected_signal(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    instrument_payload = yaml.safe_load(instrument_path.read_text(encoding="utf-8"))
    instrument_payload["relative_response"] = [0.0, 0.0]
    instrument_path.write_text(
        yaml.safe_dump(instrument_payload, sort_keys=False), encoding="utf-8"
    )
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["grid_convergence_relative_tolerance"] = 1e-3
    payload["max_grid_refinements"] = 1
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    with pytest.raises(M1GridConvergenceError) as captured:
        build_m1_simulation_preview(config_path, atomic_path, selection_path, instrument_path)
    assert captured.value.audit.status == "not_converged"
    assert captured.value.audit.records[-1].reason_code == "reference_signal_unavailable"


def test_m1_source_resolution_allows_only_coordinate_roundoff_at_exact_sigma(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["intrinsic_gaussian_sigma_m"] = 0.01e-9
    payload["grid_convergence_relative_tolerance"] = 1e-3
    payload["max_grid_refinements"] = 1
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    assert preview.grid_convergence is not None
    assert preview.grid_convergence.records[0].resolution_ok


def test_m1_preview_writer_rejects_nonfinite_audit_before_creating_artifact(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["grid_convergence_relative_tolerance"] = 1e-3
    payload["max_grid_refinements"] = 1
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    assert preview.grid_convergence is not None
    records = preview.grid_convergence.records
    invalid_record = replace(records[-1], relative_l1_signal_count_difference=float("nan"))
    invalid_audit = replace(preview.grid_convergence, records=(*records[:-1], invalid_record))
    invalid_preview = replace(preview, grid_convergence=invalid_audit)
    output = tmp_path / "invalid-audit-preview"
    with pytest.raises(ValueError, match="Out of range float values"):
        write_m1_simulation_preview(invalid_preview, output)
    assert not output.exists()


def test_m1_preview_validator_rejects_changed_figure_hash(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    preview = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    written = write_m1_simulation_preview(preview, tmp_path / "preview-for-corruption-test")
    written.figure_path.write_bytes(b"synthetic corruption test only")
    with pytest.raises(ValueError, match="figure hash"):
        validate_m1_simulation_preview_artifact(written.output_directory)


def test_m1_preview_scales_line_radiance_with_explicit_upper_column(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    baseline = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["total_upper_column_density_m2"] = 2e7
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    doubled = build_m1_simulation_preview(
        config_path, atomic_path, selection_path, instrument_path
    )
    np.testing.assert_allclose(
        doubled.intrinsic.integrated_line_radiance_W_m2_sr,
        2.0 * baseline.intrinsic.integrated_line_radiance_W_m2_sr,
        rtol=1e-12, atol=0.0,
    )


def test_m1_preview_rejects_medium_mismatch_and_source_grid_gap(tmp_path: Path) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    instrument = yaml.safe_load(instrument_path.read_text(encoding="utf-8"))
    instrument["wavelength_medium"] = "vacuum"
    instrument_path.write_text(yaml.safe_dump(instrument, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="wavelength medium"):
        build_m1_simulation_preview(
            config_path, atomic_path, selection_path, instrument_path
        )
    instrument["wavelength_medium"] = "air"
    instrument_path.write_text(yaml.safe_dump(instrument, sort_keys=False), encoding="utf-8")
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    payload["source_wavelength_min_nm"] = 650.0
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="pixel edges"):
        build_m1_simulation_preview(
            config_path, atomic_path, selection_path, instrument_path
        )


def test_m1_preview_cli_prints_paths_without_claiming_experimental_calibration(
    tmp_path: Path,
) -> None:
    config_path, atomic_path, selection_path, instrument_path = _inputs(tmp_path)
    output = tmp_path / "cli-preview"
    result = CliRunner().invoke(app, [
        "simulate", "preview-m1", str(config_path), str(atomic_path),
        str(selection_path), str(instrument_path), str(output),
    ])
    assert result.exit_code == 0, result.output
    assert "simulation assumptions only" in result.output
    assert str(output / "spectrum-preview.png") in result.output
    assert (output / "spectrum-preview.png").is_file()
