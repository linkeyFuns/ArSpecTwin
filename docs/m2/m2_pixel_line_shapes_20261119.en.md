# Pixel sampling and local spectral shape

The same hypothetical 3% wall-return populations, source spectrum, response and instrument broadening are compared for 650–1100 nm/8192 pixels and 700–900 nm/2048 pixels. Pixel widths are approximately 0.054932 nm and 0.097656 nm; pixel edges and centers also shift, so observed differences combine width and phase effects.

Within ±0.4 nm of each reference line, subtract 0.02 dark counts per pixel and divide by pixel width to obtain per-pixel average count density. The window maximum and linearly interpolated half-height crossings give a **sampled FWHM estimate**, not a continuous-line fit or true physical width. Wings from other lines can contribute.

For 811.5311 nm:

| Policy | Grid | Peak pixel center / nm | Peak average count density / counts nm⁻¹ | Sampled FWHM / nm |
|---|---|---:|---:|---:|
| zero_onset | original | 811.526489 | 2984.41 | 0.12001 |
| zero_onset | window | 811.572266 | 2051.52 | 0.18581 |
| clipped_table | original | 811.526489 | 2512.02 | 0.12001 |
| clipped_table | window | 811.572266 | 1726.80 | 0.18581 |

Both policies and four lines (750.3869, 763.5106, 811.5311 and 842.4648 nm) are in the [16-row result](../../reports/m2_pixel_line_shapes_20261119_v0.1.0/result.json). Peak pixel centers are not calibration-error estimates; density is a pixel average rather than direct raw-count comparison. Width estimates depend on phase, interpolation and window, and cannot be attributed solely to instrumental broadening or extrapolated to measured accuracy. [Prior common-band sum](m2_aligned_bands_20261119.en.md).

Run from the project root in its environment: `python -B -X utf8 -m workflows.compare_m2_pixel_line_shapes`; output must not exist. [Provenance](../../reports/m2_pixel_line_shapes_20261119_v0.1.0/manifest.json). Four focused tests passed in 6.26 s, including a triangular peak, missing half-height crossing and common-band alignment; Ruff passed. Saved data were reused without rates, population solves or spectral forwards; no measurement comparison.
