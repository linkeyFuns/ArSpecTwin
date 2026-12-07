# EXP-AR-v1.0.0 real OES intake and review protocol

This protocol defines what must be acquired before ArSpecTwin may compare a model with real OES
counts. It does not define expected values and does not turn a generic instrument simulation into a
calibration.

## Required acquisition set

For each measurement, retain the unmodified instrument export, an exposure- and detector-setting-
matched dark spectrum, acquisition time with timezone, pressure in pascals, exposure in seconds,
condition ID, replicate ID, and the intended dataset role. If the instrument supplies saturation,
bad-pixel, or cosmic-ray masks, export them as a separate zero/one table rather than reconstructing
them later.

Each calibration bundle must identify three measured tables:

1. pixel-to-wavelength calibration with standard uncertainty in metres;
2. wavelength-dependent ILSF FWHM and Lorentz fraction;
3. wavelength-dependent relative response and relative standard uncertainty.

The bundle must also declare `wavelength_medium: air` or `wavelength_medium: vacuum`. Legacy
manifests without this field remain machine-readable, but the downstream observation adapter blocks
them rather than guessing a convention.

The acquisition record should additionally preserve operating quantities relevant to the intended
study—gas composition, flow, electrical drive, geometry, observation line of sight, fibre/probe
position, grating/slit settings, gain, averaging, detector temperature, and calibration timing—in
the laboratory source record. These fields are not given nominal defaults by this repository.

## Non-destructive machine checks

Run:

```powershell
.venv\Scripts\arspec experiment validate-intake <manifest.yaml> <data-root> `
  --report-path <new-intake-report.json>
```

The command verifies strict manifest structure, relative-path confinement, source/version/access-
date/rights metadata, SHA-256 identity, exact CSV headers, numeric finite values, SI units,
monotonic pixel or wavelength axes, role-specific physical bounds, calibration references, and
measurement references. It inspects every declared file and writes each failure explicitly; it
also marks every measurement `machine_valid` or `blocked_by_file_failure` with the exact blocking
file IDs. It does not copy, rewrite, normalize, or discard raw files. Existing reports are never
overwritten.

`ready_for_human_review` means only that the declared files passed these software checks.

## Read-only observation adapter

After writing the audit report, inspect downstream readiness with:

```powershell
.venv\Scripts\arspec experiment inspect-observations <manifest.yaml> `
  <intake-report.json> <data-root>
```

The default `approved_only` policy loads only approved measurements. For software development, an
explicit `--review-policy machine_valid` permits machine-valid pending data while retaining
`approved_for_scientific_use: false`; it never bypasses a rejected review.

Every manifest measurement receives a `loaded` or `blocked` record. The adapter verifies the exact
manifest/report/data-root binding, rechecks each file hash, requires a detector mask and wavelength
medium, aligns sample, dark, mask and wavelength pixel indices, and checks ILSF/response coverage.
It returns immutable arrays with all source identities. It does not dark-subtract, fit, resample,
smooth, normalize, estimate a mask, or run inference.

## Versioned preprocessing interface

The next in-memory boundary can be inspected with:

```powershell
.venv\Scripts\arspec experiment inspect-preprocessing `
  configs\experiments\generic_oes_preprocessing_interface_v0.1.0.yaml `
  <manifest.yaml> <intake-report.json> <data-root>
```

The checked-in interface policy enables exact one-to-one subtraction of a dark acquisition declared
to match exposure and detector settings. Raw and dark counts stay attached to the output, corrected
negative counts are retained, and the switch-off ablation is recorded. No detector-noise model is
assumed: `uncertainty_mode` remains `unavailable`, so the result is not ready for weighted inference.

Later detector characterization can implement the public `CountVarianceProvider` protocol. Its
identity and returned per-pixel variance are validated; missing, malformed or non-positive usable
variance blocks that measurement instead of falling back to arbitrary weights.

## Calibrated instrument context

The public `compile_calibrated_instrument_context` API combines one prepared observation with a
source-validated `DetectorElectronicsSnapshot`. It constructs pixel edges from measured pixel-center
wavelengths using an explicit midpoint/linear-endpoint policy and requires the ILSF and response
curves to cover those edges without physical extrapolation.

Absolute count conversion, dark rate, read noise, full well, ADC resolution and nonlinearity must be
provided by the electronics snapshot with source/version/date/hash/rights/applicability metadata.
The generic simulation instrument is never used as a fallback. The compiler disables forward-model
dark current when matched dark subtraction has already occurred, preventing double counting, and
records the corresponding process switch and ablation.

## Experimental prediction and likelihood context

Use `build_experimental_likelihood_context` to bind a prepared observation to its exact calibrated
instrument context. The builder rechecks measurement, preprocessing, calibration, wavelength,
pixel, bad-pixel and dark-current identities. It retains the preprocessing `usable_mask` as the fit
mask without silently adding or removing pixels.

`compare_experimental_prediction` accepts expected counts on the complete detector-pixel axis.
Valid input returns both full-axis and selected-pixel residuals. A shape mismatch, non-finite value
or negative expected count becomes a reason-coded blocked comparison record.

Raw residual comparison does not imply likelihood readiness. Weighted experimental likelihood is
blocked unless the prepared observation has variance from an identified `CountVarianceProvider`
and the caller supplies an approved `FullCalibrationCovarianceProvider` declaring complete
instrument-calibration coverage. The latter returns the full, potentially correlated count-space
covariance after propagating wavelength, ILSF, response, absolute-conversion and other applicable
calibration uncertainties. ArSpecTwin validates and combines that covariance with measurement
count variance; it does not substitute detector plug-in weights or zero calibration error.

## Deterministic calibrated prediction

`predict_calibrated_detector_counts` accepts the intrinsic array contract shared by M1 and M2
spectra and returns a complete-pixel deterministic detector prediction. The source grid must cover
all pixel edges while remaining inside the measured ILSF and response domains, so interpolation
cannot silently extend a calibration.

The result retains linear sample/dark expectations, independently digitized sample/dark counts,
the preprocessing-matched observed-count prediction, saturation and bad-pixel masks, source-array
hashes and every relevant preprocessing/instrument identity. Random detector sampling and cosmic
rays are explicitly disabled. When preprocessing applied a matched-dark subtraction, prediction
replays sample and dark acquisition through nonlinearity and ADC quantization before subtraction.
`compare_calibrated_detector_prediction` then rechecks identities and selects that unambiguous count
vector for comparison.

## Parameterized M1 forward interface

`build_experimental_m1_forward_context` binds a loaded atomic snapshot and versioned line-selection
file to one likelihood context and an explicit source grid. Both file hashes are checked at context
creation and again before each evaluation. The selection's review status remains visible and does
not itself imply scientific approval.

`make_experimental_m1_log_evaluator` maps three ordered natural-log parameters—effective excitation
temperature in eV, total upper-state column density in m^-2 and intrinsic Gaussian width in m—
through M1 intrinsic spectrum, calibrated detector prediction and experimental comparison. Every
call returns an evaluated or reason-coded blocked record; it does not run an optimizer or call the
effective excitation temperature an electron temperature. Experimental weighted inference still
requires valid count variance, complete reviewed calibration covariance and reviewed physical
inputs.

## Human approval gate

An intake may be marked `approved` only when an identified reviewer and timestamp are recorded and
all of the following are true:

- the Ar I line selection and wavelength-medium convention were reviewed;
- wavelength, ILSF, and response calibration provenance and applicability were reviewed;
- experiment conditions, replicate assignment, time ordering, and raw-export completeness were
  reviewed against the laboratory record;
- data rights and release restrictions were reviewed, with no file left at `unknown`.

Rejected files and measurements remain in the manifest or audit report with their failure status.
A blind-test role is never changed to development after results are seen; a revised model requires
a new confirmation dataset identity.

## Current boundary

The implemented path now covers intake, observation assembly, versioned preprocessing, calibrated
instrument compilation, deterministic prediction, comparison and parameterized M1 forward
evaluation. It does not fit calibration curves, resample spectra, provide a real count-variance
model, propagate complete calibration covariance, or fit experimental M1/M2 parameters. Those
missing transformations must create new, versioned outputs retaining the approved intake hashes.
