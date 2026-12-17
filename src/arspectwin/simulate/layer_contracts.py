"""Unified L0-L6 handoff contracts, 5-part run identity, and 5-domain spectral ledger (V0.8-R3).

Addresses A02, A06, A08, A09, and A14:
- ``FivePartRunIdentity`` separates state-space identity, kinetics-state identity,
  radiation-model identity, numerical-representation identity, and optional instrument
  observation identity (None for instrument-free physical synthesis).
- ``SpectralDomainLedger`` explicitly separates and binds the five wavelength domains:
  (1) requested_output_nm, (2) line_selection_nm, (3) physical_integration_nm,
  (4) instrument_response_nm, and (5) detector_coverage_nm.
- ``UnifiedSourceSummary`` provides shared L1-L3 metadata across steady atomic, M2/EEDF CR,
  N2 Hund(b)/triplet molecular, Ar/N2 multi-species, and transient CR sources without forcing
  heterogeneous numerical arrays into an identical memory layout.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import ConfigDict, Field

from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import StrictModel
from arspectwin.simulate.scientific_spec import (
    PhotonEnergyConventionName,
    ScientificModelSpec,
    TemporalRegime,
)


def _canonical_sha256(payload: object) -> str:
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return f"sha256:{hashlib.sha256(raw).hexdigest()}"


class FivePartRunIdentity(StrictModel):
    """Refined five-part scientific identity separating physics, numerics, and observation (A08)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    state_space_sha256: str
    kinetics_state_sha256: str
    radiation_model_sha256: str
    numerical_representation_sha256: str
    instrument_observation_sha256: str | None = None
    code_sha256: str


class SpectralDomainLedger(StrictModel):
    """Explicit five-domain wavelength ledger binding source, integration, and detector (A09)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    wavelength_medium: Literal["vacuum", "air"]
    requested_output_nm: tuple[float, float]
    line_selection_nm: tuple[float, float]
    physical_integration_nm: tuple[float, float]
    instrument_response_nm: tuple[float, float] | None = None
    detector_coverage_nm: tuple[float, float] | None = None
    integration_domain_expanded: bool = False


class UnifiedSourceSummary(StrictModel):
    """Shared L1-L3 scientific source contract across atomic, molecular, mixed, and transient."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    species: tuple[str, ...]
    temporal_regime: TemporalRegime
    population_kind: str
    wavelength_medium: Literal["vacuum", "air"]
    photon_energy_convention: PhotonEnergyConventionName
    transfer_mode: Literal["optically_thin", "uniform_slab"]
    review_status: Literal["simulation_assumption_only", "unreviewed"]
    evidence_level: Literal["E2", "E3"]
    source_sha256_by_role: dict[str, str] = Field(default_factory=dict)
    domain_ledger: SpectralDomainLedger
    five_part_identity: FivePartRunIdentity
    explicit_limitations: tuple[str, ...] = ()


def build_five_part_identity(
    spec: ScientificModelSpec,
    *,
    source_sha256_by_role: Mapping[str, str],
    code_sha256: str,
    trajectory_sha256: str | None = None,
    observation_sha256: str | None = None,
    extra_kinetics_payload: Mapping[str, Any] | None = None,
) -> FivePartRunIdentity:
    """Deterministically build the five-part scientific run identity."""
    state_space_payload: dict[str, Any] = {
        "species_composition": spec.species_composition.model_dump(mode="json"),
        "temporal_regime": spec.temporal_regime,
        "sources": dict(sorted(source_sha256_by_role.items())),
    }
    if spec.population_model.kind == "boltzmann_upper_column":
        # Upper-level normalization set depends on the line-selection window.
        state_space_payload["selected_line_window_nm"] = [
            spec.spectral_representation.source_min_nm,
            spec.spectral_representation.source_max_nm,
        ]

    pop_payload = spec.population_model.model_dump(mode="json")
    if isinstance(pop_payload.get("eedf_distribution"), dict):
        pop_payload["eedf_distribution"] = {
            k: v for k, v in pop_payload["eedf_distribution"].items() if k != "description"
        }
    kinetics_payload: dict[str, Any] = {
        "population_model": pop_payload,
    }
    if trajectory_sha256 is not None:
        kinetics_payload["trajectory_sha256"] = trajectory_sha256
    if extra_kinetics_payload:
        kinetics_payload["extra"] = dict(sorted(extra_kinetics_payload.items()))

    radiation_payload = {
        "radiation_structure": spec.radiation_structure.model_dump(mode="json"),
        "transfer_model": spec.transfer_model.model_dump(mode="json"),
    }

    numerical_payload: dict[str, Any] = {
        "spectral_representation": spec.spectral_representation.model_dump(mode="json"),
    }
    if spec.population_model.kind == "reduced_cr_transient":
        numerical_payload["ode_method"] = spec.population_model.method

    return FivePartRunIdentity(
        state_space_sha256=_canonical_sha256(state_space_payload),
        kinetics_state_sha256=_canonical_sha256(kinetics_payload),
        radiation_model_sha256=_canonical_sha256(radiation_payload),
        numerical_representation_sha256=_canonical_sha256(numerical_payload),
        instrument_observation_sha256=observation_sha256,
        code_sha256=code_sha256,
    )


def build_spectral_domain_ledger(
    spec: ScientificModelSpec,
    *,
    physical_integration_nm: tuple[float, float] | None = None,
    instrument: VirtualInstrumentConfig | None = None,
    detector_axis_nm: tuple[float, float] | None = None,
) -> SpectralDomainLedger:
    """Build the five-domain wavelength ledger binding source, integration, and detector (A09)."""
    requested = (
        float(spec.spectral_representation.source_min_nm),
        float(spec.spectral_representation.source_max_nm),
    )
    integration = physical_integration_nm if physical_integration_nm is not None else requested
    expanded = integration[0] < requested[0] - 1e-9 or integration[1] > requested[1] + 1e-9

    response_nm: tuple[float, float] | None = None
    detector_nm: tuple[float, float] | None = detector_axis_nm
    if instrument is not None and instrument.kind != "ideal_spectrum":
        curve = instrument.relative_response or instrument.quantum_efficiency
        if curve is not None:
            response_nm = (float(curve.wavelength_nm[0]), float(curve.wavelength_nm[-1]))
        if detector_nm is None:
            detector_nm = (float(instrument.band_min_nm), float(instrument.band_max_nm))

    return SpectralDomainLedger(
        wavelength_medium=spec.spectral_representation.wavelength_medium.value,
        requested_output_nm=requested,
        line_selection_nm=requested,
        physical_integration_nm=integration,
        instrument_response_nm=response_nm,
        detector_coverage_nm=detector_nm,
        integration_domain_expanded=expanded,
    )
