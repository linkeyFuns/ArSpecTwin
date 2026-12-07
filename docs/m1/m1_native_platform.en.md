# M1 platform: latest frozen-model prediction for saved native jobs

Version: v0.1.0. Date: 2026-10-05. Execution stage:112.

## 1. Capability and overall position

This stage connects the [stage111 native-job bridge](m1_native_job_bridge.en.md) to the local
platform. Select completed simulation jobs, explicitly evaluate latest frozen models, then inspect
SI estimates, range warnings, exclusion reasons and downloads by observation/model. It adds an
operational path, not a physical process or an accuracy improvement.

```mermaid
flowchart TD
    A[Versioned launcher] --> B[Local hub 8770]
    B --> C[Simulation workbench 8771\nNative spectra and new jobs]
    B --> D[Frozen192-observation browser 8772]
    B --> E[Saved-job predictions /native/\nSix stage107 models]
    B --> F[Saved matched-observation physics diagnostics]
    C --> G[Completed jobs for three supported instruments]
    G --> E
    E --> H[Explicit Predict action]
    H --> I[Background stage111 bridge\nFrozen operators and weights]
    I --> J[New result directory\nEstimates / warnings / exclusions / exports]
```

Four entries use three local services. Native-job prediction shares hub port8770 rather than
opening another listener. Historical workbench predictors remain explicitly distinct from the
stage107 models. Neither the192-observation inventory nor independent physical-group counts are
expanded by saving new prediction records.

## 2. Start and use

From the repository root in PowerShell:

```powershell
./Start-ArSpecTwin-Native-Platform.ps1
```

After source admission/model loading, open `http://127.0.0.1:8770/` and choose
“Saved jobs · latest models”, or open `http://127.0.0.1:8770/native/index.en.html`.
No dependency installation, automatic simulation or automatic prediction occurs. Each launch
reserves a new session directory.

Equivalent service entry, requiring an output directory that does not exist:

```powershell
.venv/Scripts/python -X utf8 -m workflows.serve_native_platform `
  configs/platform/ar_i_m1_native_platform_v0.1.0.yaml `
  reports/m1_native_platform_manual_session
```

The old `Start-ArSpecTwin-Platform.ps1` and its frozen implementation remain unchanged. Both
versions use the same three ports; do not run them simultaneously. Occupied ports fail without
takeover, stopping another process or selecting an alternative port.

1. Select a saved job and inspect instrument, sample count and completion status. Catalog browsing
   is candidate screening only; `full_admission:false` means no full prediction admission/execution.
2. Select all six models or one model; click Predict and confirm.
3. Wait for the background run. Queued/running/completed/failed states remain visible; only one
   native prediction batch can be active at a time.
4. Select a result batch, observation and model. Noise-off references retain null estimates and
   exclusions; range warnings and nonphysical estimates are visible and values are not clipped.
5. Download SI CSV, full JSON, observation index, feature NPZ, provenance and bilingual summaries.
6. Return to the hub and stop the owned session. Active simulation or native prediction blocks stop.

Language, job/result selection, refresh and download never evaluate models. Status polling uses
GET only. Reloading does not resume or retry failed execution. An uncertain submission keeps its
original request key: first refresh to recover the saved batch; if necessary explicitly use
“Check / resend original request” with the same key and original job/models. Identical payloads
return the existing batch; a reused key with a different payload is rejected.

## 3. Modules and boundaries

| Component | Purpose |
|---|---|
| m1_native_jobs.py | Candidate catalog, strict requests, background bridge, states, provenance and safe exports |
| m1_native_jobs_assets.py | Bilingual pages, four-entry hub, explicit POST and read-only results/polling |
| m1_native_runtime.py | Versioned three-service startup, request gate, busy checks and owned shutdown |
| serve_native_platform.py | New service entry |
| ar_i_m1_native_job_browser_v0.1.0.yaml | Allowed job roots, bridge configuration and batch limit |

Allowed roots are the three historical instrument workbench job libraries and the unified
platform's sampling4096/resolution2048/narrow8192 job roots. Refresh discovers new completed jobs
without adding them to training. Workbench `requests` metadata directories are not scientific jobs
and are excluded from enumeration; genuinely damaged jobs remain visible as `failed_catalog`.
Failed, unfinished and unsupported-instrument candidates retain disabled states/reasons.

Only exact nominal sampling-4096, resolution-2048 and narrow-8192 configurations/native grids are
supported. The full-range8192 reference backend is incompatible. Stage111 feature definitions,
masks, one-time exposure division, conditional covariance, paired eligibility and SI targets are
unchanged. No interpolation, window tuning, new fitting or native NPZ truth reading is added.

Requests contain catalog keys and frozen model IDs, not arbitrary file paths or target truth.
The UI selects one job per action; the package/HTTP contract accepts up to eight distinct jobs.
Each accepted request gets a new random batch directory:

```text
session/
├── platform.inputs.json / platform.state.json
├── predictions/                 Separate receipts for frozen192-row browser
└── native-predictions/
    ├── browser.inputs.json       UI lineage and allowed roots
    └── runs/<run_id>/
        ├── request.json          Request, source snapshot and idempotency key
        ├── run.state.json        Durable atomically updated state
        └── bridge/               Stage111 features, predictions, receipts and summaries
```

Submission pins job state/input manifests; full physical lineage is checked by bridge admission.
Result viewing/export rechecks sources, request, bridge manifest and output hashes. Drift clears
cached UI values. Aborts preserve accepted prefixes and reasons; unverified partial results are
marked unverified and do not expose complete-artifact downloads.

HTTP binds only127.0.0.1 and checks Host/Origin/same-origin metadata. Prediction POST also requires
a session capability and bounded JSON. Downloads require a registered run ID and whitelisted
filename; path traversal is rejected. Offline assets, CSP and text-node rendering are retained.
Shutdown closes only owned services/executor, deletes no jobs and never force-kills a process.

## 4. Checks and actual evidence

Final scoped checks passed42 Python tests in10.57s:11 new job-UI/platform contracts,20 stage111
bridge contracts and11 historical platform contracts. Seven frontend tests passed:four new UI and
three existing navigation tests. Ruff checked six files and strict Mypy four sources. Service CLI
help and launcher syntax were checked; the official launcher was not separately executed and the
full repository suite was not run.

Tests preceded implementation. Contracts cover read-only browsing, idempotency, busy exclusion,
failure retention, source/output drift, download whitelist, origin/capability, bounded requests
and owned shutdown. Frontend fixtures cover zero automatic POST, signed warned values, null
exclusions, stale-result clearing and read-only recovery from lost submission responses.

Initial UI inspection found that `requests` metadata directories appeared as failed jobs. That
zero-prediction session was stopped and its output/failed guard receipt retained. A catalog-filter
test was added before the correction. The initial inspection is not reported as a passed full run.

A second UI session stopped at the JavaScript confirmation: dialog/state controls timed out and
a keyboard fallback was rejected for uncertain submission risk. That rejection was not bypassed.
Zero accepted requests were established, the owned server was retired, and a new capability session
was used for one explicit test of the same HTTP endpoint. Both interrupted receipts remain.
Actual mouse confirmation/stop-button acceptance is not verified. Language-button behavior is
fixture-tested; actual Chinese/English pages were inspected through their respective URLs.

Final batch `19e33a243ca74b52ab2f45fcca819bb4` processed four existing4096-pixel observations:
two noisy eligible and two noise-off. Four projections,12 evaluations,24 observation/model records
and144 SI parameter records remain. Two identical-key HTTP submissions created one batch. All
parameters and states exactly match the saved stage111 results without replaying reference models
or reading target truth. All12 evaluated results in this batch had no range warnings; warning
rendering is fixture-tested, not falsely borrowed from the earlier batch's10 warned results.

Final live guard passed:1008 source bindings;20 scientific aliases including cached backend;
startup/browsing zero predictions, interaction12 evaluations and five observable NPZ field reads.
Forbidden scientific calls, truth/expectation/alternate-geometry reads and legacy loads were zero,
as were new forward propagation, training and inverse fitting. All three owned listener threads
closed; process exit0 without force kill.377.422s includes UI work and is not a throughput benchmark.

The top polling notice can lag after completion; use the durable batch state/counts. Refresh/reload
updates the notice. This known display limitation is retained, not reported as fully verified UI.

![Actual English result page](../../reports/m1_native_platform_evidence_20261005_v0.1.0/results.en.jpg)

Final evidence:
[Guard receipt](../../reports/m1_native_platform_evidence_20261005_v0.1.0/execution-receipt.json),
[Software checks](../../reports/m1_native_platform_evidence_20261005_v0.1.0/software-checks.json),
[Live HTTP submission/download](../../reports/m1_native_platform_evidence_20261005_v0.1.0/live-api-verification.json),
[UI verification](../../reports/m1_native_platform_evidence_20261005_v0.1.0/ui-verification.json).
Numerical results refer to saved receipts; this is not a new blind accuracy/physical-validation test.

Excitation temperature is not electron temperature; the legacy column-density unit is m⁻².
Conditional feature covariance is not a parameter posterior. Atomic review/license gates,
simulation-development eligibility and historical audit limitations remain unchanged.

## 5. Next

The saved-job/latest-model path is now a UI capability. Next priority is adapting the same native
job observations to the existing label-free physical-recovery task interface, giving one new job
both learning and physical-result entries. Execution remains separately explicit, observation
identity must match exactly, and neither automatic training nor a fused “trusted answer” is implied.
