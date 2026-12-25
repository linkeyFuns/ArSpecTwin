# ruff: noqa: E501
"""CR v1.3 M3-03 exact steady-state reduction cross-validation on the E20/R20 models.

For identical Te/ne and the full rate matrix, the 260 explicit n=11-20 s/p/d states (H)
are eliminated exactly from the retained states (L) by a linear solve, populations are
reconstructed, and the result is compared with (a) the explicit steady-state solution and
(b) the statistical-weight reduced model R20. Quasi-neutral solutions use the charge of
all reconstructed states.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import brentq

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.exact_reduction import (
    build_dataset_rate_components,
    build_dataset_rate_matrix,
    solve_exact_steady_state,
)
from arspectwin.simulate.cr_metrics import compare_cr_metrics, compute_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json"
ASSEMBLY = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
CONDITIONS = (
    ("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"),
    ("fixed_ne", 2.0, 1e17, "fixed_Te2_ne1e+17"),
    ("quasineutral", 1.5, None, "quasineutral_Te1.5"),
)
TOTAL = 1e18


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _charge_density(dataset: AtomicKineticDataset, state_ids: tuple[str, ...], population: np.ndarray) -> float:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    charge = {item.species_id: float(item.charge) for item in dataset.species}
    return float(sum(population[i] * charge.get(levels[sid].species, 0.0) for i, sid in enumerate(state_ids)))


def _solve_exact_quasineutral(
    dataset: AtomicKineticDataset,
    components: dict[str, np.ndarray],
    state_ids: tuple[str, ...],
    retained_ids: tuple[str, ...],
    te_eV: float,
) -> dict[str, Any]:
    def evaluate(ne_m3: float) -> tuple[float, dict[str, Any]]:
        matrix = build_dataset_rate_matrix(components, ne_m3)
        result = solve_exact_steady_state(matrix, state_ids, retained_ids, TOTAL)
        charge = _charge_density(dataset, state_ids, np.asarray(result["population_array_m3"], dtype=np.float64))
        return charge - ne_m3, result

    lo, hi = 1e12, max(2.0 * TOTAL, 1e15)
    grid = np.geomspace(lo, hi, 240)
    previous: tuple[float, float] | None = None
    bracket: tuple[float, float] | None = None
    for ne in grid:
        try:
            value, _result = evaluate(float(ne))
        except ValueError:
            continue
        if previous is not None and previous[1] * value <= 0.0:
            bracket = (previous[0], float(ne))
            break
        previous = (float(ne), value)
    if bracket is None:
        raise ValueError("exact-reduced quasineutral bracket failed")
    root = float(np.exp(brentq(lambda x: evaluate(float(np.exp(x)))[0], float(np.log(bracket[0])), float(np.log(bracket[1])), xtol=1e-12, rtol=1e-12, maxiter=200)))
    charge, result = evaluate(root)
    result["ne_m3"] = root
    result["charge_neutrality_relative_error"] = abs(charge - root) / max(root, 1e-300)
    return result


def _solved_like_dict(dataset: AtomicKineticDataset, state_ids: tuple[str, ...], population: np.ndarray, matrix: np.ndarray, *, te_eV: float, ne_m3: float, mode: str, charge_error: float | None) -> dict[str, Any]:
    residual = matrix @ population
    matrix_scale = max(float(np.max(np.abs(matrix))), 1e-300)
    population_scale = max(float(np.max(np.abs(population))), 1e-300)
    return {
        "mode": mode, "te_eV": te_eV, "ne_m3": ne_m3, "total_ar_m3": TOTAL,
        "population_array_m3": population, "matrix": matrix, "state_ids": state_ids,
        "relative_residual": float(np.max(np.abs(residual)) / (matrix_scale * population_scale)),
        "full_matrix_normalized_residual": float(np.max(np.abs(residual)) / (matrix_scale * population_scale)),
        "solver_path": "exact_steady_state_reduction",
        "solution_acceptance": {
            "full_matrix_residual_ok": float(np.max(np.abs(residual)) / (matrix_scale * population_scale)) <= 1e-8,
            "nonnegative_ok": bool(np.all(population >= 0.0)),
            "particle_number_conservation_ok": abs(float(population.sum()) - TOTAL) / TOTAL <= 1e-10,
            "charge_neutrality_ok": None if charge_error is None else charge_error <= 1e-6,
        },
        "finite_nonnegative": bool(np.all(np.isfinite(population)) and np.all(population >= 0.0)),
        "charge_neutrality_relative_error": charge_error,
    }


def _max_abs_population_difference(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    diff = np.abs(a - b)
    scale = max(float(np.max(np.abs(b))), 1e-300)
    return {"max_abs_m3": float(np.max(diff)), "max_rel_to_peak": float(np.max(diff) / scale)}


def run_study(
    run_id: str | None = None,
    *,
    assembly_path: Path | None = None,
    explicit_model: str = "E20_explicit_n11_20",
    reduced_model: str = "R20_reduced_n11_20",
    tracked_path: Path | None = None,
    milestone: str = "CR v1.3 M3-03 exact steady-state reduction cross-validation (E20 explicit, exact elimination, R20 statistical-weight reduced)",
    run_date: str = "2026-12-25",
) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m3_exact_reduction", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    assembly_file = assembly_path or ASSEMBLY
    if not assembly_file.is_absolute():
        assembly_file = ROOT / assembly_file
    assembly = _load(assembly_file)
    e20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"][explicit_model]["dataset_path"]).read_text(encoding="utf-8"))
    r20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"][reduced_model]["dataset_path"]).read_text(encoding="utf-8"))
    e20_roles = state_roles_for_derived_dataset(base_entry, e20)
    r20_roles = state_roles_for_derived_dataset(base_entry, r20)
    retained_ids = tuple(lv.level_id for lv in e20.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_"))
    eliminated_ids = tuple(lv.level_id for lv in e20.snapshot.levels if lv.level_id.startswith("ArI:CRV13_"))
    # Second exact check: eliminate the remaining 5 superlevels (exact superlevel elimination).
    super_ids = tuple(lv.level_id for lv in e20.snapshot.levels if "superlevel" in str(lv.configuration))
    retained_no_super = tuple(lv.level_id for lv in e20.snapshot.levels if lv.level_id not in set(super_ids))
    condition_results: dict[str, Any] = {}
    for mode, te, ne, label in CONDITIONS:
        t_comp = time.perf_counter()
        state_ids, components = build_dataset_rate_components(e20, te)
        component_seconds = time.perf_counter() - t_comp
        # Explicit reference solution from canonical solver.
        t_full = time.perf_counter()
        explicit_solved = solve_cr_condition(e20, mode=mode, te_eV=te, total_ar_m3=TOTAL, ne_m3=ne)
        explicit_seconds = time.perf_counter() - t_full
        explicit_pop = np.asarray(explicit_solved["population_array_m3"], dtype=np.float64)
        ne_ref = float(explicit_solved["ne_m3"])
        if mode == "quasineutral":
            t_red = time.perf_counter()
            reduced = _solve_exact_quasineutral(e20, components, state_ids, retained_ids, te)
            reduced_seconds = time.perf_counter() - t_red
            ne_used = float(reduced["ne_m3"])
            matrix = build_dataset_rate_matrix(components, ne_used)
        else:
            t_red = time.perf_counter()
            matrix = build_dataset_rate_matrix(components, ne_ref)
            reduced = solve_exact_steady_state(matrix, state_ids, retained_ids, TOTAL)
            reduced_seconds = time.perf_counter() - t_red
            ne_used = ne_ref
            reduced["charge_neutrality_relative_error"] = None
        reduced_pop = np.asarray(reduced["population_array_m3"], dtype=np.float64)
        pop_vs_explicit = _max_abs_population_difference(reduced_pop, explicit_pop)
        # Metrics from reconstructed populations vs explicit metrics.
        explicit_metrics = compute_cr_metrics(e20, explicit_solved, e20_roles)
        reduced_solved = _solved_like_dict(e20, state_ids, reduced_pop, matrix, te_eV=te, ne_m3=ne_used, mode=mode, charge_error=reduced.get("charge_neutrality_relative_error"))
        reduced_metrics = compute_cr_metrics(e20, reduced_solved, e20_roles)
        exact_vs_explicit = compare_cr_metrics(explicit_metrics, reduced_metrics)
        # Exact elimination of the remaining 5 superlevels (same ne, fixed).
        super_t0 = time.perf_counter()
        super_matrix = build_dataset_rate_matrix(components, ne_used)
        super_reduced = solve_exact_steady_state(super_matrix, state_ids, retained_no_super, TOTAL)
        super_seconds = time.perf_counter() - super_t0
        super_pop = np.asarray(super_reduced["population_array_m3"], dtype=np.float64)
        super_vs_explicit = _max_abs_population_difference(super_pop, explicit_pop)
        # Statistical-weight reduced model R20 solved through the same canonical path.
        r20_measured_at_fixed = solve_and_measure(r20, roles=r20_roles, mode="fixed_ne", te_eV=te, ne_m3=ne_ref, total_ar_m3=TOTAL)
        r20_own = solve_and_measure(r20, roles=r20_roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL)
        stat_vs_explicit_fixed = compare_cr_metrics(explicit_metrics, r20_measured_at_fixed)
        stat_vs_explicit_own = compare_cr_metrics(explicit_metrics, r20_own)
        condition_results[label] = {
            "mode": mode, "te_eV": te, "ne_ref_m3": ne_ref, "ne_exact_reduced_m3": ne_used,
            "ne_relative_difference_exact_vs_explicit": abs(ne_used - ne_ref) / ne_ref,
            "explicit_solver_path": explicit_solved.get("solver_path"),
            "timing_seconds": {"components": component_seconds, "explicit_full_solve": explicit_seconds, "exact_reduced_solve": reduced_seconds, "superlevel_exact_reduction_solve": super_seconds},
            "exact_reduction_eliminated_n11_20": {
                "eliminated_state_count": len(eliminated_ids), "retained_state_count": len(retained_ids),
                "reduced_relative_residual": reduced["reduced_relative_residual"],
                "full_matrix_normalized_residual": reduced["full_matrix_normalized_residual"],
                "total_density_relative_error": reduced["total_density_relative_error"],
                "elimination_solve_residual": reduced["elimination_solve_residual"],
                "population_difference_vs_explicit": pop_vs_explicit,
                "metrics_max_fraction_diff_pp_vs_explicit": max(abs(exact_vs_explicit["fraction_delta"][sp]) * 100 for sp in ("ArI", "ArII", "ArIII")),
                "visible_NIR_relative_change_vs_explicit": exact_vs_explicit["visible_NIR_relative_change"],
                "all_defined": exact_vs_explicit["all_defined"],
            },
            "exact_reduction_remaining_superlevels": {
                "eliminated_state_ids": list(super_ids),
                "population_difference_vs_explicit": super_vs_explicit,
                "full_matrix_normalized_residual": super_reduced["full_matrix_normalized_residual"],
            },
            "statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne": {
                "fraction_delta": stat_vs_explicit_fixed["fraction_delta"],
                "charge_fraction_max_change_pp": stat_vs_explicit_fixed["charge_fraction_max_change_pp"],
                "visible_NIR_relative_change": stat_vs_explicit_fixed["visible_NIR_relative_change"],
                "net_high_effective_rate_relative_change": stat_vs_explicit_fixed["net_high_effective_rate_relative_change"],
                "tagged_cascade_effective_rate_relative_change": stat_vs_explicit_fixed["tagged_cascade_effective_rate_relative_change"],
            },
            "statistical_weight_reduction_R20_vs_explicit_own_mode": {
                "r20_ne_m3": float(r20_own["ne_m3"]),
                "fraction_delta": stat_vs_explicit_own["fraction_delta"],
                "charge_fraction_max_change_pp": stat_vs_explicit_own["charge_fraction_max_change_pp"],
                "visible_NIR_relative_change": stat_vs_explicit_own["visible_NIR_relative_change"],
                "net_high_effective_rate_relative_change": stat_vs_explicit_own["net_high_effective_rate_relative_change"],
                "tagged_cascade_effective_rate_relative_change": stat_vs_explicit_own["tagged_cascade_effective_rate_relative_change"],
            },
        }
        print(f"M3-03 exact reduction done for {label}", flush=True)
    checks = {
        "exact_reduction_reproduces_explicit_solution": all(
            row["exact_reduction_eliminated_n11_20"]["population_difference_vs_explicit"]["max_rel_to_peak"] < 1e-8
            and row["exact_reduction_eliminated_n11_20"]["metrics_max_fraction_diff_pp_vs_explicit"] < 1e-6
            for row in condition_results.values()
        ),
        "exact_reduction_residuals_and_conservation_ok": all(
            row["exact_reduction_eliminated_n11_20"]["full_matrix_normalized_residual"] < 1e-8
            and row["exact_reduction_eliminated_n11_20"]["total_density_relative_error"] < 1e-10
            for row in condition_results.values()
        ),
        "quasineutral_uses_reconstructed_charge": all(
            row["ne_relative_difference_exact_vs_explicit"] < 1e-8 for row in condition_results.values() if row["mode"] == "quasineutral"
        ),
        "superlevel_exact_reduction_matches_explicit": all(
            row["exact_reduction_remaining_superlevels"]["population_difference_vs_explicit"]["max_rel_to_peak"] < 1e-8
            for row in condition_results.values()
        ),
        "statistical_weight_reduction_error_quantified": all("charge_fraction_max_change_pp" in row["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"] for row in condition_results.values()),
    }
    summary = {
        "milestone": milestone,
        "date": run_date, "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "assembly_summary": assembly_file.relative_to(ROOT).as_posix(),
        "explicit_model": explicit_model, "reduced_model": reduced_model,
        "eliminated_block": {"state_count": len(eliminated_ids), "identifier_prefix": "ArI:CRV13_"},
        "conditions": condition_results,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Exact elimination is a verification reference only; production solver path unchanged.",
            "Statistical-weight R20 aggregation differences are structural model sensitivities, not confidence intervals.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(tracked_path or TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--assembly", default=None)
    parser.add_argument("--explicit-model", default="E20_explicit_n11_20")
    parser.add_argument("--reduced-model", default="R20_reduced_n11_20")
    parser.add_argument("--tracked", default=None)
    parser.add_argument("--milestone", default="CR v1.3 M3-03 exact steady-state reduction cross-validation (E20 explicit, exact elimination, R20 statistical-weight reduced)")
    parser.add_argument("--date", default="2026-12-25")
    args = parser.parse_args()
    s = run_study(
        args.run_id,
        assembly_path=Path(args.assembly) if args.assembly else None,
        explicit_model=args.explicit_model,
        reduced_model=args.reduced_model,
        tracked_path=Path(args.tracked) if args.tracked else None,
        milestone=args.milestone,
        run_date=args.date,
    )
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "conditions": {k: {
            "exact_vs_explicit_max_rel": v["exact_reduction_eliminated_n11_20"]["population_difference_vs_explicit"]["max_rel_to_peak"],
            "exact_vs_explicit_max_pp": v["exact_reduction_eliminated_n11_20"]["metrics_max_fraction_diff_pp_vs_explicit"],
            "ne_rel_diff": v["ne_relative_difference_exact_vs_explicit"],
            "R20_fixed_max_pp": v["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"]["charge_fraction_max_change_pp"],
            "R20_fixed_visible_rel": v["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"]["visible_NIR_relative_change"],
            "timing": v["timing_seconds"],
        } for k, v in s["conditions"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
