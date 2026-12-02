# ADR-0017: parameterized experimental M2 forward evaluation

- Status: accepted as a software interface; G2 and experimental M2 inference remain blocked
- Date: 2026-09-15

## Context

The existing reduced-CR solver, optically thin CR spectrum, calibrated detector prediction and
experimental comparison are separate APIs. A future experimental workflow needs a traceable
parameter-to-pixel bridge without inventing rates, relaxation constants or measured calibration.
Returning only counts would also discard source drift, failed solver attempts and process ablations.

## Decision

`build_experimental_m2_forward_context` binds a loaded atomic snapshot and topology, a versioned
rate-snapshot file, a line-selection file, an experimental likelihood context, an explicit SI source
grid and fixed intrinsic Lorentz width. An optional provenance-bound effective-relaxation snapshot
and named boolean process overrides are supported. The builder validates the topology's exact
atomic-file hash, current source hashes, selected 4p states, wavelength medium, grid/calibration
coverage, relaxation topology coverage and switch names. The rate-snapshot file hash, contributor,
retrieval date, cross-section hash and solver input/output identities are retained in the prediction.
Source review labels are reported but never promoted to approval; the rate snapshot requires an
independent external-data and rights review before scientific use.

`make_experimental_m2_log_evaluator` accepts the ordered natural-log vector
`(ln_reduced_field_Td, ln_electron_density_m3, ln_total_argon_density_m3,
ln_line_of_sight_m, ln_intrinsic_gaussian_sigma_m)`. It verifies shape, finiteness, positive
exponentiated values and fresh physical-input hashes on every call. The existing reduced-CR solver
is the CPU reference, followed by optically thin selected-line synthesis, deterministic calibrated
detector prediction and exact experimental comparison. Each result is `evaluated` or `blocked`,
with reason codes and all available intermediate CR, spectrum, prediction and comparison objects.
An `evaluated` status means only that the numerical forward comparison completed; a weighted
scientific likelihood may independently remain blocked.

Synthetic test-only physical data check CR density conservation through the existing solver,
line-radiance proportionality to line-of-sight length at fixed populations, and a named stepwise
excitation ablation that changes the 4p line radiance and appears in `disabled_process_ids`. An
optional effective 4s-to-ground relaxation snapshot is also switched on/off in a physical line-
radiance ablation test. Out-of-grid reduced field, invalid parameters and source-file drift retain
blocked records.

## Consequences

- M2 software accepts future externally supplied experimental inputs through existing contracts.
- No optimization, electron-temperature estimate, G2 pass, or real experimental parameter claim is
  produced by this interface.
- An actual fitter still needs approved atomic/topology/rate/relaxation inputs, calibration and
  variance/covariance evidence, a frozen experimental evaluation plan, and retention of every trial.
