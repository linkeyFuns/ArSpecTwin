"""Analytic checks for wavelength-medium and spectral-coordinate conversions."""

import numpy as np
import pytest
from scipy.constants import c, h

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.coordinates import (
    SpectralDensityUnit,
    convert_spectral_density,
    convert_wavelength_medium,
    energy_radiance_to_photon_radiance,
    integrate_spectral_density,
    photon_radiance_to_energy_radiance,
)


def test_round_trip_between_all_units_preserves_density() -> None:
    wavelength = np.linspace(400e-9, 900e-9, 101)
    density = 2.5 + np.sin(wavelength / 1e-7)
    units = list(SpectralDensityUnit)
    for source in units:
        axis, values = convert_spectral_density(
            wavelength,
            density,
            wavelength_medium=WavelengthMedium.VACUUM,
            source=SpectralDensityUnit.PER_METRE,
            target=source,
        )
        back_axis, back_values = convert_spectral_density(
            wavelength,
            values,
            wavelength_medium=WavelengthMedium.VACUUM,
            source=source,
            target=SpectralDensityUnit.PER_METRE,
        )
        np.testing.assert_allclose(back_axis, wavelength, rtol=0, atol=0)
        np.testing.assert_allclose(back_values, density, rtol=1e-15, atol=0)
        assert axis.shape == values.shape


def test_constant_wavelength_density_conserves_integral_in_every_coordinate() -> None:
    wavelength = np.linspace(400e-9, 900e-9, 200_001)
    density = np.full_like(wavelength, 3.0)
    expected = 3.0 * (wavelength[-1] - wavelength[0])
    for unit in SpectralDensityUnit:
        axis, values = convert_spectral_density(
            wavelength,
            density,
            wavelength_medium=WavelengthMedium.VACUUM,
            source=SpectralDensityUnit.PER_METRE,
            target=unit,
        )
        assert integrate_spectral_density(axis, values) == pytest.approx(expected, rel=2e-9)


def test_unit_factors_match_the_declared_densities() -> None:
    wavelength = np.array([500e-9, 600e-9])
    density = np.ones_like(wavelength)
    _, per_nm = convert_spectral_density(
        wavelength,
        density,
        wavelength_medium=WavelengthMedium.VACUUM,
        source=SpectralDensityUnit.PER_METRE,
        target=SpectralDensityUnit.PER_NANOMETRE,
    )
    _, per_cm = convert_spectral_density(
        wavelength,
        density,
        wavelength_medium=WavelengthMedium.VACUUM,
        source=SpectralDensityUnit.PER_METRE_WAVENUMBER,
        target=SpectralDensityUnit.PER_CENTIMETRE_WAVENUMBER,
    )
    assert per_nm[0] == pytest.approx(1e-9)
    assert per_cm[0] == pytest.approx(100.0)


def test_frequency_axis_descends_when_wavelength_ascends() -> None:
    wavelength = np.linspace(400e-9, 900e-9, 11)
    axis, _ = convert_spectral_density(
        wavelength,
        np.ones_like(wavelength),
        wavelength_medium=WavelengthMedium.VACUUM,
        source=SpectralDensityUnit.PER_METRE,
        target=SpectralDensityUnit.PER_HERTZ,
    )
    assert np.all(np.diff(axis) < 0)
    np.testing.assert_allclose(axis, c / wavelength, rtol=0, atol=0)


def test_energy_and_photon_radiance_are_reversible() -> None:
    wavelength = np.linspace(400e-9, 900e-9, 11)
    energy = 1.5 + np.cos(wavelength / 1e-7)
    photon = energy_radiance_to_photon_radiance(wavelength, energy)
    np.testing.assert_allclose(photon, energy * wavelength / (h * c), rtol=1e-15, atol=0)
    recovered = photon_radiance_to_energy_radiance(wavelength, photon)
    np.testing.assert_allclose(recovered, energy, rtol=1e-15, atol=0)


def test_single_sample_uses_the_analytic_frequency_factor() -> None:
    wavelength = np.array([500e-9])
    axis, values = convert_spectral_density(
        wavelength,
        np.array([2.0]),
        wavelength_medium=WavelengthMedium.VACUUM,
        source=SpectralDensityUnit.PER_METRE,
        target=SpectralDensityUnit.PER_HERTZ,
    )
    np.testing.assert_allclose(axis, c / wavelength, rtol=0, atol=0)
    np.testing.assert_allclose(values, 2.0 * wavelength**2 / c, rtol=1e-15, atol=0)


def test_descending_axis_is_sorted_for_integration() -> None:
    wavelength = np.array([600e-9, 500e-9, 400e-9])
    density = np.full(3, 3.0)
    assert integrate_spectral_density(wavelength, density) == pytest.approx(3.0 * 200e-9)
    with pytest.raises(ValueError, match="two samples"):
        integrate_spectral_density(wavelength[:1], density[:1])


def test_wavelength_medium_conversion_is_explicit_and_reversible() -> None:
    vacuum = np.array([300e-9, 800e-9, 1600e-9])
    air = convert_wavelength_medium(
        vacuum, source=WavelengthMedium.VACUUM, target=WavelengthMedium.AIR
    )
    recovered = convert_wavelength_medium(
        air, source=WavelengthMedium.AIR, target=WavelengthMedium.VACUUM
    )
    np.testing.assert_allclose(recovered, vacuum, rtol=1e-14, atol=0.0)
    np.testing.assert_array_equal(
        convert_wavelength_medium(vacuum, source="vacuum", target="vacuum"), vacuum
    )
    with pytest.raises(ValueError):
        convert_wavelength_medium(vacuum, source="unknown", target="vacuum")
    with pytest.raises(ValueError, match="positive"):
        convert_wavelength_medium(
            [0.0], source=WavelengthMedium.VACUUM, target=WavelengthMedium.AIR
        )
    with pytest.raises(ValueError, match="finite"):
        convert_wavelength_medium(
            [np.nan], source=WavelengthMedium.VACUUM, target=WavelengthMedium.AIR
        )


def test_invalid_inputs_are_rejected() -> None:
    good = np.linspace(400e-9, 500e-9, 4)
    with pytest.raises(ValueError, match="positive"):
        convert_spectral_density(
            [0.0, 1.0], [1.0, 1.0], wavelength_medium=WavelengthMedium.VACUUM,
            source=SpectralDensityUnit.PER_METRE,
            target=SpectralDensityUnit.PER_HERTZ,
        )
    with pytest.raises(ValueError, match="finite"):
        convert_spectral_density(
            good, np.array([1.0, np.nan, 1.0, 1.0]),
            wavelength_medium=WavelengthMedium.VACUUM,
            source=SpectralDensityUnit.PER_METRE, target=SpectralDensityUnit.PER_HERTZ,
        )
    with pytest.raises(ValueError, match="one-dimensional"):
        convert_spectral_density(
            good, np.ones((4, 1)), wavelength_medium=WavelengthMedium.VACUUM,
            source=SpectralDensityUnit.PER_METRE,
            target=SpectralDensityUnit.PER_HERTZ,
        )
    with pytest.raises(ValueError, match="one-dimensional"):
        integrate_spectral_density(np.ones((2, 2)), np.ones((2, 2)))


def test_air_density_conversion_requires_wavelength_coordinates() -> None:
    wavelength_air = np.array([500e-9, 600e-9])
    density = np.ones_like(wavelength_air)
    axis, per_nm = convert_spectral_density(
        wavelength_air,
        density,
        wavelength_medium=WavelengthMedium.AIR,
        source=SpectralDensityUnit.PER_METRE,
        target=SpectralDensityUnit.PER_NANOMETRE,
    )
    np.testing.assert_array_equal(axis, wavelength_air * 1e9)
    np.testing.assert_array_equal(per_nm, density * 1e-9)

    for source_unit, target_unit in (
        (SpectralDensityUnit.PER_METRE, SpectralDensityUnit.PER_HERTZ),
        (SpectralDensityUnit.PER_HERTZ, SpectralDensityUnit.PER_METRE),
    ):
        with pytest.raises(ValueError, match="require vacuum"):
            convert_spectral_density(
                wavelength_air,
                density,
                wavelength_medium=WavelengthMedium.AIR,
                source=source_unit,
                target=target_unit,
            )


def test_spectral_density_conversion_requires_medium_declaration() -> None:
    with pytest.raises(TypeError, match="wavelength_medium"):
        convert_spectral_density(
            [500e-9], [1.0], source=SpectralDensityUnit.PER_METRE,
            target=SpectralDensityUnit.PER_NANOMETRE,
        )  # type: ignore[call-arg]
