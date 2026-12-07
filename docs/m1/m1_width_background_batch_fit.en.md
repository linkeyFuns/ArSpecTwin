# Small-batch fits of background-aware width exposures

This step extends the [single representative fit with source continuum](m1_width_background_exposures.en.md) without changing forward physics or the noise model. Schema `1.1.0` explicitly lists the replicate indices to fit per width; the older `1.0.0` single-index config and saved artifacts remain valid. All 32 exposures per 0.09/0.10/0.11 nm width (96 total) are still stored, but only indices 0, 1, 2, and 3 enter the fixed-nominal-ILSF and no-independent-constraint arms. Every fit state, parameter estimate, and multi-start attempt is retained; failures cannot disappear from the denominator.

```powershell
.venv\Scripts\arspec simulate sample-m1-width-background <new-output-dir> reports/pre_experiment_ar_i_m1_width_pipeline_handoff_rebuilt_v0.1.0/width_report configs/simulate/ar_i_m1_width_background_batch_fit_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-width-background <output-dir>
```

The local result is `reports/pre_experiment_ar_i_m1_width_background_batch_fit_v0.1.0/`. All 96/96 simulated exposures completed without saturation or sampling failure. Sample arrays equal the earlier replicate-0-only run elementwise; only fits for indices 1–3 were added. The artifact stores 24 arm rows and 36 optimization attempts:

| Assumed ILSF FWHM | Fixed 0.10 nm ILSF | No independent ILSF constraint |
| --- | --- | --- |
| 0.09 nm | `boundary_limited` 4/4 | `not_identifiable` 4/4 |
| 0.10 nm | `recovered` 4/4 | `not_identifiable` 4/4 |
| 0.11 nm | `boundary_limited` 4/4 | `not_identifiable` 4/4 |

`not_identifiable` is the model's deliberate two-width ruling, not four independent optimizer failures. In the fixed-ILSF arm, `recovered` denotes optimization status only: for example, the four 0.10 nm control excitation-temperature estimates span roughly 1.39–1.63 eV, not exact parameter recovery. Four seed indices are too few for a stable boundary-hit probability, confidence interval, or experimental identification rate. The source-continuum amplitude remains the same simulated reference value. Excitation temperature is not electron temperature.

A recovery-performance study would need its rules and sample count frozen in advance, followed by more independent seeds and per-sample summaries of parameter error, boundary hits, failures, and saturation. These four exploratory states are not a formal statistical conclusion.
