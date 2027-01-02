"""Signed particle and atomic internal energy accounting for a solved DCMS matrix."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import fsum

from scipy.constants import elementary_charge

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.rate_evaluation import RateEvaluation
from arspectwin.kinetics.system import RateProcess

KNOWN_LEDGER_PROCESS_GROUPS: frozenset[str] = frozenset({
    "excitation",
    "deexcitation",
    "collisional_mixing",
    "ionization",
    "three_body",
    "radiative",
    "dielectronic",
    "effective",
    "bound_bound",
    "dcms_wall_ion_recycling",
    "dcms_wall_metastable_quenching",
})


@dataclass(frozen=True)
class DCMSLedger:
    species_residual_m3_s: dict[str, float]
    nucleus_residual_m3_s: float
    charge_flux_m3_s: dict[str, float]
    atomic_energy_W_m3: dict[str, float]
    atomic_energy_residual_W_m3: float
    atomic_energy_relative_residual: float
    charge_density_m3: float
    recombination_flux_m3_s: dict[str, float]
    process_groups_present: tuple[str, ...] = ()
    unaccounted_process_groups: tuple[str, ...] = ()
    ledger_process_groups_complete: bool = True


def dcms_ledger(
    dataset: AtomicKineticDataset,
    *,
    populations_m3: Mapping[str, float],
    ne_m3: float,
    energy_offsets_eV: Mapping[int, float],
    evaluations: Sequence[RateEvaluation],
    escape_factors: Mapping[str, float],
    wall_processes: Sequence[RateProcess],
) -> DCMSLedger:
    """Project the signed process fluxes onto nuclei, ion charge and atomic energy in SI."""
    species = {level.level_id: level.species for level in dataset.snapshot.levels}
    charge = {item.species_id: item.charge for item in dataset.species}
    energies = {
        level.level_id: level.energy_eV + energy_offsets_eV[charge[level.species]]
        for level in dataset.snapshot.levels
    }
    by_species: dict[str, list[float]] = {name: [] for name in charge}
    by_charge: dict[str, list[float]] = defaultdict(list)
    by_energy: dict[str, list[float]] = defaultdict(list)
    captured: dict[str, list[float]] = defaultdict(list)

    def add(group: str, initial: str, final: str, rate_s: float) -> None:
        flux = populations_m3[initial] * rate_s
        start, end = species[initial], species[final]
        if start != end:
            by_species[start].append(-flux)
            by_species[end].append(flux)
            by_charge[group].append((charge[end] - charge[start]) * flux)
        by_energy[group].append((energies[final] - energies[initial]) * flux * elementary_charge)

    for process, rate in zip(dataset.processes, evaluations, strict=True):
        initial, final = process.from_level_id, process.to_level_id
        if process.kind == "ionization" and energies[final] <= energies[initial]:
            raise ValueError(f"nonpositive common-reference ionization gap: {process.process_id}")
        rate_s = rate.per_second(ne_m3)
        group = process.recombination_mechanism or process.kind
        add(group, initial, final, rate_s)
        if process.recombination_mechanism is not None:
            captured[group].append(populations_m3[initial] * rate_s)
    for line in dataset.snapshot.transitions:
        add(
            "bound_bound",
            line.upper_level_id,
            line.lower_level_id,
            line.einstein_a_s * escape_factors.get(line.transition_id, 1.0),
        )
    for wall in wall_processes:
        if wall.to_state is None:
            raise ValueError("DCMS ledger requires wall recycling to a represented state")
        add(wall.process_group, wall.from_state, wall.to_state, wall.rate_s)
    energy = {key: fsum(values) for key, values in by_energy.items()}
    residual = fsum(energy.values())
    present_groups = tuple(sorted(energy))
    unaccounted_groups = tuple(
        group for group in present_groups if group not in KNOWN_LEDGER_PROCESS_GROUPS
    )
    return DCMSLedger(
        species_residual_m3_s={key: fsum(values) for key, values in by_species.items()},
        nucleus_residual_m3_s=fsum(value for values in by_species.values() for value in values),
        charge_flux_m3_s={key: fsum(values) for key, values in by_charge.items()},
        atomic_energy_W_m3=energy,
        atomic_energy_residual_W_m3=residual,
        atomic_energy_relative_residual=abs(residual) / (fsum(map(abs, energy.values())) or 1.0),
        charge_density_m3=fsum(
            charge[species[key]] * value for key, value in populations_m3.items()
        ),
        recombination_flux_m3_s={key: fsum(values) for key, values in captured.items()},
        process_groups_present=present_groups,
        unaccounted_process_groups=unaccounted_groups,
        ledger_process_groups_complete=len(unaccounted_groups) == 0,
    )
