# ruff: noqa: E501
"""McElroy 2024 Ar II 45-state single-factor unified model release: stable local candidate, registry/manifest, restore and report assets."""

from __future__ import annotations

import argparse
import copy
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
    get_model_entry,
    load_registry,
    restore_model_asset,
    verify_restored_asset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.crv1_run import DEFAULT_MODEL_ID, run_condition

TRACKED = ROOT / "docs/MCELROY_2024_AR2_RELEASE_SUMMARY.json"
ASSET_MANIFEST = ROOT / "docs/MCELROY_2024_AR2_ASSET_MANIFEST.json"
SOURCE_RECORD = ROOT / "docs/MCELROY_2024_AR2_SOURCE_RECORD.json"
SOURCE_MANIFEST = ROOT / "data/manifests/mcelroy_ar2_2024.yaml"
SOURCE_AUDIT = ROOT / "docs/MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json"
MAPPING_AUDIT = ROOT / "docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json"
SINGLE_FACTOR = ROOT / "docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json"
COMPARISON_250 = ROOT / "docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json"
REGISTRY_PATH = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
MANIFEST_PATH = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
STABLE_DIR = ROOT / "outputs/mcelroy_ar2_release"
STABLE_MODEL = STABLE_DIR / "M10E20_mcelroy45_explicit_560_dataset.json"
PROVENANCE = STABLE_DIR / "M10E20_mcelroy45_explicit_560_provenance.csv"
MODEL_ID = "crv13_mcelroy45_explicit_560"
BASE_MODEL_ID = "crv13_m10_explicit_560"
ROLE = "explicit_research_candidate"


def _asset_manifest(out_dir: Path, restore_root: Path, model_sha: str) -> dict[str, Any]:
    items = [
        ("dataset", STABLE_MODEL),
        ("provenance", PROVENANCE),
        ("summary", SOURCE_AUDIT),
        ("summary", MAPPING_AUDIT),
        ("summary", SINGLE_FACTOR),
        ("summary", COMPARISON_250),
        ("summary", TRACKED),
        ("source_record", SOURCE_RECORD),
        ("manifest", SOURCE_MANIFEST),
    ]
    assets: list[dict[str, Any]] = []
    for kind, path in items:
        target_rel = Path("tracked") / path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else Path(path.name)
        target = restore_root / target_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        digest = sha256_file(target)
        assets.append({
            "asset_id": f"{kind}:{path.name}",
            "path": path.relative_to(ROOT).as_posix(),
            "kind": kind,
            "sha256": sha256_file(path),
            "restored_sha256": digest,
            "bytes": path.stat().st_size,
            "canonical_relpath": target_rel.as_posix(),
            "restore_verified": digest == sha256_file(path) and (kind != "dataset" or digest == model_sha),
        })
    checks = {
        "all_assets_restore_verified": all(item["restore_verified"] for item in assets),
        "model_and_provenance_present": any(item["kind"] == "dataset" for item in assets) and any(item["kind"] == "provenance" for item in assets),
        "all_tracked_summaries_under_1mb": all(item["bytes"] < 1_000_000 for item in assets if item["kind"] != "dataset" and item["kind"] != "provenance"),
    }
    manifest = {
        "milestone": "McElroy 2024 Ar II 45-state single-factor unified model local candidate assets",
        "date": "2026-12-27",
        "output_root": out_dir.relative_to(ROOT).as_posix(),
        "restore_mode": "local_copy_to_explicit_asset_root",
        "asset_count": len(assets),
        "total_bytes": sum(item["bytes"] for item in assets),
        "assets": assets,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    return manifest


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("mcelroy_ar2_release", run_id)
    for path in (SOURCE_RECORD, SOURCE_MANIFEST, SOURCE_AUDIT, MAPPING_AUDIT, SINGLE_FACTOR, COMPARISON_250, REGISTRY_PATH, MANIFEST_PATH):
        if not path.is_file():
            raise FileNotFoundError(f"missing McElroy release input: {path}")
    source_record = json.loads(SOURCE_RECORD.read_text(encoding="utf-8"))
    source_audit = json.loads(SOURCE_AUDIT.read_text(encoding="utf-8"))
    mapping = json.loads(MAPPING_AUDIT.read_text(encoding="utf-8"))
    single = json.loads(SINGLE_FACTOR.read_text(encoding="utf-8"))
    comparison = json.loads(COMPARISON_250.read_text(encoding="utf-8"))
    for label, summary in (("source audit", source_audit), ("mapping audit", mapping), ("single factor", single), ("250 comparison", comparison)):
        if summary.get("status") != "PASS_RESEARCH_CANDIDATE" or not all(summary.get("checks", {}).values()):
            raise ValueError(f"{label} is not passing: {summary.get('status')}")
    if comparison.get("unified_model_candidate") is not False:
        raise ValueError("250-state internal comparison must not be promoted")
    raw_sha = str(source_record["raw_file"]["sha256"])
    if raw_sha != str(source_audit["raw"]["sha256"]) or raw_sha != str(mapping["source_sha256"]):
        raise ValueError("McElroy raw SHA chain mismatch")
    source_model_path = ROOT / str(single["model"]["dataset_path"])
    model_sha = str(single["model"]["dataset_sha256"])
    if not source_model_path.is_file():
        raise FileNotFoundError(f"single-factor model missing: {source_model_path}")
    if sha256_file(source_model_path) != model_sha:
        raise ValueError("single-factor model hash mismatch")
    STABLE_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_model_path, STABLE_MODEL)
    if sha256_file(STABLE_MODEL) != model_sha:
        raise ValueError("stable model copy hash mismatch")
    dataset = AtomicKineticDataset.model_validate_json(STABLE_MODEL.read_text(encoding="utf-8"))
    if len(dataset.snapshot.levels) != 560 or len(dataset.processes) != 260089:
        raise ValueError("unexpected unified model counts")
    with PROVENANCE.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["process_id", "from_level_id", "to_level_id", "kind", "recombination_mechanism", "source_id"])
        for process in dataset.processes:
            writer.writerow([
                process.process_id, process.from_level_id, process.to_level_id,
                process.kind, process.recombination_mechanism or "", process.source_id,
            ])
    provenance_sha = sha256_file(PROVENANCE)
    registry = load_registry()
    base_entry = get_model_entry(registry, BASE_MODEL_ID)
    roles = copy.deepcopy(base_entry["state_roles"])
    if not (
        len(roles.get("low_state_ids", [])) == 15
        and len(roles.get("explicit_high_state_ids", [])) == 490
        and len(roles.get("high_superlevel_state_ids", [])) == 5
    ):
        raise ValueError("M10 base state role partition invalid")
    passed_conditions = int(single["summary_metrics"]["passed_conditions_2pp_10pct"])
    total_conditions = len(single["conditions"])
    failed_criteria_counts: dict[str, int] = {}
    for row in single["conditions"]:
        for criterion, ok in row["criteria"].items():
            if not ok:
                failed_criteria_counts[criterion] = failed_criteria_counts.get(criterion, 0) + 1
    entry = {
        "model_id": MODEL_ID,
        "version_label": "CR v1.3 M10 + McElroy 2024 Ar II internal-collision single-factor 560-state research candidate",
        "role": ROLE,
        "scientific_meaning": (
            "Explicit 560-state Ar I/Ar II/Ar III model derived from crv13_m10_explicit_560 by replacing only the "
            "internal excitation/deexcitation source among the original 45 Ar II states with author-authorized "
            "McElroy 2024 ADF04 ITYP=3 Maxwellian Upsilon rates; levels, NIST-priority radiative transitions and "
            "all cross-charge processes unchanged; single-factor sensitivity variant with frozen-budget regression "
            f"criteria passing {passed_conditions}/{total_conditions}; explicit research candidate only, not default and no domain claim"
        ),
        "dataset_sha256": model_sha,
        "level_count": len(dataset.snapshot.levels),
        "ar1_level_count": sum(1 for lv in dataset.snapshot.levels if lv.species == "ArI"),
        "state_roles": roles,
        "source_summary": "docs/MCELROY_2024_AR2_RELEASE_SUMMARY.json",
        "derived_from_model_id": BASE_MODEL_ID,
        "single_factor_change": "McElroy 2024 Ar II internal excitation/deexcitation only on original 45 Ar II states; NIST A priority retained",
        "research_only": True,
        "production_admission": False,
        "asset_id": MODEL_ID,
        "data_manifest": "configs/models/cr_data_manifest_v1.0.0.json",
    }
    existing_ids = [m["model_id"] for m in registry["models"]]
    if MODEL_ID in existing_ids:
        registry["models"] = [entry if m["model_id"] == MODEL_ID else m for m in registry["models"]]
    else:
        registry["models"].append(entry)
    REGISTRY_PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    source_records = [
        {"source_id": s.source_id, "source_version": s.source_version, "source_hash": s.source_hash, "license_status": str(s.license_status)}
        for s in dataset.snapshot.sources
    ]
    asset_entry = {
        "asset_id": MODEL_ID,
        "model_id": MODEL_ID,
        "role": ROLE,
        "canonical_relpath": f"{MODEL_ID}/dataset.json",
        "dataset": {"local_source_path": STABLE_MODEL.relative_to(ROOT).as_posix(), "sha256": model_sha, "bytes": STABLE_MODEL.stat().st_size},
        "provenance": {"local_source_path": PROVENANCE.relative_to(ROOT).as_posix(), "sha256": provenance_sha, "bytes": PROVENANCE.stat().st_size},
        "level_count": len(dataset.snapshot.levels),
        "ar1_level_count": sum(1 for lv in dataset.snapshot.levels if lv.species == "ArI"),
        "research_state": "research_only_local_derived_candidate",
        "license_access": (
            "Derived research data using author-authorized McElroy 2024 Ar II data (DOI 10.1016/j.jqsrt.2024.109080; "
            "citation required) and existing M10 local-only material; local-only in this repository; restore by explicit local copy only."
        ),
        "local_only": True,
        "restore_mode": "local_copy_to_explicit_asset_root",
        "code_reproducible": True,
        "data_restorable": "local_copy_only",
        "result_reproducible": "verified_by_McElroy_2024_isolated_restore_and_cli_example",
        "source_summary": "docs/MCELROY_2024_AR2_RELEASE_SUMMARY.json",
        "source_version": "CR v1.3 M10 + McElroy 2024 Ar II single-factor research candidate",
        "rebuild_commands": [
            "python -m scripts.run_mcelroy_ar2_source_audit",
            "python -m scripts.run_mcelroy_ar2_mapping_audit",
            "python -m scripts.run_mcelroy_ar2_single_factor",
            "python -m scripts.run_mcelroy_ar2_250_state_comparison",
            "python -m scripts.run_mcelroy_ar2_release",
        ],
        "derived_from": "crv13_m10_explicit_560 + author-authorized McElroy 2024 Ar II single-factor internal-collision replacement",
        "mcelroy_authorization": {
            "doi": source_record["doi"],
            "citation": source_record["citation"],
            "authorization_scope": source_record["authorization_scope"],
            "authorization_date": source_record["authorization_date"],
            "authorization_date_basis": source_record["authorization_date_basis"],
            "raw_sha256_local_only": raw_sha,
        },
        "source_records": source_records,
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
    example = run_condition(
        MODEL_ID, mode="fixed_ne", te_eV=2.0, ne_m3=1e18, total_ar_m3=1e18,
        registry_path=REGISTRY_PATH, asset_root=isolated_root, los_m=DEFAULT_LOS_M,
    )
    example_summary = {
        "label": "fixed_Te2_ne1e+18_explicit_candidate",
        "model_id": example["model_id"],
        "asset_resolution_mode": example["asset_resolution_mode"],
        "dataset_sha256": example["dataset_sha256"],
        "mode": example["mode"], "te_eV": example["te_eV"], "ne_m3": example["ne_m3"], "los_m": example.get("line_of_sight_m"),
        "fractions": example["fractions"],
        "visible_NIR_300_900_line_sum_W_m2_sr": example["visible_NIR_300_900_line_sum_W_m2_sr"],
        "main_line_count": len(example.get("main_lines", [])),
        "population_count": len(example.get("populations_m3", {})),
        "solution_acceptance": example.get("solution_acceptance"),
        "condition_match": example["condition_match"],
        "applicability_status": example["applicability_status"],
        "in_primary_applicability_domain": example["in_primary_applicability_domain"],
        "scanned_condition": example["scanned_condition"],
    }
    reg_after = load_registry()
    defaults = [m["model_id"] for m in reg_after["models"] if m["role"] == "current_research_candidate"]
    checks = {
        "all_input_summaries_passing": all(s["status"] == "PASS_RESEARCH_CANDIDATE" and all(s["checks"].values()) for s in (source_audit, mapping, single, comparison)),
        "stable_model_hash_matches_single_factor": sha256_file(STABLE_MODEL) == model_sha,
        "registry_entry_added": any(m["model_id"] == MODEL_ID for m in reg_after["models"]),
        "manifest_entry_added": any(a["asset_id"] == MODEL_ID for a in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["assets"]),
        "default_remains_crv12": defaults == ["crv12_306state"] and DEFAULT_MODEL_ID == "crv12_306state",
        "isolated_restore_verified": verified["sha256"] == model_sha and verified["explicit_asset_root"] is True and restored["restore_mode"] == "local_copy_only",
        "cli_example_explicit_asset_root": example_summary["asset_resolution_mode"] == "explicit_asset_root",
        "cli_example_solver_accepted": bool(example_summary["solution_acceptance"]["full_matrix_residual_ok"] and example_summary["solution_acceptance"]["nonnegative_ok"] and example_summary["solution_acceptance"]["particle_number_conservation_ok"]),
        "cli_example_full_population": example_summary["population_count"] == 560 and example_summary["main_line_count"] > 0,
        "candidate_does_not_claim_applicability_domain": example_summary["condition_match"] == "NO_EVIDENCE_BOUND" and example_summary["in_primary_applicability_domain"] is False,
        "comparison_250_not_promoted": comparison["unified_model_candidate"] is False and "NOT_PROMOTED" in comparison["promotion_decision"],
        "authorization_and_citation_preserved": source_record["doi"] == "10.1016/j.jqsrt.2024.109080" and "commercial and non-commercial" in source_record["authorization_scope"] and raw_sha == "2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100",
    }
    summary = {
        "milestone": "McElroy 2024 Ar II authoritative data ingestion and controlled 45-state single-factor unified research-candidate release",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_id": MODEL_ID, "role": ROLE, "dataset_sha256": model_sha,
        "base_model_id": BASE_MODEL_ID,
        "stable_local_model_path": STABLE_MODEL.relative_to(ROOT).as_posix(),
        "provenance_csv_path": PROVENANCE.relative_to(ROOT).as_posix(),
        "level_count": len(dataset.snapshot.levels), "process_count": len(dataset.processes),
        "transition_count": len(dataset.snapshot.transitions),
        "asset_manifest": ASSET_MANIFEST.relative_to(ROOT).as_posix(),
        "source": {
            "asset_id": "mcelroy_ar2_2024_correct_bp_3", "raw_sha256": raw_sha,
            "doi": source_record["doi"], "authorization_scope": source_record["authorization_scope"],
            "authorization_date": source_record["authorization_date"],
            "raw_file_local_only": source_record["raw_file"]["local_source_path"],
        },
        "unified_model_status": "EXPLICIT_RESEARCH_CANDIDATE_ONLY_DEFAULT_CRV12_UNCHANGED",
        "default_model_decision": "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE",
        "comparison_250_unified_candidate": False,
        "comparison_250_promotion_decision": comparison["promotion_decision"],
        "regression_acceptance": {
            "criteria": "fixed FROZEN_BUDGET: charge fraction <=2 pp, visible NIR sum <=10%, main nonweak line <=10%, key line ratio <=10%, tagged cascade <=10%, net high effective rate <=10%",
            "passed_conditions": passed_conditions,
            "total_conditions": total_conditions,
            "acceptance_gate_passed": passed_conditions == total_conditions,
            "failed_criteria_counts": failed_criteria_counts,
            "default_changed": False,
            "decision": "REGRESSION_CRITERIA_FAILED_RESEARCH_CANDIDATE_ONLY_DEFAULT_CRV12_UNCHANGED" if passed_conditions < total_conditions else "REGRESSION_CRITERIA_PASSED_EXPLICIT_ONLY_DEFAULT_CRV12_UNCHANGED",
        },
        "artifacts": {
            "source_audit_summary": SOURCE_AUDIT.relative_to(ROOT).as_posix(),
            "mapping_audit_summary": MAPPING_AUDIT.relative_to(ROOT).as_posix(),
            "single_factor_summary": SINGLE_FACTOR.relative_to(ROOT).as_posix(),
            "comparison_250_summary": COMPARISON_250.relative_to(ROOT).as_posix(),
        },
        "coverage_quality_headlines": {
            "source_levels": source_audit["parser"]["level_count"],
            "source_transition_pairs": source_audit["parser"]["transition_count"],
            "source_temperatures": source_audit["parser"]["temperature_count"],
            "source_positive_upsilon": source_audit["parser"]["positive_upsilon_count"],
            "source_negative_born_bethe_limits": source_audit["parser"]["negative_limit_count"],
            "mapped_45_states": mapping["mapping_summary"]["mapped_states"],
            "single_candidate_45_states": mapping["mapping_summary"]["single_candidate_count"],
            "ambiguity_resolved_45_states": mapping["mapping_summary"]["ambiguity_resolved_count"],
            "nist_overlap_transitions_among_45": mapping["source_a_comparison"]["overlap_with_mcelroy_count"],
            "mcelroy_only_pairs_among_45": mapping["source_a_comparison"]["mcelroy_only_pairs_among_45"],
            "tiny_a_among_mapped45_pairs": mapping["source_a_comparison"]["tiny_a_among_mapped45_pairs"],
            "single_factor_conditions": len(single["conditions"]),
            "single_factor_passed_2pp_10pct": single["summary_metrics"]["passed_conditions_2pp_10pct"],
            "single_factor_max_charge_fraction_abs_change_pp": single["summary_metrics"]["max_charge_fraction_abs_change_pp"],
            "single_factor_max_visible_NIR_abs_relative_change": single["summary_metrics"]["max_visible_NIR_abs_relative_change"],
            "comparison_250_levels": comparison["model_250"]["level_count"],
            "comparison_250_collision_pairs_converted": comparison["conversion_250"]["converted_pairs"],
            "comparison_250_equal_energy_skipped": comparison["equal_energy_pairs_skipped_250"],
            "comparison_250_internal_only_not_candidate": comparison["unified_model_candidate"] is False,
        },
        "isolated_restore": verified_clean,
        "cli_example": example_summary,
        "generation_commands": [
            "python -m scripts.run_mcelroy_ar2_source_audit",
            "python -m scripts.run_mcelroy_ar2_mapping_audit",
            "python -m scripts.run_mcelroy_ar2_single_factor",
            "python -m scripts.run_mcelroy_ar2_250_state_comparison",
            "python -m scripts.run_mcelroy_ar2_release",
        ],
        "restore_command": f"python -c \"from arspectwin.simulate.cr_model_registry import restore_model_asset; print(restore_model_asset('{MODEL_ID}', '<isolated_root>'))\"",
        "cli_example_command": f"python -m scripts.crv1_run --model-id {MODEL_ID} --asset-root <isolated_root> --mode fixed_ne --te 2.0 --ne 1e18 --los-m 0.05 --out mcelroy_result.json",
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "McElroy 2024 data are author-authorized theoretical ADF04 ITYP=3 effective collision strengths; raw DAT bytes remain local-only with mandatory DOI citation recorded.",
            "The unified 560-state candidate replaces only Ar II internal excitation/deexcitation among the original 45 Ar II states; it does not expand to 250 states and does not add higher charge states.",
            "The 250-state model is an internal-only fixed-charge-state comparison with uncomputed cross-charge connections for 205 new states; it is not zero-filled and not promoted to a unified candidate.",
            "This candidate has no model-specific applicability-domain evidence bound yet; condition_match returns NO_EVIDENCE_BOUND, and default crv12_306state remains unchanged pending acceptance and human decision.",
            "All results are theoretical research-candidate outputs; no experimental validation or v1.3 convergence claim is made.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    with tempfile.TemporaryDirectory(prefix="mcelroy_2024_restore_") as temp_root:
        alt_root = Path(temp_root)
        restored_alt = restore_model_asset(
            MODEL_ID, alt_root,
            manifest=json.loads(MANIFEST_PATH.read_text(encoding="utf-8")),
            registry=json.loads(REGISTRY_PATH.read_text(encoding="utf-8")),
        )
        verified_alt = verify_restored_asset(MODEL_ID, alt_root)
        alt_ok = verified_alt["sha256"] == model_sha and restored_alt["restore_mode"] == "local_copy_only"
        if not alt_ok:
            summary["status"] = "CHECK"
            summary["checks"]["system_temp_cross_directory_restore_verified"] = False
        else:
            summary["checks"]["system_temp_cross_directory_restore_verified"] = True
            summary["system_temp_restore"] = {"sha256": verified_alt["sha256"], "explicit_asset_root": bool(verified_alt["explicit_asset_root"]), "restore_mode": restored_alt["restore_mode"]}
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    asset_restore_root = out_dir / "restored_assets"
    asset_manifest = _asset_manifest(out_dir, asset_restore_root, model_sha)
    write_json(ASSET_MANIFEST, asset_manifest)
    if asset_manifest["status"] != "PASS_RESEARCH_CANDIDATE":
        summary["status"] = "CHECK"
        summary["checks"]["asset_manifest_restore_verified"] = False
        write_json(out_dir / "summary.json", summary)
        write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "model_id": summary["model_id"], "dataset_sha256": summary["dataset_sha256"],
        "coverage_quality_headlines": summary["coverage_quality_headlines"],
        "isolated_restore": summary["isolated_restore"], "cli_example": summary["cli_example"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
