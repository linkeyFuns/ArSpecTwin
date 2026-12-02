# Simulated exposure ensemble for three ILSF widths

This module sends the three expected-count spectra from the [per-pixel ILSF contrast](m1_ilsf_pixel_contrast.en.md) to the existing detector sampler. It neither regenerates the atomic spectrum nor adds emission or broadening physics. The current config uses Gaussian ILSF FWHM values of 0.09, 0.10, and 0.11 nm, with 32 exposures per width (96 total). Independent streams use `SeedSequence([seed, width_index, replicate_index])`; equal replicate indices do not mean shared noise across widths. Sampling applies Poisson shot noise, 3-count-standard-deviation read noise, and 16-bit ADC clipping/quantization. The `off` switch returns expected counts as an ablation.

Every exposure retains a `completed`, `saturated`, or `failed` row with saturation count, RMS residual from its own expected spectrum, or explicit error type/message. Failed draws keep their array slot as NaN; none are silently removed. The manifest records the seed, noise switch, source previews, and content hashes. Validation replays each sample and checks arrays and statuses elementwise.

```powershell
.venv\Scripts\arspec simulate sample-m1-ilsf-exposures <new-output-dir> reports/pre_experiment_ar_i_m1_ilsf_pixel_contrast_v0.1.0 configs/simulate/ar_i_m1_ilsf_noisy_ensemble_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-ilsf-exposures <output-dir>
```

The local noisy ensemble is in `reports/pre_experiment_ar_i_m1_ilsf_noisy_ensemble_v0.1.1/`: all 96/96 draws completed without saturation or failure, with array shape `3 × 32 × 8192`. Version `v0.1.1` adds a “sample minus its own expectation” figure panel; its sampled arrays equal the initial `v0.1.0` run elementwise. The noise-off artifact in `reports/pre_experiment_ar_i_m1_ilsf_noise_off_v0.1.0/` has shape `3 × 1 × 8192`; each draw equals its expected spectrum elementwise. The figure shows expected spectra, each width's first successful draw, and an enlarged view of those draws' own noise residuals.

These are **line-only preview** samples without source continuum. The instrument settings, truth spectra, and noise model are assumed known. The figure is not a width-detection rate, joint-width identifiability result, measured spectrometer resolution, or experimental confidence statement. Practical inversion would require background, instrument uncertainty, and model mismatch with every fit status retained. Excitation temperature is not electron temperature; atomic-source rights and human line-selection review remain unchanged.
