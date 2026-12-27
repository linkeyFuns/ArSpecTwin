# ruff: noqa: E501
"""Replayable official McElroy 2024 Ar II data-product build and registry/manifest/bundle entry.

Path: Data Hub source record -> validated identity mapping -> Upsilon rate conversion ->
dataset assembly -> validation -> model registry/data manifest -> local bundle.
Historical audit scripts remain audit evidence; runtime consumers only use registry assets.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import (
    MAPPING_SUMMARY_PATH,
    SOURCE_RECORD_PATH,
    build_mcelroy45_dataset,
    build_mcelroy250_internal_dataset,
    default_raw_path,
    load_parsed_source,
    mapping_rows_from_audit,
    require_build_inputs,
    source_record,
    write_provenance,
)
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_asset_entry,
    get_model_entry,
    load_data_manifest,
    load_registry,
    package_model_bundle,
    resolve_model_asset,
    restore_model_bundle,
    verify_restored_asset,
)
from scripts.akd_common import write_json

TRACKED = ROOT / "docs/R2_DATA_PRODUCT_SUMMARY.json"
REGISTRY_PATH = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
MANIFEST_PATH = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
MC45_MODEL_ID = "crv13_mcelroy45_explicit_560"
MC250_MODEL_ID = "crv13_mcelroy250_internal_ar2"
BASE_MODEL_ID = "crv13_m10_explicit_560"


def _relative_bundle_summary(created: dict[str, Any], model_id: str) -> dict[str, Any]:
    summary = dict(created)
    for key in ("bundle_dir", "manifest_path"):
        if key in summary:
            path = Path(str(summary[key]))
            try:
                summary[key] = path.resolve().relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                summary[key] = path.name
    return summary


def _build_or_verify_bundle(model_id: str, destination: Path) -> dict[str, Any]:
    target = destination / model_id / "BUNDLE_MANIFEST.json"
    if target.is_file():
        payload = json.loads(target.read_text(encoding="utf-8"))
        if payload.get("model_id") != model_id:
            raise ValueError(f"existing bundle manifest model mismatch: {target}")
        dataset_file = next(item for item in payload["files"] if item["role"] == "dataset")
        actual = sha256_file(target.parent / dataset_file["name"])
        if actual != dataset_file["sha256"]:
            raise ValueError(f"existing bundle dataset hash mismatch: {model_id}")
        return _relative_bundle_summary(
            {"model_id": model_id, "bundle_dir": str(target.parent), "manifest_path": str(target), "reused": True, "dataset_sha256": actual},
            model_id,
        )
    created = package_model_bundle(model_id, destination)
    created["reused"] = False
    return _relative_bundle_summary(created, model_id)


def run_build(*, raw_path: Path | None = None, output_dir: Path | None = None, base_model_id: str = BASE_MODEL_ID) -> dict[str, Any]:
    started = time.perf_counter()
    out_dir = (output_dir or ROOT / "outputs/r2_mcelroy_release").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    registry = load_registry()
    base_entry = get_model_entry(registry, base_model_id)
    base_path = Path(resolve_model_asset(base_entry)["path"])
    if base_path.is_file() and sha256_file(base_path) != str(base_entry["dataset_sha256"]):
        raise ValueError("M10 base model hash mismatch")
    inputs = require_build_inputs(raw_path or default_raw_path(), base_path, None)
    raw_file = inputs["raw_mcelroy_dat"]
    parsed, raw_sha = load_parsed_source(raw_file)
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    mapping_rows = mapping_rows_from_audit(base, parsed)
    built45 = build_mcelroy45_dataset(base, parsed, mapping_rows, raw_sha)
    dataset45_path = out_dir / "M10E20_mcelroy45_explicit_560_rebuilt.json"
    write_json(dataset45_path, built45.model_dump(mode="json"))
    sha45 = sha256_file(dataset45_path)
    entry45 = get_model_entry(registry, MC45_MODEL_ID)
    if sha45 != str(entry45["dataset_sha256"]):
        raise ValueError(
            f"rebuilt McElroy45 SHA-256 {sha45} differs from frozen registered candidate {entry45['dataset_sha256']}; "
            "refusing to overwrite historical model identity"
        )
    source45_path = Path(resolve_model_asset(entry45)["path"])
    if not source45_path.is_file() or sha256_file(source45_path) != sha45:
        raise ValueError("registered McElroy45 stable source missing or mismatched")

    # Validate 250-state internal comparison build (include zero-gap mixing as explicit R2 audit).
    built250, audit250 = build_mcelroy250_internal_dataset(base, parsed, raw_sha, include_zero_gap=False)
    dataset250_path = out_dir / "M10E20_mcelroy250_internal_ar2_dataset.json"
    write_json(dataset250_path, built250.model_dump(mode="json"))
    sha250 = sha256_file(dataset250_path)
    provenance250 = out_dir / "M10E20_mcelroy250_internal_ar2_provenance.csv"
    write_provenance(built250, provenance250)
    prov_sha250 = sha256_file(provenance250)
    # Solve one validation condition to prove the internal-only model is runnable through the same solver.
    validation_solution = solve_and_measure(
        built250, roles={}, mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=1e18,
    )
    acceptance250 = validation_solution["solution_acceptance"]
    if not (
        acceptance250.get("full_matrix_residual_ok") is True
        and acceptance250.get("nonnegative_ok") is True
        and acceptance250.get("particle_number_conservation_ok") is True
    ):
        raise ValueError(f"250-state internal model failed solver validation: {acceptance250}")
    if len(built250.snapshot.levels) != 250 or len(built250.processes) != 62236:
        raise ValueError("unexpected R2 250-state model counts")

    registry = load_registry()
    existing_ids = [m["model_id"] for m in registry["models"]]
    manifest = load_data_manifest()
    manifest_ids = [a["asset_id"] for a in manifest["assets"]]
    if MC250_MODEL_ID in existing_ids:
        entry250 = get_model_entry(registry, MC250_MODEL_ID)
        if str(entry250["dataset_sha256"]) != sha250:
            raise ValueError("registered 250-state internal model hash differs from rebuild; refusing overwrite")
    else:
        entry250 = {
            "model_id": MC250_MODEL_ID,
            "version_label": "CR v1.3 McElroy 2024 250-state Ar II internal CR comparison (fixed Ar II density; no cross-charge closure)",
            "role": "internal_comparison_only",
            "scientific_meaning": (
                "Fixed-Ar-II-density internal collisional-radiative comparison built from all 250 McElroy 2024 ADF04 "
                "ITYP=3 levels, full positive-energy-gap internal excitation/deexcitation (31,118 pairs), audited 7 zero-energy-gap "
                "degenerate pairs excluded by current dataset energy-order validation (not interpreted as forbidden), "
                "and NIST-priority/McElroy radiative transitions; no Ar I, no Ar III and no cross-charge processes; "
                "not a unified cross-charge model and not a default candidate"
            ),
            "dataset_sha256": sha250,
            "level_count": 250,
            "ar1_level_count": 0,
            "state_roles": {"low_state_ids": [], "explicit_high_state_ids": [], "high_superlevel_state_ids": []},
            "source_summary": "docs/R2_250_INTERNAL_AUDIT_SUMMARY.json",
            "derived_from_model_id": BASE_MODEL_ID,
            "research_only": True,
            "production_admission": False,
            "asset_id": MC250_MODEL_ID,
            "data_manifest": "configs/models/cr_data_manifest_v1.0.0.json",
            "supported_modes": ["fixed_ne"],
            "temperature_bounds_eV": [1.0, 4.5],
            "temperature_domain_eV": [1.0, 2.0],
            "model_scope": "internal_ar2_fixed_density_comparison",
            "applicability_basis": "internal_comparison_only_no_unified_domain",
            "evidence_status": "internal_comparison_no_cross_charge_closure",
            "license_summary": (
                "Derived local-only research model from author-authorized McElroy 2024 Ar II data "
                "(DOI 10.1016/j.jqsrt.2024.109080; citation required) and M10/NIST local-only sources; "
                "see asset manifest; not for redistribution beyond authorization terms."
            ),
            "scientific_warnings": [
                "Internal Ar II fixed-density comparison only: total_ar_m3 is fixed Ar II density; no Ar I/Ar III or cross-charge closure is present.",
                "205 new McElroy Ar II levels have no computed/justified ionization, TBR, RR or DR cross-charge connections; they are not zero-filled and this model is not a unified 560+205 candidate.",
                "Seven zero-energy-gap pairs have finite Upsilon and are audited as non-forbidden degenerate collisional mixing; current AtomicKineticDataset validation requires strict positive energy order, so they are excluded from the solver dataset with explicit audit rather than zero-filled or called forbidden; schema extension is a future task.",
                "McElroy 2024 data are theoretical effective collision strengths; NIST experimental A values retain priority where matched.",
            ],
        }
        registry["models"].append(entry250)
        REGISTRY_PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if MC250_MODEL_ID not in manifest_ids:
        asset250 = {
            "asset_id": MC250_MODEL_ID,
            "model_id": MC250_MODEL_ID,
            "role": "internal_comparison_only",
            "canonical_relpath": f"{MC250_MODEL_ID}/dataset.json",
            "dataset": {"local_source_path": dataset250_path.relative_to(ROOT).as_posix(), "sha256": sha250, "bytes": dataset250_path.stat().st_size},
            "provenance": {"local_source_path": provenance250.relative_to(ROOT).as_posix(), "sha256": prov_sha250, "bytes": provenance250.stat().st_size},
            "level_count": 250,
            "ar1_level_count": 0,
            "research_state": "research_only_local_internal_comparison",
            "license_access": entry250["license_summary"],
            "local_only": True,
            "restore_mode": "local_copy_to_explicit_asset_root",
            "code_reproducible": True,
            "data_restorable": "local_copy_only",
            "source_summary": "docs/R2_250_INTERNAL_AUDIT_SUMMARY.json",
            "source_version": entry250["version_label"],
            "rebuild_commands": [
                "python -m scripts.build_mcelroy_ar2_data_product",
            ],
            "derived_from": "crv13_m10_explicit_560 + McElroy 2024 250-state ADF04 source",
            "mcelroy_authorization": get_asset_entry(manifest, MC45_MODEL_ID).get("mcelroy_authorization"),
        }
        manifest["assets"].append(asset250)
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Package local-only bundles for both 45-state and 250-state models and verify independent restore.
    bundles_dir = out_dir / "bundles"
    bundles = {}
    restored_checks = {}
    with tempfile.TemporaryDirectory(prefix="r2_mcelroy_bundle_restore_") as tmp:
        temp = Path(tmp)
        for model_id in (MC45_MODEL_ID, MC250_MODEL_ID):
            bundles[model_id] = _build_or_verify_bundle(model_id, bundles_dir)
            asset_root = temp / model_id
            restored = restore_model_bundle(bundles_dir, asset_root, model_id=model_id)
            verified = verify_restored_asset(model_id, asset_root)
            restored_checks[model_id] = {
                "restored": {
                    "model_id": restored["model_id"], "asset_id": restored["asset_id"],
                    "dataset_relpath": restored["dataset_relpath"], "dataset_sha256": restored["dataset_sha256"],
                    "provenance": restored["provenance"], "restore_mode": restored["restore_mode"],
                    "source_resolution_mode": restored["source_resolution_mode"],
                },
                "verified": {
                    "model_id": verified["model_id"], "asset_id": verified["asset_id"],
                    "sha256": verified["sha256"], "resolution_mode": verified["resolution_mode"],
                    "explicit_asset_root": verified["explicit_asset_root"],
                },
                "explicit_asset_root": verified["explicit_asset_root"],
                "sha256": verified["sha256"],
            }
    raw_record = source_record()
    checks = {
        "all_build_inputs_present_and_verified": raw_file.is_file() and base_path.is_file(),
        "source_sha_matches_authorized_record": raw_sha == str(raw_record["raw_file"]["sha256"]),
        "mapping_evidence_validated_45_states": len(mapping_rows) == 45,
        "rebuilt_mcelroy45_matches_frozen_registered_hash": sha45 == str(entry45["dataset_sha256"]),
        "mcelroy45_levels_processes_counts": len(built45.snapshot.levels) == 560 and len(built45.processes) == 260089,
        "mcelroy250_internal_comparison_built": len(built250.snapshot.levels) == 250 and len(built250.processes) == 62236 and len(built250.snapshot.transitions) == 31118,
        "mcelroy250_zero_gap_audited_not_forbidden": len(audit250.get("equal_energy_collision_audit", [])) == 7 and audit250["conversion"]["skipped_zero_gap_pairs"] == 7 and audit250["conversion"]["included_zero_gap_pairs"] == 0,
        "mcelroy250_solver_validation_passed": acceptance250.get("full_matrix_residual_ok") is True and acceptance250.get("nonnegative_ok") is True and acceptance250.get("particle_number_conservation_ok") is True,
        "mcelroy250_registered_in_registry_and_manifest": any(m["model_id"] == MC250_MODEL_ID for m in load_registry()["models"]) and any(a["asset_id"] == MC250_MODEL_ID for a in load_data_manifest()["assets"]),
        "bundles_restore_and_verify": all(
            item["explicit_asset_root"] is True and item["sha256"] in (sha45, sha250)
            for item in restored_checks.values()
        ),
        "default_model_unchanged_crv12": [
            m["model_id"] for m in load_registry()["models"] if m.get("role") == "current_research_candidate"
        ] == ["crv12_306state"],
        "mcelroy_doi_preserved": raw_record["doi"] == "10.1016/j.jqsrt.2024.109080" and (bundles_dir / MC45_MODEL_ID / "SOURCE_AND_LICENSE.json").is_file(),
    }
    summary = {
        "milestone": "R2 unified McElroy 2024 data-product build, registry/manifest assembly and local bundle restore",
        "date": "2026-12-27", "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "output_root": out_dir.relative_to(ROOT).as_posix(),
        "inputs": {
            "raw_mcelroy_dat": raw_file.relative_to(ROOT).as_posix(), "raw_sha256": raw_sha,
            "base_model_id": base_model_id, "base_dataset_sha256": str(base_entry["dataset_sha256"]),
            "mapping_evidence": MAPPING_SUMMARY_PATH.relative_to(ROOT).as_posix(),
            "nist_tsv": "data/raw/nist_asd_ArII_vacuum_20261211.tsv",
            "source_record": SOURCE_RECORD_PATH.relative_to(ROOT).as_posix(),
        },
        "models": {
            MC45_MODEL_ID: {
                "rebuilt_path": dataset45_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha45,
                "matches_frozen_registry_entry": sha45 == str(entry45["dataset_sha256"]),
                "registered_stable_path": source45_path.relative_to(ROOT).as_posix(),
                "level_count": 560, "process_count": 260089, "transition_count": 86260,
            },
            MC250_MODEL_ID: {
                "dataset_path": dataset250_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha250,
                "provenance_path": provenance250.relative_to(ROOT).as_posix(), "provenance_sha256": prov_sha250,
                "level_count": 250, "process_count": 62236, "transition_count": 31118,
                "role": "internal_comparison_only", "model_scope": "internal_ar2_fixed_density_comparison",
                "conversion": audit250["conversion"], "nist_priority": audit250["nist_priority"],
                "zero_gap_pair_details": audit250.get("equal_energy_collision_audit", []),
                "solver_validation_acceptance": acceptance250,
                "solver_validation_fractions": validation_solution["fractions"],
                "solver_validation_ne_m3": validation_solution["ne_m3"],
            },
        },
        "bundles": bundles,
        "bundle_restore_checks": restored_checks,
        "source_and_license": {
            "doi": raw_record["doi"], "citation": raw_record["citation"],
            "authorization_scope": raw_record["authorization_scope"], "authorization_date": raw_record["authorization_date"],
        },
        "generation_commands": ["python -m scripts.build_mcelroy_ar2_data_product"],
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Raw McElroy DAT, M10 base model and NIST TSV are local-only authorized/restricted inputs; clean environments must restore the hash-locked local bundle or authorized sources. They are not uploaded or committed.",
            "The 250-state internal comparison has no cross-charge closure for 205 new states and is not a unified candidate.",
            "McElroy45 is a single-factor research candidate with frozen regression 0/12; default crv12_306state remains unchanged.",
        ],
    }
    write_json(out_dir / "data_product_summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-path", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--base-model-id", default=BASE_MODEL_ID)
    args = parser.parse_args()
    summary = run_build(raw_path=args.raw_path, output_dir=args.output_dir, base_model_id=args.base_model_id)
    print(json.dumps({
        "status": summary["status"], "checks": summary["checks"],
        "models": {key: {k: v for k, v in value.items() if k in ("dataset_sha256", "level_count", "process_count", "role", "model_scope")} for key, value in summary["models"].items()},
        "bundle_restore_checks": {key: {"explicit_asset_root": value["explicit_asset_root"], "sha256": value["sha256"]} for key, value in summary["bundle_restore_checks"].items()},
        "output_root": summary["output_root"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
