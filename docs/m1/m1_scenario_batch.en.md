# M1 finite recipe batches and aggregate budgets (step 135)

Date: 2026-10-08. Version: v0.1.0. Chinese counterpart: [中文](m1_scenario_batch.zh.md).

This records the step135 preparation snapshot. Step136 has completed scientific execution;
see the [execution and results guide](m1_scenario_batch_execution.en.md) for current outcomes.
The original preparation receipt is retained unchanged.

## 1. Delivered scope

A finite-batch coordinator now groups explicit recipes into independent, non-replayable child
tasks. Interfaces cover budget preview, calculation-free preparation, explicit sequential execution,
integrity inspection and cross-scenario JSON summaries. This step actually prepares three recipes
with six source points; all scientific execution counters remain zero. Execution contracts were
tested with software fixtures, not with a new scientific run of this batch.

Completed steps 129 and 133 are not included in the batch execution list or replayed. The step 134
catalogue, service entry and frozen archives are unchanged. The 16500 K recipe has the same source
parameters as step 133, but new seeds and a new directory: it is a predeclared middle point of this
temperature comparison, not a recycled observation presented as a new result.

## 2. Finite design

The base is `configs/simulate/ar_i_m1_scenario_pipeline_v0.1.0.yaml`, hash-bound in the request.
The new request is `configs/simulate/ar_i_m1_scenario_batch_stage135_v0.1.0.yaml`.
There is no automatic grid expansion: at most eight recipes, at most four widths per recipe,
and the inherited per-task ceilings must still be satisfied.

| Recipe | Excitation temperature T_exc / K | Velocity standard deviations σ_v / m·s⁻¹ | Seed |
|---|---:|---|---:|
| local-T14500-stage135 | 14500 | 9000, 11500 | 2026100851 |
| local-T16500-stage135 | 16500 | 9000, 11500 | 2026100852 |
| local-T19000-stage135 | 19000 | 9000, 11500 | 2026100853 |

Fixed parameters: total upper-state column density 1.10×10¹⁰ m⁻², background amplitude
30000 W·m⁻²·sr⁻¹·m⁻¹, response tilt 0.04 and background slope 0.10. Each source point declares
one noise-off observation and two shot/read-noise realizations. Child seeds must differ. This is a
reproducible random-stream design, not a proof of statistical independence.

Every parameter must be strictly inside the existing recovery support. The selected Ar I lines,
M1 excitation distribution, intrinsic Gaussian profiles and generic instrument are reused without
new collisional, transport or other-species processes. T_exc is an excitation-distribution parameter,
not electron temperature. σ_v is a line-of-sight velocity standard deviation, not directly gas
temperature or mean flow. The instrument remains 200–1100 nm, 4096 air-wavelength pixels and a
0.10 nm Gaussian instrumental profile; recovery remains restricted to 650–950 nm. Wavelength
coverage does not imply that all emitting species in that range have been modelled.

## 3. Budget derivation

Each recipe has two source points × three observations = six observations. Each observation fits
constant-velocity and constant-wavelength models, each with three starts. This gives 12 branches
and 36 starts per recipe, or 18 observations, 36 branches and 108 starts for the batch.
At most 400 optimization forward calls per start gives 108×400=43200: a ceiling, not a predicted
actual count.

| Counter | Per-recipe worst-case ceiling | Batch worst-case ceiling | Actual this step |
|---|---:|---:|---:|
| Backend builds | 1 | 3 | 0 |
| Generation CPU propagations | 2 | 6 | 0 |
| Generation fast predictions | 2 | 6 | 0 |
| Scaled mean rows | 2 | 6 | 0 |
| Noise draws | 4 | 12 | 0 |
| Optimizer starts | 36 | 108 | 0 |
| Optimization forward calls | 14400 | 43200 | 0 |
| Preselected endpoint CPU propagations | 4 | 12 | 0 |
| Full CPU propagations (generation + endpoint) | 6 | 18 | 0 |

Only both models for noise-off observations are preselected for endpoint CPU checking:
six source points × two models = 12 endpoints. Noisy branches do not automatically receive
independent CPU checks. The existing 40k execution and 60k control exposure policies are retained;
preparation validates declarations without asserting exposure feasibility at new source points.
Per-task ceilings are not raised. The aggregate ceiling is checked before allocating output.

## 4. Organization and lifecycle

```mermaid
flowchart TD
    A[Finite request / pinned base configuration] --> B[Per-recipe support and budget validation]
    B --> C[Aggregate budget versus declared ceilings]
    C --> D[Freeze batch inputs and three prepared children]
    D --> E[Explicit run / exclusive one-time claim]
    E --> F[Child 1 → Child 2 → Child 3]
    F --> G[Read sealed JSON / cross-scenario summary]
    F --> H[Failure or interruption / retain results / leave later children untouched]
```

Actual directory: `reports/m1_local_batch_20261008_v0.1.0`.

```text
m1_local_batch_20261008_v0.1.0/
  scenario-batch.inputs.json          # Frozen recipes, aggregate budget and source hashes
  scenario-batch.state.json           # Lifecycle, child counters and file inventory
  configs/                           # Three derived child configurations
  runs/
    local-T14500-stage135/            # Separate inputs/state; spectra and reports after execution
    local-T16500-stage135/
    local-T19000-stage135/
  batch-runner.claim.json             # Explicit-run claim; never delete it for replay
  scenario-batch.summary.json         # Saved at execution termination; read-only summary works before run
```

Only source state, widths, seed and task identity may vary; all other settings inherit the base.
Children retain CPU generation, exposure planning, sampling and observation-only paired recovery.
Synthetic truth is used for generation and post-fit scoring, never recovery initialization.

Only a prepared batch may execute. Both batch and child claims are run-once. Terminal tasks cannot
retry or resume. The first failed child stops later execution: completed results remain, later
children still show prepared, but a failed batch cannot implicitly resume them. A changed plan
requires a new explicit request and fresh directory. Interrupted preparation retains partial artifacts
as preparation_failed and does not automatically delete user data.

Ordinary failures retain actual counters. Unverifiable child counters are null with
`counter_accounting_complete=false`. The sum of known counts is then not a complete total and
must not be interpreted as zero work. Summaries withhold unverified child reports. Hard process
termination or filesystem write failures cannot guarantee a complete final checkpoint; mismatched
inventories are rejected, not automatically repaired. While a child is writing files, whole-batch
inspection may temporarily reject inventory differences. This interface is not live progress streaming.

## 5. Commands and result interface

Run from the current project root; no PowerShell execution-policy change is required.

```powershell
# Preview only: no batch output directory and no physical calculation
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch preview configs/simulate/ar_i_m1_scenario_batch_stage135_v0.1.0.yaml

# Preparation example only: this step already prepared its actual directory; output must be fresh
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch prepare configs/simulate/ar_i_m1_scenario_batch_stage135_v0.1.0.yaml reports/my_new_batch

# Read the actual prepared batch without starting execution
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch status reports/m1_local_batch_20261008_v0.1.0
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch summary reports/m1_local_batch_20261008_v0.1.0

# Future explicit single execution: not executed in this step
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch run reports/m1_local_batch_20261008_v0.1.0
```

Summary JSON retains each recipe's source state, seed, declared observation/branch denominators,
ready observations, branch states, declared/saved endpoint checks, exposure plans including
infeasible cases, duration, actual/budget counters, paired model cost differences, fitted parameters
and units, per-observation synthetic errors and saved-report paths. Noise-off and stochastic rows
remain separate; failed and unexecuted children are not dropped. No confidence intervals, model
probabilities or global-minimum guarantee are added. Summarization reads JSON only, never decodes
NPZ arrays or recalculates spectra. Future charts and comparison pages can consume it; these
pages are not implemented in this step.

## 6. Verification and next step

Contracts cover insufficient aggregate/per-task budgets, support violations, duplicate IDs/seeds,
unknown fields, source/output drift, existing claims, run-once execution, fail-fast ordering,
partial preparation, interruption sealing, retained limits, counter overruns and integrity failures.
Small-array fixtures validate software coordination, not new physical accuracy.
Final verification:34 focused tests passed in126.01s,strict checks on two source files and Ruff
passed. All697 actual source bindings are local. The batch seals11 files with no execution claims
or NPZ files. Actual read-only summarization passed with NPZ decoding forbidden. Both prior
archive-state hashes match before/after;the step134 full50-file audit was not repeated. See the
[preparation receipt](../../reports/m1_local_batch_evidence_20261008_v0.1.0/preparation-receipt.json).

Next: explicitly execute this finite batch once, generate actual spectra and recoveries at all six
source points, and use saved summaries for temperature×width comparisons of exposure feasibility
and noise-off/noisy recovery errors. Report actual counts and retained states; preparation ceilings
and fixture results are not substitutes for scientific execution.
