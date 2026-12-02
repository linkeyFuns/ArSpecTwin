"""Retain subnormal affine-Gaussian tails while rejecting material negative signals."""

from typing import Any

import numpy as np

from arspectwin.infer.m1_joint_backend_audit import ACTIVE_FLOOR_COUNTS, ACTIVE_FLOOR_FRACTION

SUBNORMAL_NEGATIVE_LIMIT_COUNTS = float(1024 * np.finfo(float).tiny)


def compare_line_signals(cpu_signal: Any, analytic_signal: Any) -> tuple[float, float]:
    """No clipping: retain signed underflow entries in the full relative L2 difference."""
    cpu, analytic = np.asarray(cpu_signal, float), np.asarray(analytic_signal, float)
    if (cpu.ndim != 1 or not cpu.size or analytic.shape != cpu.shape
            or not np.isfinite(cpu).all() or not np.isfinite(analytic).all()
            or np.any(cpu < 0) or np.any(analytic < -SUBNORMAL_NEGATIVE_LIMIT_COUNTS)):
        raise ValueError("positive CPU and only subnormal analytic tail negatives required")
    norm = float(np.linalg.norm(cpu))
    active = cpu > max(ACTIVE_FLOOR_COUNTS, ACTIVE_FLOOR_FRACTION * float(cpu.max()))
    if norm <= 0 or not np.any(active):
        raise ValueError("nonzero peak-supported CPU signal required")
    return (float(np.linalg.norm(analytic - cpu) / norm),
            float(np.max(np.abs(analytic[active] - cpu[active]) / cpu[active])))
