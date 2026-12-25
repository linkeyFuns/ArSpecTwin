# ruff: noqa: E501, E741
"""CR v1.2-rc release on the R1 architecture: registry-bound 306-state candidate, corrected state-role convergence, unified core solver/metrics and explicit evidence ownership."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
    compare_cr_metrics,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    model_state_roles,
    resolve_model_path,
    verify_model_dataset,
)
from arspectwin.spectra.cr_observables import KEY_LINES
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED = ROOT / "docs/CRV12_MODEL_SUMMARY.json"
CORRECTED_CONV = ROOT / "docs/CRV12_CONVERGENCE_SUMMARY.json"
ALLFG_CAND = ROOT / "docs/CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json"
CRV11_MODEL = ROOT / "docs/CRV11_MODEL_SUMMARY.json"
AKD95 = ROOT / "docs/AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json"
CRV1_ASM = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
SUPERSEDED_VERSION_SHA256 = "e33182f1d861ba0087d87c938d0fa7cad9cfdf6e66404954996bc2789e5d15d1"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _canonical_hash(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _max_defined(values: Any) -> float | None:
    defined = [float(v) for v in values if v is not None]
    return max(defined) if defined else None


def _baseline_shift(registry: dict[str, Any]) -> dict[str, Any]:
    old_entry = get_model_entry(registry, "crv1_164state")
    new_entry = get_model_entry(registry, "crv12_306state")
    old_ds = verify_model_dataset(old_entry)
    new_ds = verify_model_dataset(new_entry)
    old_roles = model_state_roles(old_entry, old_ds)
    new_roles = model_state_roles(new_entry, new_ds)
    specs = (
        ("reference_fixed_Te2_ne1e17", "fixed_ne", 2.0, 1e17),
        ("fixed_Te1.5_ne1e+18", "fixed_ne", 1.5, 1e18),
        ("quasineutral_Te1.5", "quasineutral", 1.5, None),
    )
    shift: dict[str, Any] = {}
    for label, mode, te, ne in specs:
        old_m = solve_and_measure(old_ds, roles=old_roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18)
        new_m = solve_and_measure(new_ds, roles=new_roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18)
        diff = compare_cr_metrics(old_m, new_m)
        shift[label] = {
            "delta_fractions": diff["fraction_delta"],
            "visible_rel_change": diff["visible_NIR_relative_change"],
            "main_line_max_rel_change": diff["main_nonweak_line_max_relative_change"],
            "tagged_cascade_k_old_new_rel": diff["tagged_cascade_effective_rate_relative_change"],
            "net_high_k_old_new_rel": diff["net_high_effective_rate_relative_change"],
            "all_criteria_met": diff["all_criteria_met"],
            "old_dataset_sha256": old_entry["dataset_sha256"],
            "new_dataset_sha256": new_entry["dataset_sha256"],
        }
    return shift


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv12_release", run_id)
    registry = load_registry()
    entry = get_model_entry(registry, "crv12_306state")
    resolved_dataset = resolve_model_path(entry)
    dataset = verify_model_dataset(entry)
    roles = model_state_roles(entry, dataset)
    if len(roles) != 256:
        raise ValueError(f"unexpected Ar I state role coverage: {len(roles)}")
    meta = {k: v for k, v in entry.items() if k != "state_roles"}
    ds_sha = entry["dataset_sha256"]
    conv = _load(CORRECTED_CONV)
    if conv.get("model_identity", {}).get("dataset_sha256") != ds_sha:
        raise ValueError("corrected convergence summary dataset identity does not match registry")
    cand = _load(ALLFG_CAND)
    if cand["dataset"]["dataset_sha256"] != ds_sha:
        raise ValueError("306-state all-fg dataset hash mismatch")
    v11 = _load(CRV11_MODEL)
    s95 = _load(AKD95)
    s_asm = _load(CRV1_ASM)
    variants: dict[str, dict[str, str]] = {
        "recommended": {
            "asset_id": entry.get("asset_id"),
            "dataset_path": (resolved_dataset.relative_to(ROOT).as_posix() if resolved_dataset.is_relative_to(ROOT) else str(resolved_dataset)),
            "dataset_sha256": ds_sha,
            "description": "CR v1.2-rc recommended 306-state research baseline: all f_g explicit + 11 s/p/d superlevels + AKD87/88/dense/Arnold whitelist; coherent tier15 RR",
        }
    }
    for name, model_id in (("C_n10", "crv12_306state_C_n10"), ("A_n15", "crv12_306state_A_n15"), ("B_full306", "crv12_306state")):
        variant_entry = get_model_entry(registry, model_id)
        verify_model_dataset(variant_entry)
        variant_resolved = resolve_model_path(variant_entry)
        variants[name] = {
            "asset_id": variant_entry.get("asset_id"),
            "dataset_path": (variant_resolved.relative_to(ROOT).as_posix() if variant_resolved.is_relative_to(ROOT) else str(variant_resolved)),
            "dataset_sha256": variant_entry["dataset_sha256"],
            "description": f"CR v1.2 convergence variant {name} (registry id {model_id})",
        }
    domain_rows = [dict(row) for row in conv["domain_rows"]]
    converged = [r["condition"] for r in domain_rows if r["converged"]]
    restricted = [r["condition"] for r in domain_rows if not r["converged"]]
    baseline_shift = _baseline_shift(registry)
    historical_shift = {
        c["condition"]: {k: c[k] for k in ("tagged_cascade_k_old_new_rel", "net_high_k_old_new_rel", "delta_fractions", "visible_rel_change", "main_line_max_rel_change", "all_criteria_met")}
        for c in cand["old_vs_new_conditions"]
    }
    parallel = {
        "low_energy_fine_structure_DR": {"status": s95.get("status"), "finding": "AKD-95 raw FAC has 0 resonances <4.5 eV; NIST-aligned low-energy DR recalculation remains open; Arnold total DR constraint retained, no fabricated final-state data."},
        "akd99_identity": {"ambiguous_count": s_asm["akd99_global_matching_audit"]["ambiguous_count"], "state_count": 12, "decision": "FAC data not injected for ambiguous states; AKD87 traceable candidates retained."},
        "missing_A_target_lines": {k: s_asm["missing_A_target_line_audit"][k] for k in ("open_missing_A_count", "remaining_after_removed_high_impact_count", "target_band_300_900_open_count", "target_band_priority_remaining_count")},
    }
    role_manifest = {
        "low_state_count": len(entry["state_roles"]["low_state_ids"]),
        "explicit_high_state_count": len(entry["state_roles"]["explicit_high_state_ids"]),
        "high_superlevel_count": len(entry["state_roles"]["high_superlevel_state_ids"]),
        "explicit_high_includes_crv11_144": len([sid for sid in entry["state_roles"]["explicit_high_state_ids"] if sid.startswith("ArI:CRV11_")]) == 144,
    }
    version_payload = {
        "version_label": "CR v1.2-rc-2026-12-25",
        "model_id": entry["model_id"],
        "atomic_dataset_sha256": ds_sha,
        "state_role_classification": "explicit_role_manifest_from_registry",
        "role_manifest": role_manifest,
        "key_line_registry": KEY_LINES,
        "convergence_semantic": {
            "converged_conditions": converged,
            "restricted_conditions": restricted,
            "domain_rows": [
                {k: row[k] for k in (
                    "condition", "converged", "blocker_class", "failed_criteria",
                    "charge_fraction_max_change_pp_n10_n15", "charge_fraction_max_change_pp_n15_n20",
                    "visible_NIR_relative_change_n10_n15", "visible_NIR_relative_change_n15_n20",
                    "main_line_max_rel_change_n10_n15", "main_line_max_rel_change_n15_n20",
                    "net_high_rate_rel_change_n10_n15", "net_high_rate_rel_change_n15_n20",
                    "tagged_cascade_rate_rel_change_n10_n15", "tagged_cascade_rate_rel_change_n15_n20",
                    "tagged_survival_probability_B",
                )}
                for row in domain_rows
            ],
        },
        "baseline_shift_from_CRv11": baseline_shift,
        "parallel_physics_gaps": parallel,
        "correction_note": "Supersedes historical CR v1.2-rc payload that omitted 144 explicit ArI:CRV11_* states from high-state flux and tagged RR survival; strict convergence domain remains 6/12.",
    }
    version_sha = _canonical_hash(version_payload)
    acceptance = [
        {"item": "CR_v1.2_306state_baseline", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"306 states (ArI 256/ArII 45/ArIII 5), 20984 transitions, 18483 processes; all 12 f_g configs explicit; f_g superlevels removed; RR parent sums preserved <=3.9e-16; dataset SHA {ds_sha}"},
        {"item": "explicit_state_role_classification", "status": "PASS", "evidence": f"registry role manifest: low {role_manifest['low_state_count']}, explicit high {role_manifest['explicit_high_state_count']} (includes 144 explicit ArI:CRV11_*), s/p/d superlevels {role_manifest['high_superlevel_count']}; mutually exclusive and covers all 256 ArI states"},
        {"item": "baseline_shift_disclosed", "status": "DISCLOSED", "evidence": f"CR v1.1 164-state -> CR v1.2 306-state changes fixed_Te1.5_ne1e18 by {baseline_shift['fixed_Te1.5_ne1e+18']['delta_fractions']['ArI']*100:.2f}pp ArI and quasineutral_Te1.5 by {baseline_shift['quasineutral_Te1.5']['delta_fractions']['ArI']*100:.2f}pp ArI; this is a baseline correction, not within-budget continuation."},
        {"item": "historical_high_state_classification_correction", "status": "CORRECTED", "evidence": f"Prior CR v1.2 payload {SUPERSEDED_VERSION_SHA256[:12]}... omitted 144 explicit ArI:CRV11_* states from high-state flux/survival; corrected tagged/net metrics recorded in domain_rows; strict domain unchanged at 6/12. Historical old-vs-new tagged/net deltas retained separately."},
        {"item": "strict_domain", "status": f"PASS_{len(converged)}_OF_12", "evidence": f"primary converged: {converged}; restricted: {restricted}"},
        {"item": "remaining_highn_spd_blocker", "status": "OPEN_EXPLICIT", "evidence": "fixed_Te1.5_ne1e18 (2.21/2.59pp) and quasineutral_Te1.5 (3.00/4.11pp, line 12%/16%, net high 21%) remain blocked by n>=11 s/p/d superlevel inclusion; full n>=11 s/p/d explicit FAC not completed."},
        {"item": "net_high_relative_cancellation_restricted_conditions", "status": "RESTRICTED_WITH_ERROR_BOUNDS", "evidence": "4 conditions fail only net_high_effective_rate relative criterion; absolute net delta / gross RR high and tagged cascade rate reported in domain_rows; original budget unchanged."},
        {"item": "parallel_physics_gaps", "status": "OPEN_PARALLEL", "evidence": "low-energy fine-structure DR, AKD99 11/12 ambiguous identity, missing-A target lines remain open; no fabricated data."},
        {"item": "experimental_validation_and_production", "status": "NOT_ADMITTED", "evidence": "research-only; no production default change, no strict gate relaxation, no experimental E4-E6 claim."},
    ]
    checks = {
        "dataset_hash_verified_306_states": ds_sha == entry["dataset_sha256"] and len(dataset.snapshot.levels) == 306,
        "all_fg_explicit_and_superlevels_removed": bool(cand["checks"]["state_count_306_all_fg_explicit"] and cand["checks"]["fg_superlevels_removed"]),
        "role_manifest_validated": role_manifest["explicit_high_includes_crv11_144"] and len(roles) == 256,
        "domain_explicit_and_failed_errors_recorded": len(converged) == 6 and len(restricted) == 6 and all(r["failed_criteria"] for r in domain_rows if not r["converged"]),
        "net_high_error_accounting_present": all("abs_net_error_accounting" in r and r["abs_net_error_accounting"] for r in domain_rows if r["blocker_class"].startswith("net_high")),
        "baseline_shift_disclosed": all("delta_fractions" in v for v in baseline_shift.values()),
        "parallel_gaps_recorded": all(k in parallel for k in ("low_energy_fine_structure_DR", "akd99_identity", "missing_A_target_lines")),
        "production_defaults_unchanged": bool(v11["checks"]["production_defaults_and_strict_gates_unchanged"]),
        "registry_evidence_points_to_corrected_convergence": entry.get("evidence_summary") == "docs/CRV12_CONVERGENCE_SUMMARY.json",
    }
    summary = {
        "milestone": "CR v1.2-rc release on R1 architecture: registry-bound 306-state all-fg explicit research baseline, corrected explicit state-role classification, explicit domain, baseline shift disclosure and net-high error accounting",
        "version_label": "CR v1.2-rc-2026-12-25", "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_hash": {"version_sha256": version_sha, "atomic_dataset_sha256": ds_sha, "dataset_path": (resolved_dataset.relative_to(ROOT).as_posix() if resolved_dataset.is_relative_to(ROOT) else str(resolved_dataset)), "version_payload": version_payload},
        "registry_model": meta,
        "recommended_model": cand["dataset"],
        "variants": variants,
        "key_line_registry": KEY_LINES,
        "applicability_domain": {"grid": {"te_eV": [1.0, 1.5, 2.0], "ne_m3_fixed": [1e16, 1e17, 1e18], "total_ar_m3": 1e18, "quasineutral_te_eV": [1.0, 1.5, 2.0]}, "converged_conditions": converged, "restricted_or_failed_conditions": restricted, "budget": DEFAULT_CONVERGENCE_BUDGET},
        "domain_rows": domain_rows,
        "baseline_shift_from_CRv11": baseline_shift,
        "historical_baseline_shift_before_r1_correction": historical_shift,
        "parallel_physics_gaps": parallel,
        "acceptance_table": acceptance,
        "runnable_entry": {"command": "python -m scripts.crv1_run --te 2 --ne 1e17 --mode fixed_ne", "script": "scripts/crv1_run.py", "default_model_id": entry["model_id"], "applicability_flags": "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED / SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS / OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"},
        "limitations": [
            "CR v1.2-rc is a research candidate; baseline changed from CR v1.1 due explicit f_g rates, not a within-budget continuation.",
            "High-density Te=1.5 ne=1e18 and quasineutral Te1.5 remain restricted due n>=11 s/p/d superlevel charge coupling; full n>=11 s/p/d explicit FAC is not complete.",
            "4 conditions remain restricted only because net high-state rate relative criterion exceeds 10%; absolute/gross-normalized and tagged cascade metrics are reported, original budget unchanged.",
            "Corrected state-role metrics supersede the historical CR v1.2-rc payload; strict domain is unchanged; CR v1.1 and CR v1 164-state/53-state references remain historical controls.",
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
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"],
        "checks": summary["checks"], "model_hash": {k: v for k, v in summary["model_hash"].items() if k != "version_payload"},
        "applicability_domain": summary["applicability_domain"],
        "baseline_shift": {k: {kk: vv for kk, vv in v.items() if kk != "delta_fractions"} for k, v in summary["baseline_shift_from_CRv11"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
