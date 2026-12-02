# ADR-0025: synthetic M1 inversion with a deliberately wrong instrument assumption

- Status: accepted as a software-only model-mismatch ablation
- Date: 2026-09-15

## Context

ADR-0024 compared two frozen M1 line sets under *correctly specified* response and ILSF width
assumptions. A line set can retain a small Fisher advantage yet suffer model-mismatch bias if
the fitting instrument differs from the generating one. No measured spectrometer calibration
error or uncertainty distribution has been supplied, so the next bounded question is a named
synthetic mismatch experiment, not an empirical correction or calibration claim.

## Decision

`evaluate_m1_wrong_instrument_bias` generates deterministic Asimov expected-linear pixel counts
with each already versioned hypothetical response/ILSF tilt. It fits those counts with the frozen
*nominal* general spectrometer model and the same three selected-upper-state M1 parameters:
`ln(excitation_temperature_eV)`, `ln(total_upper_column_density_m2)` and
`ln(intrinsic_gaussian_sigma_m)`. This is not an electron-temperature estimate. Both line sets
retain their exact transition IDs, upper-state normalization, spectral windows and source
identity. The zero-tilt variant is the exact physical ablation; the response and ILSF FWHM
switches are independently exercised.

The fit reuses the project's weighted least-squares implementation. Pixel weights are a
plug-in independent shot/read/ADC count variance calculated from the *generated* expected counts;
saturated and bad pixels are excluded. Log-parameter bounds are explicit optimizer guards at
±ln(3) around the generating reference, not physical plasma priors. Each fit starts at that
reference, intentionally defining a local best-case mismatch study rather than a global
multi-start recovery claim. Failed or bound-hitting fits, too-small windows and unexpected
model errors, or rank-deficient fits keep one explicit record per variant and set. Successful
records report log bias
relative to the generating parameters, fitted parameter values, weighted residual RMS,
chi-square, evaluation count, saturation count and active bounds. An optimizer success alone
does not imply an acceptable spectral fit; the residual measures deterministic model mismatch
and is not a random-observation chi-square significance test.

The versioned bias config binds the exact candidate-screen and instrument-robustness configs by
ID and file SHA-256. Only the linear-detector expected-count contract is allowed; detector
nonlinearity is blocked until an explicitly tested nonlinear observation/weighting path exists.
The CLI rechecks every input hash after evaluation and prints atomic source/version/access/hash/
rights. Tests use synthetic-only atomic values and cover zero bias, nonzero response/width bias,
frozen line sets, failure and rank-deficiency retention, stale hash rejection and local CLI
replay. The rights-unknown
NIST-derived atomic snapshot and its numerical outcomes are not committed as a release report.

## Consequences

- The preceding Fisher line-set advantage can now be considered alongside deterministic bias
  and lack-of-fit for the same hypothetical perturbation envelopes.
- These envelope magnitudes are not calibration tolerances, and this test does not propagate
  measured calibration covariance, stochastic detector realizations, wavelength-axis error,
  radiance uncertainty, self-absorption or blending. Experimental use and line-set freezing
  remain blocked pending real calibration, reviewed atomic data and human scientific judgment.
