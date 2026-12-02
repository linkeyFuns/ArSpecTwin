# ADR-0004: batch artifact and failure contract

- Status: accepted for software workflow
- Date: 2026-09-11

## Decision

Batch simulation uses deterministic Sobol or Latin-hypercube designs and a separately recorded
stochastic seed. Each design row receives a stable child seed. Repeating the same configuration
must reproduce parameter arrays, output arrays, sample records, and the canonical content hash.

Every row is retained with one of three statuses: `success`, `qc_failed`, or `model_failed`.
Model failures preserve the parameter row, child seed, exception type, and message; their output is
a NaN row. QC failures preserve the computed output and all flags. Downstream code must select rows
by explicit status and may not silently delete failures.

Each artifact consists of an NPZ array file, a complete JSON sample manifest, and a Markdown
`DATA_CARD`. Writers refuse to overwrite any existing member. The canonical content hash is based
on normalized metadata and raw array content rather than archive timestamps.

## Dataset tiers

Configuration validation enforces the planned sizes: tiny 10–50, debug 100–500, benchmark
2,000–5,000, full 10,000–100,000, and audit 1–100,000. Sobol sample counts must also be powers of
two. Parameter units and input identities are mandatory.

## Boundary

The included tiny artifact exercises only a synthetic domain-limited mathematical function. It is
not an Ar plasma dataset and cannot be used as physical validation. Physical M2 batch generation
remains gated on reviewed BOLSIG+ and effective 4s-relaxation snapshots.
