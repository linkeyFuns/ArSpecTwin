"""Geometry-only background selection and paired saved-spectrum comparisons."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.infer import m1_background_pixels as study
from arspectwin.infer.m1_background_pixels import (
    select_background_pixel_mask,
    summarize_background_pixel_pairs,
)
from arspectwin.infer.m1_joint_response_background import (
    decode_joint_parameters,
    encode_joint_parameters,
    fit_joint_shape_observation,
)
from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.instrument.affine_response_lines import AffineResponseGaussianLineOperator


def test_geometry_selection_keeps_entire_pixels_away_from_lines() -> None:
    edges = np.linspace(650e-9, 950e-9, 101)
    line_mask = np.zeros(100, dtype=bool)
    line_mask[30:35] = True
    bad = (0, 99)
    result = select_background_pixel_mask(
        edges,
        line_mask,
        [750e-9, 810e-9],
        wavelength_bounds_m=(660e-9, 940e-9),
        line_clearance_m=5e-9,
        detector_edge_margin_m=3e-9,
        background_pixel_count=20,
        bad_pixel_indices=bad,
        enabled=True,
    )
    assert np.count_nonzero(result) == 20
    assert not np.any(result & line_mask)
    assert not result[list(bad)].any()
    chosen = np.flatnonzero(result)
    assert np.all(edges[chosen] >= 660e-9)
    assert np.all(edges[chosen + 1] <= 940e-9)
    for center in (750e-9, 810e-9):
        assert np.all((edges[chosen + 1] <= center - 5e-9) | (edges[chosen] >= center + 5e-9))
    # Geometry only: no observed counts, noise or truth labels enter this API.
    disabled = select_background_pixel_mask(
        edges,
        line_mask,
        [750e-9, 810e-9],
        wavelength_bounds_m=(660e-9, 940e-9),
        line_clearance_m=5e-9,
        detector_edge_margin_m=3e-9,
        background_pixel_count=20,
        bad_pixel_indices=bad,
        enabled=False,
    )
    assert not disabled.any()


def test_geometry_rejects_insufficient_candidates_instead_of_shrinking() -> None:
    with pytest.raises(ValueError, match="candidate"):
        select_background_pixel_mask(
            np.linspace(650e-9, 660e-9, 11),
            np.ones(10, dtype=bool),
            [655e-9],
            wavelength_bounds_m=(650e-9, 660e-9),
            line_clearance_m=1e-9,
            detector_edge_margin_m=0.0,
            background_pixel_count=3,
            enabled=True,
        )


def test_selected_line_operator_is_exact_full_pixel_slice() -> None:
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
    operator = AffineResponseGaussianLineOperator.from_model(model, [555.01e-9])
    indices = np.array([0, 40, 49, 50, 99])
    full = operator.expected_linear_counts([1e-7], 2e-11)
    selected = operator.expected_linear_counts([1e-7], 2e-11, pixel_indices=indices)
    np.testing.assert_allclose(selected, full[indices], rtol=1e-12, atol=1e-12)
    with pytest.raises(ValueError, match="indices"):
        operator.expected_linear_counts([1e-7], 2e-11, pixel_indices=[100])
    with pytest.raises(ValueError, match="indices"):
        operator.expected_linear_counts([1e-7], 2e-11, pixel_indices=[1.5])


def test_summary_preserves_failed_pairs_and_does_not_compare_raw_chi_square() -> None:
    # Software fixtures, not plasma measurements.
    baseline = [
        dict(
            sample_index=0,
            noise_mode="shot_read",
            status="boundary_limited",
            estimated_physical=[1] * 6,
            relative_error_first_four=[0.2, 0, 0, 0],
            absolute_shape_error_fraction=[0.1, 0.2],
        ),
        dict(
            sample_index=1,
            noise_mode="shot_read",
            status="fit_failed",
            estimated_physical=None,
            relative_error_first_four=None,
            absolute_shape_error_fraction=None,
        ),
    ]
    extended = [
        dict(
            sample_index=0,
            noise_mode="shot_read",
            status="converged",
            estimated_physical=[1] * 6,
            relative_error_first_four=[0.1, 0, 0, 0],
            absolute_shape_error_fraction=[0.05, 0.15],
        ),
        dict(
            sample_index=1,
            noise_mode="shot_read",
            status="fit_failed",
            estimated_physical=None,
            relative_error_first_four=None,
            absolute_shape_error_fraction=None,
        ),
    ]
    summary = summarize_background_pixel_pairs(baseline, extended)
    assert summary["noisy_pair_count"] == 2
    assert summary["both_have_estimate_count"] == 1
    assert summary["baseline_boundary_count"] == 1
    assert summary["extended_boundary_count"] == 0
    assert summary["median_absolute_temperature_relative_error_baseline"] == 0.2
    assert summary["median_absolute_temperature_relative_error_extended"] == 0.1
    assert "chi_square_improvement" not in summary
    with pytest.raises(ValueError, match="pair"):
        summarize_background_pixel_pairs(baseline, extended[:1])


@pytest.mark.parametrize("enabled", [True, False])
def test_software_artifact_roundtrip_reuses_observations_and_never_refits_on_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,
) -> None:
    # Algebraic fixture only: no atomic/experimental data or physical accuracy claim.
    config_path = tmp_path / "config.yaml"
    config_path.write_text("software_fixture: true\n", encoding="utf-8")
    source_root = tmp_path / "source"
    source_root.mkdir()
    (source_root / study.SOURCE_MANIFEST_NAME).write_text("fixture", encoding="utf-8")
    (source_root / study.SOURCE_ARRAYS_NAME).write_bytes(b"fixture")
    config = study.M1BackgroundPixelsConfig(
        schema_version="1.0.0",
        study_id="software-only-fixture",
        source_joint_directory=source_root,
        background_pixels_enabled=enabled,
        background_wavelength_bounds_m=(650e-9, 950e-9),
        line_clearance_m=2e-9,
        detector_edge_margin_m=1e-9,
        background_pixel_count=2,
    )
    truth = [1.5, 10.0, 2.0, 3.0, -0.1, 0.4]
    lower = [1.0, 5.0, 1.0, 1.0, -0.3, -0.6]
    upper = [2.0, 20.0, 3.0, 5.0, 0.3, 0.6]

    def full_forward(encoded: np.ndarray) -> np.ndarray:
        values = decode_joint_parameters(encoded)
        return (
            20
            + np.r_[
                values,
                values[0] + values[1],
                values[4] + values[5],
                values[3] * values[4] * values[5],
            ]
        )

    expected = full_forward(encode_joint_parameters(truth))
    line_mask = np.array([True] * 7 + [False] * 2)
    background_mask = ~line_mask if enabled else np.zeros(9, dtype=bool)
    indices = np.flatnonzero(line_mask | background_mask)
    baseline = []
    for si, mode in enumerate(("off", "shot_read")):
        result = fit_joint_shape_observation(
            expected[:7],
            np.ones(7),
            lambda x: full_forward(x)[:7],
            lower,
            upper,
            [truth],
            arm="joint_shapes",
            fixed_shapes=(0.0, 0.2),
            full_well_counts=1e9,
        )
        row = result["row"]
        estimate = np.asarray(row["estimated_physical"])
        row.update(
            sample_index=si,
            case_id="fixture",
            noise_mode=mode,
            relative_error_first_four=((estimate[:4] - truth[:4]) / truth[:4]).tolist(),
            absolute_shape_error_fraction=np.abs(estimate[4:] - truth[4:]).tolist(),
        )
        baseline.append(row)
    original = dict(
        fit_rows=baseline,
        lower_physical=lower,
        upper_physical=upper,
        initial_physical=[truth],
        config=dict(fixed_shapes=[0.0, 0.2], relative_solution_tolerance=0.1),
        case_records=[dict(case_id="fixture", status="ready", truth_physical=truth)],
        sample_records=[dict(case_index=0), dict(case_index=0)],
    )
    saved = dict(
        pixel_centers_m=np.linspace(650e-9, 950e-9, 9),
        fit_mask=line_mask,
        cpu_expected_counts=expected[None, :],
        fast_truth_counts=expected[None, :],
        sampled_counts=np.stack([expected, expected]),
        sigma_counts=np.ones((2, 9)),
    )
    geometry = dict(
        config=config,
        root=source_root,
        indices=indices,
        background_mask=background_mask,
        selected_mask=line_mask | background_mask,
        forward=lambda x: full_forward(x)[indices],
    )
    source = SimpleNamespace(
        model=SimpleNamespace(dark_rate_counts_s=0.0, exposure_s=1.0, full_well_counts=1e9)
    )
    monkeypatch.setattr(study, "_load_inputs", lambda _: (source, original, saved, geometry))

    def forbidden_fit(*args: object, **kwargs: object) -> None:
        pytest.fail("optimizer must not run in disabled mode or validation")

    if not enabled:
        monkeypatch.setattr(study, "fit_joint_shape_observation", forbidden_fit)
    built = study.build_m1_background_pixels(config_path)
    assert np.array_equal(built.arrays["sampled_counts"], saved["sampled_counts"])
    assert len(built.payload["fit_attempts"]) == (2 if enabled else 0)
    written = study.write_m1_background_pixels(built, tmp_path / "output")
    monkeypatch.setattr(study, "fit_joint_shape_observation", forbidden_fit)
    study.validate_m1_background_pixels(written.directory)
    with pytest.raises(FileExistsError, match="overwrite"):
        study.write_m1_background_pixels(built, written.directory)
    # Rehashed but semantically false error must fail source/prediction replay.
    manifest_path = written.directory / study.MANIFEST_NAME
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload.pop("content_sha256")
    payload["extended_rows"][0]["relative_error_first_four"][0] = 0.5
    payload["content_sha256"] = "sha256:" + hashlib.sha256(study._canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="truth error"):
        study.validate_m1_background_pixels(written.directory)


@pytest.mark.parametrize("command", ["fit-m1-background-pixels", "validate-m1-background-pixels"])
def test_background_pixels_cli_missing_input(tmp_path: Path, command: str) -> None:
    from typer.testing import CliRunner

    from arspectwin.cli import app

    root = tmp_path / "missing-artifact"
    arguments = ["simulate", command, str(root)]
    if command == "fit-m1-background-pixels":
        arguments.append(str(tmp_path / "missing.yaml"))
    result = CliRunner().invoke(app, arguments)
    assert result.exit_code == 1
    assert "blocked" in result.output or "invalid" in result.output
    assert not root.exists()
