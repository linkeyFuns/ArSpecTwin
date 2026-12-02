"""Gaussian width decomposition is identifiable only with an external constraint."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np

from arspectwin.infer.m1_ilsf_width_identifiability import (
    _equivalent_intrinsic_sigma_m,
    _equivalent_status,
)
from arspectwin.instrument import GaussianLineInstrumentOperator, load_general_spectrometer_config


def test_equivalent_intrinsic_width_explains_previous_boundaries() -> None:
    nominal_fwhm_m = 0.10e-9
    lower_m = 1.5e-11
    upper_m = 2.5e-11
    widths_m = (1.8e-11, 2.0e-11, 2.2e-11)
    assert [
        _equivalent_status(
            _equivalent_intrinsic_sigma_m(width, 0.09e-9, nominal_fwhm_m),
            lower_m,
            upper_m,
        )
        for width in widths_m
    ] == ["no_real_solution", "below_lower_bound", "below_lower_bound"]
    assert [
        _equivalent_status(
            _equivalent_intrinsic_sigma_m(width, 0.11e-9, nominal_fwhm_m),
            lower_m,
            upper_m,
        )
        for width in widths_m
    ] == ["above_upper_bound"] * 3


def test_gaussian_line_counts_are_invariant_under_width_exchange() -> None:
    root = Path(__file__).resolve().parents[1]
    model = load_general_spectrometer_config(
        root / "configs/instruments/generic_silicon_oes_ilsf_0p10nm_8192px_v0.1.0.yaml"
    ).model
    truth = replace(model, ilsf_fwhm_m=np.full_like(model.ilsf_fwhm_m, 0.11e-9))
    equivalent = _equivalent_intrinsic_sigma_m(2.0e-11, 0.11e-9, 0.10e-9)
    assert equivalent is not None
    centers = np.asarray([750e-9], dtype=np.float64)
    radiance = np.asarray([1.0], dtype=np.float64)  # synthetic unit test signal, not data
    truth_counts = GaussianLineInstrumentOperator.from_model(truth, centers).expected_linear_counts(
        radiance, 2.0e-11
    )
    nominal_counts = GaussianLineInstrumentOperator.from_model(
        model, centers
    ).expected_linear_counts(radiance, equivalent)
    np.testing.assert_allclose(truth_counts, nominal_counts, rtol=0.0, atol=1e-8)
