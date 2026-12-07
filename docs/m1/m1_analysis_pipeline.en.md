# M1 native-observation analysis orchestration

Stage 96; updated 2026-10-05. [中文版](m1_analysis_pipeline.zh.md).

## 1. Purpose and scope

An independent CLI now connects observation tasks, native spectral comparison, local sensitivity,
finite perturbations and bilingual reporting into one run-once analysis bundle. It reuses the
scientific modules without changing the physical model or optimization protocol. New tasks run
once in declared order; existing terminal tasks are registered read-only, without refitting.

```mermaid
flowchart TD
  A[Declare instruments / indices / protocol] --> B[Read-only pairing and source-hash preflight]
  B --> C{Independent task input mode}
  C --> D[Frozen observation export → new task → run once]
  C --> E[Existing terminal task: read-only reuse]
  D --> F[Retain task state and every fit slot]
  E --> F
  F --> G{Dependencies available?}
  G -->|Yes| H[Native comparison → local sensitivity → finite paths]
  G -->|No| I[Explicit downstream skip; independent tasks continue]
  H --> J[Bilingual reports / manifest / panel configuration]
  I --> K[Failure or interruption report / manifest / original errors]
  J --> L[Read-only hash verification and interactive viewing]
```

Pairing currently requires 2–16 distinct instruments, one frozen simulation observation each,
from the same source manifest, physical group and split. Fit protocols must match, with joint
shapes followed by fixed shapes. Instrument-specific retuning of bounds or starts is not a
common protocol. Three instruments do not constitute three independent physical conditions.
The stage-95 panel remains a separate read-only service: this pipeline generates its registration
configuration, but does not start it or take over a port.

## 2. Commands

Run from the repository root. Preflight reads configurations, source identities and pairing
metadata without creating tasks or fitting:

```powershell
.venv/Scripts/python workflows/run_analysis_pipeline.py plan configs/identifiability/ar_i_m1_analysis_pipeline_v0.1.0.yaml
```

Execution exclusively creates a new directory; no rerun, automatic retry or resume:

```powershell
.venv/Scripts/python workflows/run_analysis_pipeline.py run configs/identifiability/ar_i_m1_analysis_pipeline_v0.1.0.yaml reports/m1_analysis_pipeline_20261005_v0.1.0
```

Once the example directory has run, that command must reject reuse; it cannot overwrite the
result. A new study needs a separately declared configuration and output directory. Neither
status nor verification calls forward propagation, optimization or SVD:

```powershell
.venv/Scripts/python workflows/run_analysis_pipeline.py status reports/m1_analysis_pipeline_20261005_v0.1.0
.venv/Scripts/python workflows/run_analysis_pipeline.py verify reports/m1_analysis_pipeline_20261005_v0.1.0
```

`status` checks the state's own checksum; `verify` additionally checks source hashes, output
inventory, identity and count consistency. Matching hashes establish recorded identity, not
physical or experimental accuracy. `run` exits 0 after completed orchestration, or 2 after saving
failure/interruption results. Scientific quality still requires inspecting individual slots.

Start the panel for a successful bundle separately:

```powershell
.venv/Scripts/python workflows/serve_analysis_browser.py serve reports/m1_analysis_pipeline_20261005_v0.1.0/control/analysis-browser.yaml
```

The configuration uses local port 8775: [Chinese page](http://127.0.0.1:8775/index.zh.html) /
[English page](http://127.0.0.1:8775/index.en.html). These URLs require a running service.
A port conflict does not authorize taking over another service. The old 8774 panel and old tasks
remain unchanged.

## 3. Configuration and APIs

Each `tasks` entry selects exactly one mode:

```yaml
# New task: use saved observations, without new sampling.
- alias: resolution
  packet_export_config: ../infer/ar_i_m1_pipeline_packet_resolution93_v0.1.0.yaml
  request_preset: ../infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml
# Alternatively: an existing terminal task, relative to the pipeline configuration.
- alias: saved_other_instrument
  saved_task_directory: ../../reports/previous_task
```

This illustrates modes, not a runnable complete pair. The new mode explicitly declares profile
and index in its export configuration, using counts, saved sigma, original mask, exposure and
pixel centers/edges. Parameter truth is not exported as a recovery input. Orchestration does not
read truth parameters to choose conditions, initialize fits or score them. Upstream manifests may
still contain truth; this policy excludes its use, rather than deleting upstream truth files.

Paths resolve relative to their owning configuration. Physical resources become absolute paths;
execution derives only the observation directory and task ID. Two derivative steps, finite-path
steps, error rule and display point are declared before execution. No outcome-driven step changes,
bound expansion, clipping of infeasible candidates or refitting. Python APIs in
`arspectwin.identifiability.m1_analysis_pipeline` are `prepare_pipeline`,
`run_analysis_pipeline`, `inspect_analysis_bundle` and `verify_analysis_bundle`.

## 4. Outputs and failure preservation

```text
analysis-package/
├─ analysis-pipeline.plan.json       # Immutable plan and input identities
├─ pipeline.claim.json               # Run-once claim
├─ analysis-pipeline.state.json      # Atomic state; tasks/arms/stages/errors
├─ control/                         # Derived requests, analysis and available panel configs
├─ packets/                         # Observation exports for new tasks only
├─ tasks/                           # New tasks only; old tasks stay in their original location
├─ comparison/                      # Native spectral/residual plot and bilingual comparison
├─ sensitivity/                     # Jacobians, SVD, difference traces, figures and reports
├─ finite_paths/                    # 54 declared slots, native spectra, figures and reports
├─ analysis-bundle.zh.md / .en.md   # Overall report with stage links
└─ analysis-bundle.manifest.json    # Sources, state and recursive output hashes
```

The 54 slots are specific to this three-instrument × two-arm × nine-step configuration, not a
fixed API size. Tasks, arms and stages are registered before computation. When a task fails,
other independent tasks continue and dependent stages become `skipped_dependency_failure`.
Caught interruptions preserve `interrupted` and unavailable slots without automatic resume.
A forced process kill or power loss may prevent terminal reporting: checkpoints remain, but
completion cannot be claimed.

Failed samples retain original records and errors; uncomputed parameters/predictions are not
zero-filled. Partially corrupted JSON remains on disk and the bundle is marked failed. Source
drift retains original hashes and verification refuses it. Legacy sources without role metadata
receive only `upstream_role_unspecified`, without inventing physical provenance.

Execution counts charge only new tasks, not historical saved-task work. Analysis predictions are
counted separately, excluding the optimizer's internal objective calls. Incomplete counts are
labelled lower bounds, not zero-certified totals. Orchestration `completed` is separate from
scientific availability; rank, convergence and derivative acceptance do not establish accurate
recovery of true physical parameters.

## 5. Actual execution and acceptance

See the [English analysis bundle](../../reports/m1_analysis_pipeline_20261005_v0.1.0/analysis-bundle.en.md).
Indices 93/59/127 from one validation physical group were declared before execution. The six fits
at the previous 79/45/113 points were not rerun, and selection did not use fit outcomes or truth
errors. All fit windows are 650–950 nm; instrument-native pixels are retained without resampling
onto a common grid.

Actual orchestration took 662.586 s, approximately 11 minutes, excluding terminal reporting and
final hash-inventory writing. All three new tasks completed: 30 CPU propagations, 18 optimizer
attempts and no new noise draws. Analysis used 157 fast predictions: 126 for sensitivity and 31
for finite paths. Native comparison reads saved fits without new optimization. All three joint
arms converged; all three fixed-shape arms were boundary-limited, without expanding bounds.

| Analysis stage | Actual state | Duration / s | New analysis fast predictions |
|---|---|---:|---:|
| Native comparison | Completed | 11.679 | 0 |
| Local sensitivity | Completed; six accepted points | 4.850 | 126 |
| Finite paths | Completed; infeasible slots retained | 5.216 | 31 |

| Instrument | Fit pixels | Joint data χ² | Fixed-shape data χ² | Fixed-arm status |
|---|---:|---:|---:|---|
| resolution-2048 | 683 | 714.056954 | 726.786509 | Boundary-limited |
| sampling-4096 | 1365 | 1311.828472 | 1319.672898 | Boundary-limited |
| narrow-8192 | 8192 | 8515.203646 | 8523.662976 | Boundary-limited |

χ² is the dimensionless residual-square sum using original masks and saved sigma. Different
pixel numbers, widths and responses preclude ranking instrument accuracy from total χ² or peak
height. All six sensitivity points passed the declared two-step check. Six paths retain all 54
slots: 31 new predictions, six reused baselines and 17 infeasible points. Infeasibility is not a
lost task, nor converted into a successful prediction by clipping coordinates.

![New native spectra and saved residuals](../../reports/m1_analysis_pipeline_20261005_v0.1.0/comparison/native-instrument-comparison.png)

The left column shows observed and saved fitted count rates per native pixel, not spectral
density per unit wavelength. The right column shows weighted residuals. Overlapping curves in
an overview do not establish unique parameters; inspect sensitivity and finite paths next.

![New finite objectives and native spectral changes](../../reports/m1_analysis_pipeline_20261005_v0.1.0/finite_paths/weak-path-native-changes.png)

The left column compares actual data-χ² changes with saved linear predictions over declared
steps. The right column shows native weighted changes at the predeclared joint `t=-0.1` point.
Missing positive-side curves represent uncomputed infeasible points, not zero changes.

Tests preceded implementation, covering ordered execution, zero refits for saved tasks, protocol
and grouping rejection, dependency failure, interruption, source drift, partial-file corruption,
exclusive output and read-only verification. Twenty-six new tests plus 74 neighboring regressions
passed, 100 in total; scoped Ruff and strict Mypy passed. Software fixtures validate state handling,
not atomic, calibration or experimental physics. The scientific demonstration uses existing
source-bound simulation observations.

Actual bundle verification passed: 430 external sources and 81 output files. The read-only panel
binds 294 files; its audit checked 54 point views, 258,048 native CSV rows, 324 SI parameter rows
and six byte-identical original downloads. All nine monitored forward-build/prediction, CPU,
task-execution, fitting and SVD entries were called zero times during verification/viewing,
not during actual new-task computation. Six CPU admission probes per instrument passed inherited
relative-L2 0.001 and active-signal maximum-relative-difference 0.007 tolerances; no CPU derivative
or entire-domain certification is claimed.

Two new figures were visually inspected with readable axes, legends and panels. Browser interaction
compatibility acceptance was not repeated for this group. Chinese HTML and `/api/meta` on the new
8775 service passed HTTP checks. The first request used the incorrect `/api/metadata` route and
returned unknown route; the request was corrected to the actual interface without changing code.
Evidence: [verification-receipt.json](../../reports/m1_analysis_pipeline_evidence_20261005_v0.1.0/verification-receipt.json).

Known layout limitation: the frozen overall report inserts links between stage-table rows,
interrupting the Markdown table. States, durations and links remain intact. The continuous table
above provides the readable summary; frozen reports are not rewritten. A later independent report
renderer should fix layout without rerunning scientific calculations.

## 6. Overall progress and next capability

Simulation → frozen native observations → multi-instrument recovery → local sensitivity → finite
paths → bilingual reporting and viewing is connected. This step makes that chain executable and
traceable as a unit. It adds no physical process and does not extend supported species or spectral
coverage. Excitation temperature is not electron temperature; column-density scale is not electron
density. Fast-backend admission applies to recorded CPU probes and tolerances, not an error proof
over the entire continuous parameter domain.

Next: a predeclared multi-physical-group queue with isolated bundles, coverage/failure summaries
and an explicit compute budget. Prefer read-only reuse of available tasks; do not automatically
retune and rerun unsatisfactory results.
