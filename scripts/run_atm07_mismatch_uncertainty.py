"""ATM-07 mismatch/ablation controls and repeated-noise uncertainty propagation (E3)."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import math
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.identifiability.local import fisher_diagnostics
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    build_atm01_dataset,
    solve_atm01_steady,
)

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        fit_line_vector,
        noisy_line_observation,
        write_csv_artifact,
        write_json_artifact,
    )
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        fit_line_vector,
        noisy_line_observation,
        write_csv_artifact,
        write_json_artifact,
    )

TRUTH_TE = 2.0
TRUTH_NE = 1.0e17
SIGMA_REL = 0.05
BOUNDS_TE = (1.0, 4.5)
BOUNDS_NE = (1.0e15, 1.0e22)
ACC_TE = 0.10
ACC_NE = 0.25
N_DRAWS = 100

_VARIANT_DATASETS: dict[tuple[Any, ...], Any] = {}


def _assumptions_cache_key(a: ATM01Assumptions) -> tuple[Any, ...]:
    return (
        a.ionization_scale, a.stepwise_ionization_scale, a.excitation_scale,
        a.stepwise_excitation_scale, a.mixing_scale, a.rr_scale, a.dr_scale,
        a.tbr_mode, a.tbr_scale,
    )


def _truth_vector_custom(
    model: LineVectorModel, te: float, ne: float, assumptions: ATM01Assumptions,
) -> np.ndarray:
    key = _assumptions_cache_key(assumptions)
    if key not in _VARIANT_DATASETS:
        _VARIANT_DATASETS[key] = build_atm01_dataset(assumptions.validated())
    dataset = _VARIANT_DATASETS[key]
    steady = solve_atm01_steady(
        dataset, electron_temperature_eV=te, electron_density_m3=ne,
        total_argon_m3=model.n_ar,
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3,
        line_of_sight_m=model.line_of_sight_m,
    )
    lookup = {
        str(item["transition_id"]): float(item["integrated_line_radiance_W_m2_sr"])
        for item in table
    }
    return np.asarray([lookup[item] for item in model.ids], dtype=np.float64)


def proportion_mcse(count: int, n: int) -> float:
    if n <= 0:
        raise ValueError("proportion MCSE requires positive sample size n")
    p = count / n
    return math.sqrt(max(p * (1.0 - p), 0.0) / n)


def mean_mcse(values: Sequence[float]) -> float | None:
    if len(values) < 2:
        return None
    arr = np.asarray(values, dtype=np.float64)
    return float(np.std(arr, ddof=1) / math.sqrt(arr.size))


def rmse_with_mcse(values: Sequence[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    sq = np.asarray(values, dtype=np.float64) ** 2
    rmse = float(math.sqrt(float(np.mean(sq))))
    if rmse == 0.0 or sq.size < 2:
        return rmse, 0.0 if rmse == 0.0 else None
    return rmse, float(np.std(sq, ddof=1) / (2.0 * rmse * math.sqrt(sq.size)))


def summarize_draw_statistics(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Pure summary of MC rows separating joint/conditional false-reliability and MCSEs."""
    if not rows:
        raise ValueError("cannot summarize empty draw list")
    n = len(rows)
    te_signed = [
        float(r["signed_relative_bias_temperature"]) for r in rows
        if r["signed_relative_bias_temperature"] is not None
    ]
    ne_signed = [
        float(r["signed_relative_bias_density"]) for r in rows
        if r["signed_relative_bias_density"] is not None
    ]
    te_abs = [abs(v) for v in te_signed]
    ne_abs = [abs(v) for v in ne_signed]
    verdicts = Counter(str(r["reliability_verdict"]) for r in rows)
    gate_count = sum(bool(r["gate_accepted"]) for r in rows)
    acc_count = sum(bool(r["accuracy_pass"]) for r in rows)
    joint_false_count = sum(bool(r["false_reliable_joint"]) for r in rows)
    rej_count = verdicts.get("rejected_unreliable_diagnostic", 0)
    caution_count = verdicts.get("caution_elevated_residuals", 0)
    rel_verdict_count = verdicts.get("reliable_under_model_assumptions", 0)

    def cov_stats(key: str) -> tuple[int, float | None, float | None]:
        vals = [bool(r[key]) for r in rows if r[key] is not None]
        if not vals:
            return 0, None, None
        p = sum(vals) / len(vals)
        return len(vals), p, proportion_mcse(sum(vals), len(vals))

    n1_te, c1_te, mcse_c1_te = cov_stats("coverage_1sigma_te")
    n1_ne, c1_ne, mcse_c1_ne = cov_stats("coverage_1sigma_ne")
    n95_te, c95_te, mcse_c95_te = cov_stats("coverage_95pct_te")
    n95_ne, c95_ne, mcse_c95_ne = cov_stats("coverage_95pct_ne")
    rmse_te, mcse_rmse_te = rmse_with_mcse(te_signed)
    rmse_ne, mcse_rmse_ne = rmse_with_mcse(ne_signed)
    mean_te = float(np.mean(te_signed)) if te_signed else None
    mean_ne = float(np.mean(ne_signed)) if ne_signed else None
    gate_rate = gate_count / n
    return {
        "draws": n,
        "converged_count": sum(r["fit_status"] == "converged" for r in rows),
        "converged_rate": sum(r["fit_status"] == "converged" for r in rows) / n,
        "estimable_draw_count": len(te_signed),
        "mean_signed_relative_bias_temperature": mean_te,
        "mean_signed_relative_bias_density": mean_ne,
        "mcse_mean_signed_bias_temperature": mean_mcse(te_signed),
        "mcse_mean_signed_bias_density": mean_mcse(ne_signed),
        "rmse_relative_temperature": rmse_te,
        "rmse_relative_density": rmse_ne,
        "mcse_rmse_temperature": mcse_rmse_te,
        "mcse_rmse_density": mcse_rmse_ne,
        "percentile_05_abs_temperature": float(np.percentile(te_abs, 5)) if te_abs else None,
        "percentile_50_abs_temperature": float(np.percentile(te_abs, 50)) if te_abs else None,
        "percentile_95_abs_temperature": float(np.percentile(te_abs, 95)) if te_abs else None,
        "percentile_05_abs_density": float(np.percentile(ne_abs, 5)) if ne_abs else None,
        "percentile_50_abs_density": float(np.percentile(ne_abs, 50)) if ne_abs else None,
        "percentile_95_abs_density": float(np.percentile(ne_abs, 95)) if ne_abs else None,
        "interval_valid_count_te": n1_te,
        "interval_valid_count_ne": n1_ne,
        "coverage_1sigma_temperature": c1_te,
        "coverage_1sigma_density": c1_ne,
        "coverage_95pct_temperature": c95_te,
        "coverage_95pct_density": c95_ne,
        "mcse_coverage_1sigma_temperature": mcse_c1_te,
        "mcse_coverage_1sigma_density": mcse_c1_ne,
        "mcse_coverage_95pct_temperature": mcse_c95_te,
        "mcse_coverage_95pct_density": mcse_c95_ne,
        "reject_verdict_rate": rej_count / n,
        "caution_rate": caution_count / n,
        "verdict_reliable_rate": rel_verdict_count / n,
        "mcse_reject_verdict_rate": proportion_mcse(rej_count, n),
        "mcse_caution_rate": proportion_mcse(caution_count, n),
        "mcse_verdict_reliable_rate": proportion_mcse(rel_verdict_count, n),
        "gate_accept_rate": gate_rate,
        "mcse_gate_accept_rate": proportion_mcse(gate_count, n),
        "non_accept_rate": 1.0 - gate_rate,
        "mcse_non_accept_rate": proportion_mcse(n - gate_count, n),
        "accuracy_pass_rate": acc_count / n,
        "mcse_accuracy_pass_rate": proportion_mcse(acc_count, n),
        "false_reliable_joint_rate": joint_false_count / n,
        "mcse_false_reliable_joint_rate": proportion_mcse(joint_false_count, n),
        "false_reliable_conditional_rate": (
            joint_false_count / gate_count if gate_count > 0 else None
        ),
        "mcse_false_reliable_conditional_rate": (
            proportion_mcse(joint_false_count, gate_count) if gate_count > 0 else None
        ),
        "gate_accepted_draw_count": gate_count,
        "accuracy_tolerance_temperature": ACC_TE,
        "accuracy_tolerance_density": ACC_NE,
    }


def _signed_bias(est: float | None, truth: float) -> float | None:
    if est is None:
        return None
    return (est - truth) / truth


def _local_interval_coverage(
    model: LineVectorModel,
    observation: Any,
    est_te: float,
    est_ne: float,
    truth_te: float,
    truth_ne: float,
) -> dict[str, Any]:
    step = 1.0e-4
    te_plus = min(est_te * math.exp(step), BOUNDS_TE[1])
    te_minus = max(est_te * math.exp(-step), BOUNDS_TE[0])
    ne_plus = min(est_ne * math.exp(step), BOUNDS_NE[1])
    ne_minus = max(est_ne * math.exp(-step), BOUNDS_NE[0])
    jac = np.column_stack((
        (model.vector(te_plus, est_ne) - model.vector(te_minus, est_ne))
        / (math.log(te_plus) - math.log(te_minus)),
        (model.vector(est_te, ne_plus) - model.vector(est_te, ne_minus))
        / (math.log(ne_plus) - math.log(ne_minus)),
    ))
    sigma = np.sqrt(np.asarray(observation.variance, dtype=np.float64))
    fisher = fisher_diagnostics(jac / sigma[:, np.newaxis], relative_threshold=1.0e-8)
    if fisher.covariance is None:
        return {
            "std_log_te": None, "std_log_ne": None,
            "coverage_1sigma_te": None, "coverage_1sigma_ne": None,
            "coverage_95pct_te": None, "coverage_95pct_ne": None,
        }
    cov = np.asarray(fisher.covariance, dtype=np.float64)
    std_te = float(math.sqrt(max(cov[0, 0], 0.0)))
    std_ne = float(math.sqrt(max(cov[1, 1], 0.0)))
    return {
        "std_log_te": std_te,
        "std_log_ne": std_ne,
        "coverage_1sigma_te": (
            est_te * math.exp(-std_te) <= truth_te <= est_te * math.exp(std_te)
        ),
        "coverage_1sigma_ne": (
            est_ne * math.exp(-std_ne) <= truth_ne <= est_ne * math.exp(std_ne)
        ),
        "coverage_95pct_te": (
            est_te * math.exp(-1.96 * std_te) <= truth_te
            <= est_te * math.exp(1.96 * std_te)
        ),
        "coverage_95pct_ne": (
            est_ne * math.exp(-1.96 * std_ne) <= truth_ne
            <= est_ne * math.exp(1.96 * std_ne)
        ),
    }


def _run_condition_task(spec: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    model = LineVectorModel(n_ar=1.0e18)
    condition_id = str(spec["condition_id"])
    assumptions = spec["assumptions"]
    truth_te = float(spec["truth_te"])
    truth_ne = float(spec["truth_ne"])
    draws = int(spec["draws"])
    truth_vector = _truth_vector_custom(model, truth_te, truth_ne, assumptions)
    det_obs, _ = noisy_line_observation(
        f"atm07-{condition_id}-det", truth_vector, model.wavelengths_nm,
        relative_sigma=SIGMA_REL, seed=1,
        provenance={"origin": "paper01_atm07_deterministic", "condition_id": condition_id},
        include_noise=False,
    )
    det_fit = fit_line_vector(
        model, det_obs, problem_id=f"atm07-{condition_id}-det",
        bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
        max_evaluations=300, relative_tolerance=1.0e-3, method="wls",
    )
    det_te = det_fit["estimated_temperature_eV"]
    det_ne = det_fit["estimated_density_m3"]

    rows: list[dict[str, Any]] = []
    for index in range(draws):
        condition_offset = int(
            hashlib.sha256(condition_id.encode()).hexdigest()[:8], 16
        ) % 100
        seed = 9000 + index + 1000 * condition_offset
        observation, _ = noisy_line_observation(
            f"atm07-{condition_id}-{index}",
            truth_vector,
            model.wavelengths_nm,
            relative_sigma=SIGMA_REL,
            seed=seed,
            provenance={"origin": "paper01_atm07_monte_carlo", "condition_id": condition_id},
            include_noise=True,
        )
        fit = fit_line_vector(
            model, observation, problem_id=f"atm07-{condition_id}-{index}",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            max_evaluations=300, relative_tolerance=1.0e-3, method="wls",
        )
        est_te = fit["estimated_temperature_eV"]
        est_ne = fit["estimated_density_m3"]
        te_error = None if est_te is None else abs(est_te - truth_te) / truth_te
        ne_error = None if est_ne is None else abs(est_ne - truth_ne) / truth_ne
        accuracy = bool(
            fit["result"].status == "converged"
            and fit["identifiability"].is_locally_full_rank
            and te_error is not None and ne_error is not None
            and te_error <= ACC_TE and ne_error <= ACC_NE
        )
        result = fit["result"]
        reliability = fit["reliability"]
        gate_accept = bool(
            result.status == "converged"
            and reliability.verdict == "reliable_under_model_assumptions"
            and fit["identifiability"].is_locally_full_rank
            and est_te is not None and est_ne is not None
        )
        if est_te is not None and est_ne is not None:
            interval = _local_interval_coverage(
                model, observation, est_te, est_ne, truth_te, truth_ne,
            )
        else:
            interval = {
                "std_log_te": None, "std_log_ne": None,
                "coverage_1sigma_te": None, "coverage_1sigma_ne": None,
                "coverage_95pct_te": None, "coverage_95pct_ne": None,
            }
        rows.append({
            "condition_id": condition_id,
            "truth_assumptions_label": spec["label"],
            "is_model_mismatch_scenario": bool(spec["is_model_mismatch"]),
            "draw_index": index,
            "noise_seed": seed,
            "truth_temperature_eV": truth_te,
            "truth_density_m3": truth_ne,
            "fit_status": result.status,
            "reason_code": result.reason_code,
            "reliability_verdict": reliability.verdict,
            "gate_accepted": gate_accept,
            "local_full_rank": bool(fit["identifiability"].is_locally_full_rank),
            "estimated_temperature_eV": est_te,
            "estimated_density_m3": est_ne,
            "signed_relative_bias_temperature": _signed_bias(est_te, truth_te),
            "signed_relative_bias_density": _signed_bias(est_ne, truth_ne),
            "relative_error_temperature": te_error,
            "relative_error_density": ne_error,
            "accuracy_pass": accuracy,
            "false_reliable_joint": bool(gate_accept and not accuracy),
            "residual_good_but_parameter_inaccurate": bool(gate_accept and not accuracy),
            "model_mismatch_gate_accepted": bool(
                spec["is_model_mismatch"] and gate_accept
            ),
            **interval,
        })
    summary = summarize_draw_statistics(rows)
    summary.update({
        "condition_id": condition_id,
        "label": spec["label"],
        "factor_group": spec["factor_group"],
        "is_model_mismatch_scenario": bool(spec["is_model_mismatch"]),
        "truth_temperature_eV": truth_te,
        "truth_density_m3": truth_ne,
        "deterministic_signed_bias_temperature": _signed_bias(det_te, truth_te),
        "deterministic_signed_bias_density": _signed_bias(det_ne, truth_ne),
        "deterministic_reliability_verdict": det_fit["reliability"].verdict,
        "deterministic_fit_status": det_fit["result"].status,
        "model_mismatch_gate_accept_rate": (
            sum(bool(r["model_mismatch_gate_accepted"]) for r in rows) / len(rows)
            if spec["is_model_mismatch"] else None
        ),
        "out_of_tolerance_and_gate_accepted_rate": sum(
            bool(r["false_reliable_joint"]) for r in rows
        ) / len(rows),
    })
    det_te_bias = summary["deterministic_signed_bias_temperature"]
    mcse_te = summary["mcse_mean_signed_bias_temperature"]
    mc_mean_te = summary["mean_signed_relative_bias_temperature"]
    summary["deterministic_te_bias_within_mc_mean_95ci"] = (
        None if None in (det_te_bias, mcse_te, mc_mean_te)
        else bool(abs(det_te_bias - mc_mean_te) <= 1.96 * mcse_te)
    )
    return rows, summary


def _condition_specs(draws: int) -> list[dict[str, Any]]:
    base = ATM01Assumptions().validated()

    def variant(**changes: Any) -> ATM01Assumptions:
        return dataclasses.replace(base, **changes).validated()

    rate_high = dataclasses.replace(
        base, ionization_scale=3.0, stepwise_ionization_scale=3.0,
        tbr_mode="independent_scale", tbr_scale=10.0,
    ).validated()
    return [
        {"condition_id": "nominal_reference", "label": "nominal", "factor_group": "reference",
         "assumptions": base, "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE,
         "is_model_mismatch": False, "draws": draws},
        {"condition_id": "nominal_low_ne", "label": "nominal (Te=1.35 eV, ne=1.5e16)",
         "factor_group": "state_point", "assumptions": base, "truth_te": 1.35,
         "truth_ne": 1.5e16, "is_model_mismatch": False, "draws": draws},
        {"condition_id": "excitation_scale_x3", "label": "excitation_scale=3",
         "factor_group": "E_excitation", "assumptions": variant(excitation_scale=3.0),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "stepwise_excitation_scale_x3",
         "label": "stepwise_excitation_scale=3", "factor_group": "E_stepwise_excitation",
         "assumptions": variant(stepwise_excitation_scale=3.0),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "mixing_scale_x3", "label": "mixing_scale=3",
         "factor_group": "E_mixing", "assumptions": variant(mixing_scale=3.0),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "ionization_scale_x3", "label": "ionization_scale=3 (isolated)",
         "factor_group": "E_ionization", "assumptions": variant(ionization_scale=3.0),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "rr_scale_x3", "label": "rr_scale=3 (radiative recombination)",
         "factor_group": "E_recombination", "assumptions": variant(rr_scale=3.0),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "tbr_independent_x10", "label": "tbr_mode=independent_scale, tbr_scale=10",
         "factor_group": "E_tbr_independent",
         "assumptions": variant(tbr_mode="independent_scale", tbr_scale=10.0),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "rate_high_combined",
         "label": "rate_high composite (ion=3, step_ion=3, indep tbr=10)",
         "factor_group": "E_composite_rate_high", "assumptions": rate_high,
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
        {"condition_id": "rate_low_ion0p3", "label": "ionization_scale=0.3",
         "factor_group": "E_ionization_low", "assumptions": variant(ionization_scale=0.3),
         "truth_te": TRUTH_TE, "truth_ne": TRUTH_NE, "is_model_mismatch": True, "draws": draws},
    ]


def _control_ablation_rows() -> list[dict[str, Any]]:
    paths = {
        "eedf": (
            ROOT / "outputs" / "p1-single-factor-inversion-v0.1.0" / "runs"
            / "c2d3e4f5a6b8" / "single_factor_inversion_results.csv"
        ),
        "instrument": (
            ROOT / "outputs" / "p1-reliability-statistics-v0.1.0" / "runs"
            / "f6a7b8c9d0e2" / "instrument_eedf_cases.csv"
        ),
    }
    rows: list[dict[str, Any]] = []
    if paths["eedf"].is_file():
        for item in csv.DictReader(paths["eedf"].open(encoding="utf-8")):
            if item["case_id"] in (
                "public_eedf_druyvesteyn", "public_eedf_bimaxwellian",
                "public_gap_nominal_threshold", "aligned_rate_ion3_tbr10_independent",
                "aligned_rate_ion0p3_detailed", "aligned_neutral_density_1e21",
            ):
                truth_te = float(item["truth_temperature_eV"])
                truth_ne = float(item["truth_density_m3"])
                est_te = item["estimated_temperature_eV"]
                est_ne = item["estimated_density_m3"]
                te_val = float(est_te) if est_te else None
                ne_val = float(est_ne) if est_ne else None
                rows.append({
                    "source_group": item["factor"],
                    "case_id": item["case_id"],
                    "truth_model": item["truth_model"],
                    "fit_model": item["fit_model"],
                    "signed_relative_bias_temperature": _signed_bias(te_val, truth_te),
                    "signed_relative_bias_density": _signed_bias(ne_val, truth_ne),
                    "abs_relative_error_temperature": (
                        abs(_signed_bias(te_val, truth_te)) if te_val is not None else None
                    ),
                    "abs_relative_error_density": (
                        abs(_signed_bias(ne_val, truth_ne)) if ne_val is not None else None
                    ),
                    "reliability_verdict": item["reliability_verdict"],
                    "provenance_note": (
                        "historical P1-03 line-radiance proxy deterministic expectation; "
                        "not a fresh ATM-07 draw; A-factor EEDF shape reference Te bias "
                        "includes fit-bound effect where applicable"
                    ),
                })
    if paths["instrument"].is_file():
        for item in csv.DictReader(paths["instrument"].open(encoding="utf-8")):
            truth_te = float(item["truth_temperature_eV"])
            truth_ne = float(item["truth_density_m3"])
            est_te = item["estimated_temperature_eV"]
            est_ne = item["estimated_density_m3"]
            te_val = float(est_te) if est_te else None
            ne_val = float(est_ne) if est_ne else None
            rows.append({
                "source_group": "topology_rate_eedf_combined_instrument",
                "case_id": item["case_id"],
                "truth_model": item["truth_model"],
                "fit_model": item["fit_model"],
                "signed_relative_bias_temperature": _signed_bias(te_val, truth_te),
                "signed_relative_bias_density": _signed_bias(ne_val, truth_ne),
                "abs_relative_error_temperature": (
                    abs(_signed_bias(te_val, truth_te)) if te_val is not None else None
                ),
                "abs_relative_error_density": (
                    abs(_signed_bias(ne_val, truth_ne)) if ne_val is not None else None
                ),
                "reliability_verdict": item["reliability_verdict"],
                "provenance_note": (
                    "historical P1-06 combined instrument+EEDF+topology case; "
                    "combined control, not pure B topology isolation"
                ),
            })
    if not rows:
        raise FileNotFoundError("local P1-03/P1-06 results required for control table")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--draws", type=int, default=N_DRAWS)
    parser.add_argument("--workers", type=int, default=4)
    arguments = parser.parse_args()
    if arguments.draws < 50:
        raise ValueError("ATM-07 requires at least 50 draws per representative condition")
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "atm07-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"ATM-07 run directory exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    control_rows = _control_ablation_rows()
    write_csv_artifact(output_dir / "control_ablation.csv", control_rows)
    specs = _condition_specs(arguments.draws)
    with ProcessPoolExecutor(max_workers=max(1, arguments.workers)) as pool:
        results = list(pool.map(_run_condition_task, specs))
    mc_rows = [row for rows, _ in results for row in rows]
    mc_summaries = [summary for _, summary in results]
    for summary in mc_summaries:
        print(
            f"[ATM07 {summary['condition_id']}] n={summary['draws']} "
            f"bias_te={summary['mean_signed_relative_bias_temperature']} "
            f"mcse_te={summary['mcse_mean_signed_bias_temperature']} "
            f"gate_accept={summary['gate_accept_rate']} "
            f"false_rel_joint={summary['false_reliable_joint_rate']} "
            f"false_rel_cond={summary['false_reliable_conditional_rate']}",
            flush=True,
        )
    write_csv_artifact(output_dir / "monte_carlo_observations.csv", mc_rows)
    write_csv_artifact(output_dir / "monte_carlo_summary.csv", mc_summaries)
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-07",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "evidence_level": "E3",
        "control_ablation_count": len(control_rows),
        "monte_carlo_condition_count": len(specs),
        "draws_per_condition": arguments.draws,
        "monte_carlo_rows": len(mc_rows),
        "accuracy_tolerance_rule": (
            f"accuracy_pass requires converged fit with relative error in Te <= {ACC_TE:.2f} "
            f"AND relative error in ne <= {ACC_NE:.2f}."
        ),
        "false_reliable_definitions": {
            "false_reliable_joint_rate": (
                "P(gate_accepted AND NOT accuracy_pass) over all draws"
            ),
            "false_reliable_conditional_rate": (
                "P(NOT accuracy_pass | gate_accepted) = joint / gate_accept_rate"
            ),
            "non_accept_rate": (
                "1 - gate_accept_rate; combines verdict=rejected, verdict=caution, "
                "non-converged/blocked and rank-deficient fits"
            ),
        },
        "monte_carlo_summaries": mc_summaries,
        "uncertainty_note": (
            "Sweeps are synthetic parameterized rate scenarios, not sourced physical "
            "uncertainty distributions; MC draws use 5% log-normal line-proxy noise and "
            "actual nonlinear WLS fits via the existing unified stack. Mean-bias, RMSE "
            "(delta method) and all rate/coverage MCSEs are reported alongside estimates."
        ),
        "ar_ii_eedf_boundary": (
            "Public Ar I EEDF controls are used only in their declared Ar I 15-state domain; "
            "no Ar II EEDF cross-section or arbitrary-EEDF rate extrapolation is performed."
        ),
        "total_elapsed_s": elapsed,
    }
    write_json_artifact(output_dir / "summary.json", summary)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "milestone": "ATM-07",
        "draws_per_condition": arguments.draws,
        "relative_noise_sigma": SIGMA_REL,
        "accuracy_tolerance_temperature": ACC_TE,
        "accuracy_tolerance_density": ACC_NE,
        "conditions": [
            {k: v for k, v in spec.items() if k != "assumptions"} for spec in specs
        ],
        "assumptions_variants": [
            {
                f.name: getattr(spec["assumptions"], f.name)
                for f in dataclasses.fields(spec["assumptions"])
            }
            for spec in specs
        ],
        "bounds_temperature_eV": list(BOUNDS_TE),
        "bounds_density_m3": list(BOUNDS_NE),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-07",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "control_rows": len(control_rows),
        "monte_carlo_rows": len(mc_rows),
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
