"""Analyze fixed-density process response and n=11–15 pathways on matched CR cuts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import slice_dataset
from arspectwin.kinetics.atomic_dataset_solver import (
    _solve_condition_matrix,
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.spectra.cr_observables import thin_line_radiances
from scripts.r42_external_verification import _interp_grid
from scripts.r44_adf15_comparison import parse_excitation_tables
from scripts.r46_keyline_excitation_audit import KEY_TRANSITIONS, direct_inflow_breakdown
from scripts.r47_truncation_replay import cut_level_ids
from scripts.r49_ar1_ce_layering import ADF15_SELECTORS
from scripts.r49_ar1_ce_layering import CONDITIONS as ADF15_CONDITIONS

TOTAL_AR_M3 = 1e18
HIGH_CONDITIONS = tuple((te, ne) for te in (1.0, 1.5, 2.0, 3.0, 4.5) for ne in (1e16, 1e18))
BANDS = {"visible": (450, 650), "near_infrared": (700, 950)}
HIGH_ABLATIONS = (
    "excitation_into_high", "recombination_into_high", "radiative_cascade_from_high",
    "collisional_return_from_high",
)


def high_pathway(kind: str, donor: str, receiver: str, high: set[str]) -> str | None:
    if receiver in high and donor not in high:
        return {"excitation": HIGH_ABLATIONS[0], "recombination": HIGH_ABLATIONS[1]}.get(kind)
    if donor in high and receiver not in high:
        return {
            "radiative": HIGH_ABLATIONS[2], "excitation": HIGH_ABLATIONS[3],
            "deexcitation": HIGH_ABLATIONS[3],
        }.get(kind)
    return None


def adjoint_response(matrix: np.ndarray, selectors: np.ndarray) -> np.ndarray:
    """Response weights for a closed M p = 0 at fixed total population and electron density."""
    constrained = matrix.copy()
    constrained[0, :] = 1.0
    scale = np.max(np.abs(constrained), axis=1)
    adjoint = np.linalg.solve((constrained / scale[:, None]).T, selectors) / scale[:, None]
    adjoint[0, :] = 0.0  # conservation row is insensitive to changes in individual rates
    if not np.isfinite(adjoint).all():
        raise ValueError("nonfinite fixed-density CR response")
    return adjoint


def solve(dataset: AtomicKineticDataset, te: float, ne: float) -> dict:
    result = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3)
    require_solution_acceptance(result["solution_acceptance"], mode="fixed_ne")
    return result


def line_observables(
    dataset: AtomicKineticDataset, populations: dict, half_rate_radiative: set[str] | None = None,
) -> dict[str, float]:
    radiances = thin_line_radiances(dataset, populations, line_of_sight_m=0.05)
    for transition_id in half_rate_radiative or ():
        radiances[transition_id] *= 0.5
    result = {name: radiances[key] for name, (key, _) in KEY_TRANSITIONS.items()}
    for band, (lo, hi) in BANDS.items():
        result[band] = sum(radiances[item.transition_id] for item in dataset.snapshot.transitions
                           if lo <= item.wavelength_nm < hi)
    result["ArII_fraction"] = sum(populations[level.level_id] for level in dataset.snapshot.levels
                                  if level.species == "ArII") / TOTAL_AR_M3
    return result


def relative_to(reference: dict, result: dict) -> dict[str, float]:
    return {name: value / reference[name] - 1.0 for name, value in result.items()}


def assess_key_lines(
    dataset: AtomicKineticDataset, solved: dict, ne: float, adf15_reference: dict[str, float],
) -> dict:
    ids = solved["state_ids"]
    index = {name: i for i, name in enumerate(ids)}
    levels = {item.level_id: item for item in dataset.snapshot.levels}
    population = solved["population_array_m3"]
    selectors = np.zeros((len(ids), len(KEY_TRANSITIONS) + 1))
    names = [*KEY_TRANSITIONS, "ArII_fraction"]
    for j, (_, upper) in enumerate(KEY_TRANSITIONS.values()):
        selectors[index[upper], j] = 1.0 / population[index[upper]]
    selectors[:, -1] = [float(levels[state].species == "ArII") / TOTAL_AR_M3 for state in ids]
    adjoint = adjoint_response(solved["matrix"], selectors)
    collisions, charge = [], []
    for process, evaluation in zip(dataset.processes, solved["rate_evaluations"], strict=True):
        donor, receiver = process.from_level_id, process.to_level_id
        source_species, target_species = levels[donor].species, levels[receiver].species
        i, j = index[donor], index[receiver]
        flux = evaluation.per_second(ne) * population[i]
        neutral_collision = (
            source_species == target_species == "ArI"
            and process.kind in {"excitation", "deexcitation"}
        )
        if neutral_collision:
            destination = collisions
        elif {source_species, target_species} == {"ArI", "ArII"}:
            destination = charge
        else:
            continue
        response = flux * (adjoint[i] - adjoint[j])
        destination.append({
            "process_id": process.process_id, "kind": process.kind,
            "donor": donor, "receiver": receiver, "source_id": process.source_id,
            "recombination_mechanism": process.recombination_mechanism,
            "donor_population_m3": float(population[i]), "gross_flux_m3_s": float(flux),
            "rate_sensitivity": dict(zip(names, response.tolist(), strict=True)),
        })
    cascades = []
    for line in dataset.snapshot.transitions:
        donor, receiver = line.upper_level_id, line.lower_level_id
        if levels[donor].species != "ArI":
            continue
        i, j = index[donor], index[receiver]
        flux = line.einstein_a_s * population[i]
        response = flux * (adjoint[i] - adjoint[j])
        for k, (key, _) in enumerate(KEY_TRANSITIONS.values()):
            if key == line.transition_id:
                response[k] += 1.0  # emitted photons are proportional to A at fixed population
        cascades.append({
            "process_id": line.transition_id, "donor": donor, "receiver": receiver,
            "source_id": line.source_id, "gross_flux_m3_s": float(flux),
            "rate_sensitivity": dict(zip(names, response.tolist(), strict=True)),
        })
    keylines = {}
    transitions = {line.transition_id: line for line in dataset.snapshot.transitions}
    neutral_density = sum(
        population[index[state]] for state in ids if levels[state].species == "ArI"
    )
    for key, (transition_id, upper) in KEY_TRANSITIONS.items():
        def largest_response(row: dict, name: str = key) -> float:
            return abs(row["rate_sensitivity"][name])

        photons = float(population[index[upper]]) * transitions[transition_id].einstein_a_s
        keylines[key] = {
            "direct_inflow": direct_inflow_breakdown(dataset, solved, upper, ne),
            "top_collisions": sorted(collisions, key=largest_response, reverse=True)[:12],
            "top_radiative_branches": sorted(cascades, key=largest_response, reverse=True)[:12],
            "photons_m3_s": photons,
            "coefficient_per_total_neutral_m3_s": photons / (ne * neutral_density),
            "coefficient_per_neutral_ground_m3_s": photons / (ne * population[index["ArI:T01"]]),
            "adf15_excitation_pec_m3_s": adf15_reference[key],
        }
    pairs: dict[tuple[str, str], list[dict]] = {}
    for row in charge:
        donor, receiver = row["donor"], row["receiver"]
        pair = (donor, receiver) if levels[donor].species == "ArI" else (receiver, donor)
        pairs.setdefault(pair, []).append(row)
    ranked = []
    for (neutral, ion), members in pairs.items():
        net = sum(row["gross_flux_m3_s"] * (1 if row["donor"] == neutral else -1)
                  for row in members)
        combined = {name: sum(row["rate_sensitivity"][name] for row in members) for name in names}
        ranked.append({"neutral": neutral, "ion": ion, "net_ionization_flux_m3_s": net,
                       "pair_sensitivity": combined, "processes": members})
    rankings = {"net_flux": sorted(ranked, key=lambda row: abs(row["net_ionization_flux_m3_s"]),
                                   reverse=True)[:12]}
    for name in names:
        rankings[name] = sorted(ranked, key=lambda row: abs(row["pair_sensitivity"][name]),
                                reverse=True)[:12]
    return {"key_lines": keylines, "cross_charge_rankings": rankings,
            "population_m3": {state: float(population[index[state]]) for state in ids}}


def high_pathway_controls(
    dataset: AtomicKineticDataset, solved: dict, high: set[str], ne: float,
) -> dict:
    ids = solved["state_ids"]
    index = {name: i for i, name in enumerate(ids)}
    matrix = solved["matrix"]
    population = solved["population_array_m3"]
    components = {category: np.zeros_like(matrix) for category in HIGH_ABLATIONS}
    fluxes = {category: 0.0 for category in HIGH_ABLATIONS}
    radiative_branches = set()

    def record(kind: str, donor: str, receiver: str, rate: float) -> None:
        category = high_pathway(kind, donor, receiver, high)
        if category is not None:
            i, j = index[donor], index[receiver]
            components[category][i, i] -= rate
            components[category][j, i] += rate
            fluxes[category] += rate * population[i]

    for process, evaluation in zip(dataset.processes, solved["rate_evaluations"], strict=True):
        record(process.kind, process.from_level_id, process.to_level_id, evaluation.per_second(ne))
    for line in dataset.snapshot.transitions:
        record("radiative", line.upper_level_id, line.lower_level_id, line.einstein_a_s)
        if line.upper_level_id in high and line.lower_level_id not in high:
            radiative_branches.add(line.transition_id)

    reference = line_observables(dataset, solved["population_m3"])
    controls = {}
    for category, component in components.items():
        trial_matrix = matrix - 0.5 * component
        trial = _solve_condition_matrix(trial_matrix, ids, TOTAL_AR_M3)
        trial_pop = trial["population_array_m3"]
        density_is_conserved = np.isclose(trial_pop.sum(), TOTAL_AR_M3, rtol=1e-10)
        residual = float(trial["relative_residual"])
        if residual > 1e-10 or not density_is_conserved or np.any(trial_pop < 0.0):
            raise ValueError(f"high-state pathway control failed numerical acceptance: {category}")
        outcome = line_observables(
            dataset, dict(zip(ids, trial_pop, strict=True)),
            radiative_branches if category == "radiative_cascade_from_high" else None,
        )
        controls[category] = {"baseline_flux_m3_s": float(fluxes[category]),
                              "half_rate_relative_change": relative_to(reference, outcome),
                              "relative_residual": residual}
    return controls


def dataset_input(path: Path) -> tuple[AtomicKineticDataset, str]:
    raw = path.read_bytes()
    return AtomicKineticDataset.model_validate_json(raw), hashlib.sha256(raw).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--adf15", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"use a new process diagnostic output: {args.out}")
    baseline, baseline_sha = dataset_input(args.baseline)
    candidate, candidate_sha = dataset_input(args.candidate)
    adf15_bytes = args.adf15.read_bytes()
    adf15 = parse_excitation_tables(adf15_bytes.decode("ascii"))
    cuts = cut_level_ids(candidate)
    high = cuts["E15"] - cuts["C10"]
    sliced = {cut: slice_dataset(candidate, ids, f"{candidate.snapshot.snapshot_id}-{cut}")
              for cut, ids in cuts.items()}
    key_rows: list[dict[str, Any]] = []
    high_rows = []
    for te, ne in ADF15_CONDITIONS:
        reference = {key: float(_interp_grid(*adf15[selector], te, ne))
                     for key, selector in ADF15_SELECTORS.items()}
        key_rows.append({"te_eV": te, "ne_m3": ne, "models": {
            name: assess_key_lines(data, solve(data, te, ne), ne, reference)
            for name, data in (("baseline", baseline), ("candidate", candidate))
        }})
        print(f"key-line and cross-charge response: Te={te:g} eV, ne={ne:g} m^-3", flush=True)
    for te, ne in HIGH_CONDITIONS:
        lower = solve(sliced["C10"], te, ne)
        middle = solve(sliced["E15"], te, ne)
        upper = solve(candidate, te, ne)
        c10 = line_observables(sliced["C10"], lower["population_m3"])
        e15 = line_observables(sliced["E15"], middle["population_m3"])
        e20 = line_observables(candidate, upper["population_m3"])
        high_rows.append({
            "te_eV": te, "ne_m3": ne, "C10_to_E15": relative_to(c10, e15),
            "E15_to_E20": relative_to(e15, e20),
            "E15_pathway_ablation": high_pathway_controls(sliced["E15"], middle, high, ne),
        })
        print(f"high-state pathways: Te={te:g} eV, ne={ne:g} m^-3", flush=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as output:
        json.dump({"schema_version": "r4.9-process-diagnostics/1",
                   "research_only": True, "baseline_dataset_sha256": baseline_sha,
                   "candidate_dataset_sha256": candidate_sha, "n11_to_n15_state_count": len(high),
                   "adf15_sha256": hashlib.sha256(adf15_bytes).hexdigest(),
                   "key_line_and_exchange_response": key_rows, "high_state_cutoff": high_rows},
                  output, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
