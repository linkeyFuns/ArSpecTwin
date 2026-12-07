# Threshold-policy comparison at matched joint coordinates

2026-10-30 · [English](joint_policy_comparison_20261030.en.md) · [中文](joint_policy_comparison_20261030.zh.md)

Relative to each policy’s own baseline, jointly doubling density and both escape factors still produces nearly unchanged normalized shape. The spectra at identical coordinates nevertheless differ appreciably between policies. Stability of the compensation mechanism and stability of spectral predictions are distinct.

## Conditions and calculation scope

Tₑ = 2.5 eV, nₑ = 2 × 10¹⁶ m⁻³, β₁ₛ₄ = 0.02 and β₁ₛ₂ = 0.2. Each policy baseline has nₑ = 10¹⁶ m⁻³ and β = (0.01, 0.1). There are 15 states, 139 directed processes, 29 optical branches and 8192 pixels, with the same instrument and source contracts.

“Zero at threshold” maps to zero_onset; “retain interpolated onset” maps to clipped_table. Only the latter joint condition is new: one CR solve, one forward and zero rate averages. The valid v0.1.1 zero-onset joint result and each policy’s existing baseline/single-factor controls are reused. No exact saved clipped joint request was found before execution.

## Results

| Metric | Zero at threshold | Interpolated onset |
|---|---:|---:|
| Signal / own baseline | 1.99958769 | 1.99952201 |
| Normalized-shape difference / % | 0.00687449561 | 0.00982989435 |
| 29-line multiplicative-reference relative L₂ / % | 0.764229268 | 0.959926216 |
| Maximum absolute line discrepancy / % | 1.9378981 | 2.33736376 |
| Peak expected counts | 1588.32484 | 1343.14663 |

At matched coordinates, clipped/zero total signal is 0.921364656955, a reduction of 7.863534%; the normalized-shape relative L₂ difference is 7.478009%. These compare deterministic expected counts, not new noise realizations.

## Why these conclusions are compatible

Within a policy, density and both escape factors change. Between policies, onset handling changes averaged rates. Distinct baseline spectra can each remain nearly shape-invariant along a compensation direction while remaining different from one another. The reduction in handbook Chapter 7 explains a possible mechanism; this slice did not perform process-by-process inflow attribution and does not claim a complete mechanistic proof.

Multiplying single-factor line ratios is a finite comparison surrogate, not another physical model. Its discrepancy changes from 0.764229% to 0.959926%, so finite nonmultiplicativity is also policy-dependent here. Other temperatures, perturbation sizes and density domains were not scanned. No global uniqueness, confidence interval, experimental accuracy or physical error bound is claimed.

## Verification and provenance

- 24 related tests passed in 17.77 s, covering reference rejection behavior and existing configured-node contracts.
- Final Ruff check passed for the new analysis script. Four initial static diagnostics were corrected before any physical solve.
- Each policy’s 139 processes independently reconstruct the 15 × 15 matrix exactly. Fifteen fractions are nonnegative; normalization and steady residuals are recorded.
- All 29 radiances per policy exactly match scalar reconstruction from atomic gaps, A values and upper columns. Three old-policy metrics exactly reproduce the earlier report.
- The new parent passes 449 source bindings and 15 output checks. Whole-suite, CI, platform/browser and installed-wheel checks were not run. No admission gates, quality thresholds, defaults or Git history changed.

[Summary](../../reports/m2_joint_policy_20261030_v0.1.0/summary.json) · [Metrics CSV](../../reports/m2_joint_policy_20261030_v0.1.0/metrics.csv) · [29-line comparisons](../../reports/m2_joint_policy_20261030_v0.1.0/line-comparison.csv) · [8192 pixel pairs](../../reports/m2_joint_policy_20261030_v0.1.0/pixel-comparison.csv) · [Manifest](../../reports/m2_joint_policy_20261030_v0.1.0/joint-policy.manifest.json) · [Verification](../../reports/m2_joint_policy_evidence_20261030_v0.1.0/verification.json)

## Suggested follow-up

Use these saved populations and process flows to attribute compensation and policy dependence to donor states and pathways. Prefer reuse; new rate averaging or forwards should not be needed. This suggestion was not executed and is not part of this slice’s completion claim. Sol with high reasoning is recommended for physical attribution; Luna can handle established document formatting.
