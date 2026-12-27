# ruff: noqa: E501
"""CR v1.3 M9-05 model registry, data manifest, isolated restore and unified CLI end-to-end release."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    load_registry,
    restore_model_asset,
    verify_restored_asset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.crv1_run import DEFAULT_MODEL_ID, run_condition

TRACKED = ROOT / "docs/CRV13_M9_RELEASE_SUMMARY.json"
M9_SPD = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
M9_ACCEPT = ROOT / "docs/CRV13_M9_ACCEPTANCE_SUMMARY.json"
REGISTRY_PATH = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
MANIFEST_PATH = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
STABLE_DIR = ROOT / "outputs/crv13_m9_release"
MODEL_ID = "crv13_m9_explicit_560"
ROLE = "explicit_research_candidate"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_release", run_id)
    for path in (M9_SPD, M9_ACCEPT, REGISTRY_PATH, MANIFEST_PATH):
        if not path.is_file():
            raise FileNotFoundError(f"missing M9 release input: {path}")
    spd = json.loads(M9_SPD.read_text(encoding="utf-8"))
    accept = json.loads(M9_ACCEPT.read_text(encoding="utf-8"))
    source_model_path = ROOT / spd["model"]["dataset_path"]
    if not source_model_path.is_file():
        raise FileNotFoundError(f"M9 source model missing: {source_model_path}")
    model_sha = sha256_file(source_model_path)
    if model_sha != spd["model"]["dataset_sha256"]:
        raise ValueError("M9 source model hash mismatch against M9-02 summary")
    if accept.get("model_identity", {}).get("dataset_sha256") != model_sha:
        raise ValueError("M9 acceptance summary is not bound to the final M9 model hash")
    if accept.get("status") != "PASS_RESEARCH_CANDIDATE":
        raise ValueError(f"M9 acceptance status is not passable: {accept.get('status')}")
    # Copy frozen final model and generate provenance table at stable local source.
    STABLE_DIR.mkdir(parents=True, exist_ok=True)
    stable_model = STABLE_DIR / "M9E20_explicit_560_dataset.json"
    shutil.copy2(source_model_path, stable_model)
    if sha256_file(stable_model) != model_sha:
        raise ValueError("stable M9 model copy hash mismatch")
    dataset = AtomicKineticDataset.model_validate_json(stable_model.read_text(encoding="utf-8"))
    provenance = STABLE_DIR / "M9E20_explicit_560_provenance.csv"
    with provenance.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["process_id", "from_level_id", "to_level_id", "kind", "recombination_mechanism", "source_id"])
        for proc in dataset.processes:
            writer.writerow([proc.process_id, proc.from_level_id, proc.to_level_id, proc.kind, proc.recombination_mechanism or "", proc.source_id])
    ar1 = [lv for lv in dataset.snapshot.levels if lv.species == "ArI"]
    low_ids = [lv.level_id for lv in ar1 if lv.level_id.startswith("ArI:T") and int(lv.level_id[-2:]) <= 15]
    super_ids = [lv.level_id for lv in ar1 if "superlevel" in str(lv.configuration)]
    explicit_high = [lv.level_id for lv in ar1 if lv.level_id not in set(low_ids) and lv.level_id not in set(super_ids)]
    roles = {"low_state_ids": low_ids, "explicit_high_state_ids": explicit_high, "high_superlevel_state_ids": super_ids}
    if len(low_ids) + len(explicit_high) + len(super_ids) != len(ar1) or len(ar1) != 510:
        raise ValueError("M9 ArI state role partition invalid")
    # Update registry with explicit M9 research candidate entry while keeping default unchanged.
    registry = load_registry()
    existing_ids = [m["model_id"] for m in registry["models"]]
    entry = {
        "model_id": MODEL_ID,
        "version_label": "CR v1.3 M9 explicit 560-state research candidate",
        "role": ROLE,
        "scientific_meaning": "Explicit 560-state Ar I/Ar II CR model (505 explicit Ar I + 5 superlevels, 45 Ar II, 5 Ar III boundary) with M9 branch-resolved Ar II ionization/TBR and full-band within-n spd-internal replacement; research candidate only, not default",
        "dataset_sha256": model_sha,
        "level_count": len(dataset.snapshot.levels),
        "ar1_level_count": len(ar1),
        "state_roles": roles,
        "source_summary": "docs/CRV13_M9_RELEASE_SUMMARY.json",
        "evidence_summary": "docs/CRV13_M9_ACCEPTANCE_SUMMARY.json",
        "research_only": True,
        "production_admission": False,
        "asset_id": MODEL_ID,
        "data_manifest": "configs/models/cr_data_manifest_v1.0.0.json",
    }
    if MODEL_ID in existing_ids:
        registry["models"] = [entry if m["model_id"] == MODEL_ID else m for m in registry["models"]]
    else:
        registry["models"].append(entry)
    REGISTRY_PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    source_records = [{"source_id": s.source_id, "source_version": s.source_version, "source_hash": s.source_hash, "license_status": str(s.license_status)} for s in dataset.snapshot.sources]
    asset_entry = {
        "asset_id": MODEL_ID,
        "model_id": MODEL_ID,
        "role": ROLE,
        "canonical_relpath": f"{MODEL_ID}/dataset.json",
        "dataset": {"local_source_path": stable_model.relative_to(ROOT).as_posix(), "sha256": model_sha, "bytes": stable_model.stat().st_size},
        "provenance": {"local_source_path": provenance.relative_to(ROOT).as_posix(), "sha256": sha256_file(provenance), "bytes": provenance.stat().st_size},
        "level_count": len(dataset.snapshot.levels),
        "ar1_level_count": len(ar1),
        "research_state": "research_only_local_derived_candidate",
        "license_access": "Derived research data from FAC/public/literature; local-only in this repository; do not redistribute restricted source/derived material. Restore by explicit local copy only.",
        "local_only": True,
        "restore_mode": "local_copy_to_explicit_asset_root",
        "code_reproducible": True,
        "data_restorable": "local_copy_only",
        "result_reproducible": "verified_by_M9_isolated_restore_and_cli_example",
        "source_summary": "docs/CRV13_M9_RELEASE_SUMMARY.json",
        "evidence_summary": "docs/CRV13_M9_ACCEPTANCE_SUMMARY.json",
        "source_version": "CR v1.3 M9 explicit 560-state research candidate",
        "rebuild_commands": [
            "python -m scripts.run_crv13_m9_ionization_branch_tbr",
            "python -m scripts.run_crv13_m9_spd_internal_priority",
            "python -m scripts.run_crv13_m9_tail_recombination",
            "python -m scripts.run_crv13_m9_acceptance",
            "python -m scripts.run_crv13_m9_release",
        ],
        "derived_from": "M9E20_fullband_within_dataset (M9-02)",
        "fac_provenance": {"status": "M9_explicit_research_candidate", "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12", "source_records": source_records},
    }
    assets = [a for a in manifest.get("assets", []) if a.get("asset_id") != MODEL_ID]
    assets.append(asset_entry)
    manifest["assets"] = assets
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Isolated explicit asset-root restore and end-to-end unified CLI examples.
    isolated_root = out_dir / "isolated_asset_root"
    restored = restore_model_asset(MODEL_ID, isolated_root, manifest=json.loads(MANIFEST_PATH.read_text(encoding="utf-8")), registry=json.loads(REGISTRY_PATH.read_text(encoding="utf-8")))
    verified = verify_restored_asset(MODEL_ID, isolated_root)
    verified_clean = dict(verified)
    verified_clean["path"] = Path(verified["path"]).resolve().relative_to(ROOT.resolve()).as_posix()
    verified_clean["destination_root"] = isolated_root.relative_to(ROOT).as_posix()
    examples = {}
    for label, mode, te, ne in (("Te1p5_ne1e17", "fixed_ne", 1.5, 1e17), ("Te2_ne1e17", "fixed_ne", 2.0, 1e17), ("quasineutral_Te1p5", "quasineutral", 1.5, None)):
        result = run_condition(MODEL_ID, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18, registry_path=REGISTRY_PATH, asset_root=isolated_root)
        examples[label] = {
            "model_id": result["model_id"], "asset_resolution_mode": result["asset_resolution_mode"], "dataset_sha256": result["dataset_sha256"],
            "te_eV": result["te_eV"], "ne_m3": result["ne_m3"], "mode": result["mode"], "fractions": result["fractions"],
            "visible_NIR_300_900_line_sum_W_m2_sr": result["visible_NIR_300_900_line_sum_W_m2_sr"],
            "main_line_count": len(result.get("main_lines", [])), "population_count": len(result.get("populations_m3", {})),
            "full_matrix_normalized_residual": result.get("full_matrix_normalized_residual"),
            "solution_acceptance": result.get("solution_acceptance"),
            "condition_match": result["condition_match"], "applicability_status": result["applicability_status"],
            "in_primary_applicability_domain": result["in_primary_applicability_domain"],
            "scanned_condition": result["scanned_condition"], "error_bounds": result["error_bounds"],
        }
    reg_after = load_registry()
    defaults = [m["model_id"] for m in reg_after["models"] if m["role"] == "current_research_candidate"]
    checks = {
        "stable_model_hash_matches_m9_02": sha256_file(stable_model) == model_sha,
        "registry_entry_added": any(m["model_id"] == MODEL_ID for m in reg_after["models"]),
        "manifest_entry_added": any(a["asset_id"] == MODEL_ID for a in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["assets"]),
        "default_remains_crv12": defaults == ["crv12_306state"] and DEFAULT_MODEL_ID == "crv12_306state",
        "isolated_restore_verified": verified["sha256"] == model_sha and verified["explicit_asset_root"] is True and restored["restore_mode"] == "local_copy_only",
        "cli_examples_complete": all(v["population_count"] == len(dataset.snapshot.levels) and v["main_line_count"] > 0 and v["fractions"]["ArI"] > 0 for v in examples.values()),
        "cli_examples_solver_accepted": all(v["solution_acceptance"]["full_matrix_residual_ok"] and v["solution_acceptance"]["nonnegative_ok"] and v["solution_acceptance"]["particle_number_conservation_ok"] for v in examples.values()),
        "cli_examples_use_explicit_asset_root": all(v["asset_resolution_mode"] == "explicit_asset_root" for v in examples.values()),
    }
    summary = {
        "milestone": "CR v1.3 M9-05 model registration, isolated restore and unified CLI end-to-end candidate release",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_id": MODEL_ID, "role": ROLE, "dataset_sha256": model_sha,
        "stable_local_model_path": stable_model.relative_to(ROOT).as_posix(), "provenance_csv_path": provenance.relative_to(ROOT).as_posix(),
        "level_count": len(dataset.snapshot.levels), "ar1_level_count": len(ar1), "process_count": len(dataset.processes),
        "state_roles": {"low_state_count": len(low_ids), "explicit_high_state_count": len(explicit_high), "superlevel_state_count": len(super_ids), "superlevel_ids": super_ids},
        "generation_commands": [
            "python -m scripts.run_crv13_m9_ionization_branch_tbr",
            "python -m scripts.run_crv13_m9_spd_internal_priority",
            "python -m scripts.run_crv13_m9_tail_recombination",
            "python -m scripts.run_crv13_m9_acceptance",
            "python -m scripts.run_crv13_m9_release",
        ],
        "restore_command": f"python -c \"from arspectwin.simulate.cr_model_registry import restore_model_asset; print(restore_model_asset('{MODEL_ID}', '<isolated_root>'))\"",
        "cli_example_command": f"python -m scripts.crv1_run --model-id {MODEL_ID} --asset-root <isolated_root> --mode fixed_ne --te 1.5 --ne 1e17 --out m9_result.json",
        "isolated_restore": verified_clean,
        "cli_examples": examples,
        "applicability_domain": accept.get("domain_rows", []),
        "asset_summary": {"dataset_bytes": stable_model.stat().st_size, "provenance_bytes": provenance.stat().st_size, "dataset_sha256": model_sha},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M9 is an explicitly selectable research candidate; crv12_306state remains the default reference model. No production admission or v1.3 convergence claim.",
            "Applicability domain rows are limited to the scanned 12 conditions where M9 vs M8 criteria and solver acceptance pass; other conditions are explicitly out-of-domain/exploratory.",
            "Local asset restore requires the local-only dataset/provenance files (or explicit asset root); restricted sources remain local-only.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "model_id": summary["model_id"], "role": summary["role"], "dataset_sha256": summary["dataset_sha256"], "isolated_restore": summary["isolated_restore"], "cli_examples": summary["cli_examples"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
