# Cross-exposure comparison of M1 band-removal ablations

This step combines saved [leave-one-region-out ablations](./m1_band_ablation.en.md). Inputs must
be in strictly increasing exposure order and share the same scenarios, atomic and instrument
source identities, selected lines, region-window multiplier and pixel-to-region partition. The
tool checks input and original-source hashes. It does not repartition windows to make results
appear comparable.

```powershell
.venv\Scripts\arspec simulate compare-m1-band-exposures `
  reports\my_m1_band_exposure_comparison `
  path\to\ablation_0.01s path\to\ablation_0.1s path\to\ablation_1s
.venv\Scripts\arspec simulate validate-m1-band-exposures `
  reports\my_m1_band_exposure_comparison
```

Each exposure's ablation retains its own count-noise assumptions, bad-pixel mask and saturation
mask. Heatmap color is the fractional drop in squared profiled residual distance after removing
one neighborhood and refitting overall brightness. The same conditional diagnostic is compared
across exposures, but the usable-pixel sets need not be identical. JSON retains every
exposure–scenario–region row, baseline distance, usable and saturated counts and top removed
region. Baselines with squared distance no greater than the specified `10⁻¹⁶` round-off floor
are not ranked; unavailable or failed cases are retained. `same_top_region_across_exposures`
only states whether the first-ranked region is the same on this particular exposure axis. It
does not establish robustness across other instruments, plasma states or experiments. Removal
percentages for different regions are not additive.

The local assumption-only run covers `0.01/0.1/1 s`, four scenarios and 13 exclusive regions,
or 156 rows. For higher excitation temperature, baseline profiled distances are about
`0.984/3.237/9.637`. The first-ranked removal shifts from `750.39 nm` at `0.01 s`
(`29.70%` squared-distance drop) to `912.30 nm` at `0.1 s` (`30.03%`) and `1 s` (`41.93%`).
For doubled intrinsic Gaussian width, baseline distances are about `0.542/1.945/6.057`, and
`811.53 nm` ranks first at all three exposures, with drops of about
`41.90%/35.80%/25.92%`. Both contrasts have zero saturated pixels at the first two exposures
and one at `1 s`. The temperature ranking shift therefore occurs already across unsaturated
`0.01→0.1 s` cases and cannot be attributed solely to full-well exclusion. The doubled-column-
density profile is at numerical round-off after brightness adjustment and is not ranked.

This is a comparison under simulation assumptions, not exposure optimization, detection
probability or experimental line-selection advice. Excitation temperature is not electron
temperature. Redistribution rights for the local atomic snapshot remain unresolved, so the
specific figures and data stay in ignored local `reports/` and are not released.
