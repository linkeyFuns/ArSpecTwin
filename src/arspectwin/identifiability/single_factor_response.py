"""Amplitude and sum-normalized shape changes in saved deterministic signals."""

import numpy as np
from numpy.typing import ArrayLike


def signal_response(
    reference: ArrayLike, candidate: ArrayLike, *, dark: float = 0.0
) -> dict[str, float]:
    q, c = np.asarray(reference, dtype=float), np.asarray(candidate, dtype=float)
    if (
        q.ndim != 1
        or not q.size
        or c.shape != q.shape
        or not np.isfinite(q).all()
        or not np.isfinite(c).all()
        or not np.isfinite(dark)
        or dark < 0
        or (q < dark).any()
        or (c < dark).any()
    ):
        raise ValueError("matching finite signals above a nonnegative known dark required")
    q, c = q - dark, c - dark
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        sq, sc = float(q.sum()), float(c.sum())
        if min(sq, sc) <= 0 or not np.isfinite([sq, sc]).all():
            raise ValueError("positive finite integrated signal required")
        normalized_q, normalized_c = q / sq, c / sc
        result = dict(
            total_signal_ratio=sc / sq,
            fixed_relative_l2=float(np.linalg.norm(c - q) / np.linalg.norm(q)),
            normalized_shape_relative_l2=float(
                np.linalg.norm(normalized_c - normalized_q) / np.linalg.norm(normalized_q)
            ),
        )
    if not np.isfinite(list(result.values())).all():
        raise ValueError("finite response metrics required")
    return result
