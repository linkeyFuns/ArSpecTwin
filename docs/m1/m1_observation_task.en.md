# Truth-free native observation recovery task interface

Updated: 2026-10-04. Execution-log step 90.

[中文版](m1_observation_task.zh.md) · [Physical recovery kernel](m1_native_recovery.en.md) · [Existing result browser](m1_native_recovery_browser.en.md)

## 1. Purpose and scope

Separate a truth-labeled development-study script from a task that recovers parameters from observations alone.
Inputs are native counts, stored standard deviations, masks, exposure and instrument/physical configuration.
There are no simulated targets, old estimates or regression predictions. Starts come from declared bounds;
targets belong in an independent evaluation layer, and this task does not calculate target-parameter errors.

The implementation reuses the SI forward facade, full CPU instrument chain, bounded masked WLS, multistart and fixed-shape ablation.
No atomic process or old physical kernel changes. The new capability is the packet contract, frozen submission,
run-once execution, state inspection, failure preservation and read-only replay.
The current file adapter registers development simulations/software fixtures; it does not bypass experimental intake,
preprocessing or calibration review. A truth-independent algorithm is distinct from an approved experimental file adapter.

## 2. Separation of layers

```mermaid
flowchart LR
  A[Saved simulated observations] --> B[Observation-only adapter]
  C[Later reviewed observation adapter] -. Same array contract .-> B
  B --> D[Truth-free observation packet]
  E[Instrument / atomic configuration / bounds] --> F[Submit and freeze task]
  D --> F
  F --> G[Full-CPU admission at declared probes]
  G -->|Admitted| H[Masked bounded WLS / two arms]
  G -->|Denied| I[All slots retained with blocking status]
  H --> J[Parameters / curves / residuals / start logs]
  K[Targets and parameter-error evaluation] -. Independent, not fit input .-> J
```

Primary files:

- [m1_observation_inputs.py](../../src/arspectwin/infer/m1_observation_inputs.py): packet contract, provenance, native alignment and frozen-source adapter.
- [m1_observation_task.py](../../src/arspectwin/infer/m1_observation_task.py): request, state, CPU admission, once-only execution and replay.
- [run_observation_task.py](../../workflows/run_observation_task.py): `export / submit / run / status / validate` commands.
- [Interface tests](../../tests/test_m1_observation_task.py): software fixtures, not physical accuracy evidence.

Old launchers, the read-only result page and frozen studies remain unchanged. This step exposes Python/CLI tasks;
it does not add an online-fitting button to the old page.

## 3. Six observation arrays

Each packet contains `observations.npz` and `observations.manifest.json`. For N observations and P native pixels,
only these six arrays are accepted:

| Field | Shape/type | Meaning |
|---|---|---|
| `pixel_centers_m` | P, float64 | Native centers in m |
| `pixel_edges_m` | P+1, float64 | Strictly increasing native edges in m |
| `observed_counts` | N×P, float64 | Unresampled raw observed counts |
| `sigma_counts` | N×P, float64 | Provided conditional standard deviations, counts |
| `usable_mask` | N×P, bool | Explicit caller-provided usable pixels |
| `exposure_s` | N, float64 | Exposure per observation, s |

`targets_SI`, `cpu_expected_counts`, `estimated_parameters_SI` and other extra arrays are rejected.
Centers must exactly equal adjacent-edge midpoints. Edges, centers and air/vacuum medium must exactly match the loaded instrument.
No center interpolation, inferred calibration or substituted instrument grid. Instrument-declared bad pixels must be explicitly masked.
The current fast chain requires a linear detector assumption.

Structural misalignment is rejected before submission. Nonfinite/negative counts, invalid σ/exposure and blocked records remain intact.
Invalid values inside fitting support produce per-arm failures; explicitly masked/out-of-domain values do not contribute.
The inherited kernel rejects negative active counts; it retains `sample_failed` rather than clipping or shrinking masks.
Dark-subtracted signed data therefore cannot be silently treated as this version's raw-count contract.

The manifest retains IDs, ready/blocked states, upstream status/errors, original global/profile/split identities,
medium, array hash and absolute source paths/hashes. Loaded arrays are non-writable; blocked slots remain present.
The frozen-source exporter accesses only observation arrays and indices, not target/CPU expected observation/prediction arrays.
The source archive may contain those fields: its hash preserves spectral lineage without giving their values to the optimizer.

## 4. Request, starts and CPU admission

The [actual request](../../configs/infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml) separately declares the observation directory,
instrument, atomic snapshot, line selection, numerical source-grid configuration, fitting band, six SI bounds,
start fractions, arm switches, fixed shapes, start-disagreement tolerance and minimum fitting pixels.
There are no truth or arbitrary initial-estimate fields; strict validation rejects extras.

Four positive coordinates use log-bound interpolation, while the two signed shapes interpolate linearly. At fraction f:

\[
\theta_j^{(f)}=\exp\!\left[(1-f)\log L_j+f\log U_j\right],\quad j=1,\ldots,4,
\]

\[
\theta_j^{(f)}=(1-f)L_j+fU_j,\quad j=5,6.
\]

This run retains `[0.25,0.5,0.75]` and the previous shared-design support, without tuning on the new result.
The joint arm recovers six coordinates; the fixed-shape arm recovers four and fixes the last two to 0 and 0.05.
Public temperature and its optimizer log coordinate are based on K; only the legacy atomic API boundary converts to eV.
This is excitation, not electron temperature, and intrinsic width is Gaussian σ, not FWHM.

CPU checks do not use the observation's target parameters. Probes are the declared starts and their fixed-shape variants.
Every valid exposure among ready input rows is checked, preserving CPU/fast counts and individual errors.
Four unit-continuum basis corners are built first. The inherited gates are signal relative L2 ≤ 1e-3 and active maximum relative difference ≤ 7e-3.
Common dark counts are removed from both sides before comparison.

Admission is saved before any optimizer call. One failed/over-tolerance probe denies the task backend, retaining every slot.
Finite probes do not certify the continuous domain or identifiability. CPU counting distinguishes completed four-corner construction
from attempted full-chain probes; an exceptional build with unknown partial count is explicitly marked incomplete, not zero.

## 5. States and preservation

```mermaid
stateDiagram-v2
  [*] --> submitted: Freeze, no calculation
  submitted --> running: Exclusive runner claim
  running --> completed: Every arm slot has an estimate
  running --> completed_with_failures: Blocked/failed slots remain
  running --> failed: Task/source error
  completed --> [*]
  completed_with_failures --> [*]
  failed --> [*]
```

“completed” means execution ended with an estimate for every arm slot, not correct parameters.
Boundary and start-disagreement flags remain independent; boundary solutions are not removed to improve summaries.

- `submit` freezes observations, request and identities without propagation or fitting.
- `run` creates an exclusive claim and executes once; completed, failed or interrupted directories are not retried in place.
- Source blocks, denied backends, invalid exposure, insufficient pixels and sample/optimizer failures retain explicit states.
- Each arm/observation checkpoint saves records, SI parameters, full native predictions, attempts and state.
- Task-level errors mark unfinished slots `task_failed`; finished fits and partial artifacts survive.
- Output directories must be new and separate from observation/frozen-source roots. Changed sources/artifacts are hash-rejected.
- The existing atomic state writer is reused. Inspection during the brief artifact-update window may report an inventory mismatch;
  inspect again after the checkpoint commits, without starting another worker.

## 6. Commands and artifacts

The example uses resolution-2048 global slot 17, frozen split validation, without refitting the previous test observations.
The [export configuration](../../configs/infer/ar_i_m1_observation_packet_resolution_v0.1.0.yaml) explicitly selects instrument and global index.

```powershell
.venv/Scripts/python -m workflows.run_observation_task export configs/infer/ar_i_m1_observation_packet_resolution_v0.1.0.yaml reports/m1_observation_packet_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task submit configs/infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml reports/m1_observation_task_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task run reports/m1_observation_task_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task status reports/m1_observation_task_20261004_v0.1.0
.venv/Scripts/python -m workflows.run_observation_task validate reports/m1_observation_task_20261004_v0.1.0
```

Existing packet/task directories cannot be overwritten, and the executed example cannot be rerun in place.
Create another request/output for another task. `validate` replays saved bases/CPU probes, starts, endpoint objectives,
best estimates, boundary/disagreement, full predictions, CSV and bilingual reports without CPU propagation or optimization.

Artifacts include `job.state.json`, `task.inputs.manifest.json`, request/observation snapshots,
`backend-admission.manifest.json`, continuum basis and CPU probe arrays, `observation-recovery.manifest.json`,
`results.npz`, `fit-results-SI.csv`, a native fit figure and Chinese/English task reports.

## 7. Actual execution

Export, frozen submission and one execution completed on 2026-10-04, taking 249.737 s.
The single saved simulation observation is `resolution-2048-17`: 2048 native pixels,
exposure 0.0959223622942962 s and 683 usable fitting pixels in 650–950 nm.
Its frozen split is validation; its target parameters were not read.
The task pins 198 sources and 15 output hashes. State is `completed`, while both estimates are `boundary_limited`.

| Arm | Free parameters | Successful starts / attempts | Data χ² | Quality record |
|---|---:|---:|---:|---|
| `joint_shapes` | 6 | 3 / 3 | 692.1943224819545 | Excitation-temperature upper bound; no excessive start disagreement |
| `fixed_shapes` | 4 | 3 / 3 | 702.1887287281829 | Excitation-temperature upper bound; no excessive start disagreement |

Both excitation-temperature estimates are approximately 20888.13 K, at the predeclared upper bound.
This does not establish a reliable temperature measurement; similar residuals and consistent start endpoints
do not remove the boundary limitation. The joint arm has lower χ² but more free parameters,
so lower χ² alone is not evidence of more accurate parameter recovery.
No bounds were enlarged, starts selected or fits repeated. Full records remain for separate identifiability analysis.

Ten new full-chain CPU propagations comprise four continuum basis corners and six declared probes.
All six admission checks passed: maximum signal relative L2 1.31707e-5 and active maximum relative difference
1.48753e-4, below the respective 1e-3 and 7e-3 gates. Optimization started only after admission was frozen.
There were no new noise draws.

![Saved observation and two native fits; masked standardized residuals below](../../reports/m1_observation_task_20261004_v0.1.0/native-fit.png)

The upper panel follows actual native pixel edges without interpolation. The lower panel shows
`(prediction−observation)/σ` only on valid fitting pixels. Residuals distinguish fits whose curves overlap.
This is an observation-space fit check, not a target-parameter error figure.
For a batch, the figure displays the first ready observation only; NPZ/manifest retain all predictions and statuses.

Records: [English task result](../../reports/m1_observation_task_20261004_v0.1.0/task-result.en.md),
[SI parameter CSV](../../reports/m1_observation_task_20261004_v0.1.0/fit-results-SI.csv),
[result manifest](../../reports/m1_observation_task_20261004_v0.1.0/observation-recovery.manifest.json),
[admission record](../../reports/m1_observation_task_20261004_v0.1.0/backend-admission.manifest.json).
Result-manifest hash: `sha256:81bed4523586df94df8e68c75ad854d865f76b778ec96093e6e79e0862d6ad6a`.

## 8. Verification scope

Ten new interface tests cover rejected truth fields, calculation-free submission, slot preservation, invalid σ,
CPU denial, run-once behavior, source drift, exceptional basis construction, report failure,
no-CPU/no-optimizer replay and artifact tampering. The export test forbids accessing oracle arrays in the source archive.
Fixtures use an explicitly nonphysical polynomial count map, not invented atomic, calibration or experimental data.
Nineteen inherited SI/physical numerical-kernel regressions also passed, totaling 29 distinct targeted tests.
Scoped Ruff and strict Mypy pass. Actual-task read-only replay passed with CPU propagation and optimizer calls
explicitly forbidden; saved objectives, estimates, statuses, predictions, CSV and bilingual reports agree.
The original physical-recovery manifest and all 244 sources remain unchanged; the old browser's
271-file binding identity is unchanged. These checks are not whole-repository, release-wheel,
continuous-domain or diagnostic-accuracy acceptance.

## 9. Overall progress and next step

The native simulation → statistical/physical studies → result-browser development chain is connected.
This step adds a recovery execution interface decoupled from simulated targets.
Next, expose it through a separate platform page: register observation packets, freeze submissions,
inspect task state and display new-task native curves/quality records, retaining the current physical kernels
without repeatedly retuning bounds or starts on viewed small cohorts.
