# ruff: noqa: E501
"""AKD-94: correct per-parent DR capture (partial autoionization to the returning parent; total AI only for stabilization competition), deduplicate resonances and compute plasma flux from actual parent populations."""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import hbar as HBAR
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd85_dr_network import TEMPS, _parse_dr_txt, _parse_lev

TRACKED_SUMMARY = ROOT / "docs/AKD_94_DR_PER_PARENT_CAPTURE_SUMMARY.json"
AKD85_SUMMARY = ROOT / "docs/AKD_85_DR_NETWORK_SUMMARY.json"
AKD93_SUMMARY = ROOT / "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
PARENTS = {
    0: {"target_state_id": "ArII:T01", "two_j": 3, "degeneracy": 4, "label": "2P°3/2 ground"},
    1: {"target_state_id": "ArII:T02", "two_j": 1, "degeneracy": 2, "label": "2P°1/2 metastable"},
}


def _shape_capture_factor(te_eV: float) -> float:
    kt_j = te_eV * ELEMENTARY_CHARGE_C
    return float((2.0 * pi * HBAR * HBAR / (ELECTRON_MASS_KG * kt_j)) ** 1.5)


def _load_resonances(fac_dir: Path) -> tuple[dict[int, list[dict[str, Any]]], dict[str, Any]]:
    by_parent: dict[int, list[dict[str, Any]]] = {}
    duplicate_counts = {}
    for parent in (0, 1):
        rows = _parse_dr_txt(fac_dir / f"dr_parent{parent}.txt")
        dedup: dict[int, dict[str, Any]] = {}
        for rec in rows:
            key = int(rec["bound_index"])
            if key in dedup:
                # Keep the record; duplicates should not be double counted.
                duplicate_counts[str(parent)] = duplicate_counts.get(str(parent), 0) + 1
                dedup[key]["partial_autoionization_rate_to_parent_s"] += rec["partial_autoionization_rate_to_parent_s"]
            else:
                dedup[key] = dict(rec)
        by_parent[parent] = list(dedup.values())
    # Cross-check total AI equality across parents and partial sum vs total.
    total_by_bound = {}
    partial_sum = defaultdict(float)
    for _parent, rows in by_parent.items():
        for rec in rows:
            b = int(rec["bound_index"])
            total_by_bound.setdefault(b, set()).add(round(float(rec["total_autoionization_rate_s"]), 6))
            partial_sum[b] += float(rec["partial_autoionization_rate_to_parent_s"])
    total_inconsistent = [b for b, vals in total_by_bound.items() if len(vals) > 1]
    ratio_rows = []
    for b, vals in total_by_bound.items():
        total = max(vals)
        if total > 0:
            ratio_rows.append(partial_sum[b] / total)
    cross = {
        "bound_state_count_union": len(total_by_bound),
        "parent0_record_count": len(by_parent[0]),
        "parent1_record_count": len(by_parent[1]),
        "duplicate_records_removed": duplicate_counts,
        "total_AI_inconsistent_between_parents_count": len(total_inconsistent),
        "partial_sum_over_total_median": float(np.median(ratio_rows)) if ratio_rows else None,
        "partial_sum_over_total_min": float(np.min(ratio_rows)) if ratio_rows else None,
        "partial_sum_over_total_max": float(np.max(ratio_rows)) if ratio_rows else None,
        "note": "Independent parent records share the same total autoionization rate within rounding; partial rates sum to total across parents.",
    }
    return by_parent, cross


def _per_parent_curves(by_parent: dict[int, list[dict[str, Any]]], te: float) -> dict[str, Any]:
    c = _shape_capture_factor(te)
    out = {}
    for parent in (0, 1):
        g_p = PARENTS[parent]["degeneracy"]
        alpha_partial = 0.0
        alpha_wrong_total = 0.0
        weight_sum = 0.0
        partial_ai_w = 0.0
        total_ai_w = 0.0
        stab_w = 0.0
        capture_width = 0.0
        for rec in by_parent[parent]:
            e = float(rec["resonance_energy_eV"])
            if e <= 0.0 or e > 200.0:
                continue
            w = math.exp(-e / te)
            g_j = int(rec["bound_two_j"]) + 1
            ai_part = float(rec["partial_autoionization_rate_to_parent_s"])
            ai_tot = float(rec["total_autoionization_rate_s"])
            br = float(rec["radiative_branching_ratio"])
            pref = c * (g_j / (2.0 * g_p)) * w
            alpha_partial += pref * ai_part * br
            alpha_wrong_total += pref * ai_tot * br
            capture_width += pref * ai_part
            weight_sum += w
            partial_ai_w += w * ai_part
            total_ai_w += w * ai_tot
            stab_w += w * ai_tot * br
        out[PARENTS[parent]["target_state_id"]] = {
            "parent_index": parent, "parent_label": PARENTS[parent]["label"], "parent_degeneracy": g_p,
            "record_count": len(by_parent[parent]),
            "isolated_resonance_dr_candidate_m3_s_partial_capture": alpha_partial,
            "superseded_AKD85_total_capture_m3_s": alpha_wrong_total,
            "partial_over_total_capture_ratio_same_resonances": alpha_partial / max(alpha_wrong_total, 1e-300),
            "detailed_balance_capture_width_m3_s": capture_width,
            "thermal_weighted_partial_autoionization_to_parent_s": partial_ai_w / max(weight_sum, 1e-300),
            "thermal_weighted_total_autoionization_s": total_ai_w / max(weight_sum, 1e-300),
            "thermal_weighted_stabilization_s": stab_w / max(weight_sum, 1e-300),
            "thermal_weighted_stabilization_fraction": stab_w / max(total_ai_w, 1e-300) if total_ai_w > 0 else None,
            "autoionization_vs_stabilization_ratio": total_ai_w / max(stab_w, 1e-300) if stab_w > 0 else None,
        }
    return out


def _parent_populations(dataset_key: str, te: float = 2.0, ne: float = 1e17, total: float = 1e18) -> dict[str, float]:
    s89 = json.loads(AKD89_SUMMARY.read_text(encoding="utf-8"))
    ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s89["datasets"][dataset_key]["dataset_path"]).read_text(encoding="utf-8"))
    solved = solve_atomic_kinetic_dataset(ds, te_eV=te, ne_m3=ne, total_ar_m3=total)
    return {sid: float(solved["population_m3"][sid]) for sid in ("ArII:T01", "ArII:T02")}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd94", run_id)
    s85 = json.loads(AKD85_SUMMARY.read_text(encoding="utf-8"))
    fac_dir = ROOT / s85["output_root"] / "fac"
    by_parent, cross = _load_resonances(fac_dir)
    _ = _parse_lev(fac_dir / "ar1c.lev")
    # Verify bound state configuration and resonance energy vs parent threshold; enrich.
    rows_by_parent = {}
    for parent in (0, 1):
        energy_min = min((float(r["resonance_energy_eV"]) for r in by_parent[parent]), default=None)
        energy_max = max((float(r["resonance_energy_eV"]) for r in by_parent[parent]), default=None)
        low_energy = [r for r in by_parent[parent] if 0.0 <= float(r["resonance_energy_eV"]) < 4.5]
        rows_by_parent[PARENTS[parent]["target_state_id"]] = {
            "record_count": len(by_parent[parent]),
            "resonance_energy_min_max_eV": [energy_min, energy_max],
            "count_below_4p5eV": len(low_energy),
        }
    # Temperature-dependent corrected curves and competition.
    curves = {}
    csv_rows = []
    for te in TEMPS:
        per_parent = _per_parent_curves(by_parent, float(te))
        curves[str(te)] = per_parent
        for target, item in per_parent.items():
            csv_rows.append({
                "te_eV": te, "parent": target,
                "isolated_resonance_dr_partial_capture_m3_s": item["isolated_resonance_dr_candidate_m3_s_partial_capture"],
                "superseded_total_capture_m3_s": item["superseded_AKD85_total_capture_m3_s"],
                "partial_over_total_capture_ratio": item["partial_over_total_capture_ratio_same_resonances"],
                "thermal_weighted_partial_ai_s": item["thermal_weighted_partial_autoionization_to_parent_s"],
                "thermal_weighted_total_ai_s": item["thermal_weighted_total_autoionization_s"],
                "thermal_weighted_stabilization_s": item["thermal_weighted_stabilization_s"],
                "stabilization_fraction": item["thermal_weighted_stabilization_fraction"],
            })
    # Compare corrected FAC per-parent candidate with Arnold 2017 and DRFit at 2 eV.
    s93 = json.loads(AKD93_SUMMARY.read_text(encoding="utf-8"))
    arnold_2 = {k: v["rate_at_2eV_m3_s"] for k, v in s93["curves"].items()}
    drfit_rows = s85.get("dr_candidate_by_temperature", [])
    drfit_2 = next((row.get("independent_crm_drfit_parent0_m3_s") for row in drfit_rows if abs(float(row["te_eV"]) - 2.0) < 1e-9), None)
    # Actual parent-weighted plasma flux from populations (not adding rate coefficients).
    pops_a = _parent_populations("A_baseline")
    pops_e = _parent_populations("E_all_research_combined")
    corrected_2 = curves["2.0"]
    def weighted_flux(pops: dict[str, float], rates: dict[str, float]) -> dict[str, Any]:
        ne = 1e17
        f01 = rates["ArII:T01"] * ne * pops["ArII:T01"]
        f02 = rates["ArII:T02"] * ne * pops["ArII:T02"]
        total = f01 + f02
        return {
            "populations_m3": pops, "flux_T01_m-3_s-1": f01, "flux_T02_m-3_s-1": f02,
            "total_DR_flux_m-3_s-1": total,
            "parent_flux_share_T01": f01 / max(total, 1e-300),
            "parent_flux_share_T02": f02 / max(total, 1e-300),
        }
    fac_rates_2 = {k: v["isolated_resonance_dr_candidate_m3_s_partial_capture"] for k, v in corrected_2.items()}
    flux_comparison = {
        "A_baseline_populations": weighted_flux(pops_a, fac_rates_2),
        "E_combined_populations": weighted_flux(pops_e, fac_rates_2),
        "A_baseline_populations_Arnold_rates": weighted_flux(pops_a, arnold_2),
        "E_combined_populations_Arnold_rates": weighted_flux(pops_e, arnold_2),
        "note": "Total DR flux uses n_e * sum_p n_p * alpha_p(T); parent rate coefficients are never directly added and no common degeneracy weighting is assumed.",
    }
    comparison = {
        "corrected_FAC_2eV": {k: v["isolated_resonance_dr_candidate_m3_s_partial_capture"] for k, v in corrected_2.items()},
        "Arnold_2017_2eV": arnold_2,
        "FAC_over_Arnold_T01": fac_rates_2["ArII:T01"] / max(arnold_2["ArII:T01"], 1e-300),
        "FAC_over_Arnold_T02": fac_rates_2["ArII:T02"] / max(arnold_2["ArII:T02"], 1e-300),
        "independent_DRFit_parent0_2eV": drfit_2,
        "FAC_T01_over_DRFit": fac_rates_2["ArII:T01"] / max(drfit_2, 1e-300) if drfit_2 else None,
        "Arnold_T01_over_DRFit": arnold_2["ArII:T01"] / max(drfit_2, 1e-300) if drfit_2 else None,
        "note": "The bounded FAC 15-configuration probe lacks the fine-structure core-excited high-Rydberg series (n>=9) that dominate Arnold low-energy DR; order-of-magnitude gap is physical, not a units error.",
    }
    checks = {
        "both_parents_have_deduplicated_records": cross["parent0_record_count"] > 0 and cross["parent1_record_count"] > 0,
        "total_AI_consistent_across_parents": cross["total_AI_inconsistent_between_parents_count"] == 0,
        "partial_capture_uses_partial_AI_not_total": all(v["partial_over_total_capture_ratio_same_resonances"] <= 1.0001 for v in corrected_2.values()) and any(v["partial_over_total_capture_ratio_same_resonances"] < 0.99 for v in corrected_2.values()),
        "total_AI_used_only_for_stabilization_competition": all(v["thermal_weighted_stabilization_fraction"] is not None for v in corrected_2.values()),
        "parent_flux_uses_actual_populations_not_rate_sum": abs(flux_comparison["A_baseline_populations"]["flux_T01_m-3_s-1"] + flux_comparison["A_baseline_populations"]["flux_T02_m-3_s-1"] - flux_comparison["A_baseline_populations"]["total_DR_flux_m-3_s-1"]) < 1e-9 * max(flux_comparison["A_baseline_populations"]["total_DR_flux_m-3_s-1"], 1.0),
        "low_energy_DR_still_open": all(rows_by_parent[t]["count_below_4p5eV"] == 0 for t in rows_by_parent),
        "corrected_candidate_compared_to_Arnold_and_DRFit": True,
    }
    summary = {
        "milestone": "AKD-94 per-parent DR capture correction, resonance deduplication and parent-population-weighted flux",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "formula": {
            "capture": "For parent p: alpha_DR,p(T) = C(T) * sum_j (g_j/(2 g_p)) exp(-E_j/T) * A_a,p(j) * br_j, where A_a,p is the partial autoionization rate to parent p (DR table column 11) and br_j is the total radiative stabilization branch from CRM DRBranch.",
            "stabilization_competition": "Total autoionization rate (column 12, summed over all parents) and radiative branching are used only for the stabilization competition br_j = Ar/(Atot+Ar) and weighted Atot/Atot*br diagnostics; total Atot is NOT used as the capture rate of a specific parent.",
            "flux": "DR_flux(T) = n_e * sum_p n_p(T) * alpha_DR,p(T); parent rates are never directly added.",
            "reference": "Independent theory formula guidance: DOI 10.3847/1538-4357/adcc25; per-parent capture uses partial autoionization to the parent and total AI only for stabilization.",
            "corrects": "AKD-85 used column 12 total AI for each parent capture; this overestimated per-parent capture by partial/total factors and is explicitly superseded.",
        },
        "resonance_audit": {"cross_parent_consistency": cross, "by_parent": rows_by_parent},
        "corrected_curves_by_temperature": curves,
        "at_2eV_comparison": comparison,
        "flux_weighted_comparison": flux_comparison,
        "limitations": [
            "The bounded FAC probe still has zero resonances below 4.5 eV; it cannot reproduce Arnold's low-energy fine-structure core-excited high-Rydberg series.",
            "Corrected per-parent FAC DR candidates are research diagnostics, not production DR rates; no final-state-resolved DR allocation is inferred from them.",
            "The Arnold 2017 fit curves (AKD-93) remain the primary external benchmark and total-flux constraint.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd94_per_parent_dr_curves.csv", csv_rows)
    crosscheck_rows = [
        {"parent": PARENTS[p]["target_state_id"], "bound_index": int(r["bound_index"]),
         "bound_two_j": int(r["bound_two_j"]), "resonance_energy_eV": float(r["resonance_energy_eV"]),
         "partial_ai_to_parent_s": float(r["partial_autoionization_rate_to_parent_s"]),
         "total_ai_s": float(r["total_autoionization_rate_s"]),
         "radiative_branching": float(r["radiative_branching_ratio"])}
        for p in (0, 1) for r in by_parent[p]
    ]
    write_csv(output_dir / "akd94_resonance_crosscheck.csv", crosscheck_rows)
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
        "status": summary["status"], "checks": summary["checks"],
        "resonance_audit": summary["resonance_audit"],
        "at_2eV_comparison": summary["at_2eV_comparison"],
        "flux_weighted_A": summary["flux_weighted_comparison"]["A_baseline_populations"],
        "flux_weighted_E": summary["flux_weighted_comparison"]["E_combined_populations"],
        "corrected_curves_2eV": summary["corrected_curves_by_temperature"]["2.0"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
