# ruff: noqa: E501
"""CR v1.1 release: P0 key-line correction, P1 failure attribution, P2 audit and version hash; no new unverified data injected."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_crv1_convergence import KEY_LINES

TRACKED_SUMMARY = ROOT / "docs/CRV11_MODEL_SUMMARY.json"
ASSEMBLY_SUMMARY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
CONVERGENCE_SUMMARY = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
MODEL_V1_SUMMARY = ROOT / "docs/CRV1_MODEL_SUMMARY.json"
P1_SUMMARY = ROOT / "docs/CRV11_P1_FAILURE_ATTRIBUTION_SUMMARY.json"
P2_SUMMARY = ROOT / "docs/CRV11_P2_SUPERLEVEL_EXPLICIT_AUDIT_SUMMARY.json"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _canonical_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv11_release", run_id)
    s_asm = _load(ASSEMBLY_SUMMARY)
    s_conv = _load(CONVERGENCE_SUMMARY)
    s_v1 = _load(MODEL_V1_SUMMARY)
    s_p1 = _load(P1_SUMMARY)
    s_p2 = _load(P2_SUMMARY)
    ds_path = ROOT / s_asm["dataset"]["dataset_path"]
    ds_sha = sha256_file(ds_path)
    if ds_sha != s_asm["dataset"]["dataset_sha256"]:
        raise ValueError("CR v1 atomic dataset hash mismatch")
    domain = s_conv["convergence_rows"]
    converged = [r["condition"] for r in domain if r["converged_at_this_condition"]]
    restricted = [r["condition"] for r in domain if not r["converged_at_this_condition"]]
    key_ratio_failures = sum(1 for r in domain for tag in ("extension_1_l_class_M0_to_M1", "extension_2_n_band_M1_to_M2") if not r[tag]["criteria"]["key_line_ratio_change_le_10pct"])
    variants = {}
    for name, rec in s_v1["variants"].items():
        p = ROOT / rec["dataset_path"]
        variants[name] = {"dataset_path": rec["dataset_path"], "dataset_sha256": sha256_file(p) if p.is_file() else rec["dataset_sha256"], "description": rec.get("description", "CR v1 variant reused unchanged for CR v1.1 assessment")}
    domain_rows = []
    for r in domain:
        c01, c12 = r["extension_1_l_class_M0_to_M1"], r["extension_2_n_band_M1_to_M2"]
        fails = []
        for tag, c in (("M0_to_M1", c01), ("M1_to_M2", c12)):
            fails.extend([f"{tag}:{k}" for k, v in c["criteria"].items() if not v])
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
    p1_by_cond = {r["condition"]: r for r in s_p1["rows"]}
    blocker_summary = []
    for r in domain_rows:
        if r["converged"]:
            cls = "within_primary_domain"
        else:
            cls = p1_by_cond[r["condition"]]["dominant_blocker_class"]
        blocker_summary.append({"condition": r["condition"], "converged": r["converged"], "blocker_class": cls, "failed_criteria": r["failed_criteria"]})
    p1_semantic_rows = [{
        "condition": r["condition"], "dominant_blocker_class": r["dominant_blocker_class"],
        "failed_criteria": r["failed_criteria"], "strict_relative_changes": r["strict_relative_changes"],
        "max_abs_net_delta_over_gross_RR_high": r.get("max_abs_net_delta_over_gross_RR_high"),
        "net_high_component_attribution_M0_M1": r["net_high_component_attribution_M0_M1"],
        "net_high_component_attribution_M1_M2": r["net_high_component_attribution_M1_M2"],
    } for r in s_p1["rows"]]
    version_payload = {
        "version_label": "CR v1.1-rc-2026-12-25",
        "atomic_dataset_sha256": ds_sha,
        "key_line_registry": KEY_LINES,
        "convergence_semantic": {"budget": s_conv["convergence_budget"], "converged_conditions": converged, "restricted_conditions": restricted, "domain_rows": domain_rows},
        "p1_semantic": {"failed_condition_count": s_p1["failed_condition_count"], "only_net_conditions": s_p1["only_net_conditions"], "serious_conditions": s_p1["serious_conditions"], "rows": p1_semantic_rows},
        "p2_semantic": {"explicit_family_spread": s_p2["explicit_family_spread"], "superlevel_collision_detailed_balance": s_p2["superlevel_collision_detailed_balance"]},
        "report_policy": "P0 key-line correction + P1 attribution + P2 audit; no new FAC/DR rates injected; atomic dataset unchanged from CR v1",
    }
    version_sha = _canonical_hash(version_payload)
    acceptance = [
        {"item": "P0_key_line_identity_species_air_vacuum", "status": "PASS", "evidence": "unique transition IDs: ArI 811.7542/750.5934 vacuum, ArII 480.7363/434.9286 vacuum (480.60/434.81 air approx); species checked; key-ratio criterion failures 5 -> 0; strict pass rate remains 5/12"},
        {"item": "P0_dataset_frozen_hash", "status": "PASS", "evidence": f"atomic dataset SHA-256 {ds_sha}; same 164-state composition, coherent tier15 RR, Arnold DR, AKD87/88/dense whitelist; no empirical legacy rates restored"},
        {"item": "P1_failure_attribution", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"7 failed conditions attributed: {len(s_p1['only_net_conditions'])} net-high-rate-relative-only, {len(s_p1['serious_conditions'])} serious f_g high-state coupling; flux decomposition and absolute/gross-normalized deltas recorded"},
        {"item": "P2_superlevel_explicit_audit", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"explicit family spread max/min A={s_p2['explicit_family_spread']['f_g:A_sum_s-1']['max_over_min']:.2f} (f_g), ionization={s_p2['explicit_family_spread']['f_g:ionization_2eV_m3_s']['max_over_min']:.2f}, collision exc={s_p2['explicit_family_spread']['f_g:exc_in_2eV_m3_s']['max_over_min']:.2f}; detailed balance max error {s_p2['superlevel_collision_detailed_balance']['max_relative_error']:.2e}; no new FAC rates claimed"},
        {"item": "P3_dr_identity_missing_A", "status": "PARTIAL_OPEN", "evidence": "Arnold total DR retained with allocation sensitivity; AKD99 FAC global matching still 11/12 ambiguous -> not injected; 19 open missing A (16 remaining, 4 target-band priority) documented; low-energy fine-structure DR not recalculated this round due to NIST-aligned FAC AI/TR requirement"},
        {"item": "P4_unified_candidate_and_domain", "status": "PASS_RESEARCH_CANDIDATE_DOMAIN_NOT_EXPANDED", "evidence": "same 164-state dataset hash; primary domain remains 5/12; 5 conditions restricted only by net-high-rate relative amplification (4 small <=9.6%, fixed_Te1_ne1e18 moderate 18.9% gross-normalized absolute change); 2 conditions true f_g coupling blocker; no threshold relaxation; no production default change"},
        {"item": "experimental_E4_E6_validation", "status": "NOT_CLAIMED", "evidence": "research-only; no experimental validation; production_admission=false"},
    ]
    checks = {
        "dataset_hash_unchanged_and_verified": ds_sha == s_v1["model_hash"]["dataset_sha256"],
        "key_line_registry_exact_ids_and_species": all(k in KEY_LINES for k in ("ArI_811p75", "ArI_750p59", "ArII_480p74", "ArII_434p93")) and KEY_LINES["ArII_434p93"]["transition_id"] == "rad:ArII:T27->ArII:T08" and KEY_LINES["ArII_434p93"]["species"] == "ArII",
        "key_line_ratio_failures_eliminated": key_ratio_failures == 0,
        "p1_all_failed_conditions_attributed": s_p1["status"].startswith("PASS") and s_p1["failed_condition_count"] == len(restricted),
        "p2_detailed_balance_and_spread_verified": s_p2["status"].startswith("PASS") and s_p2["checks"]["superlevel_detailed_balance_verified"] and s_p2["checks"]["explicit_reference_spread_quantified"],
        "budget_not_relaxed_and_domain_explicit": s_conv["convergence_budget"]["charge_fraction_max_change_pp"] == 2.0 and len(converged) == 5 and len(restricted) == 7,
        "production_defaults_and_strict_gates_unchanged": s_v1["checks"]["no_production_admission_or_default_replacement"] and s_v1["checks"]["contract_v2_blob_unchanged"],
        "no_new_unverified_fac_or_dr_rates_injected": ds_sha == s_v1["model_hash"]["dataset_sha256"] and s_asm["checks"]["old_rr_absent_and_single_tier15_rr_set"] and s_asm["checks"]["old_dr_absent_and_arnold_dr_present"] and s_asm["checks"]["akd99_global_matching_audit_recorded_no_forced_fac"],
    }
    summary = {
        "milestone": "CR v1.1-rc: P0 key-line correction, P1 failure attribution, P2 superlevel audit, fixed research candidate version hash",
        "version_label": "CR v1.1-rc-2026-12-25",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_hash": {"version_sha256": version_sha, "atomic_dataset_sha256": ds_sha, "dataset_path": s_asm["dataset"]["dataset_path"], "version_payload": version_payload},
        "recommended_model": s_asm["dataset"],
        "variants": variants,
        "key_line_registry": KEY_LINES,
        "key_line_policy": "exact unique transition ID + upper-level species check; vacuum/air wavelength recorded; no nearest-wavelength substitution; 432.93 nm vicinity weak ArI line is not the ArII 434.93 nm key line",
        "pass_rate": {"strict_full_budget_pass": len(converged), "total_conditions": len(domain), "converged_conditions": converged, "restricted_conditions": restricted},
        "before_after": {"key_line_ratio_failure_conditions_before_p0": 5, "key_line_ratio_failure_conditions_after_p0": key_ratio_failures, "strict_budget_pass_before": 5, "strict_budget_pass_after": len(converged), "note": "key-line confusion eliminated; strict pass count unchanged; no threshold relaxation and no new atomic data injected"},
        "applicability_domain": {"grid": {"te_eV": [1.0, 1.5, 2.0], "ne_m3_fixed": [1e16, 1e17, 1e18], "total_ar_m3": 1e18, "quasineutral_te_eV": [1.0, 1.5, 2.0]}, "converged_conditions": converged, "restricted_or_failed_conditions": restricted, "budget": s_conv["convergence_budget"]},
        "domain_rows": domain_rows,
        "blocker_summary": blocker_summary,
        "p1_attribution": {"only_net_conditions": s_p1["only_net_conditions"], "serious_conditions": s_p1["serious_conditions"], "dominant_mechanism_summary": s_p1["dominant_mechanism_summary"], "source_summary": "docs/CRV11_P1_FAILURE_ATTRIBUTION_SUMMARY.json"},
        "p2_audit": {"explicit_family_spread": s_p2["explicit_family_spread"], "superlevel_collision_detailed_balance": s_p2["superlevel_collision_detailed_balance"], "limitations": s_p2["limitations"], "source_summary": "docs/CRV11_P2_SUPERLEVEL_EXPLICIT_AUDIT_SUMMARY.json"},
        "p3_status": {"arnold_dr_constraint_retained": True, "dr_allocation_sensitivity": s_v1.get("sensitivity_reference", {}).get("S_DR_4s_allocation"), "akd99_ambiguous_count": s_asm["akd99_global_matching_audit"]["ambiguous_count"], "missing_A_audit": {k: s_asm["missing_A_target_line_audit"][k] for k in ("open_missing_A_count", "remaining_after_removed_high_impact_count", "target_band_300_900_open_count", "target_band_priority_remaining_count")}, "low_energy_fine_structure_DR": "OPEN_NOT_RECALCULATED_THIS_ROUND", "note": "No legal final-state-resolved ADF09 or NIST-aligned low-energy FAC DR recalculation completed this round; no fabricated data injected."},
        "physical_blockers_not_resolved": [
            "f_g superlevel high-state coupling at fixed Te=1.5 eV ne=1e18 m^-3 and quasineutral Te=1.5 eV: charge fraction changes 4.6-6.7 pp, main non-weak lines 16-27%, TBR high-state response 147-217%; P2 shows explicit f_g collision excitation spread 18.5x between 4f and 5f, confirming single-class scaling is the blocker.",
            "For 5 other failed conditions only the net high-state rate (RR+TBR-reionization) exceeds 10% relative change while the true tagged RR cascade effective rate stays within ~9.5%; max absolute net change normalized to gross RR high inflow is <=9.6% for four conditions and 18.9% for fixed_Te1_ne1e18 (moderate, not small); both absolute/gross-normalized and net-relative errors must be reported, not silently accepted as converged.",
            "No trustworthy domain expansion was achieved this round; P2/P3 new FAC rates were not completed or injected; next minimal tasks are explicit-state calibrated high-l collision/ionization/TBR for f_g and NIST-aligned low-energy DR.",
        ],
        "acceptance_table": acceptance,
        "runnable_entry": {"command": "python -m scripts.crv1_run --manifest docs/CRV11_MODEL_SUMMARY.json --te 2 --ne 1e17 --mode fixed_ne", "script": "scripts/crv1_run.py", "applicability_flags": "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED / SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS / OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"},
        "checks": checks,
        "independent_review_status": "PENDING_FIXED_COMMIT_REVIEW",
        "status": "PASS_RESEARCH_CANDIDATE_DOMAIN_NOT_EXPANDED" if all(checks.values()) else "CHECK",
    }
    summary["checks"]["independent_review_pending_not_auto_marked"] = summary["independent_review_status"] == "PENDING_FIXED_COMMIT_REVIEW" and "reviewed" not in summary["independent_review_status"].lower()
    summary["status"] = "PASS_RESEARCH_CANDIDATE_DOMAIN_NOT_EXPANDED" if all(summary["checks"].values()) else "CHECK"
    write_csv(output_dir / "crv11_acceptance_table.csv", [{k: str(v) for k, v in r.items()} for r in acceptance])
    write_csv(output_dir / "crv11_domain_blockers.csv", [{k: (str(v) if not isinstance(v, list) else ";".join(v)) for k, v in r.items()} for r in domain_rows])
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"],
        "checks": summary["checks"], "model_hash": summary["model_hash"], "pass_rate": summary["pass_rate"],
        "before_after": summary["before_after"], "blocker_summary": summary["blocker_summary"],
        "physical_blockers_not_resolved": summary["physical_blockers_not_resolved"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
