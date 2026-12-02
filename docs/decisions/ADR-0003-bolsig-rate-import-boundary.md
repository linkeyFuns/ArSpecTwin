# ADR-0003: BOLSIG+ rate import boundary

- Status: accepted for software workflow; physical run pending
- Date: 2026-09-11

## Decision

ArSpecTwin will not parse an assumed or undocumented native BOLSIG+ output format. External solver
results enter through a narrow UTF-8 CSV interchange table. The first column is reduced electric
field in Td; all remaining headers are stable LXCat process IDs and all rate coefficients use SI
m3/s. The exact required mapping is regenerated from the locally held cross-section and atomic
snapshots, rather than copied into code.

The importer requires exact agreement with all 14 mapped Puech ground-to-4s/4p excitation
processes. It binds cross-section, solver-input, and solver-output SHA-256 hashes into the resulting
snapshot. Any malformed, non-finite, zero, or negative sample is retained in a failure report and
prevents snapshot creation. Interpolation remains log-log and refuses extrapolation.

## Baseline assumptions

The supplied metadata template specifies pure Ar at 300 K and the classical two-term BOLSIG+
approximation. These are explicit general-purpose simulation assumptions, not calibration data or
evidence that a solver run has occurred. The reduced-field grid and rate coefficients must come
from the external run and are intentionally absent from the repository.

## Consequences

- Native BOLSIG+ exports require an explicit conversion step.
- Solver-output format changes cannot silently alter the CR input contract.
- A real M2 reference remains blocked until a human-reviewed external run and an explicit 4s
  relaxation/closure model are available.
