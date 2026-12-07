# Stage 123: executable simulation tasks from exposure plans

## Delivered capability

Stage 122 produced candidate durations and reasons. This stage converts eligible rows into
independent queued tasks, with preparation, explicit execution and read-only status APIs. One
0.4 s example was executed. Infeasible rows remain recorded without executable requests.

The adapter reuses atomic task-state writes, exclusive runner claims, output indexing, existing
linear scaling, detector sampling and six-field observation packets. Frozen source/scientific
outputs and existing HTTP services are unchanged. Integration is at the package/CLI adapter
layer; browser buttons are not yet wired.

```mermaid
flowchart TD
    A[Stage 122: six exposure plans] --> B{Ready with eligible selected candidate?}
    B -->|No: three rows| C[Retain plan_blocked; no request/task directory]
    B -->|Yes: three rows| D[Check hashes / source identity / planning replay]
    D --> E[Freeze reference mean, mask, instrument, exposure and random cohort]
    E --> F[Three queued tasks; preparation never executes]
    F -->|Explicit row-000 run| G[Scale to 0.4 s; off plus two shot_read draws]
    G --> H[Six-field packet / arrays / CSV / bilingual reports / native spectrum]
    G --> I[Completed; all sample statuses retained]
    F -->|No execution call| J[row-001 / row-002 remain queued]
```

Opening/querying status does not generate spectra, sample noise or implicitly resume execution.

## Why the older operating request was not reused unchanged

The `m1_operating_sweep_cpu` / `m1_instrument_profile_cpu` tasks use constant wavelength
Gaussian width. The present plan is based on stage-119–121 CPU means with constant velocity
width, hence wavelength-dependent line widths. Switching to an older fixed-wavelength request
would change source physics, not execute the same plan.

The new backend ID is `saved_linear_cpu_mean_detector`. It inherits the saved source physics
without reconstructing populations or line profiles or changing excitation temperature, upper
column, continuum, response, ILSF or native geometry:

\[
\mu_i(t)=\mu_i(t_0)t/t_0.
\]

The unrounded/unclipped pre-ADC mean includes dark and is scaled once. Read/quantization
variance is not multiplied by exposure ratio. Stationary source/dark rates, linear transport
and zero nonlinearity remain prerequisites. This is not fresh full CPU transport and does not
predict drift, exposure-dependent response or nonlinear electronics.

Planning replay performs constraint arithmetic only, not another sweep, optimization or training.
Reference duration and selected duration are recorded separately: 0.2 s reference and 0.4 s task
here, ratio two. The original instrument configuration's 0.1 s must not replace the actual
snapshot reference duration.

## Bound inputs and lifecycle

The [bundle configuration](../../configs/simulate/ar_i_m1_exposure_job_bundle_v0.1.0.yaml) binds
the stage-122 manifest SHA-256, stage-121 mean directory, mode, replicates, seed and SI display
windows. Preparation verifies lineage, row identity, candidate eligibility and complete planning
replay. Changed sources, incompatible exposure, failed/infeasible plans cannot create runnable tasks.

Each eligible task freezes:

```text
jobs/row-000/
├── request.yaml                    Original generated request bytes
├── request.resolved.json            Absolute paths, 0.4 s and cohort settings
├── instrument.snapshot.json         Same instrument configuration snapshot
├── reference.npz                    Reference mean and signal target mask
├── job.inputs.manifest.json         Snapshot hashes, lineage, forecast, budgets, all sample slots
├── job.state.json                   Queryable state, counters and sample statuses
├── runner.claim.json                Created only by explicit run; permanently retained
└── outputs/                        Created only during execution
```

`queued → running → completed / failed` follows the existing task lifecycle. Claims are
exclusively created, terminal tasks cannot rerun and state writes are atomic. No output overwrite
or claim stealing. Sampling failures retain per-slot errors; saturated counts remain with a
whole-row block, not strongest-peak/pixel removal. Global failures mark unexecuted slots
`job_blocked`; catchable interruption preserves errors and partial output. Forced process termination
or power loss may leave `running`; no automatic completion/resume is inferred.

The bundle manifest is a preparation snapshot: its three task rows remain `queued` after explicit
execution. Current status comes from each child `job.state.json`. Pending child state files are
not frozen as scientific lineage, so legitimate execution is not mistaken for input drift;
requests and input snapshots remain immutable.

## Detector output and interface semantics

Each task retains one `off` row and its declared noisy cohort. This run uses two `shot_read`
draws with entropy `[20261007, 123, source_observation_index, draw_index]`; namespace 123 separates
the cohort from earlier streams. No replacement seed or outcome-based selection. `off` returns
linear means without sampling, clipping, rounding or bad-pixel zeroing: an ideal-count ablation,
not an experimental reading. `shot_only` / `shot_read` reuse the existing detector implementation.

The usable mask inherits the 650–950 nm target pixels, while saturation checks every one of
4096 pixels. The six-field packet contains only pixel centers/edges, counts, development weights,
usable mask and exposure, without truth, expectations, estimates or extra keys. Means/weights
are saved separately in `expected-counts.npz`. No inverse fit, learned prediction or training
is called; format compatibility does not validate every downstream algorithm for this source.

Weights retain the fixed-model CPU-mean development convention
`s²=μ+σread²+q²/12` for every mode. `off` has no sampling variance, and `shot_only` generation
disables read noise: saved weights are therefore not those ablations' true sampling SDs.
The actually executed `shot_read` cohort matches the existing approximation. Probabilistic
inference on ablations needs an explicit mode-aware weighting contract, not automatic reuse.

## Executed task and spectra: 2026-10-07

Preparation took 19.449 s, created three 0.4 s tasks and retained three `infeasible_interval`
controls without scientific execution. Explicit row-000 execution took 6.796 s externally;
the task records 6.739 s including checks/persistence/plots, not a performance benchmark.

| Item | Actual outcome |
|---|---|
| Executed source | Original CPU observation 0; synthetic velocity sigma 8000 m/s |
| Live task status | row-000 completed; row-001 / row-002 queued |
| New observations | One ideal mean and two noisy rows, 3×4096 pixels; all ready |
| Usable target pixels | 1365 per row; instrument 200–1100 nm, display 650–950 nm |
| Expected strongest pixel | Index 2783, air wavelength 811.608887 nm, 44779.484 counts |
| Same pixel in noisy rows | 44687 / 44606 counts; no saturation |
| Actual calculations | One mean scaling, two fresh draws; zero new full CPU propagations/fits/training |
| Preservation | Parent 770 source bindings and four outputs unchanged; 777 task source bindings |

Pixel centers are not exact transition wavelengths; connecting native samples is a display aid,
not a reconstructed intrinsic line profile. The noisy curves nearly overlap because these two
draws differ little relative to the peak scale; two draws do not establish recovery precision.

![Native simulation at planned 0.4 s](../../reports/m1_exposure_job_figures_20261007_v0.1.1/planned-exposure-spectrum.png)

The original task figure's legend overlapped its overall title. A separate saved-count-only
PNG/SVG rendition fixes layout without changing the task index, original plot/scientific files
or repeating draws; it was manually inspected. Earlier rendering/execution receipts retain their
pending-review flags; the handoff receipt separately records the subsequent inspection.
See the original [English report](../../reports/m1_exposure_jobs_20261007_v0.1.0/jobs/row-000/outputs/exposure-job.en.md),
[sample CSV](../../reports/m1_exposure_jobs_20261007_v0.1.0/jobs/row-000/outputs/draws.csv) and
[bundle manifest](../../reports/m1_exposure_jobs_20261007_v0.1.0/exposure-jobs.manifest.json).

## Usage and implementation

```powershell
# Prepare only; existing output directories cannot be overwritten.
.venv/Scripts/python.exe -X utf8 -m workflows.planned_exposure_jobs prepare configs/simulate/ar_i_m1_exposure_job_bundle_v0.1.0.yaml <new-directory>
# Explicit execution; completed row-000 cannot run again.
.venv/Scripts/python.exe -X utf8 -m workflows.planned_exposure_jobs run <bundle-directory>/jobs/row-001
# Read-only status; never executes or resumes.
.venv/Scripts/python.exe -X utf8 -m workflows.planned_exposure_jobs status <bundle-directory>/jobs/row-001
```

Package APIs are in the [task adapter](../../src/arspectwin/simulate/m1_planned_exposure_job.py) and
[plan-to-bundle converter](../../src/arspectwin/simulate/m1_exposure_job_bundle.py), with
[planned_exposure_jobs.py](../../workflows/planned_exposure_jobs.py) as CLI. Task infrastructure is
reused, but the new backend is not an older HTTP workbench task type: it is not disguised as one
or automatically registered there.

## Checks, limitations and next step

Task tests were written first and the missing implementation collection failure recorded.
64 scoped tests pass: 14 new and 50 related (8.69 s), covering binding/replay, blocked/wrong
exposures, overwrite/rerun protection, source drift, ideal-count consistency, failed/saturated
slots and catchable interruption. Strict Mypy on three new sources, Ruff, formatting and CLI help
pass. An incomplete-preparation checkpoint was labeled `preparing`, then checked statically
without repeating numerical tests or example execution. The
[evidence directory](../../reports/m1_exposure_jobs_evidence_20261007_v0.1.0) retains receipts.

No old-browser wiring, execution of all three tasks, 0.4 s inverse accuracy or population saturation
probability is claimed. NIST ASD 5.12 lineage, accessed 2026-09-11, retains SHA-256
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`;
pending human review and unknown-license boundaries remain, with no new external physical data.

The mainline now connects forward means → exposure planning → task preparation → explicit run →
native observations and viewable spectra. Next is an independent exposure-task page showing plan
reasons, live child states and spectrum previews through these APIs, without altering the frozen
workbench or auto-running tasks when the page opens.
