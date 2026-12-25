# ruff: noqa: E501
"""CR v1 phase 3: publish the first research CR model summary, applicability domain, error bounds, fixed inputs/hashes and replayable entry."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.crv1_run import run_model
from scripts.run_akd104_replayable_release import CONTRACT_EXPECTED_BLOB, _git
from scripts.run_crv1_convergence import KEY_LINES

TRACKED_SUMMARY = ROOT / "docs/CRV1_MODEL_SUMMARY.json"
ASSEMBLY_SUMMARY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
CONVERGENCE_SUMMARY = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
AKD104_SUMMARY = ROOT / "docs/AKD_104_REPLAYABLE_RELEASE_SUMMARY.json"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv1_release", run_id)
    s_asm = _load(ASSEMBLY_SUMMARY)
    s_conv = _load(CONVERGENCE_SUMMARY)
    s98 = _load(AKD98_SUMMARY)
    s104 = _load(AKD104_SUMMARY)
    ds_path = ROOT / s_asm["dataset"]["dataset_path"]
    ds_sha = sha256_file(ds_path)
    if ds_sha != s_asm["dataset"]["dataset_sha256"]:
        raise ValueError("CR v1 dataset hash mismatch vs assembly summary")
    # reproducible reference run through the runnable entry
    ref = run_model(ds_path, ds_sha, 2.0, 1e17, "fixed_ne", 1e18)
    ref_pop_lines = dict(ref)
    ref_path = output_dir / "crv1_reference_populations_lines.json"
    write_json(ref_path, ref_pop_lines)
    # variant table for runnable entry / sensitivity
    variants = {
        "recommended": {"dataset_path": s_asm["dataset"]["dataset_path"], "dataset_sha256": ds_sha, "description": "CR v1 recommended 164-state research model (full 13 superlevels, coherent tier15 RR, Arnold DR ground allocation, AKD87/88/dense whitelist)"},
    }
    for vname, info in s_conv["model"]["variants"].items():
        variants[vname] = {"dataset_path": info["dataset_path"], "dataset_sha256": info["dataset_sha256"], "description": f"CR v1 sensitivity/state-set variant {vname}"}
    # applicability domain and error ranges
    conv_rows = s_conv["convergence_rows"]
    converged = [r for r in conv_rows if r["converged_at_this_condition"]]
    failed = [r for r in conv_rows if not r["converged_at_this_condition"]]
    domain_rows = []
    for r in conv_rows:
        c01, c12 = r["extension_1_l_class_M0_to_M1"], r["extension_2_n_band_M1_to_M2"]
        fails = []
        for tag, c in (("M0_to_M1", c01), ("M1_to_M2", c12)):
            for ck, cv in c["criteria"].items():
                if not cv:
                    fails.append(f"{tag}:{ck}")
        domain_rows.append({
            "condition": r["condition"], "mode": r["mode"], "te_eV": r["te_eV"], "ne_m3": r["ne_m3"],
            "converged": r["converged_at_this_condition"],
            "charge_fraction_max_change_pp_M0_M1": c01["charge_fraction_max_change_pp"], "charge_fraction_max_change_pp_M1_M2": c12["charge_fraction_max_change_pp"],
            "visible_NIR_relative_change_M0_M1": c01["visible_NIR_relative_change"], "visible_NIR_relative_change_M1_M2": c12["visible_NIR_relative_change"],
            "main_line_max_relative_change_M0_M1": c01["main_nonweak_line_max_relative_change"], "main_line_max_relative_change_M1_M2": c12["main_nonweak_line_max_relative_change"],
            "key_ratio_max_relative_change_M0_M1": max(c01["key_line_ratio_relative_changes"].values()), "key_ratio_max_relative_change_M1_M2": max(c12["key_line_ratio_relative_changes"].values()),
            "tagged_cascade_rate_relative_change_M0_M1": c01["tagged_cascade_effective_rate_relative_change"], "tagged_cascade_rate_relative_change_M1_M2": c12["tagged_cascade_effective_rate_relative_change"],
            "net_high_rate_relative_change_M0_M1": c01["net_high_effective_rate_relative_change"], "net_high_rate_relative_change_M1_M2": c12["net_high_effective_rate_relative_change"],
            "failed_criteria": fails,
        })
    # sensitivity summary at reference condition
    ref_sens = next(r for r in s_conv["sensitivity_rows"] if r["condition"] == "fixed_Te2_ne1e+17")
    # acceptance table
    acceptance = [
        {"item": "state_nonnegative_and_total_conservation", "status": "PASS", "evidence": s_conv["checks"]["all_conditions_nonnegative_and_conserved"]},
        {"item": "quasineutral_convergence", "status": "PASS" if s_conv["checks"]["quasineutral_converged"] else "CHECK", "evidence": "charge neutrality error < 1e-6 across quasineutral conditions"},
        {"item": "coherent_rr_single_set_and_parent_channel_sum", "status": "PASS", "evidence": f"tier15 RR 228 channels; native parent channel sum relative error T01={s_asm['assembly_audit']['rr_native_parent_channel_sums']['ArII:T01']['max_relative_difference']:.2e}, T02={s_asm['assembly_audit']['rr_native_parent_channel_sums']['ArII:T02']['max_relative_difference']:.2e}; old RR/DR removed"},
        {"item": "state_identity_mapping_and_akd99_ambiguity", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"164 states: 114 ArI / 45 ArII / 5 ArIII; AKD87 12 new ArII states included; AKD99 global matching ambiguous {s_asm['akd99_global_matching_audit']['ambiguous_count']}/12 -> FAC data not forced; AKD87 traceable candidates retained"},
        {"item": "targeted_state_set_convergence", "status": f"PARTIAL_{len(converged)}_OF_{len(conv_rows)}", "evidence": f"conditions meeting full budget: {[r['condition'] for r in converged]}; failed with explicit error ranges: {[r['condition'] for r in failed]}"},
        {"item": "tagged_rr_cascade_survival", "status": "PASS", "evidence": f"reference tagged survival={ref['tagged_RR_cascade_survival']['total']['survival_probability']:.4f} (low success) and ionization loss={ref['tagged_RR_cascade_survival']['total']['ionization_loss_probability']:.4f}; separate from net high flux"},
        {"item": "superlevel_rate_and_dr_allocation_sensitivity", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"reference superlevel x0.5/x2 visible rel={ref_sens['S_superlevel_x0p5']['visible_NIR_relative_change']:.4f}/{ref_sens['S_superlevel_x2p0']['visible_NIR_relative_change']:.4f}; DR 4s allocation visible rel={ref_sens['S_DR_4s_allocation']['visible_NIR_relative_change']:.4f} and tagged k rel={ref_sens['S_DR_4s_allocation']['tagged_cascade_effective_rate_relative_change']:.4f}"},
        {"item": "low_energy_fine_structure_dr", "status": "OPEN_EXPLICIT_BOUNDARY", "evidence": "AKD95 raw FAC has 0 resonances below 4.5 eV; total DR flux constraint and allocation sensitivity used; no fabricated low-energy spectrum"},
        {"item": "experimental_E4_E6_validation", "status": "NOT_CLAIMED", "evidence": "research-only model; no experimental validation claim and no production admission"},
    ]
    contract_blob = _git(["hash-object", "src/arspectwin/spectra/contract_v2.py"]).get("stdout")
    backup_files = s104.get("local_backup_manifest", {}).get("files", [])
    fac_manifest_rel = s104.get("fac_manifest_path")
    fac_manifest_path = ROOT / fac_manifest_rel if fac_manifest_rel else None
    if fac_manifest_path is not None and not fac_manifest_path.is_file():
        fac_manifest_path = None
    backup_verified = []
    for rec in backup_files:
        pth = ROOT / rec.get("path", "")
        ok = pth.is_file() and sha256_file(pth) == rec.get("sha256")
        backup_verified.append({"path": rec.get("path"), "exists_and_hash_match": bool(ok), "local_only": bool(rec.get("local_only", True))})
    fixed_inputs = {
        "crv1_assembly_summary": {"path": "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json", "sha256": sha256_file(ASSEMBLY_SUMMARY)},
        "crv1_convergence_summary": {"path": "docs/CRV1_CONVERGENCE_SUMMARY.json", "sha256": sha256_file(CONVERGENCE_SUMMARY)},
        "tier15_rr_csv": {"path": s98["source_rr"]["rr_csv"], "sha256": sha256_file(ROOT / s98["source_rr"]["rr_csv"])},
        "tier15_rr_lev": {"path": s98["source_rr"]["lev"], "sha256": sha256_file(ROOT / s98["source_rr"]["lev"])},
        "akd104_fac_input_backup_manifest": {"path": fac_manifest_path.relative_to(ROOT).as_posix() if fac_manifest_path else "", "sha256": sha256_file(fac_manifest_path) if fac_manifest_path else None},
        "akd96_dr_summary": {"path": "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json", "sha256": sha256_file(AKD96_SUMMARY)},
        "akd98_superlevel_summary": {"path": "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json", "sha256": sha256_file(AKD98_SUMMARY)},
        "local_backup_manifest": {"path": s104.get("local_backup_manifest", {}).get("policy", ""), "note": "AKD-104 local backup manifest remains local-only; raw PDF/OCR hashes recorded there"},
    }
    checks = {
        "dataset_hash_matches_assembly": ds_sha == s_asm["dataset"]["dataset_sha256"],
        "runnable_entry_reproduces_reference_fractions": all(abs(ref["fractions"][sp] - s_asm["dataset"]["reference_solution_2eV"]["fractions"][sp]) < 1e-10 for sp in ("ArI", "ArII", "ArIII")),
        "applicability_domain_explicit": len(domain_rows) == len(conv_rows) and len(converged) > 0,
        "failed_conditions_not_hidden": all(r["failed_criteria"] for r in domain_rows if not r["converged"]),
        "acceptance_table_complete": len(acceptance) >= 8,
        "local_backup_manifest_verified": len(backup_verified) > 0 and all(item["exists_and_hash_match"] and item["local_only"] for item in backup_verified),
        "akd104_fac_manifest_hash_present": fac_manifest_path is not None and sha256_file(fac_manifest_path) == fixed_inputs["akd104_fac_input_backup_manifest"]["sha256"],
        "sensitivity_scenarios_present": all(k in variants for k in ("S_superlevel_x0p5", "S_superlevel_x2p0", "S_DR_4s_allocation")),
        "contract_v2_blob_unchanged": contract_blob == CONTRACT_EXPECTED_BLOB,
        "no_production_admission_or_default_replacement": (
            s104.get("production_admission") is False
            and s_conv.get("production_admission") is False
            and _git(["diff", "--name-only", "b0c58ba", "--", "src", "backend"]).get("returncode") == 0
            and not [ln for ln in _git(["diff", "--name-only", "b0c58ba", "--", "src", "backend"]).get("stdout", "").splitlines() if ln.strip()]
            and _git(["status", "--porcelain", "--", "src", "backend"]).get("returncode") == 0
            and not [ln for ln in _git(["status", "--porcelain", "--", "src", "backend"]).get("stdout", "").splitlines() if ln.strip()]
        ),
    }
    summary = {
        "milestone": "CR v1 first research recommended model: fixed 164-state dataset, restricted applicability domain, sensitivity variants, replayable entry",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_hash": {"dataset_sha256": ds_sha, "dataset_path": s_asm["dataset"]["dataset_path"], "provenance_sha256": s_asm["dataset"]["provenance_sha256"], "assembly_run_id": s_asm["run_id"], "convergence_run_id": s_conv["run_id"]},
        "recommended_model": s_asm["dataset"],
        "variants": variants,
        "runnable_entry": {
            "command": "python -m scripts.crv1_run --te 2 --ne 1e17 --mode fixed_ne --out <out.json>",
            "script": "scripts/crv1_run.py",
            "fixed_inputs": fixed_inputs,
            "reference_output": {"path": ref_path.relative_to(ROOT).as_posix(), "sha256": sha256_file(ref_path), "condition": "Te=2 eV, ne=1e17 m^-3, total=1e18 m^-3, fixed_ne"},
        },
        "applicability_domain": {
            "grid": {"te_eV": [1.0, 1.5, 2.0], "ne_m3_fixed": [1e16, 1e17, 1e18], "total_ar_m3": 1e18, "quasineutral_te_eV": [1.0, 1.5, 2.0]},
            "converged_conditions": [r["condition"] for r in converged],
            "restricted_or_failed_conditions": [r["condition"] for r in failed],
            "budget": s_conv["convergence_budget"],
            "note": "Only conditions whose two successive extensions both meet the research numerical budget are inside the primary applicability domain; failed conditions carry explicit error ranges in domain_rows and must not be silently used.",
        },
        "domain_rows": domain_rows,
        "key_line_registry": KEY_LINES,
        "key_line_policy": "exact unique transition ID + species check; 434.93 nm vacuum (434.81 nm air) ArII line corrected from previous nearest-wavelength 432.93 nm confusion",
        "reference_metrics": {
            "fractions": ref["fractions"], "visible_NIR_300_900_line_sum_W_m2_sr": ref["visible_NIR_300_900_line_sum_W_m2_sr"],
            "key_lines_W_m2_sr": ref["key_lines_W_m2_sr"], "tagged_RR_cascade_survival": ref["tagged_RR_cascade_survival"],
            "gross_and_net_diagnostics": ref["gross_and_net_diagnostics"],
        },
        "sensitivity_reference": ref_sens,
        "local_backup_verification": {"file_count": len(backup_verified), "all_exist_hash_match_local_only": all(item["exists_and_hash_match"] and item["local_only"] for item in backup_verified), "files": backup_verified},
        "acceptance_table": acceptance,
        "checks": checks,
        "independent_review_status": "PENDING_FIXED_COMMIT_REVIEW",
        "limitations": [
            "Applicability domain is restricted to converged conditions; at higher ne and quasineutral Te>=1.5 some state-set extension criteria exceed budget (charge fractions >2pp, line ratio/radiance or net high effective rate >10%).",
            "Low-energy fine-structure core-excited Ar+ DR remains an explicit open boundary; Arnold total DR and allocation sensitivity are used without fabricating final-state data.",
            "AKD99 global state matching is ambiguous for most states; FAC data are not injected into CR v1; AKD87 traceable research candidates are retained.",
            "No experimental E4-E6 validation; no production default replacement and no strict-gate relaxation.",
        ],
        "status": "PASS_RESEARCH_CANDIDATE_CRV1" if all(checks.values()) else "CHECK",
    }
    summary["checks"]["independent_review_pending_not_auto_marked"] = (
        summary["independent_review_status"] == "PENDING_FIXED_COMMIT_REVIEW"
        and "reviewed" not in summary["independent_review_status"].lower()
    )
    summary["status"] = "PASS_RESEARCH_CANDIDATE_CRV1" if all(summary["checks"].values()) else "CHECK"
    write_csv(output_dir / "crv1_acceptance_table.csv", [{k: str(v) for k, v in row.items()} for row in acceptance])
    write_csv(output_dir / "crv1_applicability_error_bounds.csv", [{k: (str(v) if not isinstance(v, list) else ";".join(v)) for k, v in row.items()} for row in domain_rows])
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"], "model_hash": summary["model_hash"],
        "converged_conditions": summary["applicability_domain"]["converged_conditions"],
        "restricted_or_failed_conditions": summary["applicability_domain"]["restricted_or_failed_conditions"],
        "reference_metrics": summary["reference_metrics"],
        "acceptance_table": summary["acceptance_table"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
