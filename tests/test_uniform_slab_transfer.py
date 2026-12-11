import numpy as np
import pytest

from arspectwin.instrument.general import (
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.lines import intrinsic_spectrum
from arspectwin.spectra.transfer import propagate_uniform_slab, propagate_uniform_slab_on_grid


def test_zero_depth_and_pure_absorption() -> None:
    np.testing.assert_array_equal(
        propagate_uniform_slab([1, 2], 0, incident_spectral_radiance=3), [4, 5]
    )
    np.testing.assert_allclose(
        propagate_uniform_slab(0, [0, np.log(2)], incident_spectral_radiance=8),
        [8, 4],
        rtol=1e-14,
    )


def test_thin_limit_avoids_cancellation() -> None:
    depth = 1e-12
    expected = 1 - depth / 2 + depth**2 / 6
    assert float(propagate_uniform_slab(1, depth)) == pytest.approx(expected, rel=1e-15, abs=0)


def test_thick_limit_and_equal_source_and_incident() -> None:
    assert float(propagate_uniform_slab(2e6, 1e6, incident_spectral_radiance=7)) == 2
    depth = np.array([0, 1e-12, 1, 25])
    np.testing.assert_allclose(
        propagate_uniform_slab(3 * depth, depth, incident_spectral_radiance=3),
        3,
        rtol=1e-14,
    )


@pytest.mark.parametrize(
    "thin,depth,incident,error",
    [
        (1, -1, 0, "optical_depth"),
        (1, 0, np.inf, "incident_spectral_radiance"),
        ([], 0, 0, "thin_spectral_radiance"),
        ([1, 2], [1], 0, "same shape"),
        (np.finfo(float).max, 0, np.finfo(float).max, "finite range"),
    ],
)
def test_invalid_inputs_are_rejected(thin, depth, incident, error) -> None:
    with pytest.raises(ValueError, match=error):
        propagate_uniform_slab(thin, depth, incident_spectral_radiance=incident)


def test_transfer_composes_with_intrinsic_spectrum_and_detector() -> None:
    axis = np.linspace(699e-9, 701e-9, 2001)
    model = build_generic_silicon_oes_model(
        wavelength_min_m=axis[0],
        wavelength_max_m=axis[-1],
        pixel_count=64,
        ilsf_fwhm_m=0.1e-9,
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e6,
        dark_rate_counts_s=0.25,
        read_noise_std_counts=0,
        full_well_counts=65535,
    )
    thin = intrinsic_spectrum(axis, [700e-9], [1e-3], [0.02e-9], [0])
    transferred = propagate_uniform_slab_on_grid(
        axis,
        thin,
        np.log(2),
        wavelength_medium=WavelengthMedium.AIR,
    )
    assert transferred.wavelength_medium is WavelengthMedium.AIR
    obs = simulate_general_spectrometer(
        axis, transferred.emergent_spectral_radiance, model,
        wavelength_medium=model.wavelength_medium,
    ).expected_linear_counts
    reference = simulate_general_spectrometer(
        axis, thin, model, wavelength_medium=model.wavelength_medium
    ).expected_linear_counts
    dark = model.dark_rate_counts_s * model.exposure_s
    np.testing.assert_allclose(obs, dark + (reference - dark) * 0.5 / np.log(2), rtol=1e-12)


def test_grid_contract_requires_explicit_depth_and_valid_axis() -> None:
    axis = np.array([500e-9, 501e-9, 502e-9])
    with pytest.raises(ValueError, match="optical_depth is required"):
        propagate_uniform_slab_on_grid(axis, [1, 1, 1], None, wavelength_medium="vacuum")
    with pytest.raises(ValueError, match="strictly increasing"):
        propagate_uniform_slab_on_grid(
            axis[::-1], [1, 1, 1], 0.0, wavelength_medium="vacuum"
        )
    with pytest.raises(ValueError, match="positive"):
        propagate_uniform_slab_on_grid(
            [0.0, 1e-9], [1, 1], 0.0, wavelength_medium="vacuum"
        )
    with pytest.raises(ValueError):
        propagate_uniform_slab_on_grid(axis, [1, 1, 1], 0.0, wavelength_medium="unknown")


def test_grid_contract_rejects_invalid_depth_and_incident_shapes() -> None:
    axis = np.array([500e-9, 501e-9, 502e-9])
    for depth in (-1.0, np.nan, np.inf):
        with pytest.raises(ValueError, match="optical_depth"):
            propagate_uniform_slab_on_grid(
                axis, [1, 1, 1], depth, wavelength_medium="vacuum"
            )
    with pytest.raises(ValueError, match="broadcast-compatible"):
        propagate_uniform_slab_on_grid(
            axis, [1, 1, 1], [0.1, 0.2], wavelength_medium="vacuum"
        )
    with pytest.raises(ValueError, match="same shape"):
        propagate_uniform_slab_on_grid(
            axis,
            [1, 1, 1],
            0.1,
            wavelength_medium="vacuum",
            incident_spectral_radiance=[1.0, 2.0],
        )


def test_zero_depth_grid_transfer_is_identity_with_metadata() -> None:
    axis = np.linspace(500e-9, 502e-9, 5)
    result = propagate_uniform_slab_on_grid(
        axis,
        [1, 2, 3, 4, 5],
        0.0,
        wavelength_medium="vacuum",
        incident_spectral_radiance=[0.5, 0.5, 0.5, 0.5, 0.5],
    )
    np.testing.assert_array_equal(result.emergent_spectral_radiance, [1.5, 2.5, 3.5, 4.5, 5.5])
    np.testing.assert_array_equal(result.optical_depth, np.zeros(5))


def test_two_uniform_segments_match_one_slab() -> None:
    axis = np.linspace(500e-9, 502e-9, 101)
    thin = 1.0 + axis / 1e-9
    depth = 0.2 + axis / 1e-9
    single = propagate_uniform_slab_on_grid(
        axis, thin, depth, wavelength_medium="vacuum"
    )
    first = propagate_uniform_slab_on_grid(
        axis,
        thin / 2.0,
        depth / 2.0,
        wavelength_medium="vacuum",
    )
    second = propagate_uniform_slab_on_grid(
        axis,
        thin / 2.0,
        depth / 2.0,
        wavelength_medium="vacuum",
        incident_spectral_radiance=first.emergent_spectral_radiance,
    )
    np.testing.assert_allclose(
        second.emergent_spectral_radiance,
        single.emergent_spectral_radiance,
        rtol=1e-14,
        atol=0.0,
    )
