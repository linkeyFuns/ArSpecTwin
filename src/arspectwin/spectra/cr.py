"""Intrinsic spectra generated from reduced collisional-radiative populations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.schemas import AtomicSnapshot, Transition, WavelengthMedium
from arspectwin.spectra.lines import (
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
class AtomicCRSpectrum:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    upper_level_ids: tuple[str, ...]
    upper_population_m3: FloatArray
    transition_ids: tuple[str, ...]
    integrated_line_radiance_W_m2_sr: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION


def atomic_cr_spectrum(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    wavelength_m: ArrayLike,
    *,
    population_by_level_m3: Mapping[str, float],
    line_of_sight_m: float,
    gaussian_sigma_m: ArrayLike | float,
    lorentz_hwhm_m: ArrayLike | float,
    photon_energy_convention: PhotonEnergyConvention | str = LEGACY_PHOTON_ENERGY_CONVENTION,
    wavelength_medium: WavelengthMedium | str | None = None,
) -> AtomicCRSpectrum:
    """Convert level volume densities to an optically thin line-of-sight spectrum.

    ``photon_energy_convention`` defaults to the legacy ``h c / lambda`` of the tabulated
    centre; ``level_energy_difference`` uses the upper-minus-lower level energy.
    ``wavelength_medium`` declares the grid and width coordinate. ``None`` preserves the
    legacy tabulated-centre path; explicit air/vacuum requests convert line centres.
    """

    convention = PhotonEnergyConvention(photon_energy_convention)
    if not transitions:
        raise ValueError("at least one transition is required")
    if not np.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line of sight must be positive and finite")
    known_transition_ids = {transition.transition_id for transition in snapshot.transitions}
    if any(transition.transition_id not in known_transition_ids for transition in transitions):
        raise ValueError("a selected transition is not part of the atomic snapshot")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1:
        raise ValueError("selected transitions must use one wavelength-medium convention")

    upper_level_ids = tuple(dict.fromkeys(t.upper_level_id for t in transitions))
    missing = [level_id for level_id in upper_level_ids if level_id not in population_by_level_m3]
    if missing:
        raise ValueError(f"missing population for upper levels: {missing}")
    upper_population = np.array(
        [population_by_level_m3[level_id] for level_id in upper_level_ids], dtype=np.float64
    )
    if not np.all(np.isfinite(upper_population)) or np.any(upper_population < 0.0):
        raise ValueError("upper-level populations must be non-negative and finite")
    population_lookup = dict(zip(upper_level_ids, upper_population, strict=True))
    line_population_m3 = np.array(
        [population_lookup[transition.upper_level_id] for transition in transitions]
    )
    tabulated_centers = np.array(
        [transition.wavelength_nm * 1e-9 for transition in transitions]
    )
    centers, grid_medium = line_centers_for_medium(transitions, wavelength_medium)
    a_values = np.array([transition.einstein_a_s for transition in transitions])
    if convention is PhotonEnergyConvention.TABULATED_WAVELENGTH:
        radiance = line_radiance(
            line_population_m3 * line_of_sight_m,
            a_values,
            tabulated_centers,
        )
    else:
        energy = transition_photon_energy_J(snapshot, transitions, convention)
        radiance = np.asarray(
            line_population_m3 * line_of_sight_m * a_values * energy / (4.0 * np.pi),
            dtype=np.float64,
        )
    sigma = np.broadcast_to(np.asarray(gaussian_sigma_m, dtype=np.float64), centers.shape)
    gamma = np.broadcast_to(np.asarray(lorentz_hwhm_m, dtype=np.float64), centers.shape)
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    spectrum = intrinsic_spectrum(wavelength, centers, radiance, sigma, gamma)
    return AtomicCRSpectrum(
        wavelength_m=wavelength,
        spectral_density_W_m2_sr_m=spectrum,
        upper_level_ids=upper_level_ids,
        upper_population_m3=upper_population,
        transition_ids=tuple(transition.transition_id for transition in transitions),
        integrated_line_radiance_W_m2_sr=radiance,
        wavelength_medium=grid_medium,
        photon_energy_convention=convention,
    )
