# ruff: noqa: E501
"""AKD-45/46: propagate Ar II 4D/4F FAC uncertainty and assemble Ar I/Ar II convergence closure."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    _line_list_for_sensitivity,
    _load_model_context,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_45_46_CONVERGENCE_CLOSURE_SUMMARY.json"
AKD42_SUMMARY = ROOT / "docs/AKD_42_AR1_AR2_CROSSCHECKS_SUMMARY.json"
AKD31_38_SUMMARY = ROOT / "docs/AKD_31_38_SCIENCE_SUMMARY.json"


def _line_map(states, processes, population) -> dict[str, float]:
    return {
        row["transition_id"]: float(row["line_radiance_W_m2_sr"])
        for row in _line_list_for_sensitivity(states, processes, population)
    }


def _fractions(states, population) -> dict[str, float]:
    return {
        sp: float(sum(population[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }


def _solve_scaled_4d4f(
    state_ids, processes, *, te: float, ne: float, total: float,
    block_factors: dict[str, float], factor_4d4f: float, radiative_factor: float,
) -> np.ndarray:
    group_block = {
        "ArI_lxcat_public": "lxcat_public",
        "ArII_adf04_excitation": "adf04_ar2",
        "ArII_adf04_deexcitation": "adf04_ar2",
        "ArIII_adf04_excitation": "adf04_ar3",
        "ArIII_adf04_deexcitation": "adf04_ar3",
        "ArI_ionization_ADF07_C": "ion_ar1_adf07",
        "ArII_ionization_ADF07_C": "ion_ar2_adf07",
        "ArI_ionization_C": "ion_ar1_excited",
        "ArII_ionization_C": "ion_ar2_other",
        "ArII_RR_C": "rr_dr",
        "ArII_DR_C": "rr_dr",
        "ArIII_RR_C": "rr_dr",
        "ArIII_DR_C": "rr_dr",
    }
    states_4d4f = {"ArII:T04", "ArII:T05", "ArII:T06", "ArII:T07", "ArII:T13", "ArII:T14", "ArII:T15", "ArII:T16"}
    factor_by_ion_id = {}
    for process in processes:
        if process["kind"] == "ionization":
            if process["from_state"] in states_4d4f:
                factor_by_ion_id[process["process_id"]] = factor_4d4f
            else:
                block = group_block.get(process["group"])
                if block is not None:
                    factor_by_ion_id[process["process_id"]] = block_factors.get(block, 1.0)
    rate_processes = []
    for process in processes:
        factor = 1.0
        if process["kind"] == "radiative":
            factor = radiative_factor
        elif process["process_id"] in factor_by_ion_id:
            factor = factor_by_ion_id[process["process_id"]]
        elif process["process_id"].startswith("tbr:"):
            left, right = process["process_id"].removeprefix("tbr:").split("->", 1)
            factor = factor_by_ion_id.get(f"ion:{right}->{left}", 1.0)
        else:
            block = group_block.get(process["group"])
            if block is not None:
                factor = block_factors.get(block, 1.0)
        rate_processes.append(RateProcess(
            process_id=process["process_id"], from_state=process["from_state"], to_state=process["to_state"],
            rate_s=_rate_at(te, ne, process, factor), process_group=process["group"], process_type=process["kind"],
        ))
    system = assemble_rate_matrix(state_ids, tuple(rate_processes))
    solved = solve_population(system, PopulationConstraint(total))
    return np.asarray(solved.population_m3, dtype=np.float64)


def _uncertainty_with_4d4f(states, target_by_id, state_ids, processes, output_dir: Path) -> dict[str, Any]:
    akd42 = json.loads(AKD42_SUMMARY.read_text(encoding="utf-8"))
    fac_summary = akd42["fac_ar2_4d4f_crosscheck"]["summary"]
    ratio_low = min(row["ratio_fac_calibrated_to_model_at_2eV"] for row in fac_summary)
    ratio_high = max(1.0, max(row["ratio_fac_calibrated_to_model_at_2eV"] for row in fac_summary))
    sigma = {
        "lxcat_public": 0.18, "adf04_ar2": 0.25, "adf04_ar3": 0.25,
        "ion_ar1_adf07": 0.40, "ion_ar2_adf07": 0.25,
        "ion_ar1_excited": 0.50, "ion_ar2_other": 0.50, "rr_dr": 0.50,
    }
    base_blocks = {key: 0.0 for key in sigma}
    rng = np.random.default_rng(20261226)
    diag_ids = (
        "rad:ArI:T07->ArI:T02", "rad:ArI:T15->ArI:T05", "rad:ArI:T11->ArI:T03",
        "rad:ArII:T27->ArII:T08", "rad:ArII:T24->ArII:T08", "rad:ArII:T28->ArII:T09",
    )
    def summarize(pop):
        frac = _fractions(states, pop)
        lines = _line_map(states, processes, pop)
        ar2_ratio = lines["rad:ArII:T24->ArII:T08"] / max(lines["rad:ArII:T27->ArII:T08"], 1e-300)
        ar1_ratio = lines["rad:ArI:T07->ArI:T02"] / max(lines["rad:ArI:T15->ArI:T05"], 1e-300)
        return {
            "fraction_ArI": frac["ArI"], "fraction_ArII": frac["ArII"], "fraction_ArIII": frac["ArIII"],
            "ArII_ratio_480p74_over_434p93": ar2_ratio,
            "ArI_ratio_811p75_over_750p59": ar1_ratio,
            **{f"line_{key}": lines.get(key) for key in diag_ids},
        }
    baseline = summarize(_solve(state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)["population_m3"])
    samples = []
    for draw in range(80):
        factors = {block: float(np.exp(rng.normal(-0.5 * sigma[block] ** 2, sigma[block]))) for block in base_blocks}
        factor_4d4f = float(math.exp(rng.uniform(math.log(ratio_low), math.log(ratio_high))))
        radiative_factor = float(np.exp(rng.normal(-0.5 * 0.08 ** 2, 0.08)))
        pop = _solve_scaled_4d4f(
            state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
            block_factors=factors, factor_4d4f=factor_4d4f, radiative_factor=radiative_factor,
        )
        samples.append({"draw": draw, "factor_4d4f": factor_4d4f, **summarize(pop)})
    write_csv(output_dir / "akd45_uncertainty_samples_with_4d4f.csv", samples)
    quantities = [
        "fraction_ArI", "fraction_ArII", "fraction_ArIII",
        "ArII_ratio_480p74_over_434p93", "ArI_ratio_811p75_over_750p59",
        *[f"line_{key}" for key in diag_ids],
    ]
    interval_rows = []
    old_summary = json.loads(AKD31_38_SUMMARY.read_text(encoding="utf-8"))
    old_intervals = {row["quantity"]: row for row in old_summary["akd35_benchmark_uncertainty"]["interval_rows"]}
    for name in quantities:
        values = np.asarray([float(row[name]) for row in samples], dtype=np.float64)
        base = float(baseline[name])
        low, high = np.percentile(values, [2.5, 97.5])
        old = old_intervals.get(name)
        interval_rows.append({
            "quantity": name,
            "baseline": base,
            "median": float(np.median(values)),
            "p025": float(low),
            "p975": float(high),
            "relative_halfwidth_p025_p975": float(max(abs(high - base), abs(base - low)) / max(abs(base), 1e-300)),
            "relative_halfwidth_old_AKD35": old.get("relative_halfwidth_p025_p975") if old else None,
            "width_ratio_new_over_old": (
                (max(abs(high - base), abs(base - low)) / max(abs(base), 1e-300))
                / max(float(old["relative_halfwidth_p025_p975"]), 1e-300)
                if old and old.get("relative_halfwidth_p025_p975") else None
            ),
        })
    write_csv(output_dir / "akd45_uncertainty_with_4d4f_summary.csv", interval_rows)
    return {
        "draws": 80,
        "factor_4d4f_bracket_at_2eV": [ratio_low, ratio_high],
        "interval_rows": interval_rows,
        "note": "Adds a 4D/4F ionization factor sampled log-uniformly between FAC-lower bound and ADF07 baseline at 2 eV; paired TBR scales with ionization to preserve detailed balance; other blocks follow AKD-35 assumptions.",
    }


def _convergence_gate_matrix() -> list[dict[str, Any]]:
    def row(item: str, status: str, evidence: str, remaining: str) -> dict[str, Any]:
        return {"item": item, "status": status, "evidence": evidence, "remaining": remaining}
    return [
        row("Absolute spectral integration / line-shape conservation", "CLOSED_PASS",
            "AKD-31 analytic sum 0.011940 W m-2 sr-1, corrected fine energy/photon errors 1.03e-8/7.93e-9, ideal cases <=1e-6",
            "no experimental calibration (E4-E6)"),
        row("Ar I 15-state line topology / key visible lines", "CLOSED_CONDITIONAL",
            "AKD-34/39: Ar I 15 states incl. 4p required; Ar I ground+4s alone misses key 4p lines; 6 key Ar I/II lines stable to 0.125% at 52/53 states",
            "higher excited-state completeness and resonance trapping/transport not fully constrained"),
        row("Ar II target-state topology / classic lines", "PARTIAL",
            "480.60 nm air <-> 480.7364 nm vacuum <-> ArII:T24->T08 closed; 487.99 nm air <-> 488.1226 nm vacuum needs 4p 2D*5/2 manual candidate ArII:T34 (ADF index 35, A=8.79e7 vs NIST 8.23e7)",
            "manual approval of T34 identity/0.565 eV gap and complete collision data; 53-state baseline unchanged"),
        row("Excitation/deexcitation detailed balance and energy-gap policy", "CLOSED_NUMERICAL_REVIEW",
            "AKD-24/32: 552 rate pairs inferred gap std <=1.37e-14 eV; 40 NIST/ADF order conflicts excluded; ADF/NIST gap median 0.359 eV",
            "ADF/NIST mapping and energy-gap differences remain systematic C-grade uncertainty"),
        row("Ar I/Ar II ionization channels", "PARTIAL_OPEN",
            "Ar I ground ADF07/Puech agreeing median ratio 0.829; FAC Ar I 4s calibrated rate 66-146x profile C but reference-ne fraction impact <=0.4%; Ar II 4D/4F ADF07 vs FAC median ratio 0.593, shape 0.265-1.743; 4D/4F=82.4% of Ar II flux",
            "Ar I 4s/4p absolute ionization units and Ar II 4D/4F theory shape/scale not independently approved; other Ar II excited states profile C"),
        row("Ar II->Ar I low-charge recombination", "OPEN_BLOCKER",
            "AKD-26/39/40/41: explicit ATM-01 RR/DR effective 2.798e-18 m3/s vs ADF11 ACD stage1 6.80e-20 (41.15x); NIFS Milne RR proxy 1.96-3.92e-20; two-component scenarios change 2 eV ArI/II/III from 0.347/0.611/0.042 to 0.011/0.820/0.168",
            "state-resolved low-charge RR/DR/cascade data absent; ADF11 effective coefficients cannot be split into states; total scale closure scenario only"),
        row("Charge balance / quasi-neutral applicability", "CONDITIONAL",
            "AKD-27/34/39: quasi-neutral 59/60 points converged; Ar III fraction >=10% from 2.25 eV; Ar IV boundary scenario negligible <=2.25 eV (<=0.45% at 3 eV, 4.7-16.4% at 4.5 eV)",
            "rates not final due recombination; conservative domain Te <= 2.0 eV; Ar III only closed boundary, no high-charge convergence"),
        row("Nested level-set convergence", "CLOSED_CONDITIONAL",
            "AKD-34/39: key lines require ArI 4p (15 states) and ArII 4p config (52/53 states); 52-state vs full 53-state key-line change 0.125%",
            "only current selected-state topology; higher excited states/levels and Ar II 4p 2D*/2P* need manual expansion"),
        row("Uncertainty propagation", "CLOSED_WITH_RANGES",
            "AKD-35/45: correlated source+pair sampling; 4D/4F FAC factor added; model-error floor widens 2 eV normalized Fisher from 0.00359/0.0422 to 0.0116/0.1145 in AKD-37; absolute fractions dominated by recombination scale",
            "ranges are scenario intervals, not calibrated probabilities; ADF11/NIFS state-resolved priors still missing"),
        row("Instrument forward / spectral chain", "CLOSED_INTERNAL",
            "AKD-36: ideal/array 1024px FWHM 0.25nm/scanning FWHM 0.08nm/HiPIMS time gate; ideal error 1.03e-8, array 3.7e-6, scan 2.7e-8; all instrument settings theoretical assumptions",
            "no real instrument calibration/measurement chain"),
        row("Diagnostic identifiability / limits", "CONDITIONAL",
            "AKD-37: 35-point baseline 25 identifiable/10 weak/0 unidentifiable; instrument variants 13/5/3; 18 nonlinear model-mismatch fits mean |bias lnNe|=0.145, 95% coverage Te 0.611/Ne 0.056; ArII 480.74/434.93 ratio robust 2e-8 across rate scenarios",
            "conditional on fixed selected-state model; model mismatch dominates; cannot claim universal diagnostic limit"),
        row("Experimental validation E4-E6", "OPEN",
            "No licensed local experimental OES absolute spectrum/line-ratio discharge dataset",
            "requires independent lab measurement and instrument calibration"),
        row("Independent scientific review", "OPEN_PENDING",
            "Current worktree changes not yet reviewed by fresh read-only session; scripts never auto-mark review complete",
            "must bind review to actual commit and run ID before release/merge"),
    ]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    run_id, output_dir = new_run_dir("akd45", run_id)
    uncertainty = _uncertainty_with_4d4f(states, target_by_id, state_ids, processes, output_dir)
    gate = _convergence_gate_matrix()
    write_csv(output_dir / "akd46_convergence_gate_matrix.csv", gate)
    summary = {
        "milestone": "AKD-45/46 Ar I/Ar II convergence closure",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I neutral and Ar II singly charged convergence; Ar III only closed boundary; no high-charge expansion",
        "baseline_run_id": old_summary["run_id"],
        "akd45_4d4f_uncertainty": uncertainty,
        "akd46_convergence_gate_matrix": gate,
        "round_convergence_verdict": {
            "numerical_pipeline_and_radiative_chain": "closed/passed for research scope",
            "ArI_ArII_level_topology_key_lines": "conditionally converged (requires ArI 4p + ArII 4p; 0.125% at 52/53 states)",
            "physical_population_absolute_intensity": "NOT converged: dominated by open ArII->ArI low-charge recombination (41x ATM01 vs ADF11/NIFS) and ArII 4D/4F FAC vs ADF07 uncertainty (~40% at 2 eV, shape up to 3-6x)",
            "diagnostic_limits": "conditional only; model mismatch dominates and linearized coverage is low",
            "allowed_scope": "Te <= 2.0 eV conservative domain, fixed selected-state topology, research-only; no production/release claim",
        },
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
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "gate_counts": {status: sum(1 for row in summary["akd46_convergence_gate_matrix"] if row["status"] == status) for status in sorted({row["status"] for row in summary["akd46_convergence_gate_matrix"]})},
        "round_verdict": summary["round_convergence_verdict"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
