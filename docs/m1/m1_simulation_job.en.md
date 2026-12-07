# Traceable single-run M1 CPU simulation jobs

## Purpose and delivered result

Added a submit–execute–inspect–validate interface around the existing forward model, so a
simulation has an explicit request, durable status and output inventory. No atomic data,
population model, instrument algorithm or learning model was changed. Earlier portals and
scientific snapshots remain intact. The interface has executed an actual CPU job, not merely
reserved function signatures.

Local results: [Chinese spectrum report](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/outputs/index.zh.html) /
[English report](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/outputs/index.en.html).
Records: [state and artifact index](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/job.state.json) /
[frozen input manifest](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/job.inputs.manifest.json).

## Position in the project

| Component | Current state | Effect of this step |
| --- | --- | --- |
| CPU forward model, general instrument, noise and masks | Existing modules and source-bound artifacts | Reused without changing physics |
| Multi-batch learning and old/new baseline comparison | 200 observations, 49 physical groups, six model versions retained | No additional training or model promotion |
| Offline spectrum platform | Browses saved spectra and parameters | Earlier entry retained; no submission button added yet |
| Single simulation job | Implemented and executed in this step | Request snapshots, durable states, exclusive claim, failures and artifact index |
| Local submission/status page | Next step | Will call these package APIs, not implement physics in the browser |

The eight new observations remain in a separate job. They were not automatically merged into
the 200-row learning dataset; no inverse fitting or retraining occurred. A reliable job boundary
is established before adding interactive submission.

## Execution structure and state meanings

```mermaid
flowchart LR
    A[User YAML request] --> B[Submit API\nFreeze bytes and absolute source paths]
    B --> Q[queued\nNo forward calculation yet]
    Q --> C[Exclusive runner.claim.json\nOne executor per directory]
    C --> R[running\nPersist UTC timestamps]
    R --> P[Existing CPU forward model\nCoarse/fine grids and detector sampling]
    P --> V[Write and check spectral artifacts]
    V --> D[completed\nWith case and sample QC]
    R --> F[failed\nKeep errors and partial files]
    P --> F
    V --> F
    D --> I[job.state.json\nState, duration and SHA-256 inventory]
    F --> I
```

`completed` means request execution, output writing and artifact checks completed. It does not
mean every physical case passed. If the backend correctly preserves `model_failed` or
`grid_qc_failed` slots, the workflow can still complete, but `case_status_counts` and
`all_cases_ready=false` must expose that fact. `sample_status_counts` retains `source_failed`,
`sample_failed` and `saturation_limited`. `all_sample_slots_sampled` checks whether all slots
have status `sampled`; it is not parameter accuracy or an all-pixels-usable fraction.

`failed` means the job workflow could not complete. Error type/message and any written partial
files are retained. Source drift after submission fails the job rather than rebinding it.
Validating an intact failure record does not certify its outputs for scientific use. Corrupted
local request snapshots block integrity checks; rehashing cannot silently turn them into a
legitimate replacement request.

## Configuration and physical scope

The preset is `configs/simulate/ar_i_m1_simulation_job_v0.1.0.yaml`: a job identity, fixed CPU
backend name and embedded `operating_sweep`. Relative `source_demo_directory` is resolved
against the original request location and frozen as an absolute path. Moving the job directory
does not reinterpret that source path.

The embedded configuration uses the established interface: dimensionless factors for
temperature, column-density scale, intrinsic Gaussian width, background amplitude and
exposure; dimensionless response tilt/background slope; explicit `_m` wavelength bounds.
These are simulation assumptions, not new experimental inputs or calibration. No physical
process was added. Each case still retains a noise-off observation as the detector-sampling
ablation path.

Physics remains the selected Ar I M1 effective Boltzmann excitation population, intrinsic
profiles, source background, instrument response/line-spread/pixel integration and detector
sampling. Excitation temperature is not electron temperature. The M1 column parameter is an
effective upper-level column scale, not total gas column density. Existing backend reports
explicitly display excitation temperature in eV; the job API introduces no ambiguous new
temperature name. A future K-based form should call the established unit conversion.

The local NIST ASD 5.12 snapshot and its existing source/version/access-date/hash provenance
are inherited. No external physical data were downloaded, invented or replaced. Source and
access/license status remain in the parent and new forward manifests. These source-bound
local files are not automatically redistributable data packages.

## Executed results: 2026-10-03

Only exposure varies in this preset, allowing the workflow and an existing linear law to be
checked together. Other source and instrument parameters remain fixed. Seed: `20261003`.
Each case retains one noise-off observation and three independently seeded noisy observations.

| Case | Exposure / s | Grid relative L2 | Maximum ideal pixel counts | Status |
| --- | ---: | ---: | ---: | --- |
| reference | 0.100 | 0.0004055663 | 9373.55 | ready |
| exposure-1p4 | 0.140 | 0.0004055663 | 13122.97 | ready |

Recorded execution duration: 57.708 s; two cases, 8 × 8192 full-pixel counts, six new noisy
draws, no failure or saturation. The original assumed instrument axis is 200–1100 nm;
previews show 650–950 nm and 749.5–752.5 nm. Only the established selected lines and
background are included, not a complete Ar atomic/molecular spectral library. Coarse/fine
source grids remain 180001/360001 points, with relative-error tolerance 0.001.

With fixed source background, linear response and fixed dark-count rate, the ideal counts
obey the configured exposure scaling:

```text
||C(0.14 s) - 1.4 C(0.10 s)||₂ / ||1.4 C(0.10 s)||₂ = 1.5629 × 10⁻¹⁶
```

This is numerical consistency for this configuration, not universal accuracy or experimental
validation. Noisy counts should not obey the ratio exactly at every pixel. The lower-right
detail panel shows the exposure contrast. The other three panels repeat the fixed reference;
they do not imply new temperature, column or width sweeps in this job.

![Local spectra; exposure contrast in the lower-right panel](../../reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0/outputs/operating-detail.png)

## Files, traceability and commands

```text
job-directory/
├── request.yaml                  Original request byte snapshot
├── request.resolved.json         Complete request with resolved paths
├── operating.config.json         Configuration passed to the existing CPU backend
├── job.inputs.manifest.json      Three snapshot hashes and 17 source bindings
├── runner.claim.json             Permanently retained single-executor claim
├── job.state.json                Atomically replaced state/history/result/error/index
└── outputs/                      Nine scientific artifacts
    ├── m1-operating-sweep.manifest.json / m1-operating-sweep.npz
    ├── scenario-summary.csv
    ├── operating-overview.png / operating-detail.png
    ├── index.zh.html / index.en.html
    └── m1-operating-sweep.zh.md / m1-operating-sweep.en.md
```

State checkpoints use a job-local temporary file, fsync and atomic replacement. Claims use
exclusive file creation. Status inspection does not generate spectra. Terminal inventories
check relative paths, byte sizes and SHA-256. Full validation also checks frozen requests,
source identities and existing backend artifacts, without new spectra, noise draws or fits.
External sources must remain at their bound locations. Source migration and portable release
packaging are not provided by this step.

PowerShell commands from the repository root follow. This example directory already exists,
so the submission/run example must not be rerun to overwrite it:

```powershell
.venv/Scripts/arspec simulate submit-m1-job configs/simulate/ar_i_m1_simulation_job_v0.1.0.yaml reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
.venv/Scripts/arspec simulate run-m1-job reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
.venv/Scripts/arspec simulate inspect-m1-job reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
.venv/Scripts/arspec simulate validate-m1-job reports/pre_experiment_ar_i_m1_simulation_job_v0.1.0
```

Use a new request identity and output directory for another attempt; completed/failed jobs
cannot rerun. `run-m1-job` returns a nonzero exit code on job failure. `inspect-m1-job` emits
JSON. Editing the original request after submission does not change its frozen byte snapshot.
Implementation and configuration reside in the package, not notebook-only algorithms.

## Executed checks and next step

Thirteen job-contract tests and seven existing operating-sweep tests passed: twenty in total.
Job tests use explicitly structural backend doubles, not physical data. Coverage includes
submission without CPU execution, snapshots, concurrent claims, terminal rerun prevention,
partial-file retention, source drift, writer failure, keyboard interruption, result/inventory
tampering, existing-file protection and CLI exit semantics. Actual queued state, running-state
inspection, completion and read-only validation were exercised. Ruff and new-module Mypy
passed. This was not a whole-repository suite, browser submission test or release install test.

Ordinary errors and catchable interruptions retain failure records. Forced process termination,
power loss or inability to write can leave a running/claim record. No automatic completion or
claim stealing is attempted. There is no scheduler, checkpoint resume, cancellation API or
local HTTP write service yet; the frozen offline portal was not mutated.

Next: add a loopback-only submission/status page calling these four package APIs and linking
terminal jobs to their spectrum reports. Keep it separate from the frozen offline snapshot;
do not accept arbitrary external paths or expose write endpoints to the network.
