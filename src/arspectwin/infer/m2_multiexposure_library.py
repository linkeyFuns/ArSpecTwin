"""Finite-library retrieval with observation-only masks and fixed count weights."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.instrument.general import GeneralSpectrometerModel


@dataclass(frozen=True)
class CandidateCountFit:
    candidate_id: str
    rank: int
    brightness_scale: float
    weighted_sse: float
    residual_norm: float
    saturation_limited: bool


@dataclass(frozen=True)
class CountLibraryRanking:
    candidates: tuple[CandidateCountFit, ...]
    usable_measurements: int
    unique_usable_pixels: int


def rank_multiexposure_counts(
    observed_counts: ArrayLike,
    exposures_s: ArrayLike,
    candidate_signal_rate_counts_s: ArrayLike,
    candidate_ids: tuple[str, ...],
    model: GeneralSpectrometerModel,
    aperture_mask: ArrayLike,
    *,
    valid_mask: ArrayLike | None = None,
) -> CountLibraryRanking:
    """Fit one nonnegative source scale per candidate, shared across all frames.

    Candidates contain source-only counts/s on exactly the instrument pixel grid.
    Observed counts include dark; negative dark-subtracted observations are retained.
    A common observation-derived mask and plug-in shot/read/ADC variance are used
    for every candidate. Templates are deterministic: no template shot variance is
    added. Saturated observations are excluded; nominally bright templates may be
    scaled down. Fitted means are capped below full well on usable measurements.
    Exact score ties sort by candidate_id. Raises ValueError for invalid input,
    no usable observations or a candidate with zero signal on all usable pixels.
    This fixed-weight score is not a probability or a low-count exact likelihood.
    """
    observed = np.asarray(observed_counts, dtype=np.float64)
    times = np.asarray(exposures_s, dtype=np.float64)
    rates = np.asarray(candidate_signal_rate_counts_s, dtype=np.float64)
    aperture = np.asarray(aperture_mask)
    pixels = model.pixel_centers_m.size
    if (
        model.nonlinearity_curvature != 0
        or times.ndim != 1
        or times.size == 0
        or not np.isfinite(times).all()
        or np.any(times <= 0)
        or observed.shape != (times.size, pixels)
        or not np.isfinite(observed).all()
        or np.any(observed < 0)
        or rates.shape != (len(candidate_ids), pixels)
        or not candidate_ids
        or not np.isfinite(rates).all()
        or np.any(rates < 0)
        or any(not isinstance(cid, str) or not cid.strip() for cid in candidate_ids)
        or len(set(candidate_ids)) != len(candidate_ids)
        or aperture.shape != (pixels,)
        or aperture.dtype != bool
    ):
        raise ValueError("finite linear count frames, source-rate library and unique IDs required")
    valid = np.ones(observed.shape, dtype=bool) if valid_mask is None else np.asarray(valid_mask)
    if valid.shape != observed.shape or valid.dtype != bool:
        raise ValueError("valid_mask must be a boolean observation-shaped array")
    usable = np.stack([detector_count_fit_mask(frame, model) for frame in observed])
    usable &= valid & aperture[None, :]
    if not usable.any():
        raise ValueError("no usable observed measurements")
    dark = model.dark_rate_counts_s * times[:, None]
    if np.any(dark >= model.full_well_counts):
        raise ValueError("dark expectation exceeds detector headroom")
    variance = (
        detector_count_standard_deviation_counts(observed.ravel(), model).reshape(observed.shape)
        ** 2
    )
    y = (observed - dark)[usable]
    v = variance[usable]
    headroom = np.broadcast_to(model.full_well_counts - dark, observed.shape)[usable]
    fitted: list[tuple[str, float, float, bool]] = []
    for cid, rate in zip(candidate_ids, rates, strict=True):
        x = (times[:, None] * rate[None, :])[usable]
        if not np.isfinite(x).all() or not np.any(x > 0):
            raise ValueError(
                "each candidate requires finite positive signal on usable measurements"
            )
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            denominator = float(np.sum(x * x / v))
            unconstrained = float(np.sum(x * y / v)) / denominator if denominator > 0 else np.nan
            cap = float(np.nextafter(np.min(headroom[x > 0] / x[x > 0]), 0))
            scale = min(max(unconstrained, 0), cap)
            sse = float(np.sum((y - scale * x) ** 2 / v))
        if not np.isfinite([denominator, unconstrained, cap, scale, sse]).all():
            raise ValueError("nonfinite candidate fit")
        fitted.append((cid, scale, sse, unconstrained > cap))
    fitted.sort(key=lambda f: (f[2], f[0]))
    return CountLibraryRanking(
        tuple(
            CandidateCountFit(cid, rank, scale, sse, float(np.sqrt(sse)), limited)
            for rank, (cid, scale, sse, limited) in enumerate(fitted, 1)
        ),
        int(usable.sum()),
        int(usable.any(axis=0).sum()),
    )
