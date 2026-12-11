"""Explicitly sourced Ar II state populations and optically thin forward prediction."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from math import fsum, isclose, isfinite
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from numpy.typing import ArrayLike
from pydantic import Field

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.schemas import AtomicSnapshot, LicenseStatus, StrictModel
from arspectwin.simulate.population import PopulationState
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

_SHA256 = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
_DENSITY = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
_POSITIVE = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


class ArIIExternalLevel(StrictModel):
    """An explicit source-state to snapshot-level mapping and volume density."""

    source_state_id: str = Field(min_length=1)
    atomic_level_id: str = Field(min_length=1)
    mapping_evidence: str = Field(min_length=1)
    number_density_m3: _DENSITY


class ArIIPopulationSource(StrictModel):
    """Local upstream artifact plus version, rights and state mapping review reference."""

    relative_path: str = Field(min_length=1)
    sha256: _SHA256
    version: str = Field(min_length=1)
    rights: LicenseStatus
    state_mapping_review_reference: str = Field(min_length=1)


class ArIIExternalPopulation(StrictModel):
    """Partial Ar II input for homogeneous Ar I, Ar II and electrons only.

    Source reference identifies the upstream data or calculation and the binding
    to the atomic snapshot is checked before interpreting any level ID.
    """

    schema_version: Literal["ar-ii-external-population/1"]
    case_id: str = Field(min_length=1)
    origin: Literal["synthetic_assumption_only", "external_prescribed"]
    source_reference: str = Field(min_length=1)
    source_artifact: ArIIPopulationSource | None = None
    atomic_snapshot_id: str = Field(min_length=1)
    atomic_snapshot_sha256: _SHA256
    total_argon_density_m3: _DENSITY
    neutral_density_m3: _DENSITY
    ion_density_m3: _DENSITY
    electron_density_m3: _DENSITY
    line_of_sight_m: _POSITIVE
    levels: tuple[ArIIExternalLevel, ...] = Field(min_length=1)


@dataclass(frozen=True)
class ArIIInventory:
    represented_ion_density_m3: float
    unallocated_ion_density_m3: float
    argon_nuclei_residual_m3: float
    charge_number_residual_m3: float


@dataclass(frozen=True)
class BoundArIIExternalPopulation:
    case: ArIIExternalPopulation
    file_sha256: str
    population: PopulationState
    inventory: ArIIInventory


@dataclass(frozen=True)
class ArIIEmissionPrediction:
    intrinsic: AtomicCRSpectrum
    detector: GeneralSpectrometerObservation
    evidence: Literal["simulation_assumption_only"] = "simulation_assumption_only"


def ar_ii_atomic_snapshot_sha256(atomic: AtomicSnapshot) -> str:
    """Digest the full serialized atomic snapshot, including sources and transitions."""
    return "sha256:" + hashlib.sha256(atomic.model_dump_json().encode("utf-8")).hexdigest()


def _validate_binding(case: ArIIExternalPopulation, atomic: AtomicSnapshot) -> None:
    if case.atomic_snapshot_id != atomic.snapshot_id or (
        case.atomic_snapshot_sha256 != ar_ii_atomic_snapshot_sha256(atomic)
    ):
        raise ValueError("Ar II population is bound to a different atomic snapshot")


def load_ar_ii_external_population(
    path: Path, atomic: AtomicSnapshot, *, expected_sha256: str,
) -> BoundArIIExternalPopulation:
    """Read verified local input and enforce particle, charge and mapping constraints."""
    data, digest = read_verified_bytes(path, expected_sha256)
    case = ArIIExternalPopulation.model_validate_json(data)
    _validate_binding(case, atomic)
    source = case.source_artifact
    if case.origin == "external_prescribed" and source is None:
        raise ValueError("external Ar II population requires a versioned upstream artifact")
    if source is not None:
        if source.rights is LicenseStatus.UNKNOWN:
            raise ValueError("Ar II population source requires a local-use rights assessment")
        if not source.version.strip() or not source.state_mapping_review_reference.strip():
            raise ValueError("Ar II population source version and review reference are required")
        root = path.resolve().parent
        relative = Path(source.relative_path)
        target = (root / relative).resolve()
        if relative.anchor or not target.is_relative_to(root):
            raise ValueError("Ar II population source must be relative to the input directory")
        read_verified_bytes(target, source.sha256)
    atomic_ion_ids = {level.level_id for level in atomic.levels if level.species == "Ar II"}
    mapped_ids = tuple(level.atomic_level_id for level in case.levels)
    source_ids = tuple(level.source_state_id for level in case.levels)
    if not case.case_id.strip() or not case.source_reference.strip() or any(
        not row.source_state_id.strip() or not row.mapping_evidence.strip() for row in case.levels
    ):
        raise ValueError("Ar II source IDs and mapping evidence are required")
    if len(set(source_ids)) != len(source_ids) or len(set(mapped_ids)) != len(mapped_ids):
        raise ValueError("Ar II population requires an explicit one-to-one level mapping")
    if not set(mapped_ids) <= atomic_ion_ids:
        raise ValueError("Ar II population maps to unknown or non-Ar II atomic level IDs")

    values = tuple(level.number_density_m3 for level in case.levels)
    represented = fsum(values)
    if represented > case.ion_density_m3:
        raise ValueError("represented Ar II populations exceed the ion density")
    nuclei = fsum((case.neutral_density_m3, case.ion_density_m3))
    if not isclose(nuclei, case.total_argon_density_m3, rel_tol=1e-10):
        raise ValueError("Ar I and Ar II densities do not satisfy the declared total argon density")
    if not isclose(case.ion_density_m3, case.electron_density_m3, rel_tol=1e-10):
        raise ValueError("Ar II and electron densities do not satisfy the declared charge balance")
    return BoundArIIExternalPopulation(
        case=case,
        file_sha256=digest,
        population=PopulationState(
            species="Ar II",
            role="emission",
            scope="prescribed_partial",
            quantity="number_density_m3",
            level_ids=mapped_ids,
            values=values,
            model=case.origin,
            state_space_id=atomic.snapshot_id,
            total_number_density_m3=case.ion_density_m3,
            line_of_sight_m=case.line_of_sight_m,
        ),
        inventory=ArIIInventory(
            represented_ion_density_m3=represented,
            unallocated_ion_density_m3=case.ion_density_m3 - represented,
            argon_nuclei_residual_m3=fsum((
                case.neutral_density_m3, case.ion_density_m3, -case.total_argon_density_m3,
            )),
            charge_number_residual_m3=case.ion_density_m3 - case.electron_density_m3,
        ),
    )


def predict_ar_ii_emission(
    atomic: AtomicSnapshot,
    state: BoundArIIExternalPopulation,
    instrument: GeneralSpectrometerModel,
    wavelength_m: ArrayLike,
    *,
    gaussian_sigma_m: float,
) -> ArIIEmissionPrediction:
    """Forward listed states with a Gaussian width in metres on the instrument medium.

    Adds only branches explicitly present in the local atomic snapshot. A missing
    upper state has no population claim and contributes no term to this prediction.
    """
    _validate_binding(state.case, atomic)
    if not isfinite(gaussian_sigma_m) or gaussian_sigma_m <= 0:
        raise ValueError("Ar II Gaussian sigma must be finite and positive")
    populations = dict(zip(state.population.level_ids, state.population.values, strict=True))
    transitions = tuple(t for t in atomic.transitions if t.upper_level_id in populations)
    spectrum = atomic_cr_spectrum(
        atomic, transitions, wavelength_m, population_by_level_m3=populations,
        line_of_sight_m=state.case.line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=0.0,
        wavelength_medium=instrument.wavelength_medium,
        photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
    )
    line_sum = float(np.sum(spectrum.integrated_line_radiance_W_m2_sr))
    sampled = float(np.trapezoid(spectrum.spectral_density_W_m2_sr_m, spectrum.wavelength_m))
    if not np.isclose(sampled, line_sum, rtol=1e-8, atol=0.0):
        raise ValueError("sampled Ar II spectrum loses line area or requires a finer grid")
    detector = simulate_general_spectrometer(
        spectrum.wavelength_m, spectrum.spectral_density_W_m2_sr_m, instrument,
        wavelength_medium=spectrum.wavelength_medium,
    )
    return ArIIEmissionPrediction(spectrum, detector)
