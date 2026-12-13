"""Independent checks for the spectral convergence study."""

from math import hypot, log, sqrt
from pathlib import Path

import numpy as np
import pytest
from scipy.special import ndtr

from scripts.benchmark_spectral_grid import Benchmark, _reference, run_benchmark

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
