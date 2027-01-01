"""Build and evaluate the R4.9.1 candidate with qualified CI/TBR/RR triplets."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_transition_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.schemas import SourceRecord
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r46_convergence_reassessment import (
    CONDITIONS,
    evaluate_dataset,
    write_exclusive_payload,
)
from scripts.r46_keyline_excitation_audit import KEY_TRANSITIONS
from scripts.r47_candidate_and_convergence import compare_rows, verify_parent_dataset_hash
from scripts.r48_mixed_charge_closure import TE_GRID, verify_level_tables
from scripts.r49_mixed_charge_identity import EXPECTED_ADMITTED, analyze_ci, analyze_rr
from scripts.r491_atomic_identity import (
    calibration_energies,
    match_neutral_4p,
    target_energy,
    validate_rate_triplet,
)

MODEL_ID = "crv13_mcelroy45_r491_ar1_ar2_candidate"
PARENT_ID = "crv13_mcelroy45_r47_kinetics_local_candidate"
SOURCE_ID = "r491-fac-1.1.5-ar1-ar2-calibrated"
ACCESS_DATE = date(2026, 12, 31)
HISTORICAL_TRIPLET_COUNT = 12
R491_TRIPLET_COUNT = 3
TOTAL_AR_M3 = 1.0e18
SENSITIVITY_CONDITIONS = (
    {"label": "Te3_ne1e18", "te_eV": 3.0, "ne_m3": 1.0e18},
    {"label": "Te4p5_ne1e18", "te_eV": 4.5, "ne_m3": 1.0e18},
    {"label": "Te4p5_ne1e19", "te_eV": 4.5, "ne_m3": 1.0e19},
)


def binding_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def collect_triplets(
    ci_summary: dict, rr_summary: dict,
) -> dict[tuple[int, int], tuple[dict, dict]]:
    if rr_summary["overlap_gate_passed"] is not True:
        raise ValueError("RR overlap gate failed")
    ci, rr = {}, {}
    for record in ci_summary["target_records"]:
        for block in record["blocks"]:
            key = (record["upper_fac_index"], block["lower_fac_index"])
            if key in ci:
                raise ValueError(f"duplicate CI channel: {key}")
            ci[key] = block
    for block in rr_summary["target_channels"]:
        key = (block["upper_fac_index"], block["lower_fac_index"])
        if key in rr:
            raise ValueError(f"duplicate RR channel: {key}")
        rr[key] = block
    positive = {key for key, block in ci.items() if block["status"] == "computed_positive"}
    if positive != rr.keys():
        raise ValueError(f"CI/RR positive channel sets differ: {sorted(positive ^ rr.keys())}")
    return {key: (ci[key], rr[key]) for key in sorted(positive)}


def verify_triplet_roster(
    legacy: set[tuple[int, int]], calibrated: set[tuple[int, int]], neutral_indices: set[int],
) -> None:
    if len(legacy) != HISTORICAL_TRIPLET_COUNT:
        raise ValueError(
            f"expected {HISTORICAL_TRIPLET_COUNT} historical triplets, got {len(legacy)}"
        )
    eligible = {key for key in legacy if key[1] in neutral_indices}
    if len(eligible) != R491_TRIPLET_COUNT:
        raise ValueError(
            f"expected {R491_TRIPLET_COUNT} identity-qualified triplets, got {eligible}"
        )
    recalculated = {key for key in calibrated if key[1] in neutral_indices}
    if recalculated != eligible:
        raise ValueError(f"calibrated identity-qualified triplet roster changed: {recalculated}")


def build_candidate(
    parent: AtomicKineticDataset,
    lower_map: dict[int, str],
    target_ids: dict[int, str],
    legacy: dict[tuple[int, int], tuple[dict, dict]],
    calibrated: dict[tuple[int, int], tuple[dict, dict]],
    source_hashes: dict[str, Any],
    original_levels: dict[int, dict[str, Any]],
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    if any(item.source_id == SOURCE_ID for item in parent.snapshot.sources):
        raise ValueError("R4.9.1 source id already exists in parent")
    verify_triplet_roster(set(legacy), set(calibrated), set(lower_map))
    levels = {level.level_id: level for level in parent.snapshot.levels}
    existing_ids = {process.process_id for process in parent.processes}
    existing_channels = {
        (p.kind, p.recombination_mechanism, p.from_level_id, p.to_level_id)
        for p in parent.processes
    }
    added: list[KineticProcess] = []
    audits = []
    for (upper, lower), (old_ci, old_rr) in legacy.items():
        ion = levels[target_ids[upper]]
        fac_lower, fac_upper = original_levels[lower], original_levels[upper]
        old_quality = validate_rate_triplet(
            old_ci, old_rr, gap=fac_upper["energy_eV"] - fac_lower["energy_eV"],
            neutral_weight=fac_lower["degeneracy"], ion_weight=fac_upper["degeneracy"],
        )
        row = {
            "fac_indices": [lower, upper],
            "source_fac_checks": old_quality,
            "old_rates": "superseded",
            "status": "identity_unresolved",
        }
        audits.append(row)
        if lower not in lower_map:
            continue
        neutral = levels[lower_map[lower]]
        row["neutral_state"] = neutral.level_id
        row["ion_state"] = ion.level_id
        ci, rr = calibrated[upper, lower]
        row["candidate_checks"] = validate_rate_triplet(
            ci, rr, gap=target_energy(ion) - target_energy(neutral),
            neutral_weight=neutral.degeneracy, ion_weight=ion.degeneracy,
        )
        row["status"] = "admitted_research_only"
        channels = (
            ("ion", neutral.level_id, ion.level_id, "ionization", None,
             "maxwellian_rate", "m3/s", ci["ci_rates_m3_s"]),
            ("tbr", ion.level_id, neutral.level_id, "recombination", "three_body",
             "maxwellian_three_body_rate", "m6/s", ci["tbr_rates_m6_s"]),
            ("rr", ion.level_id, neutral.level_id, "recombination", "radiative",
             "maxwellian_rate", "m3/s", rr["rates_m3_s"]),
        )
        for prefix, from_id, to_id, kind, mechanism, quantity, unit, values in channels:
            process_id = f"r491fac:{prefix}:{from_id}->{to_id}"
            key = (kind, mechanism, from_id, to_id)
            if process_id in existing_ids or key in existing_channels:
                raise ValueError(f"duplicate physical channel or process id: {process_id}")
            existing_ids.add(process_id)
            existing_channels.add(key)
            added.append(KineticProcess(
                process_id=process_id, from_level_id=from_id, to_level_id=to_id, kind=kind,
                recombination_mechanism=mechanism, quantity=quantity, unit=unit,
                axis="electron_temperature_eV", grid_eV=TE_GRID, values=tuple(values),
                source_id=SOURCE_ID,
            ))
    source = SourceRecord(
        source_id=SOURCE_ID,
        source_version="FAC 1.1.5 expanded Ar I/Ar II, individually calibrated CI/TBR/RR",
        access_date=ACCESS_DATE,
        source_hash=binding_hash(source_hashes),
        license_status="unknown",
    )
    candidate = parent.model_copy(update={
        "snapshot": parent.snapshot.model_copy(update={
            "snapshot_id": MODEL_ID, "sources": parent.snapshot.sources + (source,),
        }),
        "processes": parent.processes + tuple(added),
    })
    manifest = {
        "model_id": MODEL_ID,
        "parent_model_id": PARENT_ID,
        "levels": len(candidate.snapshot.levels),
        "processes": len(candidate.processes),
        "transition_count": len(candidate.snapshot.transitions),
        "added_process_count": len(added),
        "added_process_ids": [item.process_id for item in added],
        "lower_level_mapping": {str(key): value for key, value in sorted(lower_map.items())},
        "admitted_identity_states": {str(key): value for key, value in sorted(target_ids.items())},
        "rate_triplet_audit": audits,
        "source_evidence_sha256": source_hashes,
        "source": source.model_dump(mode="json"),
        "research_only": True,
        "production_admission": False,
    }
    return candidate, manifest


def checked_fac_tables(args: argparse.Namespace, identity: dict, parent: AtomicKineticDataset):
    original_levels = parse_fac_levels(args.mixed_levels)
    if sha256_file(args.mixed_levels) != identity["fac_evidence"]["lev_sha256"]:
        raise ValueError("original FAC level table hash disagrees with identity evidence")
    neutral_lev = args.neutral_tr_root / "mixed.lev"
    neutral_tr = args.neutral_tr_root / "mixed.tr"
    verify_level_tables({"ci": original_levels, "neutral_tr": parse_fac_levels(neutral_lev)})
    original = {row["index"]: row for row in original_levels}
    lower_map, fingerprints = match_neutral_4p(
        parent, original, parse_fac_transition_table(neutral_tr),
    )
    target_ids = {row["fac_index"]: row["state_id"] for row in identity["admitted_identity_states"]}
    if target_ids != {index: state for state, index in EXPECTED_ADMITTED.items()}:
        raise ValueError("invalid Ar II identity roster for the expanded basis")
    if not identity["cross_run_level_identity"]["consistent"]:
        raise ValueError("original mixed-charge identity consistency failed")
    correction = json.loads(args.calibration.read_bytes())["energies_by_fac_index"]
    if correction != calibration_energies(parent, lower_map | target_ids):
        raise ValueError("energy calibration file disagrees with identity-qualified states")
    levels = {level.level_id: level for level in parent.snapshot.levels}
    ci_lev = args.calibrated_ci_root / "mixed.lev"
    ci_rates = args.calibrated_ci_root / "mixed.cir"
    ci_levels = parse_fac_levels(ci_lev)
    rr_tables = {f"rr_seg{i}": args.calibrated_rr_root / f"seg{i}" / "mixed.lev" for i in range(3)}
    verify_level_tables({"ci": ci_levels, **{k: parse_fac_levels(p) for k, p in rr_tables.items()}})
    calibrated = {row["index"]: row for row in ci_levels}
    if original.keys() != calibrated.keys():
        raise ValueError("calibrated FAC state roster changed")
    identity_fields = ("two_j", "parity", "configuration", "tail")
    for index, row in calibrated.items():
        if any(original[index][key] != row[key] for key in identity_fields):
            raise ValueError(f"calibration changed FAC state identity: {index}")
    for index, state in (lower_map | target_ids).items():
        level = levels[state]
        if (calibrated[index]["degeneracy"] != level.degeneracy
                or abs(calibrated[index]["energy_eV"] - target_energy(level)) > 1e-5):
            raise ValueError(f"calibrated FAC state does not match candidate: {index} -> {state}")

    legacy = collect_triplets(identity["ci_tbr"], identity["rr"])
    ci = analyze_ci(ci_rates, calibrated, {value: key for key, value in target_ids.items()})
    rr = analyze_rr(args.calibrated_rr_root, set(target_ids))
    # The calibrated RR panel intentionally covers 4p only.
    for record in ci["target_records"]:
        record["blocks"] = [block for block in record["blocks"]
                            if block["lower_configuration"] == "3p5.4p1"]
    calibrated_triplets = collect_triplets(ci, rr)
    hashes = {
        "original_identity": sha256_file(args.identity_evidence),
        "original_lev": sha256_file(args.mixed_levels),
        "neutral_lev": sha256_file(neutral_lev),
        "neutral_tr": sha256_file(neutral_tr),
        "calibrated_ci_lev": sha256_file(ci_lev),
        "calibrated_ci_rates": sha256_file(ci_rates),
        "calibrated_rr_levels": {key: sha256_file(path) for key, path in rr_tables.items()},
        "calibrated_rr_data": rr["fragments"],
        "calibration": sha256_file(args.calibration),
        "fac_input_script": sha256_file(
            Path(__file__).with_name("fac_inputs") / "r49_mixed_charge_expanded.py"
        ),
    }
    return lower_map, target_ids, legacy, calibrated_triplets, hashes, original, fingerprints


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
    parser.add_argument("--neutral-tr-root", type=Path, required=True)
    parser.add_argument("--calibrated-ci-root", type=Path, required=True)
    parser.add_argument("--calibrated-rr-root", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, default=Path("outputs/r4-9-1/qualified"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-9-1/candidate-convergence.json"),
    )
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    if args.out.exists() and not args.build_only:
        raise FileExistsError(f"use a new candidate evidence path: {args.out}")
    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    parent_manifest = args.parent_dataset.with_name("manifest.json")
    if not parent_manifest.is_file():
        raise FileNotFoundError(f"missing R4.7 parent manifest: {parent_manifest}")
    expected_parent_hash = verify_parent_dataset_hash(args.parent_dataset, parent_manifest)
    parent_bytes = args.parent_dataset.read_bytes()
    if hashlib.sha256(parent_bytes).hexdigest() != expected_parent_hash:
        raise ValueError("R4.7 parent dataset changed while loading")
    parent = AtomicKineticDataset.model_validate_json(parent_bytes)
    if parent.snapshot.snapshot_id != PARENT_ID:
        raise ValueError(f"unexpected R4.7 parent {parent.snapshot.snapshot_id}")
    identity = json.loads(args.identity_evidence.read_bytes())
    *inputs, fingerprints = checked_fac_tables(args, identity, parent)
    candidate, manifest = build_candidate(parent, *inputs)
    manifest["parent_dataset_sha256"] = expected_parent_hash
    manifest["frozen_dataset_sha256"] = base.entry["dataset_sha256"]
    manifest["neutral_e1_fingerprints"] = fingerprints
    folder = args.candidate_root / MODEL_ID
    folder.mkdir(parents=True, exist_ok=True)
    dataset_path = folder / "dataset.json"
    write_exclusive_payload(dataset_path, candidate.model_dump_json() + "\n")
    manifest["dataset_sha256"] = sha256_file(dataset_path)
    write_exclusive_payload(folder / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({
        "model_id": MODEL_ID, "dataset_sha256": manifest["dataset_sha256"],
        "processes": manifest["processes"], "added": manifest["added_process_count"],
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
        "schema_version": "r4.9.1-candidate-convergence/1",
        "scope": (
            "R4.9.1 candidate adding identity-qualified, individually energy-calibrated "
            "L046/L047 cross-charge processes."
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
