# Stage-wise spectral-throughput audit for the simulated spectrometer

Chinese counterpart: [`simulation_spectral_throughput_audit.zh.md`](simulation_spectral_throughput_audit.zh.md).

## Purpose

The general spectrometer forward model now produces a `SpectralThroughputAudit` for every simulation. It records integrated quantities at the intrinsic source, response-weighted, ILSF-broadened, and detector-pixel stages, together with separate expected signal, dark, and total counts. This localizes changes in the count chain without using post-hoc normalization to hide finite-band or numerical losses.

## Recorded quantities

All four spectral integrals use W m⁻² sr⁻¹:

1. `source_spectral_integral_W_m2_sr`: trapezoidal integral of the input source density over the supplied source grid;
2. `response_weighted_spectral_integral_W_m2_sr`: integral after multiplication by relative response;
3. `broadened_spectral_integral_W_m2_sr`: integral after ILSF broadening on the complete source grid;
4. `detector_band_spectral_integral_W_m2_sr`: sum of all detector-pixel integrals.

The audit also reports ratios between adjacent stages. A zero denominator produces an explicit `null` rather than an artificial division result. Ratios are diagnostic quantities only. For example, an ILSF-stage ratio below one can arise from finite-band edge loss, explicit kernel-support truncation, or source-grid quadrature error; the ratio alone cannot assign the physical cause.

Count totals are recorded before saturation, nonlinearity, ADC quantization, bad-pixel handling, and stochastic noise:

- `expected_signal_counts_sum` follows from the detector-band spectral integral, exposure, and conversion factor;
- `expected_dark_counts_sum` follows from per-pixel dark-count rate, exposure, and pixel count;
- `expected_total_counts_sum` must equal their sum and the sum of per-pixel `expected_linear_counts`.

## Artifact and compatibility contract

Spectral-throughput records were introduced in M1 preview manifest schema `1.1.0`. The current schema `1.2.0` retains `spectral_throughput_audit` and adds the instrument-curve coverage policy. The static validator checks the fields, finiteness, non-negativity, source integral, and count identities. Legacy schema `1.0.0` previews remain readable without this field; old artifacts are neither rewritten nor assigned fabricated audit results.

## Tests and limits

Tests use explicitly marked synthetic numerical spectra and cover a flat 0.5 response, deterministic signal/dark count decomposition, approximate conservation for an interior Gaussian ILSF, and Lorentz-ILSF area loss near a finite source-band edge. Preview tests also verify that tampering with the audited total count is rejected and that legacy manifests remain readable.

This audit is not an absolute radiometric calibration, does not provide experimental uncertainty, and does not automatically correct any stage. Simulation-assumption relative response and count conversion must still be replaced by source-recorded calibration data for a specific instrument.
