"""Physical continuum-basis and signed-parameter joint-fit tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_joint_response_background import (
    METHOD,
    BuiltM1JointResponseBackground,
    decode_joint_parameters,
    encode_joint_parameters,
    fit_joint_shape_observation,
    load_m1_joint_response_background_config,
    validate_m1_joint_response_background,
    write_m1_joint_response_background,
)
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.instrument import build_generic_silicon_oes_model, simulate_general_spectrometer
from arspectwin.instrument.bilinear_continuum import build_bilinear_continuum_basis
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape


def test_joint_continuum_basis_matches_cpu_with_interaction() -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.2,
        conversion_counts_m2_sr_per_joule=1e11,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=3.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
        wavelength_min_m=550e-9,
        wavelength_max_m=560e-9,
        pixel_count=100,
    )
    grid = np.linspace(550e-9, 560e-9, 10_001)
    basis = build_bilinear_continuum_basis(
        model,
        grid,
        (-0.3, 0.3),
        (-0.6, 0.6),
        max_truncated_mass_fraction=1e-6,
    )
    tilt, slope = 0.12, 0.25
    cpu = (
        simulate_general_spectrometer(
            grid,
            _source_continuum_shape(grid, slope),
            response_tilt_model(model, tilt),
            rng=None,
            max_ilsf_truncated_mass_fraction=1e-6,
            wavelength_medium=response_tilt_model(model, tilt).wavelength_medium,
        ).expected_linear_counts
        - model.dark_rate_counts_s * model.exposure_s
    )
    np.testing.assert_allclose(basis.unit_signal_counts(tilt, slope), cpu, rtol=1e-10, atol=1e-10)
    # Joint propagation retains the response-times-source-slope cross term.
    additive = (
        basis.unit_signal_counts(tilt, 0.0)
        + basis.unit_signal_counts(0.0, slope)
        - basis.unit_signal_counts(0.0, 0.0)
    )
    assert np.linalg.norm(cpu - additive) / np.linalg.norm(cpu) > 1e-3
    with pytest.raises(ValueError, match="bounds"):
        basis.unit_signal_counts(0.4, slope)


def test_joint_fit_recovers_signed_shapes_and_preserves_failed_attempt() -> None:
    # Algebraic software fixture: positive first four, signed last two parameters.
    truth = np.array([1.5, 10.0, 2.0, 3.0, -0.1, 0.4])
    lower = (1.0, 5.0, 1.0, 1.0, -0.3, -0.6)
    upper = (2.0, 20.0, 3.0, 5.0, 0.3, 0.6)
    starts = ((1.2, 8.0, 1.5, 2.0, 0.1, 0.0), (1.8, 12.0, 2.5, 4.0, -0.2, 0.3))

    def forward(encoded: np.ndarray) -> np.ndarray:
        if np.exp(encoded[0]) < 1.3:
            raise ValueError("test-only rejected start")
        physical = np.concatenate((np.exp(encoded[:4]), encoded[4:]))
        return 20.0 + np.concatenate((physical, [physical[0] + physical[1]]))

    observed = 20.0 + np.concatenate((truth, [truth[0] + truth[1]]))
    result = fit_joint_shape_observation(
        observed,
        np.ones(7),
        forward,
        lower,
        upper,
        starts,
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
    )
    assert result["row"]["status"] == "converged"
    np.testing.assert_allclose(result["row"]["estimated_physical"], truth, atol=1e-6)
    assert [item["status"] for item in result["attempts"]] == ["exception", "success"]
    blocked = fit_joint_shape_observation(
        observed,
        np.ones(7),
        forward,
        lower,
        upper,
        starts,
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=5.0,
    )
    assert blocked["row"]["status"] == "saturated_fit_pixel"
    assert blocked["row"]["estimated_physical"] is None


def test_fixed_shape_ablation_and_boundary_status() -> None:
    truth = np.array([1.5, 10.0, 2.0, 3.0, -0.1, 0.4])
    lower = [1.0, 5.0, 1.0, 1.0, -0.3, -0.6]
    upper = [2.0, 20.0, 3.0, 5.0, 0.3, 0.6]
    starts = [truth]

    def forward(encoded: np.ndarray) -> np.ndarray:
        values = decode_joint_parameters(encoded)
        return 20 + np.concatenate((values, [values[0] + values[1]]))

    observed = forward(encode_joint_parameters(truth))
    fixed = fit_joint_shape_observation(
        observed,
        np.ones(7),
        forward,
        lower,
        upper,
        starts,
        arm="fixed_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
    )
    np.testing.assert_allclose(fixed["row"]["estimated_physical"][4:], [0.0, 0.2])
    assert fixed["row"]["data_chi_square"] == pytest.approx(0.05)
    assert len(fixed["attempts"][0]["encoded_parameters"]) == 4
    observed[0] += 3
    boundary = fit_joint_shape_observation(
        observed,
        np.ones(7),
        forward,
        lower,
        upper,
        starts,
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
    )
    assert boundary["row"]["status"] == "boundary_limited"
    assert boundary["row"]["best_on_boundary"]


def test_failed_sample_and_all_failed_starts_are_not_dropped() -> None:
    truth = [1.5, 10.0, 2.0, 3.0, -0.1, 0.4]
    lower = [1.0, 5.0, 1.0, 1.0, -0.3, -0.6]
    upper = [2.0, 20.0, 3.0, 5.0, 0.3, 0.6]

    def broken(_: np.ndarray) -> np.ndarray:
        raise RuntimeError("deliberate software-fixture failure")

    failed = fit_joint_shape_observation(
        np.ones(7),
        np.ones(7),
        broken,
        lower,
        upper,
        [truth, truth],
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
    )
    assert failed["row"]["status"] == "fit_failed"
    assert len(failed["attempts"]) == 2
    assert all(item["error_type"] == "RuntimeError" for item in failed["attempts"])
    unavailable = fit_joint_shape_observation(
        np.full(7, np.nan),
        np.ones(7),
        broken,
        lower,
        upper,
        [truth],
        arm="joint_shapes",
        fixed_shapes=(0.0, 0.2),
        full_well_counts=1e9,
    )
    assert unavailable["row"]["status"] == "sample_failed"
    assert unavailable["attempts"] == []


@pytest.mark.parametrize("bounds", [(-1.0, 0.3), (0.3, -0.3), (float("nan"), 0.3)])
def test_basis_rejects_invalid_physical_domain(bounds: tuple[float, float]) -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.2,
        conversion_counts_m2_sr_per_joule=1e11,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=3.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
    )
    with pytest.raises(ValueError, match="bounds"):
        build_bilinear_continuum_basis(
            model,
            np.linspace(550e-9, 560e-9, 1001),
            bounds,
            (-0.6, 0.6),
        )


def test_basis_rejects_nonlinear_detector() -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.2,
        conversion_counts_m2_sr_per_joule=1e11,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=3.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
    )
    with pytest.raises(ValueError, match="linear detector"):
        build_bilinear_continuum_basis(
            replace(model, nonlinearity_curvature=0.1),
            np.linspace(550e-9, 560e-9, 1001),
            (-0.3, 0.3),
            (-0.6, 0.6),
        )


def test_study_config_is_predeclared_and_domain_checked() -> None:
    config = load_m1_joint_response_background_config(
        "configs/simulate/ar_i_m1_joint_response_background_v0.1.0.yaml"
    )
    assert [case.case_id for case in config.cases] == ["control", "same-sign", "opposite-sign"]
    assert config.noisy_replicates == 2
    payload = config.model_dump()
    payload["fixed_shapes"] = (0.4, 0.2)
    with pytest.raises(ValueError, match="bounds"):
        type(config).model_validate(payload)


def test_artifact_refuses_overwrite_and_detects_output_tamper(tmp_path: Path) -> None:
    config_path = Path("configs/simulate/ar_i_m1_joint_response_background_v0.1.0.yaml").resolve()
    # Minimal software artifact exercises writer/hash rules; no plasma-physics claim.
    payload = {
        "schema_version": "1.0.0",
        "method": METHOD,
        "validation_status": "simulation_assumptions_only",
        "config_path": str(config_path),
        "config_sha256": file_sha256(config_path),
        "input_records": [],
        "case_records": [],
        "fit_rows": [],
        "fit_attempts": [],
        "fit_pixel_count": 8,
        "initial_physical": [[1] * 6],
    }
    built = BuiltM1JointResponseBackground(payload, {"fixture": np.ones(8)})
    root = write_m1_joint_response_background(built, tmp_path / "artifact")
    with pytest.raises(FileExistsError, match="overwrite"):
        write_m1_joint_response_background(built, root)
    (root / "m1-joint-response-background.zh.md").write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        validate_m1_joint_response_background(root)


@pytest.mark.parametrize(
    "command", ["fit-m1-joint-response-background", "validate-m1-joint-response-background"]
)
def test_cli_reports_missing_files_without_creating_artifacts(
    tmp_path: Path,
    command: str,
) -> None:
    from typer.testing import CliRunner

    from arspectwin.cli import app

    root = tmp_path / "missing-artifact"
    arguments = ["simulate", command, str(root)]
    if command == "fit-m1-joint-response-background":
        arguments.append(str(tmp_path / "missing-config.yaml"))
    result = CliRunner().invoke(app, arguments)
    assert result.exit_code == 1
    assert "blocked" in result.output or "invalid" in result.output
    assert not root.exists()
