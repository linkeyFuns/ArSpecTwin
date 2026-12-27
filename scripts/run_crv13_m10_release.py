# ruff: noqa: E501
"""CR v1.3 M10-05 model registry, data manifest, isolated restore and unified CLI end-to-end release."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    load_registry,
    restore_model_asset,
    verify_restored_asset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.crv1_run import DEFAULT_MODEL_ID, run_condition

TRACKED = ROOT / "docs/CRV13_M10_RELEASE_SUMMARY.json"
M10_CROSS = ROOT / "docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json"
M10_ACCEPT = ROOT / "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json"
REGISTRY_PATH = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
MANIFEST_PATH = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
STABLE_DIR = ROOT / "outputs/crv13_m10_release"
MODEL_ID = "crv13_m10_explicit_560"
ROLE = "explicit_research_candidate"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m10_release", run_id)
    for path in (M10_CROSS, M10_ACCEPT, REGISTRY_PATH, MANIFEST_PATH):
        if not path.is_file():
            raise FileNotFoundError(f"missing M10 release input: {path}")
    cross = json.loads(M10_CROSS.read_text(encoding="utf-8"))
    accept = json.loads(M10_ACCEPT.read_text(encoding="utf-8"))
    model_sha = str(cross["model"]["dataset_sha256"])
    source_model_path = ROOT / cross["model"]["dataset_path"]
    if not source_model_path.is_file():
        raise FileNotFoundError(f"M10 source model missing: {source_model_path}")
    if sha256_file(source_model_path) != model_sha:
        raise ValueError("M10 source model hash mismatch against crosses summary")
    if accept.get("model_identity", {}).get("dataset_sha256") != model_sha:
        raise ValueError("M10 acceptance summary not bound to final M10 model hash")
    if accept.get("status") != "PASS_RESEARCH_CANDIDATE":
        raise ValueError(f"M10 acceptance status is not passable: {accept.get('status')}")
    STABLE_DIR.mkdir(parents=True, exist_ok=True)
    stable_model = STABLE_DIR / "M10E20_explicit_560_dataset.json"
    shutil.copy2(source_model_path, stable_model)
    if sha256_file(stable_model) != model_sha:
        raise ValueError("stable M10 model copy hash mismatch")
    dataset = AtomicKineticDataset.model_validate_json(stable_model.read_text(encoding="utf-8"))
    provenance = STABLE_DIR / "M10E20_explicit_560_provenance.csv"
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
        raise ValueError("M10 ArI state role partition invalid")
    registry = load_registry()
    existing_ids = [m["model_id"] for m in registry["models"]]
    entry = {
        "model_id": MODEL_ID,
        "version_label": "CR v1.3 M10 explicit 560-state research candidate",
        "role": ROLE,
        "scientific_meaning": "Explicit 560-state Ar I/Ar II CR model with M9 branch-resolved Ar II ionization/TBR, M9/M10 full-band within-n and cross-n spd-internal replacement, and M10 dominant 3d Ar II gap closure; research candidate only, not default",
        "dataset_sha256": model_sha,
        "level_count": len(dataset.snapshot.levels),
        "ar1_level_count": len(ar1),
        "state_roles": roles,
        "source_summary": "docs/CRV13_M10_RELEASE_SUMMARY.json",
        "evidence_summary": "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json",
        "research_only": True,
        "production_admission": False,
        "asset_id": MODEL_ID,
        "data_manifest": "configs/models/cr_data_manifest_v1.0.0.json",
    }
    if MODEL_ID in existing_ids:
        registry["models"] = [entry if m["model_id"] == MODEL_ID else m for m in registry["models"]]
    else:
        registry["models"].append(entry)
    REGISTRY_PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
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
        "result_reproducible": "verified_by_M10_isolated_restore_and_cli_examples",
        "source_summary": "docs/CRV13_M10_RELEASE_SUMMARY.json",
        "evidence_summary": "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json",
        "source_version": "CR v1.3 M10 explicit 560-state research candidate",
        "rebuild_commands": [
            "python -m scripts.run_crv13_m9_ionization_branch_tbr",
            "python -m scripts.run_crv13_m9_spd_internal_priority",
            "python -m scripts.run_crv13_m10_ar2_3d_gap",
            "python -m scripts.run_crv13_m10_spd_cross_fullband",
            "python -m scripts.run_crv13_m10_tail_variants",
            "python -m scripts.run_crv13_m10_acceptance",
            "python -m scripts.run_crv13_m10_release",
        ],
        "derived_from": "M10E20_final_dataset (gap3d + fullband cross-n); base M9 candidate crv13_m9_explicit_560",
        "fac_provenance": {"status": "M10_explicit_research_candidate", "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12", "source_records": source_records},
    }
    assets = [a for a in manifest.get("assets", []) if a.get("asset_id") != MODEL_ID]
    assets.append(asset_entry)
    manifest["assets"] = assets
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    isolated_root = out_dir / "isolated_asset_root"
    restored = restore_model_asset(MODEL_ID, isolated_root, manifest=json.loads(MANIFEST_PATH.read_text(encoding="utf-8")), registry=json.loads(REGISTRY_PATH.read_text(encoding="utf-8")))
    verified = verify_restored_asset(MODEL_ID, isolated_root)
    verified_clean = dict(verified)
    verified_clean["path"] = Path(verified["path"]).resolve().relative_to(ROOT.resolve()).as_posix()
    verified_clean["destination_root"] = isolated_root.relative_to(ROOT).as_posix()
    verified_clean["restore_mode"] = restored["restore_mode"]
    finite_rows = [r for r in accept["domain_rows"] if r["converged"]]
    restricted_rows = [r for r in accept["domain_rows"] if not r["converged"]]
    if not finite_rows or not restricted_rows:
        raise ValueError("M10 acceptance must contain both finite-domain and restricted conditions")
    preferred = next((r for r in finite_rows if r["condition"] == "fixed_Te2_ne1e+18"), finite_rows[0])
    restricted = next((r for r in restricted_rows if r["condition"] == "fixed_Te1.5_ne1e+17"), restricted_rows[0])

    def _run(label: str, mode: str, te: float, ne: float | None, los_m: float = DEFAULT_LOS_M) -> dict[str, Any]:
        result = run_condition(MODEL_ID, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18, registry_path=REGISTRY_PATH, asset_root=isolated_root, los_m=los_m)
        return {
            "label": label, "model_id": result["model_id"], "asset_resolution_mode": result["asset_resolution_mode"], "dataset_sha256": result["dataset_sha256"],
            "mode": result["mode"], "te_eV": result["te_eV"], "ne_m3": result["ne_m3"], "los_m": result.get("line_of_sight_m"), "fractions": result["fractions"],
            "visible_NIR_300_900_line_sum_W_m2_sr": result["visible_NIR_300_900_line_sum_W_m2_sr"],
            "main_line_count": len(result.get("main_lines", [])), "population_count": len(result.get("populations_m3", {})),
            "full_matrix_normalized_residual": result.get("full_matrix_normalized_residual"),
            "solution_acceptance": result.get("solution_acceptance"),
            "condition_match": result["condition_match"], "applicability_status": result["applicability_status"],
            "in_primary_applicability_domain": result["in_primary_applicability_domain"],
            "scanned_condition": result["scanned_condition"], "error_bounds": result["error_bounds"],
        }

    primary = _run("finite_domain_primary", preferred["mode"], preferred["te_eV"], preferred["ne_m3"])
    primary_los2 = _run("finite_domain_primary_los_2x", preferred["mode"], preferred["te_eV"], preferred["ne_m3"], los_m=2.0 * DEFAULT_LOS_M)
    restricted_example = _run("restricted_scanned_with_error_bounds", restricted["mode"], restricted["te_eV"], restricted["ne_m3"])
    offgrid_example = _run("offgrid_exploratory", "fixed_ne", 1.75, 1e17)
    examples = {"finite_domain_primary": primary, "finite_domain_primary_los_2x": primary_los2, "restricted_scanned_with_error_bounds": restricted_example, "offgrid_exploratory": offgrid_example}
    with tempfile.TemporaryDirectory(prefix="crv13_m10_restore_") as temp_root:
        alt_root = Path(temp_root)
        restored_alt = restore_model_asset(MODEL_ID, alt_root, manifest=json.loads(MANIFEST_PATH.read_text(encoding="utf-8")), registry=json.loads(REGISTRY_PATH.read_text(encoding="utf-8")))
        verified_alt = verify_restored_asset(MODEL_ID, alt_root)
        alt_result = run_condition(MODEL_ID, mode=preferred["mode"], te_eV=preferred["te_eV"], ne_m3=preferred["ne_m3"], total_ar_m3=1e18, registry_path=REGISTRY_PATH, asset_root=alt_root)
        cross_directory_restore = {
            "root_kind": "external_system_temp_directory",
            "sha256": verified_alt["sha256"],
            "explicit_asset_root": bool(verified_alt["explicit_asset_root"]),
            "restore_mode": restored_alt["restore_mode"],
            "model_id": alt_result["model_id"],
            "condition_match": alt_result["condition_match"],
            "in_primary_applicability_domain": alt_result["in_primary_applicability_domain"],
            "population_count": len(alt_result.get("populations_m3", {})),
            "main_line_count": len(alt_result.get("main_lines", [])),
            "solution_acceptance": alt_result.get("solution_acceptance"),
        }
    reg_after = load_registry()
    defaults = [m["model_id"] for m in reg_after["models"] if m["role"] == "current_research_candidate"]
    los_ratio = primary_los2["visible_NIR_300_900_line_sum_W_m2_sr"] / max(primary["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300)
    checks = {
        "stable_model_hash_matches_m10_final": sha256_file(stable_model) == model_sha,
        "registry_entry_added": any(m["model_id"] == MODEL_ID for m in reg_after["models"]),
        "manifest_entry_added": any(a["asset_id"] == MODEL_ID for a in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["assets"]),
        "default_remains_crv12": defaults == ["crv12_306state"] and DEFAULT_MODEL_ID == "crv12_306state",
        "isolated_restore_verified": verified["sha256"] == model_sha and verified["explicit_asset_root"] is True and restored["restore_mode"] == "local_copy_only",
        "cross_directory_restore_verified": cross_directory_restore["sha256"] == model_sha and cross_directory_restore["explicit_asset_root"] is True and cross_directory_restore["restore_mode"] == "local_copy_only" and cross_directory_restore["population_count"] == len(dataset.snapshot.levels) and cross_directory_restore["solution_acceptance"]["full_matrix_residual_ok"],
        "all_examples_use_explicit_asset_root": all(v["asset_resolution_mode"] == "explicit_asset_root" for v in examples.values()),
        "primary_finite_domain_marked_converged": primary["applicability_status"] == "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED" and primary["in_primary_applicability_domain"] is True and primary["error_bounds"] is None,
        "restricted_scanned_has_explicit_error_bounds": restricted_example["applicability_status"] == "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS" and restricted_example["error_bounds"] is not None and bool(restricted_example["error_bounds"].get("failed_criteria")),
        "offgrid_runs_with_exploratory_status": offgrid_example["applicability_status"] == "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED" and offgrid_example["population_count"] == 560 and offgrid_example["main_line_count"] > 0,
        "cli_examples_solver_accepted": all(v["solution_acceptance"]["full_matrix_residual_ok"] and v["solution_acceptance"]["nonnegative_ok"] and v["solution_acceptance"]["particle_number_conservation_ok"] for v in examples.values()),
        "cli_los_linear_scaling": abs(los_ratio - 2.0) < 1e-12 and primary["los_m"] == DEFAULT_LOS_M,
    }
    summary = {
        "milestone": "CR v1.3 M10-05 model registration, isolated restore and unified CLI end-to-end candidate release",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_id": MODEL_ID, "role": ROLE, "dataset_sha256": model_sha,
        "stable_local_model_path": stable_model.relative_to(ROOT).as_posix(), "provenance_csv_path": provenance.relative_to(ROOT).as_posix(),
        "level_count": len(dataset.snapshot.levels), "ar1_level_count": len(ar1), "process_count": len(dataset.processes),
        "state_roles": {"low_state_count": len(low_ids), "explicit_high_state_count": len(explicit_high), "superlevel_state_count": len(super_ids), "superlevel_ids": super_ids},
        "default_los_m": DEFAULT_LOS_M,
        "generation_commands": [
            "python -m scripts.run_crv13_m9_ionization_branch_tbr",
            "python -m scripts.run_crv13_m9_spd_internal_priority",
            "python -m scripts.run_crv13_m10_ar2_3d_gap",
            "python -m scripts.run_crv13_m10_spd_cross_fullband",
            "python -m scripts.run_crv13_m10_tail_variants",
            "python -m scripts.run_crv13_m10_acceptance",
            "python -m scripts.run_crv13_m10_release",
        ],
        "restore_command": f"python -c \"from arspectwin.simulate.cr_model_registry import restore_model_asset; print(restore_model_asset('{MODEL_ID}', '<isolated_root>'))\"",
        "cli_example_command": f"python -m scripts.crv1_run --model-id {MODEL_ID} --asset-root <isolated_root> --mode fixed_ne --te 2.0 --ne 1e18 --los-m 0.05 --out m10_result.json",
        "isolated_restore": verified_clean,
        "cross_directory_restore": cross_directory_restore,
        "cli_examples": examples,
        "applicability_domain": accept["domain_rows"],
        "finite_domain_conditions": [r["condition"] for r in finite_rows],
        "restricted_conditions": [r["condition"] for r in restricted_rows],
        "applicability_domain_source": accept.get("domain_definition"),
        "asset_summary": {"dataset_bytes": stable_model.stat().st_size, "provenance_bytes": provenance.stat().st_size, "dataset_sha256": model_sha},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M10 is an explicitly selectable research candidate; crv12_306state remains default. No production admission or v1.3 convergence claim.",
            "Applicability domain rows use real same-source truncation A/B evidence; conditions failing either segment are restricted with explicit error bounds, and off-grid runs are marked exploratory/out-of-scanned-domain rather than promoted.",
            "Local asset restore requires local-only dataset/provenance files (or explicit asset root); restricted sources remain local-only.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "model_id": summary["model_id"], "role": summary["role"], "dataset_sha256": summary["dataset_sha256"], "isolated_restore": summary["isolated_restore"], "finite_domain_conditions": summary["finite_domain_conditions"], "restricted_conditions": summary["restricted_conditions"], "examples": {k: {"applicability_status": v["applicability_status"], "in_primary": v["in_primary_applicability_domain"], "error_bounds_present": v["error_bounds"] is not None, "fractions": v["fractions"], "los_m": v["los_m"]} for k, v in summary["cli_examples"].items()}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
