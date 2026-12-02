"""Signed native-pixel local contrasts; no intrinsic-width or radiance estimator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.learn.common_bands import DOMAIN_RELATIVE_TOLERANCE, _axis

FloatArray = NDArray[np.float64]
LocalMode = Literal["native_centers", "fractional_uniform"]
KINDS = (
    "sideband_contrast_rate_counts_s",
    "core_contrast_rate_counts_s",
    "first_scaled_center_moment_rate_counts_s",
    "second_scaled_center_moment_rate_counts_s",
    "sideband_background_window_rate_counts_s",
)
REGIONS = ("main", "core", "left_sideband", "right_sideband")
SIDE_DESIGN_CONDITION_MAX = 1e8


@dataclass(frozen=True)
class LocalGeometry:
    mode: LocalMode
    pixel_edges_m: FloatArray
    pixel_centers_m: FloatArray
    line_centers_m: FloatArray
    nominal_ilsf_fwhm_m: FloatArray
    half_width_m: FloatArray
    requested_bounds_m: FloatArray
    native_bounds_m: FloatArray
    region_weights: FloatArray
    region_pixel_counts: NDArray[np.int64]
    neighbor_center_counts: NDArray[np.int64]
    side_design_condition: FloatArray
    operator: FloatArray
    dependencies: NDArray[np.bool_]
    valid: NDArray[np.bool_]
    status: NDArray[np.str_]


@dataclass(frozen=True)
class LocalFeatures:
    rate_counts_s: FloatArray
    sigma_counts_s: FloatArray
    covariance_counts2_s2: FloatArray
    valid: NDArray[np.bool_]
    status: NDArray[np.str_]
    partial_rate_counts_s: FloatArray


def make_local_geometry(
    pixel_edges_m: FloatArray,
    line_centers_m: FloatArray,
    nominal_ilsf_fwhm_m: FloatArray,
    *,
    mode: LocalMode = "native_centers",
    fwhm_half_width_factor: float = 2.0,
    pixel_half_width_factor: float = 2.0,
    core_fraction: float = 0.25,
    side_inner_factor: float = 2.0,
    side_outer_factor: float = 3.0,
) -> LocalGeometry:
    """Freeze a linear five-feature operator per catalog line using nominal inputs only.

    Native-centre membership integrates whole native pixels, whose actual edges are
    saved; it is NOT whole-pixel containment inside the requested interval. Fractional
    ablation assumes uniform count density inside each pixel. Both shape moments use
    pixel centres, not reconstructed subpixel locations. Sideband interpolation fits
    a two-coordinate affine native count-density template without consulting targets.
    """
    edges = _axis(pixel_edges_m, "native pixel")
    centers = (edges[:-1] + edges[1:]) / 2
    lines, fwhm = np.asarray(line_centers_m, float), np.asarray(nominal_ilsf_fwhm_m, float)
    policy = [
        fwhm_half_width_factor,
        pixel_half_width_factor,
        core_fraction,
        side_inner_factor,
        side_outer_factor,
    ]
    if (
        mode not in {"native_centers", "fractional_uniform"}
        or lines.ndim != 1
        or not lines.size
        or fwhm.shape != lines.shape
        or not np.isfinite(lines).all()
        or (lines <= 0).any()
        or len(np.unique(lines)) != len(lines)
        or not np.isfinite(fwhm).all()
        or (fwhm <= 0).any()
        or not np.isfinite(policy).all()
        or fwhm_half_width_factor <= 0
        or pixel_half_width_factor <= 0
        or not 0 < core_fraction < 1
        or not 1 < side_inner_factor < side_outer_factor
    ):
        raise ValueError("valid unique SI line centres, nominal FWHM and window policy required")
    width = np.diff(edges)
    half = np.maximum(fwhm_half_width_factor * fwhm, pixel_half_width_factor * width.max())
    offsets = np.array(
        [
            [-1.0, 1.0],
            [-core_fraction, core_fraction],
            [-side_outer_factor, -side_inner_factor],
            [side_inner_factor, side_outer_factor],
        ]
    )
    bounds = lines[:, None, None] + half[:, None, None] * offsets[None, :, :]
    line_count, p, q = len(lines), len(centers), len(lines) * len(KINDS)
    weights = np.zeros((line_count, 4, p))
    native = np.full((line_count, 4, 2), np.nan)
    pixels = np.zeros((line_count, 4), dtype=np.int64)
    neighbors = np.zeros((line_count, 4), dtype=np.int64)
    operator, dependencies = np.zeros((q, p)), np.zeros((q, p), bool)
    valid, status = np.ones(q, bool), np.full(q, "ready", dtype="U32")
    condition = np.full(line_count, np.nan)
    for i in range(line_count):
        for j, (lo, hi) in enumerate(bounds[i]):
            w = (
                ((centers >= lo) & (centers < hi)).astype(float)
                if mode == "native_centers"
                else np.maximum(0, np.minimum(edges[1:], hi) - np.maximum(edges[:-1], lo)) / width
            )
            weights[i, j] = w
            selected = np.flatnonzero(w > 0)
            pixels[i, j] = len(selected)
            if len(selected):
                native[i, j] = [edges[selected[0]], edges[selected[-1] + 1]]
                neighbors[i, j] = int(
                    np.sum(
                        (lines >= native[i, j, 0])
                        & (lines < native[i, j, 1])
                        & (np.arange(line_count) != i)
                    )
                )
        start = i * len(KINDS)
        slot = slice(start, start + len(KINDS))
        domain_fraction = np.maximum(
            0, np.minimum(bounds[i, :, 1], edges[-1]) - np.maximum(bounds[i, :, 0], edges[0])
        ) / (bounds[i, :, 1] - bounds[i, :, 0])
        if (domain_fraction < 1 - DOMAIN_RELATIVE_TOLERANCE).any():
            valid[slot], status[slot] = False, "out_of_domain"
            continue
        if (pixels[i] == 0).any():
            valid[slot], status[slot] = False, "no_native_pixels"
            continue
        u = (centers - lines[i]) / half[i]
        # Dimensionless design avoids treating tiny SI metre entries as singular.
        basis = np.column_stack((width / half[i], width / half[i] * u))
        sides = weights[i, 2:]
        design = sides @ basis
        condition[i] = np.linalg.cond(design)
        if not np.isfinite(condition[i]) or condition[i] > SIDE_DESIGN_CONDITION_MAX:
            valid[slot], status[slot] = False, "degenerate_sidebands"
            continue
        interpolate = np.linalg.solve(design, sides)
        main, core = weights[i, :2]
        raw = np.vstack((main, core, main * u, main * u**2))
        background = (raw @ basis) @ interpolate
        operator[start : start + 4] = raw - background
        operator[start + 4] = background[0]
        side_pixels = sides.any(axis=0)
        dependencies[start : start + 4] = (raw != 0) | side_pixels[None, :]
        # Geometry dependencies include zero-moment main pixels as well; their mask
        # must not disappear just because u happens to be exactly zero.
        dependencies[start + 2 : start + 4] |= (main > 0)[None, :]
        dependencies[start + 4] = side_pixels
    if not np.isfinite(operator).all():
        raise ValueError("nonfinite local-feature operator")
    values = (
        edges,
        centers,
        lines.copy(),
        fwhm.copy(),
        half,
        bounds,
        native,
        weights,
        pixels,
        neighbors,
        condition,
        operator,
        dependencies,
        valid,
        status,
    )
    for value in values:
        value.setflags(write=False)
    return LocalGeometry(mode, *values)


def extract_local_lines(
    geometry: LocalGeometry,
    counts: FloatArray,
    sigma_counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: FloatArray,
) -> LocalFeatures:
    """Linear detector-rate features and full conditional covariance A diag(σ²) Aᵀ/t².

    Negative observations/contrasts remain signed. Invalid feature values and covariance
    rows/columns are NaN; partial sums are diagnostics, never completed model inputs.
    Stored native pixels are conditionally independent; no calibration/systematic,
    sideband-model or subpixel approximation uncertainty is inferred.
    """
    c, s, usable, t = (
        np.asarray(counts, float),
        np.asarray(sigma_counts, float),
        np.asarray(mask),
        np.asarray(exposure_s, float),
    )
    if (
        c.ndim != 2
        or c.shape[1] != len(geometry.pixel_centers_m)
        or s.shape != c.shape
        or usable.shape != c.shape
        or usable.dtype != np.bool_
    ):
        raise ValueError("native counts/sigma/boolean mask shape mismatch")
    if (
        not np.isfinite(c[usable]).all()
        or not np.isfinite(s[usable]).all()
        or (s[usable] < 0).any()
        or t.shape != (len(c),)
        or not np.isfinite(t).all()
        or (t <= 0).any()
    ):
        raise ValueError("finite usable counts/nonnegative sigma and positive exposure required")
    a = geometry.operator
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        partial = np.where(usable, c, 0) @ a.T / t[:, None]
        variance = np.where(usable, s, 0) ** 2
        covariance = np.empty((len(c), len(a), len(a)))
        for i in range(len(c)):
            covariance[i] = (a * variance[i][None, :]) @ a.T / t[i] ** 2
    if not np.isfinite(partial).all() or not np.isfinite(covariance).all():
        raise ValueError("local rate/covariance numerical overflow")
    complete = np.all(usable[:, None, :] | ~geometry.dependencies[None, :, :], axis=2)
    valid = complete & geometry.valid[None, :]
    status = np.broadcast_to(geometry.status, valid.shape).copy()
    status[~complete & geometry.valid[None, :]] = "incomplete_pixels"
    covariance = np.where(valid[:, :, None] & valid[:, None, :], covariance, np.nan)
    return LocalFeatures(
        np.where(valid, partial, np.nan),
        np.sqrt(np.diagonal(covariance, axis1=1, axis2=2)).copy(),
        covariance,
        valid,
        status,
        np.where(geometry.valid[None, :], partial, np.nan),
    )
