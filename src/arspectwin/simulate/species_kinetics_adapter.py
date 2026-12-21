"""Adapter carrying generic coupled-CR datasets into the species-agnostic L0 contract.

The existing coupled-CR solver, admission gate and E3 boundary are unchanged.
This adapter only maps a validated ``AtomicKineticDataset`` into the shared typed
species catalog (species/state/transition/process/source) so coupled-CR networks
use the same scientific object vocabulary as the main model stack.  Real external
data still require the existing ``AdmittedKinetics`` gate and are never promoted
to E4-E6 here.
"""

from __future__ import annotations

from typing import Literal

from arspectwin.atomic.kinetic_admission import AdmittedKinetics
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.species_contract import (
    ElementCountSpec,
    ParticleStateSpec,
    ProcessStepSpec,
    ProcessTermSpec,
    RadiativeTransitionSpec,
    ScientificSourceSpec,
    SpeciesCatalogSpec,
    SpeciesDefinition,
)

_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")


def _species_label(element: str, charge: int) -> str:
    if charge >= len(_ROMAN):
        raise ValueError(f"charge state {charge} exceeds catalog Roman numeral coverage")
    return f"{element} {_ROMAN[charge]}"


def _process_kind(
    kind: str,
) -> Literal["excitation", "deexcitation", "ionization", "recombination"]:
    if kind == "excitation":
        return "excitation"
    if kind == "deexcitation":
        return "deexcitation"
    if kind == "ionization":
        return "ionization"
    if kind == "recombination":
        return "recombination"
    raise ValueError(f"unsupported kinetic process kind: {kind!r}")


def kinetic_dataset_to_species_catalog(
    dataset: AtomicKineticDataset | AdmittedKinetics,
    *,
    catalog_id: str,
    process_ids: tuple[str, ...] | None = None,
    transition_ids: tuple[str, ...] | None = None,
) -> SpeciesCatalogSpec:
    """Convert a validated kinetics dataset (or selected sub-network) to a strict catalog.

    External datasets must arrive through ``AdmittedKinetics``; raw external datasets
    fail closed so admission and license gates are never bypassed by this adapter.
    """
    admitted_manifest_sha: str | None = None
    if isinstance(dataset, AdmittedKinetics):
        admitted_manifest_sha = dataset.manifest_sha256
        dataset = dataset.dataset
    elif dataset.origin == "external":
        raise ValueError(
            "external kinetic datasets require AdmittedKinetics admission before catalog export"
        )
    raw_species = {item.species_id: item for item in dataset.species}
    normalized: dict[str, str] = {}
    definitions: list[SpeciesDefinition] = []
    for item in dataset.species:
        label = _species_label(item.element, item.charge)
        if label in {defn.species_id for defn in definitions}:
            raise ValueError("duplicate normalized species label")
        normalized[item.species_id] = label
        definitions.append(
            SpeciesDefinition(
                species_id=label,
                elements=(
                    ElementCountSpec(
                        element=item.element,
                        atomic_number=item.atomic_number,
                        count=1,
                    ),
                ),
                charge=item.charge,
                kind="atom" if item.charge == 0 else "ion",
            )
        )
    level_to_species = {level.level_id: level.species for level in dataset.snapshot.levels}
    if set(level_to_species.values()) != set(raw_species):
        raise ValueError("dataset species and snapshot level species disagree")
    level_normalized = {level_id: normalized[raw] for level_id, raw in level_to_species.items()}
    if dataset.origin == "external":
        if admitted_manifest_sha is None:
            raise ValueError("external dataset requires an AdmittedKinetics manifest digest")
        mapped_targets = {
            (mapping.source_id, mapping.candidates[0])
            for mapping in dataset.mappings
            if mapping.status == "unique"
        }
        required_targets: set[tuple[str, str]] = set()
        for line in dataset.snapshot.transitions:
            required_targets.add((line.source_id, line.upper_level_id))
            required_targets.add((line.source_id, line.lower_level_id))
        for process in dataset.processes:
            required_targets.add((process.source_id, process.from_level_id))
            required_targets.add((process.source_id, process.to_level_id))
        if not required_targets <= mapped_targets:
            raise ValueError(
                "external admitted dataset lacks complete approved state mapping for catalog export"
            )
    sources = tuple(
        ScientificSourceSpec(
            source_id=source.source_id,
            source_version=source.source_version,
            access_date=source.access_date,
            source_hash=source.source_hash,
            license_status=source.license_status,
            scientific_review_status=(
                "synthetic_fixture" if dataset.origin == "synthetic" else "reviewed"
            ),
            state_mapping_status=(
                "not_applicable" if dataset.origin == "synthetic" else "complete"
            ),
            review_reference=(
                None
                if dataset.origin == "synthetic"
                else f"AdmittedKinetics manifest {admitted_manifest_sha}"
            ),
            review_record_hash=None if dataset.origin == "synthetic" else admitted_manifest_sha,
            citation=(
                f"Original synthetic kinetic fixture source {source.source_id}"
                if dataset.origin == "synthetic"
                else f"Admitted kinetic source {source.source_id} version {source.source_version}"
            ),
            units="atomic-kinetics/1 SI-normalized units (m, m^2, m^3/s, eV)",
            applicability=(
                "synthetic fixture architecture validation only"
                if dataset.origin == "synthetic"
                else "dataset-declared kinetic applicability; preserved as provenance metadata"
            ),
            uncertainty_declaration=(
                "synthetic fixture: no experimental uncertainty claimed"
                if dataset.origin == "synthetic"
                else "uncertainty tables remain attached to the admitted source dataset"
            ),
        )
        for source in dataset.snapshot.sources
    )
    if not sources:
        raise ValueError("kinetic dataset requires at least one provenance source")
    states = tuple(
        ParticleStateSpec(
            state_id=level.level_id,
            species_id=level_normalized[level.level_id],
            energy_eV=float(level.energy_eV),
            degeneracy=int(level.degeneracy),
            configuration=level.configuration,
            term=level.term,
            j_value=level.j_value,
            source_id=level.source_id,
        )
        for level in dataset.snapshot.levels
    )
    selected_transition_ids = None if transition_ids is None else set(transition_ids)
    known_transition_ids = {item.transition_id for item in dataset.snapshot.transitions}
    if selected_transition_ids is not None and not selected_transition_ids <= known_transition_ids:
        raise ValueError("selected transition_ids exceed the snapshot transition set")
    transitions = tuple(
        RadiativeTransitionSpec(
            transition_id=item.transition_id,
            species_id=level_normalized[item.upper_level_id],
            upper_state_id=item.upper_level_id,
            lower_state_id=item.lower_level_id,
            wavelength_m=float(item.wavelength_nm) * 1.0e-9,
            wavelength_medium=WavelengthMedium(item.wavelength_medium),
            einstein_a_s=float(item.einstein_a_s),
            einstein_a_relative_uncertainty=item.einstein_a_relative_uncertainty,
            source_id=item.source_id,
        )
        for item in dataset.snapshot.transitions
        if selected_transition_ids is None or item.transition_id in selected_transition_ids
    )
    selected_process_ids = None if process_ids is None else set(process_ids)
    known_process_ids = {item.process_id for item in dataset.processes}
    if selected_process_ids is not None and not selected_process_ids <= known_process_ids:
        raise ValueError("selected process_ids exceed the dataset process set")
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    processes: list[ProcessStepSpec] = []
    for process in dataset.processes:
        if selected_process_ids is not None and process.process_id not in selected_process_ids:
            continue
        kind = _process_kind(process.kind)
        electron_change = 0
        if kind == "ionization":
            electron_change = 1
        elif kind == "recombination":
            electron_change = -1
        energy_gap = max(
            0.0,
            float(levels[process.to_level_id].energy_eV)
            - float(levels[process.from_level_id].energy_eV),
        )
        processes.append(
            ProcessStepSpec(
                process_id=process.process_id,
                kind=kind,
                reactants=(ProcessTermSpec(state_id=process.from_level_id),),
                products=(ProcessTermSpec(state_id=process.to_level_id),),
                electron_change=electron_change,
                threshold_eV=energy_gap if kind in ("ionization", "excitation") else None,
                rate_source_id=None,
                source_id=process.source_id,
            )
        )
    if dataset.origin == "external":
        limitations = (
            "external_dataset_requires_existing_AdmittedKinetics_gate",
            "no_E4_E6_promotion_from_catalog_adapter",
            "kinetic_rate_tables_units_applicability_not_migrated_to_catalog",
        )
    else:
        limitations = (
            "synthetic_fixture_only_E3",
            "given_process_network_not_claimed_as_real_kinetic_dataset_validation",
            "kinetic_rate_tables_units_applicability_not_migrated_to_catalog",
        )
    return SpeciesCatalogSpec(
        catalog_id=catalog_id,
        sources=sources,
        species=tuple(definitions),
        states=states,
        transitions=transitions,
        processes=tuple(processes),
        explicit_limitations=limitations,
    )


def selected_process_ids_of(dataset: AtomicKineticDataset) -> tuple[str, ...]:
    """Return process IDs in stable dataset order (convenience for adapters)."""
    return tuple(item.process_id for item in dataset.processes)


__all__ = ["kinetic_dataset_to_species_catalog", "selected_process_ids_of"]
