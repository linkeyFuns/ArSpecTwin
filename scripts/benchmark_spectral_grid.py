"""Measure source and array quadrature against independent finite-window integrals."""

from __future__ import annotations

import argparse
import json
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil, log, sqrt
from pathlib import Path
from time import perf_counter
from typing import Self

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator
from scipy.integrate import quad_vec
from scipy.optimize import brentq, minimize_scalar
from scipy.special import ndtr, voigt_profile

from arspectwin.instrument.general import (
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.broadband_forward import build_broadband_source_grid
from arspectwin.spectra.broadening import thermal_doppler_sigma_m
from arspectwin.spectra.lines import intrinsic_spectrum

_NM = 1e-9
FloatArray = NDArray[np.float64]


class Line(StrictModel):
    center_nm: float = Field(gt=0, allow_inf_nan=False)
    radiance_W_m2_sr: float = Field(gt=0, allow_inf_nan=False)
    gamma_nm: float = Field(ge=0, allow_inf_nan=False)


class Case(StrictModel):
    name: str = Field(min_length=1)
    band_nm: tuple[float, float]
    temperature_K: float = Field(gt=0, allow_inf_nan=False)
    fwhm_nm: float = Field(gt=0, allow_inf_nan=False)
    pixels: int = Field(ge=2, le=1024)
    lines: tuple[Line, ...] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def _band(self) -> Self:
        lo, hi = self.band_nm
        if not (0 < lo < hi and np.isfinite(hi)):
            raise ValueError("benchmark band must be finite, positive and increasing")
        return self


class Mesh(StrictModel):
    name: str
    ilsf_divisions: int = Field(ge=1, le=128)
    core_samples: int = Field(ge=3, le=513)
    adaptive: bool


class Benchmark(StrictModel):
    cases: tuple[Case, ...] = Field(min_length=1)
    meshes: tuple[Mesh, ...] = Field(min_length=1)
    max_grid_points: int = Field(ge=3, le=300_000)
    max_pair_evaluations: int = Field(ge=1)

    @model_validator(mode="after")
    def _unique_names(self) -> Self:
        if len({case.name for case in self.cases}) != len(self.cases):
            raise ValueError("benchmark case names must be unique")
        if len({mesh.name for mesh in self.meshes}) != len(self.meshes):
            raise ValueError("benchmark mesh names must be unique")
        return self


@dataclass(frozen=True)
class _Reference:
    line_area: FloatArray
    pixels: FloatArray
    quad_error_estimate: float
    line_error_estimates: FloatArray


def _reference(
    case: Case, sigmas_nm: FloatArray, source_window: tuple[float, float],
    *, only_centers_in_band: bool,
) -> _Reference:
    """Integrate Voigt source against analytic Gaussian pixel weights, in nm."""
    edges = np.linspace(*case.band_nm, case.pixels + 1)
    ilsf_sigma = case.fwhm_nm / (2 * sqrt(2 * log(2)))
    contributions = np.zeros((len(case.lines), case.pixels))
    line_area = np.zeros(len(case.lines))
    errors = np.zeros(len(case.lines))
    for index, (line, sigma) in enumerate(zip(case.lines, sigmas_nm, strict=True)):
        center = line.center_nm
        if only_centers_in_band and not edges[0] <= center <= edges[-1]:
            continue
        width = max(float(sigma), line.gamma_nm)
        lo, hi = ((bound - center) / width for bound in source_window)
        points = [point for point in (-128, -32, -8, -2, 0, 2, 8, 32, 128) if lo < point < hi]

        def integrand(
            u: float, center: float = center, width: float = width, sigma_nm: float = float(sigma),
            gamma_nm: float = line.gamma_nm,
        ) -> FloatArray:
            wl = center + width * u
            density = float(voigt_profile(width * u, sigma_nm, gamma_nm))
            z = (edges - wl) / ilsf_sigma
            # In the positive tail, use survival probabilities to retain small counts.
            probability = np.where(z[:-1] > 0, -np.diff(ndtr(-z)), np.diff(ndtr(z)))
            return np.concatenate(([1.0], probability)) * (width * density)

        result, error = quad_vec(
            integrand, lo, hi, points=points, epsabs=1e-12, epsrel=1e-10, limit=1000,
        )
        resolved = np.asarray(result, dtype=np.float64) * line.radiance_W_m2_sr
        line_area[index], contributions[index] = resolved[0], resolved[1:]
        errors[index] = float(error) * line.radiance_W_m2_sr
    return _Reference(line_area, contributions.sum(axis=0), float(errors.sum()), errors)


def _rel(value: float, reference: float) -> float | None:
    return abs(value / reference - 1.0) if reference else None


def _comparison(value: float, reference: float, reference_floor: float = 0.0) -> dict[str, object]:
    return {
        "actual": value,
        "reference": reference,
        "absolute_error": abs(value - reference),
        "relative_error": _rel(value, reference) if abs(reference) > reference_floor else None,
    }


def _peak_shape(
    wavelength_nm: FloatArray, density: FloatArray,
    analytic: Callable[[float], float] | None = None,
) -> tuple[float | None, float, float | None]:
    """Peak and width of the half-height component containing the dominant peak."""
    i = int(density.argmax())
    height = float(density[i])
    if not height:
        return None, height, None
    center = float(wavelength_nm[i])
    if analytic is not None and 0 < i < density.size - 1:
        left, right = map(float, wavelength_nm[[i - 1, i + 1]])
        fitted = minimize_scalar(
            lambda u: -analytic(left + float(u) * (right - left)),
            bounds=(0.0, 1.0), method="bounded",
        )
        candidate = left + float(fitted.x) * (right - left)
        candidate_height = analytic(candidate)
        if candidate_height >= height:
            center, height = candidate, candidate_height
    half = height / 2
    left_indices = np.flatnonzero(density[:i] <= half)
    right_indices = np.flatnonzero(density[i + 1:] <= half)
    if not left_indices.size or not right_indices.size:
        return center, height, None
    left_i, right_i = int(left_indices[-1]), i + 1 + int(right_indices[0])
    lo, hi = float(wavelength_nm[left_i]), float(wavelength_nm[right_i])
    if analytic is not None:
        lower = brentq(lambda x: analytic(x) - half, lo, center)
        upper = brentq(lambda x: analytic(x) - half, center, hi)
    else:
        lower = float(np.interp(half, density[left_i:left_i + 2], wavelength_nm[left_i:left_i + 2]))
        upper = float(np.interp(half, density[right_i - 1:right_i + 1][::-1],
                                wavelength_nm[right_i - 1:right_i + 1][::-1]))
    return center, height, upper - lower


def _count_quality(counts: FloatArray, reference: _Reference) -> dict[str, object]:
    delta = counts - reference.pixels
    absolute = np.abs(delta)
    worst = int(absolute.argmax())
    ref_total = float(reference.pixels.sum())
    local = reference.pixels >= 1.0
    return {
        "pixel_l1_absolute_counts": float(absolute.sum()),
        "pixel_l1_relative": (
            float(absolute.sum()) / ref_total if ref_total > reference.quad_error_estimate else None
        ),
        "largest_absolute_pixel_error": {
            "pixel_index": worst,
            "signed_error_counts": float(delta[worst]),
            **_comparison(float(counts[worst]), float(reference.pixels[worst]),
                          reference.quad_error_estimate),
        },
        "pixel_signed_errors_counts": delta.tolist(),
        "max_relative_error_for_pixels_with_at_least_one_expected_count": (
            float(np.max(absolute[local] / reference.pixels[local])) if local.any() else None
        ),
        "sum_absolute_error_below_one_expected_count": float(absolute[~local].sum()),
        "pixels_below_one_expected_count": int(np.count_nonzero(~local)),
        "total_expected_counts": _comparison(
            float(counts.sum()), ref_total, reference.quad_error_estimate,
        ),
    }


def _grid(
    case: Case, mesh: Mesh, sigmas_nm: FloatArray, config: Benchmark,
) -> FloatArray:
    lower, upper = case.band_nm
    width_nm = case.fwhm_nm
    bg_count = ceil((upper - lower) / min(width_nm / mesh.ilsf_divisions, 0.05)) + 1
    # Production uses a 4001–30001 point background for adaptive grids.
    count = min(max(bg_count, 4001), 30001) if mesh.adaptive else bg_count
    selected = [line for line in case.lines if lower <= line.center_nm <= upper]
    max_points = count + len(selected) * (mesh.core_samples + 37) if mesh.adaptive else count
    # Compare an upper bound before allocation, including line evaluation and ILSF pairs.
    if max_points > config.max_grid_points or (
        max_points * (max_points + len(selected)) > config.max_pair_evaluations
    ):
        raise ValueError("benchmark grid exceeds the point or pair evaluation budget")
    if not mesh.adaptive:
        return np.linspace(lower * _NM, upper * _NM, count)
    mask = np.array([lower <= line.center_nm <= upper for line in case.lines], dtype=bool)
    return build_broadband_source_grid(
        lower * _NM, upper * _NM, np.array([line.center_nm for line in selected]) * _NM,
        sigmas_nm[mask] * _NM, np.array([line.gamma_nm for line in selected]) * _NM,
        min_ilsf_fwhm_m=width_nm * _NM, gaussian_core_samples=mesh.core_samples,
        minimum_spacing_m=0.0, background_ilsf_divisions=mesh.ilsf_divisions,
    )


def _measure(case: Case, mesh: Mesh, sigma: FloatArray, cfg: Benchmark) -> dict[str, object]:
    instrument = build_generic_silicon_oes_model(
        exposure_s=1.0, conversion_counts_m2_sr_per_joule=1.0, ilsf_fwhm_m=case.fwhm_nm * _NM,
        dark_rate_counts_s=0.0, read_noise_std_counts=0.0, full_well_counts=1e12,
        wavelength_min_m=case.band_nm[0] * _NM, wavelength_max_m=case.band_nm[1] * _NM,
        pixel_count=case.pixels, wavelength_medium=WavelengthMedium.VACUUM,
    )
    reference = _reference(case, sigma, case.band_nm, only_centers_in_band=True)
    lo, hi = case.band_nm
    mask = np.array([lo <= line.center_nm <= hi for line in case.lines])
    centers_nm = np.array([line.center_nm for line in case.lines])[mask]
    gammas_nm = np.array([line.gamma_nm for line in case.lines])[mask]
    amplitude = np.array([line.radiance_W_m2_sr for line in case.lines])[mask]
    sigma_nm = sigma[mask]
    start = perf_counter()
    tracemalloc.start()
    try:
        grid = _grid(case, mesh, sigma, cfg)
        sampled_parts = np.stack([
            intrinsic_spectrum(grid, centers_nm[i:i+1] * _NM, amplitude[i:i+1],
                               sigma_nm[i:i+1] * _NM, gammas_nm[i:i+1] * _NM)
            for i in range(len(centers_nm))
        ])
        source = sampled_parts.sum(axis=0)
        counts = simulate_general_spectrometer(
            grid, source, instrument, wavelength_medium=WavelengthMedium.VACUUM,
        ).expected_linear_counts
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    seconds = perf_counter() - start
    line_areas = np.asarray(np.trapezoid(sampled_parts, grid, axis=1), dtype=np.float64)
    # Interpolate the sampled result onto a separate fine axis covering the line cores.
    local = [
        center + np.linspace(-12, 12, 1025) * max(float(s), float(g))
        for center, s, g in zip(centers_nm, sigma_nm, gammas_nm, strict=True)
    ]
    dense = np.unique(np.concatenate((np.linspace(*case.band_nm, 4001), *local)))
    dense = dense[(dense >= case.band_nm[0]) & (dense <= case.band_nm[1])]
    def exact_density(wavelength_nm: FloatArray) -> FloatArray:
        return sum(
            (a * voigt_profile(wavelength_nm - c, s, g) for a, c, s, g in zip(
                amplitude, centers_nm, sigma_nm, gammas_nm, strict=True,
            )),
            start=np.zeros_like(wavelength_nm),
        )

    exact = exact_density(dense)
    interpolated = np.interp(dense * _NM, grid, source) * _NM
    area_ref = reference.line_area[mask]
    source_scale = float(exact.max())
    l2_error = None
    if source_scale:
        scaled_exact = exact / source_scale
        l2_error = float(np.sqrt(
            np.trapezoid((interpolated / source_scale - scaled_exact)**2, dense)
            / np.trapezoid(scaled_exact**2, dense)
        ))
    peak_nm, height, fwhm = _peak_shape(grid / _NM, source * _NM)
    ref_peak_nm, ref_height, ref_fwhm = _peak_shape(
        dense, exact, lambda nm: float(exact_density(np.array([nm]))[0]),
    )
    area_full = np.zeros_like(reference.line_area)
    area_full[mask] = line_areas
    strength_order = np.argsort(-amplitude, kind="stable")
    selected_indices = np.flatnonzero(mask)
    strongest = int(selected_indices[strength_order[0]])
    ref_denominator = float(reference.line_area[strongest])
    ratios: dict[str, object] = {}
    for index in selected_indices[strength_order[1:]]:
        if ref_denominator <= reference.line_error_estimates[strongest]:
            ratios[str(index)] = None
            continue
        ref_ratio = float(reference.line_area[index] / ref_denominator)
        if area_full[strongest] <= 0:
            ratios[str(index)] = {"actual": None, "reference": ref_ratio, "absolute_error": None,
                                  "relative_error": None}
            continue
        # First-order error propagation for the independent integrals in this ratio.
        uncertainty = (
            reference.line_error_estimates[index]
            + ref_ratio * reference.line_error_estimates[strongest]
        ) / ref_denominator
        ratios[str(index)] = _comparison(
            float(area_full[index] / area_full[strongest]), ref_ratio, float(uncertainty),
        )
    ratio_error = (
        _rel(float(line_areas[1] / line_areas[0]), float(area_ref[1] / area_ref[0]))
        if line_areas.size > 1 and line_areas[0] > 0 else None
    )
    count_quality = _count_quality(counts, reference)
    return {
        "mesh": mesh.name,
        "points": int(grid.size),
        "max_step_over_ilsf": float(np.max(np.diff(grid)) / (_NM * case.fwhm_nm)),
        "source_line_relative_errors": [
            _rel(float(v), float(ref)) for v, ref in zip(line_areas, area_ref, strict=True)
        ],
        "source_total_relative_error": _rel(float(line_areas.sum()), float(area_ref.sum())),
        "source_l2_relative_error": l2_error,
        "source_peak_relative_error": _rel(float(interpolated.max()), float(exact.max())),
        "source_peak_shift_nm": float(dense[interpolated.argmax()] - dense[exact.argmax()]),
        "line_2_to_1_relative_error": ratio_error,
        "pixel_l1_relative_error": count_quality["pixel_l1_relative"],
        "total_count_relative_error": _rel(float(counts.sum()), float(reference.pixels.sum())),
        "quality": {
            "line_integrals_W_m2_sr": [
                {"source_index": i, "included_by_center_selection": bool(mask[i]),
                 "reference_quadrature_error_estimate": float(err),
                 **_comparison(float(a), float(r), float(err))}
                for i, (a, r, err) in enumerate(zip(
                    area_full, reference.line_area, reference.line_error_estimates, strict=True,
                ))
            ],
            "ratio_denominator_source_index": strongest,
            "line_ratios": ratios,
            "peak_nm": {
                "actual": peak_nm, "reference": ref_peak_nm,
                "signed_error": (peak_nm - ref_peak_nm
                                 if peak_nm is not None and ref_peak_nm is not None else None),
            },
            "peak_density_W_m2_sr_per_nm": _comparison(height, ref_height),
            "dominant_peak_fwhm_nm": (_comparison(fwhm, ref_fwhm)
                                      if fwhm is not None and ref_fwhm is not None else None),
            "fwhm_reference_nm": ref_fwhm,
            "observation": count_quality,
        },
        "seconds_with_allocation_tracing": seconds,
        "peak_traced_bytes": peak_bytes,
    }


def run_benchmark(config: Benchmark) -> dict[str, object]:
    """Return deterministic error measures and host-specific runtime and allocation observations."""
    results = {}
    for case in config.cases:
        lo, hi = case.band_nm
        if not any(lo <= line.center_nm <= hi for line in case.lines):
            raise ValueError(f"{case.name}: at least one centre must be inside the band")
        sigma = thermal_doppler_sigma_m(
            np.array([line.center_nm for line in case.lines]) * _NM, case.temperature_K,
        ) / _NM
        restricted = _reference(case, sigma, case.band_nm, only_centers_in_band=True)
        wings = _reference(case, sigma, case.band_nm, only_centers_in_band=False)
        pad = 6 * case.fwhm_nm
        padded = _reference(case, sigma, (max(0.0, lo - pad), hi + pad), only_centers_in_band=False)
        split_pixel = case.pixels // 2
        split_nm = float(np.linspace(lo, hi, case.pixels + 1)[split_pixel])
        left = _reference(case, sigma, (lo, split_nm), only_centers_in_band=True)
        right = _reference(case, sigma, (split_nm, hi), only_centers_in_band=True)
        omitted_at_seam = float(
            left.pixels[split_pixel:].sum() + right.pixels[:split_pixel].sum()
        )
        results[case.name] = {
            "reference_quadrature_error_bound_estimate": restricted.quad_error_estimate,
            "reference_source_area_W_m2_sr": restricted.line_area.tolist(),
            "reference_total_counts": float(restricted.pixels.sum()),
            "window_outer_center_wing_counts": float(wings.pixels.sum() - restricted.pixels.sum()),
            "window_lsf_inflow_counts": float(padded.pixels.sum() - wings.pixels.sum()),
            "split_pixel_edge_nm": split_nm,
            "partition_recombination_max_pixel_difference": float(
                np.max(np.abs(left.pixels + right.pixels - restricted.pixels))
            ),
            "naive_split_lost_counts": omitted_at_seam,
            "meshes": [_measure(case, mesh, sigma, config) for mesh in config.meshes],
        }
    return {"schema": "arspectwin-grid-benchmark/1", "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("configuration", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cfg = Benchmark.model_validate_json(args.configuration.read_bytes())
    result = run_benchmark(cfg)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
