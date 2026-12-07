# M2 local simulation page

[中文](m2_platform.zh.md) · [Forward model and configuration](m2_simulation_demo.en.md)

M2 now supports parameter entry, explicit execution, status, spectrum preview and array downloads in a browser. It invokes the existing D forward command; no replacement physics or legacy M1 learning predictor is used for CR populations.

## Start and operate

From the project root:

```powershell
.\Start-ArSpecTwin-M2-Platform.ps1
```

The launcher uses the prepared `.venv-engineering-20261023`, with no dependency installation or automatic browser launch. Open `http://127.0.0.1:8780/m2/index.zh.html` or `/m2/index.en.html`; language can also be switched in-page. Bind exclusively to loopback. An occupied port fails without taking over another process.

1. Select an existing Te1/2/3/4/5eV node and enter ne, two betas, onset policy and noise seed. ne spans1e15–1e17m^-3; betas span0–1.
2. Supply one to eight positive exposures in seconds, separated by commas, such as `0.02, 0.2`.
3. Click Run. Status progresses queued→running. Submission is disabled during execution and re-enabled afterward.
4. Select a job from this session. Completed jobs show effective parameters, frame peaks/saturation, a figure and downloads. Failed jobs retain an error and expose no successful-result links.

Opening, refreshing, switching language, viewing and downloading never run a forward calculation. Active jobs poll read-only status every1.5s and stop polling on completion. An uncertain submission response is never automatically retried; refresh and inspect the job list first. Closing the launcher ends service while waiting for active calculation to finish; artifacts remain.

![Actual form](../../reports/m2_platform_ui_evidence_20261024_v0.1.0/form.zh.png)

![Completed result preview](../../reports/m2_platform_ui_evidence_20261024_v0.1.0/results.zh.png)

## Data and execution

Each launch creates `reports/m2_platform_session_timestamp_random/`. A job under `m2-simulation/job-id/` contains submitted `config.json`, durable `job.state.json`, original-command `run.log` and complete D outputs in `result/`. The list contains only jobs owned by the current process. Restart does not resume computation or automatically reopen previous jobs; files remain available.

One M2 task runs at a time. The current Python executable starts `workflows.run_m2_simulation_demo` as a child process without shell interpolation. Submitted and resulting configs must match, and manifests/provenance/complete inventories/hashes must verify before downloads. Eleven fixed artifacts are allowlisted; arbitrary file paths are rejected. POST uses local Host/Origin, same-site and session-capability checks, with a16384byte body limit. Archive extension mode also shares the existing write lock and busy/stop rules.

See the [simulation guide](m2_simulation_demo.en.md) for physical domains, the assumed650–1100nm/8192pixel instrument,15states and29branches. Exposures sample the same stationary source. The page claims no experimental calibration or inverse uniqueness.

## Actual verification

In the browser, ne was edited to2e16m^-3 and exposures to0.02/0.2s; language changed before one explicit submission. Completed output was viewed in both languages. Te3eV,beta0.01/0.1,clipped_table,seed20261024:9.263931s,1CR/1full forward/2noisy frames. Mean peaks834.2852/8342.8522counts; ADC846/8348; no saturation. Output: `reports/m2_platform_ui_20261024_v0.1.1/m2-simulation/job-5591806c90634336/result/`.

27related tests cover invalid-input/no-job behavior, single-job busy, retained failure/no retry, config/result identity, tampering/traversal, local origin/capability, stopping and cross-platform POST serialization. Ruff/format, mypy for4new modules and PowerShell syntax pass. Actual11HTTP downloads match saved bytes; browsing/downloads create no tasks. [Evidence](../../reports/m2_platform_ui_evidence_20261024_v0.1.0/verification.json) and [exact commands](../../tasks/engineering_audit_20261023.en.md). Full suite, CI, installation and mobile browser not run.

## Unified archive integration limitation

The [new explicit compatibility entry](m2_archive_compatibility.en.md),
`Start-ArSpecTwin-M2-Unified.ps1`, has been started and checked for home/M2/diagnostic downloads.
It uses an exact historical snapshot and versioned manifest. The limitation below still applies
to the unchanged old `-WithArchive` command.

2026-10-24 update:an exact historicalCLI copy has been retained independently;1307source occurrences/33outputs in two prerequisites checked.F2b remains incomplete;[scoped source-location compatibility draft](m2_archive_compatibility_draft.en.md) awaits approval.Existing checks remain intact.

`Start-ArSpecTwin-M2-Platform.ps1 -WithArchive` attempts to mount M2 on the existing archive hub with extra home navigation; old M1/archive sources and launchers remain intact. Actual startup is blocked by legacy provenance: `m1_joint_diagnostics_20261005_v0.1.0` binds `native_comparison_input` to a historical `src/arspectwin/cli.py`. Expected SHA begins `af35a879`, current SHA `c608a9ad`. That relationship has not yet been proven/migrated, so this mode is not claimed operational.

Default port8780 runs an independent M2 session with its own provenance checks and does not load the M1 archive depending on historical CLI. No legacy validation is disabled or loosened. End-to-end unified integration and versioned binding migration remain future work; this slice does not rewrite old manifests, revert CLI or recompute historical research.
