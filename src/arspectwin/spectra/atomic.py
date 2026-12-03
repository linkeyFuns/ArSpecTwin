"""M1 spectra constructed from validated atomic levels and transitions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.schemas import AtomicSnapshot, Transition, WavelengthMedium
from arspectwin.spectra.lines import (
    boltzmann_population,
    intrinsic_spectrum,
    line_centers_for_medium,
    line_radiance,
)
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
    transition_photon_energy_J,
)

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class AtomicM1LineRadiance:
    upper_level_ids: tuple[str, ...]
    upper_relative_population: FloatArray
    transition_ids: tuple[str, ...]
    integrated_line_radiance_W_m2_sr: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION


@dataclass(frozen=True)
class AtomicM1Spectrum:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    upper_level_ids: tuple[str, ...]
    upper_relative_population: FloatArray
    transition_ids: tuple[str, ...]
    integrated_line_radiance_W_m2_sr: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION


def atomic_m1_line_radiance(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    *,
    total_upper_column_density_m2: float,
    excitation_temperature_eV: float,
    photon_energy_convention: PhotonEnergyConvention | str = LEGACY_PHOTON_ENERGY_CONVENTION,
) -> AtomicM1LineRadiance:
    """Compute integrated M1 line radiances without evaluating line profiles.

    ``excitation_temperature_eV`` is an effective excitation temperature and is not an
    electron temperature. Upper-level populations are normalized over only the selected
    upper-level set. ``photon_energy_convention`` defaults to the legacy ``h c / lambda``
    of the tabulated centre for reproducibility; ``level_energy_difference`` uses the
    upper-minus-lower level energy instead (see ``arspectwin.spectra.photon_energy``).
    """

    convention = PhotonEnergyConvention(photon_energy_convention)
    if not transitions:
        raise ValueError("at least one transition is required")
    known_transition_ids = {transition.transition_id for transition in snapshot.transitions}
    if any(transition.transition_id not in known_transition_ids for transition in transitions):
        raise ValueError("a selected transition is not part of the atomic snapshot")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1:
        raise ValueError("selected transitions must use one wavelength-medium convention")
    if total_upper_column_density_m2 < 0.0 or not np.isfinite(total_upper_column_density_m2):
        raise ValueError("total upper column density must be non-negative and finite")

    levels = {level.level_id: level for level in snapshot.levels}
    upper_level_ids = tuple(
        sorted(
            {transition.upper_level_id for transition in transitions},
            key=lambda level_id: (levels[level_id].energy_eV, level_id),
        )
    )
    upper_energy = np.array([levels[level_id].energy_eV for level_id in upper_level_ids])
    upper_degeneracy = np.array([levels[level_id].degeneracy for level_id in upper_level_ids])
    upper_population = boltzmann_population(
        upper_energy,
        upper_degeneracy,
        excitation_temperature_eV,
    )
    population_by_level = dict(zip(upper_level_ids, upper_population, strict=True))
    line_population = np.array(
        [population_by_level[transition.upper_level_id] for transition in transitions]
    )
    radiance = _line_radiance_for_convention(
        snapshot,
        transitions,
        line_population * total_upper_column_density_m2,
        convention,
    )
    return AtomicM1LineRadiance(
        upper_level_ids=upper_level_ids,
        upper_relative_population=upper_population,
        transition_ids=tuple(transition.transition_id for transition in transitions),
        integrated_line_radiance_W_m2_sr=radiance,
        wavelength_medium=next(iter(media)),
        photon_energy_convention=convention,
    )


def _line_radiance_for_convention(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    upper_column_density_m2: FloatArray,
    convention: PhotonEnergyConvention,
) -> FloatArray:
    """Evaluate thin-line radiance; the legacy branch is the unchanged original formula."""

    a_values = np.array([transition.einstein_a_s for transition in transitions])
    if convention is PhotonEnergyConvention.TABULATED_WAVELENGTH:
        centers = np.array([transition.wavelength_nm * 1e-9 for transition in transitions])
        return line_radiance(upper_column_density_m2, a_values, centers)
    density = np.asarray(upper_column_density_m2, dtype=np.float64)
    if not np.all(np.isfinite(density)) or np.any(density < 0.0):
        raise ValueError("upper column density must be non-negative and finite")
    energy = transition_photon_energy_J(snapshot, transitions, convention)
    return np.asarray(density * a_values * energy / (4.0 * np.pi), dtype=np.float64)


def make_atomic_m1_log_line_radiance_forward(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    *,
    photon_energy_convention: PhotonEnergyConvention | str = LEGACY_PHOTON_ENERGY_CONVENTION,
) -> Callable[[FloatArray], FloatArray]:
    """Create a positive M1 line-radiance model in natural-log parameter space.

    The two parameters are ``ln(excitation_temperature_eV)`` and
    ``ln(total_upper_column_density_m2)``. This controlled software-recovery model omits
    line shape and instrument response.
    """

    convention = PhotonEnergyConvention(photon_energy_convention)

    def forward(log_parameters: FloatArray) -> FloatArray:
        values = np.asarray(log_parameters, dtype=np.float64)
        if values.shape != (2,) or not np.all(np.isfinite(values)):
            raise ValueError("M1 forward model requires two finite log parameters")
        excitation_temperature_eV, total_upper_column_density_m2 = np.exp(values)
        return atomic_m1_line_radiance(
            snapshot,
            transitions,
            excitation_temperature_eV=float(excitation_temperature_eV),
            total_upper_column_density_m2=float(total_upper_column_density_m2),
            photon_energy_convention=convention,
        ).integrated_line_radiance_W_m2_sr

    return forward


def atomic_m1_spectrum(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    wavelength_m: ArrayLike,
    *,
    total_upper_column_density_m2: float,
    excitation_temperature_eV: float,
    gaussian_sigma_m: ArrayLike | float,
    lorentz_hwhm_m: ArrayLike | float,
    photon_energy_convention: PhotonEnergyConvention | str = LEGACY_PHOTON_ENERGY_CONVENTION,
    wavelength_medium: WavelengthMedium | str | None = None,
) -> AtomicM1Spectrum:
    """Build an effective Boltzmann spectrum without double-counting shared upper levels.

    ``wavelength_medium`` declares the coordinate of ``wavelength_m`` and the supplied line
    widths. ``None`` preserves the legacy path that places tabulated centres directly on the
    grid; explicit air/vacuum requests convert centres with standard-air dispersion.
    """

    lines = atomic_m1_line_radiance(
        snapshot,
        transitions,
        total_upper_column_density_m2=total_upper_column_density_m2,
        excitation_temperature_eV=excitation_temperature_eV,
        photon_energy_convention=photon_energy_convention,
    )
    centers, grid_medium = line_centers_for_medium(transitions, wavelength_medium)
    sigma = np.broadcast_to(np.asarray(gaussian_sigma_m, dtype=np.float64), centers.shape)
    gamma = np.broadcast_to(np.asarray(lorentz_hwhm_m, dtype=np.float64), centers.shape)
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    spectrum = intrinsic_spectrum(
        wavelength,
        centers,
        lines.integrated_line_radiance_W_m2_sr,
        sigma,
        gamma,
    )
    return AtomicM1Spectrum(
        wavelength_m=wavelength,
        spectral_density_W_m2_sr_m=spectrum,
        upper_level_ids=lines.upper_level_ids,
        upper_relative_population=lines.upper_relative_population,
        transition_ids=lines.transition_ids,
        integrated_line_radiance_W_m2_sr=lines.integrated_line_radiance_W_m2_sr,
        wavelength_medium=grid_medium,
        photon_energy_convention=lines.photon_energy_convention,
    )
