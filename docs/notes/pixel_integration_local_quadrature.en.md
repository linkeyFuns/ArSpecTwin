# Local-segment computation for pixel integration

Chinese counterpart: [`pixel_integration_local_quadrature.zh.md`](pixel_integration_local_quadrature.zh.md).

## Scope and definition

`arspectwin.spectra.integrate_pixels` integrates spectral density sampled on an SI wavelength grid (m) over detector pixels. It still linearly interpolates between adjacent source samples, inserts interpolated values at pixel edges, and applies the trapezoid rule within each pixel. This is a computational improvement, **not** a new spectral physical process or line-shape assumption.

The previous CPU golden implementation built a mask over the entire source grid for each pixel, selected interior samples, inserted boundary samples, and integrated. The current implementation uses `searchsorted` to locate only the source-grid segment inside each pixel. A source sample exactly on a pixel edge is treated as a boundary value; a pixel containing no source sample is still integrated from linearly interpolated endpoints. Input validation and result-array semantics are unchanged.

## Numerical verification and ablation

`tests/test_pixel_integration_accuracy.py` retains the original full-grid scan rule as an independent CPU golden/ablation reference. Six tests cover three random nonuniform SI grids, exactly aligned edges, sparse pixels, spectral densities over multiple orders of magnitude, an analytical affine-density integral, a zero spectrum, and full-domain area conservation. The recorded per-pixel new-versus-golden tolerance is relative error `2e-13` with absolute error `0`; the analytical affine result uses the same tolerance. These fixtures are explicit numerical constructions, not atomic or experimental data.

## Limits

This check verifies only the **piecewise-linear pixel integral of an already sampled spectrum**. It does not assess source line-profile sampling, ILSF tail truncation, finite source-band losses, response-curve accuracy, or instrument calibration. The first two topics have separate checks in [`m1_source_grid_convergence.md`](../m1/m1_source_grid_convergence.md) and [`simulation_ilsf_tail_accuracy.md`](simulation_ilsf_tail_accuracy.md). Any future pixel integration backend must be compared with this CPU golden rule under a recorded tolerance.
