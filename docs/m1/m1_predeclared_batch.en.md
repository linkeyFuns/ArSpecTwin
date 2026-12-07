# M1 predeclared simulation batch and truth-free task preparation

Updated: 2026-10-05. [中文版本](m1_predeclared_batch.zh.md).

## 1. Purpose and scope

The project already has simulation, native-count recovery, finite-change analysis and read-only
result management. This step returns to the simulation mainline: four new joint conditions in the
existing assumption domain, actual CPU spectra for three generic instruments, and preselected
validation observations submitted through the existing recovery-task API. It does not add another
viewer. Task preparation is not completed recovery or completed analysis.

Actual status and work counts are authoritative in the
[batch state](../../reports/m1_predeclared_simulation_batch_20261005_v0.1.0/batch.state.json).
The budget below is declared before execution, not evidence of execution.

Actual execution completed: 15/15 ready cases, 30/30 sampled observations and fifteen new noise
draws. All three tasks are submitted with ready packets; preparation failures and new fits are zero.
Coarse/fine relative L2 differences span 3.6794e-5–5.6968e-4 across fifteen cases, below the frozen
1e-3 tolerance. Recorded instrument CPU-job durations sum to about 436 seconds, not an end-to-end
or software-development duration. Twenty new tests and twenty-three neighboring regressions passed;
scoped Ruff and strict Mypy for three source files passed.
[Execution and check evidence](../../reports/m1_predeclared_batch_evidence_20261005_v0.1.0/verification-receipt.json).

```mermaid
flowchart LR
    A[Freeze four new conditions and splits] --> B[Separate reference\nThree native-instrument CPU jobs]
    B --> C[Native dataset\nNoise-off and noisy slots retained]
    C --> D[Whitelist validation export\nNo truth or expected-spectrum arrays]
    D --> E[Submit three recovery tasks\nNo fitting in this step]
    E -.next.-> F[Six fit arms\nNative predictions and residuals]
```

## 2. Frozen design and physical identity

The [joint design](../../configs/simulate/ar_i_m1_followup_joint_v0.1.0.yaml) uses Sobol seed
20261031, base noise seed 20261032 and partition seed 20261033. These integers are reproducibility
identifiers, not acquisition dates. Four points have frozen train/validation/test counts 2/1/1.
The separate fixed reference is assigned to train. Independent interval mapping is an assumption,
not a measured plasma population or a claim of statistical independence from previous designs.

| Parameter | Declared range | Mapping |
|---|---:|---|
| Excitation temperature | 13925.4217458601–20888.13261879015 K | Linear |
| Total effective upper-state column density | 5×10⁹–2×10¹⁰ m⁻² | Log |
| Intrinsic Gaussian standard deviation | 2×10⁻¹¹–3.5×10⁻¹¹ m | Log |
| Source background amplitude | 1.5×10⁴–4.5×10⁴ W m⁻² sr⁻¹ m⁻¹ | Log |
| Response tilt fraction | −0.15–0.15 | Linear |
| Background slope fraction | −0.25–0.35 | Linear |
| Exposure | 0.06–0.16 s | Log |

No ranges or conditions are tuned after observing outcomes. Physical-group identity uses the same
source context and six physical/shape parameters; instruments, exposures and noise aliases do not
create additional physical groups. Exact identity comparison against the earlier four-point and
sixteen-point batches admits only the common train reference as overlap: 21 prior groups plus four
new groups gives a logical union of 25. This is an identity count, not retraining, revised test-set
evaluation or a new generalization benchmark.

## 3. Unchanged physics and numerical assumptions

No physical process, atomic data, switch or numerical tolerance is changed.

1. Existing bound Ar I lines and the atomic snapshot feed the existing M1 upper-state population
   and optically thin line-emission model. Excitation temperature is not electron temperature.
   Effective column density supplies an emission scale, not electron density or an unconstrained
   local particle density.
2. Existing intrinsic Gaussian lines and source continuum are combined with the unchanged response
   tilt/background slope formulas. Generic instrument response, line-spread function and native
   pixel integration produce detector counts. Instruments remain on their own grids.
3. Each instrument/condition evaluates the existing coarse and fine source grids under relative
   numerical QC tolerance 1e-3. Agreement checks numerical discretization, not atomic-data accuracy,
   physical completeness or experimental predictive accuracy.
4. Noise-off counts and one existing shot_read realization are saved. Noise seeds are domain
   separated by profile. There are no extra draws or outcome-dependent sample deletions.

Existing physical-data source, version, access date and hash records are retained. No new external
physical data enter this step and prior license/release-review status remains unchanged. Core
quantities use SI; plots only display wavelength in nm.

## 4. Pre-execution budget

| Quantity | Declared ceiling/slots | Meaning |
|---|---:|---|
| Physical groups | 5 | Four new points plus a separate reference |
| Instrument/condition evaluations | 15 | 5×3, not fifteen distinct plasma conditions |
| Coarse/fine forward propagations | 30 | Two propagations per condition evaluation |
| New noise draws | 15 | One noisy row per instrument/condition |
| Saved observation slots | 30 | Fifteen noise-off plus fifteen noisy |
| Prepared recovery tasks | 3 | Frozen validation case joint-0001, one per instrument |
| Future fit-arm slots | 6 | joint_shapes and fixed_shapes per task |
| Optimizer executions in this step | 0 | Generation/submission only |
| Future optimizer-start reservation | 18 | Three tasks × two arms × three bound-derived starts |

The [instrument inventory](../../configs/simulate/ar_i_m1_followup_instruments_v0.1.0.yaml) keeps
sampling-4096, resolution-2048 and narrow-8192 unchanged. Display/fitting uses 650–950 nm air
wavelength; both full-range profiles retain their full native grids. Generic assumptions are not
calibration of an actual device.

## 5. Native dataset adapter and truth isolation

The old automatic analysis entrypoint derives groups/splits from historical recovery indexes. A
new native dataset is not that manifest type. This step adds a
[native dataset adapter](../../src/arspectwin/infer/m1_native_dataset_packets.py), without fabricating
historical recovery metadata or editing frozen analysis algorithms.

Only seven native array keys are accessed: pixel centers/edges, observed counts, sigma, raw usable
mask, exposure and sample indices. The output contains the existing six-field observation contract;
indices only check alignment. targets_SI, cpu_expected_counts and estimate arrays are neither
accessed nor copied. Provenance manifests still identify the simulation source; that metadata is
for auditing, not numerical initialization or scoring. “Truth-free” here means numerical input
isolation, not removal of simulation provenance.

Selection is frozen before CPU outcomes: all validation cases, exactly one shot_read row per
profile. There is no filtering by success, error or fit results. Export checks group, split, global
index, domain row, medium and hashes. Invalid active sigma values are not masked away. Upstream
failure rows become blocked packets; missing/ambiguous rows prevent submission and remain explicit
failed preparation slots.

Existing profile presets supply all task settings. Starts use declared bound fractions 0.25/0.5/0.75;
fixed shapes remain [0, 0.05]. New truth does not tune bounds, starts, windows or weights.

## 6. Artifacts, figure and commands

The [independent batch plan](../../reports/m1_predeclared_simulation_batch_20261005_v0.1.0/batch.plan.json)
is saved with the following artifacts:

| Artifact | Content |
|---|---|
| batch.plan.json | Frozen conditions, prior-group comparison, hashes, budget and selections |
| batch.state.json | Phase, actual results, errors and immutable preparation hashes |
| simulation/ | Existing run-once CPU jobs, native dataset and frozen partition table |
| packets/ | Minimal native observation packets |
| requests/ | Frozen requests derived from the existing presets |
| tasks/ | Submitted recovery tasks; future outputs governed by each task validator |
| task-input-queue.manifest.json | Complete slots and submission-time state snapshots |
| native-case-overview.png | Actual saved native spectra for three instruments |

![New CPU spectra](../../reports/m1_predeclared_simulation_batch_20261005_v0.1.0/native-case-overview.png)

Rows are instruments, columns are 650–950 nm and the 749.5–752.5 nm line detail. Four colors identify
new joint points; the dashed black curve is the separate reference. The vertical axis is counts per
native pixel divided by exposure, not spectral radiance density or background-subtracted line
intensity. Pixel widths, response and background remain in the signal; cross-instrument vertical
values cannot directly be interpreted as a plasma-radiation change. Plotting uses saved noise-off
observations, without interpolation, new forward evaluation or fitting.
Lines between native pixels only guide the eye; they add no samples. Triangular appearances on
coarse pixel grids are not newly estimated intrinsic line shapes.

```powershell
# Read-only admission; no output directory or forward evaluation
.venv/Scripts/python -m workflows.run_simulation_batch plan reports/my_new_batch
# Freeze and submit CPU jobs; no evaluation yet, destination must not exist
.venv/Scripts/python -m workflows.run_simulation_batch prepare reports/my_new_batch
# Run once and prepare recovery inputs; no fitting
.venv/Scripts/python -m workflows.run_simulation_batch run reports/my_new_batch
# Inspect saved preparation state without scientific computation
.venv/Scripts/python -m workflows.run_simulation_batch status reports/my_new_batch
```

Reusing the same design is a workflow reproduction, not another four unique physical groups.
Additional conditions require a new declaration and updated prior-batch list before admission.
Existing output is never overwritten; failed batches are not automatically retried.

## 7. Tests, management and next step

New focused tests were first run to the expected missing-module failure, then implemented. Explicit
nonphysical arrays/structural stubs test forbidden truth access, retained failures, index/split/hash
drift, admission budgets, exclusive execution and queue semantics. These are software contracts,
not physical validation. Actual CPU generation retains existing numerical QC; execution evidence
is saved separately and unexecuted work is not labeled validated.

Plans and preparation queues are immutable. Task directories can receive later fit results under
their own validators. submitted is a submission-time snapshot, not a future current-status claim.
Earlier batches, services, recovery manifests and trained models are not changed.

Next: run the three prepared tasks through existing CPU/performance-backend admission and two-arm
recovery; save native predictions, residuals, estimates and failures. A separate metadata bridge
must connect their saved results using the actual native dataset identity; the historical analysis
entrypoint coupling is not resolved by pretending that preparation is completed analysis.
