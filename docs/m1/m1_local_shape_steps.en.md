# M1 local temperature–width shape Jacobian and step-size check

This step treats `±5%` and `±10%` changes in excitation temperature and intrinsic Gaussian
width as **numerical perturbation assumptions**. The full M1 CPU forward chain generates one
baseline and eight separate scenarios. Every parameter is explicit in
[`ar_i_m1_local_shape_steps_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_local_shape_steps_v0.1.0.yaml).
The percentages are not physical uncertainties or measured fluctuations. Existing scenario
execution checks grid convergence for each case and retains failed statuses.

```powershell
.venv\Scripts\arspec simulate compare-m1-scenarios `
  configs\simulate\ar_i_m1_local_shape_steps_v0.1.0.yaml `
  configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml `
  path\to\atomic_snapshot.yaml `
  configs\models\ar_i_m0_line_selection_v0.1.0.yaml `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_local_step_sweep
.venv\Scripts\arspec simulate analyze-m1-local-shape `
  reports\my_local_step_sweep `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_local_shape_analysis --exposure-s 0.1
.venv\Scripts\arspec simulate validate-m1-local-shape reports\my_local_shape_analysis
```

The analyzer checks that each variant changes exactly one target parameter and that both
parameters have symmetric positive/negative pairs at the same two fractions. At a selected
exposure, baseline and **all successful** variants share one unsaturated, non-bad pixel mask.
The fixed metric uses `v=2v_reference` from the existing count-noise approximation; this is
not a complete experimental covariance. Each variant separately fits a nonnegative,
full-well-constrained overall brightness on the common mask and metric, producing standardized
shape residual `u`. The central difference `(u₊−u₋)/(2h)` for relative step `h` approximates
a dimensionless derivative with respect to the log parameter. Excitation temperature is not
electron temperature.

Each step records column norms, directional cosine, singular values and numerical rank at
relative threshold `10⁻¹⁰`. Coarse/fine difference is
`‖J₁₀%−J₅%‖F / ‖J₅%‖F`: agreement of two finite differences, not proof of asymptotic
convergence. The figure's upper panel displays unit-norm derivative directions; the lower
panel retains singular-value magnitudes. An unavailable step keeps a NaN Jacobian while the
other step can still be reported. JSON/NPZ record source hashes, the common mask and all
scenario statuses.
Any brightness fit limited by its full-well scale cap is separately identified in JSON, since
the derivative may lie on a constraint boundary.

In the local 12-line assumption run, all nine scenarios pass grid checks and no full-well
pixel is excluded at assumed `0.1 s`. The `±5%` and `±10%` column cosines are about
`−0.00292/−0.00293`; singular values are approximately `(12.948, 1.312)` and
`(13.043, 1.312)`. Both numerical ranks are two, with condition numbers about `9.87/9.94`.
The Jacobians differ by about `0.734%`. Here the condition number mainly reflects unequal
column magnitudes on this dimensionless scale, not near-collinearity.

These values describe only local simulation geometry under the selected lines, generic
instrument and fixed metric. Numerical rank two does not establish experimental
identifiability, retrieval errors or confidence intervals; calibration, atomic-constant,
background and model-discrepancy effects are absent. Redistribution rights for the local
atomic snapshot remain unresolved, so its specific forward and analysis artifacts stay in
ignored local `reports/` and are not released.
