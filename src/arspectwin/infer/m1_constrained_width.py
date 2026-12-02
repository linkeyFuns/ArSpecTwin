"""M1 count-space joint fit with an admissible independent Gaussian ILSF constraint."""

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
from arspectwin.infer.m1_counts import make_m1_log_expected_count_forward
from arspectwin.infer.m1_source_background_recovery import _with_source_background
from arspectwin.infer.multistart import OptimizationAttempt, fit_wls_multistart
from arspectwin.instrument import GaussianLineInstrumentOperator, GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, Transition
from arspectwin.spectra import atomic_m1_line_radiance

FloatArray = NDArray[np.float64]
Mode = Literal["fixed_ilsf", "independent_constraint", "no_constraint"]
Status = Literal[
    "recovered",
    "boundary_limited",
    "fit_failed",
    "not_identifiable",
    "insufficient_pixels",
    "saturated_fit_pixel",
]
SOURCE_TEMPLATE_RELATIVE_L2_TOLERANCE = 1e-8


@dataclass(frozen=True)
class M1ConstrainedWidthResult:
    mode: Mode
    status: Status
    fit_pixel_count: int
    estimated_physical: tuple[float, float, float, float] | None
    ilsf_fwhm_m: float | None
    data_chi_square: float | None
    constraint_chi_square: float | None
    successful_attempts: int
    inconsistent_solutions: bool | None
    attempts: tuple[OptimizationAttempt, ...]
    constraint_snapshot_sha256: str | None
    constraint_source_sha256: str | None


def _blocked(mode: Mode, status: Status, pixel_count: int) -> M1ConstrainedWidthResult:
    return M1ConstrainedWidthResult(
        mode, status, pixel_count, None, None, None, None, 0, None, (), None, None
    )


def _valid_source_unit(values: ArrayLike, pixel_count: int) -> FloatArray:
    unit = np.asarray(values, dtype=np.float64)
    if unit.shape != (pixel_count,) or not np.all(np.isfinite(unit)) or np.any(unit < 0.0):
        raise ValueError("source-background unit counts must match finite nonnegative pixels")
    return unit


def fit_m1_constrained_width(
    *,
    mode: Mode,
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    instrument: GeneralSpectrometerModel,
    observed_counts: ArrayLike,
    standard_deviation_counts: ArrayLike,
    fit_mask: ArrayLike,
    source_background_unit_counts: ArrayLike,
    lower_bounds: tuple[float, float, float, float],
    upper_bounds: tuple[float, float, float, float],
    initial_points: Sequence[tuple[float, float, float, float]],
    constraint: LoadedIlsfWidthConstraint | None = None,
    ilsf_fwhm_bounds_m: tuple[float, float] | None = None,
    source_unit_at_ilsf_bounds_counts: tuple[ArrayLike, ArrayLike] | None = None,
    minimum_fit_pixels: int = 10,
    relative_solution_tolerance_in_log_space: float = 0.1,
) -> M1ConstrainedWidthResult:
    """Fit temperature, upper-column density, intrinsic width and source amplitude.

    The independent arm adds ILSF FWHM and its external measurement as one weighted
    datum. A fixed source template is admitted only after CPU endpoint invariance on
    exactly the selected fit pixels; otherwise this restricted method fails closed.
    Excitation temperature is not electron temperature.
    """
    if mode not in ("fixed_ilsf", "independent_constraint", "no_constraint"):
        raise ValueError("unknown M1 constrained-width mode")
    required_minimum = 6 if mode == "independent_constraint" else 5
    if minimum_fit_pixels < required_minimum:
        raise ValueError(f"minimum fit pixels must be at least {required_minimum}")
    count = instrument.pixel_centers_m.size
    observed = np.asarray(observed_counts, dtype=np.float64)
    sigma = np.asarray(standard_deviation_counts, dtype=np.float64)
    mask = np.asarray(fit_mask, dtype=np.bool_)
    source_unit = _valid_source_unit(source_background_unit_counts, count)
    if mask.shape != (count,):
        raise ValueError("M1 fit mask must match instrument pixels")
    if (
        observed.shape != (count,)
        or sigma.shape != (count,)
        or not np.all(np.isfinite(observed))
        or not np.all(np.isfinite(sigma))
        or np.any(observed < 0.0)
        or np.any(sigma <= 0.0)
        or not np.any(source_unit[mask] > 0.0)
    ):
        raise ValueError("M1 count arrays or source-background fit mask are invalid")
    centers_m = np.asarray([item.wavelength_nm * 1e-9 for item in transitions])
    base_operator = GaussianLineInstrumentOperator.from_model(instrument, centers_m)
    fixed_line_forward = make_m1_log_expected_count_forward(
        snapshot, transitions, base_operator, fit_mask=mask
    )
    lower = np.asarray(lower_bounds, dtype=np.float64)
    upper = np.asarray(upper_bounds, dtype=np.float64)
    starts = np.asarray(initial_points, dtype=np.float64)
    if (
        lower.shape != (4,)
        or upper.shape != (4,)
        or starts.ndim != 2
        or starts.shape[1] != 4
        or starts.shape[0] == 0
        or not np.all(np.isfinite(lower))
        or not np.all(np.isfinite(upper))
        or not np.all(np.isfinite(starts))
        or np.any(lower <= 0.0)
        or np.any(upper <= lower)
        or np.any(starts <= lower)
        or np.any(starts >= upper)
    ):
        raise ValueError("M1 physical fit bounds and starts must be finite and interior")
    selected_count = int(np.count_nonzero(mask))
    if mode == "no_constraint":
        if (
            constraint is not None
            or ilsf_fwhm_bounds_m is not None
            or source_unit_at_ilsf_bounds_counts is not None
        ):
            raise ValueError("no-constraint ablation cannot receive an ILSF constraint")
        return _blocked(mode, "not_identifiable", selected_count)
    if selected_count < minimum_fit_pixels:
        return _blocked(mode, "insufficient_pixels", selected_count)
    if np.any(observed[mask] >= instrument.full_well_counts):
        return _blocked(mode, "saturated_fit_pixel", selected_count)
    if mode == "fixed_ilsf":
        if (
            constraint is not None
            or ilsf_fwhm_bounds_m is not None
            or source_unit_at_ilsf_bounds_counts is not None
        ):
            raise ValueError("fixed-ILSF arm cannot receive an ILSF constraint")
        forward: Callable[[FloatArray], FloatArray] = _with_source_background(
            fixed_line_forward, source_unit[mask]
        )
        fit_observed = observed[mask]
        fit_sigma = sigma[mask]
        log_starts = np.log(starts)
        bounds = np.log(lower), np.log(upper)
        fresh_constraint = None
    else:
        if (
            constraint is None
            or ilsf_fwhm_bounds_m is None
            or source_unit_at_ilsf_bounds_counts is None
        ):
            raise ValueError(
                "independent ILSF arm requires reviewed constraint, bounds and source endpoints"
            )
        fresh_constraint = require_independent_ilsf_width_constraint(
            constraint.snapshot_path, constraint.source_path, instrument, centers_m
        )
        if fresh_constraint.snapshot_file_sha256 != constraint.snapshot_file_sha256:
            raise ValueError("ILSF constraint snapshot changed after loading")
        fwhm_lower_m, fwhm_upper_m = ilsf_fwhm_bounds_m
        measured_fwhm_m = fresh_constraint.snapshot.ilsf_fwhm_m
        if not (
            np.isfinite(fwhm_lower_m)
            and np.isfinite(fwhm_upper_m)
            and 0.0 < fwhm_lower_m < measured_fwhm_m < fwhm_upper_m
        ):
            raise ValueError("ILSF FWHM fit bounds must contain the calibration width")
        for endpoint in source_unit_at_ilsf_bounds_counts:
            endpoint_unit = _valid_source_unit(endpoint, count)
            relative_l2 = float(
                np.linalg.norm((endpoint_unit - source_unit)[mask])
                / np.linalg.norm(source_unit[mask])
            )
            if relative_l2 > SOURCE_TEMPLATE_RELATIVE_L2_TOLERANCE:
                raise ValueError("ILSF-dependent source template needs a variable-width model")

        def constrained_forward(log_parameters: FloatArray) -> FloatArray:
            temperature_eV, upper_column_m2, intrinsic_m, amplitude, fwhm_m = np.exp(
                log_parameters
            )
            varying_model = replace(
                instrument,
                ilsf_fwhm_m=np.full_like(instrument.ilsf_fwhm_m, fwhm_m),
            )
            operator = GaussianLineInstrumentOperator.from_model(varying_model, centers_m)
            lines = atomic_m1_line_radiance(
                snapshot,
                transitions,
                excitation_temperature_eV=float(temperature_eV),
                total_upper_column_density_m2=float(upper_column_m2),
            )
            line_counts = operator.expected_linear_counts(
                lines.integrated_line_radiance_W_m2_sr, float(intrinsic_m)
            )
            prediction = line_counts[mask] + amplitude * source_unit[mask]
            return np.append(prediction, fwhm_m)

        forward = constrained_forward
        fit_observed = np.append(observed[mask], measured_fwhm_m)
        fit_sigma = np.append(sigma[mask], fresh_constraint.snapshot.standard_uncertainty_m)
        log_starts = np.column_stack(
            (np.log(starts), np.full(starts.shape[0], np.log(measured_fwhm_m)))
        )
        bounds = (
            np.append(np.log(lower), np.log(fwhm_lower_m)),
            np.append(np.log(upper), np.log(fwhm_upper_m)),
        )
    fit = fit_wls_multistart(
        fit_observed,
        fit_sigma,
        forward,
        initial_points=log_starts,
        parameter_scales=np.ones(log_starts.shape[1]),
        bounds=bounds,
        relative_solution_tolerance=relative_solution_tolerance_in_log_space,
    )
    constraint_snapshot_hash = (
        fresh_constraint.snapshot_file_sha256 if fresh_constraint is not None else None
    )
    constraint_source_hash = (
        fresh_constraint.source_file_sha256 if fresh_constraint is not None else None
    )
    if fit.best_parameters is None:
        return M1ConstrainedWidthResult(
            mode,
            "fit_failed",
            selected_count,
            None,
            None,
            None,
            None,
            fit.successful_attempts,
            fit.inconsistent_solutions,
            fit.attempts,
            constraint_snapshot_hash,
            constraint_source_hash,
        )
    best_prediction = forward(fit.best_parameters)
    residual = (best_prediction[:selected_count] - observed[mask]) / sigma[mask]
    data_chi_square = float(residual @ residual)
    constraint_chi_square = (
        float(((best_prediction[-1] - fit_observed[-1]) / fit_sigma[-1]) ** 2)
        if fresh_constraint is not None
        else None
    )
    physical = np.exp(fit.best_parameters)
    estimated = tuple(float(value) for value in physical[:4])
    return M1ConstrainedWidthResult(
        mode=mode,
        status="boundary_limited" if fit.best_solution_on_boundary else "recovered",
        fit_pixel_count=selected_count,
        estimated_physical=(estimated[0], estimated[1], estimated[2], estimated[3]),
        ilsf_fwhm_m=(
            float(physical[4])
            if fresh_constraint is not None
            else float(instrument.ilsf_fwhm_m[0])
        ),
        data_chi_square=data_chi_square,
        constraint_chi_square=constraint_chi_square,
        successful_attempts=fit.successful_attempts,
        inconsistent_solutions=fit.inconsistent_solutions,
        attempts=fit.attempts,
        constraint_snapshot_sha256=constraint_snapshot_hash,
        constraint_source_sha256=constraint_source_hash,
    )
