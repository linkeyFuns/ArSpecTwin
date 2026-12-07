# M1 new validation batch and run-once end-to-end execution

Updated: 2026-10-05. [中文版本](m1_validation_followup.zh.md).

## 1. Purpose

The preceding stage completed fitting and finite-change diagnostics for a new simulation group.
This stage adds another seeded joint design, actually generates spectra, and connects observation
tasks, paired fitting, native comparison, finite-change analysis and four-group saved registration
through a single run-once entry. Historical validation groups are reused, not recomputed.

Authoritative records are the [whole-run plan](../../reports/m1_validation_followup_20261005_v0.1.0/followup.plan.json)
and [whole-run state](../../reports/m1_validation_followup_20261005_v0.1.0/followup.state.json).
Budgets are pre-execution upper bounds, not completion evidence. Overall and individual stage
states must be distinguished.

All six scientific phases actually completed in 1124.92 s, approximately 18 min 45 s, excluding
coding and documentation. Fifteen instrument cases and thirty spectra were successfully retained.
All six fitted arms converged without boundaries or threshold-exceeding multistart disagreement.
Complete ledgers record sixty CPU propagations, eighteen optimizer starts, fifteen noise draws
and 174 post-fit analysis predictions, within budget. Four-group registration contains 24 fit
slots and 216 path points; the three historical groups were not recomputed.

```mermaid
flowchart LR
    P[Freeze four new cases<br/>splits, sources, protocol and budget] --> S[Three-instrument CPU spectra<br/>coarse/fine grids and noisy observations]
    S --> O[Preselected validation joint-0002<br/>three truth-free tasks]
    O --> R[Three instruments, two fitted arms<br/>boundaries and failures retained]
    R --> C[Native predictions, residuals and SI estimates]
    C --> A[Local derivatives and fixed finite paths<br/>no reoptimization]
    A --> Q[Three saved groups plus new group<br/>four-group registration]
    Q --> F[Saved spectral figures<br/>bilingual documentation and logs]
```

## 2. Frozen design and selection

The new [joint configuration](../../configs/simulate/ar_i_m1_independent_joint_v0.1.0.yaml) uses Sobol
seed `20261101`, base noise seed `20261102` and partition seed `20261103`. These are reproducibility
integers, not acquisition dates. Group identity combines physical-source context and the six
physical/shape parameters; instrument, noise and exposure aliases do not create independent groups.

Four joint points retain train/validation/test counts 2/1/1 plus a separate fixed train reference.
The precomputed split assigns reference, joint-0000 and joint-0001 to train, joint-0002 to validation
and joint-0003 to test. Every declared validation observation is fitted, without outcome ranking.
The test case is simulated and preserved but not fitted or used for model evaluation in this stage.

Exact group identity against the three declared prior designs gives a planned logical union of
25 → 29 groups, with only the fixed train reference shared. This is duplicate exclusion, not proof
of IID independence, continuous-domain coverage or generalization accuracy. The reference is
actually regenerated for within-batch comparison but counted once in the logical union.

| Parameter | Unchanged range | Design mapping |
|---|---:|---|
| Excitation temperature | 13925.4217458601–20888.13261879015 K | Linear |
| Total effective upper-state column density | 5×10⁹–2×10¹⁰ m⁻² | Log |
| Intrinsic Gaussian standard deviation | 2×10⁻¹¹–3.5×10⁻¹¹ m | Log |
| Source background amplitude | 1.5×10⁴–4.5×10⁴ W·m⁻²·sr⁻¹·m⁻¹ | Log |
| Response tilt | −0.15–0.15 | Linear |
| Background slope | −0.25–0.35 | Linear |
| Exposure | 0.06–0.16 s | Log |

Ranges, mappings, lines and instruments were not tuned from prior outcomes. Excitation temperature
is not electron temperature; effective upper-state column density is not electron density.

## 3. Unchanged scientific methods

The source uses the existing provenance-bound Ar I snapshot, line selection and M1 optically thin
emission model, plus the existing smooth source continuum. The general instrument chain applies
response, ILSF, native pixel integration, exposure, dark counts and detector sampling. Its outputs
are native pixel counts, not directly comparable source spectral-radiance densities.

Instruments remain sampling-4096, resolution-2048 and narrow-8192; see the
[instrument plan](../../configs/simulate/ar_i_m1_independent_instruments_v0.1.0.yaml).
Each has five cases, with one noise-off and one shot/read observation per case: thirty spectra.
CPU generation uses the original coarse grid and one doubled refinement, keeping relative L2
tolerance `1e-3` and preserving failures. No physical process, atomic constant, cross-section,
experimental spectrum or measured calibration is introduced.

The new batch actually saved fifteen ready cases and thirty sampled observations, with no task
preparation failures. This new noise-off native-count-rate overview includes a 750–752 nm detail.
Pixel widths and ILSFs differ, so single-pixel peak heights are not equivalent source radiances or
instrument-performance rankings.

![Actual new CPU spectra](../../reports/m1_validation_followup_20261005_v0.1.0/batch/native-case-overview.png)

Observation export admits counts, pixel axes, masks, sigma, exposure and identity only. Saved
truth and CPU expected arrays cannot initialize or score the fit. Three preset starts per task
are retained; joint_shapes has six free parameters, while fixed_shapes has four with shape values
`[0,0.05]`. Each instrument constructs four CPU continuum corners and six unchanged admission
probes before optimization. Tolerances remain relative L2 `1e-3` and active maximum relative
difference `7e-3`.

Diagnostics use saved backends/endpoints, bounded two-step derivatives and SVD. The nine finite
steps and 5% linearity limit are identical to the preceding batch. Boundaries use inward stencils;
infeasible coordinates are not clipped, fixed shapes are not released and paths are not optimized.
Local rank, finite error and fit convergence are distinct and do not establish confidence intervals.

## 4. Whole-run orchestration and accounting

Individual stages already existed, but manual handoffs could omit tasks or confuse submitted with
completed states. The new [run_validation_followup.py](../../workflows/run_validation_followup.py)
handles handoffs and bookkeeping only, without rewriting propagation, optimization or derivatives.
Before the first CPU call it freezes configurations, sources, selected validation identity,
destination directories and budgets, checking the three saved group identities and the zero
registration-compute budget.

Stage order is simulation → recovery → comparison → analysis → registration → figures.
Sources are checked before each stage; results, completed stages and remaining stages are saved.
Drift blocks execution before the whole-run claim. Failed or incomplete stages retain artifacts
and unexecuted downstream slots, without retries or treating unknown work as zero. Existing roots,
claims and historical fits cannot be overwritten or rerun.

| Work | Pre-execution maximum | Definition |
|---|---:|---|
| New instrument cases | 15 | Three instruments × five cases |
| Generation CPU propagations | 30 | One coarse and one fine evaluation per case |
| Recovery admission CPU propagations | 30 | Four corners plus six probes per task |
| Total CPU propagations | 60 | Not fifteen case evaluations |
| Optimizer starts | 18 | Three tasks × two arms × three starts |
| New noise draws | 15 | One noisy realization per instrument case |
| Post-fit analysis predictions | 174 | 126 derivative plus at most 48 finite predictions |
| Saved registration computation | 0 | Reuse historical and newly saved results |

The 174 prediction budget excludes fit-objective evaluations and saved comparison replay.
CPU propagation and fast prediction counts are not interchangeable. Complete totals require
normally completed phases and complete underlying ledgers; partial failure may leave work unknown.

CLI:

```powershell
.venv/Scripts/python -m workflows.run_validation_followup prepare configs/simulate/ar_i_m1_validation_followup_v0.1.0.yaml reports/m1_validation_followup_20261005_v0.1.0
.venv/Scripts/python -m workflows.run_validation_followup run reports/m1_validation_followup_20261005_v0.1.0
# Read saved status without recomputation:
.venv/Scripts/python -m workflows.run_validation_followup status reports/m1_validation_followup_20261005_v0.1.0
```

This root has already been submitted; do not prepare/run it again. Future batches require new
predeclared configurations and destinations.

## 5. Artifacts and checks

### 5.1 Actual fits and finite changes

| Instrument | Fitting pixels | Joint residual RMS | Fixed residual RMS | Both statuses |
|---|---:|---:|---:|---|
| sampling-4096 | 1365 | 1.018993 | 1.021388 | converged |
| resolution-2048 | 683 | 0.979431 | 0.987221 | converged |
| narrow-8192 | 8192 | 1.019403 | 1.019529 | converged |

These are weighted residual RMS values under saved fixed weights, not reduced χ², parameter
accuracy or experimental precision. Local ranks are 6/6 for joint and 4/4 for fixed arms. Maximum
two-step relative derivative-column change `2.4023e-7` passes the original `0.001` threshold, but
rank and convergence do not replace finite-change inspection.

All 54 slots were feasible: 48 nonzero predictions and six reused baselines, with no infeasible
or numerical-failure points. Thirty-six nonzero points passed the 5% linearity rule and twelve
were outside, with maximum error 13.0721%. Sampling and resolution joint arms exceed the rule at
`±0.05, ±0.1`; narrow joint exceeds it at `±0.1`. Resolution fixed also exceeds it at `±0.1`.
All declared `±0.002, ±0.01` points are within the limit. These are discrete findings, not a
continuous-interval guarantee; steps and thresholds were not retuned.

The resolution fixed arm's weakest direction mainly involves intrinsic width, while fixed arms
of the other two instruments mainly involve excitation temperature. Joint arms continue to show
temperature/response-tilt/background-slope combinations. These are local support-coordinate
spectral compensation directions, not parameter correlations or causal mechanisms. Paths use
the admitted fast model without new pointwise CPU path validation or confidence intervals.

![New-case finite linearity](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/paths/weak-path-linearity.png)

![Actual new-case changes](../../reports/m1_validation_followup_20261005_v0.1.0/figures/native-objectives-and-spectral-changes.png)

Maximum generation coarse/fine relative L2 is `5.6968e-4 < 1e-3`. All three fit backends admitted;
across eighteen predeclared CPU probes, maximum relative L2 is `1.8173e-4` and active maximum
relative difference `1.3914e-3`, within unchanged thresholds. This is declared-point numerical
agreement, not agreement throughout the domain or physical-model completeness.

### 5.2 Verification scope and audit limitation

The whole-run state and subdirectories record progress separately. batch stores CPU spectra and
native data; recovery records task execution; comparison contains SI CSV, native prediction and
residual figures; analysis contains derivatives and all 54 finite candidates; registration stores
the four-group inventory; figures draws saved arrays only. Existing web/launcher configurations
are not switched automatically, and running services are unchanged.

Tests preceded implementation and initially failed because the new entry was missing. Subsequently
44 scoped/neighboring tests passed, including eleven new source, budget, run-once, failure-retention
and unchanged-protocol contracts. Ruff passed two files and strict Mypy the new workflow. No full
repository suite is claimed; algebraic bookkeeping fixtures are not physical data.

Actual execution additionally uses phase-aware guards to distinguish generation, fitting,
comparison replay and analysis. Comparison/analysis require saved corners. New CPU probes and
fitting are prohibited outside recovery; truth arrays are prohibited outside generation.
See the [execution guard receipt](../../reports/m1_validation_followup_evidence_20261005_v0.1.0/execution-guard-receipt.json).
An unfinished or failed run cannot be called verified; its status and observed counters control
the claim.

The runtime harness's final build-count assertion failed: `task._build_backend` caches the
constructor at import time. Patching its defining module and analysis modules did not intercept
that alias. Recovery/comparison constructor counts are consequently unobserved, not measured
zeros; missing calls were not retroactively invented as three measured builds. Scientific
execution remains completed. Original harness/receipt are preserved; the annotated receipt is
`completed_with_instrumentation_limit`, not an all-passed audit.
[Counter reconciliation and saved ledger identities](../../reports/m1_validation_followup_evidence_20261005_v0.1.0/audit-counter-reconciliation.json).

Covered hooks observed eighteen CPU probes, six fit-arm wrapper calls (eighteen internal starts),
1029 recovery native predictions, forty-two saved-comparison replay predictions and 174 analysis
predictions. All six analysis backend builds explicitly used saved corners. Registration/figures
had zero native predictions. Covered forbidden-call/truth-array counters were zero; that is not
a claim that every constructor alias was intercepted.

One independent saved-result hash/arithmetic verification subsequently passed with complete
task validation, prediction, CPU probes and fitting prohibited. It added no scientific work,
refitting or build-count rerun.
[Saved-result verification receipt](../../reports/m1_validation_followup_evidence_20261005_v0.1.0/saved-result-verification-receipt.json).

### 5.3 Direct artifacts

- [English native comparison](../../reports/m1_validation_followup_20261005_v0.1.0/comparison/comparison.en.md) / [Chinese comparison](../../reports/m1_validation_followup_20261005_v0.1.0/comparison/comparison.zh.md).
- [Six-arm SI CSV](../../reports/m1_validation_followup_20261005_v0.1.0/comparison/native-fit-summary-SI.csv).
- [English derivatives](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/sensitivity/local-sensitivity.en.md) / [Chinese derivatives](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/sensitivity/local-sensitivity.zh.md).
- [English 54-point report](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/paths/weak-direction-paths.en.md) / [Chinese paths](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/paths/weak-direction-paths.zh.md).
- [English four-group overview](../../reports/m1_validation_followup_20261005_v0.1.0/registration/analysis-queue.en.md) / [Chinese inventory](../../reports/m1_validation_followup_20261005_v0.1.0/registration/analysis-queue.zh.md).

Four-group registration retains seventeen converged/seven boundary-limited fits, 153 nonzero
predictions, 24 baselines and 39 infeasible points, totaling 216. Source-binding counts are whole
plan 1003, comparison 333, sensitivity 344, paths 354 and saved inventory 656. Binding counts are
not additive group counts. The declared simulation logical union has 29 physical groups, distinct
from these four analysis validation groups; no historical limited/failed slot is deleted.

## 6. Next work

After this batch, export the four validation groups' estimates, native residuals, boundaries and
nonlinearity states under one reporting contract. Preserve each group's fixed exposure and weights
rather than forming pooled accuracy rankings. Then hand the expanded simulation data to existing
learning baselines under frozen partitions, with separately planned training/evaluation and no
test-based tuning.
