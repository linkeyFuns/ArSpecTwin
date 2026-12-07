# M1 pre-experiment simulation index

The index connects five existing artifacts: the forward spectrum, pixel-sampling pilot, one-factor electronics pilot, width inversion, and spectral/error figures. It runs each artifact's validator, then checks shared atomic-snapshot and line-selection SHA-256 identities, pilot/inversion scenario IDs, and the figure-to-width-report link. The output directory contains a machine-readable manifest and Chinese/English summaries. It copies recorded conditions and statuses; it neither refits data nor computes a pooled cross-module score.

```powershell
.venv\Scripts\arspec simulate index-m1-pre-experiment <new-output-dir> <forward-preview-dir> <pixel-comparison-dir> <electronics-comparison-dir> <width-report-dir> <width-figure-dir>
.venv\Scripts\arspec simulate validate-m1-pre-experiment-index <output-dir>
```

The local result is in `reports/pre_experiment_ar_i_m1_cross_module_index_v0.1.0/`. The pixel report records `interior_only` at 2048 pixels and `pilot_pass` at 4096 and 8192 pixels. The electronics pilot records `pilot_fail` at 30-count read noise and `saturated` at a 10,000-count full well. These are pilot-rule statuses for the recorded noise seed and 12 replicates per scenario, not instrument recommendations or confidence statements. Six fixed-width mismatch fits are boundary-limited; nine states without an independent width constraint are non-identifiable.

The forward preview and later pilots do not use one identical instrument configuration, so their statuses must not be pooled into diagnostic accuracy. The line selection still awaits human review, and atomic-source rights are `unknown`. The index preserves these limits and links by manifest hash to source version, access date, and original-file hash. It does not substitute for rights review or real instrument calibration.
