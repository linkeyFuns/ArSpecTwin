"""Independent checks for the spectral convergence study."""

from math import hypot, log, sqrt
from pathlib import Path

import numpy as np
import pytest
from scipy.special import ndtr

from scripts.benchmark_spectral_grid import (
    Benchmark,
    Line,
    _count_quality,
    _measure,
    _peak_shape,
    _Reference,
    _reference,
    run_benchmark,
)

_CONFIG = (
    Path(__file__).resolve().parents[1] / "configs/simulate/spectral_grid_benchmark_v0.5.json"
)


def test_pixel_reference_matches_closed_form_gaussian_convolution() -> None:
    case = Benchmark.model_validate_json(_CONFIG.read_bytes()).cases[0]
    sigma_nm = 0.001
    line = case.lines[0]
    edges = np.linspace(*case.band_nm, case.pixels + 1)
    combined_sigma = hypot(sigma_nm, case.fwhm_nm / (2 * sqrt(2 * log(2))))
    expected = line.radiance_W_m2_sr * np.diff(ndtr((edges - line.center_nm) / combined_sigma))
    actual = _reference(case, np.array([sigma_nm]), case.band_nm, only_centers_in_band=True)
    np.testing.assert_allclose(actual.pixels, expected, rtol=0, atol=1e-10)
    np.testing.assert_allclose(actual.line_area, [line.radiance_W_m2_sr], atol=1e-12, rtol=0)


def test_benchmark_rejects_unaffordable_grid_before_forward() -> None:
    cfg = Benchmark.model_validate_json(_CONFIG.read_bytes())
    limited = cfg.model_copy(update={"cases": cfg.cases[:1], "max_pair_evaluations": 100})
    with pytest.raises(ValueError, match="point or pair evaluation budget"):
        run_benchmark(limited)


def test_weak_reference_is_integrated_at_its_own_scale() -> None:
    case = Benchmark.model_validate_json(_CONFIG.read_bytes()).cases[0]
    line = Line(center_nm=case.lines[0].center_nm, radiance_W_m2_sr=1e-18, gamma_nm=0.0)
    weak_case = case.model_copy(update={"lines": (line,)})
    reference = _reference(weak_case, np.array([0.001]), case.band_nm, only_centers_in_band=True)
    # Both edges are hundreds of standard deviations from the center.
    # Compare to the analytic, unit-normalized Gaussian area and then rescale.
    assert reference.line_area[0] / line.radiance_W_m2_sr == pytest.approx(1, abs=1e-12)
    assert reference.line_error_estimates[0] / line.radiance_W_m2_sr < 1e-10
    assert reference.pixels.sum() / line.radiance_W_m2_sr == pytest.approx(1, abs=1e-12)


def test_quality_keeps_weak_line_ratio_when_strong_line_dominates_counts() -> None:
    config = Benchmark.model_validate_json(_CONFIG.read_bytes())
    case = config.cases[0]
    strong_line = case.lines[0]
    weak_line = strong_line.model_copy(update={
        "center_nm": strong_line.center_nm + 0.0209, "radiance_W_m2_sr": 1e-18,
    })
    case = case.model_copy(update={"lines": (strong_line, weak_line)})
    measured = _measure(case, config.meshes[-1], np.array([0.001, 0.001]), config)
    coarse = _measure(case, config.meshes[0], np.array([0.001, 0.001]), config)
    quality = measured["quality"]
    coarse_quality = coarse["quality"]
    assert isinstance(quality, dict) and isinstance(coarse_quality, dict)
    ratio = quality["line_ratios"]["1"]
    # The two Gaussian lines are effectively untruncated. The relative precision of the
    # line ratio therefore compares the sampled area of the weak line against its own scale.
    assert ratio["reference"] / 1e-18 == pytest.approx(1, abs=1e-12)
    assert ratio["relative_error"] < coarse_quality["line_ratios"]["1"]["relative_error"]


def test_peak_width_uses_the_connected_half_height_component() -> None:
    sigma = 0.001
    width = 2 * sigma * sqrt(2 * log(2))
    center = 750.00012345
    axis = np.linspace(center - 6 * sigma, center + 6 * sigma, 121)

    def gaussian(x: float) -> float:
        return float(np.exp(-0.5 * ((x - center) / sigma)**2))

    density = np.array([gaussian(x) for x in axis])
    peak, height, fwhm = _peak_shape(axis, density, gaussian)
    # Analytic peak and half-height crossings, independently of the sampled grid.
    assert peak == pytest.approx(center, rel=0, abs=1e-9)
    assert height == pytest.approx(1, rel=0, abs=1e-12)
    assert fwhm == pytest.approx(width, rel=0, abs=1e-10)
    assert _peak_shape(axis[60:], density[60:], gaussian)[2] is None
    assert _peak_shape(axis, np.zeros_like(axis)) == (None, 0, None)


def test_low_and_zero_pixel_references_preserve_absolute_error() -> None:
    reference = _Reference(np.empty(0), np.array([0.0, 1e-16, 0.25]), 1e-14, np.empty(0))
    measured = _count_quality(np.array([0.01, 0.0, 0.24]), reference)
    assert measured["pixel_signed_errors_counts"] == pytest.approx([0.01, -1e-16, -0.01])
    assert measured["pixel_l1_absolute_counts"] == pytest.approx(0.02)
    assert measured["max_relative_error_for_pixels_with_at_least_one_expected_count"] is None
    zero = _Reference(np.empty(0), np.zeros(2), 0.0, np.empty(0))
    measured = _count_quality(np.array([1e-7, 0.0]), zero)
    assert measured["pixel_l1_absolute_counts"] == pytest.approx(1e-7)
    assert measured["pixel_l1_relative"] is None
