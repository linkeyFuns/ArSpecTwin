"""R4.7 WP4: assemble the independent research candidate and compare at six conditions.

Candidate starts from the frozen Top-25 internal extension dataset and applies:
1. calibrated ground -> high-state Ar I excitation (and detailed-balance deexcitation);
2. fixed-internal-grid converged Ar II -> Ar I RR channels (where endpoint identity matches);
3. newly identified Ar II <-> Ar III CI/TBR processes for L017, L047 and L046.

The frozen McElroy45 baseline and Top-25 internal control are solved at the same
six conditions. All new rates remain research-only; frozen models and gates are
not modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.schemas import SourceRecord
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r46_convergence_reassessment import (
    CONDITIONS,
    KEY_LINE_NAMES,
    evaluate_dataset,
    write_exclusive_payload,
)

CANDIDATE_MODEL_ID = "crv13_mcelroy45_r47_kinetics_local_candidate"
PARENT_TOP25_ID = "crv13_mcelroy45_r44_top25_internal_extension_control"
CE_SOURCE_ID = "r47-fac-1.1.5-ar1-ce-calibrated"
RR_SOURCE_ID = "r47-fac-1.1.5-ar2-rr-fixed-internal"
CROSS_CHARGE_SOURCE_ID = "r47-fac-1.1.5-ar2-cross-charge"
ACCESS_DATE = date(2026, 12, 31)

RR_CHANNELS = {
    (1, 33): ("ArII:T01", "ArI:T02"),
    (1, 34): ("ArII:T02", "ArI:T02"),
    (17, 33): ("ArII:T01", "ArI:AKD82_F021"),
}


def _binding_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def require_rr_grid_convergence(rr_evidence: dict[str, Any]) -> None:
    if rr_evidence.get("grid_converged_research_rates") is not True:
        raise ValueError("RR grid convergence gate has not passed; candidate refused")
    for label in ("internal48", "radial1800_internal64"):
        comparison = rr_evidence.get("comparisons_vs_internal64", {}).get(label, {})
        if not comparison.get("channel_set_complete") or comparison.get(
            "zero_value_mismatch_count", 1
        ) != 0:
            raise ValueError(f"RR convergence comparison {label} is incomplete")


def verify_parent_dataset_hash(dataset_path: Path, manifest_path: Path) -> str:
    actual = sha256_file(dataset_path)
    if manifest_path.is_file():
        recorded = json.loads(manifest_path.read_text(encoding="utf-8")).get(
            "dataset_sha256"
        )
        if recorded is None:
            raise ValueError(f"parent manifest has no dataset_sha256: {manifest_path}")
        if recorded != actual:
            raise ValueError(
                f"parent dataset hash mismatch: manifest {recorded} != actual {actual}"
            )
    return actual


def build_candidate(
    top25: AtomicKineticDataset,
    ce_evidence: dict[str, Any],
    ce_sha: str,
    rr_evidence: dict[str, Any],
    rr_sha: str,
    cross_evidence: dict[str, Any],
    cross_sha: str,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    require_rr_grid_convergence(rr_evidence)
    ce_rates = ce_evidence["ground_to_high_rates_for_candidate"]
    reference_rates = rr_evidence["reference_rates_by_key"]
    rr_channels = {}
    for key in RR_CHANNELS:
        key_string = f"{key[0]},{key[1]}"
        if key_string not in reference_rates:
            raise ValueError(f"RR candidate channel {key} missing from reference rates")
        rr_channels[key] = reference_rates[key_string]
    for key, row in rr_channels.items():
        if not row["quality"]["integration_quality_passed"]:
            raise ValueError(f"RR candidate channel {key} failed integration quality")
    cross_processes = cross_evidence["admitted_processes"]
    if len(cross_processes) != 30:
        raise ValueError(f"expected 30 cross-charge processes, got {len(cross_processes)}")
    admitted_states = {
        str(item["state_id"]) for item in cross_evidence["admitted_identity_states"]
    }
    if len(admitted_states) != 3:
        raise ValueError(f"expected 3 admitted Ar II states, got {sorted(admitted_states)}")
    for process in cross_processes:
        endpoints = {process["from_level_id"], process["to_level_id"]}
        if not (endpoints & admitted_states):
            raise ValueError(
                f"cross-charge process {process['process_id']} has no admitted Ar II state"
            )
    ce_source = SourceRecord(
        source_id=CE_SOURCE_ID,
        source_version="FAC 1.1.5 Ar I ground->high CE with NIST-aligned level energies",
        access_date=ACCESS_DATE,
        source_hash=_binding_hash({
            "baseline_cer_sha256": ce_evidence["fac_evidence"]["baseline_cer_sha256"],
            "calibrated_cer_sha256": ce_evidence["fac_evidence"]["calibrated_cer_sha256"],
            "calibration_sha256": ce_evidence["fac_evidence"]["calibration_file_sha256"],
            "evidence_sha256": ce_sha,
        }),
        license_status="unknown",
    )
    rr_source = SourceRecord(
        source_id=RR_SOURCE_ID,
        source_version="FAC 1.1.5 fixed-internal-grid QK_INTERPOLATE converged RR",
        access_date=ACCESS_DATE,
        source_hash=_binding_hash({
            "evidence_sha256": rr_sha,
            "int64_seg0_sha256": rr_evidence["panels"]["internal64"]["fragments"][0][
                "rr_sha256"
            ],
        }),
        license_status="unknown",
    )
    cross_source = SourceRecord(
        source_id=CROSS_CHARGE_SOURCE_ID,
        source_version="FAC 1.1.5 E1-fingerprinted Ar II/Ar III identity and CI tables",
        access_date=ACCESS_DATE,
        source_hash=_binding_hash({
            "evidence_sha256": cross_sha,
            "cir_sha256": cross_evidence["fac_evidence"]["cir_sha256"],
            "mix_sha256": cross_evidence["fac_evidence"]["mix_sha256"],
            "transition_sha256": cross_evidence["fac_evidence"]["transition_sha256"],
        }),
        license_status="unknown",
    )
    existing_sources = {item.source_id for item in top25.snapshot.sources}
    new_source_ids = {CE_SOURCE_ID, RR_SOURCE_ID, CROSS_CHARGE_SOURCE_ID}
    if existing_sources & new_source_ids:
        raise ValueError("candidate source identities already exist in parent dataset")
    existing_process_ids = {item.process_id for item in top25.processes}

    changed_ce = []
    changed_rr = []
    updated_processes = []
    for process in top25.processes:
        if (
            process.process_id.startswith("fac82_exc:ArI:T01->ArI:AKD82_F")
            and process.kind == "excitation"
        ):
            state_id = process.to_level_id
            row = ce_rates[state_id]
            values = tuple(float(value) for value in row["excitation_rate_m3_s"])
            if values != tuple(float(value) for value in process.values):
                changed_ce.append(process.process_id)
            updated_processes.append(process.model_copy(update={
                "values": values, "source_id": CE_SOURCE_ID,
            }))
            continue
        if (
            process.process_id.startswith("fac82_deexc:ArI:AKD82_F")
            and process.to_level_id == "ArI:T01" and process.kind == "deexcitation"
        ):
            state_id = process.from_level_id
            row = ce_rates[state_id]
            values = tuple(float(value) for value in row["deexcitation_rate_m3_s"])
            if values != tuple(float(value) for value in process.values):
                changed_ce.append(process.process_id)
            updated_processes.append(process.model_copy(update={
                "values": values, "source_id": CE_SOURCE_ID,
            }))
            continue
        if (
            process.kind == "recombination"
            and process.recombination_mechanism == "radiative"
            and process.process_id.startswith("crv1_rr:")
        ):
            for key, (parent, target) in RR_CHANNELS.items():
                if process.from_level_id == parent and process.to_level_id == target:
                    row = rr_channels[key]
                    values = tuple(float(value) for value in row["rates_m3_s"])
                    if values != tuple(float(value) for value in process.values):
                        changed_rr.append(process.process_id)
                    updated_processes.append(process.model_copy(update={
                        "values": values, "source_id": RR_SOURCE_ID,
                    }))
                    break
            else:
                updated_processes.append(process)
            continue
        updated_processes.append(process)
    if len(changed_ce) != 172:
        raise ValueError(
            f"expected 172 changed CE/CE-deexcitation processes, got {len(changed_ce)}"
        )
    if len(changed_rr) != 3:
        raise ValueError(f"expected 3 replaced RR processes, got {len(changed_rr)}")
    added_processes = []
    for item in cross_processes:
        if item["process_id"] in existing_process_ids:
            raise ValueError(f"cross-charge process ID collision: {item['process_id']}")
        payload = {
            key: value for key, value in item.items()
            if key in KineticProcess.model_fields
        }
        added_processes.append(KineticProcess(**payload))
    candidate = top25.model_copy(update={
        "snapshot": top25.snapshot.model_copy(update={
            "snapshot_id": CANDIDATE_MODEL_ID,
            "sources": top25.snapshot.sources + (ce_source, rr_source, cross_source),
        }),
        "processes": tuple(updated_processes) + tuple(added_processes),
    })
    manifest = {
        "model_id": CANDIDATE_MODEL_ID,
        "parent_model_id": PARENT_TOP25_ID,
        "parent_dataset_sha256": "",
        "levels": len(candidate.snapshot.levels),
        "level_count": len(candidate.snapshot.levels),
        "processes": len(candidate.processes),
        "process_count": len(candidate.processes),
        "transition_count": len(candidate.snapshot.transitions),
        "changed_ce_process_count": len(changed_ce),
        "changed_ce_process_ids_sample": changed_ce[:8],
        "changed_rr_process_count": len(changed_rr),
        "changed_rr_process_ids": changed_rr,
        "added_cross_charge_process_count": len(added_processes),
        "added_cross_charge_process_ids": [item.process_id for item in added_processes],
        "sources": [item.model_dump(mode="json") for item in (ce_source, rr_source, cross_source)],
        "evidence_sha256": {"ce": ce_sha, "rr": rr_sha, "cross_charge": cross_sha},
        "rr_grid_convergence_gate_passed": True,
        "coverage": (
            "Top-25 internal extension plus calibrated ground CE, converged RR, "
            "and Ar II/Ar III CI/TBR for L017, L047, L046"
        ),
        "research_only": True,
        "production_admission": False,
    }
    return candidate, manifest


def compare_rows(
    candidate_rows: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    comparisons = []
    for candidate_row, baseline_row in zip(candidate_rows, baseline_rows, strict=True):
        key_lines = {}
        for line_name in KEY_LINE_NAMES:
            base_value = float(baseline_row["key_lines"][line_name]["photons_m-3_s-1"])
            cand_value = float(candidate_row["key_lines"][line_name]["photons_m-3_s-1"])
            key_lines[line_name] = {
                "baseline_photons_m-3_s-1": base_value,
                "candidate_photons_m-3_s-1": cand_value,
                "relative_change": cand_value / base_value - 1.0 if base_value > 0 else None,
            }
        bands = {}
        for band in baseline_row["band_radiance_W_m2_sr"]:
            base_total = float(baseline_row["band_radiance_W_m2_sr"][band])
            cand_total = float(candidate_row["band_radiance_W_m2_sr"][band])
            base_values = baseline_row["_band_values"][band]["values"]
            cand_values = candidate_row["_band_values"][band]["values"]
            shared = set(base_values) | set(cand_values)
            l1 = sum(
                abs(float(cand_values.get(key, 0.0)) - float(base_values.get(key, 0.0)))
                for key in shared
            )
            bands[band] = {
                "relative_integrated_change": (
                    cand_total / base_total - 1.0 if base_total > 0 else None
                ),
                "relative_l1_spectrum_difference": l1 / base_total if base_total > 0 else None,
            }
        base_total_lines = sum(
            float(row["photons_m-3_s-1"]) for row in baseline_row["key_lines"].values()
        )
        comparisons.append({
            "label": candidate_row["label"],
            "te_eV": candidate_row["te_eV"],
            "ne_m3": candidate_row["ne_m3"],
            "fraction_delta_pp": {
                species: (
                    float(candidate_row["fractions"].get(species, 0.0))
                    - float(baseline_row["fractions"].get(species, 0.0))
                ) * 100.0
                for species in ("ArI", "ArII", "ArIII")
            },
            "key_lines": key_lines,
            "key_line_ratio_relative_change": (
                float(candidate_row["key_line_ratio_811p75_over_750p59"])
                / float(baseline_row["key_line_ratio_811p75_over_750p59"]) - 1.0
            ),
            "spectral_bands": bands,
            "all_key_line_baseline_photons_reference": base_total_lines,
        })
    return comparisons


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--top25-dataset", type=Path, required=True)
    parser.add_argument("--ce-evidence", type=Path, required=True)
    parser.add_argument("--rr-evidence", type=Path, required=True)
    parser.add_argument("--cross-charge-evidence", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, default=Path("outputs/r4-7/candidate"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-7/convergence-reassessment.json"),
    )
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    top25 = AtomicKineticDataset.model_validate_json(
        args.top25_dataset.read_text(encoding="utf-8")
    )
    ce_evidence = json.loads(args.ce_evidence.read_text(encoding="utf-8"))
    rr_evidence = json.loads(args.rr_evidence.read_text(encoding="utf-8"))
    cross_evidence = json.loads(args.cross_charge_evidence.read_text(encoding="utf-8"))
    ce_sha = sha256_file(args.ce_evidence)
    rr_sha = sha256_file(args.rr_evidence)
    cross_sha = sha256_file(args.cross_charge_evidence)
    candidate, manifest = build_candidate(
        top25, ce_evidence, ce_sha, rr_evidence, rr_sha, cross_evidence, cross_sha,
    )
    parent_manifest_path = args.top25_dataset.parent / "manifest.json"
    parent_top25_sha = verify_parent_dataset_hash(args.top25_dataset, parent_manifest_path)
    manifest["parent_dataset_sha256"] = parent_top25_sha
    manifest["frozen_baseline_dataset_sha256"] = base.entry["dataset_sha256"]
    folder = args.candidate_root / CANDIDATE_MODEL_ID
    dataset_path = folder / "dataset.json"
    manifest_path = folder / "manifest.json"
    dataset_payload = candidate.model_dump_json() + "\n"
    write_exclusive_payload(dataset_path, dataset_payload)
    manifest["dataset_sha256"] = sha256_file(dataset_path)
    write_exclusive_payload(manifest_path, json.dumps(manifest, indent=2) + "\n")
    if args.build_only:
        print(json.dumps({
            "model_id": CANDIDATE_MODEL_ID,
            "dataset_sha256": manifest["dataset_sha256"],
            "levels": manifest["levels"], "processes": manifest["processes"],
        }, indent=2))
        return
    models = {
        "frozen_mcelroy45": base.dataset,
        f"{PARENT_TOP25_ID}": top25,
        CANDIDATE_MODEL_ID: candidate,
    }
    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in models}
    for condition in CONDITIONS:
        for name, dataset in models.items():
            print(f"solve {name} {condition['label']}", flush=True)
            rows[name].append(evaluate_dataset(dataset, condition))
    candidate_name = CANDIDATE_MODEL_ID
    frozen_rows = rows["frozen_mcelroy45"]
    top25_rows = rows[PARENT_TOP25_ID]
    comparisons = {
        "vs_frozen_mcelroy45": compare_rows(rows[candidate_name], frozen_rows),
        "vs_top25_internal_control": compare_rows(rows[candidate_name], top25_rows),
        "top25_control_vs_frozen_mcelroy45": compare_rows(top25_rows, frozen_rows),
    }
    for rows_by_model in rows.values():
        for row in rows_by_model:
            del row["_band_values"]
    result = {
        "schema_version": "r4.7-convergence-reassessment/1",
        "scope": (
            "Independent local research candidate; frozen default model and "
            "admission gates unchanged."
        ),
        "models": list(models),
        "conditions": list(CONDITIONS),
        "candidate_manifest": manifest,
        "rows": rows,
        "comparisons": comparisons,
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
    print(json.dumps({
        "dataset_sha256": manifest["dataset_sha256"],
        "changed_ce": manifest["changed_ce_process_count"],
        "changed_rr": manifest["changed_rr_process_count"],
        "added_cross_charge": manifest["added_cross_charge_process_count"],
        "acceptance_ok": result["all_solution_acceptance_ok"],
    }, indent=2))


if __name__ == "__main__":
    main()
