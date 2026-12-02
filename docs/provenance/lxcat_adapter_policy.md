# LXCat adapter policy

ArSpecTwin does not bundle LXCat cross sections. Users must retrieve an explicitly named
contributor database in an environment where they have the right to use it. Every derived rate
snapshot must record:

- contributor database name;
- retrieval date and raw content SHA-256;
- all contributor and process-level references;
- BOLSIG+ or other solver name, version, input file hash, EEDF assumptions, gas temperature, and
  composition;
- whether redistribution is allowed.

The default for `redistribution_allowed` is false. Generated rates and source cross sections remain
outside release artifacts until a separate rights review approves them.

## BOLSIG+ interchange boundary

The repository does not guess an undocumented native BOLSIG+ output layout. An external run must
be converted to UTF-8 CSV with the exact header
`reduced_field_Td,<stable LXCat process ID>,...`; field values are in Td and rate coefficients are
in m3/s. `arspec data inspect-lxcat-mapping` prints the required process mapping and header from the
locally held, hashed cross-section and atomic snapshots.

`arspec data import-bolsig-table` binds the result to the exact cross-section, solver-input, and
solver-output SHA-256 hashes. Non-numeric, non-finite, zero, negative, or malformed rows are written
to a sibling `*.failures.yaml` file and prevent snapshot creation. Missing and extra process columns
also fail closed. The metadata template at
`configs/models/bolsig_puech_ar_run_metadata_v0.1.0.yaml` records the initial pure-Ar, 300 K
assumption; it is not evidence that a solver run occurred.

This policy follows the [LXCat citation and copyright guidance](https://us.lxcat.net/instructions/how_reference.php),
accessed 2026-09-11.
