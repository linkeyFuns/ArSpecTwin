from __future__ import annotations

import numpy as np
import pytest

from arspectwin.spectra import integrate_pixels


def _scan_all_samples_reference(
    wavelength_m: np.ndarray,
    density_per_m: np.ndarray,
    pixel_edges_m: np.ndarray,
) -> np.ndarray:
    """Original CPU integration rule, retained as the golden ablation."""
    result = np.empty(pixel_edges_m.size - 1, dtype=np.float64)
    for index, (left, right) in enumerate(zip(pixel_edges_m[:-1], pixel_edges_m[1:], strict=True)):
        inside = (wavelength_m > left) & (wavelength_m < right)
        x = np.concatenate(([left], wavelength_m[inside], [right]))
        y = np.interp(x, wavelength_m, density_per_m)
        result[index] = np.trapezoid(y, x)
    return result


@pytest.mark.parametrize("seed", [1, 7, 41])
def test_pixel_integrals_match_scan_all_samples_golden_on_nonuniform_grid(seed: int) -> None:
    rng = np.random.default_rng(seed)
    wavelength_m = 650e-9 + np.cumsum(rng.uniform(0.01e-9, 0.05e-9, 1600))
    density_per_m = np.exp(rng.normal(1.0, 1.5, wavelength_m.size))
    pixel_edges_m = np.linspace(wavelength_m[13], wavelength_m[-14], 201)
    reference = _scan_all_samples_reference(wavelength_m, density_per_m, pixel_edges_m)
    actual = integrate_pixels(wavelength_m, density_per_m, pixel_edges_m)
    np.testing.assert_allclose(actual, reference, rtol=2e-13, atol=0.0)


def test_pixel_integrals_match_golden_with_edges_on_source_samples_and_sparse_pixels() -> None:
    wavelength_m = np.array([500, 501, 503, 506, 510, 517, 526], dtype=np.float64) * 1e-9
    density_per_m = np.array([0.0, 1e8, 2e12, 0.0, 2e-3, 4e6, 0.0])
    pixel_edges_m = np.array([500, 501, 501.1, 502.9, 503, 505, 526]) * 1e-9
    reference = _scan_all_samples_reference(wavelength_m, density_per_m, pixel_edges_m)
    actual = integrate_pixels(wavelength_m, density_per_m, pixel_edges_m)
    np.testing.assert_allclose(actual, reference, rtol=2e-13, atol=0.0)
    assert actual[2] > 0.0  # A pixel need not contain a source sample.
    assert np.sum(actual) == pytest.approx(np.trapezoid(density_per_m, wavelength_m), rel=2e-13)


def test_pixel_integrals_are_exact_for_affine_density_on_nonuniform_si_grid() -> None:
    wavelength_m = np.array([200, 200.1, 200.7, 201.8, 205]) * 1e-9
    pixel_edges_m = np.array([200.02, 200.05, 200.4, 202.7, 204.99]) * 1e-9
    density_per_m = 2e10 + 3e17 * (wavelength_m - wavelength_m[0])
    expected = (
        2e10 * np.diff(pixel_edges_m)
        + 0.5 * 3e17 * (
            (pixel_edges_m[1:] - wavelength_m[0]) ** 2
            - (pixel_edges_m[:-1] - wavelength_m[0]) ** 2
        )
    )
    np.testing.assert_allclose(
        integrate_pixels(wavelength_m, density_per_m, pixel_edges_m),
        expected,
        rtol=2e-13,
        atol=0.0,
    )


def test_pixel_integrals_zero_density_remains_zero() -> None:
    wavelength_m = np.linspace(400e-9, 410e-9, 20)
    result = integrate_pixels(wavelength_m, np.zeros_like(wavelength_m), [402e-9, 402.1e-9, 409e-9])
    np.testing.assert_array_equal(result, np.zeros(2))
