"""R4.9: assemble independent candidate with expanded-basis L046/L047 cross-charge rates.

Maps the mixed-charge Ar I 4p levels (FAC indices 17-25) to frozen ArI T06-T14
states by 2J/parity and energy ordering, adds the 12 positive CI/TBR pairs and
12 RR channels from the R4.9 expanded-basis evidence to the R4.7 candidate, and
compares six conditions against frozen McElroy45 and the R4.7 candidate.
Research-only; frozen models and gates are unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.schemas import SourceRecord
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r46_convergence_reassessment import CONDITIONS, evaluate_dataset
from scripts.r46_keyline_excitation_audit import KEY_TRANSITIONS
from scripts.r47_candidate_and_convergence import compare_rows

MODEL_ID = "crv13_mcelroy45_r49_ar1_ar2_local_candidate"
PARENT_ID = "crv13_mcelroy45_r47_kinetics_local_candidate"
SOURCE_ID = "r49-fac-1.1.5-ar1-ar2-mixed-expanded"
ACCESS_DATE = date(2026, 12, 31)
FROZEN_AR1_4P = tuple(f"ArI:T{i:02d}" for i in range(6, 16))
TOTAL_AR_M3 = 1.0e18
SENSITIVITY_CONDITIONS = (
    {"label": "Te3_ne1e18", "te_eV": 3.0, "ne_m3": 1.0e18},
    {"label": "Te4p5_ne1e18", "te_eV": 4.5, "ne_m3": 1.0e18},
    {"label": "Te4p5_ne1e19", "te_eV": 4.5, "ne_m3": 1.0e19},
)


def binding_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def map_mixed_ar1_4p(
    mixed_levels: dict[int, dict[str, Any]], frozen_levels: dict[str, Any],
) -> dict[int, str]:
    mixed_groups: dict[int, list[int]] = {}
    for index, level in mixed_levels.items():
        if level["configuration"] == "3p5.4p1":
            mixed_groups.setdefault(int(level["two_j"]), []).append(index)
    frozen_groups: dict[int, list[str]] = {}
    for state_id in FROZEN_AR1_4P:
        level = frozen_levels[state_id]
        two_j = int(round(float(level.j_value) * 2))
        frozen_groups.setdefault(two_j, []).append(state_id)
    mapping: dict[int, str] = {}
    for two_j, mixed_ids in sorted(mixed_groups.items()):
        frozen_ids = sorted(
            frozen_groups.get(two_j, []),
            key=lambda state_id: float(frozen_levels[state_id].energy_eV),
        )
        if len(mixed_ids) != len(frozen_ids):
            raise ValueError(
                f"Ar I 4p mapping count mismatch for 2J={two_j}: "
                f"{len(mixed_ids)} mixed vs {len(frozen_ids)} frozen"
            )
        for mixed_index, state_id in zip(
            sorted(mixed_ids, key=lambda index: float(mixed_levels[index]["energy_eV"])),
            frozen_ids,
            strict=True,
        ):
            mapping[mixed_index] = state_id
    return mapping


def build_candidate(
    parent: AtomicKineticDataset,
    identity_evidence: dict[str, Any],
    identity_sha: str,
    frozen_levels: dict[str, Any],
    mixed_levels: dict[int, dict[str, Any]],
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    if any(item.source_id == SOURCE_ID for item in parent.snapshot.sources):
        raise ValueError("R4.9 source id already exists in parent")
    lower_map = map_mixed_ar1_4p(mixed_levels, frozen_levels)
    existing_ids = {process.process_id for process in parent.processes}
    added: list[KineticProcess] = []
    seen_pairs: set[tuple[str, str, str]] = set()

    def add_process(payload: dict[str, Any]) -> None:
        process_id = str(payload["process_id"])
        if process_id in existing_ids:
            raise ValueError(f"process id collision: {process_id}")
        existing_ids.add(process_id)
        added.append(KineticProcess(**payload))

    target_ids = {
        int(row["fac_index"]): str(row["state_id"])
        for row in identity_evidence["admitted_identity_states"]
    }
    for record in identity_evidence["ci_tbr"]["target_records"]:
        upper_index = int(record["upper_fac_index"])
        upper_state_id = target_ids[upper_index]
        for block in record["blocks"]:
            if block["status"] != "computed_positive":
                continue
            lower_index = int(block["lower_fac_index"])
            if lower_index not in lower_map:
                continue
            lower_state_id = lower_map[lower_index]
            pair_key = ("ci", lower_state_id, upper_state_id)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            add_process({
                "process_id": f"r49fac:ion:{lower_state_id}->{upper_state_id}",
                "from_level_id": lower_state_id,
                "to_level_id": upper_state_id,
                "kind": "ionization",
                "quantity": "maxwellian_rate",
                "unit": "m3/s",
                "axis": "electron_temperature_eV",
                "grid_eV": [1.0 + 0.25 * i for i in range(15)],
                "values": list(block["ci_rates_m3_s"]),
                "source_id": SOURCE_ID,
            })
            add_process({
                "process_id": f"r49fac:tbr:{upper_state_id}->{lower_state_id}",
                "from_level_id": upper_state_id,
                "to_level_id": lower_state_id,
                "kind": "recombination",
                "recombination_mechanism": "three_body",
                "quantity": "maxwellian_three_body_rate",
                "unit": "m6/s",
                "axis": "electron_temperature_eV",
                "grid_eV": [1.0 + 0.25 * i for i in range(15)],
                "values": list(block["tbr_rates_m6_s"]),
                "source_id": SOURCE_ID,
            })
    for channel in identity_evidence["rr"]["target_channels"]:
        upper_index = int(channel["upper_fac_index"])
        lower_index = int(channel["lower_fac_index"])
        if upper_index not in target_ids or lower_index not in lower_map:
            continue
        upper_state_id = target_ids[upper_index]
        lower_state_id = lower_map[lower_index]
        pair_key = ("rr", upper_state_id, lower_state_id)
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)
        add_process({
            "process_id": f"r49fac:rr:{upper_state_id}->{lower_state_id}",
            "from_level_id": upper_state_id,
            "to_level_id": lower_state_id,
            "kind": "recombination",
            "recombination_mechanism": "radiative",
            "quantity": "maxwellian_rate",
            "unit": "m3/s",
            "axis": "electron_temperature_eV",
            "grid_eV": [1.0 + 0.25 * i for i in range(15)],
            "values": list(channel["rates_m3_s"]),
            "source_id": SOURCE_ID,
        })
    if len(added) != 36:
        raise ValueError(f"expected 36 new R4.9 processes, got {len(added)}")
    source = SourceRecord(
        source_id=SOURCE_ID,
        source_version=(
            "FAC 1.1.5 expanded mixed-charge Ar I/Ar II CI/TBR/RR "
            "(L046->87, L047->88 research identity)"
        ),
        access_date=ACCESS_DATE,
        source_hash=binding_hash({
            "identity_evidence_sha256": identity_sha,
            "mix_sha256": identity_evidence["fac_evidence"]["mix_sha256"],
            "ci_sha256": identity_evidence["fac_evidence"]["ci_sha256"],
            "transition_sha256": identity_evidence["fac_evidence"]["transition_sha256"],
        }),
        license_status="unknown",
    )
    candidate = parent.model_copy(update={
        "snapshot": parent.snapshot.model_copy(update={
            "snapshot_id": MODEL_ID,
            "sources": parent.snapshot.sources + (source,),
        }),
        "processes": parent.processes + tuple(added),
    })
    manifest = {
        "model_id": MODEL_ID,
        "parent_model_id": PARENT_ID,
        "parent_dataset_sha256": "",
        "levels": len(candidate.snapshot.levels),
        "processes": len(candidate.processes),
        "transition_count": len(candidate.snapshot.transitions),
        "added_process_count": len(added),
        "added_by_kind": {
            "ionization": sum(1 for item in added if item.kind == "ionization"),
            "tbr": sum(
                1 for item in added
                if item.kind == "recombination" and item.recombination_mechanism == "three_body"
            ),
            "rr": sum(
                1 for item in added
                if item.kind == "recombination" and item.recombination_mechanism == "radiative"
            ),
        },
        "added_process_ids": [item.process_id for item in added],
        "lower_level_mapping": {str(key): value for key, value in sorted(lower_map.items())},
        "admitted_identity_states": identity_evidence["admitted_identity_states"],
        "source": source.model_dump(mode="json"),
        "research_only": True,
        "production_admission": False,
    }
    return candidate, manifest


def process_sensitivity(
    parent: AtomicKineticDataset, candidate: AtomicKineticDataset,
) -> list[dict[str, Any]]:
    transitions = {
        item.transition_id: item for item in candidate.snapshot.transitions
    }
    results = []
    for condition in SENSITIVITY_CONDITIONS:
        solved = {}
        for label, dataset in (("parent", parent), ("candidate", candidate)):
            outcome = solve_atomic_kinetic_dataset(
                dataset,
                te_eV=float(condition["te_eV"]),
                ne_m3=float(condition["ne_m3"]),
                total_ar_m3=TOTAL_AR_M3,
            )
            require_solution_acceptance(outcome["solution_acceptance"], mode="fixed_ne")
            solved[label] = outcome
        parent_pop = solved["parent"]["population_m3"]
        candidate_pop = solved["candidate"]["population_m3"]
        max_relative = max(
            abs(float(candidate_pop[state]) / float(parent_pop[state]) - 1.0)
            for state in parent_pop if float(parent_pop[state]) > 0.0
        )
        lines = {}
        for name, (transition_id, _) in KEY_TRANSITIONS.items():
            transition = transitions[transition_id]
            base = float(parent_pop[transition.upper_level_id]) * transition.einstein_a_s
            value = float(candidate_pop[transition.upper_level_id]) * transition.einstein_a_s
            lines[name] = {
                "parent": base, "candidate": value, "relative_change": value / base - 1.0,
            }
        results.append({
            **condition,
            "max_relative_population_change": max_relative,
            "key_lines": lines,
            "charge_fraction_delta_pp": {
                key: (float(solved["candidate"]["fractions"][key])
                      - float(solved["parent"]["fractions"][key])) * 100.0
                for key in ("ArI", "ArII", "ArIII")
            },
        })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--parent-dataset", type=Path, required=True)
    parser.add_argument("--identity-evidence", type=Path, required=True)
    parser.add_argument("--mixed-levels", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, default=Path("outputs/r4-9/candidate"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-9/candidate-convergence.json"),
    )
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    parent = AtomicKineticDataset.model_validate_json(
        args.parent_dataset.read_text(encoding="utf-8")
    )
    identity = json.loads(args.identity_evidence.read_text(encoding="utf-8"))
    identity_sha = sha256_file(args.identity_evidence)
    mixed_levels = {
        int(item["index"]): item for item in parse_fac_levels(args.mixed_levels)
    }
    frozen_levels = {level.level_id: level for level in parent.snapshot.levels}
    candidate, manifest = build_candidate(
        parent, identity, identity_sha, frozen_levels, mixed_levels,
    )
    manifest["parent_dataset_sha256"] = sha256_file(args.parent_dataset)
    folder = args.candidate_root / MODEL_ID
    folder.mkdir(parents=True, exist_ok=True)
    dataset_path = folder / "dataset.json"
    dataset_path.write_text(candidate.model_dump_json() + "\n", encoding="utf-8", newline="\n")
    manifest["dataset_sha256"] = sha256_file(dataset_path)
    (folder / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n",
    )
    print(json.dumps({
        "model_id": MODEL_ID, "dataset_sha256": manifest["dataset_sha256"],
        "processes": manifest["processes"], "added": manifest["added_by_kind"],
    }, indent=2), flush=True)
    if args.build_only:
        return
    models = {
        "frozen_mcelroy45": base.dataset,
        PARENT_ID: parent,
        MODEL_ID: candidate,
    }
    rows = {name: [] for name in models}
    for condition in CONDITIONS:
        for name, dataset in models.items():
            print(f"solve {name} {condition['label']}", flush=True)
            rows[name].append(evaluate_dataset(dataset, condition))
    comparisons = {
        MODEL_ID: {
            "vs_frozen_mcelroy45": compare_rows(rows[MODEL_ID], rows["frozen_mcelroy45"]),
            "vs_r47_candidate": compare_rows(rows[MODEL_ID], rows[PARENT_ID]),
        },
    }
    for rows_by_model in rows.values():
        for row in rows_by_model:
            row.pop("_band_values", None)
    result = {
        "schema_version": "r4.9-candidate-convergence/1",
        "scope": (
            "Independent R4.9 candidate adding expanded-basis L046/L047 cross-charge "
            "processes; frozen model and gates unchanged."
        ),
        "research_only": True,
        "production_admission": False,
        "models": list(models),
        "conditions": list(CONDITIONS),
        "candidate_manifest": manifest,
        "rows": rows,
        "comparisons": comparisons,
        "process_sensitivity": process_sensitivity(parent, candidate),
        "all_solution_acceptance_ok": all(
            bool(row["solution_acceptance"].get("full_matrix_residual_ok"))
            and bool(row["solution_acceptance"].get("nonnegative_ok"))
            and bool(row["solution_acceptance"].get("particle_number_conservation_ok"))
            for rows_by_model in rows.values() for row in rows_by_model
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    print(json.dumps({"acceptance_ok": result["all_solution_acceptance_ok"]}, indent=2))


if __name__ == "__main__":
    main()
