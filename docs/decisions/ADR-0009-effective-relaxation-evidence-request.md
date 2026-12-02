# ADR-0009: condition-specific effective-relaxation evidence request

- Status: accepted for evidence intake; physical values missing
- Date: 2026-09-14

## Context

The closed reduced-CR system already has one switchable `effective_4s_to_ground` process group and a
strict four-state relaxation snapshot schema. A universal default cannot be supplied because the
aggregate rate depends on pressure, gas temperature and composition, geometry, diffusion/wall
boundary assumptions, and the measurement or derivation method.

## Decision

ArSpecTwin generates a content-hashed, five-file evidence request bound to the exact atomic snapshot
and topology. It lists every 4s-to-ground path, the existing enabled/required process control, its
false-switch ablation, six required condition/evidence fields with explicit units, and acceptable
measured or documented-derivation evidence routes.

The request contains no `rate_s` value and its machine status is
`blocked_missing_external_evidence`. It cannot be loaded as an `EffectiveRelaxationSnapshot` or
used to make the M2 model runnable.

Completion requires a source/derivation artifact with source, version, access date, content hash,
rights, applicability and uncertainty information; exactly one positive first-order rate per 4s
state; the existing topology/source-hash validator; the recorded process ablation; and an identified
human review.

## Consequences

- Missing physical values are visible instead of being replaced by generic constants.
- All four fine-structure states remain explicit; no state may be silently merged or discarded.
- SI conditions and the validity envelope accompany any later rate snapshot.
- The process switch, physical validation path, and ablation path remain linked.
- M2/G2 stays blocked until real condition-specific evidence is supplied and reviewed.
