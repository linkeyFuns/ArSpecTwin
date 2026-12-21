"""Species-agnostic L0/L1 scientific contracts (V0.15 / V0.16).

These typed records define the general scientific objects used by the plasma
spectral architecture: multi-element species definitions, particle states,
radiative transitions, strict data provenance/admission, species physical data,
population components, particle inventory with generic charge conservation, and
state-resolved process networks.  Argon and N2 remain reference presets; they
are not the boundary of the schema.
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
ElementSymbol = Annotated[str, StringConstraints(pattern=r"^[A-Z][a-z]?$")]

SpeciesKind = Literal["atom", "ion", "molecule"]
SourceReviewStatus = Literal["synthetic_fixture", "pending_review", "reviewed"]
StateMappingStatus = Literal["not_applicable", "pending", "complete"]
# hc in eV*m (CODATA); used only for catalog transition energy consistency checks.
HC_EV_M = 1.239841984e-6


def _canonical_sha256(payload: object) -> str:
    raw = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class ElementCountSpec(StrictModel):
    """One element and its stoichiometric count inside a chemical species."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    element: ElementSymbol
    atomic_number: Annotated[int, Field(strict=True, ge=1, le=118)]
    count: Annotated[int, Field(strict=True, ge=1, le=32)]


class SpeciesDefinition(StrictModel):
    """Typed chemical species with explicit multi-element stoichiometry and charge state."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species_id: SpeciesId
    elements: tuple[ElementCountSpec, ...] = Field(min_length=1)
    charge: Annotated[int, Field(strict=True, ge=0, le=118)]
    kind: SpeciesKind
    mass_amu: NoBoolFloat | None = Field(default=None, gt=0.0, le=1.0e4)

    @model_validator(mode="before")
    @classmethod
    def _normalize_single_element_input(cls, data: Any) -> Any:
        if isinstance(data, dict) and "elements" not in data and "element" in data:
            legacy = dict(data)
            element = legacy.pop("element")
            atomic_number = legacy.pop("atomic_number", None)
            atom_count = legacy.pop("neutral_atom_count", 1)
            if atomic_number is None:
                raise ValueError("single-element species requires atomic_number")
            legacy["elements"] = (
                {
                    "element": element,
                    "atomic_number": atomic_number,
                    "count": atom_count,
                },
            )
            return legacy
        return data

    @model_validator(mode="after")
    def _validate_stoichiometry_and_charge(self) -> Self:
        symbols = [item.element for item in self.elements]
        if len(symbols) != len(set(symbols)):
            raise ValueError("species elements must not contain duplicate element symbols")
        total_atomic_number = sum(item.atomic_number * item.count for item in self.elements)
        total_atoms = sum(item.count for item in self.elements)
        if self.charge > total_atomic_number:
            raise ValueError("species charge cannot exceed total nuclear charge")
        if self.kind == "atom":
            if total_atoms != 1 or self.charge != 0:
                raise ValueError("kind='atom' requires one neutral atom")
        elif self.kind == "ion":
            if self.charge < 1:
                raise ValueError("kind='ion' requires charge >= 1")
        elif self.kind == "molecule":
            if total_atoms < 2:
                raise ValueError("kind='molecule' requires at least two atoms")
            if self.charge != 0:
                raise ValueError("charged molecular species must use kind='ion'")
        return self

    @property
    def neutral_atom_count(self) -> int:
        """Total atom count (legacy single-element compatibility property)."""
        return sum(item.count for item in self.elements)

    @property
    def atomic_number(self) -> int:
        """Total nuclear charge of the neutral stoichiometric unit."""
        return sum(item.atomic_number * item.count for item in self.elements)

    @property
    def element(self) -> str:
        """Single element symbol for atomic species; formula string for multi-element species."""
        if len(self.elements) == 1 and self.elements[0].count == 1:
            return self.elements[0].element
        return self.formula

    @property
    def formula(self) -> str:
        base = "".join(
            f"{item.element}{'' if item.count == 1 else item.count}" for item in self.elements
        )
        if self.charge <= 0:
            return base
        return base + ("+" * self.charge if self.charge <= 3 else f"+{self.charge}")

    def element_counts(self) -> dict[str, int]:
        return {item.element: item.count for item in self.elements}


class ScientificSourceSpec(StrictModel):
    """Strict provenance and admission record for one scientific data source.

    ``scientific_review_status`` is the admission authority; the legacy
    ``synthetic_fixture`` constructor flag is normalized into that status and is
    not a separate free bypass.  Omitting it leaves the source
    ``pending_review``.  Real external data require reviewed license, complete
    state mapping, declared non-synthetic units/applicability/uncertainty,
    citation, review reference and review-record digest before
    ``admitted_for_scientific_use`` is true; file-backed verification remains
    an external admission-ledger responsibility.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    source_id: Identifier
    source_version: Identifier
    access_date: date
    source_hash: Sha256Digest
    license_status: LicenseStatus
    scientific_review_status: SourceReviewStatus = "pending_review"
    state_mapping_status: StateMappingStatus = "not_applicable"
    review_reference: str | None = Field(default=None, max_length=500)
    review_record_hash: Sha256Digest | None = None
    units: str = Field(
        default="normalized fixture units: eV, m, m^-2, m^-3, s^-1, W m^-2 sr^-1 m^-1",
        min_length=1,
        max_length=500,
    )
    applicability: str = Field(
        default="synthetic architecture validation only",
        min_length=1,
        max_length=1000,
    )
    uncertainty_declaration: str = Field(
        default="synthetic fixture: no experimental uncertainty claimed",
        min_length=1,
        max_length=1000,
    )
    citation: str | None = Field(default=None, max_length=500)

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_synthetic_flag(cls, data: Any) -> Any:
        if isinstance(data, dict) and "synthetic_fixture" in data:
            legacy = dict(data)
            flag = legacy.pop("synthetic_fixture")
            if not isinstance(flag, bool):
                raise ValueError("synthetic_fixture must be a boolean")
            if flag:
                legacy.setdefault("scientific_review_status", "synthetic_fixture")
            else:
                legacy.setdefault("scientific_review_status", "pending_review")
            return legacy
        return data

    @model_validator(mode="after")
    def _validate_review_admission(self) -> Self:
        if self.license_status is LicenseStatus.RESTRICTED:
            raise ValueError("restricted data cannot be admitted into a scientific catalog")
        for name in ("units", "applicability", "uncertainty_declaration"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} must be a non-empty declaration")
        if self.scientific_review_status == "synthetic_fixture":
            if self.state_mapping_status not in ("not_applicable", "complete"):
                raise ValueError(
                    "synthetic fixture state mapping must be not_applicable or complete"
                )
        else:
            if self.scientific_review_status == "reviewed":
                if self.license_status is not LicenseStatus.REVIEWED:
                    raise ValueError("reviewed real source requires license_status='reviewed'")
                if self.state_mapping_status != "complete":
                    raise ValueError(
                        "reviewed real source requires state_mapping_status='complete'"
                    )
                if not (self.review_reference and self.review_reference.strip()):
                    raise ValueError("reviewed real source requires a non-empty review_reference")
                if self.review_record_hash is None:
                    raise ValueError(
                        "reviewed real source requires a review_record_hash tied to its "
                        "admission/review ledger"
                    )
                if not (self.citation and self.citation.strip()):
                    raise ValueError("reviewed real source requires a citation")
                for name in ("units", "applicability", "uncertainty_declaration", "citation"):
                    text = str(getattr(self, name)).lower()
                    if "synthetic" in text or "fixture" in text:
                        raise ValueError(
                            f"reviewed real source {name} must not use synthetic fixture "
                            "declarations"
                        )
        return self

    @property
    def synthetic_fixture(self) -> bool:
        return self.scientific_review_status == "synthetic_fixture"

    @property
    def admitted_for_scientific_use(self) -> bool:
        if self.synthetic_fixture:
            return True
        return (
            self.scientific_review_status == "reviewed"
            and self.license_status is LicenseStatus.REVIEWED
            and self.state_mapping_status == "complete"
            and bool(self.review_reference and self.review_reference.strip())
            and self.review_record_hash is not None
        )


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


class SpeciesAtomicDataSpec(StrictModel):
    """Typed per-species constants for physical broadening (no implicit Ar fallback)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species_id: SpeciesId
    mass_amu: NoBoolFloat = Field(gt=0.0, le=1.0e4)
    ionization_energy_eV: NoBoolFloat = Field(gt=0.0, le=1.0e3)
    core_charge: NoBoolFloat = Field(gt=0.0, le=118.0)
    static_polarizability_m3: NoBoolFloat | None = Field(default=None, gt=0.0, le=1.0e-27)
    source_id: Identifier
    units: str = Field(default="u; eV; elementary charge; m^3", min_length=1, max_length=300)
    applicability: str = Field(
        default="species broadening data applicability not specified", min_length=1, max_length=1000
    )
    uncertainty_declaration: str = Field(
        default="uncertainty not separately declared", min_length=1, max_length=1000
    )


class LineStarkDataSpec(StrictModel):
    """Line-specific semi-empirical Stark reference parameters from an explicit source."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    stark_id: Identifier
    transition_id: Identifier
    species_id: SpeciesId
    reference_hwhm_m: NoBoolFloat = Field(gt=0.0, le=1.0e-3)
    reference_nstar: NoBoolFloat = Field(gt=0.0, le=100.0)
    reference_electron_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e26)
    reference_electron_temperature_eV: NoBoolFloat = Field(gt=0.0, le=100.0)
    temperature_exponent: NoBoolFloat = Field(ge=-2.0, le=2.0)
    source_id: Identifier
    units: str = Field(default="m; dimensionless; m^-3; eV", min_length=1, max_length=300)
    applicability: str = Field(
        default="line Stark scaling applicability not specified", min_length=1, max_length=1000
    )
    uncertainty_declaration: str = Field(
        default="uncertainty not separately declared", min_length=1, max_length=1000
    )


class CollisionPairDataSpec(StrictModel):
    """Emitter-perturber van der Waals collision pair data (impact approximation)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    pair_id: Identifier
    emitter_species_id: SpeciesId
    perturber_species_id: SpeciesId
    perturber_static_polarizability_m3: NoBoolFloat = Field(gt=0.0, le=1.0e-27)
    source_id: Identifier
    units: str = Field(default="m^3; u (from species definitions)", min_length=1, max_length=300)
    applicability: str = Field(
        default="neutral perturber impact approximation", min_length=1, max_length=1000
    )
    uncertainty_declaration: str = Field(
        default="uncertainty not separately declared", min_length=1, max_length=1000
    )


class ContinuumSpeciesDataSpec(StrictModel):
    """Species-specific electron-ion continuum parameters (no Ar default reuse)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    continuum_id: Identifier
    species_id: SpeciesId
    effective_ion_charge: NoBoolFloat = Field(gt=0.0, le=118.0)
    gaunt_ff: NoBoolFloat = Field(gt=0.0, le=10.0)
    biberman_xi_fb: NoBoolFloat = Field(gt=0.0, le=10.0)
    source_id: Identifier
    units: str = Field(
        default="dimensionless; m^3 continuum parameters", min_length=1, max_length=300
    )
    applicability: str = Field(
        default="continuum applicability not specified", min_length=1, max_length=1000
    )
    uncertainty_declaration: str = Field(
        default="uncertainty not separately declared", min_length=1, max_length=1000
    )


class SpeciesPhysicsDataSpec(StrictModel):
    """Strictly typed species physics data bundle attached to a species catalog."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    atomic_data: tuple[SpeciesAtomicDataSpec, ...] = ()
    line_stark_data: tuple[LineStarkDataSpec, ...] = ()
    collision_pairs: tuple[CollisionPairDataSpec, ...] = ()
    continuum_data: tuple[ContinuumSpeciesDataSpec, ...] = ()

    @model_validator(mode="after")
    def _unique_records(self) -> Self:
        for label, ids in (
            ("atomic_data species_id", [item.species_id for item in self.atomic_data]),
            ("stark_id", [item.stark_id for item in self.line_stark_data]),
            ("transition_id", [item.transition_id for item in self.line_stark_data]),
            ("pair_id", [item.pair_id for item in self.collision_pairs]),
            (
                "collision pair",
                [
                    (item.emitter_species_id, item.perturber_species_id)
                    for item in self.collision_pairs
                ],
            ),
            ("continuum_id", [item.continuum_id for item in self.continuum_data]),
            ("continuum species_id", [item.species_id for item in self.continuum_data]),
        ):
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate species physics data record: {label}")
        return self

    def atomic_data_for(self, species_id: str) -> SpeciesAtomicDataSpec | None:
        for item in self.atomic_data:
            if item.species_id == species_id:
                return item
        return None

    def stark_data_for(self, transition_id: str) -> LineStarkDataSpec | None:
        for item in self.line_stark_data:
            if item.transition_id == transition_id:
                return item
        return None

    def collision_pair_for(self, emitter_species_id: str) -> CollisionPairDataSpec | None:
        matches = [
            item for item in self.collision_pairs if item.emitter_species_id == emitter_species_id
        ]
        if len(matches) > 1:
            raise ValueError(
                f"multiple collision pairs declared for emitter {emitter_species_id!r}; "
                "explicit perturber selection is required"
            )
        return matches[0] if matches else None

    def continuum_data_for(self, species_id: str) -> ContinuumSpeciesDataSpec | None:
        for item in self.continuum_data:
            if item.species_id == species_id:
                return item
        return None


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
        "excitation",
        "deexcitation",
        "ionization",
        "recombination",
        "dissociation",
        "charge_exchange",
        "radiative_decay",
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

    schema_version: Literal["species-catalog/1.1.0"] = "species-catalog/1.1.0"
    catalog_id: Identifier
    sources: tuple[ScientificSourceSpec, ...] = Field(min_length=1)
    species: tuple[SpeciesDefinition, ...] = Field(min_length=1)
    states: tuple[ParticleStateSpec, ...] = Field(min_length=1)
    transitions: tuple[RadiativeTransitionSpec, ...] = ()
    processes: tuple[ProcessStepSpec, ...] = ()
    physics_data: SpeciesPhysicsDataSpec | None = None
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
        sources = {item.source_id: item for item in self.sources}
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
            energy_gap_eV = float(upper.energy_eV) - float(lower.energy_eV)
            photon_energy_eV = HC_EV_M / float(transition.wavelength_m)
            if abs(photon_energy_eV - energy_gap_eV) > max(0.03, 0.03 * energy_gap_eV):
                raise ValueError(
                    f"transition {transition.transition_id} wavelength and level-energy "
                    "difference are inconsistent"
                )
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
                reactant_species = species[reactant_state.species_id]
                reactant_charge += reactant_species.charge * term.stoichiometry
                for element, count in reactant_species.element_counts().items():
                    reactant_elements[element] = (
                        reactant_elements.get(element, 0) + count * term.stoichiometry
                    )
            for term in process.products:
                product_state = states.get(term.state_id)
                if product_state is None:
                    raise ValueError(f"process {process.process_id} references unknown state")
                product_species = species[product_state.species_id]
                product_charge += product_species.charge * term.stoichiometry
                for element, count in product_species.element_counts().items():
                    product_elements[element] = (
                        product_elements.get(element, 0) + count * term.stoichiometry
                    )
            if reactant_elements != product_elements:
                raise ValueError(f"process {process.process_id} violates element conservation")
            if reactant_charge != product_charge - process.electron_change:
                raise ValueError(f"process {process.process_id} violates charge conservation")
        if self.physics_data is not None:
            data = self.physics_data
            transitions = {item.transition_id: item for item in self.transitions}
            for atomic_record in data.atomic_data:
                if atomic_record.species_id not in species:
                    raise ValueError("species atomic data references unknown species")
                if atomic_record.source_id not in sources:
                    raise ValueError("species atomic data references unknown source_id")
            for stark_record in data.line_stark_data:
                if stark_record.species_id not in species:
                    raise ValueError("line Stark data references unknown species")
                stark_transition = transitions.get(stark_record.transition_id)
                if stark_transition is None:
                    raise ValueError("line Stark data references unknown transition")
                if stark_transition.species_id != stark_record.species_id:
                    raise ValueError("line Stark data species must match transition species")
                if stark_record.source_id not in sources:
                    raise ValueError("line Stark data references unknown source_id")
            for pair_record in data.collision_pairs:
                if pair_record.emitter_species_id not in species or (
                    pair_record.perturber_species_id not in species
                ):
                    raise ValueError("collision pair references unknown species")
                if pair_record.source_id not in sources:
                    raise ValueError("collision pair references unknown source_id")
            for continuum_record in data.continuum_data:
                if continuum_record.species_id not in species:
                    raise ValueError("continuum data references unknown species")
                if continuum_record.source_id not in sources:
                    raise ValueError("continuum data references unknown source_id")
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


class BoltzmannPartitionPopulationComponent(StrictModel):
    """Per-species Boltzmann number-density distribution with an explicit normalization scope."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["boltzmann_partition"] = "boltzmann_partition"
    species_id: SpeciesId
    excitation_temperature_eV: NoBoolFloat = Field(gt=0.1, le=20.0)
    species_number_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e28)
    line_of_sight_m: NoBoolFloat = Field(gt=0.0, le=100.0)
    normalization_state_ids: tuple[Identifier, ...] = Field(min_length=1)
    selected_upper_state_ids: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def _unique_state_sets(self) -> Self:
        for name, values in (
            ("normalization_state_ids", self.normalization_state_ids),
            ("selected_upper_state_ids", self.selected_upper_state_ids),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"{name} must be unique")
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
    BoltzmannSpeciesPopulationComponent
    | BoltzmannPartitionPopulationComponent
    | PrescribedStatePopulationComponent,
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

    def density_of(self, species_id: str) -> float:
        for entry in self.species_densities:
            if entry.species_id == species_id:
                return float(entry.number_density_m3)
        return 0.0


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

    def component_or_none(self, species_id: str) -> SpeciesPopulationComponent | None:
        for component in self.components:
            if component.species_id == species_id:
                return component
        return None


__all__ = [
    "BoltzmannPartitionPopulationComponent",
    "BoltzmannSpeciesPopulationComponent",
    "CollisionPairDataSpec",
    "ContinuumSpeciesDataSpec",
    "ElementCountSpec",
    "LineStarkDataSpec",
    "ParticleInventorySpec",
    "ParticleStateSpec",
    "PrescribedStatePopulationComponent",
    "ProcessStepSpec",
    "ProcessTermSpec",
    "RadiativeTransitionSpec",
    "ScientificSourceSpec",
    "SpeciesAtomicDataSpec",
    "SpeciesCatalogSpec",
    "SpeciesDefinition",
    "SpeciesDensityEntry",
    "SpeciesIndependentPopulationSpec",
    "SpeciesPhysicsDataSpec",
    "StatePopulationEntry",
]
