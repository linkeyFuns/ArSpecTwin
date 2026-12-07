# Local band-integral bounds for nonaligned pixels

Compare fixed bands near 811.5311 nm in two same-source, fixed-width 0.09765625 nm pixel grids separated by half a pixel. Subtract the known 0.02 expected dark counts per pixel. Since edges do not align, do not prorate partial pixels: the lower bound sums fully contained pixels and the upper bound sums every intersecting pixel.

Under the model assumption that dark-subtracted expected optical signal is nonnegative everywhere, the true continuous fixed-band integral lies within these bounds. They are geometric bounds due to pixel edges, not statistical confidence intervals. Other spectral wings can contribute, so this is not a guaranteed isolated-line integral.

| Policy | Center ± half-width / nm | Unshifted range / counts | Half-pixel range / counts |
|---|---:|---:|---:|
| zero_onset | 811.5311 ± 0.2 | 368.2895–372.9370 | 372.1693–372.9397 |
| zero_onset | 811.5311 ± 0.4 | 372.93984460752637–372.9398446075264 | 372.93984460730286–372.9398446075264 |
| clipped_table | 811.5311 ± 0.2 | 309.9953–313.9072 | 313.2610–313.9095 |
| clipped_table | 811.5311 ± 0.4 | 313.9095803931207–313.9095803931208 | 313.90958039293247–313.90958039312073 |

For this noiseless synthetic case, the ±0.4 nm bounds are nearly coincident across phases, more stable than peak-pixel height; this is not a general guarantee for other line widths, neighboring lines, backgrounds or measured noise. Bounds for ±0.2 nm are wider. Last floating-point digits show the numerical comparison, not measurement precision.

Run `python -B -X utf8 -m workflows.compare_m2_phase_line_bands` from the project root in its environment; output must not exist. [Data](../../reports/m2_phase_line_bands_20261119_v0.1.0/result.json) / [provenance](../../reports/m2_phase_line_bands_20261119_v0.1.0/manifest.json). Three focused tests passed in 7.34 s, covering aligned/nonaligned boundaries, dark subtraction and rejection of negative signal; Ruff passed. No rates, populations or spectra were recomputed; real backgrounds and random noise were not verified.
