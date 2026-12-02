# ADR-0024: CPU M1 line-set sensitivity to hypothetical instrument tilts

- Status: accepted for software design comparison only
- Date: 2026-09-15

## Context

ADR-0023 found a same-upper-level, equal-line-count alternative with a small nominal local
Fisher advantage. That result depended on flat response and constant Gaussian ILSF assumptions.
Neither curve is a measured calibration, and a nominal-only comparison cannot establish whether
the design advantage survives plausible changes to these assumptions.

## Decision

`evaluate_m1_line_set_instrument_robustness` freezes both transition-ID sets from an evaluated
candidate screen and binds the exact nominal screen configuration by ID and SHA-256. It runs the
CPU M1 intrinsic-spectrum → general spectrometer → expected-linear-count forward, then calculates
three-log-parameter shot/read/ADC-weighted Fisher diagnostics on each set's fixed line windows.
The response and ILSF FWHM changes are separately switchable. A signed fraction `f` scales the
assumed base curve by `1-f` at the configured spectral-window minimum and `1+f` at its maximum.
The first variant must be exact zero tilt, supplying the physical ablation path. Configuration
guards finite bounded fractions, positive in-domain curves, sufficient pixels, screen identity,
source identity and stable baseline/alternative order. Each variant keeps both set rows with fit
pixel count, saturation count, rank, available log-parameter standard deviations or explicit
failure reason; rank-deficient sets do not receive finite precision claims.

The versioned project configuration runs nominal, ±10% response and ±20% ILSF FWHM envelope
variants. These values are **hypothetical design perturbations**, not claimed tolerances of a
particular spectrometer. Each set is evaluated under the same correctly specified curve for that
variant. This experiment tests line-set ranking sensitivity to assumed instrument behavior; it
does **not** estimate bias caused by fitting a wrong calibration, propagate uncertain calibration
coefficients or validate performance on real OES spectra. A lower local Fisher standard deviation
is not a scientific or experimental winner.

Tests use explicitly synthetic-only atomic data. They exercise exact zero-tilt ablation, curve
positivity/endpoints, changed response/width outputs, frozen line IDs, failure retention, config
and file-hash rejection and a CLI replay. On the synthetic fixture, the zero-tilt CPU Fisher
excitation-temperature standard deviation agrees with the restricted nominal fast calculation
within a recorded relative `1e-3` tolerance for both line sets. The local rights-unknown
NIST-derived atomic snapshot
and its numerical outcomes remain outside committed artifacts; the CLI prints source, version,
access date, content hash and redistribution status for a user's own local run.

## Consequences

- The provisional 12-line exchange can be screened against named instrument assumptions without
  silently changing the atomic upper-state definition or switching to a restricted fast backend.
- Final experimental line choice still needs reviewed atomic source rights, measured wavelength/
  response/ILSF calibration, actual detector behavior, uncertainty and bias analysis, blend and
  self-absorption checks, and human review. Excitation temperature remains distinct from electron
  temperature throughout this M1 design comparison.
