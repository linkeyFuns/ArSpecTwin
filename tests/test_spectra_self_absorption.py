"""Unit tests for Stage A2 uniform-slab self-absorption and optical depth."""

from __future__ import annotations

import math

import numpy as np
import pytest

from arspectwin.schemas import AtomicLevel, Transition, WavelengthKind, WavelengthMedium
from arspectwin.spectra.broadening import thermal_doppler_sigma_m
from arspectwin.spectra.lines import voigt_profile
from arspectwin.spectra.self_absorption import (
    apply_ar_i_4s_density_override,
    boltzmann_level_densities,
    compute_uniform_slab_self_absorption,
)


def _sample_811_setup() -> tuple[Transition, dict[str, AtomicLevel]]:
    lower = AtomicLevel(
        level_id="ar-i-1s5",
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
        level_id="ar-i-2p9",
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


def test_self_absorption_optically_thin_limit_preserves_spectrum() -> None:
    tr, levels = _sample_811_setup()
    center_m = tr.wavelength_nm * 1e-9
    sigma_m = float(thermal_doppler_sigma_m(np.array([center_m]), 400.0)[0])
    wl = np.linspace(center_m - 20.0 * sigma_m, center_m + 20.0 * sigma_m, 401)
    thin = 1.0e-3 * voigt_profile(wl, center_m, sigma_m, 0.0)

    res = compute_uniform_slab_self_absorption(
        wl,
        thin,
        (tr,),
        levels,
        lower_level_densities_m3={"ar-i-1s5": 0.0},
        upper_level_densities_m3={"ar-i-2p9": 1e12},
        gaussian_sigma_m=np.array([sigma_m]),
        lorentz_hwhm_m=np.array([0.0]),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
    )
    assert res.max_line_center_optical_depth == 0.0
    assert res.optically_thick_line_count == 0
    assert np.allclose(res.transfer.emergent_spectral_radiance, thin, rtol=1e-12)
    assert math.isclose(res.total_transmission_ratio, 1.0, rel_tol=1e-12)


def test_self_absorption_magnetron_4s_metastable_attenuates_811_line() -> None:
    tr, levels = _sample_811_setup()
    center_m = tr.wavelength_nm * 1e-9
    sigma_m = float(thermal_doppler_sigma_m(np.array([center_m]), 400.0)[0])
    wl = np.linspace(center_m - 20.0 * sigma_m, center_m + 20.0 * sigma_m, 801)
    thin = 1.0e-2 * voigt_profile(wl, center_m, sigma_m, 0.0)

    # n(1s5) = 1e17 m^-3, L = 0.05 m -> tau_0 ~ 6.8 (strong magnetron self-absorption)
    res = compute_uniform_slab_self_absorption(
        wl,
        thin,
        (tr,),
        levels,
        lower_level_densities_m3={"ar-i-1s5": 1.0e17},
        upper_level_densities_m3={"ar-i-2p9": 1.0e14},
        gaussian_sigma_m=np.array([sigma_m]),
        lorentz_hwhm_m=np.array([0.0]),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
    )
    assert 5.0 < res.max_line_center_optical_depth < 9.0
    assert res.optically_thick_line_count == 1
    assert 0.1 < res.total_transmission_ratio < 0.6
    # Emergent spectral density must never exceed thin emission at any wavelength.
    assert np.all(res.transfer.emergent_spectral_radiance <= thin + 1e-18)


def test_self_absorption_clamps_inverted_transition_with_counter() -> None:
    tr, levels = _sample_811_setup()
    center_m = tr.wavelength_nm * 1e-9
    sigma_m = 1.0e-12
    wl = np.linspace(center_m - 10.0 * sigma_m, center_m + 10.0 * sigma_m, 101)
    thin = 1.0e-3 * voigt_profile(wl, center_m, sigma_m, 0.0)

    # Population inversion: n_u / g_u > n_l / g_l
    res = compute_uniform_slab_self_absorption(
        wl,
        thin,
        (tr,),
        levels,
        lower_level_densities_m3={"ar-i-1s5": 1.0e14},
        upper_level_densities_m3={"ar-i-2p9": 1.0e15},
        gaussian_sigma_m=np.array([sigma_m]),
        lorentz_hwhm_m=np.array([0.0]),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
    )
    assert res.inverted_line_count == 1
    assert res.max_line_center_optical_depth == 0.0
    assert np.allclose(res.transfer.emergent_spectral_radiance, thin, rtol=1e-12)


def test_self_absorption_rejects_transition_medium_mismatch() -> None:
    tr, levels = _sample_811_setup()
    center_m = tr.wavelength_nm * 1e-9
    sigma_m = 1.0e-12
    wl = np.linspace(center_m - 10.0 * sigma_m, center_m + 10.0 * sigma_m, 101)
    thin = 1.0e-3 * voigt_profile(wl, center_m, sigma_m, 0.0)

    with pytest.raises(ValueError, match="transition and self-absorption wavelength media differ"):
        compute_uniform_slab_self_absorption(
            wl,
            thin,
            (tr,),
            levels,
            lower_level_densities_m3={"ar-i-1s5": 1.0e14},
            upper_level_densities_m3={"ar-i-2p9": 1.0e12},
            gaussian_sigma_m=np.array([sigma_m]),
            lorentz_hwhm_m=np.array([0.0]),
            line_of_sight_m=0.05,
            wavelength_medium=WavelengthMedium.VACUUM,
        )


def test_self_absorption_requires_explicit_wavelength_medium() -> None:
    tr, levels = _sample_811_setup()
    center_m = tr.wavelength_nm * 1e-9
    sigma_m = 1.0e-12
    wl = np.linspace(center_m - 10.0 * sigma_m, center_m + 10.0 * sigma_m, 101)
    thin = 1.0e-3 * voigt_profile(wl, center_m, sigma_m, 0.0)

    with pytest.raises(TypeError, match="wavelength_medium"):
        compute_uniform_slab_self_absorption(
            wl,
            thin,
            (tr,),
            levels,
            lower_level_densities_m3={"ar-i-1s5": 0.0},
            upper_level_densities_m3={"ar-i-2p9": 1.0e12},
            gaussian_sigma_m=np.array([sigma_m]),
            lorentz_hwhm_m=np.array([0.0]),
            line_of_sight_m=0.05,
        )


def test_boltzmann_and_4s_override_helpers() -> None:
    _, levels = _sample_811_setup()
    dens = boltzmann_level_densities(
        tuple(levels.values()),
        species_density_m3=1.0e20,
        excitation_temperature_eV=1.0,
        partition_function=1.0,
    )
    assert dens["ar-i-1s5"] > dens["ar-i-2p9"] > 0.0
    overridden = apply_ar_i_4s_density_override(dens, levels, total_4s_density_m3=2.0e17)
    assert math.isclose(overridden["ar-i-1s5"], 2.0e17, rel_tol=1e-12)
    assert math.isclose(overridden["ar-i-2p9"], dens["ar-i-2p9"], rel_tol=1e-12)
    with pytest.raises(ValueError, match="total_4s_density_m3"):
        apply_ar_i_4s_density_override(dens, levels, total_4s_density_m3=-1.0)
