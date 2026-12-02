# ADR-0002: reduced CR topology and collision-rate boundary

- Status: accepted for software topology; physical rate source pending review
- Date: 2026-09-11

## Decision

The first reduced collisional-radiative topology contains one explicit ground reservoir, the four
4s fine-structure levels, and the ten 4p fine-structure levels present in the bound NIST ASD
snapshot. Stable atomic level IDs are used directly as CR state IDs.

Electron-impact excitation, stepwise excitation, superelastic relaxation, effective 4s relaxation,
radiative decay, and future ionization are separate named process groups. Every group has a switch;
the solver records active and disabled process IDs so the same interface supports ablation studies.

The current solver is a closed neutral-argon model with a total-density constraint. An ionization or
other open loss is rejected until an explicit ion/source closure is implemented. Effective 4s wall
or quenching relaxation must therefore return population to the ground reservoir rather than remove
argon silently.

The effective relaxation input is a separate versioned snapshot with one aggregate positive
first-order rate per 4s state. It records its source content hash and applicability envelope. No
default rate is supplied because pressure, gas composition, geometry, diffusion, wall interaction,
and quenching assumptions are device- and condition-dependent. Disabling its process group is the
formal ablation; a rank failure after ablation is retained as a meaningful model failure.

## External data boundary

No collision rate values are defined by the topology. A runnable Ar M2 case requires an external
rate-coefficient snapshot containing contributor identity, retrieval date, source hashes,
Boltzmann-solver identity, EEDF assumptions, and the rate grid.

The Puech Ar complete set is the selected M2a single-source baseline for EEDF and level-resolved
ground-to-4s/4p excitation. The retrieved set contains all four 4s and all ten 4p ground-excitation
processes needed by the topology, but it does not contain 4s-to-4p stepwise excitation. That process
group is consequently disabled by default. NGFSRDW remains a separate sensitivity candidate; it is
not mixed into the baseline.

LXCat states that complete sets are required as Boltzmann-solver input, while its NGFSRDW page
describes level-resolved noble-gas excitation cross sections. The LXCat BOLSIG+ service uses the
two-term approximation and warns that this may be inappropriate for some sets. Therefore the solver,
source set, and approximation are part of result identity rather than an implementation detail.

## References

- [LXCat data-type and complete-set description](https://master.lxcat.net/data/set_type.php)
- [LXCat NGFSRDW process listing](https://nl.lxcat.net/data/set_processes.php)
- [LXCat BOLSIG+ service and approximation note](https://master.lxcat.net/solvers/BOLSIG%2B/index.php)
- [LXCat citation and redistribution guidance](https://us.lxcat.net/instructions/how_reference.php)

## Consequences

- The topology can be reviewed and tested before a contributor dataset is chosen.
- Synthetic rates remain test fixtures only and cannot become research results.
- A real M2 reference artifact cannot be issued until BOLSIG+ rates and the effective 4s relaxation
  assumptions pass provenance, state-mapping, range, and rights review.
- Open-system ionization inference is deliberately deferred rather than hidden in an effective loss.
