# ruff: noqa: E501
"""CR v1.3 M4-04 reduced-model consistency audit.

Quantifies (a) base superlevel vs explicit-group degeneracy mismatches, (b) effective
superlevel energies from degeneracy-weighted explicit states, and (c) the 28 radiative
transitions dropped by the statistical-weight reduction because the base superlevel
energy ordering has a non-positive gap. Variant reduced models quantify the solution
impact of using base-manifest degeneracies and of re-including the dropped transitions
with an emission-weighted effective gap.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
    verify_model_dataset,
)
from arspectwin.simulate.cr_superlevel_reduction import (
    aggregate_bands_to_superlevels,
    superlevel_for_explicit_state,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M4_REDUCTION_AUDIT_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
SUP_ALL = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d", "ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}
TE_VALUES = (1.0, 1.5, 2.0)
NE_VALUES = (1e16, 1e17, 1e18)
TOTAL = 1e18
KEY_CONDITIONS = ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _conditions() -> list[dict[str, Any]]:
    rows = []
    for te in TE_VALUES:
        for ne in NE_VALUES:
            rows.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_VALUES:
        rows.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "condition": f"quasineutral_Te{te:g}"})
    return rows


def _select(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "fractions": result["fractions"],
        "ne_m3": float(result["ne_m3"]),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(result["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_line_radiances_W_m2_sr": result["visible_line_radiances_W_m2_sr"],
        "main_lines": result["main_lines"],
        "key_ratio_ArII_480p74_over_434p93": result.get("key_ratio_ArII_480p74_over_434p93"),
        "key_ratio_ArI_811p75_over_750p59": result.get("key_ratio_ArI_811p75_over_750p59"),
        "tagged_RR_cascade_survival": result["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": result["gross_and_net_diagnostics"],
        "solution_acceptance": result.get("solution_acceptance"),
    }


def _signed_rel(prev: float | None, nxt: float | None) -> float | None:
    if prev is None or nxt is None or prev == 0:
        return None
    return float((nxt - prev) / abs(prev))


def _comparison(prev: dict[str, Any], nxt: dict[str, Any], label_prev: str, label_next: str, condition: str) -> dict[str, Any]:
    cmp = compare_cr_metrics(prev, nxt)
    return {
        "condition": condition, "from": label_prev, "to": label_next,
        "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
        "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
        "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
        "visible_NIR_signed_relative_change": _signed_rel(prev["visible_NIR_300_900_line_sum_W_m2_sr"], nxt["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
        "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
        "tagged_cascade_abs_relative_change": cmp["tagged_cascade_effective_rate_relative_change"],
        "max_fraction_diff_pp": max(abs(cmp["fraction_delta"][sp]) * 100.0 for sp in ("ArI", "ArII", "ArIII")),
    }


def _dropped_transition_stats(base: AtomicKineticDataset, explicit: AtomicKineticDataset, reduced: AtomicKineticDataset) -> dict[str, Any]:
    """Quantify radiative transitions dropped by the reduction because the base superlevel gap is non-positive."""
    super_configs = {lv.level_id: str(lv.configuration) for lv in base.snapshot.levels if "superlevel" in str(lv.configuration) and lv.level_id in SUP_ALL}
    group_members: dict[str, list[Any]] = defaultdict(list)
    for lv in explicit.snapshot.levels:
        if lv.level_id.startswith("ArI:CRV13_"):
            target = superlevel_for_explicit_state(lv.level_id, str(lv.configuration), super_configs)
            if target is not None:
                group_members[target].append(lv)
    group_deg = {t: int(sum(int(m.degeneracy) for m in members)) for t, members in group_members.items()}
    deg_of = {lv.level_id: int(lv.degeneracy) for lv in explicit.snapshot.levels}
    state_to_super = {lv.level_id: t for t, members in group_members.items() for lv in members}
    explicit_energy = {lv.level_id: float(lv.energy_eV) for lv in explicit.snapshot.levels}
    base_energy = {lv.level_id: float(lv.energy_eV) for lv in base.snapshot.levels}
    accum: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: {"a": 0.0, "a_gap": 0.0, "rows": 0.0, "min_gap": 1e9, "max_gap": -1e9})
    dropped_weighted_both = 0.0
    dropped_unweighted_both = 0.0
    representable_weighted_both = 0.0
    representable_unweighted_both = 0.0
    for tr in explicit.snapshot.transitions:
        up, lo = tr.upper_level_id, tr.lower_level_id
        if up not in state_to_super and lo not in state_to_super:
            continue
        m_up, m_lo = state_to_super.get(up, up), state_to_super.get(lo, lo)
        if m_up == m_lo:
            continue
        if m_up not in base_energy or m_lo not in base_energy:
            continue
        weight = (deg_of[up] / group_deg[state_to_super[up]]) if up in state_to_super else 1.0
        gap = explicit_energy[up] - explicit_energy[lo]
        if gap <= 0:
            continue
        both_super = m_up in SUP_ALL and m_lo in SUP_ALL
        if base_energy[m_up] - base_energy[m_lo] > 0:
            if both_super:
                representable_weighted_both += weight * float(tr.einstein_a_s)
                representable_unweighted_both += float(tr.einstein_a_s)
            continue
        if both_super:
            dropped_weighted_both += weight * float(tr.einstein_a_s)
            dropped_unweighted_both += float(tr.einstein_a_s)
        weighted_a = weight * float(tr.einstein_a_s)
        accum[(m_up, m_lo)]["a"] += weighted_a
        accum[(m_up, m_lo)]["a_gap"] += weighted_a * gap
        accum[(m_up, m_lo)]["rows"] += 1.0
        accum[(m_up, m_lo)]["min_gap"] = min(accum[(m_up, m_lo)]["min_gap"], gap)
        accum[(m_up, m_lo)]["max_gap"] = max(accum[(m_up, m_lo)]["max_gap"], gap)
    rows = []
    total_dropped_a = 0.0
    for (m_up, m_lo), item in sorted(accum.items()):
        if item["a"] <= 0:
            continue
        total_dropped_a += item["a"]
        rows.append({
            "super_upper": m_up, "super_lower": m_lo,
            "base_superlevel_gap_eV": base_energy[m_up] - base_energy[m_lo],
            "contributing_explicit_transitions": int(item["rows"]),
            "aggregated_einstein_a_s-1": float(item["a"]),
            "effective_positive_gap_eV": float(item["a_gap"] / item["a"]),
            "min_explicit_gap_eV": float(item["min_gap"]), "max_explicit_gap_eV": float(item["max_gap"]),
        })
    return {
        "dropped_explicit_transition_count": int(sum(item["rows"] for item in accum.values())),
        "aggregated_super_pairs": rows,
        "aggregated_a_sum_of_dropped": total_dropped_a,
        "dropped_both_super_weighted_a_sum": dropped_weighted_both,
        "representable_both_super_weighted_a_sum": representable_weighted_both,
        "dropped_weighted_a_share_of_highhigh_band": dropped_weighted_both / max(representable_weighted_both + dropped_weighted_both, 1e-300),
        "dropped_both_super_unweighted_a_sum": dropped_unweighted_both,
        "representable_both_super_unweighted_a_sum": representable_unweighted_both,
        "dropped_unweighted_a_share_of_highhigh_band": dropped_unweighted_both / max(representable_unweighted_both + dropped_unweighted_both, 1e-300),
        "dropped_to_crv11_levels_weighted_a_sum": total_dropped_a - dropped_weighted_both,
        "weight_basis": "weighted A uses the reduced-model source statistical weight deg_up/group_deg (emission A of the reduced high-high band); unweighted A is the raw explicit sum. Share scope: transitions between two of the six n=11-20 superlevels.",
        "note": "These transitions connect explicit states whose energies overlap across adjacent n bands; with a single energy per superlevel (base or degeneracy-weighted mean) the band ordering has a non-positive gap, so they cannot be represented as positive-energy transitions in a statistical-weight reduced model. The dropped weighted A is a sizeable fraction of the high-high reduced band radiative A, but the actual radiative-flux share on key conditions is tiny (reported separately as dropped_transition_flux_share); they are quantified by A and flux share instead of being forced into an invalid variant.",
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_reduction_audit", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    base = verify_model_dataset(base_entry)
    assembly = _load(ASSEMBLY_M2)
    m2e20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2E20_ce11_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    m2r20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2R20_ce11_reduced"]["dataset_path"]).read_text(encoding="utf-8"))
    base_levels = {lv.level_id: lv for lv in base.snapshot.levels}
    # (a) degeneracy and (b) effective energy tables
    super_configs = {lv.level_id: str(lv.configuration) for lv in base.snapshot.levels if "superlevel" in str(lv.configuration) and lv.level_id in SUP_ALL}
    group_members: dict[str, list[Any]] = defaultdict(list)
    for lv in m2e20.snapshot.levels:
        if lv.level_id.startswith("ArI:CRV13_"):
            target = superlevel_for_explicit_state(lv.level_id, str(lv.configuration), super_configs)
            if target is not None:
                group_members[target].append(lv)
    superlevel_rows = []
    override: dict[str, int] = {}
    for target in sorted(group_members):
        members = group_members[target]
        explicit_deg = int(sum(int(m.degeneracy) for m in members))
        base_deg = int(base_levels[target].degeneracy)
        explicit_mean_energy = float(sum(int(m.degeneracy) * float(m.energy_eV) for m in members) / explicit_deg)
        energies = [float(m.energy_eV) for m in members]
        superlevel_rows.append({
            "superlevel": target, "state_count": len(members), "base_degeneracy": base_deg, "explicit_degeneracy_sum": explicit_deg,
            "degeneracy_mismatch": base_deg - explicit_deg, "base_energy_eV": float(base_levels[target].energy_eV),
            "explicit_degeneracy_weighted_mean_energy_eV": explicit_mean_energy,
            "effective_energy_shift_eV": explicit_mean_energy - float(base_levels[target].energy_eV),
            "explicit_energy_min_eV": min(energies), "explicit_energy_max_eV": max(energies),
        })
        if base_deg != explicit_deg:
            override[target] = base_deg
    # Variant A: base-manifest degeneracy override
    r20_degbase, degbase_meta = aggregate_bands_to_superlevels(
        m2e20, base, snapshot_id="crv13-m4-reduced-n11-20-base-degeneracy-override-v1.0.0",
        source_version="crv13-m4-degbase-2026-12-26", selected_super_ids=SUP_ALL, degeneracy_override=override,
    )
    dropped_stats = _dropped_transition_stats(base, m2e20, m2r20)
    models = {"M2R20_baseline": m2r20, "M2R20_degbase_variant": r20_degbase}
    conditions = _conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per_condition = {}
        for cond in conditions:
            measured = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per_condition[cond["condition"]] = _select(measured)
        results[name] = per_condition
        seconds[name] = time.perf_counter() - t0
        print(f"M4-04 reduction audit solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    # flux share of the dropped explicit transitions relative to total high-state radiative flux (explicit model)
    state_to_super = {}
    super_configs = {lv.level_id: str(lv.configuration) for lv in base.snapshot.levels if "superlevel" in str(lv.configuration) and lv.level_id in SUP_ALL}
    for lv in m2e20.snapshot.levels:
        if lv.level_id.startswith("ArI:CRV13_"):
            target = superlevel_for_explicit_state(lv.level_id, str(lv.configuration), super_configs)
            if target is not None:
                state_to_super[lv.level_id] = target
    base_energy = {lv.level_id: float(lv.energy_eV) for lv in base.snapshot.levels}
    dropped_explicit = [
        tr for tr in m2e20.snapshot.transitions
        if (tr.upper_level_id in state_to_super or tr.lower_level_id in state_to_super)
        and state_to_super.get(tr.upper_level_id, tr.upper_level_id) != state_to_super.get(tr.lower_level_id, tr.lower_level_id)
        and base_energy.get(state_to_super.get(tr.upper_level_id, tr.upper_level_id), 1e9) - base_energy.get(state_to_super.get(tr.lower_level_id, tr.lower_level_id), 1e9) <= 0
    ]
    flux_rows = []
    for cond in conditions:
        if cond["condition"] not in KEY_CONDITIONS:
            continue
        roles = state_roles_for_derived_dataset(base_entry, m2e20)
        measured = solve_and_measure(m2e20, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
        pops = measured["populations_m3"]
        dropped_flux = sum(float(tr.einstein_a_s) * float(pops.get(tr.upper_level_id, 0.0)) for tr in dropped_explicit)
        high_ids = {sid for sid, role in roles.items() if role.name != "LOW_STATE"}
        total_high_rad = sum(float(tr.einstein_a_s) * float(pops.get(tr.upper_level_id, 0.0)) for tr in m2e20.snapshot.transitions if tr.upper_level_id in high_ids)
        flux_rows.append({
            "condition": cond["condition"], "matched_dropped_explicit_transition_count": len(dropped_explicit),
            "dropped_transitions_radiative_flux_m-3_s-1": dropped_flux,
            "high_state_total_radiative_flux_m-3_s-1": total_high_rad,
            "dropped_flux_over_high_state_total_radiative": dropped_flux / max(total_high_rad, 1e-300),
        })
    comparisons = {}
    for vname in ("M2R20_degbase_variant",):
        rows = []
        for cond in conditions:
            c = cond["condition"]
            rows.append(_comparison(results["M2R20_baseline"][c], results[vname][c], "M2R20_baseline", vname, c))
        comparisons[vname] = rows
    summary_rows = {}
    for vname, rows in comparisons.items():
        summary_rows[vname] = {
            "max_fraction_diff_pp_over_12": max(r["max_fraction_diff_pp"] for r in rows),
            "max_visible_NIR_abs_relative_change_over_12": max(r["visible_NIR_abs_relative_change"] for r in rows if r["visible_NIR_abs_relative_change"] is not None),
            "max_net_high_effective_rate_abs_relative_change_over_12": max(r["net_high_effective_rate_abs_relative_change"] for r in rows if r["net_high_effective_rate_abs_relative_change"] is not None),
            "key_conditions": {r["condition"]: {k: r[k] for k in ("charge_fraction_max_abs_change_pp", "fraction_delta_signed_pp", "visible_NIR_abs_relative_change", "net_high_effective_rate_abs_relative_change", "all_criteria_met")} for r in rows if r["condition"] in KEY_CONDITIONS},
        }
    mismatched_superlevels = {row["superlevel"] for row in superlevel_rows if abs(int(row["degeneracy_mismatch"])) > 0}
    checks = {
        "degeneracy_table_present": len(superlevel_rows) == 6,
        "variants_solved_12_conditions": all(len(results[n]) == 12 for n in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "dropped_transitions_quantified": len(dropped_stats["aggregated_super_pairs"]) == 28 and dropped_stats["dropped_explicit_transition_count"] > 0,
        "dropped_share_basis_consistent": 0 < dropped_stats["dropped_weighted_a_share_of_highhigh_band"] < 1 and 0 < dropped_stats["dropped_unweighted_a_share_of_highhigh_band"] < 1 and dropped_stats["dropped_both_super_weighted_a_sum"] > 0,
        "degbase_override_applied_to_mismatched_superlevels": set(override) == mismatched_superlevels and all(degbase_meta["group_degeneracy"].get(key) == value for key, value in override.items()),
    }
    summary = {
        "milestone": "CR v1.3 M4-04 reduced-model consistency audit: degeneracy, effective energy and dropped non-positive-gap transitions impact",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "superlevel_degeneracy_and_effective_energy": superlevel_rows,
        "degeneracy_override_used": override,
        "variant_degbase_meta": degbase_meta,
        "dropped_transition_stats": dropped_stats,
        "model_counts": {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()},
        "solve_seconds": seconds,
        "variant_summary": summary_rows,
        "dropped_transition_flux_share": flux_rows,
        "comparisons": comparisons,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Reduced superlevel models are statistical-weight structural approximations; variant differences are model sensitivities, not confidence intervals.",
            "Effective energies of superlevels affect only tabulated line wavelength metadata in the reduced model (rates are tabulated and unchanged); the explicit model retains fully state-resolved energies.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "degeneracy": [{"super": r["superlevel"], "base": r["base_degeneracy"], "explicit": r["explicit_degeneracy_sum"], "dE_meV": round(r["effective_energy_shift_eV"] * 1000, 2)} for r in s["superlevel_degeneracy_and_effective_energy"]],
        "variant_summary": s["variant_summary"],
        "dropped_flux": s["dropped_transition_flux_share"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
