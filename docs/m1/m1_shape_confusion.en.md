# Finite-scenario M1 temperature–width shape-confusion diagnostic

This tool compares two saved M1 scenarios against the **same reference scenario**. The local
example uses higher excitation temperature and doubled intrinsic Gaussian width, but the
command accepts any two distinct non-reference scenario IDs. It reads a validated full-spectrum
artifact, a schema `1.1.0` exposure/noise report, and the hash-matched instrument config. It
does not generate atomic data or add a physical process.

```powershell
.venv\Scripts\arspec simulate compare-m1-shape-confusion `
  reports\pre_experiment_ar_i_m1_scenario_noise_v0.1.2.json `
  reports\pre_experiment_ar_i_m1_scenario_comparison_view_v0.1.4 `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_m1_shape_confusion `
  higher-excitation-temperature double-intrinsic-gaussian-width
.venv\Scripts\arspec simulate validate-m1-shape-confusion `
  reports\my_m1_shape_confusion
```

At each exposure, only pixels that are not bad or saturated under **any of the reference,
scenario A and scenario B** are used. The existing count-noise approximation provides pixel
variances `v₀`, `v_A` and `v_B`. Both contrasts then use the explicitly symmetric common metric
`v_common=v₀+(v_A+v_B)/2`. This is a metric for fair comparison of two deterministic difference
spectra, **not** the exact covariance of a joint observation. A nonnegative overall brightness
factor is fitted separately for A and B on the same pixels at fixed `v_common`, retaining the
original full-well cap. With dark-subtracted signals, the whitened residuals are
`u_A=(s_A−a_A r)/√v_common` and `u_B=(s_B−a_B r)/√v_common`.

The report gives signed cosine `C=(u_A·u_B)/(|u_A||u_B|)`, absolute cosine `|C|`, and
`√(1−C²)`. An absolute cosine near one means the shapes of these **particular finite
perturbations** point in similar directions; near zero means they differ under this metric. If
either squared residual norm is `≤10⁻¹⁶`, the cosine is undefined and the status is explicitly
`zero_shape_residual`. Source unavailability, no common pixels and numerical failure likewise
retain statuses. Non-overwriting output contains a PNG, NPZ wavelengths in meters, and JSON
with input/output hashes. Validation checks masks, pixel residuals, norms and cosine identities.

In the local 12-line, generic-instrument assumption run, the common usable pixel counts at
`0.01/0.1/1 s` are `2048/2048/2047`; one full-well pixel is excluded at the last exposure.
The signed temperature–width cosines are about `−0.014/−0.003/−0.130`, all small in absolute
value. Thus, for these specified scenarios, weights and pixel sets, the **finite-difference
shape directions** are not close. This does not establish parameter identifiability, error bars,
detection probability or absence of confusion in real experiments. In the local single-line
software fixture, a temperature change is fully absorbed by brightness; the tool correctly
reports zero shape residual and undefined cosine rather than inventing a number.

Excitation temperature is not electron temperature. Weights, line selection and generic
instrument electronics are simulation assumptions. Redistribution rights for the local atomic
snapshot remain unresolved, so the specific figure stays in ignored local `reports/` and is
not released.
