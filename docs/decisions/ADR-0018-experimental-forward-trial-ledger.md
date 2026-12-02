# ADR-0018: failure-retaining experimental forward trial ledger

- Status: accepted as an in-memory software interface; no experimental objective or fit
- Date: 2026-09-15

## Context

The parameterized M1 and M2 experimental forward evaluators return detailed success or blocked
records for one parameter vector. A future scalar objective, optimizer or manual design scan could
otherwise keep only successful count predictions and silently discard parameter-conversion, source-
drift, CR, instrument or comparison failures. A raw pixel comparison also must not be mistaken for
an evaluated weighted scientific likelihood.

## Decision

`ExperimentalForwardTrialRecorder` binds one M1 or M2 forward context and serializes trial calls.
Each attempt gets a contiguous zero-based index and a read-only copy of numeric input parameters
before evaluation. It retains the complete forward evaluation when available, including physical
parameters and intermediates. Any unexpected input-capture or evaluator exception becomes an
explicit `evaluator_exception` trial rather than disappearing. Returned model/context/measurement
identities are checked before a trial is accepted.

The immutable summary contains every trial in input order, model and measurement identity,
physical-input review labels, fixed model-input hashes, counts by reason, raw comparison counts and
separate weighted-likelihood evaluated/blocked counts. `run_experimental_forward_trials` applies
the same contract to a finite candidate sequence. It does not filter blocked trials, invent a
fallback uncertainty, compute an objective or choose a best parameter vector.

Unit tests exercise M1 success, invalid parameters, post-context source drift, M2 out-of-grid CR
failure, immutable input capture, finite-sequence ordering and unexpected evaluator/input-capture
exceptions. The test-only likelihood's raw comparisons complete while weighted likelihood remains
blocked; no real experimental result is claimed.

## Consequences

- The evaluator and a future optimizer may exchange complete trial records without conflating raw
  forward completion with weighted scientific inference.
- This ledger is in-memory. Durable, non-overwriting result artifacts and an approved scalar
  objective are separate capabilities to implement before real experimental fitting.
- G2 remains blocked until independently reviewed physical inputs, measured calibration,
  uncertainty providers and a frozen evaluation plan exist.
