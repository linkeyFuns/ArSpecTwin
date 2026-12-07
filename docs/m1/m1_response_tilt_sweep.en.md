# Discrete magnitude sweep of wavelength-dependent response tilt

This step extends the [paired response-tilt ablation](m1_response_tilt_mismatch.en.md) to seven explicitly listed levels: `−20%, −10%, −5%, 0, +5%, +10%, +20%`. It reuses the same eight noisy simulated exposures at 0.10 nm ILSF without resampling. Atomic data, source-continuum assumption, ILSF, fit mask, bounds, and starts remain fixed; only the affine relative-response assumption in the fit changes. Tilt `s` sets the short-wave response-grid endpoint to `1−s` and the long-wave endpoint to `1+s`. These are simulation test levels, not measured calibration errors.

The new config fits the ±5% and ±10% levels; the ±20% results come from the previous artifact. The sweep merger requires the two artifacts to bind the same exposure manifest and simulation truth and to contain identical per-exposure matched-control rows. It rejects duplicate or missing tilt levels and recomputes errors and states from saved estimates. Sweep validation checks source/output hashes, row topology, and error recomputation; it **does not rerun optimization**. Each input artifact's original command separately performed fit replay validation.

| Fitted response tilt | Median absolute relative excitation-T error | Median column-density error | Fit states |
| ---: | ---: | ---: | --- |
| −20% | 18.13% | 6.88% | 5 `recovered`, 3 boundary |
| −10% | 10.81% | 3.27% | 8 `recovered` |
| −5% | 6.90% | 1.56% | 8 `recovered` |
| 0, matched | 6.45% | 0.31% | 8 `recovered` |
| +5% | 3.13% | 1.70% | 8 `recovered` |
| +10% | 6.01% | 3.25% | 8 `recovered` |
| +20% | 15.74% | 6.21% | 5 `recovered`, 3 boundary |

On this discrete grid, the first **tested levels** with a boundary hit are −20% and +20%. They are not boundary thresholds; nothing is inferred for 10–20% or other noise seeds. The +5% level has a smaller median temperature error than the correct zero-tilt model. In one small batch and scenario, noise and parameter compensation can make error non-monotonic; a wrong response is not thereby physically better. Excitation temperature is not electron temperature. Complete states, four-parameter errors, bilingual reports, and a discrete-point figure without interpolation are in `reports/pre_experiment_ar_i_m1_response_tilt_sweep_v0.1.0/`.

```powershell
.venv\Scripts\arspec simulate ablate-m1-response-tilt reports/pre_experiment_ar_i_m1_response_tilt_mismatch_v0.1.1 reports/pre_experiment_ar_i_m1_width_background_eight_fit_v0.1.0 configs/simulate/ar_i_m1_response_tilt_mismatch_v0.1.1.yaml
.venv\Scripts\arspec simulate summarize-m1-response-tilt-sweep <new-output-dir> configs/simulate/ar_i_m1_response_tilt_sweep_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-response-tilt-sweep <output-dir>
```

A [local spectral-direction comparison](m1_response_background_directions.en.md) of response tilt and continuum slope is now available. Subsequent work should test finite-amplitude joint fits rather than densifying tilt levels to chase an apparent threshold.
