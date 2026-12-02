"""Native-count six-parameter recovery facade, paired fixed-shape ablation and CPU gate."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.infer.m1_joint_backend_audit import (
    ACTIVE_MAX_RELATIVE_TOLERANCE,
    RELATIVE_L2_TOLERANCE,
    _signal_agreement,
)
from arspectwin.infer.m1_joint_response_background import (
    decode_joint_parameters,
    fit_joint_shape_observation,
)

FloatArray = NDArray[np.float64]
Arm = Literal["joint_shapes", "fixed_shapes"]
CountForwardSI = Callable[[FloatArray, float], FloatArray]


def starts_from_bounds(
    lower_SI: FloatArray, upper_SI: FloatArray, fractions: tuple[float, ...]
) -> FloatArray:
    lo, hi = np.asarray(lower_SI), np.asarray(upper_SI)
    if (
        lo.shape != (6,)
        or hi.shape != (6,)
        or not np.isfinite([lo, hi]).all()
        or np.any(lo[:4] <= 0)
        or np.any(hi <= lo)
        or np.any(np.abs(np.r_[lo[4:], hi[4:]]) >= 1)
    ):
        raise ValueError("six finite ordered SI bounds with positive first four required")
    if (
        not fractions
        or len(set(fractions)) != len(fractions)
        or any(not np.isfinite(f) or not 0 < f < 1 for f in fractions)
    ):
        raise ValueError("unique interior start fractions required")
    return np.stack(
        [
            np.r_[
                np.exp((1 - f) * np.log(lo[:4]) + f * np.log(hi[:4])), (1 - f) * lo[4:] + f * hi[4:]
            ]
            for f in fractions
        ]
    )


def backend_agreement(
    cpu_counts: FloatArray,
    fast_counts: FloatArray,
    geometry_mask: NDArray[np.bool_],
    dark_counts: float,
) -> dict[str, Any]:
    try:
        if (
            cpu_counts.ndim != 1
            or fast_counts.shape != cpu_counts.shape
            or geometry_mask.shape != cpu_counts.shape
            or geometry_mask.dtype != np.bool_
            or not geometry_mask.any()
            or not np.isfinite(dark_counts)
            or dark_counts < 0
        ):
            raise ValueError("aligned nonempty native audit geometry required")
        l2, active = _signal_agreement(
            cpu_counts[geometry_mask] - dark_counts, fast_counts[geometry_mask] - dark_counts
        )
        return dict(
            status="within_tolerance"
            if l2 <= RELATIVE_L2_TOLERANCE and active <= ACTIVE_MAX_RELATIVE_TOLERANCE
            else "outside_tolerance",
            relative_l2_signal_difference=l2,
            active_max_relative_signal_difference=active,
            error=None,
        )
    except Exception as e:
        return dict(
            status="numerical_failed",
            relative_l2_signal_difference=None,
            active_max_relative_signal_difference=None,
            error=dict(type=type(e).__name__, message=str(e)),
        )


def fit_observation_SI(
    observed_counts: FloatArray,
    sigma_counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: float,
    forward: CountForwardSI,
    lower_SI: FloatArray,
    upper_SI: FloatArray,
    starts_SI: FloatArray,
    *,
    arm: Arm,
    fixed_shapes: tuple[float, float],
    full_well_counts: float,
    relative_solution_tolerance: float,
) -> tuple[dict[str, Any], FloatArray]:
    """Mask exactly once; positive log coordinates in K and SI, not truth initialization.

    The inherited fitter is unit-agnostic. Its first log coordinate here is K,
    unlike its older eV caller. Only the forward facade converts to legacy atomic eV.
    """
    if (
        observed_counts.ndim != 1
        or sigma_counts.shape != observed_counts.shape
        or mask.shape != observed_counts.shape
        or mask.dtype != np.bool_
        or not np.isfinite(exposure_s)
        or exposure_s <= 0
    ):
        raise ValueError("aligned native observation/sigma/mask and exposure required")
    result = fit_joint_shape_observation(
        observed_counts[mask],
        sigma_counts[mask],
        lambda encoded: forward(decode_joint_parameters(encoded), exposure_s)[mask],
        lower_SI,
        upper_SI,
        starts_SI,
        arm=arm,
        fixed_shapes=fixed_shapes,
        full_well_counts=full_well_counts,
        relative_solution_tolerance=relative_solution_tolerance,
    )
    result["row"]["fit_pixel_count"] = int(mask.sum())
    result["row"]["first_encoded_coordinate"] = "log(excitation_temperature_K / 1 K)"
    prediction = np.full(observed_counts.shape, np.nan)
    if result["row"]["estimated_physical"] is not None:
        prediction = forward(
            np.asarray(result["row"]["estimated_physical"], dtype=float), exposure_s
        )
    return result, prediction
