# M1 leave-one-line-neighborhood-out ablation

This analysis starts from a saved, validated [shape-residual atlas](./m1_scenario_shape_atlas.en.md).
That atlas assigns each pixel exclusively to its nearest selected line neighborhood or an
outside region. This step removes **one** region at a time, refits the nonnegative overall
brightness factor on the retained usable pixels, and compares the profiled residual distances.
It tests dependence of the assumed spectral-shape contrast on a wavelength neighborhood; it
adds no atomic or instrument physical process.

```powershell
.venv\Scripts\arspec simulate ablate-m1-bands `
  reports\pre_experiment_ar_i_m1_scenario_shape_v0.1.1 `
  reports\my_m1_band_ablation
.venv\Scripts\arspec simulate validate-m1-band-ablation reports\my_m1_band_ablation
```

The baseline and removed-region calculations retain the exposure/noise report's assumptions of
two independent acquisitions, fixed diagonal count variances, and the original bad/saturated
pixel masks. Only the set of contributing pixels changes. The brightness factor `a` is refitted
on those pixels with the same full-well constraint. If `D₀` is the baseline profiled distance
and `D₋R` the distance after removing region R, the plotted value is
`(D₀²−D₋R²)/D₀²`. When `D₀²≤10⁻¹⁶`, the fraction is left undefined so numerical round-off is
not ranked as an informative band. No remaining pixels, zero reference signal, profile failure
and unavailable source scenarios retain explicit statuses. Every region is removed separately,
but the resulting percentages must **not** be added: the fitted brightness factor can differ
between removals. These are conditional ablation effects, not additive line contributions.

The non-overwriting output contains a PNG and content-hashed JSON. It binds the atlas and its
source-file hashes and retains every scenario–region row, remaining-pixel count, refitted scale
and distance. Validation checks file integrity, row topology and distance/fraction consistency;
it does not establish agreement with experiments.

In the local assumed `1 s` run, the higher-excitation-temperature baseline distance is about
`9.637`. Removing the seven usable pixels near `912.30 nm` gives a refitted distance of about
`7.344`, a `41.93%` decrease in squared distance; removing five near `750.39 nm` gives about
`8.106`, a `29.25%` decrease. The doubled-intrinsic-Gaussian-width baseline is about `6.057`:
removing four pixels near `811.53 nm` gives about `5.213` (`25.92%` decrease), and removing
seven near `763.51 nm` gives about `5.435` (`19.48%` decrease). These values differ from
fixed-scale per-region squared contributions because each removal refits brightness.

Excitation temperature is not electron temperature. The numbers apply only to the local atomic
snapshot, line selection, exposure and generic-instrument assumptions. Redistribution rights
for that snapshot remain unresolved, so the specific figure stays in ignored local `reports/`.
The analysis does not establish optimal experimental lines, parameter identifiability or
detection probability for a real plasma.
