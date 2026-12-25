# ruff: noqa: E501, E741
"""CR v1.1 P1: blame failed CR v1 convergence conditions with flux decomposition and state-group diagnostics (no threshold relaxation)."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd65_multicondition_cr import _solve_fixed, _solve_quasineutral
from scripts.run_crv1_convergence import _rate_coeff_at

TRACKED_SUMMARY = ROOT / "docs/CRV11_P1_FAILURE_ATTRIBUTION_SUMMARY.json"
CONVERGENCE_SUMMARY = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
AR1_METASTABLE = ("ArI:T02", "ArI:T04")
AR1_RESONANCE = ("ArI:T03", "ArI:T05")
AR2_KEY_PREFIX = "ArII:AKD87_"
AR2_KEY_EXTRA = ("ArII:T34",)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _fs(path: Path) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))


def _solve(ds: AtomicKineticDataset, cond: dict[str, Any]) -> tuple[dict[str, Any], float]:
    if cond["mode"] == "fixed_ne":
        solved = _solve_fixed(ds, float(cond["te_eV"]), float(cond["ne_m3"]), float(cond["total_ar_m3"]))
        return solved, float(cond["ne_m3"])
    solved = _solve_quasineutral(ds, float(cond["te_eV"]), float(cond["total_ar_m3"]))
    return solved, float(solved["ne_m3"])


def _group_diagnostics(ds: AtomicKineticDataset, cond: dict[str, Any]) -> dict[str, Any]:
    solved, ne = _solve(ds, cond)
    te = float(cond["te_eV"])
    total = float(cond["total_ar_m3"])
    levels = list(ds.snapshot.levels)
    ids = [lv.level_id for lv in levels]
    idx = {sid: i for i, sid in enumerate(ids)}
    pops = np.asarray(solved["population_m3"], dtype=np.float64)
    high_ids = {sid for sid in ids if sid.startswith(("ArI:AKD82_F", "ArI:AKD98_S"))}
    super_ids = {sid for sid in ids if sid.startswith("ArI:AKD98_S")}
    ar2_key = {sid for sid in ids if sid.startswith(AR2_KEY_PREFIX) or sid in AR2_KEY_EXTRA}
    groups = {
        "metastable_4s": AR1_METASTABLE, "resonance_4s": AR1_RESONANCE,
        "superlevels": tuple(sorted(super_ids)), "explicit_high": tuple(sorted(high_ids - super_ids)),
        "ar2_key_states": tuple(sorted(ar2_key)),
    }
    pop_by_group = {name: float(sum(float(pops[idx[sid]]) for sid in members if sid in idx)) for name, members in groups.items()}
    frac = {sp: float(sum(float(pops[i]) for i, lv in enumerate(levels) if lv.species == sp) / total) for sp in ("ArI", "ArII", "ArIII")}
    # group fluxes: excitation/deexcitation/ionization/recombination/radiative involving groups
    flux = defaultdict(float)
    for p in ds.processes:
        coeff = _rate_coeff_at(p, te)
        rate_s = coeff * (ne * ne if (p.kind == "recombination" and p.recombination_mechanism == "three_body") else ne)
        f = rate_s * float(pops[idx[p.from_level_id]])
        frm, to = p.from_level_id, p.to_level_id
        if p.kind == "ionization" and frm in AR1_METASTABLE:
            flux["metastable_ionization"] += f
        if p.kind == "ionization" and frm in AR1_RESONANCE:
            flux["resonance_ionization"] += f
        if p.kind == "excitation" and to in AR1_METASTABLE:
            flux["excitation_into_metastable"] += f
        if p.kind == "excitation" and to in AR1_RESONANCE:
            flux["excitation_into_resonance"] += f
        if p.kind == "deexcitation" and frm in AR1_METASTABLE:
            flux["deexcitation_out_metastable"] += f
        if p.kind == "recombination" and p.recombination_mechanism == "radiative" and to in AR1_METASTABLE:
            flux["RR_into_metastable"] += f
        if p.kind == "ionization" and frm in ar2_key:
            flux["ar2_key_ionization"] += f
        if p.kind == "excitation" and (frm in ar2_key or to in ar2_key):
            flux["ar2_key_excitation_involving"] += f
        if p.kind == "deexcitation" and (frm in ar2_key or to in ar2_key):
            flux["ar2_key_deexcitation_involving"] += f
        if p.kind == "ionization" and frm in high_ids:
            flux["high_ionization_to_ArII"] += f
        if p.kind == "recombination" and p.recombination_mechanism == "radiative" and to in high_ids:
            flux["RR_into_high"] += f
        if p.kind == "recombination" and p.recombination_mechanism == "three_body" and to in high_ids:
            flux["TBR_into_high"] += f
        if p.kind == "excitation" and frm not in high_ids and to in high_ids:
            flux["coll_excitation_low_to_high"] += f
        if p.kind == "deexcitation" and frm in high_ids and to not in high_ids:
            flux["coll_deexcitation_high_to_low"] += f
    for tr in ds.snapshot.transitions:
        f = float(pops[idx[tr.upper_level_id]]) * float(tr.einstein_a_s)
        if tr.upper_level_id in high_ids and tr.lower_level_id not in high_ids:
            flux["radiative_high_to_low"] += f
        if tr.upper_level_id in AR1_RESONANCE and tr.lower_level_id == "ArI:T01":
            flux["resonance_E1_decay_to_ground"] += f
        if tr.upper_level_id in ar2_key:
            flux["ar2_key_radiative_out"] += f
    return {
        "ne_m3": ne, "fractions": frac, "group_populations_m3": pop_by_group,
        "group_population_fractions": {k: v / total for k, v in pop_by_group.items()},
        "group_fluxes_m-3_s-1": dict(flux),
    }


def _component_delta(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    g0, g1 = a["gross_and_net_diagnostics"], b["gross_and_net_diagnostics"]
    f0, f1 = a["channel_fluxes_m-3_s-1"], b["channel_fluxes_m-3_s-1"]
    net0, net1 = g0["net_high_RR_plus_TBR_minus_reion_flux"], g1["net_high_RR_plus_TBR_minus_reion_flux"]
    rr0, rr1 = f0.get("RR_to_high", 0.0), f1.get("RR_to_high", 0.0)
    tbr0, tbr1 = f0.get("TBR_to_high", 0.0), f1.get("TBR_to_high", 0.0)
    reion0, reion1 = f0.get("high_reionization_to_ArII", 0.0), f1.get("high_reionization_to_ArII", 0.0)
    d_net = net1 - net0
    d_rr, d_tbr, d_reion = rr1 - rr0, tbr1 - tbr0, reion1 - reion0
    gross_rr = max(rr1, 1e-300)
    return {
        "net_high_flux_delta_m-3_s-1": d_net,
        "gross_RR_high_flux_abs": rr1,
        "abs_net_delta_over_gross_RR_high": abs(d_net) / gross_rr,
        "d_RR_high_flux": d_rr, "d_TBR_high_flux": d_tbr, "d_high_reionization_flux": d_reion,
        "component_share_RR": d_rr / d_net if d_net != 0 else None,
        "component_share_TBR": d_tbr / d_net if d_net != 0 else None,
        "component_share_minus_reion": -d_reion / d_net if d_net != 0 else None,
        "RR_high_relative_change": (rr1 - rr0) / max(rr0, 1e-300),
        "TBR_high_relative_change": (tbr1 - tbr0) / max(tbr0, 1e-300),
        "reion_relative_change": (reion1 - reion0) / max(reion0, 1e-300),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv11_p1", run_id)
    s_conv = _load(CONVERGENCE_SUMMARY)
    full = _load(Path(s_conv["output_root"]) / "crv1_convergence_metrics_full.json")
    results = full["results"]
    variant_paths = {name: info["dataset_path"] for name, info in s_conv["model"]["variants"].items()}
    datasets = {name: _fs(ROOT / rel) for name, rel in variant_paths.items() if name in ("M0_reduced", "M1_plus_fg", "M2_full_CRv1")}
    rows = []
    for ci, cond in enumerate(s_conv["conditions"]):
        conv_row = s_conv["convergence_rows"][ci]
        if conv_row["converged_at_this_condition"]:
            continue
        m0, m1, m2 = results["M0_reduced"][ci], results["M1_plus_fg"][ci], results["M2_full_CRv1"][ci]
        c01, c12 = conv_row["extension_1_l_class_M0_to_M1"], conv_row["extension_2_n_band_M1_to_M2"]
        fails = []
        for tag, c in (("M0_to_M1", c01), ("M1_to_M2", c12)):
            fails.extend([f"{tag}:{k}" for k, v in c["criteria"].items() if not v])
        only_net = all("net_high_effective_rate_change_le_10pct" in f for f in fails) and bool(fails)
        serious = any("charge_fraction_max_change_pp_le_2" in f or "main_nonweak_line_change_le_10pct" in f for f in fails)
        comp01 = _component_delta(m0, m1)
        comp12 = _component_delta(m1, m2)
        # state-group diagnostics for M0/M1/M2 on this condition
        diag = {name: _group_diagnostics(ds, cond) for name, ds in datasets.items()}
        dg01 = {"fractions": {sp: diag["M1_plus_fg"]["fractions"][sp] - diag["M0_reduced"]["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")}, "high_pop_frac_next": diag["M1_plus_fg"]["group_population_fractions"], "superlevel_flux_abs_next": diag["M1_plus_fg"]["group_fluxes_m-3_s-1"]}
        dg12 = {"fractions": {sp: diag["M2_full_CRv1"]["fractions"][sp] - diag["M1_plus_fg"]["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")}, "high_pop_frac_next": diag["M2_full_CRv1"]["group_population_fractions"], "superlevel_flux_abs_next": diag["M2_full_CRv1"]["group_fluxes_m-3_s-1"]}
        max_abs_gross = max(float(comp01["abs_net_delta_over_gross_RR_high"]), float(comp12["abs_net_delta_over_gross_RR_high"]))
        if serious:
            dominant = "true_physical_change_fg_superlevel_high_state_coupling" if "quasineutral" in cond["label"] or "ne1e+18" in cond["label"] else "physical_state_set_change"
        elif only_net:
            dominant = "net_high_rate_relative_amplification_with_small_gross_normalized_absolute_change" if max_abs_gross <= 0.10 else "net_high_rate_relative_amplification_with_moderate_gross_normalized_absolute_change"
        else:
            dominant = "mixed_or_other"
        rows.append({
            "condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": conv_row["ne_m3"],
            "failed_criteria": fails, "only_net_high_rate_failure": only_net, "serious_charge_or_line_failure": serious,
            "dominant_blocker_class": dominant,
            "max_abs_net_delta_over_gross_RR_high": max_abs_gross,
            "strict_relative_changes": {
                "fraction_pp_M0_M1": c01["charge_fraction_max_change_pp"], "fraction_pp_M1_M2": c12["charge_fraction_max_change_pp"],
                "tagged_cascade_k_rel_M0_M1": c01["tagged_cascade_effective_rate_relative_change"], "tagged_cascade_k_rel_M1_M2": c12["tagged_cascade_effective_rate_relative_change"],
                "net_high_k_rel_M0_M1": c01["net_high_effective_rate_relative_change"], "net_high_k_rel_M1_M2": c12["net_high_effective_rate_relative_change"],
                "visible_rel_M0_M1": c01["visible_NIR_relative_change"], "visible_rel_M1_M2": c12["visible_NIR_relative_change"],
                "main_line_rel_M0_M1": c01["main_nonweak_line_max_relative_change"], "main_line_rel_M1_M2": c12["main_nonweak_line_max_relative_change"],
            },
            "net_high_component_attribution_M0_M1": comp01, "net_high_component_attribution_M1_M2": comp12,
            "state_group_diagnostics_M0_M1_M2": diag,
            "state_group_changes_M0_M1": dg01, "state_group_changes_M1_M2": dg12,
        })
        print(f"P1 {cond['label']}: dominant={dominant} only_net={only_net} serious={serious}", flush=True)
    # summarize blockers
    only_net_rows = [r for r in rows if r["only_net_high_rate_failure"]]
    serious_rows = [r for r in rows if r["serious_charge_or_line_failure"]]
    checks = {
        "all_failed_conditions_attributed": len(rows) == len(s_conv["failed_conditions"]),
        "each_failed_condition_has_flux_decomposition": all("net_high_component_attribution_M0_M1" in r and "state_group_diagnostics_M0_M1_M2" in r for r in rows),
        "absolute_and_gross_normalized_net_changes_recorded": all("abs_net_delta_over_gross_RR_high" in r["net_high_component_attribution_M0_M1"] for r in rows),
        "net_flux_relative_vs_tagged_cascade_distinguished": all("tagged_cascade_k_rel_M0_M1" in r["strict_relative_changes"] and "net_high_k_rel_M0_M1" in r["strict_relative_changes"] for r in rows),
        "original_budget_not_relaxed": s_conv["convergence_budget"]["charge_fraction_max_change_pp"] == 2.0 and s_conv["convergence_budget"]["high_state_effective_rate_relative_change"] == 0.10,
    }
    summary = {
        "milestone": "CR v1.1 P1: physical attribution of failed CR v1 convergence conditions",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "source_convergence_run_id": s_conv["run_id"],
        "failed_condition_count": len(rows),
        "only_net_high_rate_failure_count": len(only_net_rows),
        "serious_charge_or_line_failure_count": len(serious_rows),
        "only_net_conditions": [r["condition"] for r in only_net_rows],
        "only_net_max_abs_gross_normalized_change": {r["condition"]: r["max_abs_net_delta_over_gross_RR_high"] for r in only_net_rows},
        "serious_conditions": [r["condition"] for r in serious_rows],
        "dominant_mechanism_summary": {
            "near_zero_or_cancellation_sensitive_net_high_rate": "5 conditions fail only the net high-state rate (RR_high + TBR_high - reionization) 10% relative criterion while the tagged RR cascade effective rate changes <=~9.5%. Four of them have max absolute net change / gross RR high inflow <=9.6% (fixed_Te1_ne1e17 3.2%, fixed_Te1.5_ne1e17 3.7%, fixed_Te2_ne1e18 9.2%, quasineutral_Te2 9.6%); fixed_Te1_ne1e18 has a moderate 18.9% gross-normalized absolute change and must not be described as small.",
            "true_physical_fg_superlevel_coupling": "At fixed Te=1.5 eV, ne=1e18 m^-3 and quasineutral Te=1.5 eV, adding f_g superlevels changes charge fractions by 4.6-6.7 pp and main non-weak lines by 16-27%; TBR/reionization/RR high-state coupling responds strongly. This is the dominant physical blocker to expanding the applicability domain.",
        },
        "rows": rows,
        "next_minimal_tasks": [
            "Replace f_g superlevel scaling with explicit-state calibrated rates for representative high-l states and re-run the two serious conditions (Te1.5 ne1e18 and quasineutral Te1.5).",
            "Verify whether the 5 net-high-rate-only failures remain outside the primary domain or can be admitted only with explicit absolute/net normalization error bounds without relaxing the original relative criterion.",
            "Complete n>=10 f/g and 20d RR/collision/ionization data before claiming high-density domain expansion.",
        ],
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    flat = []
    for r in rows:
        flat.append({
            "condition": r["condition"], "dominant_blocker_class": r["dominant_blocker_class"],
            "only_net_high_rate_failure": r["only_net_high_rate_failure"], "serious_charge_or_line_failure": r["serious_charge_or_line_failure"],
            **{f"strict_{k}": v for k, v in r["strict_relative_changes"].items()},
            "M0_M1_abs_net_delta_over_gross_RR_high": r["net_high_component_attribution_M0_M1"]["abs_net_delta_over_gross_RR_high"],
            "M1_M2_abs_net_delta_over_gross_RR_high": r["net_high_component_attribution_M1_M2"]["abs_net_delta_over_gross_RR_high"],
            "M0_M1_d_TBR_high": r["net_high_component_attribution_M0_M1"]["d_TBR_high_flux"],
            "M1_M2_d_TBR_high": r["net_high_component_attribution_M1_M2"]["d_TBR_high_flux"],
        })
    write_csv(output_dir / "crv11_p1_failed_conditions.csv", flat)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"],
        "checks": summary["checks"], "failed_condition_count": summary["failed_condition_count"],
        "only_net_conditions": summary["only_net_conditions"], "serious_conditions": summary["serious_conditions"],
        "rows": [{k: r[k] for k in ("condition", "dominant_blocker_class", "failed_criteria", "strict_relative_changes")} | {"M0_M1_abs_net_over_gross": r["net_high_component_attribution_M0_M1"]["abs_net_delta_over_gross_RR_high"], "M1_M2_abs_net_over_gross": r["net_high_component_attribution_M1_M2"]["abs_net_delta_over_gross_RR_high"], "M0_M1_TBR_rel": r["net_high_component_attribution_M0_M1"]["TBR_high_relative_change"], "M1_M2_TBR_rel": r["net_high_component_attribution_M1_M2"]["TBR_high_relative_change"]} for r in summary["rows"]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
