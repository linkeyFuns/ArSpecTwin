"""Truth-free bounded width recovery, profiling nonnegative independent line radiances."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

import numpy as np
from pydantic import Field, model_validator
from scipy.optimize import least_squares, nnls

from arspectwin.instrument.line_tail_comparison import SUBNORMAL_NEGATIVE_LIMIT_COUNTS
from arspectwin.schemas import StrictModel

WidthMode = Literal["known_ilsf", "joint_widths"]


class WidthFitSettings(StrictModel):
    lower_widths_SI: tuple[float, float] = (6000.0, 5e-11)
    upper_widths_SI: tuple[float, float] = (12000.0, 2.5e-10)
    initial_log_fractions: tuple[tuple[float, float], ...] = ((0.2, 0.8), (0.5, 0.5), (0.8, 0.2))
    max_nfev: int = Field(default=80, ge=1, le=200)
    max_basis_calls_per_attempt: int = Field(default=300, ge=1, le=1000)
    boundary_tolerance: float = Field(default=1e-4, gt=0, lt=0.01)
    inter_start_tolerance: float = Field(default=0.02, gt=0, lt=0.5)
    objective_equivalence: float = Field(default=1e-6, gt=0)
    local_rank_relative_tolerance: float = Field(default=1e-6, gt=0, lt=0.01)

    @model_validator(mode="after")
    def support(self) -> WidthFitSettings:
        lo, hi = np.asarray(self.lower_widths_SI), np.asarray(self.upper_widths_SI)
        starts = np.asarray(self.initial_log_fractions)
        if (
            not np.isfinite(lo).all()
            or not np.isfinite(hi).all()
            or np.any(lo <= 0)
            or np.any(hi <= lo)
            or hi[0] > 299792.458
            or starts.ndim != 2
            or starts.shape[1] != 2
            or not 1 <= starts.shape[0] <= 5
            or not np.isfinite(starts).all()
            or np.any(starts <= 0)
            or np.any(starts >= 1)
        ):
            raise ValueError("positive ordered SI width support and interior two-coordinate starts")
        return self


class BasisBudgetExhausted(RuntimeError):
    pass


def fit_widths(
    matrix_forward: Callable[[float, float], Any],
    observed_counts: Any,
    sigma_counts: Any,
    mode: WidthMode,
    settings: WidthFitSettings,
    *,
    known_ilsf_fwhm_m: float,
) -> dict[str, Any]:
    """No source widths/line strengths/truth labels are inputs; known ILSF is explicit."""
    y, sigma = np.asarray(observed_counts, float), np.asarray(sigma_counts, float)
    if (
        mode not in ("known_ilsf", "joint_widths")
        or y.ndim != 1
        or y.size < 4
        or sigma.shape != y.shape
        or not np.isfinite(y).all()
        or np.any(y < -SUBNORMAL_NEGATIVE_LIMIT_COUNTS)
        or not np.isfinite(sigma).all()
        or np.any(sigma <= 0)
        or not np.isfinite(known_ilsf_fwhm_m)
        or known_ilsf_fwhm_m <= 0
    ):
        raise ValueError("finite matching line counts, positive weights and explicit known ILSF")
    lo, hi = np.log(settings.lower_widths_SI), np.log(settings.upper_widths_SI)
    dimension = 1 if mode == "known_ilsf" else 2
    result: dict[str, Any] = dict(
        mode=mode,
        status="no_converged_start",
        parameters_SI=None,
        line_radiances_W_m2_sr=None,
        chi_square=None,
        selected_attempt_index=None,
        attempts=[],
        basis_calls=0,
        boundary_indices=[],
        inter_start_log_support_separation=None,
        local_rank=None,
        normalized_singular_ratio=None,
        confidence_interval_computed=False,
        global_minimum_guaranteed=False,
        predicted_counts=np.full(y.size, np.nan),
        weighted_residuals=np.full(y.size, np.nan),
    )
    candidates: list[dict[str, Any]] = []
    for ai, fractions in enumerate(settings.initial_log_fractions):
        q0 = np.asarray(fractions[:dimension])
        attempt: dict[str, Any] = dict(
            attempt_index=ai,
            initial_log_fractions=q0.tolist(),
            status="running",
            basis_calls=0,
            optimizer_success=False,
            optimizer_nfev=None,
            parameters_SI=None,
            chi_square=None,
            error=None,
            boundary_indices=None,
        )
        result["attempts"].append(attempt)
        best: dict[str, Any] = {}
        last: dict[str, Any] = {}

        def objective(
            q: Any, record: Any = attempt, cached: Any = last, best_seen: Any = best
        ) -> Any:
            if record["basis_calls"] >= settings.max_basis_calls_per_attempt:
                raise BasisBudgetExhausted("actual basis evaluation budget including Jacobians")
            p = np.exp(lo + np.pad(np.asarray(q), (0, 2 - dimension)) * (hi - lo))
            if mode == "known_ilsf":
                p[1] = known_ilsf_fwhm_m
            record["basis_calls"] += 1
            result["basis_calls"] += 1
            matrix = np.asarray(matrix_forward(float(p[0]), float(p[1])), float)
            if (
                matrix.ndim != 2
                or matrix.shape[0] != y.size
                or not matrix.shape[1]
                or not np.isfinite(matrix).all()
            ):
                raise ValueError("finite native-pixel line-flux matrix required")
            weighted = matrix / sigma[:, None]
            norms = np.linalg.norm(weighted, axis=0)
            if np.any(norms <= 0):
                raise ValueError("all declared line amplitudes must have observable columns")
            coefficients, _ = nnls(weighted / norms, y / sigma, maxiter=30 * matrix.shape[1])
            radiances = coefficients / norms
            prediction = matrix @ radiances
            residual = (prediction - y) / sigma
            value = float(residual @ residual)
            cached.clear()
            cached.update(
                parameters_SI=p.tolist(),
                prediction=prediction.copy(),
                radiances=radiances.tolist(),
                q=np.asarray(q).tolist(),
                chi_square=value,
            )
            if not best_seen or value < best_seen["chi_square"]:
                best_seen.clear()
                best_seen.update(cached)
            return residual

        try:
            fitted = least_squares(
                objective,
                q0,
                bounds=(np.zeros(dimension), np.ones(dimension)),
                method="trf",
                jac="2-point",
                loss="linear",
                x_scale=1.0,
                ftol=1e-10,
                xtol=1e-10,
                gtol=1e-10,
                max_nfev=settings.max_nfev,
            )
            objective(
                fitted.x
            )  # Counted endpoint, so saved amplitudes correspond to selected widths.
            boundary = np.flatnonzero(
                (fitted.x <= settings.boundary_tolerance)
                | (fitted.x >= 1 - settings.boundary_tolerance)
            ).tolist()
            attempt.update(
                status="optimizer_converged" if fitted.success else "nfev_limited",
                optimizer_success=bool(fitted.success),
                optimizer_nfev=int(fitted.nfev),
                parameters_SI=last["parameters_SI"],
                chi_square=last["chi_square"],
                boundary_indices=boundary,
                optimizer_message=str(fitted.message),
            )
            if fitted.success:
                j = np.asarray(fitted.jac)
                norms = np.linalg.norm(j, axis=0)
                normalized = np.zeros_like(j)
                active = norms > 1e-12
                normalized[:, active] = j[:, active] / norms[active]
                singular = np.linalg.svd(normalized, compute_uv=False)
                rank = (
                    int(
                        np.count_nonzero(
                            singular > singular[0] * settings.local_rank_relative_tolerance
                        )
                    )
                    if singular[0]
                    else 0
                )
                candidates.append(
                    dict(
                        last,
                        attempt_index=ai,
                        boundary_indices=boundary,
                        local_rank=rank,
                        normalized_singular_ratio=float(singular[-1] / singular[0])
                        if singular[0]
                        else 0,
                    )
                )
        except Exception as error:
            attempt.update(
                status="basis_budget_exhausted"
                if isinstance(error, BasisBudgetExhausted)
                else "numerical_failed",
                error=dict(type=type(error).__name__, message=str(error)),
            )
        if best:
            attempt.update(
                best_evaluated_parameters_SI=best["parameters_SI"],
                best_evaluated_chi_square=best["chi_square"],
            )
    if not candidates:
        return result
    selected = min(candidates, key=lambda r: r["chi_square"])
    competitive = [
        r
        for r in candidates
        if r["chi_square"] <= selected["chi_square"] + settings.objective_equivalence
    ]
    separation = max(float(np.max(np.abs(np.asarray(r["q"]) - selected["q"]))) for r in competitive)
    status = (
        "boundary_limited"
        if selected["boundary_indices"]
        else "inter_start_ambiguous"
        if separation > settings.inter_start_tolerance
        else "locally_rank_deficient"
        if selected["local_rank"] < dimension
        else "partial_start_failure"
        if len(candidates) != len(settings.initial_log_fractions)
        else "interior_consistent"
    )
    result.update(
        status=status,
        parameters_SI=selected["parameters_SI"],
        line_radiances_W_m2_sr=selected["radiances"],
        chi_square=selected["chi_square"],
        selected_attempt_index=selected["attempt_index"],
        boundary_indices=selected["boundary_indices"],
        inter_start_log_support_separation=separation,
        local_rank=selected["local_rank"],
        normalized_singular_ratio=selected["normalized_singular_ratio"],
        predicted_counts=selected["prediction"],
        weighted_residuals=(selected["prediction"] - y) / sigma,
    )
    return result
