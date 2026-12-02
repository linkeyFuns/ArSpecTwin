# ADR-0008: solver-neutral BOLSIG+ external-run request

- Status: accepted for handoff preparation; external execution pending
- Date: 2026-09-14

## Context

The project already imports a narrow, documented CSV interchange table, but a reproducible external
run also needs a frozen field grid, ordered process mapping, exact input identities, and explicit
deliverables. No BOLSIG+ executable is available in the current environment, and inventing native
input syntax or rates would be scientifically unsafe.

## Decision

ArSpecTwin writes a five-file solver-neutral request bundle. It includes a content-hashed JSON
request, logarithmic reduced-field grid, exact 14-process mapping, header-only interchange CSV, and
operator instructions. It contains no cross-section arrays, native solver syntax, or rate values.

The initial draft uses 0.1–1000 Td with ten points per decade under the existing pure-Ar, 300 K,
classical two-term metadata. These values are explicitly a broad simulation coverage assumption,
not an experimental prior. They must be reviewed or replaced before a condition-specific run.

External completion requires the unchanged native solver input, unchanged native output, and a
converted SI `m3/s` table. The existing strict importer remains the only path from those deliverables
to a rate snapshot; failed rows remain explicit and block snapshot creation.

## Consequences

- The pre-run numerical design and column order are reproducible and hash-bound.
- Bundle validation detects modification, missing files, or added files.
- Absence of the external solver cannot be confused with successful rate generation.
- The request covers only 14 ground excitations. The 4s-to-4p stepwise switch remains disabled.
- M2/G2 remains blocked until an identified reviewer accepts the source/run and valid external
  outputs are imported.
