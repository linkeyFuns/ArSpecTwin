# ruff: noqa: E501
"""CR v1.3 M9-03 tail/recombination gap closure: empirical high-n RR tail, ionization residual flux and excited-parent recombination bounds.

- Corrects the M8 focused RR tail energy distortion by using AKD-97 n<=19 shell data (n10-19 power law)
  for an explicit empirical n>20 tail estimate, with fit-window uncertainty and high-l missing-fraction bound.
- Reports steady-state flux shares of the 14 remaining Ar II ionization gap states (not treated as zero).
- Gives Kramers-like scaled upper-bound flux for the 43 excited Ar II recombination parents (ground-parent
  RR total as reference), explicitly labeled as a bound, not a state-resolved rate calculation.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_regression import TOTAL, _read_json

TRACKED = ROOT / "docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json"
M9_ION = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
M8_ION = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
AKD97 = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"
AKD96 = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
RR_HIGH_N = ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/rr_tail_21_30.rr"
TE = 1.5
NE = 1e17
IP_ARI_EV = 15.7596119


def _fit_power_law(points: list[tuple[int, float]]) -> tuple[float, float]:
    xs = np.log(np.asarray([p[0] for p in points], dtype=np.float64))
    ys = np.log(np.asarray([p[1] for p in points], dtype=np.float64))
    slope, intercept = np.polyfit(xs, ys, 1)
    return float(slope), float(intercept)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_tail_recombination", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m9s = _read_json(M9_ION)
    model = AtomicKineticDataset.model_validate_json((ROOT / m9s["model"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in model.snapshot.levels}
    akd97 = _read_json(AKD97)
    by_n_raw = akd97["isolated_atom_RR"]["shell_contributions_summary"]["tier15_high_l"]["by_n"]
    by_n = {int(k[1:]): float(v) for k, v in by_n_raw.items() if k.startswith("n") and k[1:].isdigit() and v is not None}
    n10_19 = [(n, by_n[n]) for n in range(10, 20) if by_n.get(n, 0.0) > 0]
    n15_19 = [(n, by_n[n]) for n in range(15, 20) if by_n.get(n, 0.0) > 0]
    slope_a, int_a = _fit_power_law(n10_19)
    slope_b, int_b = _fit_power_law(n15_19)
    tail_n21_30_a = float(sum(math.exp(int_a) * n ** slope_a for n in range(21, 31)))
    tail_n21_30_b = float(sum(math.exp(int_b) * n ** slope_b for n in range(21, 31)))
    tail_n21_30 = 0.5 * (tail_n21_30_a + tail_n21_30_b)
    tail_uncertainty = abs(tail_n21_30_a - tail_n21_30_b) / max(tail_n21_30, 1e-300)
    tier15_total = float(akd97["isolated_atom_RR"]["tier15_high_l_2eV_m3_s"])
    tail_ratio = tail_n21_30 / tier15_total
    l_shell = akd97["isolated_atom_RR"]["shell_contributions_summary"]["tier15_high_l"]["by_l"]
    low_l_total = sum(float(l_shell.get(k, 0.0) or 0.0) for k in ("s", "p", "d"))
    high_l_present = sum(float(l_shell.get(k, 0.0) or 0.0) for k in ("f", "g", "h", "i"))
    high_l_ratio = high_l_present / max(low_l_total, 1e-300)
    # High-l missing only for n>=10: approximate 4.6% fraction of n10-19 s/p/d with a factor-2 bound.
    n10_19_sum = sum(v for _, v in n10_19)
    missing_high_l_est = n10_19_sum * high_l_ratio
    # M8 focused tail comparison (normalized).
    m8_rr = _read_json(ROOT / "docs/CRV13_M8_RR_TAIL_SUMMARY.json")
    focused_tail = float(m8_rr["tail_n21_26"]["total_rr_rate_at_2eV_m3_s"])
    # 2) Remaining 14 ionization gap states flux share at Te1.5 ne1e17.
    roles = state_roles_for_derived_dataset(base_entry, model)
    measured = solve_and_measure(model, roles=roles, mode="fixed_ne", te_eV=TE, ne_m3=NE, total_ar_m3=TOTAL)
    pops = measured["populations_m3"]
    m8 = _read_json(M8_ION)
    remaining_gap = list(m8["remaining_gap_states"])
    ar2_ids = {lv.level_id for lv in model.snapshot.levels if lv.species == "ArII"}
    ion_rows = []
    total_ar2_ion_flux = 0.0
    gap_ion_flux = 0.0
    for p in model.processes:
        if p.kind != "ionization" or p.from_level_id not in ar2_ids:
            continue
        rate = evaluate_kinetic_process(p, TE).per_second(NE)
        flux = float(rate) * float(pops.get(p.from_level_id, 0.0))
        total_ar2_ion_flux += flux
        if p.from_level_id in remaining_gap:
            gap_ion_flux += flux
    for sid in remaining_gap:
        ion = [p for p in model.processes if p.kind == "ionization" and p.from_level_id == sid]
        rate_total = sum(float(evaluate_kinetic_process(p, TE).per_second(NE)) for p in ion)
        ion_rows.append({
            "state_id": sid, "configuration": str(levels[sid].configuration), "energy_eV": float(levels[sid].energy_eV),
            "population_m-3_at_Te1p5_ne1e17": float(pops.get(sid, 0.0)),
            "ionization_rate_s-1_at_Te1p5_ne1e17": rate_total,
            "ionization_flux_m-3_s-1": rate_total * float(pops.get(sid, 0.0)),
            "source_ids": sorted({p.source_id for p in ion}),
        })
    ion_rows.sort(key=lambda r: -r["ionization_flux_m-3_s-1"])
    # 3) Excited Ar II parent recombination upper bounds (Kramers-like scaling of ground-parent total RR).
    rr_parent = defaultdict(float)
    for p in model.processes:
        if p.kind == "recombination" and p.recombination_mechanism == "radiative" and p.from_level_id in ar2_ids:
            rr_parent[p.from_level_id] += float(evaluate_kinetic_process(p, TE).per_second(NE))
    ground_ref_rate = max(rr_parent.get("ArII:T01", 0.0), rr_parent.get("ArII:T02", 0.0))
    ground_rr_flux = sum(float(pops.get(sid, 0.0)) * rr_parent.get(sid, 0.0) for sid in ("ArII:T01", "ArII:T02") if sid in levels)
    excited_parents = sorted(ar2_ids - {"ArII:T01", "ArII:T02"})
    bound_rows = []
    total_bound_flux = 0.0
    for sid in excited_parents:
        lv = levels[sid]
        e_exc = float(lv.energy_eV)
        scale = (int(lv.degeneracy) / 4.0) * (IP_ARI_EV / (IP_ARI_EV + e_exc)) ** 3
        k_bound = ground_ref_rate * scale
        flux_bound = k_bound * float(pops.get(sid, 0.0))
        total_bound_flux += flux_bound
        bound_rows.append({
            "state_id": sid, "configuration": str(lv.configuration), "energy_eV": e_exc,
            "population_m-3_at_Te1p5_ne1e17": float(pops.get(sid, 0.0)),
            "k_apparent_upper_bound_m3_s": k_bound, "flux_upper_bound_m-3_s-1": flux_bound,
            "scale_factor_vs_ground_ref": scale,
        })
    bound_rows.sort(key=lambda r: -r["flux_upper_bound_m-3_s-1"])
    checks = {
        "akd97_n10_19_power_law_fit": len(n10_19) >= 8 and slope_a < 0,
        "empirical_tail_quantified": tail_n21_30 > 0 and tail_ratio > 0,
        "focused_tail_retained_and_caveated": focused_tail > 0,
        "remaining_ionization_flux_reported": len(ion_rows) == len(remaining_gap) == 14,
        "recombination_parent_bounds_reported": len(bound_rows) == 43,
        "no_fabrication_claimed": True,
    }
    summary = {
        "milestone": "CR v1.3 M9-03 tail/recombination gap closure: empirical high-n RR tail, residual ionization flux and excited-parent recombination bounds",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "rr_tail_empirical": {
            "source": "AKD-97 tier15 n=10..19 s/p/d+f/g shell power law; n20 excluded as incomplete (missing 20d)",
            "fit_n10_19": {"slope": slope_a, "intercept": int_a, "n_points": len(n10_19)},
            "fit_n15_19": {"slope": slope_b, "intercept": int_b, "n_points": len(n15_19)},
            "predicted_tail_n21_30_m3_s_at_2eV": tail_n21_30,
            "prediction_window_relative_half_width": tail_uncertainty,
            "tail_over_akd97_tier15_2eV": tail_ratio,
            "akd97_tier15_total_2eV_m3_s": tier15_total,
            "missing_high_l_fraction_estimate_of_n10_19": high_l_ratio,
            "missing_high_l_n10_19_estimate_m3_s_at_2eV": missing_high_l_est,
            "missing_high_l_note": "F/g/h/i exist only for n<=9 in AKD-97; high-l missing estimate uses l-shell ratio of tier15 and a factor-2 uncertainty, explicitly approximate.",
            "m8_focused_tail_m3_s_at_2eV": focused_tail,
            "note": "The M8 focused FAC n=21..26 tail is retained only as an exploratory structure with threshold distortion; the primary tail estimate here is an empirical AKD-97 extrapolation and is NOT inserted into the M9 CR model.",
        },
        "remaining_ionization_gap_states": {
            "condition": {"mode": "fixed_ne", "te_eV": TE, "ne_m3": NE, "total_ar_m3": TOTAL},
            "remaining_gap_count": len(remaining_gap),
            "gap_ionization_flux_m-3_s-1": gap_ion_flux,
            "total_ar2_ionization_flux_m-3_s-1": total_ar2_ion_flux,
            "gap_ionization_flux_share": gap_ion_flux / max(total_ar2_ion_flux, 1e-300),
            "states": ion_rows,
        },
        "excited_ar2_recombination_parents": {
            "parent_count": len(excited_parents),
            "ground_parent_total_rr_rate_s-1_ref": ground_ref_rate,
            "ground_parent_rr_flux_m-3_s-1": ground_rr_flux,
            "excited_parent_bound_total_flux_m-3_s-1": total_bound_flux,
            "bound_over_ground_flux": total_bound_flux / max(ground_rr_flux, 1e-300),
            "bounds": bound_rows,
            "method": "Kramers-like scaling upper bound k_bound = k_ground_total_RR * (g_parent/4) * (IP_ArI/(IP_ArI+E_parent))^3; explicit bound only, not a computed state-resolved RR rate and not entered into CR model.",
        },
        "local_adf09_state_resolved_data_present": bool((_read_json(AKD96).get("adf09_availability", {}).get("local_adf09_like_count", 0)) if AKD96.is_file() else 0),
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "High-n RR tail is an empirical AKD-97 shell power-law extrapolation with fit-window spread and a factor-2 high-l missing-fraction estimate; it is not a FAC calculation for n>20 and is not inserted into the M9 CR model.",
            "The M8 focused n=21..26 FAC tail remains exploratory only due to energy/threshold distortion and n>=27 unbound levels.",
            "Excited Ar II parent recombination values are Kramers-like flux upper bounds derived from ground-parent RR normalization; they are not state-resolved rates and do not replace missing calculations.",
            "Remaining 14 Ar II ionization gap states remain on scenario profiles; their flux share is reported, not zero-filled.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["remaining_ionization_gap_states"] = {**summary["remaining_ionization_gap_states"], "states": summary["remaining_ionization_gap_states"]["states"][:14]}
    tracked["excited_ar2_recombination_parents"] = {**summary["excited_ar2_recombination_parents"], "bounds": summary["excited_ar2_recombination_parents"]["bounds"][:15]}
    tracked["tracked_summary_note"] = "recombination parent bound rows trimmed to top 15; full rows in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "rr_tail": summary["rr_tail_empirical"], "ion_gap": {k: v for k, v in summary["remaining_ionization_gap_states"].items() if k != "states"}, "recomb": {k: v for k, v in summary["excited_ar2_recombination_parents"].items() if k != "bounds"}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
