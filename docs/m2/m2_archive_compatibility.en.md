# M2 unified platform: historical source compatibility entry

[中文](m2_archive_compatibility.zh.md) · [Rule and evidence draft](m2_archive_compatibility_draft.en.md)

An additional [parallel-check entry](m2_parallel_source_checks.en.md) retains the same checks.
Some measured endpoints improved;M2catalog did not.The original serial entry remains reproducible.

The user requested continuation after the F2b-G1 draft; this entry implements that scoped rule.
It mounts the M2 parameter page on the original M1/archive platform. The historical CLI source
uses an exact original-SHA snapshot; the executable current CLI and compatibility code are bound
separately. Home/session explicitly state historical saved results with source-location
compatibility, without scientific revalidation of historical results.

## Start

From the project root:

```powershell
.\Start-ArSpecTwin-M2-Unified.ps1
```

Default inventory: `reports/m2_archive_compatibility_20261024_v0.1.0`; each launch creates a new
session. Original archive indexing and source checks may take time; wait for the console URL.
Default hub: `http://127.0.0.1:8770/`, with M1 simulation/prediction services on8771/8772.
Home links to M2, M1, saved diagnostics and history. See the [simulation guide](m2_simulation_demo.en.md)
for physical domains. Only explicit form submission runs a forward calculation; reads do not.

Direct prepared-environment command:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.m2_archive_compatibility serve reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_m2_unified_session
```

The session directory must be new and separate from compatibility/frozen scientific directories.
Occupied ports retain startup failure; existing services are not adopted. Use the existing home
stop control after tasks finish; busy sessions reject stop under existing rules.
The standalone M2 launcher still provides port8780; the old `-WithArchive` entry retains its original checks.

## Provenance and behavior

The compatibility directory contains a historical CLI copy, byte copies of12diagnostic outputs,
the original diagnostic state copy, a derived diagnostic manifest, four entry configurations and
a compatibility manifest. Physical data and output bytes are preserved. The derived diagnostic
manifest changes only the CLI source path for `native_comparison_input`.
The compatibility manifest binds original manifests/outputs/configurations, the retained snapshot,
current CLI and new implementation, with hashes for every derived file.

Verification reconstructs permitted derivatives from original bytes and compares registrations;
even re-signing a derivative cannot admit another source substitution. All compatibility GET/POST
requests verify this provenance set before original routing. Origin/capability, busy and stop rules
remain effective. Missing/drifted data reject requests without automatic repair, hash updates or retries.

```mermaid
flowchart LR
    A[Original manifests and outputs] --> B[Scoped derivative]
    S[Exact original-SHA CLI snapshot] --> B
    C[Separately bound current runtime] --> G[Compatibility admission]
    B --> G
    G --> H[Shared hub]
    H --> M[Explicit M2 simulation]
    H --> D[Read-only historical results]
```

Read-only check; generating another version requires a new directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.m2_archive_compatibility check reports/m2_archive_compatibility_20261024_v0.1.0
```

Code/source changes invalidate an existing inventory. Investigate before creating another version.
This release is scoped to the current workspace and original CLI binding, not a general migration
tool. Other source drift is not automatically accommodated. Archive entries still undergo original
registration checks; blocked entries retain errors. Successful hub startup does not admit every entry.

## Validation records

Exact evidence and commands are recorded in the [engineering plan](../../tasks/engineering_audit_20261023.en.md).
Focused tests cover original preservation, snapshot/manifest/output/other-source/current-CLI drift,
missing snapshots, re-signed extra substitutions and live GET/POST rejection, alongside existing
M2 queue/HTTP gate regressions. Real HTTP/shutdown results and screenshots are in the
[evidence directory](../../reports/m2_unified_platform_evidence_20261024_v0.1.0).
Startup does not resume tasks. Unified-entry verification submits no physical simulation; physical
M2 execution and figure downloads use the previously verified implementation.

Actual2026-10-24 results:23focused tests passed in34.74s;Ruff/format4files,mypy3modules and
PowerShell AST syntax passed. Session `m2_unified_platform_check_20261024_v0.1.0` started three
ports. Browser checks confirmed bilingual home switching,M2 navigation,provenance notice and ready
bilingual forms. Eight page/catalog GETs returned200; an audit script's mistaken `jobs` field
caused a retained failure. A continuation using actual `runs` completed remaining checks.
The historical CSV download is byte-identical; bad origin403 and invalid Te=6eV config409 leave
zero jobs. Independently checked975compatibility source/derived-file bindings.
Of14archive entries,10registered and4remain blocked:two recoveries with `package_implementation`
drift and two old sessions with `native_comparison_input` drift. Compatibility was not expanded.
Measured endpoints took about6–18s; initial browser navigation timed out before loading successfully.
No optimized-response claim. Fullpytest,CI,installation and new physical jobs in this entry were
not run. Launcher syntax was checked; actual startup used the same Python entry directly.
The verification session was then stopped normally:HTTP200,process exit0,state stopped,and all
three ports released.Use the new launcher for another session;screenshots are retained evidence.

![Unified M2 navigation and provenance notice](../../reports/m2_unified_platform_evidence_20261024_v0.1.0/home.m2.zh.png)
![Unified M2 form](../../reports/m2_unified_platform_evidence_20261024_v0.1.0/m2.form.zh.png)
