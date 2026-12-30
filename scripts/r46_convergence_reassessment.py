"""R4.6 WP4 convergence reassessment for independent local research controls.

Compares the frozen McElroy45 baseline with an independent FAC-E1 local candidate
and the existing Top-25 internal control at identical conditions. No new
cross-charge process is admitted, so the frozen truncation evidence is reported
as an unchanged baseline rather than a claimed improvement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
    solve_atomic_kinetic_dataset_quasineutral,
)
from arspectwin.schemas import SourceRecord
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from arspectwin.spectra.cr_observables import KEY_LINES, thin_line_radiances

LOS_M = 0.05
KEY_LINE_NAMES = ("ArI_811p75", "ArI_750p59")
CONDITIONS = (
    {"label": "fixed_Te1_ne1e16", "mode": "fixed_ne",
     "te_eV": 1.0, "ne_m3": 1e16, "total_ar_m3": 1e18},
    {"label": "fixed_Te1_ne1e18", "mode": "fixed_ne",
     "te_eV": 1.0, "ne_m3": 1e18, "total_ar_m3": 1e18},
    {"label": "fixed_Te1p5_ne1e17", "mode": "fixed_ne",
     "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 1e18},
    {"label": "fixed_Te2_ne1e17", "mode": "fixed_ne",
     "te_eV": 2.0, "ne_m3": 1e17, "total_ar_m3": 1e18},
    {"label": "density_x10_Te1_ne1e18", "mode": "fixed_ne",
     "te_eV": 1.0, "ne_m3": 1e18, "total_ar_m3": 1e19},
    {"label": "quasineutral_Te1", "mode": "quasineutral",
     "te_eV": 1.0, "ne_m3": None, "total_ar_m3": 1e18},
)


CANDIDATE_MODEL_ID = "crv13_mcelroy45_r46_fac_e1_local_candidate"
FAC_E1_SOURCE_ID = "r46-fac-1.1.5-e1-fingerprints"
FAC_EVIDENCE_ACCESS_DATE = date(2026, 12, 30)


def write_exclusive_payload(path: Path, payload: str) -> None:
    """Create a new artifact or verify an existing identical one; never overwrite."""
    encoded = payload.encode("utf-8")
    expected_digest = hashlib.sha256(encoded).hexdigest()
    if path.exists():
        if sha256_file(path) != expected_digest:
            raise FileExistsError(
                f"refusing to overwrite existing artifact with different content: {path}"
            )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(encoded)


def create_fac_source_record(
    fac_evidence: dict[str, Any], fac_evidence_sha256: str,
) -> SourceRecord:
    fingerprints = fac_evidence.get("E1_fingerprints") or []
    binding = {
        "fac_evidence_sha256": fac_evidence_sha256,
        "fingerprints": sorted(
            [
                {
                    "from": item.get("from"),
                    "to": item.get("to"),
                    "fac_A_s-1": float(item["fac_A_s-1"]),
                    "frozen_A_s-1": float(item["frozen_A_s-1"]),
                }
                for item in fingerprints
            ],
            key=lambda item: (str(item["from"]), str(item["to"])),
        ),
    }
    digest = hashlib.sha256(
        json.dumps(binding, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return SourceRecord(
        source_id=FAC_E1_SOURCE_ID,
        source_version="FAC 1.1.5 cfg/J/parity E1 fingerprints (R4.5 capture control)",
        access_date=FAC_EVIDENCE_ACCESS_DATE,
        source_hash=f"sha256:{digest}",
        license_status="unknown",
    )


def build_e1_candidate(
    base_dataset: AtomicKineticDataset,
    base_dataset_sha256: str,
    fac_evidence: dict[str, Any],
    fac_evidence_sha256: str,
    out_root: Path,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    fingerprints = fac_evidence.get("E1_fingerprints") or []
    source_record = create_fac_source_record(fac_evidence, fac_evidence_sha256)
    if any(item.source_id == source_record.source_id for item in base_dataset.snapshot.sources):
        raise ValueError("FAC E1 source identity already exists in the frozen parent model")
    changes = []
    transitions = []
    for transition in base_dataset.snapshot.transitions:
        replacement = next(
            (
                item for item in fingerprints
                if item.get("from") == transition.upper_level_id
                and item.get("to") == transition.lower_level_id
            ),
            None,
        )
        if replacement is not None:
            fac_a = float(replacement["fac_A_s-1"])
            if fac_a <= 0.0:
                raise ValueError("FAC E1 replacement requires positive A")
            changes.append({
                "transition_id": transition.transition_id,
                "from": transition.upper_level_id,
                "to": transition.lower_level_id,
                "frozen_A_s-1": transition.einstein_a_s,
                "fac_A_s-1": fac_a,
                "ratio": fac_a / transition.einstein_a_s,
                "frozen_source_id": transition.source_id,
                "new_source_id": FAC_E1_SOURCE_ID,
                "transition_probability_reference": (
                    f"FAC 1.1.5 E1 fingerprint; {FAC_E1_SOURCE_ID}"
                ),
            })
            transitions.append(transition.model_copy(update={
                "einstein_a_s": fac_a,
                "source_id": FAC_E1_SOURCE_ID,
                "transition_probability_reference": (
                    f"FAC 1.1.5 E1 fingerprint; {FAC_E1_SOURCE_ID}"
                ),
            }))
        else:
            transitions.append(transition)
    if len(changes) != 2:
        raise ValueError("expected two matched FAC E1 fingerprints on the frozen model")
    candidate = base_dataset.model_copy(update={
        "snapshot": base_dataset.snapshot.model_copy(update={
            "snapshot_id": CANDIDATE_MODEL_ID,
            "sources": base_dataset.snapshot.sources + (source_record,),
            "transitions": tuple(transitions),
        }),
    })
    folder = out_root / CANDIDATE_MODEL_ID
    dataset_path = folder / "dataset.json"
    manifest_path = folder / "manifest.json"
    dataset_payload = candidate.model_dump_json() + "\n"
    write_exclusive_payload(dataset_path, dataset_payload)
    manifest = {
        "model_id": CANDIDATE_MODEL_ID,
        "parent_model_id": MCELROY45_MODEL_ID,
        "parent_dataset_sha256": base_dataset_sha256,
        "dataset_sha256": sha256_file(dataset_path),
        "changed_transitions": changes,
        "fac_source": source_record.model_dump(mode="json"),
        "fac_evidence_sha256": fac_evidence_sha256,
        "levels": len(candidate.snapshot.levels),
        "processes": len(candidate.processes),
        "coverage": "FAC 1.1.5 E1 fingerprint replacement only; no new cross-charge processes",
        "research_only": True,
        "production_admission": False,
    }
    write_exclusive_payload(manifest_path, json.dumps(manifest, indent=2) + "\n")
    return candidate, manifest


def evaluate_dataset(
    dataset: AtomicKineticDataset, condition: dict[str, Any],
) -> dict[str, Any]:
    if condition["mode"] == "fixed_ne":
        solved = solve_atomic_kinetic_dataset(
            dataset,
            te_eV=float(condition["te_eV"]),
            ne_m3=float(condition["ne_m3"]),
            total_ar_m3=float(condition["total_ar_m3"]),
        )
        require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
    else:
        solved = solve_atomic_kinetic_dataset_quasineutral(
            dataset,
            te_eV=float(condition["te_eV"]),
            total_ar_m3=float(condition["total_ar_m3"]),
        )
        require_solution_acceptance(solved["solution_acceptance"], mode="quasineutral")
    populations = solved["population_m3"]
    lines = {}
    for name in KEY_LINE_NAMES:
        transition_id = KEY_LINES[name]["transition_id"]
        transition = next(
            item for item in dataset.snapshot.transitions if item.transition_id == transition_id
        )
        photons = float(populations[transition.upper_level_id]) * transition.einstein_a_s
        lines[name] = {
            "transition_id": transition_id,
            "photons_m-3_s-1": photons,
            "vacuum_nm": transition.wavelength_nm,
        }
    ratio = lines["ArI_811p75"]["photons_m-3_s-1"] / lines["ArI_750p59"]["photons_m-3_s-1"]
    radiances = thin_line_radiances(dataset, populations, line_of_sight_m=LOS_M)
    bands = {
        "all_200_1100_nm": {"min_nm": 200.0, "max_nm": 1100.0},
        "visible_450_650_nm": {"min_nm": 450.0, "max_nm": 650.0},
        "near_ir_700_950_nm": {"min_nm": 700.0, "max_nm": 950.0},
    }
    band_radiance = {}
    band_lines = {}
    for band, limits in bands.items():
        total = 0.0
        count = 0
        values: dict[str, float] = {}
        for transition in dataset.snapshot.transitions:
            if limits["min_nm"] <= float(transition.wavelength_nm) <= limits["max_nm"]:
                value = float(radiances[transition.transition_id])
                total += value
                count += 1
                values[transition.transition_id] = value
        band_radiance[band] = total
        band_lines[band] = {"line_count": count, "values": values}
    return {
        "label": condition["label"],
        "mode": condition["mode"],
        "te_eV": condition["te_eV"],
        "ne_m3": condition["ne_m3"],
        "total_ar_m3": condition["total_ar_m3"],
        "solved_ne_m3": solved.get("ne_m3"),
        "fractions": solved["fractions"],
        "solution_acceptance": solved["solution_acceptance"],
        "relative_residual": solved["relative_residual"],
        "key_lines": lines,
        "key_line_ratio_811p75_over_750p59": ratio,
        "band_radiance_W_m2_sr": band_radiance,
        "_band_values": band_lines,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--top25-dataset", type=Path, required=True)
    parser.add_argument("--fac-evidence", type=Path, required=True)
    parser.add_argument("--cross-charge-audit", type=Path, required=True)
    parser.add_argument("--keyline-audit", type=Path, required=True)
    parser.add_argument("--truncation-evidence", type=Path, required=True)
    parser.add_argument("--candidate-root", type=Path, default=Path("outputs/r4-6/e1-candidate"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-6/convergence-reassessment.json"),
    )
    args = parser.parse_args()
    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    top25 = AtomicKineticDataset.model_validate_json(args.top25_dataset.read_text(encoding="utf-8"))
    fac_evidence = json.loads(args.fac_evidence.read_text(encoding="utf-8"))
    fac_evidence_sha256 = sha256_file(args.fac_evidence)
    candidate, manifest = build_e1_candidate(
        base.dataset, base.entry["dataset_sha256"], fac_evidence,
        fac_evidence_sha256, args.candidate_root,
    )
    models = {
        "frozen_mcelroy45": base.dataset,
        "fac_e1_local_candidate": candidate,
        "top25_internal_control": top25,
    }
    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in models}
    for condition in CONDITIONS:
        for name, dataset in models.items():
            print(f"solve {name} {condition['label']}", flush=True)
            rows[name].append(evaluate_dataset(dataset, condition))
    comparisons = {}
    baseline_rows = rows["frozen_mcelroy45"]
    for name in ("fac_e1_local_candidate", "top25_internal_control"):
        comparisons[name] = []
        for candidate_row, baseline_row in zip(rows[name], baseline_rows, strict=True):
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
                shared_keys = set(base_values) | set(cand_values)
                l1 = sum(
                    abs(float(cand_values.get(key, 0.0)) - float(base_values.get(key, 0.0)))
                    for key in shared_keys
                )
                bands[band] = {
                    "relative_integrated_change": (
                        cand_total / base_total - 1.0 if base_total > 0 else None
                    ),
                    "relative_l1_spectrum_difference": l1 / base_total if base_total > 0 else None,
                }
            comparisons[name].append({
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
            })
    for rows_by_model in rows.values():
        for row in rows_by_model:
            del row["_band_values"]
    truncation = json.loads(args.truncation_evidence.read_text(encoding="utf-8"))
    truncation_rows = truncation.get("rows", [])
    max_visible = 0.0
    for row in truncation_rows:
        for segment in ("C10_to_E15", "E15_to_E20"):
            value = row.get(segment, {}).get("visible_NIR_abs_relative_change")
            if value is not None:
                max_visible = max(max_visible, float(value))
    cross_charge = json.loads(args.cross_charge_audit.read_text(encoding="utf-8"))
    keyline = json.loads(args.keyline_audit.read_text(encoding="utf-8"))
    result = {
        "schema_version": "r4.6-convergence-reassessment/1",
        "scope": (
            "Independent local research controls only; frozen default and "
            "admission gates unchanged."
        ),
        "models": list(models),
        "conditions": list(CONDITIONS),
        "rows": rows,
        "comparisons_vs_frozen_mcelroy45": comparisons,
        "candidate_manifest": manifest,
        "cross_charge_admitted_process_count": cross_charge.get("admitted_process_count"),
        "cross_charge_status": cross_charge.get("reason_not_admitted"),
        "keyline_audit_summary": {
            "conditions": len(keyline.get("conditions", [])),
            "e1_sensitivity_records": sum(
                len(row.get("E1_single_factor_sensitivity", []))
                for row in keyline.get("conditions", [])
            ),
            "adf15_comparison_present": keyline.get("adf15_comparison") is not None,
        },
        "frozen_truncation_evidence": {
            "source": args.truncation_evidence.as_posix(),
            "sha256": sha256_file(args.truncation_evidence),
            "passes_by_policy": truncation.get("passes_by_policy"),
            "max_visible_NIR_abs_relative_change": max_visible,
            "status": "unchanged_baseline_no_new_admitted_cross_charge_data",
        },
        "research_only": True,
        "production_admission": False,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
