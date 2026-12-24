"""AKD-31 radiative integration conservation tests."""

from __future__ import annotations

import numpy as np

from scripts.akd31_radiative_integration import (
    analytic_line_photon_radiance,
    analytic_line_radiance,
    ideal_line_mixture_case,
    narrow_line_case,
)


def test_analytic_line_radiance_and_photon_radiance_are_consistent() -> None:
    n_upper = 1.0e16
    a_s = 2.0e7
    wavelength_m = 434.92857895810477e-9
    los_m = 0.05
    energy = analytic_line_radiance(n_upper, a_s, wavelength_m, los_m)
    photon = analytic_line_photon_radiance(n_upper, a_s, los_m)
    assert energy > 0.0
    assert photon > 0.0
    assert np.isclose(energy / photon, 6.62607015e-34 * 299792458.0 / wavelength_m, rtol=1e-14)


def test_broad_voigt_mixture_integral_reaches_1e_minus_6() -> None:
    for overlap in (False, True):
        for offset_nm in (0.0, 0.0025, 0.005):
            case = ideal_line_mixture_case(
                spacing_m=0.01e-9, offset_m=offset_nm * 1e-9, overlap=overlap,
            )
            assert case["relative_error"] <= 1.0e-6, case
            fine = ideal_line_mixture_case(
                spacing_m=0.005e-9, offset_m=offset_nm * 1e-9, overlap=overlap,
            )
            coarse = ideal_line_mixture_case(
                spacing_m=0.05e-9, offset_m=offset_nm * 1e-9, overlap=overlap,
            )
            assert fine["relative_error"] <= 1.0e-6
            assert coarse["relative_error"] >= fine["relative_error"] - 1e-14


def test_narrow_intrinsic_line_is_missed_by_coarse_grid() -> None:
    coarse = narrow_line_case(spacing_m=0.05e-9)
    assert coarse["relative_error"] > 0.5
    assert coarse["analytic_integral"] > 0.0
