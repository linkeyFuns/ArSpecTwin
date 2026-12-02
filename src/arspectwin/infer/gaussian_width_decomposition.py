"""Restricted Gaussian line-width decomposition with explicit constraint ablation.

This numerical kernel assumes known integrated line radiances. It is not an M1 joint
temperature/column-density fit and does not claim calibration from synthetic tests.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.infer.ilsf_width_constraint import (
    LoadedIlsfWidthConstraint,
    require_independent_ilsf_width_constraint,
)
from arspectwin.infer.multistart import OptimizationAttempt, fit_wls_multistart
from arspectwin.instrument import GaussianLineInstrumentOperator, GeneralSpectrometerModel

FloatArray = NDArray[np.float64]
Mode = Literal["fixed_ilsf", "independent_constraint", "no_constraint"]
Status = Literal["recovered", "boundary_limited", "fit_failed", "not_identifiable"]


@dataclass(frozen=True)
class GaussianWidthDecompositionResult:
    mode: Mode
    status: Status
    intrinsic_sigma_m: float | None
    ilsf_fwhm_m: float | None
    data_chi_square: float | None
    constraint_chi_square: float | None
    successful_attempts: int
    attempts: tuple[OptimizationAttempt, ...]
    constraint_snapshot_sha256: str | None
    constraint_source_sha256: str | None


def _positive_bounds(name: str, bounds: tuple[float, float]) -> tuple[float, float]:
    lower, upper = bounds
    if not (np.isfinite(lower) and np.isfinite(upper) and 0.0 < lower < upper):
        raise ValueError(f"{name} must be finite, positive, and ordered")
    return lower, upper


def fit_gaussian_width_decomposition(
    *,
    mode: Mode,
    instrument: GeneralSpectrometerModel,
    line_centers_m: ArrayLike,
    integrated_line_radiance_W_m2_sr: ArrayLike,
    observed_counts: ArrayLike,
    standard_deviation_counts: ArrayLike,
    fit_mask: ArrayLike,
    intrinsic_sigma_bounds_m: tuple[float, float],
    intrinsic_sigma_initial_m: Sequence[float],
    constraint: LoadedIlsfWidthConstraint | None = None,
    ilsf_fwhm_bounds_m: tuple[float, float] | None = None,
    relative_solution_tolerance_in_log_space: float = 0.1,
) -> GaussianWidthDecompositionResult:
    """Fit known-radiance line widths, or explicitly preserve non-identifiability.

    The independent-width arm adds one measured FWHM as a WLS datum with its stated SI
    standard uncertainty. It does not turn synthetic instrument assumptions into data.
    """
    if mode not in ("fixed_ilsf", "independent_constraint", "no_constraint"):
        raise ValueError("unknown Gaussian width-decomposition mode")
    lower_m, upper_m = _positive_bounds("intrinsic sigma bounds", intrinsic_sigma_bounds_m)
    starts_m = np.asarray(intrinsic_sigma_initial_m, dtype=np.float64)
    if (
        starts_m.ndim != 1
        or starts_m.size == 0
        or not np.all(np.isfinite(starts_m))
        or np.any(starts_m <= lower_m)
        or np.any(starts_m >= upper_m)
    ):
        raise ValueError("intrinsic sigma starts must lie strictly inside bounds")
    centers_m = np.asarray(line_centers_m, dtype=np.float64)
    radiance = np.asarray(integrated_line_radiance_W_m2_sr, dtype=np.float64)
    observed = np.asarray(observed_counts, dtype=np.float64)
    sigma = np.asarray(standard_deviation_counts, dtype=np.float64)
    selected = np.asarray(fit_mask, dtype=np.bool_)
    pixel_count = instrument.pixel_centers_m.size
    if (
        observed.shape != (pixel_count,)
        or sigma.shape != observed.shape
        or selected.shape != observed.shape
        or not np.any(selected)
        or not np.all(np.isfinite(observed))
        or not np.all(np.isfinite(sigma))
        or np.any(sigma <= 0.0)
    ):
        raise ValueError("width-decomposition count arrays or fit mask are invalid")
    base_operator = GaussianLineInstrumentOperator.from_model(instrument, centers_m)
    if radiance.shape != centers_m.shape or not np.all(np.isfinite(radiance)):
        raise ValueError("integrated line radiance must match finite line centers")
    if np.any(radiance < 0.0) or not np.any(radiance > 0.0):
        raise ValueError("integrated line radiance must include a positive line")
    if mode == "no_constraint":
        if constraint is not None or ilsf_fwhm_bounds_m is not None:
            raise ValueError("no-constraint ablation cannot receive an ILSF constraint")
        return GaussianWidthDecompositionResult(
            mode, "not_identifiable", None, None, None, None, 0, (), None, None
        )
    if mode == "fixed_ilsf":
        if constraint is not None or ilsf_fwhm_bounds_m is not None:
            raise ValueError("fixed-ILSF ablation cannot receive an ILSF constraint")

        def fixed_forward(log_parameters: FloatArray) -> FloatArray:
            return base_operator.expected_linear_counts(radiance, float(np.exp(log_parameters[0])))[
                selected
            ]

        forward: Callable[[FloatArray], FloatArray] = fixed_forward
        fit_observed = observed[selected]
        fit_sigma = sigma[selected]
        starts = np.log(starts_m)[:, None]
        bounds = (np.log([lower_m]), np.log([upper_m]))
        fresh_constraint = None
    else:
        if constraint is None or ilsf_fwhm_bounds_m is None:
            raise ValueError("independent-constraint mode requires reviewed ILSF input and bounds")
        fresh_constraint = require_independent_ilsf_width_constraint(
            constraint.snapshot_path,
            constraint.source_path,
            instrument,
            centers_m,
        )
        if fresh_constraint.snapshot_file_sha256 != constraint.snapshot_file_sha256:
            raise ValueError("ILSF constraint snapshot changed after loading")
        fwhm_lower_m, fwhm_upper_m = _positive_bounds("ILSF FWHM bounds", ilsf_fwhm_bounds_m)
        measured_fwhm_m = fresh_constraint.snapshot.ilsf_fwhm_m
        if not fwhm_lower_m < measured_fwhm_m < fwhm_upper_m:
            raise ValueError("measured ILSF FWHM must lie strictly inside fit bounds")

        def constrained_forward(log_parameters: FloatArray) -> FloatArray:
            intrinsic_m, fwhm_m = np.exp(log_parameters)
            varying_model = replace(
                instrument,
                ilsf_fwhm_m=np.full_like(instrument.ilsf_fwhm_m, fwhm_m),
            )
            operator = GaussianLineInstrumentOperator.from_model(varying_model, centers_m)
            counts = operator.expected_linear_counts(radiance, float(intrinsic_m))
            return np.append(counts[selected], fwhm_m)

        forward = constrained_forward
        fit_observed = np.append(observed[selected], measured_fwhm_m)
        fit_sigma = np.append(sigma[selected], fresh_constraint.snapshot.standard_uncertainty_m)
        starts = np.column_stack(
            (np.log(starts_m), np.full(starts_m.size, np.log(measured_fwhm_m)))
        )
        bounds = (
            np.log([lower_m, fwhm_lower_m]),
            np.log([upper_m, fwhm_upper_m]),
        )
    fit = fit_wls_multistart(
        fit_observed,
        fit_sigma,
        forward,
        initial_points=starts,
        parameter_scales=np.ones(starts.shape[1]),
        bounds=bounds,
        relative_solution_tolerance=relative_solution_tolerance_in_log_space,
    )
    if fit.best_parameters is None:
        return GaussianWidthDecompositionResult(
            mode,
            "fit_failed",
            None,
            None,
            None,
            None,
            fit.successful_attempts,
            fit.attempts,
            fresh_constraint.snapshot_file_sha256 if fresh_constraint is not None else None,
            fresh_constraint.source_file_sha256 if fresh_constraint is not None else None,
        )
    predicted = forward(fit.best_parameters)
    data_residual = (predicted[: np.count_nonzero(selected)] - observed[selected]) / sigma[selected]
    data_chi_square = float(data_residual @ data_residual)
    constraint_chi_square: float | None = (
        float(((predicted[-1] - fit_observed[-1]) / fit_sigma[-1]) ** 2)
        if fresh_constraint is not None
        else None
    )
    return GaussianWidthDecompositionResult(
        mode=mode,
        status="boundary_limited" if fit.best_solution_on_boundary else "recovered",
        intrinsic_sigma_m=float(np.exp(fit.best_parameters[0])),
        ilsf_fwhm_m=(
            float(np.exp(fit.best_parameters[1]))
            if fresh_constraint is not None
            else float(instrument.ilsf_fwhm_m[0])
        ),
        data_chi_square=data_chi_square,
        constraint_chi_square=constraint_chi_square,
        successful_attempts=fit.successful_attempts,
        attempts=fit.attempts,
        constraint_snapshot_sha256=(
            fresh_constraint.snapshot_file_sha256 if fresh_constraint is not None else None
        ),
        constraint_source_sha256=(
            fresh_constraint.source_file_sha256 if fresh_constraint is not None else None
        ),
    )
