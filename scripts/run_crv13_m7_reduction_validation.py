# ruff: noqa: E501
"""CR v1.3 M7-04 reduced-model validation: exact elimination reference, reduction error and lost exchange flux.

Uses M7E20 explicit model as primary evidence, the exact-elimination study summary on M7 models,
and quantifies (a) statistical-weight reduced-model errors at key conditions, (b) collisional
exchange flux lost by superlevel aggregation (internal processes and superlevel direction conflicts).
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from arspectwin.simulate.cr_superlevel_reduction import superlevel_for_explicit_state
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json"
M7_ASSEMBLY = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
M7_EXACT = ROOT / "docs/CRV13_M7_EXACT_REDUCTION_SUMMARY.json"
KEY_CONDITIONS = (
    ("fixed_ne", 1.5, 1e16, "fixed_Te1.5_ne1e+16"),
    ("fixed_ne", 1.5, 1e17, "fixed_Te1.5_ne1e+17"),
    ("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"),
    ("quasineutral", 1.5, None, "quasineutral_Te1.5"),
)
SUP_ALL = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d", "ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}
TOTAL = 1e18


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _tables(dataset: AtomicKineticDataset, base: AtomicKineticDataset) -> tuple[dict[str, str], dict[str, int], dict[str, float], dict[str, int]]:
    base_levels = {lv.level_id: lv for lv in base.snapshot.levels}
    super_configs = {sid: str(base_levels[sid].configuration) for sid in SUP_ALL if sid in base_levels}
    state_to_super: dict[str, str] = {}
    group_members: dict[str, list[Any]] = defaultdict(list)
    for lv in dataset.snapshot.levels:
        if lv.level_id.startswith("ArI:CRV13_"):
            target = superlevel_for_explicit_state(lv.level_id, str(lv.configuration), super_configs)
            if target is not None:
                state_to_super[lv.level_id] = target
                group_members[target].append(lv)
    group_deg = {target: int(sum(int(m.degeneracy) for m in members)) for target, members in group_members.items()}
    deg = {lv.level_id: int(lv.degeneracy) for lv in dataset.snapshot.levels}
    energies = {lv.level_id: float(lv.energy_eV) for lv in base.snapshot.levels}
    return state_to_super, group_deg, energies, deg


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_reduction_validation", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    base = AtomicKineticDataset.model_validate_json((ROOT / base_entry["dataset_path"]).read_text(encoding="utf-8")) if "dataset_path" in base_entry else None
    if base is None:
        from arspectwin.simulate.cr_model_registry import verify_model_dataset
        base = verify_model_dataset(base_entry)
    m7 = _load(M7_ASSEMBLY)
    explicit = AtomicKineticDataset.model_validate_json((ROOT / m7["models"]["M7E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    reduced = AtomicKineticDataset.model_validate_json((ROOT / m7["models"]["M7R20_unified_reduced"]["dataset_path"]).read_text(encoding="utf-8"))
    state_to_super, group_deg, base_energy, deg = _tables(explicit, base)
    # evaluate reduction error at key conditions and lost exchange flux using explicit populations
    roles_e = state_roles_for_derived_dataset(base_entry, explicit)
    roles_r = state_roles_for_derived_dataset(base_entry, reduced)
    condition_rows = {}
    lost_rows = []
    for mode, te, ne, label in KEY_CONDITIONS:
        measured_e = solve_and_measure(explicit, roles=roles_e, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL)
        measured_r = solve_and_measure(reduced, roles=roles_r, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL)
        cmp = compare_cr_metrics(measured_e, measured_r)
        condition_rows[label] = {
            "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
            "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
            "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
            "main_nonweak_line_max_abs_relative_change": cmp["main_nonweak_line_max_relative_change"],
            "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
            "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
            "explicit_ne_m3": float(measured_e["ne_m3"]), "reduced_ne_m3": float(measured_r["ne_m3"]),
        }
        pops = measured_e["populations_m3"]
        ne_used = float(measured_e["ne_m3"])
        internal_flux = 0.0
        conflict_flux = 0.0
        internal_count = 0
        conflict_count = 0
        total_collisional = 0.0
        for proc in explicit.processes:
            rate = evaluate_kinetic_process(proc, te).per_second(ne_used)
            flux = rate * float(pops.get(proc.from_level_id, 0.0))
            if flux <= 0:
                continue
            total_collisional += flux
            frm, to = proc.from_level_id, proc.to_level_id
            if frm not in state_to_super and to not in state_to_super:
                continue
            weight = deg[frm] / group_deg[state_to_super[frm]] if frm in state_to_super else 1.0
            m_from, m_to = state_to_super.get(frm, frm), state_to_super.get(to, to)
            wflux = weight * flux
            if m_from == m_to:
                internal_count += 1
                internal_flux += wflux
                continue
            if proc.kind in ("excitation", "deexcitation"):
                e_from, e_to = base_energy.get(m_from), base_energy.get(m_to)
                if e_from is not None and e_to is not None:
                    gap = e_to - e_from
                    if (proc.kind == "excitation" and gap <= 0.0) or (proc.kind == "deexcitation" and gap >= 0.0):
                        conflict_count += 1
                        conflict_flux += wflux
        lost_rows.append({
            "condition": label,
            "total_explicit_collisional_flux_m-3_s-1": total_collisional,
            "internal_processes_dropped_count": internal_count,
            "internal_processes_weighted_flux_m-3_s-1": internal_flux,
            "internal_flux_share": internal_flux / max(total_collisional, 1e-300),
            "direction_conflict_processes_dropped_count": conflict_count,
            "direction_conflict_weighted_flux_m-3_s-1": conflict_flux,
            "direction_conflict_flux_share": conflict_flux / max(total_collisional, 1e-300),
            "total_lost_exchange_flux_share": (internal_flux + conflict_flux) / max(total_collisional, 1e-300),
        })
    exact_summary = _load(M7_EXACT) if M7_EXACT.is_file() else None
    exact_metrics = None
    if exact_summary is not None:
        exact_metrics = {
            "status": exact_summary.get("status"),
            "conditions": {label: {
                "max_rel_population_diff_vs_explicit": row["exact_reduction_eliminated_n11_20"]["population_difference_vs_explicit"]["max_rel_to_peak"],
                "max_fraction_diff_pp_vs_explicit": row["exact_reduction_eliminated_n11_20"]["metrics_max_fraction_diff_pp_vs_explicit"],
                "ne_relative_difference": row["ne_relative_difference_exact_vs_explicit"],
            } for label, row in exact_summary.get("conditions", {}).items()},
        }
    preservation = m7.get("reduced_process_preservation", {})
    checks = {
        "exact_reduction_available_or_expected": exact_metrics is not None,
        "exact_elimination_reproduces_explicit": exact_metrics is not None and all(item["max_rel_population_diff_vs_explicit"] < 1e-8 for item in exact_metrics["conditions"].values()),
        "reduction_error_quantified": len(condition_rows) == 4,
        "lost_flux_quantified": len(lost_rows) == 4,
        "reduced_preserves_explicit_unmapped_processes": bool(preservation) and all(
            item["preserved_count"] == item["explicit_unmapped_count"] for item in preservation.values()
        ) and m7["checks"].get("reduced_models_preserve_unmapped_processes") is True,
    }
    summary = {
        "milestone": "CR v1.3 M7-04 reduced-model validation: exact elimination reference, reduction error and lost exchange flux",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "explicit_model": "M7E20_unified_explicit", "reduced_model": "M7R20_unified_reduced",
        "exact_reduction_reference": exact_metrics,
        "reduction_error_key_conditions": condition_rows,
        "lost_exchange_flux_key_conditions": lost_rows,
        "decision": "KEEP_EXPLICIT_AS_PRIMARY_EVIDENCE_REDUCED_NOT_FOR_LOW_DENSITY_ACCEPTANCE",
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "The statistical-weight reduced model remains a structural approximation; exact elimination is the reference for model reduction error, while explicit M7E20 is the primary physical evidence.",
            "Lost exchange flux is estimated with explicit steady-state populations and source-state statistical weights at key conditions; it is not a full nonlinear reduced-model error decomposition.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "exact_reference": summary["exact_reduction_reference"], "reduction_error": summary["reduction_error_key_conditions"], "lost_flux": summary["lost_exchange_flux_key_conditions"], "decision": summary["decision"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
