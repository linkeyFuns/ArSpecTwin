# ruff: noqa: E501, E741
"""CR v1.1 convergence with explicit 6f/7f/6g/7g in the baseline: N0 -> N1 (remaining f_g superlevels) -> N2 (n16-20) on the 212-state candidate."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import brentq

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd65_multicondition_cr import (
    _charge_density,
    _component_matrices,
    _solve_fixed,
    _solve_matrix,
)
from scripts.run_crv1_convergence import (
    _build_subset,
    _compare,
    _condition_list,
    _metrics,
)

TRACKED_SUMMARY = ROOT / "docs/CRV11_FG_CONVERGENCE_SUMMARY.json"
FG_CANDIDATE = ROOT / "docs/CRV11_FG_EXPLICIT_CANDIDATE_SUMMARY.json"
CRV1_CONV = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"


def _solve_quasi_robust(ds, te, total):
    from scripts.run_akd65_multicondition_cr import _solve_quasineutral
    try:
        return _solve_quasineutral(ds, te, total)
    except ValueError:
        components = _component_matrices(ds, te)
        state_ids = tuple(lv.level_id for lv in ds.snapshot.levels)
        def _direct_solve(matrix):
            n = matrix.shape[0]
            A = matrix.copy()
            b = np.zeros(n, dtype=np.float64)
            A[-1, :] = 1.0
            b[-1] = total
            scale = np.linalg.norm(A, axis=1)
            if np.any(scale == 0.0):
                raise ValueError("empty equation")
            pop = np.linalg.solve(A / scale[:, np.newaxis], b / scale)
            resid = np.abs(matrix @ pop)
            resid[-1] = 0.0
            rel = float(np.max(resid) / max(float(np.max(np.abs(matrix))), 1e-300))
            return {"population_m3": pop, "relative_residual": rel, "rank": n, "finite_nonnegative": bool(np.all(np.isfinite(pop)) and np.all(pop >= 0.0)), "max_matrix_population_abs": float(np.max(np.abs(matrix @ pop)))}
        def evaluate(ne):
            matrix = components["s-1"] + ne * components["m3/s"] + ne * ne * components["m6/s"]
            try:
                solved = _solve_matrix(matrix, state_ids, total)
            except ValueError:
                solved = _direct_solve(matrix)
            q = _charge_density(ds, solved["population_m3"])
            return q - ne, matrix, solved
        lo = 1e12
        hi = max(2.0 * total, 1e15)
        xs = np.geomspace(lo, hi, 240)
        prev = None
        bracket = None
        for ne in xs:
            try:
                val, _m, _s = evaluate(float(ne))
            except Exception:
                continue
            if prev is not None and prev[1] * val <= 0:
                bracket = (prev[0], float(ne))
                break
            prev = (float(ne), float(val))
        if bracket is None:
            raise ValueError("robust quasineutral bracket failed") from None
        def root_fn(log_ne):
            return evaluate(float(np.exp(log_ne)))[0]
        root = float(np.exp(brentq(root_fn, np.log(bracket[0]), np.log(bracket[1]), xtol=1e-12, rtol=1e-12, maxiter=200)))
        _val, matrix, solved = evaluate(root)
        q = _charge_density(ds, solved["population_m3"])
        solved.update({"matrix": matrix, "components": components, "state_ids": state_ids, "ne_m3": root, "electron_density_from_charge_m3": q, "charge_neutrality_relative_error": abs(q - root) / max(root, 1e-300)})
        return solved


def _solve_cond_robust(ds, cond):
    if cond["mode"] == "fixed_ne":
        solved = _solve_fixed(ds, float(cond["te_eV"]), float(cond["ne_m3"]), float(cond["total_ar_m3"]))
        ne = float(cond["ne_m3"])
        charge_err = None
    else:
        solved = _solve_quasi_robust(ds, float(cond["te_eV"]), float(cond["total_ar_m3"]))
        ne = float(solved["ne_m3"])
        charge_err = float(solved.get("charge_neutrality_relative_error", 0.0))
    out = _metrics(ds, solved, float(cond["te_eV"]), ne, float(cond["total_ar_m3"]))
    out["mode"] = cond["mode"]
    out["ne_m3"] = ne
    out["charge_neutrality_relative_error"] = charge_err
    return out


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prov(path: Path) -> list[dict[str, str]]:
    import csv

    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv11_fg_conv", run_id)
    wb = DataWorkbench(ROOT)
    s_cand = _load(FG_CANDIDATE)
    s_old = _load(CRV1_CONV)
    full = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s_cand["dataset"]["dataset_path"]).read_text(encoding="utf-8"))
    prov = _prov(ROOT / s_cand["dataset"]["provenance_csv"])
    all_ids = {lv.level_id for lv in full.snapshot.levels}
    removed_n0 = {"ArI:AKD98_S5_6_f_g", "ArI:AKD98_S7_10_f_g", "ArI:AKD98_S16_20_d", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_s"}
    removed_n1 = {"ArI:AKD98_S16_20_d", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_s"}
    ds_n0, info_n0 = _build_subset(wb, full, prov, all_ids - removed_n0, "N0_explicit_fg_without_remaining_fg_or_n16_20", out_dir)
    ds_n1, info_n1 = _build_subset(wb, full, prov, all_ids - removed_n1, "N1_explicit_fg_plus_remaining_fg", out_dir)
    ds_n2 = full
    info_n2 = {"dataset_path": s_cand["dataset"]["dataset_path"], "dataset_sha256": s_cand["dataset"]["dataset_sha256"], "level_count": len(full.snapshot.levels), "transition_count": len(full.snapshot.transitions), "process_count": len(full.processes), "quality_research_accepted": True, "quality_research_state": "inherited_candidate"}
    variants = {"N0_explicit_fg_base": (ds_n0, info_n0), "N1_plus_remaining_fg": (ds_n1, info_n1), "N2_full_212": (ds_n2, info_n2)}
    conds = _condition_list()
    results = {}
    for name, (vds, _info) in variants.items():
        rows = []
        for cond in conds:
            met = _solve_cond_robust(vds, cond)
            met["condition"] = cond["label"]
            rows.append(met)
        results[name] = rows
        print(f"CRV11 FG convergence {name} done {len(rows)} conditions", flush=True)
    conv_rows = []
    for ci, cond in enumerate(conds):
        n0 = results["N0_explicit_fg_base"][ci]
        n1 = results["N1_plus_remaining_fg"][ci]
        n2 = results["N2_full_212"][ci]
        c01 = _compare(n0, n1)
        c12 = _compare(n1, n2)
        conv_rows.append({
            "condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": n2["ne_m3"],
            "extension_1_remaining_fg_superlevels": c01,
            "extension_2_n16_20_superlevels": c12,
            "converged_at_this_condition": bool(c01["all_criteria_met"] and c12["all_criteria_met"]),
            "nonneg_and_conserved_all_variants": all(results[v][ci]["finite_nonnegative"] and results[v][ci]["total_density_relative_error"] < 1e-10 for v in variants),
        })
    converged = [r["condition"] for r in conv_rows if r["converged_at_this_condition"]]
    failed = [r["condition"] for r in conv_rows if not r["converged_at_this_condition"]]
    # RR parent sum subset audit at 2 eV
    rr_sums = {}
    for name, (vds, _info) in variants.items():
        by = {"ArII:T01": 0.0, "ArII:T02": 0.0}
        for p in vds.processes:
            if p.process_id.startswith("crv1_rr:"):
                vals = p.values_si()
                idx2 = list(__import__("scripts.run_akd19_23_cr_full_research", fromlist=["TE_GRID"]).TE_GRID).index(2.0)
                by[p.from_level_id] += float(vals[idx2])
        rr_sums[name] = by
    checks = {
        "all_variants_research_accepted": all(info.get("quality_research_accepted") is True for _vds, info in variants.values()),
        "all_conditions_nonnegative_conserved": all(results[v][ci]["finite_nonnegative"] and results[v][ci]["total_density_relative_error"] < 1e-10 for v in variants for ci in range(len(conds))),
        "quasineutral_converged": all(results[v][ci]["charge_neutrality_relative_error"] is not None and results[v][ci]["charge_neutrality_relative_error"] < 1e-6 for v in variants for ci, cond in enumerate(conds) if cond["mode"] == "quasineutral"),
        "explicit_fg_in_base_all_variants": all(any(lv.level_id.startswith("ArI:CRV11_F6") for lv in vds.snapshot.levels) for vds, _info in variants.values()),
        "rr_parent_sums_are_subsets_of_full": all(rr_sums[v][p] <= rr_sums["N2_full_212"][p] * (1 + 1e-12) for v in ("N0_explicit_fg_base", "N1_plus_remaining_fg") for p in ("ArII:T01", "ArII:T02")),
        "budget_unchanged": s_old["convergence_budget"]["charge_fraction_max_change_pp"] == 2.0 and s_old["convergence_budget"]["high_state_effective_rate_relative_change"] == 0.10,
    }
    summary = {
        "milestone": "CR v1.1 convergence with explicit 6f/7f/6g/7g included in baseline; redefined extensions N0->N1(remaining f_g superlevels)->N2(n16-20)",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(), "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "source_212_candidate": s_cand["dataset"],
        "variants": {k: v[1] for k, v in variants.items()},
        "extension_definition": {"N0_explicit_fg_base": "212-state candidate minus remaining f_g superlevels and minus n16-20 s/p/d superlevels; explicit 6f/7f/6g/7g kept", "N1_plus_remaining_fg": "N0 + remaining f_g superlevels (S5_6_f_g, S7_10_f_g scaled shares)", "N2_full_212": "N1 + n16-20 s/p/d superlevels (full 212-state candidate)"},
        "converged_condition_count": len(converged), "converged_conditions": converged, "failed_conditions": failed,
        "convergence_rows": conv_rows, "rr_parent_sums_2eV": rr_sums,
        "comparison_to_old_protocol": {"old_pass_count": s_old["converged_condition_count"], "old_converged_conditions": s_old["converged_conditions"], "new_pass_count": len(converged), "new_converged_conditions": converged},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    rows_csv = []
    for r in conv_rows:
        c01, c12 = r["extension_1_remaining_fg_superlevels"], r["extension_2_n16_20_superlevels"]
        rows_csv.append({"condition": r["condition"], "mode": r["mode"], "te_eV": r["te_eV"], "ne_m3": r["ne_m3"], "N0_to_N1_max_fraction_pp": c01["charge_fraction_max_change_pp"], "N1_to_N2_max_fraction_pp": c12["charge_fraction_max_change_pp"], "N0_to_N1_visible_rel": c01["visible_NIR_relative_change"], "N1_to_N2_visible_rel": c12["visible_NIR_relative_change"], "N0_to_N1_main_line_rel": c01["main_nonweak_line_max_relative_change"], "N1_to_N2_main_line_rel": c12["main_nonweak_line_max_relative_change"], "N0_to_N1_tagged_k_rel": c01["tagged_cascade_effective_rate_relative_change"], "N1_to_N2_tagged_k_rel": c12["tagged_cascade_effective_rate_relative_change"], "N0_to_N1_net_high_k_rel": c01["net_high_effective_rate_relative_change"], "N1_to_N2_net_high_k_rel": c12["net_high_effective_rate_relative_change"], "converged": r["converged_at_this_condition"]})
    write_csv(out_dir / "crv11_fg_convergence_by_condition.csv", rows_csv)
    write_json(out_dir / "crv11_fg_convergence_metrics_full.json", {"results": results})
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"], "checks": summary["checks"], "converged_condition_count": summary["converged_condition_count"], "converged_conditions": summary["converged_conditions"], "failed_conditions": summary["failed_conditions"], "comparison_to_old_protocol": summary["comparison_to_old_protocol"], "rows": [{k: r[k] for k in ("condition", "converged_at_this_condition")} | {"c01_fail": [k for k, v in r["extension_1_remaining_fg_superlevels"]["criteria"].items() if not v], "c12_fail": [k for k, v in r["extension_2_n16_20_superlevels"]["criteria"].items() if not v], "c01_frac_pp": r["extension_1_remaining_fg_superlevels"]["charge_fraction_max_change_pp"], "c12_frac_pp": r["extension_2_n16_20_superlevels"]["charge_fraction_max_change_pp"], "c01_vis": r["extension_1_remaining_fg_superlevels"]["visible_NIR_relative_change"], "c12_vis": r["extension_2_n16_20_superlevels"]["visible_NIR_relative_change"], "c01_line": r["extension_1_remaining_fg_superlevels"]["main_nonweak_line_max_relative_change"], "c12_line": r["extension_2_n16_20_superlevels"]["main_nonweak_line_max_relative_change"], "c01_tagk": r["extension_1_remaining_fg_superlevels"]["tagged_cascade_effective_rate_relative_change"], "c12_tagk": r["extension_2_n16_20_superlevels"]["tagged_cascade_effective_rate_relative_change"], "c01_netk": r["extension_1_remaining_fg_superlevels"]["net_high_effective_rate_relative_change"], "c12_netk": r["extension_2_n16_20_superlevels"]["net_high_effective_rate_relative_change"]} for r in summary["convergence_rows"]]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
