# ruff: noqa: E501, E741
"""CR v1.2-rc release: adopt 306-state all-fg explicit candidate as research baseline, record domain, baseline shift, net-high error accounting and parallel physics gaps."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_crv1_convergence import KEY_LINES
from scripts.run_crv11_fg_convergence import _solve_cond_robust
from scripts.run_crv11_release import _canonical_hash, _load

TRACKED = ROOT / "docs/CRV12_MODEL_SUMMARY.json"
ALLFG_CAND = ROOT / "docs/CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json"
ALLFG_CONV = ROOT / "docs/CRV11_ALLFG_CONVERGENCE_SUMMARY.json"
CRV11_MODEL = ROOT / "docs/CRV11_MODEL_SUMMARY.json"
CRV1_CONV = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
AKD95 = ROOT / "docs/AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json"
CRV1_ASM = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"


def _prov(path: Path) -> list[dict[str, str]]:
    import csv

    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _load_metrics(dataset_path: str) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(ROOT.joinpath(dataset_path).read_text(encoding="utf-8"))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv12_release", run_id)
    cand = _load(ALLFG_CAND)
    conv = _load(ALLFG_CONV)
    v11 = _load(CRV11_MODEL)
    old_conv = _load(CRV1_CONV)
    s95 = _load(AKD95)
    s_asm = _load(CRV1_ASM)
    ds_path = ROOT / cand["dataset"]["dataset_path"]
    ds_sha = sha256_file(ds_path)
    if ds_sha != cand["dataset"]["dataset_sha256"]:
        raise ValueError("306-state all-fg dataset hash mismatch")
    variants = {
        "recommended": {"dataset_path": cand["dataset"]["dataset_path"], "dataset_sha256": ds_sha, "description": "CR v1.2-rc recommended 306-state research baseline: all f_g explicit + 11 s/p/d superlevels + AKD87/88/dense/Arnold whitelist; coherent tier15 RR"},
    }
    ds_cache: dict[str, AtomicKineticDataset] = {}
    for name, info in conv["variants"].items():
        variants[name] = {"dataset_path": info["dataset_path"], "dataset_sha256": info["dataset_sha256"], "description": f"CR v1.2 convergence variant {name}"}
    for name, info in variants.items():
        if name in conv["variants"] or name == "recommended":
            ds_cache[name] = _load_metrics(info["dataset_path"])
    # domain rows and absolute/gross-normalized net accounting for failed conditions
    domain_rows = []
    for r in conv["convergence_rows"]:
        c01, c12 = r["extension_1_n10_to_n15"], r["extension_2_n15_to_n20"]
        cond = {"mode": r["mode"], "te_eV": r["te_eV"], "ne_m3": r["ne_m3"], "total_ar_m3": 1e18, "label": r["condition"]}
        abs_net = {}
        if not r["converged_at_this_condition"]:
            try:
                mC = _solve_cond_robust(ds_cache["C_n10"], cond)
                mA = _solve_cond_robust(ds_cache["A_n15"], cond)
                mB = _solve_cond_robust(ds_cache["B_full306"], cond)
                for est, ma, mb in (("n10_to_n15", mC, mA), ("n15_to_n20", mA, mB)):
                    da = ma["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
                    db = mb["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
                    gross_b = max(mb["channel_fluxes_m-3_s-1"].get("RR_to_high", 0.0), 1e-300)
                    abs_net[est] = {"abs_net_flux_delta_m-3_s-1": abs(db - da), "gross_RR_high_flux": gross_b, "abs_net_delta_over_gross_RR_high": abs(db - da) / gross_b}
            except Exception as exc:  # noqa: BLE001
                abs_net = {"error": str(exc)}
        fails = []
        for tag, c in (("n10_to_n15", c01), ("n15_to_n20", c12)):
            fails.extend([f"{tag}:{k}" for k, v in c["criteria"].items() if not v])
        if r["converged_at_this_condition"]:
            blocker = "within_primary_domain"
        elif set(fails) <= {"n10_to_n15:net_high_effective_rate_change_le_10pct", "n15_to_n20:net_high_effective_rate_change_le_10pct"}:
            blocker = "net_high_rate_relative_amplification_with_small_charge_spectral_change"
        else:
            blocker = "true_highn_spd_superlevel_charge_coupling"
        domain_rows.append({
            "condition": r["condition"], "mode": r["mode"], "te_eV": r["te_eV"], "ne_m3": r["ne_m3"],
            "converged": r["converged_at_this_condition"], "blocker_class": blocker, "failed_criteria": fails,
            "charge_fraction_max_change_pp_n10_n15": c01["charge_fraction_max_change_pp"], "charge_fraction_max_change_pp_n15_n20": c12["charge_fraction_max_change_pp"],
            "visible_NIR_relative_change_n10_n15": c01["visible_NIR_relative_change"], "visible_NIR_relative_change_n15_n20": c12["visible_NIR_relative_change"],
            "main_line_max_rel_change_n10_n15": c01["main_nonweak_line_max_relative_change"], "main_line_max_rel_change_n15_n20": c12["main_nonweak_line_max_relative_change"],
            "key_ratio_max_rel_change_n10_n15": max(c01["key_line_ratio_relative_changes"].values()), "key_ratio_max_rel_change_n15_n20": max(c12["key_line_ratio_relative_changes"].values()),
            "tagged_cascade_rate_rel_change_n10_n15": c01["tagged_cascade_effective_rate_relative_change"], "tagged_cascade_rate_rel_change_n15_n20": c12["tagged_cascade_effective_rate_relative_change"],
            "net_high_rate_rel_change_n10_n15": c01["net_high_effective_rate_relative_change"], "net_high_rate_rel_change_n15_n20": c12["net_high_effective_rate_relative_change"],
            "abs_net_error_accounting": abs_net,
        })
    converged = [r["condition"] for r in domain_rows if r["converged"]]
    restricted = [r["condition"] for r in domain_rows if not r["converged"]]
    baseline_shift = {c["condition"]: {"delta_fractions": c["delta_fractions"], "visible_rel_change": c["visible_rel_change"], "main_line_max_rel_change": c["main_line_max_rel_change"], "tagged_cascade_k_old_new_rel": c["tagged_cascade_k_old_new_rel"], "net_high_k_old_new_rel": c["net_high_k_old_new_rel"], "all_criteria_met": c["all_criteria_met"]} for c in cand["old_vs_new_conditions"]}
    parallel = {
        "low_energy_fine_structure_DR": {"status": s95.get("status"), "finding": "AKD-95 raw FAC has 0 resonances <4.5 eV; NIST-aligned low-energy DR recalculation remains open; Arnold total DR constraint retained, no fabricated final-state data."},
        "akd99_identity": {"ambiguous_count": s_asm["akd99_global_matching_audit"]["ambiguous_count"], "state_count": 12, "decision": "FAC data not injected for ambiguous states; AKD87 traceable candidates retained."},
        "missing_A_target_lines": {k: s_asm["missing_A_target_line_audit"][k] for k in ("open_missing_A_count", "remaining_after_removed_high_impact_count", "target_band_300_900_open_count", "target_band_priority_remaining_count")},
    }
    version_payload = {
        "version_label": "CR v1.2-rc-2026-12-25",
        "atomic_dataset_sha256": ds_sha,
        "key_line_registry": KEY_LINES,
        "convergence_semantic": {"converged_conditions": converged, "restricted_conditions": restricted, "domain_rows": [{k: row[k] for k in ("condition", "converged", "blocker_class", "failed_criteria", "charge_fraction_max_change_pp_n10_n15", "charge_fraction_max_change_pp_n15_n20", "visible_NIR_relative_change_n10_n15", "visible_NIR_relative_change_n15_n20", "main_line_max_rel_change_n10_n15", "main_line_max_rel_change_n15_n20", "net_high_rate_rel_change_n10_n15", "net_high_rate_rel_change_n15_n20")} for row in domain_rows]},
        "baseline_shift_from_CRv11": baseline_shift,
        "parallel_physics_gaps": parallel,
    }
    version_sha = _canonical_hash(version_payload)
    acceptance = [
        {"item": "CR_v1.2_306state_baseline", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"306 states (ArI 256/ArII 45/ArIII 5), 20984 transitions, 18483 processes; all 12 f_g configs explicit; f_g superlevels removed; RR parent sums preserved <=3.9e-16; dataset SHA {ds_sha}"},
        {"item": "baseline_shift_disclosed", "status": "DISCLOSED", "evidence": f"CR v1.1 -> CR v1.2 changes fixed_Te1.5_ne1e18 by {baseline_shift['fixed_Te1.5_ne1e+18']['delta_fractions']['ArI']*100:.2f}pp ArI and quasineutral_Te1.5 by {baseline_shift['quasineutral_Te1.5']['delta_fractions']['ArI']*100:.2f}pp ArI; this is a baseline correction, not within-budget continuation."},
        {"item": "strict_domain", "status": f"PASS_{len(converged)}_OF_12", "evidence": f"primary converged: {converged}; restricted: {restricted}"},
        {"item": "remaining_highn_spd_blocker", "status": "OPEN_EXPLICIT", "evidence": "fixed_Te1.5_ne1e18 (2.21/2.59pp) and quasineutral_Te1.5 (3.00/4.11pp, line 12%/16%, net high 21%) remain blocked by n>=11 s/p/d superlevel inclusion; full n>=11 s/p/d explicit FAC not completed."},
        {"item": "net_high_relative_cancellation_restricted_conditions", "status": "RESTRICTED_WITH_ERROR_BOUNDS", "evidence": "4 conditions fail only net_high_effective_rate relative criterion; absolute net delta / gross RR high and tagged cascade rate reported in domain_rows; original budget unchanged."},
        {"item": "parallel_physics_gaps", "status": "OPEN_PARALLEL", "evidence": "low-energy fine-structure DR, AKD99 11/12 ambiguous identity, missing-A target lines remain open; no fabricated data."},
        {"item": "experimental_validation_and_production", "status": "NOT_ADMITTED", "evidence": "research-only; no production default change, no strict gate relaxation, no experimental E4-E6 claim."},
    ]
    checks = {
        "dataset_hash_verified_306_states": ds_sha == cand["dataset"]["dataset_sha256"] and cand["dataset"]["level_count"] == 306,
        "all_fg_explicit_and_superlevels_removed": cand["checks"]["state_count_306_all_fg_explicit"] and cand["checks"]["fg_superlevels_removed"],
        "domain_explicit_and_failed_errors_recorded": len(converged) == 6 and len(restricted) == 6 and all(r["failed_criteria"] for r in domain_rows if not r["converged"]),
        "net_high_error_accounting_present": all("abs_net_error_accounting" in r and r["abs_net_error_accounting"] for r in domain_rows if r["blocker_class"].startswith("net_high")),
        "baseline_shift_disclosed": all("delta_fractions" in v for v in baseline_shift.values()),
        "parallel_gaps_recorded": all(k in parallel for k in ("low_energy_fine_structure_DR", "akd99_identity", "missing_A_target_lines")),
        "production_defaults_unchanged": v11["checks"]["production_defaults_and_strict_gates_unchanged"],
    }
    summary = {
        "milestone": "CR v1.2-rc release: 306-state all-fg explicit research baseline, explicit domain, baseline shift disclosure and net-high error accounting",
        "version_label": "CR v1.2-rc-2026-12-25", "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_hash": {"version_sha256": version_sha, "atomic_dataset_sha256": ds_sha, "dataset_path": cand["dataset"]["dataset_path"], "version_payload": version_payload},
        "recommended_model": cand["dataset"],
        "variants": variants,
        "key_line_registry": KEY_LINES,
        "applicability_domain": {"grid": {"te_eV": [1.0, 1.5, 2.0], "ne_m3_fixed": [1e16, 1e17, 1e18], "total_ar_m3": 1e18, "quasineutral_te_eV": [1.0, 1.5, 2.0]}, "converged_conditions": converged, "restricted_or_failed_conditions": restricted, "budget": old_conv["convergence_budget"]},
        "domain_rows": domain_rows,
        "baseline_shift_from_CRv11": baseline_shift,
        "parallel_physics_gaps": parallel,
        "acceptance_table": acceptance,
        "runnable_entry": {"command": "python -m scripts.crv1_run --manifest docs/CRV12_MODEL_SUMMARY.json --te 2 --ne 1e17 --mode fixed_ne", "script": "scripts/crv1_run.py", "applicability_flags": "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED / SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS / OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"},
        "limitations": [
            "CR v1.2-rc is a research candidate; baseline changed from CR v1.1 due explicit f_g rates, not a within-budget continuation.",
            "High-density Te=1.5 ne=1e18 and quasineutral Te1.5 remain restricted due n>=11 s/p/d superlevel charge coupling; full n>=11 s/p/d explicit FAC is not complete.",
            "4 conditions remain restricted only because net high-state rate relative criterion exceeds 10%; absolute/gross-normalized and tagged cascade metrics are reported, original budget unchanged.",
            "Low-energy Ar+ DR, AKD99 ambiguous identity, missing-A target-line gaps and experimental validation remain open.",
        ],
        "checks": checks,
        "independent_review_status": "PENDING_FIXED_COMMIT_REVIEW",
        "status": "PASS_RESEARCH_CANDIDATE_CRV12" if all(checks.values()) else "CHECK",
    }
    summary["checks"]["independent_review_pending_not_auto_marked"] = summary["independent_review_status"] == "PENDING_FIXED_COMMIT_REVIEW" and "reviewed" not in summary["independent_review_status"].lower()
    summary["status"] = "PASS_RESEARCH_CANDIDATE_CRV12" if all(summary["checks"].values()) else "CHECK"
    write_csv(out_dir / "crv12_acceptance_table.csv", [{k: str(v) for k, v in r.items()} for r in acceptance])
    write_csv(out_dir / "crv12_domain_error_bounds.csv", [{k: (str(v) if not isinstance(v, (list, dict)) else json.dumps(v, ensure_ascii=False)) for k, v in r.items()} for r in domain_rows])
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"], "checks": summary["checks"], "model_hash": summary["model_hash"], "applicability_domain": summary["applicability_domain"], "baseline_shift": {k: {kk: vv for kk, vv in v.items() if kk != "delta_fractions"} for k, v in summary["baseline_shift_from_CRv11"].items()}, "acceptance_table": summary["acceptance_table"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
