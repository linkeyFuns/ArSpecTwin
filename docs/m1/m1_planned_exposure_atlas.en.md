# Stage126: third-point completion and planned-exposure atlas

## Purpose and project position

This stage completes the three planned velocity points without recomputing the first two.
It explicitly executes queued `row-002`, recovers only its three new observations, then merges
the stage125 saved results with the incremental result read-only.
All three0.4 s tasks are now complete: nine observations, eighteen paired width-law branches
and fifty-four start records. All eighteen branches are interior converged solutions;
six preselected ideal-mean endpoint CPU comparisons pass.

```mermaid
flowchart LR
    A[Saved first two points<br/>6 observations / 12 branches / 36 starts] --> D[Saved-only three-point atlas]
    B[Queued row-002<br/>Sealed request and CPU reference mean] --> C[One explicit exposure execution<br/>1 ideal + 2 noisy rows]
    C --> E[Recover new observations only<br/>6 branches / 18 starts / 2 CPU endpoints]
    E --> D
    D --> F[9 observations / 18 branches<br/>SI tables / statuses / spectra / errors]
    G[3 infeasible exposure plans] --> H[Retain plan_blocked<br/>No jobs or automatic execution]
```

The added capability is a read-only union after incremental completion. Existing numerical
algorithms, frozen workbenches and prior outputs are unchanged. No physical process or external
physical data are added; later experimental-input interfaces remain unaffected.

## Scope and physical meaning

The third point inherits the constant-velocity broadening of its saved CPU mean, with declared
line-of-sight velocity sigma11000 m/s. Source, atomic data, background, response, ILSF and pixels
remain fixed: scale the0.2 s reference linear mean to0.4 s and apply the existing shot/read/ADC
sampler. This is not new intrinsic-spectrum generation or full CPU source propagation.
Seed entropy is fixed at `[20261007,123,4,draw_index]`; no failed seeds or observations are replaced.

`draw=0` is a deterministic ideal mean; draws1–2 use `shot_read`. All4096 native pixels remain;
1365 pixels in650–950 nm are usable for fitting within the200–1100 nm instrument range.
Development weights retain `s²=μ+9+1/12`. Counts, sigma, masks, exposure and geometry enter recovery
unchanged. The ideal row has no stochastic variance; its saved weights are not actual sampling SDs.

The Gaussian sigma laws remain `σλ,j=σλ` and `σλ,j=λj σv/c`. Sigma is not FWHM; velocity sigma is not
mean flow speed and is not converted to gas temperature. Excitation temperature is not electron
temperature; upper-level populations are normalized over the selected upper-level set only.
Air wavelengths retain the constant-index approximation. The nominal ILSF remains fixed at0.10 nm
FWHM without new calibration. See the [stage125 guide](m1_planned_exposure_recovery.en.md) for model,
parameter-support, weighting and solver details.

The third point uses identical six-dimensional supports and0.25/0.50/0.75 support-coordinate starts,
without reading truth for initialization. Only six new branches execute; the twelve prior branches
remain byte-identical. Truth is read for scoring only after all new fits return. The two declared CPU
checks target the ideal-mean fitted endpoints; noisy endpoints are not all independently CPU-checked.

## Actual incremental execution:2026-10-07

| Stage | Executed work | Duration, s |
|---|---|---:|
| Third exposure task | One mean scaling, two detector draws; zero full CPU transports/fits/training | 6.010 (inside task5.956) |
| Recovery preparation | Metadata and hash checks; zero scientific calls | 5.946 |
| Third-point recovery | Six branches, eighteen starts,1013 iterative forwards, one backend, two CPU checks | 59.808 (inside package59.741) |
| Saved-only atlas | Union, descriptive statistics, CSV and plotting; zero new sampling/optimization/CPU | 8.302 |

Durations include source checks, persistence and plotting, not benchmarking. The incremental fit
budget is7200 forward calls, eighteen attempts and two CPU endpoints; actual usage stays within it.
No additional draws were made to improve descriptive statistics.

The third task's strongest expected pixel is43726.661 counts at index2783, air wavelength811.608887 nm.
The two noisy readings there are43840 / 43671 counts. All three rows are ready without saturation.

| Third-point observation | Recovered velocityσv, m/s | Recovered excitation temperature, K | Δχ²:wavelength−velocity |
|---|---:|---:|---:|
| off ideal mean | 11006.729 | 16500.013 | 25.086728 |
| shot_read, draw1 | 11032.041 | 16707.058 | 39.631622 |
| shot_read, draw2 | 10979.567 | 16927.541 | 41.184555 |

Reference excitation temperature is16500 K. Velocity errors are approximately+0.0612% for the
ideal row and+0.2913%/−0.1858% for the noisy rows. These are recovery errors under the specified
synthetic conditions, not experimental accuracy or population precision guarantees.

New CPU endpoint comparisons:

| Width law | Dark-subtracted relative L2 | Active-pixel maximum relative difference | Status |
|---|---:|---:|---|
| Constant wavelength | 6.4583×10⁻⁵ | 5.9468×10⁻⁴ | within_tolerance |
| Constant velocity | 6.3520×10⁻⁵ | 6.1509×10⁻⁴ | within_tolerance |

Tolerances remain10⁻³ / 7×10⁻³, with the360001-point source grid. Backend agreement does not
measure parameter uncertainty. Six CPU passing records in the atlas include four earlier records:
only two CPU propagations are new in this stage.

## Three-point results and figures

| Task | Declaredσv, m/s | Ideal-mean recovery, m/s | Mean of two noisy recoveries, m/s | Noisy sample SD, m/s |
|---|---:|---:|---:|---:|
| row-000 | 8000 | 8009.147 | 8116.568 | 13.340 |
| row-001 | 9500 | 9507.747 | 9330.885 | 104.927 |
| row-002 | 11000 | 11006.729 | 11005.804 | 37.105 |

Ideal and stochastic groups are separate; each noisy group contains only two draws. The third
mean being close to truth does not establish general unbiasedness. The first SD is small despite
its mean bias; the second point shows substantial temperature variation. There are no confidence
intervals or inferred monotonic trends. All nine paired costs favour the velocity model in these
local supports; cost differences are not model probabilities.

![Three-point native fits and residuals](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/three-point-native-fits.png)

Each row uses the first noisy observation of one point. Left: native pixel steps around the strong
peak. Right: weighted residuals over the fit band. Steps are not intrinsic continuous profiles;
near-overlapping count curves can still accompany appreciable parameter variation.

![Three-point recovery diagnostics](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/three-point-recovery.png)

Upper-left shows paired costs; upper-right compares recovered velocities with post-fit references.
Lower panels show excitation-temperature errors and equivalent wavelength-sigma errors at800 nm.
The wavelength law is not relabelled as velocity. CSV fields still distinguish estimate m/s from
common-width-error m. Both PNG/SVG pairs use saved data only; PNG titles, legends, axes and all
nine observation labels were inspected.

## Software construction and preservation

New files are the [atlas module](../../src/arspectwin/infer/m1_planned_exposure_atlas.py),
[saved-figure renderer](../../src/arspectwin/infer/m1_planned_exposure_atlas_figures.py) and
[CLI](../../workflows/build_planned_exposure_atlas.py).
A [third-point configuration](../../configs/infer/ar_i_m1_planned_exposure_third_v0.1.0.yaml) reuses the
stage125 recovery interface.

The union requires terminal saved results, valid source hashes and identical supports, weight
policy, instrument-related context, fit budgets and exposure. Each planned job belongs to exactly
one input. Duplicate directories/jobs/observations, missing points/branches, geometry mismatch and
inconsistent residual costs are rejected before output creation. Failed and limited branches
remain in explicit denominators rather than disappearing.

Local observation and branch indices become global indices while original run directory,
observation index and branch index remain recorded. Counts, weights, masks, exposure, fits,
residuals, CPU arrays and every start prediction are copied, never regenerated. The combined NPZ
is a diagnostic archive containing predictions, not a six-field observation-input packet.
Inherited atomic provenance/version records remain; no new external data enter this stage,
and pending human physical review/license boundaries are unchanged.

The incremental fit binds806 sources; the combined atlas binds876. Sixty-nine protected files
cover prior requests/inputs, completed jobs and the full stage125 result, all unchanged.
The third queued state is the explicitly authorized state transition. Historical bundle and
stage125 inputs retain their preparation-time states rather than being rewritten as completed;
current task inspections show three completed jobs. Old receipts are historical evidence:
do not rerun an old checker expecting the third pending state to remain unchanged.

## Usage, outputs and next step

The third task and this recovery are already terminal and must not be rerun. Status reads do not
perform scientific calculations:

```powershell
.venv/Scripts/python.exe -X utf8 workflows/run_planned_exposure_recovery.py status reports/m1_planned_exposure_third_20261007_v0.1.0
.venv/Scripts/python.exe -X utf8 workflows/build_planned_exposure_atlas.py status reports/m1_planned_exposure_atlas_20261007_v0.1.0
# A new independent atlas directory supports saved-only reformatting, not refitting.
.venv/Scripts/python.exe -X utf8 workflows/build_planned_exposure_atlas.py build <new-directory> reports/m1_planned_exposure_recovery_20261007_v0.1.0 reports/m1_planned_exposure_third_20261007_v0.1.0
```

The atlas retains eighteen branches,108 SI parameter rows,54 start rows, nine paired costs and
all six planning records. Inspection verifies provenance and inventory. Existing outputs cannot
be overwritten; rendering/source failures retain errors and partial files.

- [English atlas report](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/planned-atlas.en.md)
- [SI parameter table](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/parameters-SI.csv)
- [All start records](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/attempts.csv)
- [Paired costs](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/paired-costs.csv)
- [Independent third-point recovery](../../reports/m1_planned_exposure_third_20261007_v0.1.0/planned-recovery.en.md)
- [Single-execution evidence](../../reports/m1_planned_exposure_atlas_evidence_20261007_v0.1.0/execution-receipt.json)
- [Software checks](../../reports/m1_planned_exposure_atlas_evidence_20261007_v0.1.0/software-checks.json)

An absent-implementation import failure was recorded first. Thirteen new and thirty related tests
passed:43 tests in30.19 s, plus strict Mypy checks of three new sources, Ruff, formatting and CLI
help. Two empty-legend warnings come from the older adapter's software stub, not production physics.
No full-repository claim is made. Exposure, incremental recovery and atlas each ran once;
delivery checks do not recompute science.

The chain now closes CPU forward model → exposure plan → three task executions → native observations →
paired recovery → unified three-point atlas. This is a three-point simulation under a fixed nominal
instrument, not universal validation across conditions, instruments or experiments.
Next: an independent read-only recovery-results page, bringing spectra, parameters, residuals,
statuses and downloads together without scientific calculations when opened.
