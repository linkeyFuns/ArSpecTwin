"""Explicit photon-energy conventions for line radiance and their audit.

Legacy M1 and reduced-CR spectra evaluate the photon energy as ``h c / lambda`` using the
tabulated line centre. When that centre is a standard-air wavelength the result exceeds the
level-energy gap by roughly the air refractivity (about 2.7e-4 in the red/near infrared).
The newer population-to-spectrum path uses ``(E_upper - E_lower) e`` instead.

This module makes the choice an explicit, versioned option and provides an audit that
quantifies, per transition and per shared upper level, the difference between the two
conventions. A vacuum-consistency residual based on the Peck & Reeder (1972) standard-air
dispersion formula, the formula used by NIST ASD for air/vacuum conversion, separates the
air-refractivity effect from level or wavelength precision in the source snapshot.

No atomic data are modified. The legacy convention remains the default of the legacy entry
points so that frozen artifacts and golden outputs stay reproducible.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c, elementary_charge, h

from arspectwin.schemas import AtomicSnapshot, Transition, WavelengthMedium

FloatArray = NDArray[np.float64]

PECK_REEDER_1972_REFERENCE = (
    "E. R. Peck and K. Reeder, J. Opt. Soc. Am. 62, 958-962 (1972); standard dry air, "
    "15 degC, 101325 Pa; formula used by NIST ASD for air/vacuum wavelength conversion"
)
PECK_REEDER_VALID_VACUUM_WAVELENGTH_M = (185e-9, 1700e-9)


class PhotonEnergyConvention(StrEnum):
    """How the photon energy of a bound-bound line is evaluated."""

    TABULATED_WAVELENGTH = "hc_over_tabulated_wavelength"
    LEVEL_ENERGY_DIFFERENCE = "level_energy_difference"


LEGACY_PHOTON_ENERGY_CONVENTION = PhotonEnergyConvention.TABULATED_WAVELENGTH


def standard_air_refractive_index(vacuum_wavelength_m: ArrayLike) -> FloatArray:
    """Return the Peck & Reeder (1972) refractive index of standard air.

    The argument is the vacuum wavelength in metres. Values outside the published fit range
    (185-1700 nm) are rejected instead of extrapolated.
    """

    wavelength = np.asarray(vacuum_wavelength_m, dtype=np.float64)
    if not np.all(np.isfinite(wavelength)):
        raise ValueError("vacuum wavelength must be finite")
    low, high = PECK_REEDER_VALID_VACUUM_WAVELENGTH_M
    if np.any(wavelength < low) or np.any(wavelength > high):
        raise ValueError("Peck & Reeder dispersion is only applied within 185-1700 nm")
    sigma_sq = (1e-6 / wavelength) ** 2  # vacuum wavenumber in um^-1, squared
    refractivity_1e8 = 8060.51 + 2480990.0 / (132.274 - sigma_sq) + 17455.7 / (39.32957 - sigma_sq)
    return np.asarray(1.0 + refractivity_1e8 * 1e-8, dtype=np.float64)


def standard_air_refractive_index_derivative(vacuum_wavelength_m: ArrayLike) -> FloatArray:
    """Return dn/dlambda for the same standard-air fit and vacuum domain."""

    wavelength = np.asarray(vacuum_wavelength_m, dtype=np.float64)
    standard_air_refractive_index(wavelength)
    sigma_sq = (1e-6 / wavelength) ** 2
    derivative = -2e-8 * sigma_sq / wavelength * (
        2480990.0 / (132.274 - sigma_sq) ** 2
        + 17455.7 / (39.32957 - sigma_sq) ** 2
    )
    return np.asarray(derivative, dtype=np.float64)


def air_to_vacuum_wavelength(
    air_wavelength_m: ArrayLike,
    *,
    max_iterations: int = 50,
    relative_tolerance: float = 1e-15,
) -> FloatArray:
    """Convert standard-air wavelengths to vacuum by fixed-point iteration.

    Solves ``lambda_vac = n(lambda_vac) * lambda_air``. Non-convergence raises instead of
    returning an approximate value.
    """

    air = np.asarray(air_wavelength_m, dtype=np.float64)
    if not np.all(np.isfinite(air)) or np.any(air <= 0.0):
        raise ValueError("air wavelength must be positive and finite")
    low, high = PECK_REEDER_VALID_VACUUM_WAVELENGTH_M
    air_low = low / float(standard_air_refractive_index(low))
    air_high = high / float(standard_air_refractive_index(high))
    if np.any(air < air_low) or np.any(air > air_high):
        raise ValueError("Peck & Reeder dispersion is only applied within 185-1700 nm")
    # The air endpoint corresponding to a vacuum endpoint lies inside the vacuum
    # interval; clipping the initial/final iterate prevents round-off rejection.
    vacuum = np.clip(air, low, high)
    for _ in range(max_iterations):
        updated = np.clip(standard_air_refractive_index(vacuum) * air, low, high)
        if np.all(np.abs(updated - vacuum) <= relative_tolerance * updated):
            return np.asarray(updated, dtype=np.float64)
        vacuum = updated
    raise ValueError("air-to-vacuum wavelength iteration did not converge")


def vacuum_to_air_wavelength(vacuum_wavelength_m: ArrayLike) -> FloatArray:
    """Convert vacuum wavelengths to standard-air wavelengths without extrapolation."""

    vacuum = np.asarray(vacuum_wavelength_m, dtype=np.float64)
    return np.asarray(vacuum / standard_air_refractive_index(vacuum), dtype=np.float64)


def _level_gap_eV(snapshot: AtomicSnapshot, transition: Transition) -> float:
    levels = {level.level_id: level for level in snapshot.levels}
    try:
        upper = levels[transition.upper_level_id]
        lower = levels[transition.lower_level_id]
    except KeyError as error:
        raise ValueError(f"transition {transition.transition_id} has unknown levels") from error
    gap = float(upper.energy_eV - lower.energy_eV)
    if not np.isfinite(gap) or gap <= 0.0:
        raise ValueError(f"transition {transition.transition_id} has a non-positive level gap")
    return gap


def transition_photon_energy_J(
    snapshot: AtomicSnapshot,
    transitions: Sequence[Transition],
    convention: PhotonEnergyConvention | str,
) -> FloatArray:
    """Return photon energies in joules for the requested explicit convention."""

    selected = PhotonEnergyConvention(convention)
    if selected is PhotonEnergyConvention.TABULATED_WAVELENGTH:
        centers = np.array([t.wavelength_nm * 1e-9 for t in transitions], dtype=np.float64)
        return np.asarray(h * c / centers, dtype=np.float64)
    gaps = np.array([_level_gap_eV(snapshot, t) for t in transitions], dtype=np.float64)
    return np.asarray(gaps * elementary_charge, dtype=np.float64)


@dataclass(frozen=True)
class PhotonEnergyAuditRow:
    transition_id: str
    upper_level_id: str
    lower_level_id: str
    tabulated_wavelength_nm: float
    wavelength_medium: str
    wavelength_kind: str
    level_gap_eV: float
    tabulated_photon_energy_eV: float
    legacy_relative_excess: float
    vacuum_wavelength_nm: float | None
    vacuum_consistency_residual: float | None


@dataclass(frozen=True)
class PhotonEnergyBranchRow:
    upper_level_id: str
    reference_transition_id: str
    transition_id: str
    legacy_radiance_ratio: float
    level_gap_radiance_ratio: float
    relative_ratio_change: float


@dataclass(frozen=True)
class PhotonEnergyAudit:
    snapshot_id: str
    rows: tuple[PhotonEnergyAuditRow, ...]
    branches: tuple[PhotonEnergyBranchRow, ...]
    refractive_index_model: str = PECK_REEDER_1972_REFERENCE

    def summary(self) -> dict[str, Any]:
        excess = [row.legacy_relative_excess for row in self.rows]
        residual = [
            abs(row.vacuum_consistency_residual)
            for row in self.rows
            if row.vacuum_consistency_residual is not None
        ]
        change = [abs(branch.relative_ratio_change) for branch in self.branches]
        return {
            "transitions": len(self.rows),
            "air_transitions": sum(row.wavelength_medium == "air" for row in self.rows),
            "legacy_relative_excess_min": min(excess),
            "legacy_relative_excess_max": max(excess),
            "vacuum_consistency_checked": len(residual),
            "vacuum_consistency_abs_max": max(residual) if residual else None,
            "branch_pairs": len(self.branches),
            "branch_ratio_abs_change_max": max(change) if change else None,
        }

    def record(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "audit": "photon_energy_convention",
            "snapshot_id": self.snapshot_id,
            "conventions": {
                "legacy": PhotonEnergyConvention.TABULATED_WAVELENGTH.value,
                "candidate": PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE.value,
            },
            "definitions": {
                "legacy_relative_excess": "(h c / lambda_tabulated) / (Delta E e) - 1",
                "vacuum_consistency_residual": "(h c / lambda_vacuum) / (Delta E e) - 1",
                "relative_ratio_change": (
                    "legacy branch radiance ratio / level-gap branch radiance ratio - 1"
                ),
            },
            "refractive_index_model": self.refractive_index_model,
            "summary": self.summary(),
            "rows": [asdict(row) for row in self.rows],
            "branches": [asdict(branch) for branch in self.branches],
        }


def audit_photon_energy_conventions(
    snapshot: AtomicSnapshot,
    transitions: Sequence[Transition] | None = None,
) -> PhotonEnergyAudit:
    """Quantify legacy-versus-level-gap photon energies without modifying any data."""

    selected = tuple(snapshot.transitions if transitions is None else transitions)
    if not selected:
        raise ValueError("at least one transition is required")
    known = {t.transition_id for t in snapshot.transitions}
    if any(t.transition_id not in known for t in selected):
        raise ValueError("a selected transition is not part of the atomic snapshot")
    if len({t.transition_id for t in selected}) != len(selected):
        raise ValueError("duplicate transitions in audit selection")

    hc_eV_m = h * c / elementary_charge
    rows: list[PhotonEnergyAuditRow] = []
    for transition in selected:
        gap = _level_gap_eV(snapshot, transition)
        center_m = transition.wavelength_nm * 1e-9
        tabulated_energy = hc_eV_m / center_m
        vacuum_m: float | None
        if transition.wavelength_medium is WavelengthMedium.VACUUM:
            vacuum_m = center_m
        else:
            try:
                vacuum_m = float(air_to_vacuum_wavelength(center_m))
            except ValueError:
                vacuum_m = None
        residual = None if vacuum_m is None else (hc_eV_m / vacuum_m) / gap - 1.0
        rows.append(
            PhotonEnergyAuditRow(
                transition_id=transition.transition_id,
                upper_level_id=transition.upper_level_id,
                lower_level_id=transition.lower_level_id,
                tabulated_wavelength_nm=transition.wavelength_nm,
                wavelength_medium=transition.wavelength_medium.value,
                wavelength_kind=transition.wavelength_kind.value,
                level_gap_eV=gap,
                tabulated_photon_energy_eV=tabulated_energy,
                legacy_relative_excess=tabulated_energy / gap - 1.0,
                vacuum_wavelength_nm=None if vacuum_m is None else vacuum_m * 1e9,
                vacuum_consistency_residual=residual,
            )
        )

    by_upper: dict[str, list[tuple[Transition, PhotonEnergyAuditRow]]] = {}
    for transition, row in zip(selected, rows, strict=True):
        by_upper.setdefault(transition.upper_level_id, []).append((transition, row))
    branches: list[PhotonEnergyBranchRow] = []
    for upper_id in sorted(by_upper):
        members = sorted(by_upper[upper_id], key=lambda item: item[0].wavelength_nm)
        if len(members) < 2:
            continue
        ref_t, ref_row = members[0]
        for transition, row in members[1:]:
            a_ratio = transition.einstein_a_s / ref_t.einstein_a_s
            legacy = a_ratio * row.tabulated_photon_energy_eV / ref_row.tabulated_photon_energy_eV
            level = a_ratio * row.level_gap_eV / ref_row.level_gap_eV
            branches.append(
                PhotonEnergyBranchRow(
                    upper_level_id=upper_id,
                    reference_transition_id=ref_t.transition_id,
                    transition_id=transition.transition_id,
                    legacy_radiance_ratio=legacy,
                    level_gap_radiance_ratio=level,
                    relative_ratio_change=legacy / level - 1.0,
                )
            )
    return PhotonEnergyAudit(snapshot.snapshot_id, tuple(rows), tuple(branches))
