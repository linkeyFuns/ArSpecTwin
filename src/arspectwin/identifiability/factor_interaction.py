"""A finite-factor multiplicative line reference, not an additional physical model."""

import numpy as np
from numpy.typing import ArrayLike, NDArray


def multiplicative_line_reference(
    baseline: ArrayLike, single_factor_lines: ArrayLike
) -> NDArray[np.float64]:
    """Apply measured single-factor ratios linewise; never floor a zero denominator."""
    base = np.asarray(baseline, dtype=float)
    factors = np.asarray(single_factor_lines, dtype=float)
    if (
        base.ndim != 1
        or not base.size
        or factors.ndim != 2
        or not factors.shape[0]
        or factors.shape[1] != base.size
        or not np.isfinite(base).all()
        or not np.isfinite(factors).all()
        or (base <= 0).any()
        or (factors < 0).any()
    ):
        raise ValueError("positive finite baseline and matching nonnegative factor lines required")
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        predicted = base * np.prod(factors / base, axis=0)
    if not np.isfinite(predicted).all():
        raise ValueError("finite multiplicative reference required")
    return np.asarray(predicted, dtype=np.float64)
