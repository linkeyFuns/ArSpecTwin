# ADR-0020: durable experimental forward trial artifacts

- Status: accepted as a software-integrity artifact; no approved experimental fit
- Date: 2026-09-15

## Context

The M1/M2 forward trial recorder holds every attempt in memory. Real-data analysis needs a
non-overwriting handoff that does not drop invalid vectors, source drift, CR failures or unexpected
exceptions and does not reduce a raw pixel comparison to a falsely authorized likelihood score.

## Decision

`write_experimental_forward_trial_artifact` serializes an entire
`ExperimentalForwardTrialSummary` to a JSON trial file and a separate hash-binding manifest. Every
trial retains its index, status, reason, input vector shape and values, available physical
parameters, prediction identity, pixel prediction/residuals, weighted-likelihood status, and M2
population/process/line diagnostics. Nonfinite failed input values use explicit string tokens
(`nan`, `inf`, `-inf`) rather than nonstandard JSON numbers. The artifact also records atomic
source/version/date/hash/rights metadata, observation/calibration file identities, and available
rate/relaxation source provenance without copying restricted cross-section arrays. JSON conversion
is checked before creating the output directory, and existing directories are never overwritten.

`validate_experimental_forward_trial_artifact` verifies the file hash, frozen context/model/
measurement identity, contiguous attempts, status/reason counts, raw versus weighted comparison
alignment and finite pixel-vector shapes. The CLI command `experiment validate-forward-trials`
reports static integrity only, never a scientific approval or best parameter estimate.

Synthetic test-only trials cover a completed M1 comparison, a nonfinite invalid input, post-
context source drift, an M2 reduced-CR stepwise-process ablation, non-overwrite refusal and file-
hash damage. No experimental data, calibration values or rate coefficients enter the release.

## Consequences

- Future real-data orchestration can persist all forward attempts and independently inspect them.
- An approved scalar objective, optimizer integration, full calibration uncertainty and G2
  evaluation are separate capabilities. A statically valid file does not establish physical truth.
