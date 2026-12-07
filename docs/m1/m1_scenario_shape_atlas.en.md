# M1 scenario shape-residual atlas

This step localizes the differences remaining after an overall brightness adjustment. It reads
a validated M1 full-spectrum scenario artifact, a schema `1.1.0` exposure/noise report and the
same instrument configuration. It selects an exposure already present in the report; it neither
refits brightness nor generates new physical data.

```powershell
.venv\Scripts\arspec simulate map-m1-scenario-shape `
  reports\pre_experiment_ar_i_m1_scenario_noise_v0.1.2.json `
  reports\pre_experiment_ar_i_m1_scenario_comparison_view_v0.1.4 `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_m1_scenario_shape --exposure-s 1
.venv\Scripts\arspec simulate validate-m1-scenario-shape reports\my_m1_scenario_shape
```

For each available scenario, the atlas saves the signed standardized pixel residual
`z_i=(s_i−a r_i)/√v_i` and `z_i²` on the **same usable-pixel mask and fixed noise variance** as
the source report. Here `r_i` and `s_i` are dark-subtracted expected counts, `a` is the report's
nonnegative brightness factor, and `v_i` is the assumed difference variance for two independent
acquisitions. `Σz_i²` must reproduce the report's profiled squared distance. Bad pixels and
pixels at full well are excluded; saturated pixels are marked in the figure, not assigned a
residual.

For an additive wavelength summary, a pixel belongs to at most one region. If its nearest
selected line center is no farther than three local instrument-line-spread FWHMs, the pixel is
assigned there; otherwise it belongs to `outside_line_windows`. `--window-fwhm` changes this
analysis-only window. Region sums of `z_i²` reproduce the full sum; fractions are meaningful only
when the total residual is nonzero. Neighboring lines can overlap, so this exclusive partition
locates residuals but does **not** isolate any line's independent physical information.

The new, non-overwriting directory contains a PNG figure, NPZ pixel arrays and JSON manifest.
Wavelength arrays use meters; the arrays also carry region indices, signed and squared residuals,
usable masks and saturation masks. The manifest carries transition IDs, region contributions,
statuses, input hashes and output hashes. Unavailable scenarios remain explicit with NaN residual
arrays. The validator checks file integrity and region-to-pixel conservation.

In the local assumed `1 s` run, the higher-excitation-temperature profiled distance is about
`9.637`. Approximately `37.95%` and `27.46%` of its squared residual lie near the `912.30 nm`
and `750.39 nm` centers. The doubled-intrinsic-width distance is about `6.057`, with `23.46%`
and `19.35%` near `811.53 nm` and `763.51 nm`. After brightness profiling, doubled column
density leaves only numerical round-off, so its “leading region” ranking has no physical
meaning. One reference pixel and two doubled-column-density pixels reach full well and are
excluded as applicable.

These numbers depend on the simulation assumptions, line selection and generic instrument;
excitation temperature is not electron temperature. Redistribution rights for the local atomic
snapshot remain unresolved, so the atlas remains in the ignored local `reports/` directory and
is not released. It does not establish experimental identifiability, detection probability,
optimal line selection or instrument calibration.
