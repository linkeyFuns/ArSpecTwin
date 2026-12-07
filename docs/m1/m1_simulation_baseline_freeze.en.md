# M1 simulation baseline freeze and regression runbook

Chinese counterpart: [`m1_simulation_baseline_freeze.zh.md`](m1_simulation_baseline_freeze.zh.md).

## Frozen scope

The versioned policy [`ar_i_m1_pre_experiment_regression_v0.1.0.yaml`](../../configs/simulate/ar_i_m1_pre_experiment_regression_v0.1.0.yaml) freezes the current M1 preview as a **software regression baseline**. It binds SHA-256 identities for the atomic snapshot, line selection, generic instrument, preview configuration, and detector-noise audit configuration, together with source-grid size, pixel count, line count, and numerical limits.

The policy does not copy the local atomic snapshot, spectral arrays, or PNG, and it does not freeze an excitation-temperature diagnostic-accuracy claim. Any input change requires a new policy version and a new preview directory; an old policy must not be edited to hide a regression.

## Eight retained checks

`evaluate_m1_simulation_baseline` retains these records in a fixed order:

1. static structure and hashes of the preview NPZ, PNG, and manifest;
2. preview ID, schema, and four input-file identities;
3. `90001` source-grid points, `2048` pixels, and `12` selected lines;
4. converged grid status with both L1 and peak differences no greater than `1e-3`;
5. saturation and bad-pixel counts no greater than the current zero-pixel software limits;
6. all three spectral-throughput ratios within `1e-12` of unity for the flat-response, interior-Gaussian-ILSF baseline;
7. instrument-curve out-of-bounds policy equal to `error`;
8. a passing bound detector-noise moment audit.

Failed checks are never dropped. If preview integrity fails, dependent checks are retained as `blocked`; the independent detector-noise audit still runs and retains its result. Overall status is `passed` only when all eight checks pass.

## Command

Run from the repository root and provide a new output file:

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli simulate audit-m1-baseline `
  configs/simulate/ar_i_m1_pre_experiment_regression_v0.1.0.yaml `
  reports/pre_experiment_ar_i_m1_preview_curve_policy_v0.1.3 `
  configs/instruments/generic_detector_noise_moment_audit_v0.1.0.yaml `
  reports/pre_experiment_ar_i_m1_baseline_audit_v0.1.0.json
```

The writer refuses to overwrite an existing report. All eight checks pass in the current local run. The report retains hashes, statuses, threshold results, and reasons without copying source-restricted spectral arrays.

## Interpretation limits

`passed` means that the same versioned software contract remains reproducible and satisfies its numerical regression conditions. It does not mean that the atomic data, instrument parameters, or M1 physical assumptions have experimental validation. The throughput-ratio limit applies only to the current flat-response, interior-Gaussian-ILSF baseline. A wavelength-dependent response, Lorentz component, or line near a finite-band edge requires a new policy rather than loosening this one.
