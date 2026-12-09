from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra import (
    AtomicM1Spectrum,
    SpectralDensityUnit,
    SpectralGridDeclaration,
    atomic_m1_spectrum,
    compare_legacy_and_v2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import integrate_spectral_density
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from workflows.generate_spectral_v2_golden import (
    CODE_FILES,
    CONFIG,
    build_inputs,
    build_legacy,
    build_v2,
)

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT / "tests/fixtures/spectral_v2_golden.json"


def _grid(
    medium: WavelengthMedium = WavelengthMedium.AIR,
    unit: SpectralDensityUnit = SpectralDensityUnit.PER_METRE,
    convention: PhotonEnergyConvention = PhotonEnergyConvention.TABULATED_WAVELENGTH,
) -> SpectralGridDeclaration:
    return SpectralGridDeclaration(
        wavelength_medium=medium,
        photon_energy_convention=convention,
        spectral_density_unit=unit,
    )


def test_v2_requires_explicit_declaration() -> None:
    legacy = build_legacy()
    with pytest.raises(TypeError):
        spectrum_v2(legacy)  # type: ignore[call-arg]
    with pytest.raises(TypeError, match="explicit"):
        spectrum_v2(legacy, grid=None)  # type: ignore[arg-type]


def test_declaration_normalizes_string_values() -> None:
    grid = SpectralGridDeclaration(
        wavelength_medium="vacuum",  # type: ignore[arg-type]
        photon_energy_convention="hc_over_tabulated_wavelength",  # type: ignore[arg-type]
        spectral_density_unit="per_nanometre",  # type: ignore[arg-type]
    )
    assert grid.wavelength_medium is WavelengthMedium.VACUUM
    assert grid.photon_energy_convention is PhotonEnergyConvention.TABULATED_WAVELENGTH
    assert grid.spectral_density_unit is SpectralDensityUnit.PER_NANOMETRE


def test_same_medium_per_metre_is_identity() -> None:
    legacy = build_legacy()
    result = spectrum_v2(legacy, grid=_grid())
    np.testing.assert_array_equal(result.wavelength_m, legacy.wavelength_m)
    np.testing.assert_array_equal(result.spectral_density, legacy.spectral_density_W_m2_sr_m)
    np.testing.assert_array_equal(result.density_coordinate, legacy.wavelength_m)
    assert result.conservation.conserved
    assert result.conservation.roundtrip_max_relative_error == 0.0
    assert result.conservation.integral_relative_error == 0.0


def test_v2_arrays_are_immutable_copies_of_the_source() -> None:
    wavelength = np.array([500e-9, 501e-9], dtype=np.float64)
    density = np.array([2.0, 3.0], dtype=np.float64)
    source = SimpleNamespace(
        wavelength_m=wavelength,
        spectral_density_W_m2_sr_m=density,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )

    result = spectrum_v2(source, grid=_grid(medium=WavelengthMedium.VACUUM))
    original_wavelength = result.wavelength_m.copy()
    original_density = result.spectral_density.copy()
    original_coordinate = result.density_coordinate.copy()

    wavelength[0] = 600e-9
    density[0] = 99.0
    np.testing.assert_array_equal(result.wavelength_m, original_wavelength)
    np.testing.assert_array_equal(result.spectral_density, original_density)
    np.testing.assert_array_equal(result.density_coordinate, original_coordinate)
    for array in (result.wavelength_m, result.spectral_density, result.density_coordinate):
        assert array.flags.writeable is False
    with pytest.raises(ValueError, match="read-only"):
        result.spectral_density[0] = 0.0


def test_per_nanometre_unit_conversion_conserves_integral() -> None:
    legacy = build_legacy()
    result = spectrum_v2(
        legacy,
        grid=_grid(unit=SpectralDensityUnit.PER_NANOMETRE),
    )
    np.testing.assert_allclose(
        result.spectral_density,
        legacy.spectral_density_W_m2_sr_m * 1e-9,
        rtol=0.0,
        atol=0.0,
    )
    np.testing.assert_allclose(result.density_coordinate, legacy.wavelength_m * 1e9, rtol=0.0)
    assert result.conservation.integral_relative_error < 1e-12
    assert result.conservation.roundtrip_max_relative_error < 1e-14


def test_air_to_vacuum_jacobian_and_roundtrip() -> None:
    legacy = build_legacy()
    result = spectrum_v2(legacy, grid=_grid(medium=WavelengthMedium.VACUUM))
    assert np.all(result.wavelength_m > legacy.wavelength_m)
    positive = legacy.spectral_density_W_m2_sr_m > 0.0
    assert np.all(result.spectral_density[positive] < legacy.spectral_density_W_m2_sr_m[positive])
    assert result.conservation.conserved
    assert result.conservation.roundtrip_max_relative_error < 1e-12
    # The nonlinear discrete integral difference is reported, not silently discarded.
    assert result.conservation.integral_relative_error == pytest.approx(
        abs(result.conservation.target_integral - result.conservation.source_integral)
        / max(abs(result.conservation.target_integral), abs(result.conservation.source_integral)),
        rel=1e-14,
    )


def test_vacuum_to_air_roundtrip() -> None:
    snapshot, transitions, wavelength = build_inputs()
    vacuum_transition = transitions[0].model_copy(
        update={"wavelength_medium": WavelengthMedium.VACUUM}
    )
    vacuum_snapshot = snapshot.model_copy(update={"transitions": (vacuum_transition,)})
    vacuum_legacy = atomic_m1_spectrum(
        vacuum_snapshot,
        vacuum_snapshot.transitions,
        wavelength,
        total_upper_column_density_m2=CONFIG["total_upper_column_density_m2"],
        excitation_temperature_eV=CONFIG["excitation_temperature_eV"],
        gaussian_sigma_m=CONFIG["gaussian_sigma_m"],
        lorentz_hwhm_m=CONFIG["lorentz_hwhm_m"],
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    result = spectrum_v2(vacuum_legacy, grid=_grid(medium=WavelengthMedium.AIR))
    assert np.all(result.wavelength_m < vacuum_legacy.wavelength_m)
    positive = vacuum_legacy.spectral_density_W_m2_sr_m > 0.0
    assert np.all(
        result.spectral_density[positive] > vacuum_legacy.spectral_density_W_m2_sr_m[positive]
    )
    assert result.conservation.roundtrip_max_relative_error < 1e-12


def _analytic_peck_reeder_and_derivative(wavelength: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Independent evaluation of n and dn/dlambda, not the production conversion helper."""

    sigma_sq = (1e-6 / wavelength) ** 2
    refractivity = (
        8060.51
        + 2480990.0 / (132.274 - sigma_sq)
        + 17455.7 / (39.32957 - sigma_sq)
    )
    derivative = -2e-8 * sigma_sq / wavelength * (
        2480990.0 / (132.274 - sigma_sq) ** 2
        + 17455.7 / (39.32957 - sigma_sq) ** 2
    )
    return 1.0 + refractivity * 1e-8, derivative


@pytest.mark.parametrize("source_medium,target_medium", [
    (WavelengthMedium.AIR, WavelengthMedium.VACUUM),
    (WavelengthMedium.VACUUM, WavelengthMedium.AIR),
])
def test_medium_jacobian_matches_independent_dispersion_derivative(
    source_medium: WavelengthMedium, target_medium: WavelengthMedium
) -> None:
    wavelength = np.linspace(199e-9, 201e-9, 2001)
    source = SimpleNamespace(
        wavelength_m=wavelength,
        spectral_density_W_m2_sr_m=np.ones_like(wavelength),
        wavelength_medium=source_medium,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )
    result = spectrum_v2(
        source,
        grid=_grid(medium=target_medium),
    )
    vacuum = (
        result.wavelength_m
        if target_medium is WavelengthMedium.VACUUM
        else wavelength
    )
    refractive_index, derivative = _analytic_peck_reeder_and_derivative(vacuum)
    air_jacobian = 1.0 / refractive_index - vacuum * derivative / refractive_index**2
    expected = air_jacobian if target_medium is WavelengthMedium.VACUUM else 1.0 / air_jacobian
    np.testing.assert_allclose(result.spectral_density, expected, rtol=1e-12, atol=0.0)
    assert result.conservation.conserved


def test_medium_jacobian_integral_error_converges_quadratically() -> None:
    errors = []
    for samples in (1001, 2001, 4001):
        wavelength = np.linspace(199e-9, 201e-9, samples)
        source = SimpleNamespace(
            wavelength_m=wavelength,
            spectral_density_W_m2_sr_m=np.ones_like(wavelength),
            wavelength_medium=WavelengthMedium.AIR,
            photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
        )
        result = spectrum_v2(source, grid=_grid(medium=WavelengthMedium.VACUUM))
        errors.append(result.conservation.integral_relative_error)
    assert errors[1] < errors[0] / 3.5
    assert errors[2] < errors[1] / 3.5


def test_photon_energy_convention_mismatch_is_rejected() -> None:
    legacy = build_legacy()
    with pytest.raises(ValueError, match="photon-energy convention"):
        spectrum_v2(
            legacy,
            grid=_grid(convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE),
        )


def test_invalid_source_spectrum_is_rejected() -> None:
    legacy = build_legacy()
    nan_wavelength = legacy.wavelength_m.copy()
    nan_wavelength[1] = np.nan
    invalid = SimpleNamespace(
        wavelength_m=legacy.wavelength_m,
        spectral_density_W_m2_sr_m=legacy.spectral_density_W_m2_sr_m,
        wavelength_medium=legacy.wavelength_medium,
        photon_energy_convention=legacy.photon_energy_convention,
    )
    for field, values, message in (
        ("wavelength_m", legacy.wavelength_m[::-1], "strictly increasing"),
        ("wavelength_m", nan_wavelength, "finite"),
        (
            "spectral_density_W_m2_sr_m",
            -np.ones_like(legacy.spectral_density_W_m2_sr_m),
            "non-negative",
        ),
    ):
        candidate = SimpleNamespace(**{**vars(invalid), field: values})
        with pytest.raises(ValueError, match=message):
            spectrum_v2(candidate, grid=_grid())


def test_air_frequency_density_coordinate_is_rejected() -> None:
    with pytest.raises(ValueError, match="require vacuum"):
        spectrum_v2(build_legacy(), grid=_grid(unit=SpectralDensityUnit.PER_HERTZ))


def test_golden_sample_and_code_hashes() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert golden["synthetic_test_only"] is True
    assert golden["fixture_id"] == CONFIG["fixture_id"]
    for name, expected in golden["code_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected
    assert set(golden["code_sha256"]) == set(CODE_FILES)

    legacy = build_legacy()
    v2 = build_v2()
    np.testing.assert_allclose(
        legacy.wavelength_m,
        golden["legacy"]["wavelength_m"],
        rtol=0.0,
        atol=golden["tolerances"]["wavelength_m"]["atol"],
    )
    np.testing.assert_allclose(
        legacy.spectral_density_W_m2_sr_m,
        golden["legacy"]["spectral_density_W_m2_sr_m"],
        rtol=golden["tolerances"]["spectral_density"]["rtol"],
        atol=0.0,
    )
    np.testing.assert_allclose(
        v2.wavelength_m,
        golden["v2"]["wavelength_m"],
        rtol=0.0,
        atol=golden["tolerances"]["wavelength_m"]["atol"],
    )
    np.testing.assert_allclose(
        v2.spectral_density,
        golden["v2"]["spectral_density"],
        rtol=golden["tolerances"]["spectral_density"]["rtol"],
        atol=0.0,
    )
    np.testing.assert_allclose(
        v2.density_coordinate,
        golden["v2"]["density_coordinate"],
        rtol=golden["tolerances"]["spectral_density"]["rtol"],
        atol=0.0,
    )
    assert v2.conservation.target_integral == pytest.approx(
        golden["v2"]["integral"], rel=golden["tolerances"]["integral"]["rtol"]
    )
    assert v2.conservation.roundtrip_max_relative_error < CONFIG["relative_tolerance"]


def test_golden_config_hash_is_bound() -> None:
    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    encoded = json.dumps(golden["config"], sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert hashlib.sha256(encoded).hexdigest() == golden["config_sha256"]


def test_legacy_new_path_difference_report() -> None:
    legacy = build_legacy()
    v2 = build_v2()
    report = compare_legacy_and_v2(legacy, v2, synthetic_test_only=True)
    assert report["synthetic_test_only"] is True
    assert report["source_wavelength_medium"] == "air"
    assert report["target_wavelength_medium"] == "vacuum"
    assert report["spectral_density_unit"] == "per_nanometre"
    assert report["peak_shift_m"] > 0.0
    assert report["relative_l1_difference"] > 0.0
    assert compare_legacy_and_v2(legacy, v2)["synthetic_test_only"] is False


def test_legacy_spectrum_path_remains_deterministic() -> None:
    first = build_legacy()
    second = build_legacy()
    assert isinstance(first, AtomicM1Spectrum)
    np.testing.assert_array_equal(first.wavelength_m, second.wavelength_m)
    np.testing.assert_array_equal(
        first.spectral_density_W_m2_sr_m,
        second.spectral_density_W_m2_sr_m,
    )
    assert first.wavelength_medium is WavelengthMedium.AIR
    assert first.photon_energy_convention is PhotonEnergyConvention.TABULATED_WAVELENGTH
    assert integrate_spectral_density(first.wavelength_m, first.spectral_density_W_m2_sr_m) > 0.0
