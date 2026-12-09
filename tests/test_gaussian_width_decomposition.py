"""Numerical width ablation with synthetic, test-only line and constraint inputs."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_ilsf_width_constraint import _payload

from arspectwin.atomic import file_sha256
from arspectwin.infer.gaussian_width_decomposition import fit_gaussian_width_decomposition
from arspectwin.infer.ilsf_width_constraint import require_independent_ilsf_width_constraint
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)


def test_fixed_constrained_and_missing_constraint_ablation(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    base = load_general_spectrometer_config(
        root / "configs/instruments/generic_silicon_oes_ilsf_0p10nm_8192px_v0.1.0.yaml"
    ).model
    nominal = replace(
        base,
        model_id="synthetic-width-kernel-test-only",
        pixel_edges_m=np.linspace(749e-9, 751e-9, 401),
    )
    true_fwhm_m = 0.11e-9
    intrinsic_m = 2.0e-11
    true_model = replace(nominal, ilsf_fwhm_m=np.full_like(nominal.ilsf_fwhm_m, true_fwhm_m))
    centers_m = np.asarray([750e-9])
    line_radiance = np.asarray([1e-6])  # test-only synthetic signal, not atomic data
    observed = GaussianLineInstrumentOperator.from_model(
        true_model, centers_m
    ).expected_linear_counts(line_radiance, intrinsic_m)
    source_grid_m = np.linspace(749e-9, 751e-9, 1001)
    source_spectral_density = (
        line_radiance[0]
        * np.exp(-0.5 * ((source_grid_m - centers_m[0]) / intrinsic_m) ** 2)
        / (intrinsic_m * np.sqrt(2.0 * np.pi))
    )
    cpu = simulate_general_spectrometer(
        source_grid_m, source_spectral_density, true_model,
        wavelength_medium=true_model.wavelength_medium,
    ).expected_linear_counts
    dark = true_model.dark_rate_counts_s * true_model.exposure_s
    relative_l2 = np.linalg.norm(cpu - observed) / np.linalg.norm(observed - dark)
    assert relative_l2 < 1e-3  # recorded CPU-golden backend tolerance
    sigma = np.ones_like(observed)
    mask = np.abs(nominal.pixel_centers_m - 750e-9) < 0.4e-9

    common = dict(
        instrument=nominal,
        line_centers_m=centers_m,
        integrated_line_radiance_W_m2_sr=line_radiance,
        observed_counts=observed,
        standard_deviation_counts=sigma,
        fit_mask=mask,
        intrinsic_sigma_bounds_m=(1.0e-11, 4.0e-11),
        intrinsic_sigma_initial_m=(1.5e-11, 2.5e-11),
    )
    missing = fit_gaussian_width_decomposition(mode="no_constraint", **common)
    assert missing.status == "not_identifiable"
    assert missing.attempts == ()
    fixed = fit_gaussian_width_decomposition(mode="fixed_ilsf", **common)
    assert fixed.status == "recovered"
    assert fixed.intrinsic_sigma_m is not None
    assert fixed.intrinsic_sigma_m > intrinsic_m
    assert fixed.ilsf_fwhm_m == float(nominal.ilsf_fwhm_m[0])
    assert fixed.constraint_chi_square is None

    source_path = tmp_path / "source.txt"
    source_path.write_text("synthetic constraint kernel test only\n", encoding="utf-8")
    payload = _payload(nominal.model_id, file_sha256(source_path))
    payload.update(
        review_status="approved",
        license_status="reviewed",
        reviewer="unit-test-only",
        reviewed_at=datetime(2026, 9, 28, tzinfo=UTC).isoformat(),
        wavelength_min_m=749e-9,
        wavelength_max_m=751e-9,
        ilsf_fwhm_m=true_fwhm_m,
        standard_uncertainty_m=0.005e-9,
    )
    snapshot_path = tmp_path / "synthetic-constraint.yaml"
    snapshot_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    constraint = require_independent_ilsf_width_constraint(
        snapshot_path, source_path, nominal, centers_m
    )
    constrained = fit_gaussian_width_decomposition(
        mode="independent_constraint",
        constraint=constraint,
        ilsf_fwhm_bounds_m=(0.08e-9, 0.14e-9),
        **common,
    )
    assert constrained.status == "recovered"
    assert constrained.intrinsic_sigma_m is not None
    assert constrained.ilsf_fwhm_m is not None
    assert abs(constrained.intrinsic_sigma_m / intrinsic_m - 1.0) < 1e-4
    assert abs(constrained.ilsf_fwhm_m / true_fwhm_m - 1.0) < 1e-4
    assert constrained.data_chi_square is not None
    assert constrained.constraint_chi_square is not None
    assert constrained.data_chi_square < 1e-7
    assert constrained.constraint_chi_square < 1e-7
    best_objective = min(
        attempt.objective
        for attempt in constrained.attempts
        if attempt.objective is not None and attempt.status.value == "success"
    )
    assert np.isclose(
        best_objective,
        constrained.data_chi_square + constrained.constraint_chi_square,
        rtol=1e-7,
        atol=1e-9,
    )
    assert len(constrained.attempts) == 2
    source_path.write_text("modified test-only source\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        fit_gaussian_width_decomposition(
            mode="independent_constraint",
            constraint=constraint,
            ilsf_fwhm_bounds_m=(0.08e-9, 0.14e-9),
            **common,
        )
