"""Budgeted discrete width profiles with same-reference nuisance ablation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares

from arspectwin.identifiability.m1_observation_sensitivity import decode_support, encode_support

FloatArray = NDArray[np.float64]
Mode = Literal["free_shapes", "saved_shapes"]
MODES: tuple[Mode, ...] = ("saved_shapes", "free_shapes")


class ForwardBudgetExhausted(RuntimeError):
    """Count actual forward calls, including numerical-Jacobian evaluations."""


def resolution_context(edges_m: FloatArray, ilsf_fwhm_m: float, widths_m: Any) -> dict[str, Any]:
    edges = np.asarray(edges_m, dtype=float)
    widths = np.asarray(widths_m, dtype=float)
    if (
        edges.ndim != 1
        or edges.size < 3
        or not np.isfinite(edges).all()
        or np.any(np.diff(edges) <= 0)
        or not np.isfinite(ilsf_fwhm_m)
        or ilsf_fwhm_m <= 0
        or widths.ndim != 1
        or not widths.size
        or not np.isfinite(widths).all()
        or np.any(widths <= 0)
    ):
        raise ValueError("ordered native edges and positive finite Gaussian widths required")
    spacing = np.diff(edges)
    factor = float(2 * np.sqrt(2 * np.log(2)))
    instrumental_sigma = ilsf_fwhm_m / factor
    return dict(
        ilsf_fwhm_m=ilsf_fwhm_m,
        ilsf_sigma_m=instrumental_sigma,
        pixel_spacing_min_m=float(spacing.min()),
        pixel_spacing_max_m=float(spacing.max()),
        pixel_spacing_median_m=float(np.median(spacing)),
        width_context=[
            dict(
                intrinsic_sigma_m=float(w),
                combined_sigma_m=float(np.hypot(w, instrumental_sigma)),
                combined_fwhm_m=float(factor * np.hypot(w, instrumental_sigma)),
            )
            for w in widths
        ],
        assumptions="fixed_constant_Gaussian_ILSF_and_Gaussian_source_not_independent_width_estimates",
    )


def width_profile(
    forward: Callable[[FloatArray, float], FloatArray],
    observed_counts: Any,
    sigma_counts: Any,
    fit_mask: Any,
    exposure_s: float,
    reference_parameters_SI: Any,
    lower_SI: Any,
    upper_SI: Any,
    widths_m: Any,
    *,
    mode: Mode,
    max_nfev: int,
    max_forward_calls_per_attempt: int,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Numerical upper bounds on constrained minima, not confidence intervals.

    Width is fixed literally. Positive nuisance coordinates use the original log
    support; shape fractions use linear support. Both modes share one saved
    joint-fit reference; saved_shapes freezes its r/b, not legacy fixed_shapes.
    """
    reference = np.asarray(reference_parameters_SI, dtype=float)
    lo, hi = np.asarray(lower_SI, dtype=float), np.asarray(upper_SI, dtype=float)
    q_reference = encode_support(reference, lo, hi)
    widths = np.asarray(widths_m, dtype=float)
    if (
        widths.ndim != 1
        or widths.size < 2
        or not np.isfinite(widths).all()
        or np.any(np.diff(widths) <= 0)
        or np.any(widths < lo[2])
        or np.any(widths > hi[2])
    ):
        raise ValueError("unique increasing finite widths inside original width bounds required")
    y, sigma, mask = (
        np.asarray(observed_counts, dtype=float),
        np.asarray(sigma_counts, dtype=float),
        np.asarray(fit_mask),
    )
    if (
        y.ndim != 1
        or sigma.shape != y.shape
        or mask.shape != y.shape
        or mask.dtype != np.bool_
        or mask.sum() < 7
        or not np.isfinite(y[mask]).all()
        or np.any(y[mask] < 0)
        or not np.isfinite(sigma[mask]).all()
        or np.any(sigma[mask] <= 0)
        or not np.isfinite(exposure_s)
        or exposure_s <= 0
    ):
        raise ValueError(
            "aligned finite active counts, positive active sigma/exposure and fixed mask required"
        )
    if mode not in MODES or max_nfev < 1 or max_forward_calls_per_attempt < 1:
        raise ValueError("known compensation mode and positive budgets required")
    free = (0, 1, 3, 4, 5) if mode == "free_shapes" else (0, 1, 3)
    result = trace if trace is not None else {}
    result.update(
        points=[
            dict(
                width_index=i,
                width_m=float(w),
                status="pending",
                error=None,
                profile_chi_square=None,
                frozen_chi_square=None,
                parameters_SI=None,
            )
            for i, w in enumerate(widths)
        ],
        attempts=[],
        prediction_evaluation_count=0,
        optimizer_attempt_count=0,
        free_nuisance_indices=list(free),
        fit_mask=mask.copy(),
        frozen_predicted_counts=np.full((widths.size, y.size), np.nan),
        profile_predicted_counts=np.full((widths.size, y.size), np.nan),
        profile_weighted_residuals=np.full((widths.size, y.size), np.nan),
        baseline_predicted_counts=np.full(y.shape, np.nan),
        baseline_chi_square=None,
    )

    def predict(p: FloatArray) -> FloatArray:
        if np.any(p < lo) or np.any(p > hi):
            raise ValueError("profile prediction cannot extrapolate or clip")
        result["prediction_evaluation_count"] += 1
        prediction = np.asarray(forward(p, exposure_s), dtype=float)
        if prediction.shape != y.shape or not np.isfinite(prediction[mask]).all():
            raise ValueError("finite aligned active native prediction required")
        return prediction

    def chi(prediction: FloatArray) -> float:
        residual = (prediction[mask] - y[mask]) / sigma[mask]
        return float(residual @ residual)

    try:
        baseline = predict(reference)
        result["baseline_predicted_counts"] = baseline
        result["baseline_chi_square"] = chi(baseline)
    except Exception as error:
        for row in result["points"]:
            row.update(
                status="baseline_failed", error=dict(type=type(error).__name__, message=str(error))
            )
        return result
    for wi, width in enumerate(widths):
        row = result["points"][wi]
        frozen = reference.copy()
        frozen[2] = width
        try:
            frozen_prediction = predict(frozen)
            frozen_chi = chi(frozen_prediction)
            result["frozen_predicted_counts"][wi] = frozen_prediction
            row["frozen_chi_square"] = frozen_chi
        except Exception as error:
            row.update(
                status="frozen_prediction_failed",
                error=dict(type=type(error).__name__, message=str(error)),
            )
            continue
        candidates: list[dict[str, Any]] = [
            dict(
                chi_square=frozen_chi,
                physical=frozen.copy(),
                prediction=frozen_prediction,
                status="frozen_candidate_only",
                attempt_index=None,
            )
        ]
        for si, start_kind in enumerate(("saved_reference", "declared_support_midpoint")):
            initial = q_reference[list(free)].copy() if si == 0 else np.full(len(free), 0.5)
            attempt: dict[str, Any] = dict(
                width_index=wi,
                start_index=si,
                start_kind=start_kind,
                initial_nuisance_support=initial.tolist(),
                status="running",
                forward_calls=0,
                optimizer_nfev=None,
                optimizer_success=False,
                parameters_SI=None,
                chi_square=None,
                error=None,
                active_nuisance_bounds=None,
            )
            result["attempts"].append(attempt)
            result["optimizer_attempt_count"] += 1
            evaluated_best: dict[str, Any] | None = None
            last_prediction = [np.full(y.shape, np.nan)]

            def expand(x: FloatArray, width_m: float = float(width)) -> FloatArray:
                q = q_reference.copy()
                q[list(free)] = x
                p = decode_support(q, lo, hi)
                p[2] = width_m
                if mode == "saved_shapes":
                    p[4:] = reference[4:]  # Literally retain saved r/b, not round-trip rounding.
                return p

            def objective(
                x: FloatArray,
                attempt_record: dict[str, Any] = attempt,
                last: list[FloatArray] = last_prediction,
            ) -> FloatArray:
                nonlocal evaluated_best
                if attempt_record["forward_calls"] >= max_forward_calls_per_attempt:
                    raise ForwardBudgetExhausted(
                        "actual forward-call cap reached, including Jacobian calls"
                    )
                attempt_record["forward_calls"] += 1
                p = expand(x)
                prediction = predict(p)
                last[0] = prediction
                value = chi(prediction)
                if evaluated_best is None or value < evaluated_best["chi_square"]:
                    evaluated_best = dict(chi_square=value, physical=p, prediction=prediction)
                return (prediction[mask] - y[mask]) / sigma[mask]

            try:
                fitted = least_squares(
                    objective,
                    initial,
                    bounds=(np.zeros(len(free)), np.ones(len(free))),
                    method="trf",
                    jac="2-point",
                    loss="linear",
                    x_scale=1.0,
                    ftol=1e-8,
                    xtol=1e-8,
                    gtol=1e-8,
                    max_nfev=max_nfev,
                )
                # Endpoint is evaluated under the same actual-call cap, not an uncounted replay.
                residual = objective(np.asarray(fitted.x))
                p = expand(np.asarray(fitted.x))
                prediction = last_prediction[0]
                value = float(residual @ residual)
                attempt.update(
                    status="optimizer_converged" if fitted.success else "nfev_limited",
                    optimizer_nfev=int(fitted.nfev),
                    optimizer_success=bool(fitted.success),
                    parameters_SI=p.tolist(),
                    chi_square=value,
                    optimizer_message=str(fitted.message),
                    active_nuisance_bounds=np.asarray(fitted.active_mask).tolist(),
                )
                candidates.append(
                    dict(
                        chi_square=value,
                        physical=p,
                        prediction=prediction,
                        status=attempt["status"],
                        attempt_index=len(result["attempts"]) - 1,
                    )
                )
            except Exception as error:
                attempt.update(
                    status="forward_budget_exhausted"
                    if isinstance(error, ForwardBudgetExhausted)
                    else "numerical_failed",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
                if isinstance(error, ForwardBudgetExhausted) and evaluated_best is not None:
                    attempt.update(
                        parameters_SI=evaluated_best["physical"].tolist(),
                        chi_square=evaluated_best["chi_square"],
                    )
                    candidates.append(
                        dict(
                            evaluated_best,
                            status="forward_budget_exhausted",
                            attempt_index=len(result["attempts"]) - 1,
                        )
                    )
        best = min(candidates, key=lambda c: c["chi_square"])
        prediction = best["prediction"]
        result["profile_predicted_counts"][wi] = prediction
        result["profile_weighted_residuals"][wi, mask] = (prediction[mask] - y[mask]) / sigma[mask]
        row.update(
            status=best["status"],
            profile_chi_square=best["chi_square"],
            parameters_SI=best["physical"].tolist(),
            selected_attempt_index=best["attempt_index"],
            delta_profile_vs_saved_reference=best["chi_square"] - result["baseline_chi_square"],
            delta_frozen_vs_saved_reference=frozen_chi - result["baseline_chi_square"],
            nuisance_compensation_chi_square=frozen_chi - best["chi_square"],
            frozen_spectral_change_sigma_l2=float(
                np.linalg.norm((frozen_prediction[mask] - baseline[mask]) / sigma[mask])
            ),
            compensated_spectral_change_sigma_l2=float(
                np.linalg.norm((prediction[mask] - baseline[mask]) / sigma[mask])
            ),
            converged_attempts=sum(
                a["optimizer_success"] for a in result["attempts"] if a["width_index"] == wi
            ),
        )
    finite = [
        r["profile_chi_square"] for r in result["points"] if r["profile_chi_square"] is not None
    ]
    for row in result["points"]:
        row["delta_profile_vs_best_declared_grid"] = (
            None if row["profile_chi_square"] is None else row["profile_chi_square"] - min(finite)
        )
    return result
