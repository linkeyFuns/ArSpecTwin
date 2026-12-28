# ruff: noqa: E501
"""Rank the frozen R2.1 gap inventory with real populations and current rates."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from arspectwin.atomic.kinetic_adapters import KELVIN_TO_EV
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import condition_identity, model_state_roles
from arspectwin.simulate.cr_research import load_cr_research_model
from arspectwin.spectra.cr_observables import thin_line_radiances
from arspectwin.spectra.lines import line_centers_for_medium

ROOT = Path(__file__).resolve().parents[1]
MAIN = "crv13_mcelroy45_explicit_560"
INTERNAL = "crv13_mcelroy250_internal_ar2"


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def scope(result: dict) -> dict:
    return {key: result[key] for key in ("dataset_sha256", "condition_identity", "input", "applicability_status")}


def ionization_inventory(loaded, spectra: dict[str, dict], old: dict) -> dict:
    nine = set(old["remaining_gap_states_reference"])
    branches = {item["branch"]: item for item in old["absent_fac_branch_rows"]}
    processes = [p for p in loaded.dataset.processes if p.kind == "ionization" and p.from_level_id.startswith("ArII:")]
    observed_zero = {f"{p.from_level_id}->{p.to_level_id}" for p in processes if not any(p.values)}
    if not set(branches) <= observed_zero:
        raise ValueError("frozen missing FAC block list no longer agrees with the dataset")
    states_by_spectrum = {}
    for name, result in spectra.items():
        ne = result["ne_m3"]
        te = result["input"]["te_eV"]
        pops = result["populations_m3"]
        produced = defaultdict(float)
        for proc in processes:
            produced[proc.from_level_id] += ne * pops[proc.from_level_id] * evaluate_kinetic_process(proc, te).coefficient_si
        total = sum(produced.values())
        states_by_spectrum[name] = (total, produced, pops)
    states = [
        {"state": state, "per_case_current_model_flux_share": {
            name: flux[state] / total for name, (total, flux, _) in states_by_spectrum.items()
        }, "status": "legacy nonzero rates; no dedicated state-resolved FAC/TBR"}
        for state in sorted(nine)
    ]
    states.sort(key=lambda row: max(row["per_case_current_model_flux_share"].values()), reverse=True)
    missing_branches = []
    for name in sorted(branches):
        parent, _ = name.split("->")
        missing_branches.append({
            "branch": name, "status": "FAC block absent; stored zero is a placeholder",
            "per_case_parent_population_m3": {
                case: pops[parent] for case, (_, _, pops) in states_by_spectrum.items()
            },
            "per_case_parent_existing_ionization_flux_share": {
                case: flux[parent] / total for case, (total, flux, _) in states_by_spectrum.items()
            },
        })
    missing_branches.sort(key=lambda row: max(row["per_case_parent_existing_ionization_flux_share"].values()), reverse=True)
    return {
        "nine_legacy_states_ranked": states, "missing_14_branches_ranked": missing_branches,
        "total_nine_flux_share": {
            case: sum(flux[state] for state in nine) / total
            for case, (total, flux, _) in states_by_spectrum.items()
        },
        "branch_rank_semantics": "Known parent ionization is a triage proxy only; missing branch flux is unresolved.",
    }


def internal_inventory(loaded, result: dict, old: dict, raw_adf04: Path) -> dict:
    all_states = {row["level_id"]: row for row in old["cross_charge_gap_inventory"]["new_states"]}
    pops = result["populations_m3"]
    total = result["input"]["total_ar_m3"]
    radiances = thin_line_radiances(loaded.dataset, pops, line_of_sight_m=result["input"]["los_m"])
    by_upper = defaultdict(float)
    visible = at_new_endpoints = 0.0
    for medium in WavelengthMedium:
        transitions = [item for item in loaded.dataset.snapshot.transitions if item.wavelength_medium is medium]
        if not transitions:
            continue
        centers, _ = line_centers_for_medium(transitions, WavelengthMedium.VACUUM)
        for transition, center_m in zip(transitions, centers, strict=True):
            if not 300 <= center_m * 1e9 <= 900:
                continue
            value = radiances[transition.transition_id]
            visible += value
            by_upper[transition.upper_level_id] += value
            if transition.upper_level_id in all_states or transition.lower_level_id in all_states:
                at_new_endpoints += value
    new = [
        {
            "state": name, "mcelroy_index": row["mcelroy_index"],
            "population_fraction_in_fixed_ArII_control": pops[name] / total,
            "visible_emission_share_as_upper_state": by_upper[name] / visible,
            "missing_channels": ["ionization", "TBR", "RR", "DR"],
            "identity_verified_reusable_cross_charge_rates": False,
        } for name, row in all_states.items()
    ]
    new.sort(key=lambda row: row["population_fraction_in_fixed_ArII_control"], reverse=True)
    parsed, raw_sha = load_parsed_source(raw_adf04)
    levels = {item.index: item for item in parsed.levels}
    source = {(item.lower_index, item.upper_index): item for item in parsed.transitions}
    te = result["input"]["te_eV"]
    ne = result["ne_m3"]
    gross = sum(
        ne * pops[process.from_level_id] * evaluate_kinetic_process(process, te).coefficient_si
        for process in loaded.dataset.processes
    )
    mixing = []
    for row in old["equal_energy_zero_gap_audit"]["pairs"]:
        low, high = row["source_lower_index"], row["source_upper_index"]
        if levels[low].excitation_energy_eV != levels[high].excitation_energy_eV:
            raise ValueError("source pair no longer has equal energy")
        native = np.asarray(parsed.temperatures_K) * KELVIN_TO_EV
        strength = float(np.interp(te, native, source[low, high].effective_collision_strengths))
        prefactor = 8.629e-12 * strength / np.sqrt(te / KELVIN_TO_EV)
        forward = ne * pops[f"ArII:MC2024:L{low:03}"] * prefactor / levels[low].degeneracy
        reverse = ne * pops[f"ArII:MC2024:L{high:03}"] * prefactor / levels[high].degeneracy
        mixing.append({
            "source_indices": [low, high], "upsilon": strength,
            "forward_m3_s": forward, "reverse_m3_s": reverse,
            "gross_fraction_of_current_internal_collisional_flux": (forward + reverse) / gross,
            "net_forward_flux_m3_s": forward - reverse,
        })
    mixing.sort(key=lambda row: row["gross_fraction_of_current_internal_collisional_flux"], reverse=True)
    return {
        "model_scope": scope(result), "raw_sha256": raw_sha,
        "new_205_states_ranked_by_population": new,
        "visible_emission_fraction_on_lines_involving_new_endpoints": at_new_endpoints / visible,
        "seven_equal_energy_pairs_ranked_by_gross_mixing": mixing,
        "gross_mixing_fraction_sum": sum(row["gross_fraction_of_current_internal_collisional_flux"] for row in mixing),
        "interpretation": "Fixed Ar II control and unrelaxed flux proxy; not a prediction of cross-charge closure or spectral response.",
    }


def verify_evidence(loaded, result: dict, expected: dict) -> None:
    """Recompute the declared condition before ranking missing atomic processes."""
    request = result["input"]
    for key, value in expected.items():
        if request.get(key) != value:
            raise ValueError(f"evidence condition mismatch for {key}")
    if result["model_id"] != loaded.entry["model_id"] or result["dataset_sha256"] != loaded.entry["dataset_sha256"]:
        raise ValueError("evidence model identity mismatch")
    identity = condition_identity(
        model_id=request["model_id"], dataset_sha256=loaded.entry["dataset_sha256"],
        mode=request["mode"], te_eV=request["te_eV"], ne_m3=request["ne_m3"], total_ar_m3=request["total_ar_m3"],
    )
    if result["condition_identity"] != identity:
        raise ValueError("evidence condition identity mismatch")
    recomputed = solve_and_measure(
        loaded.dataset, roles=model_state_roles(loaded.entry, loaded.dataset),
        **{key: request[key] for key in ("mode", "te_eV", "ne_m3", "total_ar_m3", "los_m")},
    )
    if set(result["populations_m3"]) != set(recomputed["populations_m3"]):
        raise ValueError("evidence population states differ from recomputation")
    for key in result["populations_m3"]:
        if not np.isclose(result["populations_m3"][key], recomputed["populations_m3"][key], rtol=1e-10, atol=0):
            raise ValueError(f"evidence population differs from recomputation: {key}")
    if not np.isclose(result["ne_m3"], recomputed["ne_m3"], rtol=1e-10, atol=0):
        raise ValueError("evidence electron density differs from recomputation")
    if any(value is False for value in recomputed["solution_acceptance"].values()):
        raise ValueError("recomputed evidence failed numerical acceptance")


def sensitivity(loaded, spectra: dict[str, dict], targets: set[str]) -> dict:
    dataset = loaded.dataset
    directions = {(p.from_level_id, p.to_level_id) for p in dataset.processes
                  if p.kind == "ionization" and p.from_level_id in targets}
    inverse = {(p.to_level_id, p.from_level_id) for p in dataset.processes
               if p.kind == "recombination" and p.recombination_mechanism == "three_body"}
    if not directions <= inverse:
        raise ValueError("the nine-state sensitivity must scale both directions together")
    roles = model_state_roles(loaded.entry, dataset)
    output = []
    for case, spectrum in spectra.items():
        request = spectrum["input"]
        kwargs = {key: request[key] for key in ("mode", "te_eV", "ne_m3", "total_ar_m3", "los_m")}
        reference = solve_and_measure(dataset, roles=roles, **kwargs)
        for factor in (0.5, 2.0):
            processes = tuple(
                p.model_copy(update={"values": tuple(factor * value for value in p.values)})
                if (p.kind == "ionization" and (p.from_level_id, p.to_level_id) in directions)
                or (p.kind == "recombination" and p.recombination_mechanism == "three_body"
                    and (p.to_level_id, p.from_level_id) in directions) else p
                for p in dataset.processes
            )
            variant = dataset.model_copy(update={"processes": processes})
            perturbed = solve_and_measure(variant, roles=roles, **kwargs)
            if any(value is False for value in perturbed["solution_acceptance"].values()):
                raise ValueError("sensitivity solve failed")
            stats = compare_cr_metrics(reference, perturbed)
            output.append({
                "case": case, "simultaneous_rate_multiplier": factor,
                "charge_fraction_max_change_pp": stats["charge_fraction_max_change_pp"],
                "visible_NIR_relative_change": stats["visible_NIR_relative_change"],
                "main_nonweak_line_max_relative_change": stats["main_nonweak_line_max_relative_change"],
                "criteria": stats["criteria"],
            })
            print(case, "nine-state paired sensitivity", factor, flush=True)
    return {
        "ionization_branch_count": len(directions), "three_body_inverse_count": len(directions),
        "parent_model_sha256": loaded.entry["dataset_sha256"],
        "fixed_existing_topology_results": output,
        "status": "artificial multipliers for importance ranking, not estimated rate uncertainties",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--release-evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--raw-adf04", type=Path, default=default_raw_path())
    parser.add_argument("--sensitivity", action="store_true")
    args = parser.parse_args()
    previous = read(ROOT / "docs/R2_250_INTERNAL_AUDIT_SUMMARY.json")
    names = ("strict-fixed", "strict-quasineutral", "restricted-fixed")
    spectra = {name: read(args.release_evidence / f"{name}.cli.json") for name in names}
    main_model = load_cr_research_model(MAIN, asset_root=args.asset_root)
    conditions = {
        "strict-fixed": {"mode": "fixed_ne", "te_eV": 1.0, "ne_m3": 1e18, "total_ar_m3": 1e18},
        "strict-quasineutral": {"mode": "quasineutral", "te_eV": 1.0, "ne_m3": None, "total_ar_m3": 1e18},
        "restricted-fixed": {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 1e18},
    }
    for name, result in spectra.items():
        verify_evidence(main_model, result, conditions[name])
    old = previous["existing_45_state_gap_diagnostics"]
    output = {
        "shared_scope": {key: scope(result) for key, result in spectra.items()},
        "ionization": ionization_inventory(main_model, spectra, old),
    }
    if args.sensitivity:
        output["nine_state_paired_sensitivity"] = sensitivity(main_model, spectra, set(old["remaining_gap_states_reference"]))
    del main_model
    internal = load_cr_research_model(INTERNAL, asset_root=args.asset_root)
    internal_result = read(args.release_evidence / "smoke-mcelroy250.cli.json")
    verify_evidence(internal, internal_result, {
        "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 3e17,
    })
    output["internal"] = internal_inventory(internal, internal_result, previous, args.raw_adf04)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(output, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
