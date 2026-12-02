"""Independent photon-energy and scale checks on the real profile/instrument path."""

from importlib import import_module

import numpy as np
import pytest
from test_reduced_cr import _atomic_snapshot

from arspectwin.schemas import WavelengthMedium


def module():
    return import_module("arspectwin.simulate.m2_population_spectrum")


def settings(**changes):
    payload = dict(
        schema_version="1.0.0",
        simulation_assumption_only=True,
        ground_state_id="ground",
        total_argon_density_m3=1e12,
        line_of_sight_m=0.1,
        gaussian_sigma_nm=0.02,
        lorentz_hwhm_nm=0.0,
        source_min_nm=998.0,
        source_max_nm=1002.0,
        source_step_nm=0.002,
        max_relative_line_integral_error=1e-5,
        instrument=dict(
            schema_version="1.0.0",
            model_id="synthetic-only",
            simulation_assumption_only=True,
            wavelength_medium="vacuum",
            wavelength_min_nm=998.0,
            wavelength_max_nm=1002.0,
            pixel_count=64,
            ilsf_wavelength_nm=[998.0, 1002.0],
            ilsf_fwhm_nm=[0.1, 0.1],
            ilsf_lorentz_fraction=[0.0, 0.0],
            response_wavelength_nm=[998.0, 1002.0],
            relative_response=[1.0, 1.0],
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=1e8,
            dark_rate_counts_s=0.0,
            read_noise_std_counts=3.0,
            full_well_counts=65535.0,
            adc_bits=16,
            nonlinearity_curvature=0.0,
            bad_pixel_indices=[],
            curve_out_of_bounds_policy="error",
        ),
    )
    payload.update(changes)
    return module().PopulationSpectrumRequest.model_validate(payload)


def simulate(request=None, **changes):
    arguments = dict(
        snapshot=_atomic_snapshot(),
        state_ids=("ground", "4s", "4p"),
        population_fraction=np.array([0.7, 0.2, 0.1]),
        request=request or settings(),
    )
    arguments.update(changes)
    return module().simulate_population_spectrum(**arguments)


def test_radiance_uses_atomic_gap_not_profile_coordinate_as_photon_energy():
    result = simulate()
    # The synthetic line center1000nm is intentionally not hc/(1eV).
    expected = 1e12 * 0.1 * 0.1 * 4.0 * 1.602176634e-19 / (4 * np.pi)
    assert result.integrated_line_radiance_W_m2_sr[0] == pytest.approx(expected, rel=1e-14)
    assert result.photon_energy_J[0] == pytest.approx(1.602176634e-19)
    assert np.trapezoid(
        result.source_spectral_density_W_m2_sr_m, result.source_wavelength_m
    ) == pytest.approx(expected, rel=1e-10)
    assert result.diagnostics["relative_line_integral_error"] < 1e-10
    assert (
        result.observation.spectral_throughput_audit.detector_band_spectral_integral_W_m2_sr
        == pytest.approx(expected, rel=1e-8)
    )


def test_total_density_and_path_length_scale_radiances_and_signal_once():
    base = simulate()
    scaled = simulate(settings(total_argon_density_m3=2e12, line_of_sight_m=0.3))
    assert np.allclose(
        scaled.integrated_line_radiance_W_m2_sr,
        6 * base.integrated_line_radiance_W_m2_sr,
        rtol=1e-13,
    )
    assert np.allclose(
        scaled.observation.expected_linear_counts,
        6 * base.observation.expected_linear_counts,
        rtol=1e-12,
    )


def test_no_rng_path_is_repeatable_and_keeps_adc_distinct_from_mean():
    a, b = simulate(), simulate()
    assert np.array_equal(
        a.observation.expected_linear_counts, b.observation.expected_linear_counts
    )
    assert np.array_equal(a.observation.counts, b.observation.counts)
    assert not np.array_equal(a.observation.counts, a.observation.expected_linear_counts)
    assert a.diagnostics["random_noise_draws"] == 0


def test_zero_excited_population_keeps_valid_zero_signal():
    result = simulate(population_fraction=np.array([1.0, 0.0, 0.0]))
    assert np.all(result.source_spectral_density_W_m2_sr_m == 0)
    assert result.diagnostics["relative_line_integral_error"] == 0


@pytest.mark.parametrize(
    "fractions", [[0.5, 0.2, 0.1], [0.8, 0.3, -0.1], [float("nan"), 0.2, 0.1], [0.7, 0.3]]
)
def test_invalid_fractions_are_not_renormalized_or_filled(fractions):
    with pytest.raises(ValueError):
        simulate(population_fraction=np.array(fractions))


@pytest.mark.parametrize(
    "ids", [("ground", "4s", "4s"), ("ground", "4s", "unknown"), ("other-ground", "4s", "4p")]
)
def test_state_identity_must_exactly_cover_bound_inventory(ids):
    with pytest.raises(ValueError):
        simulate(state_ids=ids)


def test_air_vacuum_mismatch_rejected_before_instrument_forward():
    request = settings()
    request = request.model_copy(
        update={
            "instrument": request.instrument.model_copy(
                update={"wavelength_medium": WavelengthMedium.AIR}
            )
        }
    )
    with pytest.raises(ValueError, match="medium"):
        simulate(request)


def test_underresolved_source_rejected_by_line_area_check():
    with pytest.raises(ValueError, match="integral"):
        simulate(settings(gaussian_sigma_nm=0.00001))


def test_material_finite_grid_lorentz_loss_not_renormalized_away():
    with pytest.raises(ValueError, match="integral"):
        simulate(settings(lorentz_hwhm_nm=0.02))


@pytest.mark.parametrize(
    "change",
    [
        {"total_argon_density_m3": 0.0},
        {"line_of_sight_m": float("inf")},
        {"gaussian_sigma_nm": 0.0, "lorentz_hwhm_nm": 0.0},
        {"source_step_nm": 0.0},
        {"source_min_nm": 1003.0},
        {"source_step_nm": 1e-12},
        {"simulation_assumption_only": False},
    ],
)
def test_invalid_request_rejected_before_allocation(change):
    with pytest.raises(ValueError):
        settings(**change)
