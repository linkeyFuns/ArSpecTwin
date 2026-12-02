"""Source-bound branching descriptors and conditional detector-background proxies."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np
from numpy.typing import NDArray

from arspectwin.schemas import Transition

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class BranchPair:
    first_index: int
    second_index: int
    upper_level_id: str
    first_transition_id: str
    second_transition_id: str
    energy_radiance_ratio_current_convention: float


def discover_pairs(transitions: list[Transition]) -> list[BranchPair]:
    """Use source upper IDs and A/lambda, matching the current M1 energy convention."""
    pairs = []
    for i, j in combinations(range(len(transitions)), 2):
        first, second = transitions[i], transitions[j]
        if first.upper_level_id != second.upper_level_id:
            continue
        if first.wavelength_medium != second.wavelength_medium:
            raise ValueError("branch pair has incompatible wavelength media")
        ratio = (first.einstein_a_s / first.wavelength_nm) / (
            second.einstein_a_s / second.wavelength_nm
        )
        pairs.append(
            BranchPair(i, j, first.upper_level_id, first.transition_id, second.transition_id, ratio)
        )
    if not pairs:
        raise ValueError("no same-upper-state branch pair in selected source")
    return pairs


def _coordinate(w: FloatArray, endpoints_m: tuple[float, float]) -> FloatArray:
    low, high = endpoints_m
    if not np.isfinite(endpoints_m).all() or not 0 < low < high:
        raise ValueError("positive ordered SI coordinate bounds required")
    return np.asarray(2 * (w - 0.5 * (low + high)) / (high - low), dtype=float)


@dataclass(frozen=True)
class BranchFeatures:
    values: FloatArray
    valid: NDArray[np.bool_]
    response_proxy: FloatArray
    pair_response_proxy_raw: FloatArray
    status: NDArray[np.str_]


def branch_features(
    integrals_counts_per_s: FloatArray,
    centers_m: FloatArray,
    pairs: list[BranchPair],
    response_endpoints_m: tuple[float, float],
) -> BranchFeatures:
    if integrals_counts_per_s.ndim != 2 or integrals_counts_per_s.shape[1] != centers_m.size:
        raise ValueError("branch integral/center shape mismatch")
    x = _coordinate(centers_m, response_endpoints_m)
    n, p = integrals_counts_per_s.shape[0], len(pairs)
    values = np.full((n, 2 * p + 1), np.nan)
    raw = np.full((n, p), np.nan)
    status = np.full((n, p), "invalid_integral", dtype="U40")
    weights = np.empty(p)
    for k, pair in enumerate(pairs):
        i, j = pair.first_index, pair.second_index
        if not 0 <= i < j < centers_m.size or not np.isfinite(
            pair.energy_radiance_ratio_current_convention
        ):
            raise ValueError("invalid branch pair inventory")
        first, second = integrals_counts_per_s[:, i], integrals_counts_per_s[:, j]
        usable = np.isfinite(first) & np.isfinite(second) & (first > 0) & (second > 0)
        weights[k] = (x[j] - x[i]) ** 2
        if weights[k] == 0 or pair.energy_radiance_ratio_current_convention <= 0:
            raise ValueError("branch pair has zero leverage or invalid ratio")
        log_ratio = np.full(n, np.nan)
        log_ratio[usable] = (
            np.log(first[usable])
            - np.log(second[usable])
            - np.log(pair.energy_radiance_ratio_current_convention)
        )
        values[:, k] = log_ratio
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            ratio = np.exp(log_ratio)
            denominator = ratio * x[j] - x[i]
            estimate = (1 - ratio) / denominator
        raw[:, k] = estimate
        well_conditioned = usable & np.isfinite(estimate) & (np.abs(denominator) > 1e-12)
        accepted = well_conditioned & (np.abs(estimate) < 1)
        values[accepted, p + k] = estimate[accepted]
        status[usable, k] = "singular_response_proxy"
        status[well_conditioned, k] = "nonphysical_response_proxy"
        status[accepted, k] = "ready"
    proxy = np.full(n, np.nan)
    valid_proxy = np.isfinite(values[:, p : 2 * p])
    for i in range(n):
        valid = valid_proxy[i]
        if valid.any():
            proxy[i] = np.average(values[i, p : 2 * p][valid], weights=weights[valid])
    values[:, -1] = proxy
    return BranchFeatures(values, np.isfinite(values), proxy, raw, status)


@dataclass(frozen=True)
class BackgroundFeatures:
    values: FloatArray
    valid: NDArray[np.bool_]
    status: NDArray[np.str_]


def background_separation(
    w_m: FloatArray,
    counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: FloatArray,
    centers_m: FloatArray,
    exclusion_half_width_m: float,
    response_proxy: FloatArray,
    response_endpoints_m: tuple[float, float],
    source_endpoints_m: tuple[float, float],
    dark_rate_counts_per_s: float,
) -> BackgroundFeatures:
    """Divide observed continuum by a branch-derived affine response; this is a proxy.

    Response acts before ILSF in the actual solver. Post-pixel division here is not an exact
    new forward backend and is never labeled an independently calibrated physical estimate.
    """
    n = counts.shape[0]
    if counts.ndim != 2 or counts.shape[1] != w_m.size or mask.shape != counts.shape:
        raise ValueError("background count shape mismatch")
    if mask.dtype != np.bool_ or not np.isfinite(counts[mask]).all():
        raise ValueError("background usable counts invalid")
    if exposure_s.shape != (n,) or np.any(exposure_s <= 0) or not np.isfinite(exposure_s).all():
        raise ValueError("background exposure invalid")
    if (
        response_proxy.shape != (n,)
        or not np.isfinite(dark_rate_counts_per_s)
        or dark_rate_counts_per_s < 0
    ):
        raise ValueError("background response/dark-rate contract invalid")
    xr, xs = _coordinate(w_m, response_endpoints_m), _coordinate(w_m, source_endpoints_m)
    basis = np.polynomial.polynomial.polyvander(xs, 2)
    away = np.all(np.abs(w_m[:, None] - centers_m[None, :]) >= exclusion_half_width_m, axis=1)
    values = np.full((n, 3), np.nan)
    status = np.full(n, "response_unavailable", dtype="U40")
    for i in range(n):
        r = response_proxy[i]
        if not np.isfinite(r) or abs(r) >= 1:
            continue
        factor = 1 + r * xr
        if np.any(factor <= 0):
            status[i] = "nonpositive_response"
            continue
        selected = away & mask[i]
        status[i] = "insufficient_background"
        if np.count_nonzero(selected) < 3:
            continue
        rate = (counts[i, selected] / exposure_s[i] - dark_rate_counts_per_s) / factor[selected]
        coefficients, _, rank, _ = np.linalg.lstsq(basis[selected], rate, rcond=None)
        if rank != 3 or not np.isfinite(coefficients).all():
            continue
        if coefficients[0] <= 0:
            status[i] = "nonpositive_background_intercept"
            continue
        values[i] = [
            np.log(coefficients[0] / 1.0),
            coefficients[1] / coefficients[0],
            coefficients[2] / coefficients[0],
        ]
        status[i] = "ready"
    return BackgroundFeatures(values, np.isfinite(values), status)
