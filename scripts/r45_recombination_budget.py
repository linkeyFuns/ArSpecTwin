"""Measure the frozen 560-state Ar I recombination and 811.75 nm budgets."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from math import fsum
from pathlib import Path

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.kinetics.population_flux_budget import population_flux_budget
from arspectwin.kinetics.system import RateProcess
from arspectwin.schemas import AtomicLevel
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model

GROUND = "ArI:T01"
FOUR_S = frozenset(f"ArI:T{i:02d}" for i in range(2, 6))
LINE_ID = "rad:ArI:T07->ArI:T02"
UPPER = "ArI:T07"


SUPERLEVEL_N = re.compile(r"(?<!\d)n=(\d+)_(\d+)\b")


def neutral_shell(level: AtomicLevel) -> str:
    if level.level_id == GROUND:
        return "ground"
    if level.level_id in FOUR_S:
        return "4s"
    configuration = level.configuration or ""
    # Superlevels cover unresolved principal-quantum-number ranges; keep them separate
    # from explicit levels instead of falling back to the inner-shell quantum number.
    superlevel = SUPERLEVEL_N.search(configuration)
    if superlevel:
        return f"Rydberg_superlevel_n{superlevel.group(1)}_{superlevel.group(2)}"
    # Explicit configurations retain the last orbital and its principal quantum number.
    orbitals = re.findall(r"(?<!\d)(\d{1,2})[spdfghik]\d*(?=$|[.\s)])", configuration)
    if not orbitals:
        return "shell_unresolved"
    n = int(orbitals[-1])
    return f"Rydberg_n{n}" if n >= 6 else "low_excited_n_lt_6"


def solve_scaled(matrix: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    scale = np.max(np.abs(matrix), axis=1)
    if np.any(scale <= 0):
        raise ValueError("budget requires nonempty balance rows")
    return np.linalg.solve(matrix / scale[:, None], rhs / scale[:, None])


def condition_budget(
    dataset: AtomicKineticDataset, te: float, ne: float, total: float,
) -> dict[str, object]:
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=total)
    require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
    ids = solved["state_ids"]
    index = {sid: i for i, sid in enumerate(ids)}
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    m = solved["matrix"]
    pop = solved["population_array_m3"]
    neutral = [i for i, sid in enumerate(ids) if levels[sid].species == "ArI"]
    excited = [i for i in neutral if ids[i] not in FOUR_S | {GROUND}]
    row = {i: j for j, i in enumerate(excited)}
    a = m[np.ix_(excited, excited)]
    rhs: defaultdict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(excited)))
    weights = {"s-1": 1.0, "m3/s": ne, "m6/s": ne * ne}
    recombination = []
    ionization = []
    line_processes = []

    for p, evaluation in zip(dataset.processes, solved["rate_evaluations"], strict=True):
        i, j = index[p.from_level_id], index[p.to_level_id]
        rate = evaluation.coefficient_si * weights[evaluation.canonical_unit]
        flux = float(pop[i] * rate)
        from_species, to_species = levels[ids[i]].species, levels[ids[j]].species
        if from_species == "ArII" and to_species == "ArI":
            mechanism = p.recombination_mechanism or "unclassified"
            shell = neutral_shell(levels[ids[j]])
            recombination.append({
                "process_id": p.process_id, "source_id": p.source_id, "mechanism": mechanism,
                "from": ids[i], "to": ids[j], "configuration": levels[ids[j]].configuration,
                "target_energy_eV": levels[ids[j]].energy_eV,
                "target_J": levels[ids[j]].j_value,
                "target_term": levels[ids[j]].term,
                "shell": shell, "rate_s-1": rate, "flux_m-3_s-1": flux,
            })
            if j in row:
                mode = "direct" if ids[j] == UPPER else "via_excited_network"
                rhs[f"{mechanism}/{mode}"][row[j]] += flux
        elif from_species == "ArI" and to_species != "ArI":
            ionization.append(flux)
        elif j in row and i not in row:
            bucket = neutral_shell(levels[ids[i]]) if from_species == "ArI" else from_species
            rhs[f"excitation_from/{bucket}"][row[j]] += flux
        if UPPER in (ids[i], ids[j]):
            line_processes.append(
                RateProcess(p.process_id, ids[i], ids[j], rate, p.source_id, p.kind)
            )

    line = next(t for t in dataset.snapshot.transitions if t.transition_id == LINE_ID)
    for t in dataset.snapshot.transitions:
        i, j = index[t.upper_level_id], index[t.lower_level_id]
        if j in row and i not in row:
            rhs["radiation_from_boundary"][row[j]] += t.einstein_a_s * pop[i]
        if UPPER in (ids[i], ids[j]):
            line_processes.append(RateProcess(
                t.transition_id, ids[i], ids[j], t.einstein_a_s, t.source_id, "radiative",
            ))

    tagged = solve_scaled(-a, np.column_stack(tuple(rhs.values())))
    reconstructed = tagged.sum(axis=1)
    if not np.allclose(reconstructed, pop[excited], rtol=3e-5, atol=1e-13 * max(pop[excited])):
        max_error = np.max(np.abs(reconstructed - pop[excited]))
        raise ValueError(
            f"excited-state source decomposition failed, max error {max_error:.3g} m^-3"
        )
    upper_row = row[index[UPPER]]
    photons = {
        tag: float(tagged[upper_row, k]) * line.einstein_a_s for k, tag in enumerate(rhs)
    }
    out = population_flux_budget(ids, pop / total, tuple(line_processes), UPPER)
    grouped: defaultdict[tuple[str, str], list[float]] = defaultdict(list)
    for rec in recombination:
        grouped[rec["shell"], rec["mechanism"]].append(rec["flux_m-3_s-1"])
    gross_return = fsum(rec["flux_m-3_s-1"] for rec in recombination)
    gross_loss = fsum(ionization)
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total,
        "fractions": solved["fractions"],
        "numerical_acceptance": solved["solution_acceptance"],
        "matrix_normalized_residual": solved["relative_residual"],
        "neutral_loss_m-3_s-1": gross_loss,
        "ArII_to_ArI_return_m-3_s-1": gross_return,
        "neutral_balance_relative": (gross_return - gross_loss) / max(gross_loss, gross_return),
        "capture_by_shell_and_mechanism": [
            {"shell": shell, "mechanism": method, "flux_m-3_s-1": fsum(flux),
             "share_of_gross_return": fsum(flux) / gross_return}
            for (shell, method), flux in sorted(grouped.items())
        ],
        "capture_channels": sorted(recombination, key=lambda rec: -rec["flux_m-3_s-1"]),
        "line": {
            "transition_id": LINE_ID,
            "upper_level_id": UPPER,
            "photons_m-3_s-1": float(pop[index[UPPER]]) * line.einstein_a_s,
            "photons_by_last_boundary_source_m-3_s-1": photons,
            "PEC_by_last_boundary_source_m3_s": {
                tag: value / (ne * float(pop[neutral].sum())) for tag, value in photons.items()
            },
            "population_flux_relative_imbalance": out.relative_imbalance,
            "top_immediate_feeders": [
                {"process_id": p.process_id, "from": p.from_state, "source_id": p.process_group,
                 "mechanism": p.process_type, "share_of_inflow": p.direction_share}
                for p in sorted(out.contributions, key=lambda p: -p.direction_share)
                if p.direction == "in"
            ][:20],
        },
    }


def halve_rr_controls(dataset: AtomicKineticDataset, baseline: dict[str, object]) -> list[dict]:
    """Measure one-factor sensitivity of the existing low-density RR network."""
    shells = {level.level_id: neutral_shell(level) for level in dataset.snapshot.levels}
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    groups = {
        "ground": {"ground"}, "4s": {"4s"}, "low_excited": {"low_excited_n_lt_6"},
        "Rydberg": {shell for shell in shells.values() if shell.startswith("Rydberg_n")},
        "Rydberg_superlevel": {
            shell for shell in shells.values() if shell.startswith("Rydberg_superlevel_")
        },
    }
    results = []
    for label, included in groups.items():
        edited = {
            p.process_id for p in dataset.processes
            if p.recombination_mechanism == "radiative"
            and shells[p.to_level_id] in included
            and levels[p.from_level_id].species == "ArII"
            and levels[p.to_level_id].species == "ArI"
        }
        variant = dataset.model_copy(update={"processes": tuple(
            p.model_copy(update={"values": tuple(v * 0.5 for v in p.values)})
            if p.process_id in edited else p for p in dataset.processes
        )})
        result = solve_atomic_kinetic_dataset(
            variant, te_eV=1.0, ne_m3=1e16, total_ar_m3=1e18,
        )
        require_solution_acceptance(result["solution_acceptance"], mode="fixed_ne")
        results.append({
            "halved_ground_doublet_and_excited_parent_RR_into": label,
            "rate_count": len(edited),
            "fractions": result["fractions"],
            "baseline_fractions": baseline["fractions"],
        })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    model = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    conditions = [condition_budget(model.dataset, 1.0, ne, 1e18) for ne in (1e16, 1e18)]
    result = {
        "model_id": model.entry["model_id"],
        "dataset_sha256": model.entry["dataset_sha256"],
        "scope": "Frozen model flux attribution at steady-state ground/4s reservoir populations. "
        "Recapture into a reservoir is counted in gross recombination. Its later excitation "
        "is assigned to that reservoir. No attribution is inferred across that boundary.",
        "conditions": conditions,
        "low_density_single_factor_RR_controls": halve_rr_controls(model.dataset, conditions[0]),
    }
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
