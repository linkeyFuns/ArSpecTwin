# Half-pixel phase comparison at fixed pixel width

Using the same hypothetical 3% return populations, 2048 pixels, 200 nm span, broadening, response and exposure, shift the 700–900 nm detector window by half a pixel to 700.048828125–900.048828125 nm. Pixel width is 0.09765625 nm, shift 0.048828125 nm. Two instrument forwards were run, with no new collision averages or population solves.

Use the prior line-shape method: pixels within ±0.4 nm of each reference line, subtract dark counts, divide by pixel width, find maximum and linearly interpolate half-height crossings. Near 811.5311 nm:

| Policy | Phase | Peak pixel center / nm | Peak average count density / counts nm⁻¹ | Sampled FWHM / nm |
|---|---|---:|---:|---:|
| zero_onset | original | 811.572266 | 2051.52 | 0.18581 |
| zero_onset | half pixel | 811.523438 | 2655.22 | 0.12542 |
| clipped_table | original | 811.572266 | 1726.80 | 0.18581 |
| clipped_table | half pixel | 811.523438 | 2234.94 | 0.12542 |

At fixed width, phase alone affects sampled peak and FWHM estimates, so the prior difference between pixelizations cannot all be attributed to width. Peak is the maximum pixel center; FWHM is interpolated from discrete samples, not the true continuous line width or wavelength calibration error. Other line wings can contribute. The shift changes window endpoints, so full-window sums are not directly equivalent. [All 16 rows](../../reports/m2_pixel_phase_comparison_20261119_v0.1.0/result.json).

The shifted spectrum used `workflows.simulate_m2_instrument_window`; comparison runs with `python -B -X utf8 -m workflows.compare_m2_pixel_phase` from the project root in its environment with a new output directory. Three focused tests passed in 6.89 s, covering half-pixel constraints, exposure mismatch and local peak handling; Ruff passed. Sources/outputs were verified. No experimental, full-phase-scan or other temperature/density validation was performed.
