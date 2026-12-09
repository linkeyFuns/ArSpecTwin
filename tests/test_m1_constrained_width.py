"""Synthetic M1 line-strength, continuum and width joint-fit ablation."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_ilsf_width_constraint import _payload
from test_simulation_preview import _inputs

from arspectwin.atomic import file_sha256, load_atomic_snapshot
from arspectwin.infer.ilsf_width_constraint import require_independent_ilsf_width_constraint
from arspectwin.infer.m1_constrained_width import fit_m1_constrained_width
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.schemas import AtomicSnapshot
from arspectwin.spectra import atomic_m1_line_radiance


def test_m1_joint_width_source_ablation(tmp_path: Path) -> None:
    _, atomic_path, _, instrument_path = _inputs(tmp_path)
    original = load_atomic_snapshot(atomic_path).snapshot
    second_level = original.levels[1].model_copy(
        update={"level_id": "upper-second", "display_name": "upper second", "energy_eV": 3.0}
    )
    second_line = original.transitions[0].model_copy(
        update={
            "transition_id": "synthetic-668-line-test-only",
            "upper_level_id": "upper-second",
            "wavelength_nm": 668.0,
            "observed_wavelength_nm": 668.0,
        }
    )
    snapshot = AtomicSnapshot.model_validate(
        original.model_dump(mode="python")
        | {
            "levels": (*original.levels, second_level),
            "transitions": (*original.transitions, second_line),
        }
    )
    transitions = snapshot.transitions
    base = load_general_spectrometer_config(instrument_path).model
    nominal = replace(
        base,
        pixel_edges_m=np.linspace(base.pixel_edges_m[0], base.pixel_edges_m[-1], 601),
    )
    truth_fwhm_m = 0.55e-9
    truth_intrinsic_m = 0.05e-9
    truth = replace(
        nominal, ilsf_fwhm_m=np.full_like(nominal.ilsf_fwhm_m, truth_fwhm_m)
    )
    centers_m = np.asarray([item.wavelength_nm * 1e-9 for item in transitions])
    truth_lines = atomic_m1_line_radiance(
        snapshot,
        transitions,
        excitation_temperature_eV=1.0,
        total_upper_column_density_m2=1e7,
    )
    line_counts = GaussianLineInstrumentOperator.from_model(
        truth, centers_m
    ).expected_linear_counts(
        truth_lines.integrated_line_radiance_W_m2_sr, truth_intrinsic_m
    )
    source_grid_m = np.linspace(nominal.pixel_edges_m[0], nominal.pixel_edges_m[-1], 3001)
    flat_source = np.ones_like(source_grid_m)

    def unit(model):  # type: ignore[no-untyped-def]
        return simulate_general_spectrometer(
            source_grid_m, flat_source, model,
            wavelength_medium=model.wavelength_medium,
        ).expected_linear_counts

    nominal_unit = unit(nominal)
    low_unit = unit(replace(nominal, ilsf_fwhm_m=np.full(2, 0.4e-9)))
    high_unit = unit(replace(nominal, ilsf_fwhm_m=np.full(2, 0.7e-9)))
    truth_unit = unit(truth)
    mask = (np.abs(nominal.pixel_centers_m - 660e-9) < 1e-9) | (
        np.abs(nominal.pixel_centers_m - 668e-9) < 1e-9
    )
    np.testing.assert_allclose(truth_unit[mask], nominal_unit[mask], rtol=1e-8, atol=0.0)
    observed = line_counts + 1000.0 * truth_unit
    full_cpu_source = 1000.0 * flat_source
    for center_m, integrated_radiance in zip(
        centers_m, truth_lines.integrated_line_radiance_W_m2_sr, strict=True
    ):
        full_cpu_source += (
            integrated_radiance
            * np.exp(-0.5 * ((source_grid_m - center_m) / truth_intrinsic_m) ** 2)
            / (truth_intrinsic_m * np.sqrt(2.0 * np.pi))
        )
    cpu_counts = simulate_general_spectrometer(
        source_grid_m, full_cpu_source, truth,
        wavelength_medium=truth.wavelength_medium,
    ).expected_linear_counts
    relative_l2 = np.linalg.norm((cpu_counts - observed)[mask]) / np.linalg.norm(
        line_counts[mask]
    )
    assert relative_l2 < 1e-3  # pre-existing CPU/fast-backend tolerance
    common = dict(
        snapshot=snapshot,
        transitions=transitions,
        instrument=nominal,
        observed_counts=observed,
        standard_deviation_counts=np.ones_like(observed),
        fit_mask=mask,
        source_background_unit_counts=nominal_unit,
        lower_bounds=(0.8, 0.5e7, 0.02e-9, 500.0),
        upper_bounds=(1.2, 1.5e7, 0.16e-9, 1500.0),
        initial_points=((0.9, 0.8e7, 0.04e-9, 800.0), (1.1, 1.2e7, 0.08e-9, 1200.0)),
    )
    missing = fit_m1_constrained_width(mode="no_constraint", **common)
    assert missing.status == "not_identifiable"
    assert missing.attempts == ()
    assert fit_m1_constrained_width(
        mode="fixed_ilsf", minimum_fit_pixels=1000, **common
    ).status == "insufficient_pixels"
    saturated = observed.copy()
    saturated[np.flatnonzero(mask)[0]] = nominal.full_well_counts
    assert fit_m1_constrained_width(
        mode="fixed_ilsf", **(common | {"observed_counts": saturated})
    ).status == "saturated_fit_pixel"
    fixed = fit_m1_constrained_width(mode="fixed_ilsf", **common)
    assert fixed.status == "recovered"
    assert fixed.estimated_physical is not None
    assert fixed.estimated_physical[2] > truth_intrinsic_m
    assert fixed.constraint_chi_square is None

    source_path = tmp_path / "synthetic-calibration-source.txt"
    source_path.write_text("synthetic M1 software test only\n", encoding="utf-8")
    payload = _payload(nominal.model_id, file_sha256(source_path))
    payload.update(
        review_status="approved",
        license_status="reviewed",
        reviewer="unit-test-only",
        reviewed_at=datetime(2026, 9, 28, tzinfo=UTC).isoformat(),
        ilsf_fwhm_m=truth_fwhm_m,
        standard_uncertainty_m=0.01e-9,
    )
    calibration_path = tmp_path / "synthetic-calibration.yaml"
    calibration_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    constraint = require_independent_ilsf_width_constraint(
        calibration_path, source_path, nominal, centers_m
    )
    constrained = fit_m1_constrained_width(
        mode="independent_constraint",
        constraint=constraint,
        ilsf_fwhm_bounds_m=(0.4e-9, 0.7e-9),
        source_unit_at_ilsf_bounds_counts=(low_unit, high_unit),
        **common,
    )
    assert constrained.status == "recovered"
    assert constrained.estimated_physical is not None
    truth_physical = np.asarray([1.0, 1e7, truth_intrinsic_m, 1000.0])
    np.testing.assert_allclose(constrained.estimated_physical, truth_physical, rtol=1e-3)
    assert constrained.ilsf_fwhm_m == pytest.approx(truth_fwhm_m, rel=1e-3)
    assert constrained.data_chi_square is not None
    assert constrained.constraint_chi_square is not None
    assert constrained.data_chi_square < 1e-6
    assert constrained.constraint_chi_square < 1e-6
    assert len(constrained.attempts) == 2

    changed_unit = high_unit.copy()
    changed_unit[mask] *= 1.01
    with pytest.raises(ValueError, match="ILSF-dependent source template"):
        fit_m1_constrained_width(
            mode="independent_constraint",
            constraint=constraint,
            ilsf_fwhm_bounds_m=(0.4e-9, 0.7e-9),
            source_unit_at_ilsf_bounds_counts=(low_unit, changed_unit),
            **common,
        )
