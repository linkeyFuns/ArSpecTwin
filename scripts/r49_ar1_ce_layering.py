"""R4.9: layered CE calibration diagnostic by high-state configuration group.

Builds diagnostic datasets where only one AKD82 high-state configuration group
(or a requested subset) receives the R4.7 calibrated ground excitation and
detailed-balance deexcitation rates, then evaluates 811.75/750.59 nm photons,
ADF15 ratios and charge fractions at three representative conditions.
Research-only diagnostic; no model admission or frozen-file modification.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r42_external_verification import _interp_grid
from scripts.r44_adf15_comparison import parse_excitation_tables
from scripts.r46_keyline_excitation_audit import KEY_TRANSITIONS

TOTAL_AR_M3 = 1.0e18
CONDITIONS = ((1.0, 1e16), (1.0, 1e18), (1.5, 1e17))
ADF15_SELECTORS = {"ArI_750p59": 1, "ArI_811p75": 11}


def group_label(configuration: str) -> str:
    return configuration.replace("3p5.", "").replace("3p5", "ground")


def apply_groups(
    base: AtomicKineticDataset,
    ce_rates: dict[str, Any],
    groups: set[str],
) -> AtomicKineticDataset:
    levels = {level.level_id: level for level in base.snapshot.levels}
    processes = []
    for process in base.processes:
        if (
            process.process_id.startswith("fac82_exc:ArI:T01->ArI:AKD82_F")
            and process.kind == "excitation"
            and group_label(levels[process.to_level_id].configuration) in groups
        ):
            row = ce_rates[process.to_level_id]
            processes.append(process.model_copy(update={
                "values": tuple(float(v) for v in row["excitation_rate_m3_s"]),
            }))
        elif (
            process.process_id.startswith("fac82_deexc:ArI:AKD82_F")
            and process.to_level_id == "ArI:T01"
            and process.kind == "deexcitation"
            and group_label(levels[process.from_level_id].configuration) in groups
        ):
            row = ce_rates[process.from_level_id]
            processes.append(process.model_copy(update={
                "values": tuple(float(v) for v in row["deexcitation_rate_m3_s"]),
            }))
        else:
            processes.append(process)
    return base.model_copy(update={
        "snapshot": base.snapshot.model_copy(update={"snapshot_id": "r49-ce-layering-diagnostic"}),
        "processes": tuple(processes),
    })


def evaluate(
    dataset: AtomicKineticDataset, adf15_blocks: dict[int, tuple],
) -> dict[str, Any]:
    transitions = {item.transition_id: item for item in dataset.snapshot.transitions}
    rows = []
    for te, ne in CONDITIONS:
        solved = solve_atomic_kinetic_dataset(
            dataset, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3,
        )
        require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
        populations = solved["population_m3"]
        fractions = solved["fractions"]
        lines = {}
        for key, (transition_id, _) in KEY_TRANSITIONS.items():
            transition = transitions[transition_id]
            photons = float(populations[transition.upper_level_id]) * transition.einstein_a_s
            effective = photons / (ne * TOTAL_AR_M3 * float(fractions["ArI"]))
            selector = ADF15_SELECTORS[key]
            coefficient = float(_interp_grid(*adf15_blocks[selector], te, ne))
            lines[key] = {
                "photons_m-3_s-1": photons,
                "effective_coefficient_m3_s": effective,
                "adf15_ratio": effective / coefficient,
            }
        rows.append({
            "te_eV": te, "ne_m3": ne,
            "fractions": {k: float(fractions[k]) for k in ("ArI", "ArII", "ArIII")},
            "lines": lines,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument(
        "--ce-evidence", type=Path,
        default=Path("outputs/r4-7/ce-excitation-calibration.json"),
    )
    parser.add_argument(
        "--adf15", type=Path,
        default=Path("outputs/r4-4/open-adas-personal/transport_llu_ar0.dat"),
    )
    parser.add_argument(
        "--subsets", default="",
        help="Optional semicolon-separated group subsets, e.g. '3d|3d,5s'.",
    )
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-9/ce-layering.json"))
    args = parser.parse_args()
    model = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    ce = json.loads(args.ce_evidence.read_text(encoding="utf-8"))
    ce_rates = ce["ground_to_high_rates_for_candidate"]
    levels = model.dataset.snapshot.levels
    groups = sorted({
        group_label(level.configuration)
        for level in levels if level.level_id.startswith("ArI:AKD82_F")
    })
    adf15_blocks = parse_excitation_tables(args.adf15.read_text(encoding="ascii"))
    models: dict[str, AtomicKineticDataset] = {"frozen_mcelroy45": model.dataset}
    for group in groups:
        models[f"group_{group}"] = apply_groups(model.dataset, ce_rates, {group})
    models["all_groups"] = apply_groups(model.dataset, ce_rates, set(groups))
    if args.subsets:
        for subset in args.subsets.split(";"):
            subset = subset.strip()
            if not subset:
                continue
            names = {item.strip() for item in subset.split(",") if item.strip()}
            unknown = names - set(groups)
            if unknown:
                raise ValueError(f"unknown CE groups in subset: {sorted(unknown)}")
            models[f"subset_{'_'.join(sorted(names))}"] = apply_groups(
                model.dataset, ce_rates, names,
            )
    results = {}
    for name, dataset in models.items():
        print(f"evaluate {name}", flush=True)
        results[name] = evaluate(dataset, adf15_blocks)
    frozen_rows = results["frozen_mcelroy45"]
    summaries = {}
    for name, rows in results.items():
        summaries[name] = []
        for row, base_row in zip(rows, frozen_rows, strict=True):
            summaries[name].append({
                "te_eV": row["te_eV"],
                "ne_m3": row["ne_m3"],
                "adf15_ratios": {
                    key: row["lines"][key]["adf15_ratio"] for key in ADF15_SELECTORS
                },
                "relative_change_vs_frozen": {
                    key: row["lines"][key]["photons_m-3_s-1"]
                    / base_row["lines"][key]["photons_m-3_s-1"] - 1.0
                    for key in ADF15_SELECTORS
                },
                "ar2_fraction": row["fractions"]["ArII"],
            })
    payload = {
        "schema_version": "r4.9-ce-layering/1",
        "scope": (
            "Diagnostic layered CE calibration by AKD82 high-state configuration group; "
            "research only, not admitted."
        ),
        "research_only": True,
        "production_admission": False,
        "ce_evidence_sha256": sha256_file(args.ce_evidence),
        "adf15_sha256": sha256_file(args.adf15),
        "groups": groups,
        "conditions": [[te, ne] for te, ne in CONDITIONS],
        "summaries": summaries,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
    print(json.dumps({
        name: {
            f"{row['te_eV']:.1f}/{row['ne_m3']:.0e}": {
                key: round(row["adf15_ratios"][key], 3)
                for key in ("ArI_811p75", "ArI_750p59")
            }
            for row in summaries[name]
        }
        for name in summaries
    }, indent=2))


if __name__ == "__main__":
    main()
