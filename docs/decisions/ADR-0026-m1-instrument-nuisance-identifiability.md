# ADR-0026: no-prior M1 instrument-slope nuisance identifiability audit

- Status: accepted for simulation-domain design diagnosis only
- Date: 2026-09-16

## Context

ADR-0025 showed that fitting a synthetic spectrum with the wrong relative-response assumption
can produce a substantial excitation-temperature bias even when the numerical optimizer
converges. Before treating response or ILSF width as fit parameters, the frozen M1 line sets
need a local check of whether OES counts distinguish those slopes from the three plasma/source
parameters at all. There is no measured calibration covariance or defensible prior to add.

## Decision

`evaluate_m1_instrument_nuisance_fisher` uses the CPU M1 intrinsic spectrum and generic
spectrometer count implementation at the nominal simulation reference. A central finite
difference forms one weighted Jacobian for five parameters: `ln(excitation_temperature_eV)`,
`ln(total_upper_column_density_m2)`, `ln(intrinsic_gaussian_sigma_m)`, relative-response tilt
fraction, and ILSF FWHM tilt fraction. Excitation temperature is not electron temperature. The
two dimensionless tilt coordinates reuse the response/width envelope definition in ADR-0024;
no tilted curve is described as measured calibration.

Four explicit switch combinations select nested columns from **the same** Jacobian and pixel
mask: fixed instrument, free response slope, free ILSF FWHM slope, and both free. This supplies
the zero-process ablation and each independent switch path. The CPU expected-linear-count model,
shot/read/ADC weight, fit-window and saturation contracts are the same as the previous M1
design checks. The config binds the exact candidate screen and instrument-robustness IDs and
file SHA-256 hashes, finite-difference step, four ordered switch variants and minimum fit
pixels. Both frozen line sets, all four ablations, full numerical ranks or rank-deficient
reason codes, condition numbers, available standard deviations, selected correlations and
instrument-column norms are retained. Rank-deficient directions receive no finite parameter
standard deviation. The temperature-uncertainty ratio relative to the fixed-instrument
ablation is reported only when both covariances are full rank. `evaluated` means all rows were
computed, not that a five-parameter experimental inversion is scientifically viable.

Synthetic-only tests check exact line-ID retention, the four switches and physical column
responses, failure retention, rank/uncertainty semantics (including an SVD-threshold rank
ablation), stale input-hash rejection and CLI
replay. Their fixed-instrument CPU excitation-temperature Fisher deviation agrees with the
preceding CPU study within relative `1e-3`; nuisance finite-difference steps of `5e-5`,
`1e-4` and `2e-4` also agree within relative `1e-3` for this fixture. The local NIST-derived
source remains redistribution-rights `unknown`; its numerical output is not committed as a
release report. CLI output records source/version/access/hash/rights and explicitly blocks
experimental nuisance fitting.

## Consequences

- Numerical full rank alone is insufficient: a free response slope can widen the local
  excitation-temperature uncertainty and correlate with temperature even when the optimizer
  and count model are well behaved. The line-set comparison must therefore include nuisance
  sensitivity, not only the fixed-instrument Fisher figure.
- No prior, measured calibration covariance, stochastic realizations, wavelength-axis error,
  atomic-radiance uncertainty, blending or self-absorption has been introduced. A subsequent
  experimental joint fit needs reviewed calibration and a separately authorized inference
  contract; this no-prior simulation audit grants neither.
