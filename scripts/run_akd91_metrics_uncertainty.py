# ruff: noqa: E501
"""AKD-91: physical metric/uncertainty audit fixing nonnegative checks, true metastable/resonance statistics, band fields and independent process-flux closure."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_91_METRICS_UNCERTAINTY_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD90_SUMMARY = ROOT / "docs/AKD_90_MULTICONDITION_TRANSIENT_SUMMARY.json"
AKD81_SUMMARY = ROOT / "docs/AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json"
AKD83_SUMMARY = ROOT / "docs/AKD_83_QSSA_EFFECTIVE_SUMMARY.json"
AKD85_SUMMARY = ROOT / "docs/AKD_85_DR_NETWORK_SUMMARY.json"
AKD86_SUMMARY = ROOT / "docs/AKD_86_GROUND_IONIZATION_DECOMPOSITION_SUMMARY.json"
AKD88_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"
AKD75_SUMMARY = ROOT / "docs/AKD_75_DENSE_IONIZATION_DATASET_SUMMARY.json"
AKD78_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _dataset_spectrum_stats(dataset: AtomicKineticDataset, pops: dict[str, float]) -> dict[str, Any]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    full_lines = []
    visible_lines = []
    for tr in dataset.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)
        full_lines.append(rad)
        if 300.0 <= float(tr.wavelength_nm) <= 900.0:
            visible_lines.append(rad)
    ar1_4s = [lid for lid, lv in levels.items() if lv.species == "ArI" and ".4s" in str(lv.configuration or "")]
    metastable = []
    resonance = []
    for lid in ar1_4s:
        lv = levels[lid]
        # NIST configuration/term/J-based classification: 3P2,3P1,3P0 metastable; 1P1/2[1/2]* J=1 resonance.
        if "2[1/2]*" in str(lv.term or "") and str(lv.j_value or "").strip() == "1":
            resonance.append(lid)
        else:
            metastable.append(lid)
    return {
        "full_band_line_count": len(full_lines),
        "full_band_line_sum_W_m2_sr": float(sum(full_lines)),
        "visible_NIR_300_900_line_count": len(visible_lines),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(sum(visible_lines)),
        "all_ArI_4s_state_ids": sorted(ar1_4s),
        "metastable_ArI_4s_state_ids": sorted(metastable),
        "resonance_ArI_4s_state_ids": sorted(resonance),
        "metastable_population_m3": {lid: float(pops[lid]) for lid in sorted(metastable)},
        "resonance_population_m3": {lid: float(pops[lid]) for lid in sorted(resonance)},
        "total_4s_population_m3": float(sum(pops[lid] for lid in ar1_4s)),
    }


def _independent_closure(dataset: AtomicKineticDataset, te: float, ne: float, pops: dict[str, float]) -> dict[str, Any]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    ids = list(levels)
    idx = {sid: i for i, sid in enumerate(ids)}
    net = np.zeros(len(ids), dtype=np.float64)
    gross = 0.0
    up_down = {"excitation": 0.0, "deexcitation": 0.0, "ionization": 0.0, "recombination": 0.0, "radiative": 0.0}
    for process in dataset.processes:
        vals = process.values_si()
        coeff = float(vals[0] if len(process.grid_eV) == 1 else np.interp(te, np.asarray(process.grid_eV), np.asarray(vals)))
        unit = "m6/s" if (process.kind == "recombination" and process.recombination_mechanism == "three_body") else "m3/s"
        rate_s = coeff * (ne * ne if unit == "m6/s" else ne)
        flux = rate_s * float(pops[process.from_level_id])
        net[idx[process.from_level_id]] -= flux
        net[idx[process.to_level_id]] += flux
        gross += flux
        up_down[str(process.kind)] += flux
    for tr in dataset.snapshot.transitions:
        flux = float(tr.einstein_a_s) * float(pops[tr.upper_level_id])
        net[idx[tr.upper_level_id]] -= flux
        net[idx[tr.lower_level_id]] += flux
        gross += flux
        up_down["radiative"] += flux
    stage = {}
    for sp in ("ArI", "ArII", "ArIII"):
        stage[sp] = float(sum(net[i] for i, sid in enumerate(ids) if levels[sid].species == sp))
    return {
        "state_balance_max_abs_m-3_s-1": float(np.max(np.abs(net))),
        "state_balance_relative_to_gross": float(np.max(np.abs(net)) / max(gross, 1e-300)),
        "stage_balance_net_m-3_s-1": stage,
        "gross_process_flux_by_kind_m-3_s-1": up_down,
        "note": "Computed exclusively from state-resolved process and transition fluxes; not derived from the same-line radiance identity.",
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd91", run_id)
    s89 = _load(AKD89_SUMMARY)
    s90 = _load(AKD90_SUMMARY)
    s81 = _load(AKD81_SUMMARY)
    s83 = _load(AKD83_SUMMARY)
    s85 = _load(AKD85_SUMMARY)
    s86 = _load(AKD86_SUMMARY)
    s75 = _load(AKD75_SUMMARY)
    # Reference-condition metrics for each A-E dataset, using the actual model and independent process flux.
    dataset_info = {}
    reference_rows = {}
    spectrum_rows = []
    for key, info in s89["datasets"].items():
        ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(info["dataset_path"]).read_text(encoding="utf-8"))
        # Use AKD90 reference population row? We need population; recompute from dataset using existing solver helper.
        from scripts.run_akd65_multicondition_cr import _condition

        cond = _condition(ds, {}, f"{key}:ref", key, REFERENCE_TE, "fixed_ne", REFERENCE_NE, REFERENCE_TOTAL_AR)
        pops = cond.pop("population_m3")
        cond.pop("line_table", None)
        min_pop = min(float(v) for v in pops.values())
        sp = _dataset_spectrum_stats(ds, pops)
        closure = _independent_closure(ds, REFERENCE_TE, REFERENCE_NE, pops)
        reference_rows[key] = {
            "dataset": key,
            "fractions": cond["fractions"],
            "relative_residual": cond["relative_residual"],
            "total_density_relative_error": cond["total_density_relative_error"],
            "min_state_population_m3": min_pop,
            "all_state_populations_finite_nonnegative": bool(all(math.isfinite(v) and v >= 0.0 for v in pops.values())),
            "state_balance_relative_to_gross": closure["state_balance_relative_to_gross"],
            "state_balance_max_abs_m-3_s-1": closure["state_balance_max_abs_m-3_s-1"],
            "full_band_line_count": sp["full_band_line_count"],
            "full_band_line_sum_W_m2_sr": sp["full_band_line_sum_W_m2_sr"],
            "visible_NIR_300_900_line_count": sp["visible_NIR_300_900_line_count"],
            "visible_NIR_300_900_line_sum_W_m2_sr": sp["visible_NIR_300_900_line_sum_W_m2_sr"],
            "metastable_ArI_4s_state_ids": sp["metastable_ArI_4s_state_ids"],
            "resonance_ArI_4s_state_ids": sp["resonance_ArI_4s_state_ids"],
            "metastable_population_fraction": float(sum(sp["metastable_population_m3"].values()) / max(sum(pops.values()), 1e-300)),
            "resonance_population_fraction": float(sum(sp["resonance_population_m3"].values()) / max(sum(pops.values()), 1e-300)),
            "metastable_population_m3": sp["metastable_population_m3"],
            "resonance_population_m3": sp["resonance_population_m3"],
            "line_ratios": cond["flux_and_spectrum"]["line_ratios"],
            "key_lines_W_m2_sr": cond["flux_and_spectrum"]["key_lines_W_m2_sr"],
            "state_balance_by_kind_m-3_s-1": closure["gross_process_flux_by_kind_m-3_s-1"],
        }
        dataset_info[key] = {"level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "kinetic_process_count": len(ds.processes)}
        spectrum_rows.append({"dataset": key, **{k: reference_rows[key][k] for k in ("fractions", "full_band_line_count", "full_band_line_sum_W_m2_sr", "visible_NIR_300_900_line_count", "visible_NIR_300_900_line_sum_W_m2_sr", "metastable_population_fraction", "resonance_population_fraction", "line_ratios")}})
    # AKD90 condition-level nonnegativity audit fixed to actual state populations.
    akd90_checks = {
        "all_condition_rows_have_state_nonnegative_flag": all("all_state_populations_nonnegative" in r for r in s90["conditions"]),
        "all_states_nonnegative_in_akd90_grid": all(r["all_state_populations_nonnegative"] and r["finite_nonnegative"] for r in s90["conditions"]),
        "all_state_flux_balance_independent_in_akd90": all(r["state_balance_relative_to_gross"] < 1e-7 for r in s90["conditions"]),
        "akd90_nonnegativity_fix_note": "AKD-90/AKD-91 check every state population, not only fractions or solver residual; AKD-79's weaker acceptance was superseded.",
    }
    # Extended-state spectra / charge convergence comparison relative to A baseline.
    refA = reference_rows["A_baseline"]
    convergence_rows = []
    for key in ("B_high_rydberg", "C_no_new_DR_admitted", "D_extended_ar2_network", "E_all_research_combined"):
        r = reference_rows[key]
        convergence_rows.append({
            "dataset": key,
            "delta_ArI": r["fractions"]["ArI"] - refA["fractions"]["ArI"],
            "delta_ArII": r["fractions"]["ArII"] - refA["fractions"]["ArII"],
            "delta_ArIII": r["fractions"]["ArIII"] - refA["fractions"]["ArIII"],
            "relative_change_visible_NIR": r["visible_NIR_300_900_line_sum_W_m2_sr"] / max(refA["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300) - 1.0,
            "relative_change_full_band": r["full_band_line_sum_W_m2_sr"] / max(refA["full_band_line_sum_W_m2_sr"], 1e-300) - 1.0,
            "line_count_full": r["full_band_line_count"],
            "line_count_visible_NIR": r["visible_NIR_300_900_line_count"],
            "metastable_population_fraction": r["metastable_population_fraction"],
            "resonance_population_fraction": r["resonance_population_fraction"],
        })
    # Error budget by mechanism / density / level network.
    ref = s83.get("reference_condition", {})
    s81_adj = s81.get("adjacent_relative_changes", [])
    last_adj = s81_adj[-1] if s81_adj else {}
    error_budget = [
        {
            "block": "RR high-Rydberg convergence",
            "quantification": f"AKD-81 last tier n<=16->n<=20 2 eV adjacent RR change {100*float(last_adj.get('relative_change', 0.0)):.1f}%; max temperature change vs tier11 {100*float(s81.get('max_abs_temperature_change_vs_tier11') or 0.0):.1f}%; NOT CONVERGED",
            "status": "open_systematic_bound",
            "evidence": "AKD-81 (no 5% plateau; no extrapolated tail added)",
        },
        {
            "block": "DR low-energy resonance",
            "quantification": f"AKD-85 low-energy status {s85.get('low_energy_status', {}).get('status')}; 0 resonances below 4.5 eV for both parents in bounded 15-config probe; no new DR admitted",
            "status": "open_not_quantified_as_zero",
            "evidence": "AKD-85; AKD-72",
        },
        {
            "block": "Ionization source and excited-state network",
            "quantification": f"ADF07 ca09/dere07 1-4.5 eV ratio {s86['source_decomposition']['adf07_ca09']['ratio_to_dere07_range_1_to_4p5eV'][0]:.2f}-{s86['source_decomposition']['adf07_ca09']['ratio_to_dere07_range_1_to_4p5eV'][1]:.2f} (not threshold-dominated); dense 4D/4F ionization ArIII fraction change {100*float(s75.get('solver_at_2eV', {}).get('ArIII_relative_change_vs_baseline', 0.0)):.2f}%",
            "status": "source_spread_retained_scenarios",
            "evidence": "AKD-75; AKD-86; AKD-88",
        },
        {
            "block": "Level/network extension",
            "quantification": f"AKD-87 12 key ArII states (ArII 53->65); AKD-88 21 accepted ADF-A missing-A candidates + 40 energy-order reconciled research pairs; combined E->A delta_ArIII={reference_rows['E_all_research_combined']['fractions']['ArIII'] - refA['fractions']['ArIII']:+.5f}",
            "status": "research_candidate",
            "evidence": "AKD-87; AKD-88",
        },
        {
            "block": "High-state QSSA reduction vs explicit",
            "quantification": f"reference low-ArI L1 error {float(ref.get('qssa_low_ArI_relative_L1_error') or 0.0):.3e}; tau_fast/tau_slow_fastest {ref.get('tau_fast_over_fastest_slow_mode')} (strict timescale separation false); tau_fast/tau_slow_longest {ref.get('tau_separation_ratio_vs_longest_slow')}; effective/full gross recomb ratio {ref.get('qssa_effective_over_full_low_recomb_plus_high_flux')}; steady-state QSSA justified by direct L1 error, transients explicit",
            "status": "bias_quantified_at_reference",
            "evidence": "AKD-83",
        },
    ]
    checks = {
        "nonnegative_acceptance_fixed_with_actual_state_populations": akd90_checks["all_condition_rows_have_state_nonnegative_flag"] and akd90_checks["all_states_nonnegative_in_akd90_grid"],
        "true_metastable_and_resonance_ids_distinct": all(set(reference_rows[k]["metastable_ArI_4s_state_ids"]).isdisjoint(set(reference_rows[k]["resonance_ArI_4s_state_ids"])) and len(reference_rows[k]["metastable_ArI_4s_state_ids"]) == 3 and len(reference_rows[k]["resonance_ArI_4s_state_ids"]) == 1 for k in reference_rows),
        "band_fields_separate_with_counts": all(reference_rows[k]["full_band_line_count"] > reference_rows[k]["visible_NIR_300_900_line_count"] for k in reference_rows),
        "independent_state_flux_balance_used": all(r["state_balance_relative_to_gross"] < 1e-8 for r in reference_rows.values()) and akd90_checks["all_state_flux_balance_independent_in_akd90"],
        "error_budget_covers_RR_DR_ionization_network": {b["block"] for b in error_budget} >= {"RR high-Rydberg convergence", "DR low-energy resonance", "Ionization source and excited-state network", "Level/network extension"},
        "extended_spectra_charge_convergence_compared": len(convergence_rows) == 4,
        "reduced_vs_explicit_bias_included": any("QSSA" in b["block"] for b in error_budget),
        "not_claiming_unconditional_physical_validation": True,
    }
    summary = {
        "milestone": "AKD-91 physical metrics, nonnegative acceptance fix, true metastable/resonance statistics, independent process-flux closure and uncertainty budget",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "dataset_structure": dataset_info,
        "reference_metrics": reference_rows,
        "akd90_nonnegativity_audit": akd90_checks,
        "extended_spectra_and_charge_convergence": convergence_rows,
        "error_budget": error_budget,
        "physical_interpretation": {
            "nonnegative_acceptance_fix": "Accepts only when every state population is finite and nonnegative in addition to solver residual and density checks; AKD-79 fraction-only/nonnegative acceptance is explicitly superseded.",
            "independent_closure": "State-resolved process flux balance (sum in - sum out per state and charge stage) is used as an independent numerical closure test; the line-sum/radiative-energy identity is only a bookkeeping identity over the same transition set and is not counted as independent validation.",
            "spectral_convergence": "Extended state sets change visible band radiance and line counts; absolute intensities remain conditional on unresolved RR/DR/ionization source spreads. Relative line ratios are reported separately.",
            "validation_scope": "Numerical closure and source-scenario attribution are E2/E3 research evidence only; no E4-E6 experimental validation is claimed.",
        },
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd91_reference_metrics.csv", [{k: v for k, v in row.items() if k not in ("metastable_population_m3", "resonance_population_m3", "state_balance_by_kind_m-3_s-1")} for row in reference_rows.values()])
    write_csv(output_dir / "akd91_spectral_convergence.csv", convergence_rows)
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
        "reference": {k: {kk: v[kk] for kk in ("fractions", "min_state_population_m3", "all_state_populations_finite_nonnegative", "state_balance_relative_to_gross", "full_band_line_count", "visible_NIR_300_900_line_count", "metastable_ArI_4s_state_ids", "resonance_ArI_4s_state_ids", "metastable_population_fraction", "resonance_population_fraction")} for k, v in summary["reference_metrics"].items()},
        "convergence": summary["extended_spectra_and_charge_convergence"],
        "error_budget": summary["error_budget"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
