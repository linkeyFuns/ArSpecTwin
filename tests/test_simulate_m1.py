from __future__ import annotations

import numpy as np

from arspectwin.simulate import simulate_m1_observation


def _arguments() -> dict[str, object]:
    wavelength = np.linspace(699e-9, 703e-9, 4001)
    return {
        "wavelength_m": wavelength,
        "line_centers_m": np.array([700e-9, 702e-9]),
        "upper_energy_eV": np.array([1.0, 2.0]),
        "upper_degeneracy": np.array([1.0, 3.0]),
        "einstein_a_s": np.array([1e6, 2e6]),
        "total_upper_column_density_m2": 1e10,
        "excitation_temperature_eV": 1.5,
        "gaussian_sigma_m": np.array([0.01e-9, 0.01e-9]),
        "lorentz_hwhm_m": np.array([0.002e-9, 0.002e-9]),
        "ilsf_sigma_m": 0.03e-9,
        "response_wavelength_m": np.array([699e-9, 703e-9]),
        "response": np.array([0.8, 1.0]),
        "exposure_s": 0.1,
        "conversion_counts_m2_sr_per_joule": 1e12,
        "dark_rate_counts_s": 2.0,
        "read_noise_std_counts": 1.0,
        "full_well_counts": 1e9,
    }


def test_deterministic_m1_chain_returns_traceable_intermediates() -> None:
    result = simulate_m1_observation(**_arguments())
    np.testing.assert_allclose(result.upper_relative_population.sum(), 1.0)
    assert np.all(result.integrated_line_radiance > 0.0)
    np.testing.assert_array_equal(result.observation.counts, result.expected_counts)
    assert not np.any(result.observation.saturated_mask)


def test_stochastic_m1_chain_is_reproducible() -> None:
    arguments = _arguments()
    first = simulate_m1_observation(**arguments, rng=np.random.default_rng(7))
    second = simulate_m1_observation(**arguments, rng=np.random.default_rng(7))
    np.testing.assert_array_equal(first.observation.counts, second.observation.counts)
