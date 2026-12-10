from __future__ import annotations

from math import log, sqrt

import numpy as np
import pytest

from arspectwin.spectra.lines import voigt_profile
from scripts.audit_ar_ii_lines import gaussian_window_fraction
from scripts.run_ar_ii_prescribed_state import PrescribedState


def test_window_fraction_matches_normalized_voigt_integral() -> None:
    fwhm_nm = 0.25
    offset_nm = -0.20412
    wavelength_nm = np.linspace(-fwhm_nm / 2.0, fwhm_nm / 2.0, 10001)
    sigma_nm = fwhm_nm / (2.0 * sqrt(2.0 * log(2.0)))
    numeric = np.trapezoid(
        voigt_profile(wavelength_nm, offset_nm, sigma_nm, 0.0), wavelength_nm,
    )
    analytic = gaussian_window_fraction(offset_nm, fwhm_nm)
    assert analytic == pytest.approx(numeric, rel=1e-8)
    assert analytic == gaussian_window_fraction(-offset_nm, fwhm_nm)


def test_prescribed_inventory_preserves_residuals_and_checks_partial_sum() -> None:
    state = PrescribedState(
        schema_version="ar-ii-prescribed-state/1",
        case_id="synthetic",
        population_origin="synthetic_assumption_only",
        source_reference="Arithmetic fixture",
        total_argon_density_m3=100.0,
        neutral_density_m3=80.0,
        ion_density_m3=19.0,
        electron_density_m3=20.0,
        line_of_sight_m=1.0,
        gaussian_sigma_nm=0.02,
        population_by_level_m3={"upper": 3.0},
    )
    assert state.inventory() == {
        "listed_ion_level_density_m3": 3.0,
        "unallocated_ion_density_m3": 16.0,
        "argon_nuclei_residual_m3": -1.0,
        "charge_number_residual_m3": -1.0,
    }
    overdrawn = state.model_copy(update={"population_by_level_m3": {"upper": 20.0}})
    with pytest.raises(ValueError, match="exceed the supplied ion density"):
        overdrawn.inventory()
