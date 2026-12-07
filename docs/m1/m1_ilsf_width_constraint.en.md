# M1 independent ILSF-width constraint interface

The present M1 line model cannot estimate intrinsic Gaussian width and Gaussian ILSF width independently from the same line shapes alone. A new `require_independent_ilsf_width_constraint(...)` gate prevents later code from treating an unconstrained two-width fit as a valid result. It checks whether a **separately sourced future calibration input is admissible**. No calibration value is supplied here, and no two-width inversion is run in this step.

## Input contract

Callers must provide both an external source file and a YAML snapshot. The snapshot requires:

- `source_name`, `source_version`, `access_date`, the source-file `source_sha256`, and the snapshot file's own hash. The loader checks the source bytes against the stated digest.
- `review_status: approved`, a reviewer, timezone-aware review time, and `license_status: reviewed`. Pending or rejected inputs are inadmissible.
- The instrument `instrument_model_id`, wavelength medium, and calibrated `wavelength_min_m`/`wavelength_max_m`. Every fitted line must be covered and match the intended instrument model.
- SI `ilsf_fwhm_m` and positive `standard_uncertainty_m`, plus a measurement method, applicability statement, and `independent_of_oes_fit: true`. The current contract supports only a constant, purely Gaussian ILSF.

Missing or inconsistent fields are rejected; with no snapshot/source file, the gate raises `IlsfWidthNotIdentifiableError`. This is not an automated scientific review of the calibration method: a hash establishes which file was used, while numerical validity and applicability still require human review. The generic spectrometer's assumed 0.10 nm width must not be relabeled as external calibration.

Command-line check:

```powershell
.venv\Scripts\arspec instrument validate-ilsf-width-constraint <snapshot.yaml> <original-source-file> <instrument-config.yaml> <fit-line-wavelength-nm> [more-wavelengths-nm...]
```

The implementation is `src/arspectwin/infer/ilsf_width_constraint.py`. It is an **admission interface** only: calibration uncertainty has not yet been included in a MAP objective, and no experimental or synthetic two-width estimates are produced. Literals in unit tests are explicitly marked synthetic contract fixtures, not project calibration data or release results.

Next, implement and ablate a constrained two-width numerical path, recording fixed ILSF, independently constrained ILSF, and intentionally missing-constraint states separately. The third must remain “not independently identifiable” rather than silently report precision.
