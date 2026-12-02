"""Fixed-window detector summaries; no radiance or intrinsic-width interpretation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class FeatureGeometry:
    feature_wavelength_m: FloatArray
    line_centers_m: FloatArray
    core_half_width_m: float
    sideband_inner_m: float
    sideband_outer_m: float
    background_degree: int
    reference_line_index: int
    include_line_ratios: bool
    include_second_moments: bool

    def __post_init__(self) -> None:
        w, c = self.feature_wavelength_m, self.line_centers_m
        if w.ndim != 1 or w.size < 3 or not np.isfinite(w).all() or np.any(np.diff(w) <= 0):
            raise ValueError("feature wavelength axis must be finite and increasing")
        if c.ndim != 1 or not c.size or not np.isfinite(c).all() or np.any(np.diff(c) <= 0):
            raise ValueError("line centers must be finite and increasing")
        if np.any(w <= 0) or np.any(c <= 0):
            raise ValueError("positive SI wavelengths required")
        if not 0 < self.core_half_width_m < self.sideband_inner_m < self.sideband_outer_m:
            raise ValueError("ordered finite window widths required")
        if not np.isfinite(self.sideband_outer_m):
            raise ValueError("finite window widths required")
        if np.any(np.diff(c) <= 2 * self.core_half_width_m):
            raise ValueError("core windows overlap")
        if not 0 <= self.reference_line_index < c.size or not 1 <= self.background_degree <= 3:
            raise ValueError("invalid reference line or background degree")
        pitch = np.min(np.diff(w))
        for center in c:
            core = w[abs(w - center) <= self.core_half_width_m]
            if core.size < 3 or np.any(np.diff(core) > pitch * 1.5):
                raise ValueError("line core requires at least three contiguous detector pixels")

    @property
    def wavelength_reference_m(self) -> float:
        return float((self.feature_wavelength_m[0] + self.feature_wavelength_m[-1]) / 2)

    @property
    def wavelength_scale_m(self) -> float:
        return float((self.feature_wavelength_m[-1] - self.feature_wavelength_m[0]) / 2)

    @property
    def names(self) -> list[str]:
        n = self.line_centers_m.size
        names = [f"log_line_integral_counts_per_s_{j}" for j in range(n)]
        if self.include_line_ratios:
            names += [
                f"log_line_ratio_{j}_to_{self.reference_line_index}"
                for j in range(n)
                if j != self.reference_line_index
            ]
        if self.include_second_moments:
            names += [f"log_second_moment_over_nm2_{j}" for j in range(n)]
        names += [
            f"detector_background_coefficient_counts_per_s_{j}"
            for j in range(self.background_degree + 1)
        ]
        return [*names, "log_exposure_over_1s"]

    @property
    def units(self) -> list[str]:
        n = self.line_centers_m.size
        count = n + (n - 1 if self.include_line_ratios else 0)
        count += n if self.include_second_moments else 0
        return ["1"] * count + ["counts/s"] * (self.background_degree + 1) + ["1"]


@dataclass(frozen=True)
class ExtractedFeatures:
    values: FloatArray
    valid: NDArray[np.bool_]
    line_integral_counts_per_s: FloatArray
    second_moment_m2: FloatArray
    valid_line_count: NDArray[np.int64]
    background_valid: NDArray[np.bool_]
    line_status: NDArray[np.str_]


def extract_features(
    geometry: FeatureGeometry,
    counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: FloatArray,
) -> ExtractedFeatures:
    """Each core is a sum of integrated pixel rates, not trapezoids across sparse pixels."""
    w, centers = geometry.feature_wavelength_m, geometry.line_centers_m
    if counts.ndim != 2 or counts.shape[1] != w.size or mask.shape != counts.shape:
        raise ValueError("feature count/mask shape mismatch")
    if mask.dtype != np.bool_ or not np.isfinite(counts[mask]).all():
        raise ValueError("usable counts must be finite with boolean masks")
    if (
        exposure_s.shape != (counts.shape[0],)
        or not np.isfinite(exposure_s).all()
        or np.any(exposure_s <= 0)
    ):
        raise ValueError("exposure must have positive finite seconds for every row")
    rate = np.where(mask, counts, 0.0) / exposure_s[:, None]
    if not np.isfinite(rate).all():
        raise ValueError("nonfinite count rate")
    n, lines = counts.shape[0], centers.size
    integral = np.full((n, lines), np.nan)
    moments = np.full((n, lines), np.nan)
    status = np.full((n, lines), "insufficient_sideband", dtype="U32")
    bg = np.full((n, geometry.background_degree + 1), np.nan)
    bg_valid = np.zeros(n, dtype=bool)
    u = (w - geometry.wavelength_reference_m) / geometry.wavelength_scale_m
    basis = np.polynomial.polynomial.polyvander(u, geometry.background_degree)
    distance = np.abs(w[:, None] - centers[None, :])
    away = np.all(distance > geometry.core_half_width_m, axis=1)
    for i in range(n):
        selected = mask[i] & np.all(distance >= geometry.sideband_inner_m, axis=1)
        if np.count_nonzero(selected) >= geometry.background_degree + 1:
            coefficients, _, rank, _ = np.linalg.lstsq(
                basis[selected], rate[i, selected], rcond=None
            )
            if rank == geometry.background_degree + 1:
                bg[i], bg_valid[i] = coefficients, True
        for j, center in enumerate(centers):
            core = distance[:, j] <= geometry.core_half_width_m
            if not mask[i, core].all():
                status[i, j] = "incomplete_core"
                continue
            side = (
                (distance[:, j] >= geometry.sideband_inner_m)
                & (distance[:, j] <= geometry.sideband_outer_m)
                & away
                & mask[i]
            )
            if np.count_nonzero(side) < 3:
                continue
            offset = (w - center) / geometry.sideband_outer_m
            local = np.column_stack((np.ones(w.size), offset))
            coefficients, _, rank, _ = np.linalg.lstsq(local[side], rate[i, side], rcond=None)
            if rank != 2:
                continue
            signal = rate[i, core] - local[core] @ coefficients
            area = float(signal.sum())
            integral[i, j] = area
            if area <= 0:
                status[i, j] = "nonpositive_integral"
                continue
            moment = float(np.sum(signal * (w[core] - center) ** 2) / area)
            moments[i, j] = moment
            status[i, j] = "ready" if moment > 0 else "nonpositive_second_moment"
    area_valid = np.isfinite(integral) & (integral > 0)
    log_area = np.full_like(integral, np.nan)
    log_area[area_valid] = np.log(integral[area_valid] / 1.0)  # rate / (1 counts/s)
    values, validity = [log_area], [area_valid]
    if geometry.include_line_ratios:
        reference = geometry.reference_line_index
        other = np.arange(lines) != reference
        ratio_valid = area_valid[:, other] & area_valid[:, reference, None]
        values.append(
            np.where(ratio_valid, log_area[:, other] - log_area[:, reference, None], np.nan)
        )
        validity.append(ratio_valid)
    if geometry.include_second_moments:
        moment_valid = area_valid & np.isfinite(moments) & (moments > 0)
        log_moment = np.full_like(moments, np.nan)
        log_moment[moment_valid] = np.log(moments[moment_valid] / 1e-18)  # 1 nm^2 in SI
        values.append(log_moment)
        validity.append(moment_valid)
    values.extend([bg, np.log(exposure_s)[:, None]])
    validity.extend([np.broadcast_to(bg_valid[:, None], bg.shape), np.ones((n, 1), bool)])
    return ExtractedFeatures(
        np.column_stack(values),
        np.column_stack(validity),
        integral,
        moments,
        area_valid.sum(axis=1).astype(np.int64),
        bg_valid,
        status,
    )
