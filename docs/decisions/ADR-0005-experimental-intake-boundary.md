# ADR-0005: Non-destructive experimental and calibration intake boundary

- Status: accepted
- Date: 2026-09-14

## Context

Synthetic M1 studies are reproducible, but real-data work is blocked until raw spectra and the
applicable wavelength, ILSF, response, dark, and detector-mask records are present. Accepting ad hoc
CSV files directly into inference would lose provenance, permit silent row loss, and blur machine
validation with scientific review.

## Decision

1. Real OES and calibration files enter through schema `1.0.0` and protocol `EXP-AR-v1.0.0`.
2. Raw files remain read-only and are addressed by paths confined below an explicit data root.
3. Every file records source, version, access date, rights status, exact columns, SI units, and
   SHA-256.
4. Every declared file receives a `verified` or `failed` audit record; failures are not dropped.
5. Machine success produces only `ready_for_human_review`.
6. `approved` requires an identified reviewer, timestamp, all review checks, and resolved rights.
7. Calibration fitting, preprocessing, and inference remain outside this intake capability and
   must write new provenance-bound artifacts.

## Consequences

The repository can safely accept future real exports without inventing any measurements or
calibrations. Experimental inference remains blocked until an actual intake is both machine-valid
and human-approved.
