# Binding a BOLSIG+ rate import to its run request

First create and retain an external-run bundle with `data prepare-bolsig-request`. It freezes
the reduced-field grid, excitation-process column order, atomic and cross-section file identities,
and run metadata. After external execution and CSV conversion, pass both
`--request-bundle <bundle-directory>` and `--topology <topology.yaml>` to the import command.

The importer validates the bundle and requires **every reduced-field value and process column
position** in the interchange CSV to match the request exactly. It also checks metadata, atomic
and LXCat file hashes and the process-to-level mapping. A mismatch blocks snapshot creation;
failed numeric rows retain their existing failure report. No missing row is silently interpolated
or discarded. If the external output rounds field values, the conversion step must verify the
executed conditions and restore the request's exact axis; import does not guess or resample rates.
Rate snapshots and failure reports are written only to new paths; reusing an output path fails
without changing the earlier file.

New snapshots also retain the request content hash and topology file hash for later audit. Older
snapshots lacking these optional fields remain readable, but cannot be assumed to have passed this
request-binding check.

File-bound M2 replay and the experimental M2 forward interface compare the snapshot's topology
file SHA-256 with the loaded topology before calculation. A mismatch is rejected. A snapshot with
a run-request content hash but no topology hash is also rejected. Older snapshots lacking both
binding hashes remain usable for historical or synthetic software checks, but are explicitly
marked `unbound_legacy`; that status does **not** mean the topology was verified. A matching
topology hash yields `matched`. The M2 replay audit records this as
`rate_topology_binding_status`; the experimental M2 context retains it in its input identity and
physical-input review status. Neither status changes the human physical-review decision.

This is request-consistency checking, not a BOLSIG+ execution or a physical review of cross
sections, EEDF assumptions, 4s relaxation, or experimental conditions. The snapshot still records
separate hashes for the retained solver input and returned rate table.
