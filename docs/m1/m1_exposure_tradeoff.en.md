# M1 exposure versus line SNR/saturation simulation

This feature holds the M1 source spectrum, generic response, and ILSF fixed while sweeping hypothetical exposure time. It reuses the CPU-derived line-to-pixel matrix, scales each line's expected counts with exposure, adds the same dark-count rate, and estimates the **individual line contribution** SNR using the existing shot/read/ADC-quantization variance approximation. A software test compares a changed-exposure point with the full CPU forward chain. No stochastic samples or real detection probabilities are generated.

The default axis is `0.001,0.01,0.1,1,10` seconds. Every line/scenario pair retains a status: `usable`, `below_snr`, `peak_saturated`, `bad_peak_pixel`, `blended`, `no_signal`, `no_usable_pixels`, or `model_failed`. The default software rule requires line-contribution SNR ≥10 and line fraction ≥0.9 in a candidate pixel; candidate signal must also reach `1e-3` of that line's peak. `peak_saturated` means the peak pixel's **expected** count reaches full well, not the saturation probability of a noisy observation. These adjustable thresholds are not experimental acceptance criteria.

For the local source-bound 12-line snapshot and assumption-only instrument, the 5×12 outcomes were 35 `usable`, 14 `below_snr`, and 11 `peak_saturated`, with zero in the other categories. Saturated pixel counts by exposure were `0,0,0,1,18`. These values depend on uncalibrated response, conversion, noise, and full-well assumptions and cannot set a real exposure time. Atomic-source redistribution rights remain unreviewed; the source snapshot and generated results are not committed.

```powershell
.venv\Scripts\arspec simulate map-m1-exposure configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml reports\pre_experiment_ar_i_m1_exposure_tradeoff_v0.1.1
```

Use `--exposures-s "0.002,0.02,0.2,2"` to change the axis. The non-overwriting output contains per-exposure CSV, per-line CSV, an NPZ of expected pixel counts, saturation masks and scenario-success mask, a figure, and an input/output hash manifest. Local figure: [`m1-exposure-tradeoff.png`](../../reports/pre_experiment_ar_i_m1_exposure_tradeoff_v0.1.1/m1-exposure-tradeoff.png). Once measured data exist, review or replace the instrument assumptions before using the same module; synthetic performance is not measured performance.
