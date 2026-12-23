"""ATM-07 mismatch/ablation controls and repeated-noise uncertainty propagation (E3)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from collections import Counter
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.identifiability.local import fisher_diagnostics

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


def _run_monte_carlo(
    model: LineVectorModel,
    condition_id: str,
    truth_assumptions: str,
    *,
    truth_te: float = TRUTH_TE,
    truth_ne: float = TRUTH_NE,
    draws: int = N_DRAWS,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    truth_vector = model.vector(truth_te, truth_ne, assumptions=truth_assumptions)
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
            te_error is not None and ne_error is not None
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
            "truth_assumptions": truth_assumptions,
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
            "false_reliable": bool(gate_accept and not accuracy),
            "model_mismatch_false_accept": bool(
                truth_assumptions != "nominal" and gate_accept
            ),
            **interval,
        })
    te_signed = [
        float(row["signed_relative_bias_temperature"]) for row in rows
        if row["signed_relative_bias_temperature"] is not None
    ]
    ne_signed = [
        float(row["signed_relative_bias_density"]) for row in rows
        if row["signed_relative_bias_density"] is not None
    ]
    te_abs = [
        abs(value) for value in te_signed
    ]
    ne_abs = [
        abs(value) for value in ne_signed
    ]
    verdicts = Counter(row["reliability_verdict"] for row in rows)
    one_s_te = [row["coverage_1sigma_te"] for row in rows if row["coverage_1sigma_te"] is not None]
    one_s_ne = [row["coverage_1sigma_ne"] for row in rows if row["coverage_1sigma_ne"] is not None]
    two_s_te = [row["coverage_95pct_te"] for row in rows if row["coverage_95pct_te"] is not None]
    two_s_ne = [row["coverage_95pct_ne"] for row in rows if row["coverage_95pct_ne"] is not None]
    n = len(rows)

    def _mcse(fraction: float) -> float:
        return math.sqrt(max(fraction * (1.0 - fraction) / n, 0.0))

    summary = {
        "condition_id": condition_id,
        "truth_assumptions": truth_assumptions,
        "truth_temperature_eV": truth_te,
        "truth_density_m3": truth_ne,
        "draws": n,
        "converged": sum(row["fit_status"] == "converged" for row in rows),
        "mean_signed_relative_bias_temperature": float(np.mean(te_signed)) if te_signed else None,
        "mean_signed_relative_bias_density": float(np.mean(ne_signed)) if ne_signed else None,
        "rmse_relative_temperature": float(np.sqrt(np.mean(np.square(te_abs)))) if te_abs else None,
        "rmse_relative_density": float(np.sqrt(np.mean(np.square(ne_abs)))) if ne_abs else None,
        "percentile_05_abs_temperature": float(np.percentile(te_abs, 5)) if te_abs else None,
        "percentile_50_abs_temperature": float(np.percentile(te_abs, 50)) if te_abs else None,
        "percentile_95_abs_temperature": float(np.percentile(te_abs, 95)) if te_abs else None,
        "percentile_05_abs_density": float(np.percentile(ne_abs, 5)) if ne_abs else None,
        "percentile_50_abs_density": float(np.percentile(ne_abs, 50)) if ne_abs else None,
        "percentile_95_abs_density": float(np.percentile(ne_abs, 95)) if ne_abs else None,
        "coverage_1sigma_temperature": float(np.mean(one_s_te)) if one_s_te else None,
        "coverage_1sigma_density": float(np.mean(one_s_ne)) if one_s_ne else None,
        "coverage_95pct_temperature": float(np.mean(two_s_te)) if two_s_te else None,
        "coverage_95pct_density": float(np.mean(two_s_ne)) if two_s_ne else None,
        "mcse_coverage_1sigma_temperature": _mcse(float(np.mean(one_s_te))) if one_s_te else None,
        "mcse_coverage_1sigma_density": _mcse(float(np.mean(one_s_ne))) if one_s_ne else None,
        "reject_rate": verdicts.get("rejected_unreliable_diagnostic", 0) / n,
        "caution_rate": verdicts.get("caution_elevated_residuals", 0) / n,
        "reliable_rate": verdicts.get("reliable_under_model_assumptions", 0) / n,
        "gate_accept_rate": sum(bool(row["gate_accepted"]) for row in rows) / n,
        "accuracy_pass_rate": sum(bool(row["accuracy_pass"]) for row in rows) / n,
        "false_reliable_rate": sum(bool(row["false_reliable"]) for row in rows) / n,
        "model_mismatch_false_accept_rate": sum(
            bool(row["model_mismatch_false_accept"]) for row in rows
        ) / n,
        "mcse_accuracy_pass_rate": _mcse(
            sum(bool(row["accuracy_pass"]) for row in rows) / n
        ),
        "mcse_false_reliable_rate": _mcse(
            sum(bool(row["false_reliable"]) for row in rows) / n
        ),
        "accuracy_tolerance_temperature": ACC_TE,
        "accuracy_tolerance_density": ACC_NE,
    }
    return rows, summary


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
                    "abs_relative_error_temperature": abs(_signed_bias(te_val, truth_te))
                    if te_val is not None else None,
                    "abs_relative_error_density": abs(_signed_bias(ne_val, truth_ne))
                    if ne_val is not None else None,
                    "reliability_verdict": item["reliability_verdict"],
                    "note": "line radiance proxy deterministic expectation",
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
                "abs_relative_error_temperature": abs(_signed_bias(te_val, truth_te))
                if te_val is not None else None,
                "abs_relative_error_density": abs(_signed_bias(ne_val, truth_ne))
                if ne_val is not None else None,
                "reliability_verdict": item["reliability_verdict"],
                "note": "P1 instrument 4096px expected-count combined mismatch",
            })
    if not rows:
        raise FileNotFoundError("local P1-03/P1-06 results required for control table")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--draws", type=int, default=N_DRAWS)
    arguments = parser.parse_args()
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
    model = LineVectorModel(n_ar=1.0e18)
    conditions = (
        ("nominal_reference", "nominal", TRUTH_TE, TRUTH_NE),
        ("nominal_low_ne", "nominal", 1.35, 1.5e16),
        ("rate_high", "rate_high", TRUTH_TE, TRUTH_NE),
        ("rate_low", "rate_low", TRUTH_TE, TRUTH_NE),
    )
    mc_rows: list[dict[str, Any]] = []
    mc_summaries: list[dict[str, Any]] = []
    for condition_id, assumptions, te, ne in conditions:
        rows, summary = _run_monte_carlo(
            model, condition_id, assumptions,
            truth_te=te, truth_ne=ne, draws=arguments.draws,
        )
        mc_rows.extend(rows)
        mc_summaries.append(summary)
        print(
            f"[ATM07 {condition_id}] n={summary['draws']} "
            f"mean_signed_bias_te={summary['mean_signed_relative_bias_temperature']} "
            f"mean_signed_bias_ne={summary['mean_signed_relative_bias_density']} "
            f"reject={summary['reject_rate']} false_reliable={summary['false_reliable_rate']}",
            flush=True,
        )
    write_csv_artifact(output_dir / "monte_carlo_observations.csv", mc_rows)
    write_csv_artifact(
        output_dir / "monte_carlo_summary.csv",
        [{key: value for key, value in item.items()} for item in mc_summaries],
    )
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-07",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "control_ablation_count": len(control_rows),
        "monte_carlo_condition_count": len(conditions),
        "draws_per_condition": arguments.draws,
        "monte_carlo_rows": len(mc_rows),
        "monte_carlo_summaries": mc_summaries,
        "uncertainty_note": (
            "Sweeps are synthetic parameterized rate/EEDF scenarios, not sourced physical "
            "uncertainty distributions; MC draws use 5% log-normal line-proxy noise and "
            "actual nonlinear WLS fits via the existing unified stack."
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
        "bounds_temperature_eV": list(BOUNDS_TE),
        "bounds_density_m3": list(BOUNDS_NE),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-07",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "control_rows": len(control_rows),
        "monte_carlo_rows": len(mc_rows),
        "monte_carlo_summaries": mc_summaries,
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
