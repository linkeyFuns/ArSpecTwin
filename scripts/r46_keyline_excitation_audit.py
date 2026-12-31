"""Audit key-line excitation, metastable, cascade and recombination attribution.

The frozen McElroy45 network is solved at fixed electron density. For 811.75 nm
and 750.59 nm, direct inflows are grouped by process class and the upper-state
photon budget is decomposed by the last external source before linear leakage
out of the excited neutral network. All tagged contributions are asserted
nonnegative. Optional ADF15 and FAC E1 evidence are compared on the same
conditions and normalization; nothing here is admitted to a production model.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.kinetics.population_flux_budget import population_flux_budget
from arspectwin.kinetics.system import RateProcess
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from arspectwin.spectra.cr_observables import KEY_LINES

GROUND = "ArI:T01"
FOUR_S = frozenset(f"ArI:T{i:02d}" for i in range(2, 6))
KEY_TRANSITIONS = {
    "ArI_811p75": ("rad:ArI:T07->ArI:T02", "ArI:T07"),
    "ArI_750p59": ("rad:ArI:T15->ArI:T05", "ArI:T15"),
}
CONDITIONS = ((1.0, 1e16), (1.0, 1e18), (1.5, 1e17))
TOTAL_AR_M3 = 1e18
ADF15_LINES = {"ArI_750p59": 1, "ArI_811p75": 11}


def shell_bucket(level_id: str, levels: dict) -> str:
    if level_id == GROUND:
        return "ground"
    if level_id in FOUR_S:
        return "4s"
    configuration = levels[level_id].configuration or ""
    if "3d1" in configuration:
        return "3d"
    if "4p" in configuration:
        return "4p"
    if "5s1" in configuration:
        return "5s"
    if "3p6" in configuration:
        return "ground"
    if "4s1" in configuration:
        return "4s"
    return "other_neutral"


def recombination_decomposition_tag(
    mechanism: str, target_state_id: str, upper_level_id: str,
) -> str:
    mode = "direct" if target_state_id == upper_level_id else "via_excited_network"
    return f"{mechanism}/{mode}"


def solve_source_decomposition(
    matrix: np.ndarray, rhs: dict[str, np.ndarray],
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Solve tagged steady-state leakage for each external source column.

    ``matrix`` is the excited-neutral block of the CR matrix (loss diagonal
    negative in the ``M n = 0`` convention). Returns tagged population vectors
    per tag and their sum. Asserts nonnegative tagged contributions.
    """
    if not rhs:
        raise ValueError("source decomposition requires at least one tagged source")
    tags = list(rhs)
    columns = np.column_stack([np.asarray(rhs[tag], dtype=np.float64) for tag in tags])
    scale = np.max(np.abs(matrix), axis=1)
    if np.any(scale <= 0):
        raise ValueError("budget requires nonempty balance rows")
    tagged = np.linalg.solve(-matrix / scale[:, None], columns / scale[:, None])
    if not np.isfinite(tagged).all():
        raise ValueError("non-finite tagged source solution")
    minimum = float(np.min(tagged)) if tagged.size else 0.0
    if minimum < 0.0:
        raise ValueError(f"tagged source decomposition produced negative population {minimum:.3g}")
    return {tag: tagged[:, k] for k, tag in enumerate(tags)}, tagged.sum(axis=1)


def direct_inflow_breakdown(
    dataset, solved: dict, upper: str, ne_m3: float,
) -> dict[str, object]:
    ids = solved["state_ids"]
    index = {sid: i for i, sid in enumerate(ids)}
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    pop = solved["population_array_m3"]
    evaluations = solved["rate_evaluations"]
    weights = {"s-1": 1.0, "m3/s": ne_m3, "m6/s": ne_m3 * ne_m3}
    grouped: defaultdict[str, float] = defaultdict(float)
    feeders: list[dict[str, object]] = []
    for process, evaluation in zip(dataset.processes, evaluations, strict=True):
        if process.to_level_id != upper:
            continue
        donor = process.from_level_id
        rate = evaluation.coefficient_si * weights[evaluation.canonical_unit]
        flux = float(pop[index[donor]] * rate)
        if flux <= 0.0:
            continue
        bucket = shell_bucket(donor, levels)
        if process.kind == "excitation" and donor == GROUND:
            category = "ground_excitation"
        elif process.kind == "excitation" and bucket == "4s":
            category = "metastable_4s_excitation"
        elif process.kind == "recombination":
            category = "direct_recombination"
        elif process.kind == "deexcitation" and bucket == "3d":
            category = "3d_collisional_deexcitation"
        elif process.kind == "excitation" and bucket == "3d":
            category = "3d_collisional_excitation"
        elif process.kind in ("excitation", "deexcitation"):
            category = "other_neutral_collisional"
        else:
            category = f"process_{process.kind}"
        grouped[category] += flux
        feeders.append({
            "channel": "process",
            "process_id": process.process_id,
            "from": donor,
            "from_bucket": bucket,
            "configuration": levels[donor].configuration,
            "kind": process.kind,
            "rate_s-1": rate,
            "flux_m-3_s-1": flux,
            "source_id": process.source_id,
        })
    total_a_out: defaultdict[str, float] = defaultdict(float)
    for transition in dataset.snapshot.transitions:
        total_a_out[transition.upper_level_id] += transition.einstein_a_s
    for transition in dataset.snapshot.transitions:
        if transition.lower_level_id != upper:
            continue
        donor = transition.upper_level_id
        flux = float(pop[index[donor]] * transition.einstein_a_s)
        if flux <= 0.0:
            continue
        bucket = shell_bucket(donor, levels)
        grouped["radiative_cascade"] += flux
        feeders.append({
            "channel": "radiative_transition",
            "process_id": transition.transition_id,
            "from": donor,
            "from_bucket": bucket,
            "configuration": levels[donor].configuration,
            "kind": "radiative",
            "rate_s-1": transition.einstein_a_s,
            "branch_fraction_to_upper": transition.einstein_a_s / total_a_out[donor],
            "energy_gap_eV": levels[donor].energy_eV - levels[upper].energy_eV,
            "flux_m-3_s-1": flux,
            "source_id": transition.source_id,
        })
    gross = math.fsum(grouped.values())
    if gross <= 0.0:
        raise ValueError(f"no positive direct inflow into {upper}")
    top = sorted(feeders, key=lambda row: -float(row["flux_m-3_s-1"]))[:20]
    for row in top:
        row["share_of_direct_inflow"] = float(row["flux_m-3_s-1"]) / gross
    third = [row for row in feeders if row["from_bucket"] == "3d"]
    third.sort(key=lambda row: -float(row["flux_m-3_s-1"]))
    return {
        "gross_direct_inflow_m-3_s-1": gross,
        "grouped_flux_m-3_s-1": dict(sorted(grouped.items())),
        "grouped_shares": {key: value / gross for key, value in sorted(grouped.items())},
        "top_feeders": top,
        "3d_feeders": [
            {**row, "share_of_direct_inflow": float(row["flux_m-3_s-1"]) / gross}
            for row in third[:10]
        ],
    }


def audit_condition(
    dataset, te_eV: float, ne_m3: float, fac_e1: list[dict[str, object]] | None,
) -> dict[str, object]:
    solved = solve_atomic_kinetic_dataset(
        dataset, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=TOTAL_AR_M3,
    )
    require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
    ids = solved["state_ids"]
    index = {sid: i for i, sid in enumerate(ids)}
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    pop = solved["population_array_m3"]
    matrix = solved["matrix"]
    neutral_ids = {sid for sid in ids if levels[sid].species == "ArI"}
    boundaries = FOUR_S | {GROUND}
    excited = [i for i, sid in enumerate(ids) if sid in neutral_ids and sid not in boundaries]
    row = {i: j for j, i in enumerate(excited)}
    block = matrix[np.ix_(excited, excited)]
    weights = {"s-1": 1.0, "m3/s": ne_m3, "m6/s": ne_m3 * ne_m3}
    line_records: dict[str, dict[str, object]] = {}
    upper_to_key = {upper: name for name, (_, upper) in KEY_TRANSITIONS.items()}
    rhs: dict[str, dict[str, np.ndarray]] = {key: {} for key in KEY_TRANSITIONS}
    line_processes: dict[str, list[RateProcess]] = {key: [] for key in KEY_TRANSITIONS}
    for process, evaluation in zip(dataset.processes, solved["rate_evaluations"], strict=True):
        i, j = index[process.from_level_id], index[process.to_level_id]
        rate = evaluation.coefficient_si * weights[evaluation.canonical_unit]
        from_species, to_species = levels[ids[i]].species, levels[ids[j]].species
        if from_species == "ArII" and to_species == "ArI":
            if j in row:
                mechanism = process.recombination_mechanism or "unclassified"
                flux = float(pop[i] * rate)
                for key, (_, upper) in KEY_TRANSITIONS.items():
                    tag = recombination_decomposition_tag(mechanism, ids[j], upper)
                    rhs[key].setdefault(tag, np.zeros(len(excited)))
                    rhs[key][tag][row[j]] += flux
        elif from_species == "ArI" and ids[i] in boundaries and j in row:
            tag = "excitation_from/ground" if ids[i] == GROUND else "excitation_from/4s"
            for key in KEY_TRANSITIONS:
                rhs[key].setdefault(tag, np.zeros(len(excited)))
                rhs[key][tag][row[j]] += float(pop[i] * rate)
        for key, (_, upper) in KEY_TRANSITIONS.items():
            if upper in (ids[i], ids[j]):
                line_processes[key].append(RateProcess(
                    process.process_id, ids[i], ids[j], rate,
                    process.source_id, process.kind,
                ))
    for transition in dataset.snapshot.transitions:
        i, j = index[transition.upper_level_id], index[transition.lower_level_id]
        if j in row and i not in row and ids[i] in boundaries:
            for key in KEY_TRANSITIONS:
                rhs[key].setdefault("radiation_from_boundary", np.zeros(len(excited)))
                rhs[key]["radiation_from_boundary"][row[j]] += float(
                    transition.einstein_a_s * pop[i]
                )
        for key, (_, upper) in KEY_TRANSITIONS.items():
            if upper in (transition.upper_level_id, transition.lower_level_id):
                line_processes[key].append(RateProcess(
                    transition.transition_id,
                    transition.upper_level_id,
                    transition.lower_level_id,
                    transition.einstein_a_s,
                    transition.source_id,
                    "radiative",
                ))
    for key, (transition_id, upper) in KEY_TRANSITIONS.items():
        transition = next(
            t for t in dataset.snapshot.transitions if t.transition_id == transition_id
        )
        tagged, reconstructed = solve_source_decomposition(block, rhs[key])
        if not np.allclose(reconstructed, pop[excited], rtol=3e-5, atol=1e-13 * max(pop[excited])):
            max_error = float(np.max(np.abs(reconstructed - pop[excited])))
            raise ValueError(
                f"source decomposition failed for {key}, max error {max_error:.3g} m^-3"
            )
        upper_row = row[index[upper]]
        photons_by_tag = {
            tag: float(vector[upper_row]) * transition.einstein_a_s
            for tag, vector in tagged.items()
        }
        total_photons = float(pop[index[upper]]) * transition.einstein_a_s
        grouped_sources: defaultdict[str, float] = defaultdict(float)
        for tag, photons in photons_by_tag.items():
            if tag == "excitation_from/ground":
                group = "ground_excitation_and_cascade"
            elif tag == "excitation_from/4s":
                group = "metastable_4s_excitation"
            elif tag.startswith(("radiative/", "three_body/", "dielectronic/")):
                group = "recombination_direct_and_network"
            elif tag == "radiation_from_boundary":
                group = "boundary_radiation"
            else:
                group = tag
            grouped_sources[group] += photons
        net_neutral = float(sum(pop[index[sid]] for sid in ids if levels[sid].species == "ArI"))
        effective = total_photons / (ne_m3 * net_neutral)
        line_budget = population_flux_budget(
            ids, pop / TOTAL_AR_M3, tuple(line_processes[key]), upper,
        )
        direct = direct_inflow_breakdown(dataset, solved, upper, ne_m3)
        line_records[key] = {
            "transition_id": transition_id,
            "upper_level_id": upper,
            "vacuum_nm": KEY_LINES[key]["vacuum_nm"],
            "einstein_a_s-1": transition.einstein_a_s,
            "photons_m-3_s-1": total_photons,
            "effective_photon_coefficient_m3_s": effective,
            "photons_by_last_external_source_m-3_s-1": photons_by_tag,
            "grouped_last_source_shares": {
                group: value / total_photons if total_photons > 0 else 0.0
                for group, value in sorted(grouped_sources.items())
            },
            "tagged_minimum_population_m3": float(min(np.min(v) for v in tagged.values())),
            "tagged_nonnegative": bool(
                all(float(np.min(v)) >= 0.0 for v in tagged.values())
            ),
            "population_flux_relative_imbalance": line_budget.relative_imbalance,
            "direct_inflow": direct,
        }
    facets: list[dict[str, object]] = []
    if fac_e1:
        for item in fac_e1:
            if item.get("from") not in levels or item.get("to") not in levels:
                continue
            if item["from"] not in upper_to_key and item["to"] not in upper_to_key:
                continue
            key = next(
                name for name, (_, upper) in KEY_TRANSITIONS.items()
                if upper in (item["from"], item["to"])
            )
            new_a = float(item["fac_A_s-1"])
            transitions = tuple(
                t.model_copy(update={"einstein_a_s": new_a})
                if t.upper_level_id == item["from"] and t.lower_level_id == item["to"] else t
                for t in dataset.snapshot.transitions
            )
            variant = dataset.model_copy(update={
                "snapshot": dataset.snapshot.model_copy(update={"transitions": transitions}),
            })
            result = solve_atomic_kinetic_dataset(
                variant, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=TOTAL_AR_M3,
            )
            require_solution_acceptance(result["solution_acceptance"], mode="fixed_ne")
            transition_id, upper = KEY_TRANSITIONS[key]
            transition = next(
                t for t in variant.snapshot.transitions if t.transition_id == transition_id
            )
            baseline_transition = next(
                t for t in dataset.snapshot.transitions if t.transition_id == transition_id
            )
            baseline_photons = float(pop[index[upper]]) * baseline_transition.einstein_a_s
            variant_photons = float(
                result["population_m3"][upper]
            ) * transition.einstein_a_s
            facets.append({
                "line": key,
                "from": item["from"],
                "to": item["to"],
                "frozen_A_s-1": float(item["frozen_A_s-1"]),
                "fac_A_s-1": new_a,
                "A_ratio_fac_over_frozen": new_a / float(item["frozen_A_s-1"]),
                "baseline_line_photons_m-3_s-1": baseline_photons,
                "variant_line_photons_m-3_s-1": variant_photons,
                "relative_photon_change": variant_photons / baseline_photons - 1.0,
                "variant_fractions": result["fractions"],
            })
    return {
        "te_eV": te_eV,
        "ne_m3": ne_m3,
        "total_ar_m3": TOTAL_AR_M3,
        "fractions": solved["fractions"],
        "lines": line_records,
        "E1_single_factor_sensitivity": facets,
    }


def adf15_comparison(
    condition_rows: list[dict[str, object]], adf15_path: Path,
) -> dict[str, object] | None:
    if not adf15_path.is_file():
        return None
    from scripts.r42_external_verification import _interp_grid
    from scripts.r44_adf15_comparison import parse_excitation_tables

    raw = adf15_path.read_bytes()
    blocks = parse_excitation_tables(raw.decode("ascii"))
    rows = []
    for row in condition_rows:
        lines = {}
        for key, selector in ADF15_LINES.items():
            line = row["lines"][key]
            coefficient = float(_interp_grid(*blocks[selector], row["te_eV"], row["ne_m3"]))
            effective = float(line["effective_photon_coefficient_m3_s"])
            lines[key] = {
                "selector": selector,
                "coupled_effective_m3_s": effective,
                "adf15_excitation_only_m3_s": coefficient,
                "ratio": effective / coefficient,
            }
        rows.append({
            "te_eV": row["te_eV"], "ne_m3": row["ne_m3"], "lines": lines,
        })
    return {
        "source": str(adf15_path),
        "source_sha256": sha256_file(adf15_path),
        "normalization": "line photon rate / (ne * total Ar I population); ADF15 EXCIT only",
        "rows": rows,
    }


def akd82_3d_excitation_audit(
    dataset, ce_root: Path,
) -> dict[str, object]:
    lev_path = ce_root / "net.lev"
    cer_path = ce_root / "net.cer"
    if not lev_path.is_file() or not cer_path.is_file():
        return {"status": "akd82_ce_evidence_missing", "root": ce_root.as_posix()}
    levels = parse_fac_levels(lev_path)
    matches = [
        item for item in levels
        if item["configuration"] == "3p5.3d1" and item["two_j"] == 8
        and item["parity"] == "odd"
    ]
    if len(matches) != 1:
        raise ValueError("unique FAC 3d J=4 state missing in AKD82 level table")
    fac_target = matches[0]
    ground = [
        item for item in levels
        if item["configuration"] == "3p6" and item["two_j"] == 0
    ]
    if len(ground) != 1:
        raise ValueError("unique FAC neutral ground state missing in AKD82 level table")
    blocks = parse_fac_rate_table(cer_path)
    target_blocks = [
        block for block in blocks
        if block["lower_index"] == ground[0]["index"]
        and block["upper_index"] == fac_target["index"]
    ]
    if len(target_blocks) != 1:
        raise ValueError("unique FAC ground->3d J=4 excitation block missing")
    row = next(
        (values for values in target_blocks[0]["rows"] if abs(float(values[0]) - 1.0) < 1e-12),
        None,
    )
    if row is None:
        raise ValueError("FAC ground->3d J=4 block has no 1 eV row")
    fac_rate = float(row[2]) * 1.0e-16
    frozen_target = next(
        level for level in dataset.snapshot.levels if level.level_id == "ArI:AKD82_F021"
    )
    frozen_process = next(
        process for process in dataset.processes
        if process.from_level_id == GROUND and process.to_level_id == "ArI:AKD82_F021"
    )
    frozen_rate = float(frozen_process.values[list(frozen_process.grid_eV).index(1.0)])
    return {
        "status": "frozen_rate_matches_existing_fac_akd82_table",
        "fac_root": ce_root.as_posix(),
        "lev_sha256": sha256_file(lev_path),
        "cer_sha256": sha256_file(cer_path),
        "fac_index": int(fac_target["index"]),
        "fac_level_energy_eV": float(fac_target["energy_eV"]),
        "frozen_level_energy_eV": float(frozen_target.energy_eV),
        "frozen_minus_fac_energy_eV": float(frozen_target.energy_eV)
        - float(fac_target["energy_eV"]),
        "fac_excitation_rate_1eV_m3_s": fac_rate,
        "frozen_excitation_rate_1eV_m3_s": frozen_rate,
        "ratio_frozen_over_fac": frozen_rate / fac_rate if fac_rate > 0 else None,
        "frozen_process_id": frozen_process.process_id,
        "frozen_source_id": frozen_process.source_id,
        "caveat": "Frozen rate is copied from this FAC table; the +1.0926 eV level "
        "energy calibration implies the printed FAC threshold is lower than the "
        "frozen/NIST-aligned level and can bias the near-threshold rate.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fac-evidence", type=Path)
    parser.add_argument(
        "--adf15", type=Path,
        default=Path("outputs/r4-4/open-adas-personal/transport_llu_ar0.dat"),
    )
    parser.add_argument(
        "--akd82-ce-root", type=Path,
        default=Path("outputs/akd01-akd07/runs/akd82_fac_network/ce"),
    )
    args = parser.parse_args()
    model = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    fac_e1 = None
    if args.fac_evidence and args.fac_evidence.is_file():
        evidence = json.loads(args.fac_evidence.read_text(encoding="utf-8"))
        fac_e1 = evidence.get("E1_fingerprints")
    conditions = [
        audit_condition(model.dataset, te, ne, fac_e1) for te, ne in CONDITIONS
    ]
    output = {
        "model_id": model.entry["model_id"],
        "dataset_sha256": model.entry["dataset_sha256"],
        "scope": "Frozen McElroy45 steady state; source attribution conditions on fixed "
        "ground and 4s reservoir populations. All values are model attribution, not experiment.",
        "conditions": conditions,
        "adf15_comparison": adf15_comparison(conditions, args.adf15),
        "fac_3d_excitation_audit": akd82_3d_excitation_audit(
            model.dataset, args.akd82_ce_root,
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(output, out, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
