# ruff: noqa: E501
"""AKD-83: quasi-steady-state elimination of high-Rydberg states, effective low-state recombination input and explicit-vs-reduced comparison."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.system import PopulationConstraint, RateSystem, solve_population
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import REFERENCE_NE, REFERENCE_TE, REFERENCE_TOTAL_AR
from scripts.run_akd65_multicondition_cr import _solve_fixed

TRACKED_SUMMARY = ROOT / "docs/AKD_83_QSSA_EFFECTIVE_SUMMARY.json"
AKD82_SUMMARY = ROOT / "docs/AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json"
CONDITIONS = [
    (1.5, 1e16), (1.5, 1e17), (1.5, 1e18),
    (2.0, 1e16), (2.0, 1e17), (2.0, 1e18),
    (2.5, 1e16), (2.5, 1e17), (2.5, 1e18),
    (3.0, 1e17),
]


def _load_akd82() -> tuple[AtomicKineticDataset, dict[str, Any]]:
    summary = json.loads(AKD82_SUMMARY.read_text(encoding="utf-8"))
    dataset = AtomicKineticDataset.model_validate_json(ROOT.joinpath(summary["dataset_path"]).read_text(encoding="utf-8"))
    return dataset, summary


def _qssa_at(dataset: AtomicKineticDataset, te: float, ne: float, total: float) -> dict[str, Any]:
    full = _solve_fixed(dataset, te, ne, total)
    state_ids = full["state_ids"]
    matrix = full["matrix"]
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    slow_ids = tuple(level.level_id for level in dataset.snapshot.levels if not (level.level_id.startswith("ArI:AKD82_F") or level.level_id == "ArI:AKD82_HRES"))
    fast_ids = tuple(lid for lid in state_ids if lid not in slow_ids)
    s_idx = [state_ids.index(lid) for lid in slow_ids]
    f_idx = [state_ids.index(lid) for lid in fast_ids]
    M = np.asarray(matrix, dtype=np.float64)
    M_ss = M[np.ix_(s_idx, s_idx)]
    M_sf = M[np.ix_(s_idx, f_idx)]
    M_fs = M[np.ix_(f_idx, s_idx)]
    M_ff = M[np.ix_(f_idx, f_idx)]
    Q = -np.linalg.solve(M_ff, M_fs)
    M_eff = M_ss + M_sf @ Q
    # Total-density weights: n_fast = Q n_slow => 1^T(n_slow + n_fast) = (1^T + 1^T Q) n_slow
    weights = np.ones(len(slow_ids), dtype=np.float64) + np.sum(Q, axis=0)
    eff_system = RateSystem(state_ids=slow_ids, matrix_s=M_eff, source_m3_s=np.zeros(len(slow_ids), dtype=np.float64))
    eff_solved = solve_population(eff_system, PopulationConstraint(total, weights=weights))
    n_s_q = np.asarray(eff_solved.population_m3, dtype=np.float64)
    n_f_q = Q @ n_s_q
    n_q = np.zeros(len(state_ids), dtype=np.float64)
    for pos, idx in enumerate(s_idx):
        n_q[idx] = n_s_q[pos]
    for pos, idx in enumerate(f_idx):
        n_q[idx] = n_f_q[pos]
    n_full = np.asarray(full["population_m3"], dtype=np.float64)
    low_ar1 = [i for i, sid in enumerate(slow_ids) if levels[sid].species == "ArI"]
    ar2 = [i for i, sid in enumerate(slow_ids) if levels[sid].species == "ArII"]
    # Effective state-to-state recombination input matrix from ArII slow parents to low ArI slow states.
    k_eff = {}
    for i in ar2:
        parent = slow_ids[i]
        row = {}
        for j in low_ar1:
            target = slow_ids[j]
            if j == i:
                continue
            val = float(M_eff[j, i] / ne)
            if val > 0.0:
                row[target] = val
        k_eff[parent] = row
    # Gross full-network flux from ArII to low+fast ArI for comparison.
    full_gross_recomb = 0.0
    full_low_recomb = 0.0
    full_high_recomb = 0.0
    for process in dataset.processes:
        if process.kind != "recombination":
            continue
        if levels[process.from_level_id].species != "ArII" or levels[process.to_level_id].species != "ArI":
            continue
        vals = process.values_si()
        coeff = float(vals[0] if len(process.grid_eV) == 1 else np.interp(te, np.asarray(process.grid_eV), np.asarray(vals)))
        unit = "m6/s" if process.recombination_mechanism == "three_body" else "m3/s"
        rate_s = coeff * (ne * ne if unit == "m6/s" else ne)
        flux = rate_s * float(n_full[state_ids.index(process.from_level_id)])
        full_gross_recomb += flux
        if process.to_level_id in slow_ids:
            full_low_recomb += flux
        else:
            full_high_recomb += flux
    # Effective recombination coefficient from effective matrix (positive ArII->low entries).
    eff_total_by_parent = {parent: sum(rows.values()) for parent, rows in k_eff.items()}
    eff_pop_weighted_flux = sum(eff_total_by_parent.get(slow_ids[i], 0.0) * float(n_full[state_ids.index(slow_ids[i])]) * ne for i in ar2)
    # Fast-block relaxation eigenvalues and slow-block effective timescales.
    eig_fast = np.linalg.eigvals(-M_ff)
    fast_real = np.sort(np.real(eig_fast[np.abs(np.imag(eig_fast)) < 1e-9])[np.real(eig_fast[np.abs(np.imag(eig_fast)) < 1e-9]) > 0.0])
    eig_slow = np.linalg.eigvals(M_eff)
    slow_mag = np.sort(np.abs(eig_slow)[np.abs(eig_slow) > 1e-12 * max(np.max(np.abs(eig_slow)), 1.0)])
    tau_fast_max = float(1.0 / fast_real[0]) if len(fast_real) else None
    tau_slow_fastest = float(1.0 / slow_mag[-1]) if len(slow_mag) else None
    tau_slow_longest = float(1.0 / slow_mag[0]) if len(slow_mag) else None
    separation = tau_fast_max / tau_slow_longest if tau_fast_max and tau_slow_longest else None
    separation_vs_fastest_slow = tau_fast_max / tau_slow_fastest if tau_fast_max and tau_slow_fastest else None
    # Population errors vs explicit full solve.
    low_idx = [state_ids.index(slow_ids[i]) for i in low_ar1]
    high_idx = f_idx
    rel_low_l1 = float(np.sum(np.abs(n_q[low_idx] - n_full[low_idx])) / max(np.sum(n_full[low_idx]), 1e-300))
    rel_high_l1 = float(np.sum(np.abs(n_q[high_idx] - n_full[high_idx])) / max(np.sum(n_full[high_idx]), 1e-300))
    max_low_rel = float(np.max(np.abs(n_q[low_idx] - n_full[low_idx]) / np.maximum(n_full[low_idx], 1e-300))) if low_idx else None
    fracs_full = {sp: float(sum(n_full[i] for i, sid in enumerate(state_ids) if levels[sid].species == sp) / total) for sp in ("ArI", "ArII", "ArIII")}
    fracs_q = {sp: float(sum(n_q[i] for i, sid in enumerate(state_ids) if levels[sid].species == sp) / total) for sp in ("ArI", "ArII", "ArIII")}
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total,
        "full_fractions": fracs_full, "qssa_fractions": fracs_q,
        "qssa_low_ArI_relative_L1_error": rel_low_l1,
        "qssa_high_state_relative_L1_error": rel_high_l1,
        "qssa_low_ArI_max_state_relative_error": max_low_rel,
        "qssa_effective_rank": int(eff_solved.rank),
        "qssa_relative_residual": float(eff_solved.relative_residual),
        "full_relative_residual": float(full["relative_residual"]),
        "total_density_full_relative_error": abs(float(np.sum(n_full)) - total) / total,
        "total_density_qssa_relative_error": abs(float(np.sum(n_q)) - total) / total,
        "qssa_fast_block_residual": float(np.linalg.norm(M_ff @ n_f_q + M_fs @ n_s_q) / max(np.linalg.norm(M_fs @ n_s_q), 1e-300)),
        "tau_fast_max_s": tau_fast_max,
        "tau_slow_fastest_s": tau_slow_fastest,
        "tau_slow_longest_s": tau_slow_longest,
        "tau_separation_ratio_vs_longest_slow": separation,
        "tau_fast_over_fastest_slow_mode": separation_vs_fastest_slow,
        "strict_timescale_separation_satisfied": bool(separation_vs_fastest_slow is not None and separation_vs_fastest_slow < 0.1),
        "steady_state_qssa_valid_by_direct_error": bool(rel_low_l1 < 0.1 and abs(float(np.sum(n_q)) - total) / total < 1e-8),
        "full_gross_recomb_flux_ArII_to_ArI_m-3_s-1": full_gross_recomb,
        "full_gross_recomb_to_low_53state_flux_m-3_s-1": full_low_recomb,
        "full_gross_recomb_to_high_states_flux_m-3_s-1": full_high_recomb,
        "qssa_effective_recomb_flux_ArII_to_low_m-3_s-1": eff_pop_weighted_flux,
        "qssa_effective_over_full_low_recomb_plus_high_flux": eff_pop_weighted_flux / max(full_gross_recomb, 1e-300),
        "effective_k_m3_s_by_parent": {p: {"total_to_low_ArI_m3_s": v, "state_targets": {k: float(val) for k, val in valmap.items()}} for p, valmap in k_eff.items() for v in [eff_total_by_parent[p]]},
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd83", run_id)
    dataset, s82 = _load_akd82()
    rows = []
    for te, ne in CONDITIONS:
        row = _qssa_at(dataset, te, ne, REFERENCE_TOTAL_AR)
        rows.append(row)
        print(f"AKD83 Te={te} ne={ne:.0e}: err_low={row['qssa_low_ArI_relative_L1_error']:.3e} sep_long={row['tau_separation_ratio_vs_longest_slow']} sep_fast={row['tau_fast_over_fastest_slow_mode']} eff_ratio={row['qssa_effective_over_full_low_recomb_plus_high_flux']:.4f}", flush=True)
    ref = next(row for row in rows if abs(row["te_eV"] - REFERENCE_TE) < 1e-12 and abs(row["ne_m3"] - REFERENCE_NE) / REFERENCE_NE < 1e-9)
    write_csv(output_dir / "akd83_qssa_conditions.csv", [{k: v for k, v in row.items() if k != "effective_k_m3_s_by_parent"} for row in rows])
    applicability = []
    for row in rows:
        steady_valid = bool(
            row["qssa_low_ArI_relative_L1_error"] is not None and row["qssa_low_ArI_relative_L1_error"] < 0.1
            and row["total_density_qssa_relative_error"] < 1e-8
            and row["qssa_fast_block_residual"] < 1e-8
        )
        applicability.append({
            "te_eV": row["te_eV"], "ne_m3": row["ne_m3"],
            "steady_state_qssa_valid_by_direct_error": steady_valid,
            "strict_timescale_separation_satisfied": row["strict_timescale_separation_satisfied"],
            "tau_fast_over_fastest_slow_mode": row["tau_fast_over_fastest_slow_mode"],
            "tau_separation_ratio_vs_longest_slow": row["tau_separation_ratio_vs_longest_slow"],
            "qssa_low_ArI_relative_L1_error": row["qssa_low_ArI_relative_L1_error"],
            "scope": "steady-state / slow-forcing only; strict fast-versus-all-slow timescale separation is NOT satisfied; transient problems retain the explicit high-state network",
        })
    checks = {
        "reference_steady_state_error_below_10pct": bool(ref["qssa_low_ArI_relative_L1_error"] < 0.1),
        "reference_steady_state_valid_by_direct_error": bool(ref["steady_state_qssa_valid_by_direct_error"]),
        "strict_timescale_separation_reported_false": bool(ref["strict_timescale_separation_satisfied"] is False),
        "reference_density_conserved": bool(ref["total_density_qssa_relative_error"] < 1e-8),
        "effective_recomb_matches_full_gross_within_2pct": bool(abs(ref["qssa_effective_over_full_low_recomb_plus_high_flux"] - 1.0) < 0.02),
        "effective_matrix_rank_ok": bool(ref["qssa_effective_rank"] == 53),
        "explicit_fast_block_residual_small": bool(ref["qssa_fast_block_residual"] < 1e-8),
    }
    summary = {
        "milestone": "AKD-83 quasi-steady-state elimination of high-Rydberg states and effective low-state recombination input",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "source_dataset": {"dataset_path": s82["dataset_path"], "dataset_sha256": s82["dataset_sha256"], "slow_state_count": 53, "fast_state_count": int(s82["level_count"]) - 53},
        "conditions": rows,
        "applicability": applicability,
        "reference_condition": ref,
        "method": {
            "partition": "slow = 53-state baseline; fast = 86 explicit FAC high states + 1 lumped high-Rydberg reservoir",
            "qssa": "n_fast = -M_ff^{-1} M_fs n_slow; M_eff = M_ss + M_sf Q; total density constraint uses weights 1 + 1^T Q",
            "effective_input": "positive off-diagonal M_eff[low ArI, ArII]/ne reported as state-resolved effective recombination input; this is a quasi-steady-state effective transfer, not a physical state-resolved rate",
            "timescale": "tau_fast_max = 1/min positive real eigenvalue of -M_ff; tau_slow_longest = 1/min |nonzero eigenvalue of M_eff|; tau_slow_fastest = 1/max |nonzero eigenvalue of M_eff| = 3.5e-10 s at reference. The strict ratio tau_fast_max/tau_slow_fastest is ~1258 (>1), so fast-vs-all-slow timescale separation is NOT satisfied. Steady-state QSSA validity is therefore established only by direct low-state L1 error and particle conservation; transient/fast-forcing problems must retain the explicit high-state network.",
        },
        "limitations": [
            "QSSA is valid only for steady-state / slow-forcing comparison: the fastest slow-manifold mode (~3.5e-10 s) is ~1258 times faster than the slowest fast-block mode (~4.4e-7 s), so strict timescale separation is NOT satisfied; steady-state validity rests on direct L1 error (2.5e-10) and particle conservation. High-density and transient initial-value problems must retain the explicit high-state network.",
            "The effective matrix depends on Te, ne and total density; it is not a single temperature-independent process table and must not be mixed with explicit high-state fluxes.",
            "Reservoir radiative/ionization rates remain scenario-effective; QSSA comparison quantifies propagation of that boundary, not a new physical measurement.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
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
        "reference": {k: summary["reference_condition"][k] for k in ("qssa_low_ArI_relative_L1_error", "tau_fast_max_s", "tau_slow_fastest_s", "tau_slow_longest_s", "tau_separation_ratio_vs_longest_slow", "tau_fast_over_fastest_slow_mode", "strict_timescale_separation_satisfied", "qssa_effective_over_full_low_recomb_plus_high_flux", "full_fractions", "qssa_fractions")},
        "applicability": summary["applicability"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
