# ruff: noqa: E501
"""CR v1.3 M7-03 block-line identification and decomposition at fixed Te=1.5 eV, ne=1e17 m^-3.

Finds the visible main line with the largest M5E20 -> M6E20 relative radiance change, then decomposes
its upper-level population change using an exact linear-response/adjoint decomposition over the
difference rate matrix (new M6 CE channels + M6A ArII/ArIII repair) and reports gross source/sink
terms (excitation, collisional deexcitation, radiative cascade, recombination, ionization).
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    _dataset_component_matrices,
    _dataset_matrix,
    solve_cr_condition,
)
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process, evaluate_radiative_rate
from arspectwin.simulate.cr_metrics import compute_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M7_LINE_BLOCKING_SUMMARY.json"
M5_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M6_ASSEMBLY = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
TE = 1.5
NE = 1e17
TOTAL = 1e18
FG_CONFIGS = {"3p5.5g1", "3p5.6f1", "3p5.6g1", "3p5.6h1", "3p5.7f1", "3p5.7g1", "3p5.7h1", "3p5.7i1", "3p5.8f1", "3p5.8g1", "3p5.9f1", "3p5.9g1"}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _state_class(level: Any) -> str:
    conf = str(level.configuration)
    if level.species != "ArI":
        return str(level.species)
    if "superlevel" in conf:
        return "SUPER"
    if level.level_id.startswith("ArI:T") and int(level.level_id[-2:]) <= 15:
        return "LOW"
    if conf in FG_CONFIGS:
        return "FG"
    if level.level_id.startswith("ArI:CRV13_"):
        import re
        match = re.fullmatch(r"3p5\.(\d+)([spd])1", conf)
        if match:
            return "SPD11" if int(match.group(1)) <= 15 else "SPD20"
    return "OTHER"


def _process_group(proc: Any, level_classes: dict[str, str], m5_values: dict[str, np.ndarray] | None = None) -> str:
    if proc.process_id.startswith("crv13_m6_fac_"):
        c1, c2 = level_classes[proc.from_level_id], level_classes[proc.to_level_id]
        if {c1, c2} == {"SPD11", "SPD20"}:
            return "m6_spd_cross"
        if c1 == "FG" and c2 == "FG":
            return "m6_fg_internal"
        if (c1 == "FG" and c2 in ("SPD11", "SPD20")) or (c2 == "FG" and c1 in ("SPD11", "SPD20")):
            return "m6_fgspd"
        if c1 == "LOW" and c2 == "LOW":
            return "m6_low"
        return "m6_other"
    if m5_values is not None:
        old = m5_values.get(proc.process_id)
        if old is None or old.shape != np.asarray(proc.values).shape or not np.array_equal(old, np.asarray(proc.values)):
            return "m6a_ar2_ar3_db_repair"
    return "other"


def _solve_constrained(matrix: np.ndarray, total: float, reference: np.ndarray | None = None) -> tuple[np.ndarray, int]:
    n = matrix.shape[0]
    best = None
    for dropped in range(n - 1, max(-1, n - 40), -1):
        constrained = matrix.copy()
        constrained[dropped, :] = 1.0
        rhs = np.zeros(n, dtype=np.float64)
        rhs[dropped] = total
        try:
            population = np.linalg.solve(constrained, rhs)
        except np.linalg.LinAlgError:
            continue
        if not np.all(np.isfinite(population)) or np.any(population < -1e-10 * total):
            continue
        population = np.maximum(population, 0.0)
        residual = float(np.linalg.norm(matrix @ population) / max(np.linalg.norm(matrix) * total, 1e-300))
        error = residual if reference is None else float(np.max(np.abs(population - reference)) / max(np.max(reference), 1e-300))
        if best is None or error < best[0]:
            best = (error, population, dropped, residual)
    if best is None:
        raise ValueError("failed to solve constrained rate matrix")
    return best[1], int(best[2])


def _gross_terms(dataset: AtomicKineticDataset, pops: dict[str, float], te: float, ne: float) -> dict[str, float]:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    terms = defaultdict(float)
    low_ids = {lv.level_id for lv in dataset.snapshot.levels if lv.species == "ArI" and lv.level_id.startswith("ArI:T") and int(lv.level_id[-2:]) <= 15}
    for proc in dataset.processes:
        rate = evaluate_kinetic_process(proc, te).per_second(ne)
        flux = rate * pops.get(proc.from_level_id, 0.0)
        if proc.kind == "excitation":
            terms[f"excitation_to_{'low' if proc.to_level_id in low_ids else 'high'}_from_{'low' if proc.from_level_id in low_ids else 'high'}"] += flux
        elif proc.kind == "deexcitation":
            terms[f"deexcitation_from_{'low' if proc.from_level_id in low_ids else 'high'}"] += flux
        elif proc.kind == "ionization":
            terms[f"ionization_from_{levels[proc.from_level_id].species}"] += flux
        elif proc.kind == "recombination":
            terms[f"recombination_{proc.recombination_mechanism}_to_{'low' if proc.to_level_id in low_ids else 'high'}"] += flux
    for tr in dataset.snapshot.transitions:
        flux = evaluate_radiative_rate(tr).coefficient_si * pops.get(tr.upper_level_id, 0.0)
        terms["radiative_all_to_low" if tr.lower_level_id in low_ids else "radiative_all_to_high"] += flux
    return {key: float(value) for key, value in terms.items()}


def _upper_state_flows(dataset: AtomicKineticDataset, upper: str, pops: dict[str, float], te: float, ne: float) -> dict[str, float]:
    flows = defaultdict(float)
    for proc in dataset.processes:
        if proc.from_level_id != upper and proc.to_level_id != upper:
            continue
        rate = evaluate_kinetic_process(proc, te).per_second(ne)
        if proc.to_level_id == upper:
            flows[f"in_{proc.kind}_{proc.recombination_mechanism or ''}".rstrip("_")] += rate * pops.get(proc.from_level_id, 0.0)
        else:
            flows[f"out_{proc.kind}_{proc.recombination_mechanism or ''}".rstrip("_")] += rate * pops.get(upper, 0.0)
    for tr in dataset.snapshot.transitions:
        if tr.lower_level_id == upper:
            flows["in_radiative_cascade"] += evaluate_radiative_rate(tr).coefficient_si * pops.get(tr.upper_level_id, 0.0)
        elif tr.upper_level_id == upper:
            flows["out_radiative_spontaneous"] += evaluate_radiative_rate(tr).coefficient_si * pops.get(upper, 0.0)
    return {key: float(value) for key, value in flows.items()}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_line_blocking", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m5 = _load(M5_ASSEMBLY)
    m6 = _load(M6_ASSEMBLY)
    m5e20 = AtomicKineticDataset.model_validate_json((ROOT / m5["models"]["M5E20_hh_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    m6e20 = AtomicKineticDataset.model_validate_json((ROOT / m6["models"]["M6E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    roles5 = state_roles_for_derived_dataset(base_entry, m5e20)
    roles6 = state_roles_for_derived_dataset(base_entry, m6e20)
    measured5 = solve_and_measure(m5e20, roles=roles5, mode="fixed_ne", te_eV=TE, ne_m3=NE, total_ar_m3=TOTAL)
    measured6 = solve_and_measure(m6e20, roles=roles6, mode="fixed_ne", te_eV=TE, ne_m3=NE, total_ar_m3=TOTAL)
    metrics5 = compute_cr_metrics(m5e20, solve_cr_condition(m5e20, mode="fixed_ne", te_eV=TE, total_ar_m3=TOTAL, ne_m3=NE), roles5)
    metrics6 = compute_cr_metrics(m6e20, solve_cr_condition(m6e20, mode="fixed_ne", te_eV=TE, total_ar_m3=TOTAL, ne_m3=NE), roles6)
    line_rows = []
    main_ids = {row["transition_id"] for row in metrics5["main_lines"]} | {row["transition_id"] for row in metrics6["main_lines"]}
    for tid in sorted(main_ids):
        r5 = float(metrics5["visible_line_radiances_W_m2_sr"].get(tid, 0.0))
        r6 = float(metrics6["visible_line_radiances_W_m2_sr"].get(tid, 0.0))
        if r5 <= 0 or r6 <= 0:
            continue
        rel = (r6 - r5) / r5
        line_rows.append({"transition_id": tid, "radiance_m5_W_m2_sr": r5, "radiance_m6_W_m2_sr": r6, "signed_relative_change": rel, "abs_relative_change": abs(rel)})
    line_rows.sort(key=lambda item: -item["abs_relative_change"])
    worst = line_rows[0]
    transitions = {tr.transition_id: tr for tr in m5e20.snapshot.transitions}
    trans = transitions.get(worst["transition_id"])
    if trans is None:
        transitions = {tr.transition_id: tr for tr in m6e20.snapshot.transitions}
        trans = transitions[worst["transition_id"]]
    upper_sid, lower_sid = trans.upper_level_id, trans.lower_level_id
    levels = {lv.level_id: lv for lv in m6e20.snapshot.levels}
    pops5 = {sid: float(measured5["populations_m3"][sid]) for sid in measured5["populations_m3"]}
    pops6 = {sid: float(measured6["populations_m3"][sid]) for sid in measured6["populations_m3"]}
    # matrices on identical state ordering
    ids5, comp5 = _dataset_component_matrices(m5e20, TE)
    ids6, comp6 = _dataset_component_matrices(m6e20, TE)
    if tuple(ids5) != tuple(ids6):
        common = [sid for sid in ids5 if sid in set(ids6)]
        order6 = {sid: i for i, sid in enumerate(ids6)}
        ids6 = tuple(common)
        ids5 = tuple(common)
        for unit in comp6:
            comp6[unit] = comp6[unit][np.ix_([order6[s] for s in common], [order6[s] for s in common])]
        for unit in comp5:
            order5 = {sid: i for i, sid in enumerate(_dataset_component_matrices(m5e20, TE)[0])}
            comp5[unit] = comp5[unit][np.ix_([order5[s] for s in common], [order5[s] for s in common])]
    state_ids = tuple(ids5)
    nstate = len(state_ids)
    idx = {sid: i for i, sid in enumerate(state_ids)}
    M5 = _dataset_matrix(comp5, NE)
    M6 = _dataset_matrix(comp6, NE)
    ref5 = np.asarray([pops5[sid] for sid in state_ids], dtype=np.float64)
    ref6 = np.asarray([pops6[sid] for sid in state_ids], dtype=np.float64)
    n5, dropped5 = _solve_constrained(M5, TOTAL, ref5)
    n6, dropped6 = _solve_constrained(M6, TOTAL, ref6)
    if dropped5 != dropped6:
        n6, _ = _solve_constrained(M6, TOTAL, ref6)
    constrained6 = M6.copy()
    constrained6[dropped5, :] = 1.0
    constrained5 = M5.copy()
    constrained5[dropped5, :] = 1.0
    dA = constrained6 - constrained5
    uidx = idx[upper_sid]
    # adjoint for upper-state population response: A6^T w = e_u
    rhs_adj = np.zeros(nstate, dtype=np.float64)
    rhs_adj[uidx] = 1.0
    adjoint = np.linalg.solve(constrained6.T, rhs_adj)
    total_response = float(adjoint @ (-(dA @ n5)))
    # per-process contributions
    m5_proc = {p.process_id: np.asarray(p.values, dtype=np.float64) for p in m5e20.processes}
    m6_proc = {p.process_id: p for p in m6e20.processes}
    level_classes = {lv.level_id: _state_class(lv) for lv in m6e20.snapshot.levels}
    group_contrib = defaultdict(float)
    direct_contrib = defaultdict(float)
    process_contrib = []
    for pid, proc in m6_proc.items():
        old = m5_proc.get(pid)
        if old is not None and old.shape == np.asarray(proc.values).shape and np.array_equal(old, np.asarray(proc.values)):
            continue
        old_rate = 0.0
        if old is not None:
            old_proc = next(p for p in m5e20.processes if p.process_id == pid)
            old_rate = evaluate_kinetic_process(old_proc, TE).per_second(NE)
        new_rate = evaluate_kinetic_process(proc, TE).per_second(NE)
        drate = new_rate - old_rate
        frm, to = proc.from_level_id, proc.to_level_id
        if frm not in idx or to not in idx:
            continue
        fi, ti = idx[frm], idx[to]
        term_to = adjoint[ti] * n5[fi] if ti != dropped5 else 0.0
        term_from = adjoint[fi] * n5[fi] if fi != dropped5 else 0.0
        contribution = -drate * float(term_to - term_from)
        group = _process_group(proc, level_classes, m5_proc)
        group_contrib[group] += contribution
        if frm == upper_sid or to == upper_sid:
            direct_contrib[group] += contribution
        process_contrib.append({"process_id": pid, "group": group, "delta_frequency_s-1_at_Te1p5": float(drate), "population_contribution_m-3": contribution})
    process_contrib.sort(key=lambda item: -abs(item["population_contribution_m-3"]))
    flows5 = _upper_state_flows(m5e20, upper_sid, pops5, TE, NE)
    flows6 = _upper_state_flows(m6e20, upper_sid, pops6, TE, NE)
    gross5 = _gross_terms(m5e20, pops5, TE, NE)
    gross6 = _gross_terms(m6e20, pops6, TE, NE)
    gross_keys = sorted(set(gross5) | set(gross6))
    mass_balance = {
        "upper_state": upper_sid,
        "m5_population_m3": pops5[upper_sid], "m6_population_m3": pops6[upper_sid],
        "population_signed_change_m3": pops6[upper_sid] - pops5[upper_sid],
        "population_signed_relative_change": (pops6[upper_sid] - pops5[upper_sid]) / pops5[upper_sid],
        "m5_upper_flows": flows5, "m6_upper_flows": flows6,
        "upper_flow_deltas": {k: flows6.get(k, 0.0) - flows5.get(k, 0.0) for k in sorted(set(flows5) | set(flows6))},
    }
    checks = {
        "worst_line_relative_change_matches_regression": abs(worst["signed_relative_change"]) > 0.3,
        "linear_response_sums_to_population_change": abs(total_response - float(n6[uidx] - n5[uidx])) < 1e-6 * max(abs(float(n6[uidx])), 1e-300),
        "group_contributions_sum": abs(sum(group_contrib.values()) - float(n6[uidx] - n5[uidx])) < 1e-6 * max(abs(float(n6[uidx])), 1e-300),
        "solver_population_matches_constrained_solve": float(np.max(np.abs(n5 - ref5)) / max(np.max(ref5), 1e-300)) < 1e-6 and float(np.max(np.abs(n6 - ref6)) / max(np.max(ref6), 1e-300)) < 1e-6,
    }
    summary = {
        "milestone": "CR v1.3 M7-03 main blocking line identification and exact linear-response decomposition at Te=1.5 ne=1e17",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "condition": {"mode": "fixed_ne", "te_eV": TE, "ne_m3": NE, "total_ar_m3": TOTAL},
        "main_line_changes": line_rows,
        "worst_line": worst,
        "worst_line_transition": {"transition_id": trans.transition_id, "upper": upper_sid, "lower": lower_sid, "upper_configuration": str(levels[upper_sid].configuration), "lower_configuration": str(levels[lower_sid].configuration), "einstein_a_s": float(trans.einstein_a_s)},
        "upper_state_decomposition": mass_balance,
        "linear_response_decomposition": {
            "population_change_total_m3": float(n6[uidx] - n5[uidx]),
            "adjoint_response_total_m3": total_response,
            "group_contributions_m3": {k: float(v) for k, v in sorted(group_contrib.items(), key=lambda item: -abs(item[1]))},
            "direct_contributions_involving_upper_m3": {k: float(v) for k, v in sorted(direct_contrib.items(), key=lambda item: -abs(item[1]))},
            "top_processes": process_contrib[:20],
        },
        "gross_terms_m5": gross5, "gross_terms_m6": gross6,
        "gross_term_deltas": {key: float(gross6.get(key, 0.0) - gross5.get(key, 0.0)) for key in gross_keys},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Decomposition uses first-order exact linear response about the M5/M6 difference rate matrix at fixed Te/ne; it attributes population change to added/changed processes through the full steady-state resolvent (including indirect cascade/reionization redistribution).",
            "Gross flow terms are evaluated with each model's own steady-state populations and are not additive contributions to population change.",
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
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "worst_line": summary["worst_line"], "upper": summary["worst_line_transition"],
        "population": summary["upper_state_decomposition"],
        "decomposition": summary["linear_response_decomposition"],
        "gross_deltas": summary["gross_term_deltas"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
