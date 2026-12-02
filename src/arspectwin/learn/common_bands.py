"""Conservative band sums of integrated native pixel counts, with conditional covariance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
ProjectionMode = Literal["fractional_overlap", "whole_pixels"]
DOMAIN_RELATIVE_TOLERANCE = 1e-12


@dataclass(frozen=True)
class BandGeometry:
    pixel_edges_m: FloatArray
    band_edges_m: FloatArray
    mode: ProjectionMode
    weights: FloatArray
    contributing_width_m: FloatArray
    covered_width_m: FloatArray
    domain_coverage_fraction: FloatArray
    effective_bounds_m: FloatArray
    native_bounds_m: FloatArray


@dataclass(frozen=True)
class CommonBandFeatures:
    rate_counts_s: FloatArray
    sigma_counts_s: FloatArray
    covariance_counts2_s2: FloatArray
    valid: NDArray[np.bool_]
    status: NDArray[np.str_]
    usable_width_m: FloatArray
    partial_rate_counts_s: FloatArray
    partial_covariance_counts2_s2: FloatArray


def _axis(values: FloatArray, label: str) -> FloatArray:
    result = np.array(values, dtype=np.float64, copy=True)
    if (
        result.ndim != 1
        or len(result) < 2
        or not np.isfinite(result).all()
        or np.any(result <= 0)
        or np.any(np.diff(result) <= 0)
    ):
        raise ValueError(label + " must be positive, finite, strictly increasing SI edges")
    return result


def make_band_geometry(
    pixel_edges_m: FloatArray,
    band_edges_m: FloatArray,
    *,
    mode: ProjectionMode = "fractional_overlap",
) -> BandGeometry:
    """Fractional edges assume uniform count density inside each already-integrated pixel.

    Whole-pixel ablation intentionally omits crossing pixels; its actual support is saved.
    Neither mode deconvolves the ILSF or estimates intrinsic radiance/resolution.
    """
    if mode not in ("fractional_overlap", "whole_pixels"):
        raise ValueError("unsupported band projection mode")
    pixel, bands = _axis(pixel_edges_m, "pixel"), _axis(band_edges_m, "band")
    overlap = np.maximum(
        0.0,
        np.minimum(bands[1:, None], pixel[None, 1:])
        - np.maximum(bands[:-1, None], pixel[None, :-1]),
    )
    if mode == "fractional_overlap":
        weights = overlap / np.diff(pixel)[None, :]
        contributing = overlap
    else:
        weights = (
            (pixel[None, :-1] >= bands[:-1, None]) & (pixel[None, 1:] <= bands[1:, None])
        ).astype(np.float64)
        contributing = weights * np.diff(pixel)[None, :]
    covered = contributing.sum(axis=1)
    domain_coverage = np.maximum(
        0.0,
        np.minimum(bands[1:], pixel[-1]) - np.maximum(bands[:-1], pixel[0]),
    ) / np.diff(bands)
    effective = np.full((len(bands) - 1, 2), np.nan)
    native = np.full_like(effective, np.nan)
    for index in range(len(effective)):
        selected = np.flatnonzero(weights[index] > 0)
        if len(selected):
            lo, hi = pixel[selected[0]], pixel[selected[-1] + 1]
            native[index] = [lo, hi]
            effective[index] = (
                [max(lo, bands[index]), min(hi, bands[index + 1])]
                if mode == "fractional_overlap"
                else [lo, hi]
            )
    for array in (pixel, bands, weights, contributing, covered, domain_coverage, effective, native):
        array.setflags(write=False)
    return BandGeometry(
        pixel, bands, mode, weights, contributing, covered, domain_coverage, effective, native
    )


def extract_common_bands(
    geometry: BandGeometry,
    counts: FloatArray,
    sigma_counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: FloatArray,
) -> CommonBandFeatures:
    """Use y=W*c/t and Cov(y)=W*diag(sigma^2)*W.T/t^2.

    Native pixels are assumed conditionally independent. Stored sigma is an input estimate;
    calibration/systematic/subpixel approximation uncertainty is not included. All invalid
    feature values and their covariance rows/columns remain NaN, never zero imputed.
    """
    counts, sigma = np.asarray(counts, dtype=float), np.asarray(sigma_counts, dtype=float)
    usable, exposure = np.asarray(mask), np.asarray(exposure_s, dtype=float)
    if (
        counts.ndim != 2
        or counts.shape[1] != len(geometry.pixel_edges_m) - 1
        or sigma.shape != counts.shape
        or usable.shape != counts.shape
        or usable.dtype != np.bool_
    ):
        raise ValueError("native counts/sigma/boolean mask shape mismatch")
    if (
        not np.isfinite(counts[usable]).all()
        or not np.isfinite(sigma[usable]).all()
        or np.any(sigma[usable] < 0)
    ):
        raise ValueError("usable native counts and nonnegative sigma must be finite")
    if (
        exposure.shape != (counts.shape[0],)
        or not np.isfinite(exposure).all()
        or np.any(exposure <= 0)
    ):
        raise ValueError("positive finite exposure seconds required for every slot")
    w = geometry.weights
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        observed = np.where(usable, counts, 0.0)
        variance = np.square(np.where(usable, sigma, 0.0))
        partial = observed @ w.T / exposure[:, None]
        covariance = np.empty((counts.shape[0], len(w), len(w)))
        for index in range(len(counts)):
            covariance[index] = (w * variance[index][None, :]) @ w.T / exposure[index] ** 2
    if not np.isfinite(partial).all() or not np.isfinite(covariance).all():
        raise ValueError("band rate/covariance overflow or underflow")
    selected = w > 0
    complete = np.all(usable[:, None, :] | ~selected[None, :, :], axis=2)
    domain_ok = geometry.domain_coverage_fraction >= 1 - DOMAIN_RELATIVE_TOLERANCE
    any_pixels = selected.any(axis=1)
    valid = complete & domain_ok[None, :] & any_pixels[None, :]
    status = np.full(
        valid.shape,
        "ready" if geometry.mode == "fractional_overlap" else "ready_native_subset",
        dtype="U32",
    )
    status[~complete] = "incomplete_pixels"
    status[:, ~any_pixels] = "no_native_pixels"
    status[:, ~domain_ok] = "out_of_domain"
    values = np.where(valid, partial, np.nan)
    valid_covariance = np.where(valid[:, :, None] & valid[:, None, :], covariance, np.nan)
    sigma_features = np.sqrt(np.diagonal(valid_covariance, axis1=1, axis2=2)).copy()
    usable_width = usable.astype(float) @ geometry.contributing_width_m.T
    return CommonBandFeatures(
        values, sigma_features, valid_covariance, valid, status, usable_width, partial, covariance
    )
