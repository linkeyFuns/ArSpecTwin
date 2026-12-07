# Exposure sweep for noisy M1 recovery with source background

This step tests whether longer exposure alleviates the preceding intrinsic-width boundary fits. Atomic inputs, line parameters, response/ILSF, source-background spectral-radiance amplitude, fit pixels, bounds, and starts remain fixed; only the generic instrument's `exposure_s` changes. Under its linear, zero-nonlinearity assumption, full-CPU expected line counts, source-background signal, and dark counts scale with exposure. The fast line inverse operator is rebuilt at each exposure. Weights are recomputed from expected counts at that exposure and then held common to the two inverse arms. Both arms receive the same Poisson-shot-plus-Gaussian-read, ADC-quantized detector draw. No measured calibration or experimental data is added.

To keep the original fit window comparable across exposures, any pixel whose **expected** observation reaches full well in that window marks all replicates of that scenario `expected_saturated_fit_pixel` and prevents fitting. A saturation caused only by a random draw is retained as `saturated_fit_pixel`. Neither failure class is silently discarded. Each exposure has its own hashed configuration and artifact; the summary checks hashes, common source, scenarios, seed, replicate count, and noise mode before ordering the exposures.

The local pilot uses `0.05, 0.10, 0.20, 0.40, 0.60, 0.80 s`, the reference and two ±10% joint-perturbation scenarios, and 12 draws per scenario:

| Exposure / s | Modeled interior /36 | Modeled boundary /36 | Ignored interior /36 | Expected fit-window saturation |
|---:|---:|---:|---:|---:|
| 0.05 | 9 | 27 | 0 | 0 |
| 0.10 | 6 | 30 | 0 | 0 |
| 0.20 | 19 | 17 | 0 | 0 |
| 0.40 | 21 | 15 | 0 | 0 |
| 0.60 | 25 | 11 | 0 | 0 |
| 0.80 | 0 | 0 | 0 | 36/36; no fit |

The summary applies an explicit **pilot screening rule**: at least 90% interior modeled solutions and no expected fit-window saturation. None of the six points passes, so this grid **does not identify an exposure that can be called stable recovery**. The nonmonotonic 0.05-to-0.10 s count illustrates small-sample variation; 0.60 s improves to 25/36 but still has 11 boundary fits; 0.80 s exceeds the fixed window's saturation limit. The 90% rule is an engineering screen, not a confidence or coverage statement. It does not establish an optimal exposure for a real instrument, another line set, or different parameter bounds. Excitation temperature is not electron temperature.

To run one point, set `exposure_s` in the noise configuration; omitting it uses the source artifact's baseline instrument exposure. For example:

```powershell
.venv\Scripts\arspec simulate recover-m1-source-background-noise `
  reports\pre_experiment_ar_i_m1_source_continuum_v0.1.0 `
  configs\infer\ar_i_m1_source_background_exposure_0p4s_v0.1.0.yaml `
  reports\my_exposure_0p4s
.venv\Scripts\arspec simulate summarize-m1-source-background-exposures `
  reports\my_exposure_summary reports\my_exposure_0p4s reports\my_other_exposure
```

The complete six-point summary is under the ignored local directory `reports/pre_experiment_ar_i_m1_source_background_exposure_sweep_v0.1.0/`. Each exposure artifact holds its arrays, per-draw status, and optimizer attempts. The source background is still an assumed smooth numerical shape, and the atomic snapshot's redistribution rights remain pending. This sweep is not an experimental uncertainty assessment.
