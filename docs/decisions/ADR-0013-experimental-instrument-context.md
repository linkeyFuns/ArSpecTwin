# ADR-0013: experimental calibration to instrument context

- Status: accepted as a compilation boundary; real electronics snapshot missing
- Date: 2026-09-15

## Context

The general spectrometer model needs pixel edges, wavelength-dependent ILSF and response, exposure,
absolute count conversion, dark rate, read noise, full well, ADC resolution, nonlinearity and bad
pixels. Experimental wavelength/ILSF/response files do not provide the detector-electronics values,
and relative response alone cannot establish absolute count conversion.

## Decision

ArSpecTwin compiles a `PreparedExperimentalObservation` and a separately sourced,
content-hash-bound `DetectorElectronicsSnapshot` into a `CalibratedInstrumentContext`. No generic
instrument constant is reused as experimental calibration.

Measured pixel-center wavelengths are converted to edges with the explicitly named
`center_midpoint_linear_endpoint` method. Interior edges are adjacent-center midpoints and the two
endpoints use half of the nearest measured spacing. ILSF and response curves must cover those edges;
only machine-roundoff endpoint differences are aligned, while physical coverage gaps are rejected.

If matched dark subtraction was already applied, detector dark current is disabled in the forward
model to prevent double counting. Otherwise the reviewed electronics dark rate is enabled. The
`dark_current_enabled` switch and false-switch ablation are stored in the context.

Wavelength, response and absolute-conversion uncertainties are retained, but the context declares
`uncertainty_propagation_status: not_implemented`. It makes no claim that ILSF or full detector
uncertainty has been propagated.

## Consequences

- Later real calibration files connect directly to the existing general spectrometer model.
- Absolute response and detector behavior cannot be inferred from relative-response data.
- The electronics source, version, access date, rights, applicability and hashes are mandatory.
- Approved scientific compilation requires both an approved observation and approved electronics.
- Development compilation remains visibly unapproved.
- Calibration extrapolation and dark-current double counting are rejected.
