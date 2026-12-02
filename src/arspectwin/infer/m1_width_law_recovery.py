"""Unit-labelled six-parameter width-law recovery with bounded counted multistarts."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator
from scipy.constants import c
from scipy.optimize import least_squares

from arspectwin.identifiability.m1_observation_sensitivity import decode_support, encode_support
from arspectwin.infer.m1_width_law_forward import M1WidthSourceState
from arspectwin.schemas import StrictModel
from arspectwin.spectra.gaussian_width_law import (
    MAX_VELOCITY_SIGMA_OVER_C,
    GaussianWidthLaw,
    WavelengthCoordinate,
)

FloatArray = NDArray[np.float64]
WidthLawMode = Literal["constant_wavelength", "constant_velocity"]


class WidthLawFitDomain(StrictModel):
    mode: WidthLawMode
    lower_parameters_SI: tuple[float, float, float, float, float, float]
    upper_parameters_SI: tuple[float, float, float, float, float, float]
    initial_support_fractions: tuple[float, ...] = Field(min_length=1, max_length=5)
    boundary_coordinate_tolerance: float = Field(gt=0, lt=1e-2)
    inter_start_coordinate_tolerance: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def declared_domain(self) -> WidthLawFitDomain:
        lo, hi = np.asarray(self.lower_parameters_SI), np.asarray(self.upper_parameters_SI)
        decode_support(np.full(6, 0.5), lo, hi)
        if np.any(lo[4:] <= -1) or np.any(hi[4:] >= 1):
            raise ValueError("shape domain must lie inside (-1,1)")
        fractions = np.asarray(self.initial_support_fractions)
        if (
            not np.isfinite(fractions).all()
            or np.any((fractions <= 0) | (fractions >= 1))
            or np.any(np.diff(fractions) <= 0)
        ):
            raise ValueError("unique increasing interior support starts required")
        if self.mode == "constant_velocity" and hi[2] / c > MAX_VELOCITY_SIGMA_OVER_C:
            raise ValueError("velocity domain exceeds declared first-order width-law scope")
        return self

    @property
    def parameter_names(self) -> list[str]:
        width = (
            "line_of_sight_velocity_sigma_m_s"
            if self.mode == "constant_velocity"
            else "intrinsic_gaussian_sigma_m"
        )
        return [
            "excitation_temperature_K",
            "total_upper_column_density_m2",
            width,
            "source_background_amplitude_W_m2_sr_m",
            "response_tilt_fraction",
            "background_slope_fraction",
        ]

    @property
    def parameter_units_SI(self) -> list[str]:
        return [
            "K",
            "m^-2",
            "m s^-1" if self.mode == "constant_velocity" else "m",
            "W m^-2 sr^-1 m^-1",
            "1",
            "1",
        ]


def source_and_law(
    parameters_SI: Any, mode: WidthLawMode, coordinate: WavelengthCoordinate
) -> tuple[M1WidthSourceState, GaussianWidthLaw]:
    """Mode-labelled vector boundary; never reinterpret the old third coordinate silently."""
    p = np.asarray(parameters_SI, dtype=float)
    if p.shape != (6,) or not np.isfinite(p).all():
        raise ValueError("six finite mode-labelled SI parameters required")
    source = M1WidthSourceState(
        excitation_temperature_K=p[0],
        total_upper_column_density_m2=p[1],
        source_background_amplitude_W_m2_sr_m=p[3],
        response_tilt_fraction=p[4],
        background_slope_fraction=p[5],
    )
    law = GaussianWidthLaw(
        mode=mode,
        wavelength_coordinate=coordinate,
        constant_sigma_m=float(p[2]) if mode == "constant_wavelength" else None,
        velocity_sigma_m_s=float(p[2]) if mode == "constant_velocity" else None,
    )
    return source, law


class ForwardBudgetExhausted(RuntimeError):
    """Actual predictions include numerical Jacobians and a counted final endpoint."""


def fit_width_law_observation(
    forward: Callable[[FloatArray, float], FloatArray],
    observed_counts: Any,
    sigma_counts: Any,
    fit_mask: Any,
    exposure_s: float,
    domain: WidthLawFitDomain,
    *,
    max_nfev: int,
    max_forward_calls_per_attempt: int,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Local WLS minima; retain all starts, bounds, budgets and nonconvergence states."""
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
        or max_nfev < 1
        or max_forward_calls_per_attempt < 1
    ):
        raise ValueError(
            "aligned active observations, positive weights/exposure and budgets required"
        )
    lo, hi = domain.lower_parameters_SI, domain.upper_parameters_SI
    attempts: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    result: dict[str, Any] = trace if trace is not None else {}
    result.update(
        status="fit_failed",
        parameters_SI=None,
        chi_square=None,
        selected_attempt_index=None,
        attempts=attempts,
        forward_calls=0,
        converged_attempts=0,
        boundary_indices=[],
        inter_start_support_max_separation=None,
        inconsistent_solutions=None,
        parameter_names=domain.parameter_names,
        parameter_units_SI=domain.parameter_units_SI,
        confidence_interval_computed=False,
        global_minimum_guaranteed=False,
        predicted_counts=np.full(y.shape, np.nan),
        weighted_residuals=np.full(y.shape, np.nan),
        attempt_predicted_counts=np.full((len(domain.initial_support_fractions), y.size), np.nan),
    )
    for ai, fraction in enumerate(domain.initial_support_fractions):
        attempt = dict(
            attempt_index=ai,
            initial_support_fraction=fraction,
            initial_parameters_SI=decode_support(np.full(6, fraction), lo, hi).tolist(),
            status="running",
            forward_calls=0,
            optimizer_nfev=None,
            optimizer_success=False,
            parameters_SI=None,
            chi_square=None,
            error=None,
            active_bounds=None,
        )
        attempts.append(attempt)
        evaluated_best: dict[str, Any] | None = None
        last_prediction = [np.full(y.shape, np.nan)]

        def objective(
            q: FloatArray,
            record: dict[str, Any] = attempt,
            last: list[FloatArray] = last_prediction,
        ) -> FloatArray:
            nonlocal evaluated_best
            if record["forward_calls"] >= max_forward_calls_per_attempt:
                raise ForwardBudgetExhausted(
                    "actual prediction budget exhausted including Jacobian calls"
                )
            p = decode_support(q, lo, hi)
            record["forward_calls"] += 1
            result["forward_calls"] += 1
            prediction = np.asarray(forward(p, exposure_s), dtype=float)
            if prediction.shape != y.shape or not np.isfinite(prediction[mask]).all():
                raise ValueError("finite aligned active predictions required")
            residual = (prediction[mask] - y[mask]) / sigma[mask]
            value = float(residual @ residual)
            last[0] = prediction.copy()
            if evaluated_best is None or value < evaluated_best["chi_square"]:
                evaluated_best = dict(
                    parameters_SI=p.tolist(), prediction=prediction.copy(), chi_square=value
                )
            return residual

        try:
            fitted = least_squares(
                objective,
                np.full(6, fraction),
                bounds=(np.zeros(6), np.ones(6)),
                method="trf",
                jac="2-point",
                loss="linear",
                x_scale=1.0,
                ftol=1e-8,
                xtol=1e-8,
                gtol=1e-8,
                max_nfev=max_nfev,
            )
            residual = objective(np.asarray(fitted.x))
            attempt.update(
                status="optimizer_converged" if fitted.success else "nfev_limited",
                optimizer_success=bool(fitted.success),
                optimizer_nfev=int(fitted.nfev),
                parameters_SI=decode_support(fitted.x, lo, hi).tolist(),
                chi_square=float(residual @ residual),
                active_bounds=np.asarray(fitted.active_mask).tolist(),
                optimizer_message=str(fitted.message),
            )
            candidates.append(
                dict(
                    attempt_index=ai,
                    parameters_SI=attempt["parameters_SI"],
                    chi_square=attempt["chi_square"],
                    prediction=last_prediction[0].copy(),
                )
            )
            result["attempt_predicted_counts"][ai] = last_prediction[0]
        except Exception as error:
            limited = isinstance(error, ForwardBudgetExhausted)
            attempt.update(
                status="forward_budget_exhausted" if limited else "numerical_failed",
                error=dict(type=type(error).__name__, message=str(error)),
            )
            if evaluated_best is not None:
                attempt["best_evaluated_parameters_SI"] = evaluated_best["parameters_SI"]
                attempt["best_evaluated_chi_square"] = evaluated_best["chi_square"]
                result["attempt_predicted_counts"][ai] = evaluated_best["prediction"]
                if limited:
                    attempt.update(
                        parameters_SI=evaluated_best["parameters_SI"],
                        chi_square=evaluated_best["chi_square"],
                    )
                    candidates.append(dict(evaluated_best, attempt_index=ai))
    successful = [a for a in attempts if a["optimizer_success"]]
    result["converged_attempts"] = len(successful)
    if successful:
        q_success = np.stack([encode_support(a["parameters_SI"], lo, hi) for a in successful])
        separation = float(np.max(np.ptp(q_success, axis=0)))
        result.update(
            inter_start_support_max_separation=separation,
            inconsistent_solutions=separation > domain.inter_start_coordinate_tolerance,
        )
    if candidates:
        best = min(candidates, key=lambda candidate: candidate["chi_square"])
        attempt = attempts[best["attempt_index"]]
        q = encode_support(best["parameters_SI"], lo, hi)
        boundary = np.flatnonzero(
            (q <= domain.boundary_coordinate_tolerance)
            | (q >= 1 - domain.boundary_coordinate_tolerance)
        ).tolist()
        status = (
            (
                "boundary_limited"
                if boundary
                else "inconsistent_solutions"
                if result["inconsistent_solutions"]
                else "converged"
            )
            if attempt["optimizer_success"]
            else attempt["status"]
        )
        result.update(
            status=status,
            parameters_SI=best["parameters_SI"],
            chi_square=best["chi_square"],
            selected_attempt_index=best["attempt_index"],
            boundary_indices=boundary,
            predicted_counts=best["prediction"],
        )
        result["weighted_residuals"][mask] = (best["prediction"][mask] - y[mask]) / sigma[mask]
    return result
