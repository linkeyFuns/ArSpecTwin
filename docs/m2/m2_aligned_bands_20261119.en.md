# Common-band comparison across detector pixelizations

For the same hypothetical 3% wall-return populations, compare expected linear counts from 650–1100 nm/8192 pixels and 700–900 nm/2048 pixels. Non-geometric instrument parameters match. The largest interval with common pixel edges is **700.09765625–899.609375 nm**; no pixel is split or interpolated. Subtract 0.02 expected dark counts per pixel before summation. The 1e-9 nm coordinate-matching tolerance addresses floating-point representation only; it is not a measurement-error or acceptance threshold.

| Policy | Original signal / counts | New signal / counts | Relative difference (new−original)/original |
|---|---:|---:|---:|
| zero_onset | 1396.8211736844341 | 1396.8211736844341 | 0 |
| clipped_table | 1292.1404368797348 | 1292.1404368797350 | 1.76e-16 |

Slices are original `[912:4544]` and new `[1:2044]` (zero-based, end-exclusive). This shows integration consistency and floating-point rounding for the same modeled source and instrument response; it does not show equal line shapes, peaks or measured accuracy at different resolutions. Changed response or broadening requires separate modeling. Raw sums including dark are not directly comparable because pixel counts differ.

Run from the project root in its environment with `python -B -X utf8 -m workflows.compare_m2_aligned_bands`; output must not exist. [Results](../../reports/m2_aligned_band_comparison_20261119_v0.1.0/result.json) / [provenance](../../reports/m2_aligned_band_comparison_20261119_v0.1.0/manifest.json). Three focused tests passed in 6.82 s, covering common edges, dark subtraction and no shared band; Ruff passed. Saved arrays were reused with no new rates, population solves or forwards.
