"""L0 contracts for level-resolved kinetics, separate from legacy source snapshots."""

from __future__ import annotations

from itertools import pairwise
from math import isfinite
from typing import Annotated, Literal

from pydantic import Field, model_validator

from arspectwin.schemas import AtomicSnapshot, StrictModel

Nonnegative = Annotated[float, Field(strict=True, ge=0.0, allow_inf_nan=False)]
Positive = Annotated[float, Field(strict=True, gt=0.0, allow_inf_nan=False)]
Identifier = Annotated[str, Field(pattern=r"^\S(?:.*\S)?$")]
ProcessKind = Literal["excitation", "deexcitation", "ionization", "recombination"]
QuantityKind = Literal[
    "cross_section", "collision_strength", "effective_collision_strength",
    "maxwellian_rate", "maxwellian_three_body_rate", "effective_cr_rate",
]
TableUnit = Literal["1", "m2", "cm2", "m3/s", "cm3/s", "m6/s", "cm6/s"]
RecombinationMechanism = Literal["radiative", "dielectronic", "three_body", "effective"]

_UNITS: dict[QuantityKind, tuple[str, ...]] = {
    "cross_section": ("m2", "cm2"),
    "collision_strength": ("1",),
    "effective_collision_strength": ("1",),
    "maxwellian_rate": ("m3/s", "cm3/s"),
    "maxwellian_three_body_rate": ("m6/s", "cm6/s"),
    "effective_cr_rate": ("m3/s", "cm3/s"),
}
_TO_SI = {"cm2": 1e-4, "cm3/s": 1e-6, "cm6/s": 1e-12}


class KineticSpecies(StrictModel):
    """Monoatomic species. The charge number is in elementary-charge units."""

    species_id: Identifier
    element: Annotated[str, Field(pattern=r"^[A-Z][a-z]?$", strict=True)]
    atomic_number: Annotated[int, Field(strict=True, ge=1, le=118)]
    charge: Annotated[int, Field(strict=True, ge=0)]

    @model_validator(mode="after")
    def validate_charge(self) -> KineticSpecies:
        if self.charge > self.atomic_number:
            raise ValueError("charge number cannot exceed the atomic number")
        return self


class KineticProcess(StrictModel):
    """Tabulation using an increasing eV grid and optional m⁻³ density columns.

    Energy-resolved quantities use incident energy. Thermally averaged quantities
    use electron temperature expressed in energy units. Values are row-major.
    """

    process_id: Identifier
    from_level_id: Identifier
    to_level_id: Identifier
    kind: ProcessKind
    recombination_mechanism: RecombinationMechanism | None = None
    quantity: QuantityKind
    unit: TableUnit
    axis: Literal["electron_energy_eV", "electron_temperature_eV"]
    grid_eV: Annotated[tuple[Nonnegative, ...], Field(min_length=1)]
    density_grid_m3: tuple[Positive, ...] = ()
    values: Annotated[tuple[Nonnegative, ...], Field(min_length=1)]
    source_id: Identifier

    @model_validator(mode="after")
    def validate_measure(self) -> KineticProcess:
        if self.unit not in _UNITS[self.quantity]:
            raise ValueError("units do not match kinetic quantity")
        energy_resolved = self.quantity in ("cross_section", "collision_strength")
        if energy_resolved != (self.axis == "electron_energy_eV"):
            raise ValueError("kinetic quantity does not match its axis")
        if not energy_resolved and self.grid_eV[0] <= 0:
            raise ValueError("electron temperature must be positive")
        if any(a >= b for a, b in pairwise(self.grid_eV)) or any(
            a >= b for a, b in pairwise(self.density_grid_m3)
        ):
            raise ValueError("kinetic axes must increase strictly")
        if bool(self.density_grid_m3) != (self.quantity == "effective_cr_rate"):
            raise ValueError("only effective CR tables require an electron density grid")
        if len(self.values) != len(self.grid_eV) * max(1, len(self.density_grid_m3)):
            raise ValueError("kinetic values do not match the tabulation shape")
        if (self.kind == "recombination") != (self.recombination_mechanism is not None):
            raise ValueError("recombination requires an explicit mechanism")
        if (self.quantity == "maxwellian_three_body_rate") != (
            self.recombination_mechanism == "three_body"
        ):
            raise ValueError("three-body recombination requires a three-body rate")
        if self.quantity == "effective_cr_rate" and self.kind not in (
            "ionization", "recombination",
        ):
            raise ValueError("effective particle rates require a charge-changing process")
        if self.kind == "recombination" and (
            (self.quantity == "effective_cr_rate") != (self.recombination_mechanism == "effective")
        ):
            raise ValueError("effective recombination requires an effective particle-rate table")
        return self

    def values_si(self) -> tuple[float, ...]:
        """Return values in the corresponding SI unit without changing representation."""
        factor = _TO_SI.get(self.unit, 1.0)
        values = tuple(value * factor for value in self.values)
        if any(
            not isfinite(si) or (raw > 0 and si == 0)
            for raw, si in zip(self.values, values, strict=True)
        ):
            raise ValueError("kinetic unit conversion is not representable")
        return values


class LevelMapping(StrictModel):
    """Evidence-based mapping for a source level, never a nearest-energy guess."""

    source_id: Identifier
    source_level_id: Identifier
    candidates: tuple[Identifier, ...]
    evidence: Identifier
    review_reference: Identifier | None = None

    @model_validator(mode="after")
    def validate_mapping(self) -> LevelMapping:
        if len(set(self.candidates)) != len(self.candidates):
            raise ValueError("duplicate level mapping candidates")
        if self.review_reference is not None and len(self.candidates) != 1:
            raise ValueError("level approval requires one target")
        return self

    @property
    def status(self) -> Literal["missing", "ambiguous", "unique"]:
        if not self.candidates:
            return "missing"
        return "unique" if len(self.candidates) == 1 and self.review_reference else "ambiguous"


class AtomicKineticDataset(StrictModel):
    """Normalized kinetics and canonical atomic levels/radiative transitions."""

    schema_version: Literal["atomic-kinetics/1"]
    origin: Literal["synthetic", "external"]
    snapshot: AtomicSnapshot
    species: Annotated[tuple[KineticSpecies, ...], Field(min_length=1)]
    processes: tuple[KineticProcess, ...]
    mappings: tuple[LevelMapping, ...] = ()

    @model_validator(mode="after")
    def validate_links(self) -> AtomicKineticDataset:
        levels = {level.level_id: level for level in self.snapshot.levels}
        species = {item.species_id: item for item in self.species}
        sources = {item.source_id for item in self.snapshot.sources}
        if len(species) != len(self.species) or len({
            (s.element, s.charge) for s in self.species
        }) != len(species):
            raise ValueError("duplicate atomic species or charge state")
        element_ids = {(s.element, s.atomic_number) for s in species.values()}
        element_symbols = {symbol for symbol, _ in element_ids}
        atomic_numbers = {number for _, number in element_ids}
        if len(element_ids) != len(element_symbols) or len(element_ids) != len(atomic_numbers):
            raise ValueError("inconsistent atomic number and element identity")
        if set(species) != {level.species for level in levels.values()}:
            raise ValueError("declared species must match the species represented by the levels")
        process_ids = {p.process_id for p in self.processes}
        if len(process_ids) != len(self.processes) or process_ids & {
            transition.transition_id for transition in self.snapshot.transitions
        }:
            raise ValueError("duplicate kinetic or radiative process ID")
        for p in self.processes:
            if p.source_id not in sources or not {p.from_level_id, p.to_level_id} <= levels.keys():
                raise ValueError(f"unknown process source or level: {p.process_id}")
            lower, upper = levels[p.from_level_id], levels[p.to_level_id]
            initial, final = species[lower.species], species[upper.species]
            charge_change = {
                "excitation": 0, "deexcitation": 0, "ionization": 1, "recombination": -1,
            }[p.kind]
            if initial.element != final.element or final.charge - initial.charge != charge_change:
                raise ValueError(f"process violates element or charge identity: {p.process_id}")
            if (p.kind == "excitation" and upper.energy_eV <= lower.energy_eV) or (
                p.kind == "deexcitation" and upper.energy_eV >= lower.energy_eV
            ):
                raise ValueError(f"process direction conflicts with energy levels: {p.process_id}")
        mapping_keys = {(m.source_id, m.source_level_id) for m in self.mappings}
        if len(mapping_keys) != len(self.mappings):
            raise ValueError("duplicate source level mapping")
        approved_targets: set[tuple[str, str]] = set()
        for m in self.mappings:
            if m.source_id not in sources or not set(m.candidates) <= levels.keys():
                raise ValueError("level mapping references an unknown source or target")
            if m.status == "unique":
                target = (m.source_id, m.candidates[0])
                if target in approved_targets:
                    raise ValueError("approved mappings within each source must be one-to-one")
                approved_targets.add(target)
        return self
