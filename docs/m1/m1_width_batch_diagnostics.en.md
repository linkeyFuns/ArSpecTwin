# Known-truth errors for background-aware width-batch fits

This module does not regenerate forward spectra, resample exposures, or refit them. It extends the [background-aware batch-fit workflow](m1_width_background_batch_fit.en.md) by reading a saved artifact with eight selected fits per width, obtains known simulation truth from the bound CPU scenario record, and calculates signed and absolute relative errors for each saved estimate. The four parameters, in order, are excitation temperature (eV), total upper-column density (m⁻²), intrinsic Gaussian width σ (m), and source-continuum amplitude (W m⁻² sr⁻¹ m⁻¹). This scenario's simulated truth is `1.5 eV`, `1.0×10¹⁰ m⁻²`, `2.0×10⁻¹¹ m`, and `30186.5737 W m⁻² sr⁻¹ m⁻¹`. Excitation temperature is not electron temperature.

The rules are fixed before summarization: every selected replicate, width, and fit arm must have one row; a `boundary_limited` row with an estimate contributes its error while retaining its status; `not_identifiable`, failed, or other unestimated rows keep null errors rather than disappearing or becoming zero. Medians and maxima of absolute relative error are reported separately for each parameter among rows with estimates. No arbitrary pass threshold is introduced. Source manifests, hashes, per-row errors, and bilingual summaries are saved and replayable.

```powershell
.venv\Scripts\arspec simulate summarize-m1-width-batch <new-output-dir> reports/pre_experiment_ar_i_m1_width_background_eight_fit_v0.1.0
.venv\Scripts\arspec simulate validate-m1-width-batch <output-dir>
```

The local report is `reports/pre_experiment_ar_i_m1_width_batch_diagnostics_v0.1.0/`. It checks **48 arm rows**: 24 fixed-ILSF rows have estimates; all 24 no-independent-constraint rows are `not_identifiable` without estimates. Median absolute relative errors in the fixed-ILSF arm are:

| Assumed ILSF FWHM | State | Excitation T | Column density | Intrinsic σ | Background amplitude |
| --- | --- | ---: | ---: | ---: | ---: |
| 0.09 nm | 8/8 boundary-limited | 2.14% | 0.25% | 25.00% | 3.52% |
| 0.10 nm | 8/8 `recovered` | 6.45% | 0.31% | 1.69% | 3.06% |
| 0.11 nm | 8/8 boundary-limited | 2.95% | 0.59% | 25.00% | 1.76% |

The 25% intrinsic-width error at 0.09/0.11 nm reflects fits reaching the preset parameter boundary, not stable precision. The 0.10 nm control is non-boundary in all eight draws yet still has 6.45% median absolute excitation-temperature error: optimization status is not synonymous with accuracy of every parameter. Only the first eight of 32 exposures were fitted, under one assumed scenario and seed schedule. These numbers are conditional descriptions, not confidence intervals, universal errors, or measured OES diagnostic performance.

A later study can predeclare sample size and decision criteria before expanding fits without regenerating physical source spectra. Background-shape mismatch is now a [separate paired ablation](m1_background_shape_mismatch.en.md); instrument-response mismatch remains separate future work. This table alone cannot establish calibrated-system performance.
