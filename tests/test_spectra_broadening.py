"""Unit tests for Stage A1 physical line-broadening models (Ar I & Ar II)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from arspectwin.schemas import AtomicLevel, Transition, WavelengthKind, WavelengthMedium
from arspectwin.spectra.broadening import (
    compute_physical_broadening,
    effective_principal_quantum_number,
    natural_lorentz_hwhm_m,
    parse_outer_orbital_l,
    stark_lorentz_hwhm_m,
    thermal_doppler_sigma_m,
    van_der_waals_lorentz_hwhm_m,
)


def _sample_ar_i_transition() -> tuple[Transition, dict[str, AtomicLevel]]:
    lower = AtomicLevel(
        level_id="ar-i-4s",
        species="Ar I",
        display_name="3p5.4s",
        energy_eV=11.548354,
        degeneracy=5,
        source_id="src-test",
        configuration="3s2.3p5.(2P*<3/2>).4s",
        term="2[3/2]*",
        j_value="2",
    )
    upper = AtomicLevel(
        level_id="ar-i-4p",
        species="Ar I",
        display_name="3p5.4p",
        energy_eV=13.075715,
        degeneracy=7,
        source_id="src-test",
        configuration="3s2.3p5.(2P*<3/2>).4p",
        term="2[5/2]",
        j_value="3",
    )
    tr = Transition(
        transition_id="ar-i-811",
        upper_level_id=upper.level_id,
        lower_level_id=lower.level_id,
        wavelength_nm=811.5311,
        wavelength_medium=WavelengthMedium.AIR,
        wavelength_kind=WavelengthKind.OBSERVED,
        observed_wavelength_nm=811.5311,
        einstein_a_s=3.31e7,
        source_id="src-test",
    )
    return tr, {lower.level_id: lower, upper.level_id: upper}


def test_doppler_broadening_scales_with_sqrt_temperature_and_wavelength() -> None:
    wl = np.array([400.0e-9, 800.0e-9])
    s400 = thermal_doppler_sigma_m(wl, 400.0)
    s1600 = thermal_doppler_sigma_m(wl, 1600.0)
    assert np.allclose(s1600 / s400, 2.0, rtol=1e-12)
    assert math.isclose(float(s400[1] / s400[0]), 2.0, rel_tol=1e-12)
    # 811.53 nm at 400 K should be ~0.78 pm Gaussian sigma.
    s811 = float(thermal_doppler_sigma_m(np.array([811.5311e-9]), 400.0)[0]) * 1e12
    assert 0.70 < s811 < 0.85


def test_natural_broadening_matches_radiative_formula() -> None:
    gamma = float(natural_lorentz_hwhm_m(np.array([811.5311e-9]), np.array([3.31e7]))[0]) * 1e12
    # lambda^2 * A / (4*pi*c) ~ 0.00579 pm
    assert 0.0050 < gamma < 0.0065


def test_van_der_waals_broadening_linearity_and_order_of_magnitude() -> None:
    wl = np.array([811.5311e-9])
    eu = np.array([13.075715])
    el = np.array([11.548354])
    lu = np.array([1])
    ll = np.array([0])
    # Low-pressure magnetron (1e20 m^-3) vs atmospheric (2.4e25 m^-3)
    g_low = float(
        van_der_waals_lorentz_hwhm_m(
            wl, eu, el, lu, ll, neutral_argon_density_m3=1.0e20, gas_temperature_K=400.0
        )[0]
    )
    g_atm = float(
        van_der_waals_lorentz_hwhm_m(
            wl, eu, el, lu, ll, neutral_argon_density_m3=2.4e25, gas_temperature_K=400.0
        )[0]
    )
    assert math.isclose(g_atm / g_low, 2.4e5, rel_tol=1e-12)
    # Atmospheric Ar I 811.5 nm vdW HWHM should be O(1-20 pm).
    assert 1.0 < g_atm * 1e12 < 30.0
    # Zero density -> zero vdW broadening.
    g_zero = float(
        van_der_waals_lorentz_hwhm_m(
            wl, eu, el, lu, ll, neutral_argon_density_m3=0.0, gas_temperature_K=400.0
        )[0]
    )
    assert g_zero == 0.0


def test_stark_broadening_scales_linearly_with_ne_and_handles_ar_i_and_ar_ii() -> None:
    wl = np.array([811.5311e-9])
    eu_i = np.array([13.075715])
    g1 = float(
        stark_lorentz_hwhm_m(wl, eu_i, electron_density_m3=1e18, electron_temperature_eV=1.0)[0]
    )
    g2 = float(
        stark_lorentz_hwhm_m(wl, eu_i, electron_density_m3=1e20, electron_temperature_eV=1.0)[0]
    )
    assert math.isclose(g2 / g1, 100.0, rel_tol=1e-12)
    # Ar II 434.8 nm upper level ~19.49 eV
    g_ii = float(
        stark_lorentz_hwhm_m(
            np.array([434.806e-9]),
            np.array([19.4945]),
            electron_density_m3=1e22,
            electron_temperature_eV=2.0,
            species="Ar II",
        )[0]
    )
    assert g_ii > 0.0
    assert effective_principal_quantum_number(19.4945, species="Ar II") > 2.0


def test_compute_physical_broadening_sums_all_lorentz_components() -> None:
    tr, levels = _sample_ar_i_transition()
    bd = compute_physical_broadening(
        (tr,),
        levels,
        wavelength_medium=WavelengthMedium.AIR,
        species="Ar I",
        gas_temperature_K=600.0,
        neutral_argon_density_m3=5.0e19,
        electron_density_m3=1.0e19,
        electron_temperature_eV=2.0,
        extra_lorentz_hwhm_m=1.0e-12,
    )
    expected_total = (
        bd.natural_hwhm_m + bd.van_der_waals_hwhm_m + bd.stark_hwhm_m + bd.manual_lorentz_hwhm_m
    )
    assert np.allclose(bd.total_lorentz_hwhm_m, expected_total, rtol=1e-12)
    assert bd.wavelength_medium is WavelengthMedium.AIR
    assert bd.stark_model_tag == "semi_empirical_scaling"
    assert parse_outer_orbital_l("3s2.3p5.(2P*<3/2>).4d") == 2


def test_compute_physical_broadening_requires_matching_wavelength_medium() -> None:
    tr_air, levels = _sample_ar_i_transition()
    tr_vac = tr_air.model_copy(
        update={
            "transition_id": "ar-i-811-vac",
            "wavelength_medium": WavelengthMedium.VACUUM,
        }
    )
    with pytest.raises(TypeError, match="wavelength_medium"):
        compute_physical_broadening(  # type: ignore[call-arg]
            (tr_air,),
            levels,
            species="Ar I",
            gas_temperature_K=600.0,
            neutral_argon_density_m3=5.0e19,
            electron_density_m3=1.0e19,
            electron_temperature_eV=2.0,
        )
    with pytest.raises(ValueError, match="one wavelength-medium convention"):
        compute_physical_broadening(
            (tr_air, tr_vac),
            levels,
            wavelength_medium=WavelengthMedium.AIR,
            species="Ar I",
            gas_temperature_K=600.0,
            neutral_argon_density_m3=5.0e19,
            electron_density_m3=1.0e19,
            electron_temperature_eV=2.0,
        )
    with pytest.raises(ValueError, match="wavelength media differ"):
        compute_physical_broadening(
            (tr_air,),
            levels,
            wavelength_medium=WavelengthMedium.VACUUM,
            species="Ar I",
            gas_temperature_K=600.0,
            neutral_argon_density_m3=5.0e19,
            electron_density_m3=1.0e19,
            electron_temperature_eV=2.0,
        )


def test_broadening_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="gas_temperature_K"):
        thermal_doppler_sigma_m(np.array([800e-9]), 0.0)
    with pytest.raises(ValueError, match="electron_density_m3"):
        stark_lorentz_hwhm_m(
            np.array([800e-9]),
            np.array([13.0]),
            electron_density_m3=-1.0,
            electron_temperature_eV=1.0,
        )
    with pytest.raises(ValueError, match="unsupported argon species"):
        effective_principal_quantum_number(13.0, species="Ar III")
