"""Lab 08 (Ch 8): Adaptive non-uniform source grid vs uniform grid and integrate_pixels audit."""

from __future__ import annotations

import numpy as np

from arspectwin.spectra.lines import integrate_pixels, voigt_profile


def main() -> int:
    wl0_m = 811.5311e-9
    sig_m = 1.2e-12
    gam_m = 0.2e-12
    lo_m, hi_m = 806.5e-9, 816.5e-9

    # Adaptive non-uniform grid: dense core + geometric wings + sparse background
    core = wl0_m + np.linspace(-6.0 * sig_m, 6.0 * sig_m, 41)
    wing_pos = np.geomspace(7.0 * sig_m, 0.5e-9, 25)
    wing = wl0_m + np.concatenate((-wing_pos[::-1], wing_pos))
    bg = np.linspace(lo_m, hi_m, 41)
    adapt_grid = np.unique(np.concatenate((bg, wing, core)))

    adapt_phi = voigt_profile(adapt_grid, wl0_m, sig_m, gam_m)
    adapt_area = float(np.trapezoid(adapt_phi, adapt_grid))

    # Compare against a uniform grid with the SAME number of points (132) and 100x points (13200)
    unif_same = np.linspace(lo_m, hi_m, adapt_grid.size)
    unif_same_area = float(np.trapezoid(voigt_profile(unif_same, wl0_m, sig_m, gam_m), unif_same))
    unif_dense = np.linspace(lo_m, hi_m, 20001)
    unif_dense_area = float(
        np.trapezoid(voigt_profile(unif_dense, wl0_m, sig_m, gam_m), unif_dense)
    )

    # Verify integrate_pixels conserves total area on the non-uniform adaptive grid
    pixel_edges = np.linspace(807.0e-9, 816.0e-9, 91)
    pix_integrals = integrate_pixels(adapt_grid, adapt_phi, pixel_edges)
    sum_pixels = float(np.sum(pix_integrals))
    conservation_diff = abs(sum_pixels - adapt_area)

    print("[Lab 08] Multiscale Adaptive Grid & Pixel Integration Benchmark")
    print(
        f"  Adaptive grid ({adapt_grid.size} pts):   "
        f"area={adapt_area:.6f}, |err|={abs(adapt_area - 1.0):.3e}"
    )
    print(
        f"  Uniform grid  ({unif_same.size} pts):   "
        f"area={unif_same_area:.6f}, |err|={abs(unif_same_area - 1.0):.3e}"
    )
    print(
        f"  Uniform dense ({unif_dense.size} pts): "
        f"area={unif_dense_area:.6f}, |err|={abs(unif_dense_area - 1.0):.3e}"
    )
    print(
        f"  integrate_pixels sum:        {sum_pixels:.6f} (|sum - total|={conservation_diff:.3e})"
    )

    assert abs(adapt_area - 1.0) < 1e-3
    assert abs(unif_same_area - 1.0) > 10.0 * abs(adapt_area - 1.0)
    assert conservation_diff < 5e-4
    print("Lab 08 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
