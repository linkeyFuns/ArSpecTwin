"""Species-agnostic L0/L1 scientific contracts (V0.15).

These typed records define the general scientific objects used by the plasma
spectral architecture: species definitions, particle states/levels, radiative
transitions, data provenance, population components, particle inventory with
generic charge conservation, and state-resolved process networks.  Argon (Ar I /
Ar II) and N2 remain reference presets implemented through legacy contracts;
they are not the boundary of the schema.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Annotated, Any, Literal, Self

from pydantic import BeforeValidator, ConfigDict, Field, StringConstraints, model_validator

from arspectwin.schemas import LicenseStatus, StrictModel, WavelengthMedium


def _reject_bool(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("numeric scientific parameter does not accept bool")
    return value


NoBoolFloat = Annotated[float, BeforeValidator(_reject_bool)]
SpeciesId = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=32,
        pattern=r"^[A-Z][A-Za-z0-9*+-]*(?: [IVX]+)?$",
    ),
]
Identifier = Annotated[
    str,
    StringConstraints(min_length=1, max_length=160, pattern=r"^\S(?:.*\S)?$"),
]
Sha256Digest = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]

SpeciesKind = Literal["atom", "ion", "molecule"]


def _canonical_sha256(payload: object) -> str:
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class SpeciesDefinition(StrictModel):
    """One chemical species with explicit element, nuclear charge and charge state."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species_id: SpeciesId
    element: Annotated[str, StringConstraints(pattern=r"^[A-Z][a-z]?$")]
    atomic_number: Annotated[int, Field(strict=True, ge=1, le=118)]
    charge: Annotated[int, Field(strict=True, ge=0, le=118)]
    kind: SpeciesKind
    neutral_atom_count: Annotated[int, Field(strict=True, ge=1, le=32)] = 1
    mass_amu: NoBoolFloat | None = Field(default=None, gt=0.0, le=1.0e4)

    @model_validator(mode="after")
    def _validate_charge_and_stoichiometry(self) -> Self:
        if self.charge > self.atomic_number:
            raise ValueError("species charge cannot exceed atomic number")
        if self.kind in ("atom", "ion") and self.neutral_atom_count != 1:
            raise ValueError("atomic species must declare neutral_atom_count=1")
        if self.kind == "atom" and self.charge != 0:
            raise ValueError("kind='atom' requires charge=0")
        if self.kind == "ion" and self.charge == 0:
            raise ValueError("kind='ion' requires charge >= 1")
        if self.kind == "molecule" and self.charge > self.atomic_number:
            raise ValueError("molecular ion charge exceeds declared atomic number")
        return self


class ScientificSourceSpec(StrictModel):
    """Strict provenance record for one scientific data source."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    source_id: Identifier
    source_version: Identifier
    access_date: date
    source_hash: Sha256Digest
    license_status: LicenseStatus
    synthetic_fixture: bool = True
    citation: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_synthetic_license_boundary(self) -> Self:
        if self.synthetic_fixture and self.license_status is LicenseStatus.RESTRICTED:
            raise ValueError("synthetic fixture must not be marked restricted real data")
        return self


class ParticleStateSpec(StrictModel):
    """Strictly typed particle state / energy level (bound or model state)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    state_id: Identifier
    species_id: SpeciesId
    energy_eV: NoBoolFloat = Field(ge=0.0, le=1.0e3)
    degeneracy: Annotated[int, Field(strict=True, gt=0, le=10000)]
    configuration: str | None = Field(default=None, max_length=120)
    term: str | None = Field(default=None, max_length=120)
    j_value: str | None = Field(default=None, max_length=40)
    source_id: Identifier


class RadiativeTransitionSpec(StrictModel):
    """Radiative transition bound to species and upper/lower particle states."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    transition_id: Identifier
    species_id: SpeciesId
    upper_state_id: Identifier
    lower_state_id: Identifier
    wavelength_m: NoBoolFloat = Field(gt=0.0, le=1.0)
    wavelength_medium: WavelengthMedium
    einstein_a_s: NoBoolFloat = Field(gt=0.0, le=1.0e12)
    einstein_a_relative_uncertainty: NoBoolFloat | None = Field(default=None, ge=0.0)
    source_id: Identifier

    @model_validator(mode="after")
    def _distinct_states(self) -> Self:
        if self.upper_state_id == self.lower_state_id:
            raise ValueError("radiative transition upper and lower states must differ")
        return self


class ProcessTermSpec(StrictModel):
    """Stoichiometric reactant or product state in a process network."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    state_id: Identifier
    stoichiometry: Annotated[int, Field(strict=True, ge=1, le=8)] = 1


class ProcessStepSpec(StrictModel):
    """Typed state-resolved process with explicit electron change and data source."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    process_id: Identifier
    kind: Literal[
        "excitation", "deexcitation", "ionization", "recombination",
        "dissociation", "charge_exchange", "radiative_decay",
    ]
    reactants: tuple[ProcessTermSpec, ...] = Field(min_length=1)
    products: tuple[ProcessTermSpec, ...] = Field(min_length=1)
    electron_change: Annotated[int, Field(strict=True, ge=-8, le=8)] = 0
    threshold_eV: NoBoolFloat | None = Field(default=None, ge=0.0)
    rate_source_id: Identifier | None = None
    source_id: Identifier


class SpeciesCatalogSpec(StrictModel):
    """Strict L0 catalog bundling provenance, species, states, transitions and network."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal["species-catalog/1.0.0"] = "species-catalog/1.0.0"
    catalog_id: Identifier
    sources: tuple[ScientificSourceSpec, ...] = Field(min_length=1)
    species: tuple[SpeciesDefinition, ...] = Field(min_length=1)
    states: tuple[ParticleStateSpec, ...] = Field(min_length=1)
    transitions: tuple[RadiativeTransitionSpec, ...] = ()
    processes: tuple[ProcessStepSpec, ...] = ()
    explicit_limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_catalog_references(self) -> Self:
        media = {item.wavelength_medium for item in self.transitions}
        if len(media) > 1:
            raise ValueError("catalog transitions must use one wavelength medium")
        for label, ids in (
            ("source_id", [item.source_id for item in self.sources]),
            ("species_id", [item.species_id for item in self.species]),
            ("state_id", [item.state_id for item in self.states]),
            ("transition_id", [item.transition_id for item in self.transitions]),
            ("process_id", [item.process_id for item in self.processes]),
        ):
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate catalog {label}")
        sources = {item.source_id for item in self.sources}
        species = {item.species_id: item for item in self.species}
        states = {item.state_id: item for item in self.states}
        if any(state.source_id not in sources for state in self.states):
            raise ValueError("particle state references unknown source_id")
        if any(transition.source_id not in sources for transition in self.transitions):
            raise ValueError("radiative transition references unknown source_id")
        for state in self.states:
            if state.species_id not in species:
                raise ValueError(f"state {state.state_id} references unknown species")
        for transition in self.transitions:
            if transition.species_id not in species:
                raise ValueError("transition references unknown species")
            if transition.upper_state_id not in states or transition.lower_state_id not in states:
                raise ValueError("transition references unknown state")
            upper = states[transition.upper_state_id]
            lower = states[transition.lower_state_id]
            if (
                upper.species_id != transition.species_id
                or lower.species_id != transition.species_id
            ):
                raise ValueError("transition species must match both states")
            if upper.energy_eV <= lower.energy_eV:
                raise ValueError("transition upper state energy must exceed lower state")
            if transition.source_id not in sources:
                raise ValueError("transition source not found")
        for process in self.processes:
            if process.source_id not in sources:
                raise ValueError("process references unknown source_id")
            if process.rate_source_id is not None and process.rate_source_id not in sources:
                raise ValueError("process rate source not found")
            expected_electron_change = {
                "ionization": 1,
                "recombination": -1,
            }.get(process.kind, 0)
            if process.electron_change != expected_electron_change:
                raise ValueError(
                    f"process {process.process_id} kind {process.kind!r} requires "
                    f"electron_change={expected_electron_change}"
                )
            reactant_charge = 0
            product_charge = 0
            reactant_elements: dict[str, int] = {}
            product_elements: dict[str, int] = {}
            for term in process.reactants:
                reactant_state = states.get(term.state_id)
                if reactant_state is None:
                    raise ValueError(f"process {process.process_id} references unknown state")
                species_def = species[reactant_state.species_id]
                reactant_charge += species_def.charge * term.stoichiometry
                reactant_elements[species_def.element] = (
                    reactant_elements.get(species_def.element, 0)
                    + species_def.neutral_atom_count * term.stoichiometry
                )
            for term in process.products:
                product_state = states.get(term.state_id)
                if product_state is None:
                    raise ValueError(f"process {process.process_id} references unknown state")
                species_def = species[product_state.species_id]
                product_charge += species_def.charge * term.stoichiometry
                product_elements[species_def.element] = (
                    product_elements.get(species_def.element, 0)
                    + species_def.neutral_atom_count * term.stoichiometry
                )
            if reactant_elements != product_elements:
                raise ValueError(
                    f"process {process.process_id} violates element conservation"
                )
            if reactant_charge != product_charge - process.electron_change:
                raise ValueError(
                    f"process {process.process_id} violates charge conservation"
                )
        return self

    def species_by_id(self) -> dict[str, SpeciesDefinition]:
        return {item.species_id: item for item in self.species}

    def state_by_id(self) -> dict[str, ParticleStateSpec]:
        return {item.state_id: item for item in self.states}

    def catalog_sha256(self) -> str:
        return _canonical_sha256(self.model_dump(mode="json"))


class StatePopulationEntry(StrictModel):
    """Prescribed column density for one particle state (m^-2)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    state_id: Identifier
    column_density_m2: NoBoolFloat = Field(ge=0.0, le=1.0e26)


class BoltzmannSpeciesPopulationComponent(StrictModel):
    """Per-species effective Boltzmann upper-state column distribution."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["boltzmann_upper_column"] = "boltzmann_upper_column"
    species_id: SpeciesId
    excitation_temperature_eV: NoBoolFloat = Field(gt=0.1, le=20.0)
    total_upper_column_density_m2: NoBoolFloat = Field(gt=0.0, le=1.0e26)
    selected_upper_state_ids: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def _unique_selection(self) -> Self:
        if len(set(self.selected_upper_state_ids)) != len(self.selected_upper_state_ids):
            raise ValueError("selected_upper_state_ids must be unique")
        return self


class PrescribedStatePopulationComponent(StrictModel):
    """Prescribed state column densities for one species."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["prescribed_state_population"] = "prescribed_state_population"
    species_id: SpeciesId
    populations: tuple[StatePopulationEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_states(self) -> Self:
        ids = [entry.state_id for entry in self.populations]
        if len(ids) != len(set(ids)):
            raise ValueError("prescribed population contains duplicate state_id")
        return self


SpeciesPopulationComponent = Annotated[
    BoltzmannSpeciesPopulationComponent | PrescribedStatePopulationComponent,
    Field(discriminator="kind"),
]


class SpeciesDensityEntry(StrictModel):
    """Species number density in m^-3 for generic inventory/charge balance."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species_id: SpeciesId
    number_density_m3: NoBoolFloat = Field(ge=0.0, le=1.0e28)


class ParticleInventorySpec(StrictModel):
    """Generic particle inventory with optional zero-net-charge constraint.

    Charge conservation uses species definitions: rho_q/e = sum(Z_i n_i) - n_e.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    charge_balance_mode: Literal["disabled", "require_zero_net_charge"] = "disabled"
    species_densities: tuple[SpeciesDensityEntry, ...] = Field(min_length=1)
    electron_density_m3: NoBoolFloat = Field(ge=0.0, le=1.0e28)

    @model_validator(mode="after")
    def _unique_species(self) -> Self:
        ids = [entry.species_id for entry in self.species_densities]
        if len(ids) != len(set(ids)):
            raise ValueError("particle inventory contains duplicate species_id")
        return self

    def net_charge_density_m3(self, species: dict[str, SpeciesDefinition]) -> float:
        for entry in self.species_densities:
            if entry.species_id not in species:
                raise ValueError(f"inventory references unknown species {entry.species_id!r}")
        ionic = sum(
            species[entry.species_id].charge * float(entry.number_density_m3)
            for entry in self.species_densities
        )
        return float(ionic - float(self.electron_density_m3))


class SpeciesIndependentPopulationSpec(StrictModel):
    """Species-independent given-population model (not self-consistent kinetics)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["species_independent_population"] = "species_independent_population"
    components: tuple[SpeciesPopulationComponent, ...] = Field(min_length=1)
    inventory: ParticleInventorySpec | None = None

    @model_validator(mode="after")
    def _unique_components(self) -> Self:
        species_ids = [component.species_id for component in self.components]
        if len(species_ids) != len(set(species_ids)):
            raise ValueError("each species requires exactly one population component")
        return self

    def component_for(self, species_id: str) -> SpeciesPopulationComponent:
        for component in self.components:
            if component.species_id == species_id:
                return component
        raise KeyError(species_id)
