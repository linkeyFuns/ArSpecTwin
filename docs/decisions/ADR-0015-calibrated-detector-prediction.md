# ADR-0015: deterministic calibrated-detector prediction

- Status: accepted as the M1/M2-to-experiment adapter
- Date: 2026-09-15

## Context

Both `AtomicM1Spectrum` and `AtomicCRSpectrum` expose intrinsic spectral density on a wavelength
grid, while experimental comparison requires a full-pixel count vector under one exact calibrated
instrument and preprocessing convention. Calling the simulation API directly leaves two important
ambiguities: whether to compare linear or digitized counts, and how to reproduce matched-dark
subtraction through a nonlinear, quantized detector transfer.

The general spectrometer also interpolates ILSF and response arrays. A source grid extending beyond
those calibration domains would otherwise receive endpoint values from numerical interpolation,
which would be an unrecorded physical extrapolation.

## Decision

`predict_calibrated_detector_counts` accepts the common intrinsic-spectrum array contract used by
M1 and M2. It requires an explicit model kind, prediction ID and non-empty fixed-input identity.
The prediction records hashes of the actual wavelength and spectral-density arrays together with
the preprocessing, calibration, instrument-compilation and detector-electronics identities.

The source wavelength grid must cover every detector pixel edge and remain wholly inside both the
ILSF and response calibration domains, apart from machine-roundoff endpoint differences. The
function runs with no random detector noise or cosmic-ray process.

For data without preprocessing dark subtraction, the likelihood-facing count prediction is the
deterministically digitized sample acquisition including dark current. For matched-dark-subtracted
data, sample and dark acquisitions are each passed through saturation, detector nonlinearity and
ADC quantization before their count vectors are subtracted. This follows the same operation order
as the measured arrays and avoids treating subtraction as if it commuted with nonlinear transfer.
Both pre-digitization linear counts and the deterministic digitized arrays remain in the result.

`compare_calibrated_detector_prediction` verifies all stored identities and always selects the
unambiguous preprocessing-matched `predicted_observed_counts` field for the experimental comparison
boundary.

## Consequences

- M1 effective-excitation and M2 reduced-CR spectra share one calibrated detector adapter.
- Excitation temperature remains distinct from electron temperature.
- No generic instrument values, stochastic noise realization or calibration extrapolation enters
  an experimental prediction.
- Source-grid adequacy for resolving the intrinsic spectrum remains the responsibility of the
  upstream spectrum builder; the exact grid is hashed so that later convergence studies are
  reproducible.
- Experimental likelihood remains unavailable until the separately defined count-variance and
  full calibration-covariance requirements are met.
