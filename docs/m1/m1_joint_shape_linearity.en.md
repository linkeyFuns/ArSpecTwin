# M1 excitation-temperature–width joint perturbations

This step adds eight full-CPU joint scenarios at `±5%/±10%` to the earlier isolated-parameter step audit. The values in [`ar_i_m1_joint_shape_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_joint_shape_v0.1.0.yaml) are numerical assumptions, not measured variations, uncertainty estimates, or electron temperatures. Each corner recomputes intrinsic lines, instrument response, expected counts, and grid-convergence QC.

```powershell
.venv\Scripts\arspec simulate compare-m1-scenarios `
  configs\simulate\ar_i_m1_joint_shape_v0.1.0.yaml `
  configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml `
  path\to\atomic_snapshot.yaml `
  configs\models\ar_i_m0_line_selection_v0.1.0.yaml `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_joint_sweep
.venv\Scripts\arspec simulate analyze-m1-joint-shape `
  reports\my_local_shape_analysis reports\my_joint_sweep `
  configs\instruments\generic_silicon_oes_v1.yaml reports\my_joint_analysis
.venv\Scripts\arspec simulate validate-m1-joint-shape reports\my_joint_analysis
```

The comparison reuses the previous fixed pixel mask, `0.1 s` exposure, and diagonal `2 × baseline count variance` weights. A separate nonnegative brightness scale is profiled for every variant to obtain a whitened shape residual `u`. The local prediction is `u_lin = δT·J_T,5% + δσ·J_σ,5%`, while the finite-additive prediction is `u_add = u(δT,0) + u(0,δσ)` using the earlier full-forward isolated variants. The reported errors are `‖u_joint−u_lin‖/‖u_joint‖` and `‖u_joint−u_add‖/‖u_joint‖`. The first contains one-parameter curvature as well as interaction; the second primarily isolates interaction under this brightness-profile convention. Near-zero denominators are explicitly undefined, with absolute norms retained. New saturation on the fixed mask is reported as a failed comparison, not hidden by changing the mask. The non-overwriting artifact stores source/output hashes, all statuses, and pixel residual arrays.

In the local 12-line generic-instrument simulation at `0.1 s`, all 9 forward scenarios passed grid QC and all 8 corners were compared without brightness-cap hits. Local-linear relative error was `4.68%–5.16%` at `±5%` and `9.60%–10.07%` at `±10%`. Finite-additive interaction error was only `0.043%–0.045%` and `0.083%–0.092%`, respectively. Under these assumptions, most discrepancy is isolated-parameter finite-step curvature rather than strong temperature–width interaction. Two tested amplitudes do not establish a universal breakdown threshold. These are neither experimental accuracy nor confidence intervals. The local atomic snapshot remains rights-pending, so generated figures and arrays stay under ignored `reports/` paths.
