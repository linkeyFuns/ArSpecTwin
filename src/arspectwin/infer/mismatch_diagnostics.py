"""Model-mismatch detection and diagnostic reliability rejection (V07-D07).

Evaluates whether a converged parameter inference result is statistically consistent with
its assumed observation noise model or exhibits systematic mismatch (coherent residual
structure, localized unmodeled blends, boundary sticking, multistart inconsistency, or
local rank deficiency).

Scientific discipline:
- Proves the diagnostic engine flags and rejects unreliable inversions instead of silently
  returning biased point estimates.
- Explicitly distinguishes observation noise, numerical discretization error, and model
  mismatch—while noting that systematic perturbations lying inside the forward model's
  parameter column space (e.g. uniform scale/calibration drift or two-line Einstein-A tilt)
  cannot be caught by residuals alone and require uncertainty propagation (V06-06) and
  independent experimental validation (V07-D02).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.stats import chi2 as chi2_dist

from arspectwin.infer.unified_problem import InferenceResult

ReliabilityVerdict = Literal[
    "reliable_under_model_assumptions",
    "caution_elevated_residuals",
    "rejected_unreliable_diagnostic",
]
ErrorAttribution = Literal[
    "consistent_with_observation_noise",
    "likely_model_mismatch_or_unmodeled_systematic",
    "identifiability_or_optimizer_failure",
]


@dataclass(frozen=True)
class DiagnosticReliabilityAssessment:
    """Machine-readable goodness-of-fit, residual-structure, and rejection assessment."""

    verdict: ReliabilityVerdict
    error_attribution: ErrorAttribution
    rejection_reasons: tuple[str, ...]
    caution_reasons: tuple[str, ...]
    degrees_of_freedom: int
    reduced_statistic: float | None
    gof_upper_p_value: float | None
    lag1_residual_autocorrelation: float | None
    sign_runs_z_score: float | None
    max_abs_whitened_residual: float | None
    stealth_mismatch_caveat: str = (
        "Goodness-of-fit can detect out-of-model residual structure, but cannot detect "
        "systematic bias lying inside the model column space (e.g., global response drift "
        "or correlated atomic-data bias); external calibration and E5 holdout remain required."
    )


def _lag1_autocorrelation(values: np.ndarray) -> float | None:
    if values.size < 4:
        return None
    centered = values - float(np.mean(values))
    denom = float(np.dot(centered, centered))
    if denom <= 0.0:
        return 0.0
    num = float(np.dot(centered[:-1], centered[1:]))
    return max(-1.0, min(1.0, num / denom))


def _sign_runs_z_score(values: np.ndarray) -> float | None:
    nonzero = values[values != 0.0]
    if nonzero.size < 8:
        return None
    signs = nonzero > 0.0
    n_pos = int(np.count_nonzero(signs))
    n_neg = int(signs.size - n_pos)
    if n_pos == 0 or n_neg == 0:
        return -float(signs.size)
    runs = 1 + int(np.count_nonzero(signs[1:] != signs[:-1]))
    n_tot = float(n_pos + n_neg)
    expected = 1.0 + (2.0 * n_pos * n_neg) / n_tot
    var = (2.0 * n_pos * n_neg * (2.0 * n_pos * n_neg - n_tot)) / (
        (n_tot**2) * (n_tot - 1.0)
    )
    if var <= 0.0:
        return 0.0
    return float((runs - expected) / math.sqrt(var))


def assess_diagnostic_reliability(
    result: InferenceResult,
    *,
    is_locally_full_rank: bool | None = None,
    chi2_reject_p_value: float = 1e-4,
    chi2_reject_reduced_min: float = 1.5,
    autocorr_reject_threshold: float = 0.45,
    outlier_reject_sigma: float = 5.0,
) -> DiagnosticReliabilityAssessment:
    """Audit an ``InferenceResult`` for model mismatch, outliers, or non-identifiability."""
    if not math.isfinite(chi2_reject_p_value) or not (0.0 < chi2_reject_p_value < 1.0):
        raise ValueError("chi2_reject_p_value must be finite and lie in (0, 1)")
    if not math.isfinite(chi2_reject_reduced_min) or chi2_reject_reduced_min <= 0.0:
        raise ValueError("chi2_reject_reduced_min must be finite and positive")
    if not math.isfinite(autocorr_reject_threshold) or not (0.0 < autocorr_reject_threshold < 1.0):
        raise ValueError("autocorr_reject_threshold must be finite and lie in (0, 1)")
    if not math.isfinite(outlier_reject_sigma) or outlier_reject_sigma <= 0.0:
        raise ValueError("outlier_reject_sigma must be finite and positive")

    reject: list[str] = []
    caution: list[str] = []
    dof = int(result.degrees_of_freedom)

    if result.status != "converged" or result.whitened_residuals is None:
        reject.append(f"fit_not_converged:{result.reason_code or 'unknown'}")
        return DiagnosticReliabilityAssessment(
            verdict="rejected_unreliable_diagnostic",
            error_attribution="identifiability_or_optimizer_failure",
            rejection_reasons=tuple(reject),
            caution_reasons=(),
            degrees_of_freedom=dof,
            reduced_statistic=result.reduced_statistic,
            gof_upper_p_value=None,
            lag1_residual_autocorrelation=None,
            sign_runs_z_score=None,
            max_abs_whitened_residual=None,
        )

    w_res = np.asarray(result.whitened_residuals, dtype=np.float64)
    if (
        w_res.size == 0
        or not np.all(np.isfinite(w_res))
        or (result.reduced_statistic is not None and not math.isfinite(result.reduced_statistic))
    ):
        return DiagnosticReliabilityAssessment(
            verdict="rejected_unreliable_diagnostic",
            error_attribution="identifiability_or_optimizer_failure",
            rejection_reasons=("nonfinite_or_empty_residuals_or_statistic",),
            caution_reasons=(),
            degrees_of_freedom=dof,
            reduced_statistic=None,
            gof_upper_p_value=None,
            lag1_residual_autocorrelation=None,
            sign_runs_z_score=None,
            max_abs_whitened_residual=None,
        )

    if result.best_solution_on_boundary:
        reject.append("solution_on_parameter_boundary")
    if result.inconsistent_multistart:
        reject.append("inconsistent_multistart_minima")
    if is_locally_full_rank is False:
        reject.append("locally_rank_deficient_nonidentifiable")
    if dof < 0:
        reject.append("underdetermined_negative_dof")
    elif dof == 0:
        caution.append("zero_dof_gof_untestable")

    chi2_stat = float(np.dot(w_res, w_res))
    rchi2 = (
        float(result.reduced_statistic)
        if result.reduced_statistic is not None
        else (chi2_stat / dof if dof > 0 else None)
    )
    gof_p: float | None = None
    if dof > 0:
        stat_for_p = rchi2 * dof if rchi2 is not None else chi2_stat
        gof_p = float(chi2_dist.sf(max(stat_for_p, 0.0), dof))

    rho1 = _lag1_autocorrelation(w_res)
    runs_z = _sign_runs_z_score(w_res)
    max_abs = float(np.max(np.abs(w_res))) if w_res.size > 0 else None

    if gof_p is not None and rchi2 is not None:
        if gof_p < chi2_reject_p_value and rchi2 > chi2_reject_reduced_min:
            reject.append("chi2_model_mismatch_exceeds_noise")
        elif gof_p < 1e-2 and rchi2 > 1.25:
            caution.append("elevated_reduced_statistic")

    if (
        rho1 is not None
        and w_res.size >= 12
        and abs(rho1) > autocorr_reject_threshold
        and (rchi2 is None or rchi2 > 1.3)
    ):
        reject.append("coherent_residual_structure_mismatch")
    elif rho1 is not None and w_res.size >= 12 and abs(rho1) > autocorr_reject_threshold:
        caution.append("correlated_residual_signs")

    if runs_z is not None and runs_z < -3.5 and (rchi2 is None or rchi2 > 1.3):
        reject.append("nonrandom_residual_runs_mismatch")
    elif runs_z is not None and runs_z < -3.5:
        caution.append("clustered_residual_signs")

    if max_abs is not None and max_abs > outlier_reject_sigma:
        reject.append("localized_outlier_or_unknown_blend")
    elif max_abs is not None and max_abs > 3.5:
        caution.append("moderate_localized_residual_spike")

    if reject:
        opt_or_id_only = all(
            r.startswith(
                (
                    "fit_not_converged",
                    "solution_on_parameter_boundary",
                    "inconsistent_multistart_minima",
                    "locally_rank_deficient",
                    "underdetermined_negative_dof",
                    "nonfinite_or_empty",
                )
            )
            for r in reject
        )
        attribution: ErrorAttribution = (
            "identifiability_or_optimizer_failure"
            if opt_or_id_only
            else "likely_model_mismatch_or_unmodeled_systematic"
        )
        return DiagnosticReliabilityAssessment(
            verdict="rejected_unreliable_diagnostic",
            error_attribution=attribution,
            rejection_reasons=tuple(reject),
            caution_reasons=tuple(caution),
            degrees_of_freedom=dof,
            reduced_statistic=rchi2,
            gof_upper_p_value=gof_p,
            lag1_residual_autocorrelation=rho1,
            sign_runs_z_score=runs_z,
            max_abs_whitened_residual=max_abs,
        )

    if caution:
        return DiagnosticReliabilityAssessment(
            verdict="caution_elevated_residuals",
            error_attribution="likely_model_mismatch_or_unmodeled_systematic",
            rejection_reasons=(),
            caution_reasons=tuple(caution),
            degrees_of_freedom=dof,
            reduced_statistic=rchi2,
            gof_upper_p_value=gof_p,
            lag1_residual_autocorrelation=rho1,
            sign_runs_z_score=runs_z,
            max_abs_whitened_residual=max_abs,
        )

    return DiagnosticReliabilityAssessment(
        verdict="reliable_under_model_assumptions",
        error_attribution="consistent_with_observation_noise",
        rejection_reasons=(),
        caution_reasons=(),
        degrees_of_freedom=dof,
        reduced_statistic=rchi2,
        gof_upper_p_value=gof_p,
        lag1_residual_autocorrelation=rho1,
        sign_runs_z_score=runs_z,
        max_abs_whitened_residual=max_abs,
    )


__all__ = [
    "DiagnosticReliabilityAssessment",
    "ErrorAttribution",
    "ReliabilityVerdict",
    "assess_diagnostic_reliability",
]
