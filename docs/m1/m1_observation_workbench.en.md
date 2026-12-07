# Native observation recovery workbench

Updated: 2026-10-04. Concise execution-log step 91.

[中文版](m1_observation_workbench.zh.md) · [Underlying task interface](m1_observation_task.en.md) · [Legacy read-only result browser](m1_native_recovery_browser.en.md)

## 1. Deliverable

A separate local page connects packet registration, frozen submission, background execution,
state inspection and new-task results. Legacy simulation/viewer services and physical kernels remain
unchanged; the CLI task interface remains independently usable. Targets are neither read nor scored by this page.

The page retains the dark-blue header, white sections, blue joint fit and purple fixed-shape fit:

1. Register/freeze: select configured packets/presets and inspect declared SI bounds and starts.
2. Execute/state: explicitly run once; inspect phases, CPU/optimizer counts, duration and checkpoints.
3. Observation-space results: select retained slots, view native spectra, standardized residuals,
   parameters, boundary/disagreement flags, start logs and original artifact downloads.

```mermaid
flowchart LR
  A[Allowlisted observation packet] --> B[Register identity / no input writes]
  C[Declared SI request preset] --> D[Freeze submission / no computation]
  B --> D
  D --> E[New task / observation and request snapshots]
  E --> F[Explicit run once]
  F --> G[Exclusive shared-workspace lease]
  G --> H[Existing CPU admission and recovery API]
  H --> I[Atomic checkpoints / all-slot results]
  I --> J[State / native plots / SI downloads]
  K[Existing completed tasks] -->|Read-only| J
```

## 2. Launch and operation

Chinese: <http://127.0.0.1:8772/index.zh.html>; English: <http://127.0.0.1:8772/index.en.html>.
The independent service is not added to the frozen `Start-ArSpecTwin.ps1` launcher.

From the project directory:

```powershell
.venv/Scripts/python -m workflows.serve_observation_workbench serve configs/infer/ar_i_m1_observation_workbench_v0.1.0.yaml
```

Read-only configuration/source/task inspection, without registration, submission or execution:

```powershell
.venv/Scripts/python -m workflows.serve_observation_workbench check configs/infer/ar_i_m1_observation_workbench_v0.1.0.yaml
```

The packet is exported through the existing interface. This example has already executed;
its output cannot be overwritten or exported in place again:

```powershell
.venv/Scripts/python -m workflows.run_observation_task export configs/infer/ar_i_m1_observation_packet_resolution79_v0.1.0.yaml reports/m1_observation_packet_resolution79_20261004_v0.1.0
```

Select packet → register → inspect preset → freeze submission → inspect zero-computation state → run once.
Submission and execution are separate actions, distinguishing saved inputs from calculation.
During execution, the page attempts state refresh every 3 s, never rerunning the task.
A brief checkpoint transition can return 409. Counts are cumulative saved-checkpoint values, not live counters;
a zero CPU count during basis construction does not mean no background calculation.
After a timeout or browser warning, inspect the task list before repeating a submission.

## 3. Inputs and provenance

The [platform configuration](../../configs/infer/ar_i_m1_observation_workbench_v0.1.0.yaml) controls packets,
request presets, read-only tasks, port, workspace and capacity. Initial allowlists contain 2048-pixel
observations 79/17 and the existing declared-support preset. Completed task 17 is a read-only reference.
This is a configuration scope, not a hardcoded one-observation restriction: the underlying packet/results
APIs preserve every observation/arm slot.

- The browser submits aliases only, not paths, output roots, targets or new starts.
- Existing native-grid/medium, bad-pixel and linear-detector checks remain; no interpolation matches instruments.
- Source data, presets, instrument/atomic configurations, implementations and static assets are hash-checked;
  changes stop operations with 409.
- Each submission creates a random task ID and new request/task snapshots, never overwriting old artifacts.
- Registration retains packet identity/hashes, not targets, old predictions or CPU expected observation spectra.
- Current packets are `simulation_development`; no experimental upload/calibration adapter is added here.

Existing physical provenance retains source, version, access date and content hash. No new third-party physical data are introduced.

## 4. States, concurrency and failures

An exclusively created `runner.lease.json` allows one worker per shared workspace.
`events/<task ID>.started.json` survives restarts, preventing automatic reruns.
Completion removes only the current worker's ephemeral lease; tasks, observations and logs remain.
An interrupted process leaves its lease intact; the service does not infer safe recomputation from timestamps.

Scientific task state and platform runner error are separate. Scientific state comes from `job.state.json`.
If the thread fails before a terminal scientific checkpoint, type, message and timestamp are saved in
`events/<task ID>.error.json`. An old submitted state then does not imply no execution attempt;
inspect the execution marker and error together. There are no cancel, resume, delete or overwrite APIs.
Interrupted work needs a new request/output rather than an in-place retry.

Blocked inputs, invalid σ, denied backends, sample failures and boundary limitations remain.
Results load only after terminal checkpoints. Saved partial results of failed tasks can be viewed;
missing predictions remain absent rather than zero-filled. Unavailable/damaged directories are explicitly
listed as unavailable snapshots, not silently removed. Default capacity is 32 new tasks;
reaching it rejects submissions without automatically cleaning directories.

## 5. Plots, parameters and downloads

Step plots follow native pixel edges, with declared fitting-range, full-native and 750–753 nm views.
Grey marks outside the fit mask. Rate display divides counts by valid exposure once;
invalid exposure never produces a fabricated rate.

Standardized residuals are `(prediction−observation)/σ`, only on fitting-mask pixels with finite
observations/predictions and positive finite σ. The API returns their squared sum alongside saved χ².
Missing estimates have missing objectives, not zero residuals. Displaying residuals neither fits nor propagates CPU spectra.

SI tables show declared bounds, the best start's active bounds and fixed-shape tags.
Excitation temperature is not electron temperature; effective upper-level column is not electron density;
intrinsic Gaussian σ is not FWHM. The fixed arm's last two entries are declared constants.
Consistent starts, convergence or lower χ² do not establish accuracy or identifiability.

Downloads expose only allowlisted saved artifacts: SI CSV, NPZ, admission/result manifests, task state,
input snapshots, fit figure and bilingual task reports. Arbitrary source paths cannot be downloaded.
The SI CSV retains all arm/observation states and parameter fields.

## 6. Local service boundary

Only `127.0.0.1` is bound; exact Host, same-origin Origin and page capability protect writes, limited to 4096 bytes.
Single JSON content type and explicit length are required. Duplicate keys, nonfinite JSON,
path escapes and non-allowlisted routes are rejected. Restricted CSP excludes remote scripts and framing.
There are no deletion, arbitrary upload or remote-deployment routes. A local capability is not multi-user
account authentication; this research tool is not an internet production deployment.

| API | Method | Function |
|---|---|---|
| `/api/meta` | GET | Allowlists, presets, registration and service identity |
| `/api/register` | POST | Register a configured packet alias |
| `/api/tasks` | GET / POST | List tasks / freeze a new task |
| `/api/tasks/<ID>` | GET | State, counts, execution marker and runner error |
| `/api/tasks/<ID>/run` | POST | Explicitly execute a new task once |
| `/api/tasks/<ID>/results` | GET | Terminal records, parameters and all slots |
| `/api/tasks/<ID>/observations/<index>` | GET | Native counts, paired predictions and residuals |
| `/downloads/<ID>/<allowlisted filename>` | GET | Download saved artifacts |

## 7. Construction and verification scope

Implementation: [platform service](../../src/arspectwin/infer/m1_observation_workbench.py),
[separate launcher](../../workflows/serve_observation_workbench.py),
[HTML](../../src/arspectwin/datasets/templates/m1_dataset_browser.observation.html),
[JavaScript](../../src/arspectwin/datasets/templates/m1_dataset_browser.observation.js),
[CSS](../../src/arspectwin/datasets/templates/m1_dataset_browser.observation.css).
Assets match the existing package-data naming rule; frozen packaging configuration is not changed.

Eight new platform tests plus ten task-interface regressions passed: 18 distinct targeted tests.
They cover calculation-free registration/submission, retained failures, residual objectives, original downloads,
persistent run-once behavior, cross-instance exclusivity, runner errors, old-result read-only access,
workspace isolation, capacity, source drift and HTTP safety constraints.
Fixtures reuse the explicitly nonphysical polynomial mapping, not invented atomic/calibration/experimental data.
Scoped Python Ruff/strict Mypy and JavaScript syntax checks passed. No whole-repository, release-wheel,
internet-security or diagnostic-accuracy acceptance is claimed.
The [frontend state test](../../tests/test_m1_observation_workbench_frontend.cjs) also passed:
recovered checkpoint warnings clear, list labels follow state, and genuine operation errors remain visible.

## 8. Actual page execution and results

The Chinese page registered observation 79, froze submission and explicitly ran once.
At submission, state was submitted with zero CPU propagations, optimizer attempts and new noise draws;
only afterwards was the worker started. Task ID is `web-bc8bddb93c9b72ae181c`, from the existing
validation split, without rerunning observation 17.

Execution took 294.689 s. Input has 2048 pixels, with 683 fitted in 650–950 nm;
exposure is 0.07326834 s (full precision retained in the observation NPZ).
Ten new CPU propagations comprise four basis corners and six declared probes. All six checks passed:
maximum signal relative L2 1.31707e-5 and active maximum relative difference 1.48753e-4,
below inherited 1e-3/7e-3 gates. Six optimizer attempts started after admission was frozen; no new noise draws.

| Arm | Successful starts | Data χ² | Excitation-temperature estimate / K | Quality |
|---|---:|---:|---:|---|
| Joint six parameters | 3 / 3 | 686.4045994624612 | 17605.8513 | Converged; no active bounds or excessive start disagreement |
| Fixed shapes / four parameters | 3 / 3 | 749.7044674233898 | 17104.5515 | Converged; no active bounds or excessive start disagreement |

These are observation-space fits, without target-error scoring. The joint arm has lower χ² and more
free parameters; this single result establishes neither better parameter accuracy nor reliable temperature diagnosis.
The old observation-17 task retains its original upper-bound limitations in both arms.

![New-task results on the English page](../../reports/m1_observation_workbench_evidence_20261004_v0.1.0/completed.en.png)

Actual page checks cover Chinese/English, fitting/full range, counts/rates, quality tables, SI fixed/boundary
tags, state history, start logs and CSV download. No console error was observed.
A transient checkpoint warning persisted after recovery; only frontend handling was corrected and this service
restarted. The new task and its 199 bound sources remain unchanged; no fit was repeated.
The browser-downloaded SI CSV is byte-identical to the saved file; download waiting is not part of recovery duration.

A read-only audit of both tasks found zero maximum absolute difference across four displayed/saved residual
objectives, and 28 byte-identical HTTP artifact downloads. Inputs, edges, masks and predictions agree itemwise.
The new task passed read-only replay with CPU propagation and optimizer calls explicitly forbidden.
The old task's 198 sources, the original study's 244 sources and the legacy browser's 271-file identity remain unchanged.
Final service identity is `sha256:28542dc35923f4347acfd83a1817d2bcbb71643d4431b583cbfda239bb362864`,
pinning 223 files. New result-manifest hash: `sha256:75e7786025e1c9d386287eed8203630f431d2e38a09116173f6e3616be9624b1`.

Evidence: [HTTP array/download audit](../../reports/m1_observation_workbench_evidence_20261004_v0.1.0/platform-integrity-audit.json),
[zero-computation submission screenshot](../../reports/m1_observation_workbench_evidence_20261004_v0.1.0/submitted.zh.png),
[English task result](../../reports/m1_observation_workbench_20261004_v0.1.0/jobs/web-bc8bddb93c9b72ae181c/task-result.en.md),
[SI CSV](../../reports/m1_observation_workbench_20261004_v0.1.0/jobs/web-bc8bddb93c9b72ae181c/fit-results-SI.csv).

## 9. Overall progress and next step

The simulation → native data → recovery studies → result browsing chain remains intact;
the independent observation task is now connected to page operation.
Next add multi-instrument packets and matching presets so the existing 4096-pixel and narrow-band 8192-pixel
models share this registration/freeze/run/result flow, without changing fitted support or iteratively tuning viewed observations.
