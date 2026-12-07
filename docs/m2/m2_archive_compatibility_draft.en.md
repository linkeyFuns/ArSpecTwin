# M2 unified entry: historical CLI provenance compatibility draft

Original draft status2026-10-24:source audit completed;admission awaiting approval;F2b incomplete.
See the subsequent implementation record below for current status.
[中文](m2_archive_compatibility_draft.zh.md).

Subsequent record: the user requested continuation after this draft. F2b-G1 has been implemented
through a separate new entry. The draft is retained as decision history; see the
[implementation guide](m2_archive_compatibility.en.md) for current behavior.

## Findings

A byte-identical copy of the historical CLI was found and retained independently.
Resolving this source issue does not require another spectrum calculation. No scientific replay
or change to runtime admission checks occurred.

| Inventory | Source occurrences | Output occurrences | Result |
|---|---:|---:|---|
| `m1_intake_ridge_20261005_v0.1.0` | 372 | 21 | All sources and outputs match |
| `m1_joint_diagnostics_20261005_v0.1.0` | 935 | 12 | Outputs match; one CLI source drift |

Occurrences include repeated sources across inventories; they are not unique-file counts.
Scope covers two PlatformRegistry prerequisites, not the complete archive service dependency graph.

Historical requirement: `sha256:af35a8796690f141aecad6e31e3a92b04236f22f878c2e79cd20e8accf2e560a`.
Current CLI: `sha256:c608a9addfb12801e038abb13b60ce6873f73a9bd7a313763baf7157f86eeecc`.
The candidate `build/lib/arspectwin/cli.py` exactly matches the historical requirement. A retained
copy in the new evidence directory removes future reliance on the build directory.

The diff adds two imports, an audit command group, and two read-only commands:
`audit protocol-replay` and `audit context-identity`. Old top-level AST statements remain in order.
This is syntax evidence, not behavioral equivalence: command registration and help also change.
The context sidecar's `legacy_relation=not_proven` cannot establish old/new code equivalence.

## Proposed admission rule F2b-G1

This historical source-location rule awaits approval and has not been enabled. The existing
entry that checks original paths retains its current behavior.

1. Only the historical CLI binding identified here may use the retained snapshot. Its bytes must
   match the original required SHA-256. Never replace the historical hash with the current CLI hash.
2. Create a new versioned compatibility manifest binding the original manifest hash, original
   source path/role/required hash, and snapshot path with the identical content hash. Preserve old
   manifests, states, results and launchers.
3. A new unified entry may use the historical source location only when explicitly configured for
   this compatibility version. Independently bind actual current runtime code, configuration and
   compatibility implementation. The snapshot is provenance evidence, not the executable CLI.
4. Reject missing/drifted snapshots, changed original manifests, unregistered substitutions and
   any other source/output drift. Do not skip `check_sources` or globally replace it.
5. Label the page/session as historical saved results with source-location compatibility. This
   does not scientifically revalidate historical results under current code or prove CLI equivalence.

Acceptance: intact original manifests and byte-identical snapshots allow the new entry to read
saved results; tampered snapshots, manifests or outputs and substitutions for other sources fail.
Keep existing M2 origin/capability, busy/stop and download checks. Record any subsequent blocker
without extending this rule automatically to another file.

## Implementation after approval

1. Generate the compatibility manifest in a new directory; test admission and rejection scenarios.
2. Connect a new unified-entry configuration and check remaining service sources. Retain and stop
   on a failure rather than admitting it silently.
3. Start the real service, verify home/M2/history reads and shutdown. Reuse existing M2 results
   for download checks where possible; do not repeat completed scientific calculations.

## Actual validation and deliverables

Working directory: project root; interpreter `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`.

```text
-m ruff format reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py
-m ruff check reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py
reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py
```

Ruff passed. The script audited 1307 source and 33 output occurrences and retained the historical
snapshot and raw diff. A separate Python check rehashed every record and the manifests, snapshot,
script and diff successfully. Constructing the real `PlatformRegistry` still rejects drift with
`source hash mismatch: native_comparison_input`. Calling the audit entry again raises
`FileExistsError` without changing file hashes. This expected rejection is not a successful
unified-platform startup.

- [Full audit](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/audit.json)
- [Audit script](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py)
- [Independent verification](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/verification.json)
- [Historical CLI](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/cli.historical.py)
- [Raw diff](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/cli.diff)

Not run: full pytest suite, unified archive startup/end-to-end, proposed compatibility acceptance
and tamper tests (implementation pending). No science, listeners, commit/push or gate activation.
Self-review: evidence-only writes, no runtime/frozen-artifact edits, no semantic equivalence claim
from syntax evidence. Next recommended model: Sol with high reasoning for scoped compatibility;
do not activate this rule before approval.
