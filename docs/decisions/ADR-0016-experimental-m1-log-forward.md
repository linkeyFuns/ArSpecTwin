# ADR-0016: parameterized experimental M1 forward evaluation

- Status: accepted as a software interface; no experimental M1 recovery claim
- Date: 2026-09-15

## Context

The calibrated prediction adapter accepts an intrinsic M1 or M2 spectrum, but an inverse workflow
needs an explicit mapping from positive model parameters to a detector-pixel prediction. A naive
callable returning only a count vector would lose fixed atomic/line-selection identities and
silently drop numerical failures during repeated optimization calls.

## Decision

`build_experimental_m1_forward_context` takes a loaded atomic snapshot, a versioned line-selection
file, one experimental likelihood context and an explicit SI source grid. It verifies actual file
hashes, resolves selected transitions against that atomic snapshot, checks wavelength medium and
source-grid calibration coverage, and freezes the matched transitions and fixed input identities.
The selection review status is retained without upgrading a provisional selection to an approval.

`make_experimental_m1_log_evaluator` accepts the ordered natural-log vector
`(ln_excitation_temperature_eV, ln_total_upper_column_density_m2,
ln_intrinsic_gaussian_sigma_m)`. Excitation temperature is an effective upper-state population
parameter, never electron temperature. The evaluator checks conversion, shape, finiteness,
exponential overflow/underflow and fresh source-file hashes before each prediction. It then calls
the package's M1 intrinsic spectrum, deterministic calibrated detector prediction, and exact
experimental comparison APIs.

Every call returns an `ExperimentalM1ForwardEvaluation` with either `evaluated` or `blocked`
status. Failures have reason codes for parameter, source identity, intrinsic spectrum, instrument
prediction and comparison stages. Intermediate prediction and comparison objects are retained when
available. The physical test verifies that pre-digitization dark-corrected expected counts scale
linearly with upper-level column density for fixed excitation temperature and line widths.

## Consequences

- M1 software can be exercised end-to-end without entering real experimental values into the repo.
- This evaluator is not an optimizer and does not return an experimental parameter estimate.
- Weighted experimental likelihood remains blocked when count variance or reviewed complete
  calibration covariance is missing. A later objective/fitter must also gate on human-reviewed
  physical input and preserve every attempted evaluation, not merely successful values.
- M2 parameterization is addressed separately in ADR-0017; it still requires reviewed topology,
  rates and closure inputs, and no placeholder reduced-CR snapshot is created.
