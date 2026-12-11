"""Explicit spectral-grid contracts layered on the legacy spectrum producers.

The v2 boundary does not change line radiance physics. It requires callers to declare the
wavelength medium, photon-energy convention and spectral-density unit, then applies the
analytic wavelength-medium and coordinate Jacobians with an integral-conservation audit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.coordinates import (
    SpectralDensityUnit,
    convert_spectral_density,
    convert_wavelength_medium,
    integrate_spectral_density,
    wavelength_medium_jacobian,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class SpectralGridDeclaration:
    """Required declaration for every v2 spectrum.

    ``spectral_density_unit`` describes the coordinate in ``density_coordinate``. The
    canonical ``wavelength_m`` array remains in metres in ``wavelength_medium`` so existing
    instrument code can consume it without guessing.
    """

    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention
    spectral_density_unit: SpectralDensityUnit

    def __post_init__(self) -> None:
        object.__setattr__(self, "wavelength_medium", WavelengthMedium(self.wavelength_medium))
        object.__setattr__(
            self,
            "photon_energy_convention",
            PhotonEnergyConvention(self.photon_energy_convention),
        )
        object.__setattr__(
            self, "spectral_density_unit", SpectralDensityUnit(self.spectral_density_unit)
        )


@dataclass(frozen=True)
class SpectralConservationAudit:
    source_integral: float
    target_integral: float
    integral_relative_error: float
    roundtrip_max_relative_error: float
    relative_tolerance: float
    conserved: bool


@dataclass(frozen=True)
class SpectrumV2:
    wavelength_m: FloatArray
    spectral_density: FloatArray
    density_coordinate: FloatArray
    grid: SpectralGridDeclaration
    source_wavelength_medium: WavelengthMedium
    conservation: SpectralConservationAudit

    def __post_init__(self) -> None:
        for name in ("wavelength_m", "spectral_density", "density_coordinate"):
            snapshot = np.array(getattr(self, name), dtype=np.float64, copy=True)
            snapshot.flags.writeable = False
            object.__setattr__(self, name, snapshot)


class _SpectrumSource(Protocol):
    @property
    def wavelength_m(self) -> FloatArray: ...

    @property
    def spectral_density_W_m2_sr_m(self) -> FloatArray: ...

    @property
    def wavelength_medium(self) -> WavelengthMedium: ...

    @property
    def photon_energy_convention(self) -> PhotonEnergyConvention: ...


def _validated_source(spectrum: _SpectrumSource) -> tuple[FloatArray, FloatArray]:
    wavelength = np.asarray(spectrum.wavelength_m, dtype=np.float64)
    density = np.asarray(spectrum.spectral_density_W_m2_sr_m, dtype=np.float64)
    if wavelength.ndim != 1 or density.ndim != 1 or wavelength.shape != density.shape:
        raise ValueError("wavelength and spectral density must be matching 1-D arrays")
    if wavelength.size < 2:
        raise ValueError("at least two spectral samples are required")
    if not np.all(np.isfinite(wavelength)) or np.any(wavelength <= 0.0):
        raise ValueError("wavelengths must be finite and positive")
    if np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelengths must be strictly increasing")
    if not np.all(np.isfinite(density)) or np.any(density < 0.0):
        raise ValueError("spectral density must be finite and non-negative")
    return wavelength, density


def _density_coordinate_supported(grid: SpectralGridDeclaration) -> None:
    if grid.wavelength_medium is WavelengthMedium.AIR and grid.spectral_density_unit not in {
        SpectralDensityUnit.PER_METRE,
        SpectralDensityUnit.PER_NANOMETRE,
    }:
        raise ValueError(
            "frequency and wavenumber density coordinates require vacuum wavelengths"
        )


def spectrum_v2(
    spectrum: _SpectrumSource,
    *,
    grid: SpectralGridDeclaration,
    relative_tolerance: float = 1e-9,
) -> SpectrumV2:
    """Convert a legacy per-metre spectrum to an explicitly declared v2 grid.

    The photon-energy convention is part of the line-radiance calculation and cannot be
    changed by a coordinate conversion. A mismatch is therefore rejected; callers must
    regenerate the source spectrum with the desired convention.
    """

    if not isinstance(grid, SpectralGridDeclaration):
        raise TypeError("grid must be an explicit SpectralGridDeclaration")
    if not np.isfinite(relative_tolerance) or relative_tolerance <= 0.0:
        raise ValueError("relative_tolerance must be positive and finite")
    _density_coordinate_supported(grid)
    wavelength, density = _validated_source(spectrum)
    source_medium = WavelengthMedium(spectrum.wavelength_medium)
    source_convention = PhotonEnergyConvention(spectrum.photon_energy_convention)
    if source_convention is not grid.photon_energy_convention:
        raise ValueError("photon-energy convention differs from the source spectrum")

    target_wavelength = convert_wavelength_medium(
        wavelength,
        source=source_medium,
        target=grid.wavelength_medium,
    )
    # S_target d(lambda_target) = S_source d(lambda_source), hence the reciprocal
    # coordinate Jacobian for a density per unit wavelength.
    medium_density_factor = wavelength_medium_jacobian(
        wavelength, source=source_medium, target=grid.wavelength_medium
    )
    converted_density = density * medium_density_factor
    coordinate, target_density = convert_spectral_density(
        target_wavelength,
        converted_density,
        wavelength_medium=grid.wavelength_medium,
        source=SpectralDensityUnit.PER_METRE,
        target=grid.spectral_density_unit,
    )
    source_integral = integrate_spectral_density(wavelength, density)
    target_integral = integrate_spectral_density(coordinate, target_density)
    integral_scale = max(abs(source_integral), abs(target_integral))
    integral_relative_error = (
        abs(target_integral - source_integral) / integral_scale if integral_scale else 0.0
    )

    # A discrete trapezoid rule is not exactly invariant under a nonlinear coordinate
    # map. The hard conservation gate therefore checks the analytic round trip at the
    # sample level; the integral difference remains visible as an audit field.
    back_wavelength = convert_wavelength_medium(
        target_wavelength,
        source=grid.wavelength_medium,
        target=source_medium,
    )
    _, back_density = convert_spectral_density(
        target_wavelength,
        target_density,
        wavelength_medium=grid.wavelength_medium,
        source=grid.spectral_density_unit,
        target=SpectralDensityUnit.PER_METRE,
    )
    back_density = back_density * wavelength_medium_jacobian(
        target_wavelength, source=grid.wavelength_medium, target=source_medium
    )
    wavelength_error = float(np.max(np.abs(back_wavelength - wavelength) / wavelength))
    density_scale = float(np.max(density))
    density_error = (
        float(np.max(np.abs(back_density - density)) / density_scale) if density_scale else 0.0
    )
    roundtrip_error = max(wavelength_error, density_error)
    conserved = roundtrip_error <= relative_tolerance
    if not conserved:
        raise ValueError(
            "spectral round trip is not conserved: "
            f"relative error {roundtrip_error:.3e} exceeds {relative_tolerance:.3e}"
        )
    return SpectrumV2(
        wavelength_m=np.asarray(target_wavelength, dtype=np.float64),
        spectral_density=np.asarray(target_density, dtype=np.float64),
        density_coordinate=np.asarray(coordinate, dtype=np.float64),
        grid=grid,
        source_wavelength_medium=source_medium,
        conservation=SpectralConservationAudit(
            source_integral=source_integral,
            target_integral=target_integral,
            integral_relative_error=float(integral_relative_error),
            roundtrip_max_relative_error=float(roundtrip_error),
            relative_tolerance=float(relative_tolerance),
            conserved=bool(conserved),
        ),
    )


def compare_legacy_and_v2(
    legacy: _SpectrumSource,
    v2: SpectrumV2,
    *,
    synthetic_test_only: bool = False,
) -> dict[str, float | str | bool]:
    """Report the unmodified legacy path against the converted v2 path.

    Legacy samples are interpolated onto the v2 wavelength grid without applying a medium
    conversion, then expressed in the v2 density unit. This isolates the numerical path
    difference instead of comparing two identical conversions.
    """

    legacy_wavelength, legacy_density = _validated_source(legacy)
    legacy_on_v2_grid = np.interp(v2.wavelength_m, legacy_wavelength, legacy_density)
    _, legacy_in_v2_units = convert_spectral_density(
        v2.wavelength_m,
        legacy_on_v2_grid,
        wavelength_medium=v2.grid.wavelength_medium,
        source=SpectralDensityUnit.PER_METRE,
        target=v2.grid.spectral_density_unit,
    )
    difference = np.abs(legacy_in_v2_units - v2.spectral_density)
    denominator = float(np.sum(np.abs(v2.spectral_density)))
    relative_l1 = float(np.sum(difference) / denominator) if denominator else 0.0
    legacy_integral = integrate_spectral_density(legacy_wavelength, legacy_density)
    legacy_peak = float(legacy_wavelength[int(np.argmax(legacy_density))])
    v2_peak = float(v2.wavelength_m[int(np.argmax(v2.spectral_density))])
    return {
        "max_absolute_difference": float(np.max(difference)),
        "relative_l1_difference": relative_l1,
        "legacy_integral": legacy_integral,
        "v2_integral": v2.conservation.target_integral,
        "integral_ratio": (
            legacy_integral / v2.conservation.target_integral
            if v2.conservation.target_integral
            else 1.0
        ),
        "legacy_peak_wavelength_m": legacy_peak,
        "v2_peak_wavelength_m": v2_peak,
        "peak_shift_m": v2_peak - legacy_peak,
        "source_wavelength_medium": WavelengthMedium(legacy.wavelength_medium).value,
        "target_wavelength_medium": v2.grid.wavelength_medium.value,
        "spectral_density_unit": v2.grid.spectral_density_unit.value,
        "synthetic_test_only": synthetic_test_only,
    }
