# New native simulation batch: two-arm recovery and paired saved results

Updated: 2026-10-05. [中文版本](m1_native_batch_recovery.zh.md).

## Purpose and position

The previous step generated four joint points plus a separate reference, thirty native observations
for three instruments, and three minimal recovery tasks for validation case joint-0001. This step
executes those tasks, saves estimates/predictions/residuals and connects paired comparison using the
actual native dataset identity. Existing physics, bounds, starts, tolerances and scientific kernels
remain unchanged. No new operating conditions or noise samples are generated.

The [execution state](../../reports/m1_native_batch_recovery_20261005_v0.1.0/execution.state.json) is
authoritative for this run. The earlier preparation queue keeps historical submitted snapshots;
current status belongs to each task's own directory, not those snapshots.

Actual execution and comparison completed: all three tasks are completed and all six arms have
saved estimates, with three converged and three boundary_limited records. Numerical failure slots
are zero; no arm exceeds the unchanged start-disagreement threshold. Actual work is 30 CPU
propagations, eighteen optimizer starts and zero noise draws, with complete counts. Recorded task
durations sum to 632.90 seconds, about 10 minutes 33 seconds, not total development/end-to-end time.

| Instrument | Fitted pixels | joint_shapes status / residual RMS | fixed_shapes status / residual RMS |
|---|---:|---|---|
| sampling-4096 | 1365 | converged / 1.00743 | converged / 1.05937 |
| resolution-2048 | 683 | boundary_limited / 0.984833 | boundary_limited / 1.07514 |
| narrow-8192 | 8192 | converged / 1.01990 | boundary_limited / 1.04107 |

Both resolution-2048 arms reach the declared temperature upper bound; the narrow-8192 fixed arm
reaches the background-amplitude lower bound. Restrictions are not relabeled ordinary convergence
or numerical failure. All backends are admitted. Across eighteen declared probes, maximum relative
L2 difference is 1.8173e-4 and maximum active relative difference is 1.3914e-3, below unchanged gates.
Comparison rebuilt three saved-corner backends; guards recorded zero CPU/optimizer calls and zero
native truth-array accesses. Thirty-seven scoped/regression tests, Ruff and strict Mypy for three
source files passed.
[Execution and check evidence](../../reports/m1_native_batch_recovery_evidence_20261005_v0.1.0/verification-receipt.json).

```mermaid
flowchart LR
    A[Three previously submitted tasks] --> B[Freeze 30/18/0 execution budget]
    B --> C[Per-instrument CPU/backend admission]
    C --> D[Joint-shape arm\nFixed-shape arm]
    D --> E[Save estimates and native predictions\nRetain failures, boundaries and start disagreement]
    E --> F[Join native index and frozen partition]
    F --> G[Bilingual comparison\nSI CSV and residual figure]
```

## 1. Two fitting arms

Parameter order remains excitation temperature, effective total upper-state column density,
intrinsic Gaussian standard deviation, source background amplitude, response tilt and background
slope. Positive parameters use existing log coordinates; shape parameters keep their original
bounded coordinates. Public results use SI. Excitation temperature is not electron temperature;
effective column density is not electron density.

| Arm | Free parameters | Fixed parameters | Purpose |
|---|---|---|---|
| joint_shapes | All six | None | Allow response/background shape to explain observations |
| fixed_shapes | First four | Last two at [0, 0.05] | Expose effects of the frozen shape assumption |

Both arms use the same saved observation, exposure, native mask, window and bounds. Starts remain
bound fractions 0.25/0.5/0.75, not truth or earlier estimates. Outcomes do not trigger sample removal,
wider bounds, new starts or retries.

The unchanged weighted least-squares objective is

\[
\chi^2(\theta)=\sum_{i\in M}
\left[\frac{f_i(\theta,t_{\rm exp})-y_i}{\sigma_i}\right]^2.
\]

M is the original usable mask intersected with the 650–950 nm geometry window; y is native observed
counts, f is the instrument-pixel prediction and sigma is the saved count standard deviation.
There is no re-estimated sigma, interpolation, background subtraction or residual-outlier deletion.
Invalid active weights retain the original task module's explicit failure behavior.

## 2. Admission before optimization

The existing performance backend uses the frozen line operator and bilinear continuum basis.
Each instrument builds four CPU continuum corners, then compares six unique bound-derived points:
three declared starts and their fixed-shape variants. Exposure comes from the saved observation;
probe points do not use its truth.

Unchanged tolerances are relative signal L2 ≤1e-3 and active maximum relative signal difference
≤7e-3. Admission is saved before the first optimizer call. A failed probe retains
backend_not_admitted arm slots; tolerances are not weakened to continue fitting. Finite-probe
agreement does not establish continuous-domain agreement, physical completeness or identifiability.

| Work | Declared budget | Meaning |
|---|---:|---|
| CPU propagations | 30 | Three tasks × (four continuum corners + six probes) |
| Optimizer starts | 18 | Three tasks × two arms × three starts |
| New noise draws | 0 | Fit the existing observations |
| Fit-arm records | 6 | Retain all arms, including failures |

The [execution workflow](../../workflows/run_prepared_native_tasks.py) checks sources, untouched
submission states and the budget before running. Work is recorded from each task ledger. Unknown
partial work or budget overrun stops subsequent calculation and preserves remaining declared slots;
unknown work is not assumed zero. Existing per-task run-once protection is retained.
Eighteen counts optimizer starts, not all residual, Jacobian or performance-backend prediction calls.

## 3. Native provenance join

The old paired-comparison entrypoint expects historical recovery arm/global_sample_index fields.
The source here is a native simulation dataset, not that manifest. The new
[native batch comparison](../../src/arspectwin/infer/m1_native_batch_comparison.py) joins actual
sample_index across the packet, native sample records, predeclared selection and frozen partition,
checking profile, case, group, split and unique noisy-row identity. It reads identity/status metadata,
not case truth or native dataset truth/expected-spectrum arrays. Complete source provenance remains.

Comparison reads saved observation/prediction/mask arrays, computes masked standardized residuals,
and checks their squared sum against saved chi-square. Each completed task has one read-only saved
result replay using saved continuum corners: no new CPU propagation or optimization. Unrun and
failed arms retain explicit status and null diagnostics, without invented estimates or predictions.

Existing report formatters, plotting and objective diagnostics are reused unchanged. The new code
removes the source-index coupling, not the scientific algorithms.

## 4. Artifacts and interpretation

- [Chinese results](../../reports/m1_native_batch_comparison_20261005_v0.1.0/comparison.zh.md)
- [English results](../../reports/m1_native_batch_comparison_20261005_v0.1.0/comparison.en.md)
- [Six-arm estimates and residual CSV](../../reports/m1_native_batch_comparison_20261005_v0.1.0/native-fit-summary-SI.csv)
- [Full source/status manifest](../../reports/m1_native_batch_comparison_20261005_v0.1.0/comparison.manifest.json)

![Native predictions and residuals](../../reports/m1_native_batch_comparison_20261005_v0.1.0/native-instrument-comparison.png)

Each row is an instrument. Left panels show saved observations and both predictions as count rate
per native pixel; right panels show dimensionless weighted residuals on active pixels. Native grids
and resolution remain independent; instruments are not forcibly aligned. Pixel count rate is not
spectral radiance density and cannot directly rank physical radiation across different instruments.

Chi-square per valid pixel is a residual diagnostic, not degrees-of-freedom-adjusted reduced
chi-square or parameter accuracy. More flexible joint shapes can reduce residuals without proving
physical correctness. Fixed shapes can converge by compensating with temperature, column density
or background amplitude. Convergence, interior solutions and consistent starts do not provide
confidence intervals or global identifiability.

## 5. Commands and management

```powershell
# Check inputs and create a new execution plan; no fitting yet
.venv/Scripts/python -m workflows.run_prepared_native_tasks prepare reports/my_recovery_run
# Run the frozen plan; each original task can run only once
.venv/Scripts/python -m workflows.run_prepared_native_tasks run reports/my_recovery_run
# Inspect the execution ledger without scientific computation
.venv/Scripts/python -m workflows.run_prepared_native_tasks status reports/my_recovery_run
# Produce a separate comparison from saved task results
.venv/Scripts/python -m workflows.report_native_batch_comparison reports/m1_predeclared_simulation_batch_20261005_v0.1.0 reports/my_comparison
```

After completion, prepare cannot reuse the already-executed tasks. Copying an execution directory
does not reset per-task run-once protection. Commands illustrate the workflow, not a request to rerun
this batch. Earlier preparation snapshots remain unchanged, current task ledgers update and comparison
is saved separately. No external atomic, cross-section, calibration or experimental data are added.

New tests use explicitly nonphysical structures/arrays for native identity joins, objective replay,
budget ceilings, unknown partial work and failed/unrun arm retention. These contracts are not
physical-data validation.

Next: use the six newly saved fit endpoints for bounded finite-parameter prediction/residual checks,
identify compensation directions and register this group in the existing read-only inventory.
Declare bounds and work budgets first, do not refit old tasks, and do not treat one validation group
as a complete generalization evaluation.
