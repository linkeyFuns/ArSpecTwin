# ADR-0014: experimental prediction and likelihood boundary

- Status: accepted as an interface; real count variance and calibration covariance missing
- Date: 2026-09-15

## Context

The experimental pipeline can now produce dark-corrected detector counts and an exactly bound
general-spectrometer context. A numerical prediction still must not enter WLS, MAP or another
likelihood merely because its vector length happens to match the measurement. Pixel identity,
masks, preprocessing identity, calibration hashes, instrument switches and uncertainty coverage
must agree first.

Independent detector-count variance alone is also insufficient for an experimental likelihood.
Wavelength, ILSF, response and absolute-conversion calibration errors can be correlated across
pixels and prediction dependent. Ignoring those terms would overstate experimental information.

## Decision

`build_experimental_likelihood_context` binds one prepared observation to the exact calibrated
instrument context. It verifies the intake, measurement, condition, replicate, manifest, report,
preprocessing, calibration, wavelength-medium, wavelength-axis, pixel-count, bad-pixel and
dark-current identities. The fit mask remains the preprocessing mask; no pixel is silently restored
or discarded.

`compare_experimental_prediction` accepts a full detector-pixel expected-count vector. Valid
predictions always produce raw count residuals on the full and selected axes. Shape errors,
non-finite values and negative expected counts produce explicit blocked records instead of being
dropped or converted to arbitrary penalties.

A correlated Gaussian likelihood is enabled only when all of the following are present:

1. an approved observation and calibrated instrument context;
2. positive per-usable-pixel count variance from the preprocessing `CountVarianceProvider`;
3. an approved `FullCalibrationCovarianceProvider` declaring complete instrument-calibration
   coverage.

The covariance provider is a public plug-in boundary for later propagation of wavelength, ILSF,
response, absolute-conversion and other applicable calibration uncertainty and correlation. The
core validates its matrix shape, finiteness, symmetry and positive semidefiniteness. It then adds
the measurement-count variance diagonal and uses a Cholesky solve for the selected-pixel Gaussian
negative log likelihood. Provider exceptions or invalid covariance matrices preserve the raw
comparison and explicitly block only the weighted likelihood.

The provider also exposes its version, implementation hash, reviewer and timezone-aware review
time. Approval without that identity is rejected at context construction.

## Consequences

- Real spectra can be connected later without changing the M1/M2 prediction API.
- Current checked-in preprocessing has no count-variance provider, and the project has no complete
  calibration-covariance implementation, so experimental weighted inference remains blocked.
- A provider's declaration and approval record scientific coverage; numerical matrix checks alone
  do not prove that every uncertainty source was modeled.
- The existing independent-sigma WLS/MAP routines remain valid synthetic baselines. Experimental
  correlated likelihood must use this boundary or a future fitter built on it.
