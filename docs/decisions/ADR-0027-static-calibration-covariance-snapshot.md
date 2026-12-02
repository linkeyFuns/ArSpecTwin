# ADR-0027: reference-bound external calibration covariance snapshot

- Status: accepted as an experimental-data intake bridge, not general uncertainty propagation
- Date: 2026-09-16

## Context

The experimental Gaussian likelihood already requires a `FullCalibrationCovarianceProvider`.
Before this step, only test-only provider implementations existed. The acquired wavelength and
response tables contain pointwise uncertainty, but the current intake does not contain complete
ILSF, absolute-conversion and cross-pixel covariance information. Constructing a full matrix
from those partial inputs would invent missing correlations and grant a false precision claim.

## Decision

`load_full_calibration_covariance_snapshot` accepts an externally authored YAML metadata file,
hashed method document and NPZ with exactly three arrays: ordered `pixel_index` (int64), one
`reference_predicted_counts` vector (float64) and a full `covariance_counts2` matrix (float64).
The loader enforces a confined data root, exact file hashes, source/version/access date/rights,
five named calibration-coverage categories, identified review metadata, finite nonnegative
reference counts and a symmetric positive-semidefinite count² covariance. It does not derive
any uncertainty value from incomplete calibration tables.

The resulting `StaticFullCalibrationCovarianceProvider` implements the existing experimental
likelihood plug-in. It binds measurement, instrument/calibration, intake manifest and report,
preprocessing/compilation/electronics and all recorded calibration-file hashes, plus the exact
pixel axis and **one** reference predicted-count vector. Every covariance call rehashes its
three source files and refuses another prediction or changed context. The experimental
comparison still preserves raw residuals when weighting is blocked. A pending or rejected
human review cannot activate weighted likelihood; an `approved` metadata decision is carried
only with an identified time-zone-aware reviewer and reviewed source rights. The machine
checks numerical structure and identity, but cannot certify that the externally authored
method really propagated every applicable physical uncertainty. The CLI says so explicitly.

This is intentionally a static, reference-only bridge. It can support a frozen forward trial
whose externally supplied covariance was calculated for that exact prediction. It **cannot**
support parameter optimization, profile scans or a claim of calibration uncertainty propagation
for arbitrary M1/M2 candidates. Those require a future prediction-dependent provider backed
by measured calibration parameter covariance and a reviewed physical propagation method.
Synthetic-only tests exercise pending/approved review boundaries, one-prediction binding,
stale intake identity, path/file/hash protection, source-rights rejection, PSD validation and
raw-comparison failure retention. No real calibration matrix or invented physical value enters
the repository.

## Consequences

- The future real-data path now has a concrete, source-bound way to attach an externally
  reviewed full covariance to one experimental forward comparison.
- The remaining gap is explicit: collect complete calibration uncertainty/correlations and
  implement reviewed prediction-dependent propagation before any general experimental fit.
