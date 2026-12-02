"""Failure-retaining source-grid refinement audit for deterministic M1 pixel counts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument import GeneralSpectrometerObservation
from arspectwin.spectra import AtomicM1Spectrum

FloatArray = NDArray[np.float64]
RefinementStatus = Literal["baseline", "evaluated", "simulation_error"]
AuditStatus = Literal["converged", "not_converged", "refinement_error"]


@dataclass(frozen=True)
class M1GridRefinementRecord:
    refinement_level: int
    source_grid_points: int
    maximum_grid_step_m: float
    resolution_ok: bool
    status: RefinementStatus
    relative_l1_signal_count_difference: float | None
    maximum_pixel_difference_over_peak_signal: float | None
    reason_code: str | None
    error_message: str | None

    def __post_init__(self) -> None:
        if self.refinement_level < 0 or self.source_grid_points < 3:
            raise ValueError("grid refinement level and point count must be valid")
        if not np.isfinite(self.maximum_grid_step_m) or self.maximum_grid_step_m <= 0.0:
            raise ValueError("grid refinement step must be positive and finite")
        if self.status == "simulation_error":
            if self.reason_code is None or self.error_message is None:
                raise ValueError("failed refinement requires a reason")
        elif self.error_message is not None:
            raise ValueError("successful refinement cannot contain an exception message")

    def manifest_record(self) -> dict[str, object]:
        return {
            "refinement_level": self.refinement_level,
            "source_grid_points": self.source_grid_points,
            "maximum_grid_step_m": self.maximum_grid_step_m,
            "resolution_ok": bool(self.resolution_ok),
            "status": self.status,
            "relative_l1_signal_count_difference": self.relative_l1_signal_count_difference,
            "maximum_pixel_difference_over_peak_signal": (
                self.maximum_pixel_difference_over_peak_signal
            ),
            "reason_code": self.reason_code,
            "error_message": self.error_message,
        }


@dataclass(frozen=True)
class M1GridConvergenceAudit:
    status: AuditStatus
    relative_tolerance: float
    minimum_required_resolution_m: float
    maximum_refinements: int
    records: tuple[M1GridRefinementRecord, ...]
    final_intrinsic: AtomicM1Spectrum
    final_detector: GeneralSpectrometerObservation

    def __post_init__(self) -> None:
        if not self.records or self.records[0].status != "baseline":
            raise ValueError("grid convergence audit needs a baseline record")
        if any(record.refinement_level != index for index, record in enumerate(self.records)):
            raise ValueError("grid convergence audit must retain every attempted level in order")
        if self.status == "converged" and (
            len(self.records) < 2 or self.records[-1].status != "evaluated"
        ):
            raise ValueError("convergence requires a completed refinement")
        if self.status == "refinement_error" and self.records[-1].status != "simulation_error":
            raise ValueError("refinement errors require an explicit failed record")

    def manifest_record(self) -> dict[str, object]:
        return {
            "status": self.status,
            "relative_tolerance": self.relative_tolerance,
            "minimum_required_resolution_m": self.minimum_required_resolution_m,
            "maximum_refinements": self.maximum_refinements,
            "records": [record.manifest_record() for record in self.records],
        }


class M1GridConvergenceError(ValueError):
    """Carry all attempted grid records when the requested tolerance was not met."""

    def __init__(self, audit: M1GridConvergenceAudit) -> None:
        self.audit = audit
        last = audit.records[-1]
        super().__init__(
            f"M1 source-grid {audit.status} after {last.refinement_level} refinements "
            f"({last.source_grid_points} points; reason={last.reason_code}; "
            f"relative L1={last.relative_l1_signal_count_difference})"
        )


def _comparison_metrics(
    previous: GeneralSpectrometerObservation,
    refined: GeneralSpectrometerObservation,
    *,
    dark_counts: float,
) -> tuple[float | None, float | None]:
    earlier = np.maximum(previous.expected_linear_counts - dark_counts, 0.0)
    later = np.maximum(refined.expected_linear_counts - dark_counts, 0.0)
    if (
        earlier.shape != later.shape
        or not np.all(np.isfinite(earlier))
        or not np.all(np.isfinite(later))
    ):
        raise ValueError("grid-refinement detector count arrays are incompatible or nonfinite")
    total = float(np.sum(later))
    peak = float(np.max(later))
    if not np.isfinite(total) or not np.isfinite(peak) or total <= 0.0 or peak <= 0.0:
        return None, None
    difference = np.abs(later - earlier)
    return float(np.sum(difference) / total), float(np.max(difference) / peak)


def run_m1_source_grid_convergence(
    initial_wavelength_m: FloatArray,
    initial_intrinsic: AtomicM1Spectrum,
    initial_detector: GeneralSpectrometerObservation,
    evaluator: Callable[[FloatArray], tuple[AtomicM1Spectrum, GeneralSpectrometerObservation]],
    *,
    relative_tolerance: float,
    minimum_required_resolution_m: float,
    maximum_refinements: int,
    dark_counts: float,
) -> M1GridConvergenceAudit:
    """Regenerate the source on midpoint-refined grids; never interpolate an old line profile."""

    if not np.isfinite(relative_tolerance) or not 0.0 < relative_tolerance < 1.0:
        raise ValueError("grid convergence tolerance must lie strictly between zero and one")
    if not np.isfinite(minimum_required_resolution_m) or minimum_required_resolution_m <= 0.0:
        raise ValueError("minimum required source-grid resolution must be positive and finite")
    if maximum_refinements < 1:
        raise ValueError("grid convergence requires at least one allowed refinement")
    if not np.isfinite(dark_counts) or dark_counts < 0.0:
        raise ValueError("dark counts must be non-negative and finite")
    grid = np.asarray(initial_wavelength_m, dtype=np.float64)
    if (
        grid.ndim != 1
        or grid.size < 3
        or not np.all(np.isfinite(grid))
        or np.any(np.diff(grid) <= 0.0)
    ):
        raise ValueError("initial source grid must be finite and strictly increasing")
    if initial_intrinsic.wavelength_m.shape != grid.shape:
        raise ValueError("initial intrinsic spectrum does not match source grid")
    coordinate_roundoff_m = 32.0 * np.finfo(np.float64).eps * max(
        abs(float(grid[0])), abs(float(grid[-1]))
    )
    records = [M1GridRefinementRecord(
        refinement_level=0,
        source_grid_points=grid.size,
        maximum_grid_step_m=float(np.max(np.diff(grid))),
        resolution_ok=bool(
            np.max(np.diff(grid)) <= minimum_required_resolution_m + coordinate_roundoff_m
        ),
        status="baseline",
        relative_l1_signal_count_difference=None,
        maximum_pixel_difference_over_peak_signal=None,
        reason_code=None,
        error_message=None,
    )]
    intrinsic = initial_intrinsic
    detector = initial_detector
    status: AuditStatus = "not_converged"
    for level in range(1, maximum_refinements + 1):
        requested_points = 2 * (grid.size - 1) + 1
        if requested_points > 2_000_001:
            records.append(M1GridRefinementRecord(
                refinement_level=level,
                source_grid_points=requested_points,
                maximum_grid_step_m=float(np.max(np.diff(grid))) / 2.0,
                resolution_ok=False,
                status="simulation_error",
                relative_l1_signal_count_difference=None,
                maximum_pixel_difference_over_peak_signal=None,
                reason_code="grid_point_limit_exceeded",
                error_message="refined source grid would exceed 2,000,001 points",
            ))
            status = "refinement_error"
            break
        refined_grid = np.linspace(grid[0], grid[-1], requested_points)
        step = float(np.max(np.diff(refined_grid)))
        resolution_ok = bool(step <= minimum_required_resolution_m + coordinate_roundoff_m)
        try:
            refined_intrinsic, refined_detector = evaluator(refined_grid)
            relative_l1, max_over_peak = _comparison_metrics(
                detector, refined_detector, dark_counts=dark_counts
            )
        except Exception as error:  # noqa: BLE001 - retain the failed grid attempt.
            records.append(M1GridRefinementRecord(
                refinement_level=level,
                source_grid_points=refined_grid.size,
                maximum_grid_step_m=step,
                resolution_ok=resolution_ok,
                status="simulation_error",
                relative_l1_signal_count_difference=None,
                maximum_pixel_difference_over_peak_signal=None,
                reason_code="refinement_simulation_error",
                error_message=f"{type(error).__name__}: {error}",
            ))
            status = "refinement_error"
            break
        if relative_l1 is None or max_over_peak is None:
            reason = "reference_signal_unavailable"
        elif not resolution_ok:
            reason = "source_resolution_insufficient"
        elif relative_l1 > relative_tolerance or max_over_peak > relative_tolerance:
            reason = "pixel_count_grid_difference"
        else:
            reason = None
        records.append(M1GridRefinementRecord(
            refinement_level=level,
            source_grid_points=refined_grid.size,
            maximum_grid_step_m=step,
            resolution_ok=resolution_ok,
            status="evaluated",
            relative_l1_signal_count_difference=relative_l1,
            maximum_pixel_difference_over_peak_signal=max_over_peak,
            reason_code=reason,
            error_message=None,
        ))
        intrinsic, detector, grid = refined_intrinsic, refined_detector, refined_grid
        if reason is None:
            status = "converged"
            break
    return M1GridConvergenceAudit(
        status=status,
        relative_tolerance=relative_tolerance,
        minimum_required_resolution_m=minimum_required_resolution_m,
        maximum_refinements=maximum_refinements,
        records=tuple(records),
        final_intrinsic=intrinsic,
        final_detector=detector,
    )
