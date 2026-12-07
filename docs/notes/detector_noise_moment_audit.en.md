# Statistical-moment audit for synthetic detector noise

Chinese counterpart: [`detector_noise_moment_audit.zh.md`](detector_noise_moment_audit.zh.md).

## Validated component

The stochastic kernel in `sample_detector` is the sum of independent Poisson shot noise and zero-mean Gaussian read noise. For expected counts μ and read-noise standard deviation σ, the analytical moments are:

- mean: μ;
- variance: `μ + σ²`;
- fourth central moment: `μ + 3(μ + σ²)²`.

`run_detector_noise_moment_audit` uses these analytical moments and the exact finite-sample standard error of the unbiased sample variance to convert simulated mean and variance differences into absolute z scores. Every requested count level produces a retained record. A level outside the limit keeps a mean or variance reason code instead of being filtered out.

## Reproducible software contract

The versioned configuration is [`generic_detector_noise_moment_audit_v0.1.0.yaml`](../../configs/instruments/generic_detector_noise_moment_audit_v0.1.0.yaml). It uses fixed seed `20260916`, `100000` samples per level, `3 counts` read noise, and an explicit `6σ` software-check limit. The levels `0, 1, 10, 100, 1000, 10000, 60000 counts` span a software test domain from zero signal to near the generic model's full well; they are neither measured data nor recommended operating points.

The local run status is `passed`. Across all seven levels, the largest absolute mean z score is `1.56145` and the largest absolute variance z score is `1.92837`, both below the configured limit. The configuration SHA-256 is exposed with the audit result. A separate `read_noise_std_counts=0` ablation verifies that disabling read noise reduces the analytical variance to the pure-Poisson value μ.

## Limits

This audit validates the stochastic sampling kernel **before** saturation, nonlinearity, non-negative clipping, and ADC quantization. Those later stages alter the distribution at low counts and near full well, so the moment formulas above do not apply unchanged. The `6σ` limit is a software threshold chosen to avoid flaky deterministic regression tests; it is not an experimental confidence level, instrument acceptance criterion, or model-accuracy claim.
