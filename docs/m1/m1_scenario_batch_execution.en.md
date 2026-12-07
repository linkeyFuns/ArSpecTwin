# M1 temperature × velocity-width execution and results (step 136)

Date: 2026-10-08. Chinese counterpart: [中文](m1_scenario_batch_execution.zh.md).
Execution design: [step 135 finite batch](m1_scenario_batch.en.md).

## 1. Outcome and purpose

The three prepared children were explicitly executed once; the aggregate status is completed.
This run generated six new source points and18 native4096-pixel observations, completing36 paired
model branches and108 optimizer starts. All36 branches converged in the interior;all108 starts
have optimizer_converged status. All12 preselected noise-off model endpoints passed CPU
agreement checks. Aggregate duration was552.630s,approximately9min13s.

The purpose is to move from a single-scenario loop to finite parameter comparisons under common
source-brightness parameters,instrument,exposure policies and recovery settings. Existing science
was reused with no added physical processes,atomic data,training or raised budgets. Archived
steps129/133 were not executed.

Deliverables: [English saved report](../../reports/m1_local_batch_comparison_20261008_v0.1.1/index.en.html) /
[中文保存报告](../../reports/m1_local_batch_comparison_20261008_v0.1.1/index.zh.html).
There are four PNG/SVG sets,four CSV tables,complete comparison JSON and bilingual HTML/Markdown
indexes:18 files. The scientific batch separately seals82 files. Rendering does not add files inside
sealed scientific tasks.

## 2. Method and scope

```mermaid
flowchart LR
    A[Frozen3temperatures×2widths / 697source bindings] --> B[CPU versus fast source generation]
    B --> C[40k execution / retain infeasible60k controls]
    C --> D[Off+two shot/read observations per point]
    D --> E[Observation-only recovery / two laws×three starts]
    E --> F[Post-fit synthetic scoring / 12selected off CPU endpoints]
    F --> G[Seal terminal results / saved-only comparison and bilingual reports]
```

Excitation temperatures are14500,16500 and19000K;each has velocity standard deviations9000 and
11500m/s. Total upper-state column density1.10×10¹⁰m⁻²,background amplitude30000W·m⁻²·sr⁻¹·m⁻¹,
response tilt0.04 and background slope0.10 are fixed. Seeds are2026100851,2026100852 and2026100853.
The nominal linear detector remains200–1100nm,4096 air-wavelength pixels and a0.10nm Gaussian
instrumental profile. Recovery uses650–950nm and1365 fit pixels per observation. This is a selected
Ar I/M1 synthetic model,not a complete model of all species throughout the OES wavelength range.

Children execute sequentially once,no retries,resume or automatic grid expansion. Source bindings
are checked before/after execution,and terminal inputs,directory identity and complete inventories
are verified. Synthetic truth is withheld from recovery initialization and used only for post-fit
scoring. Constant-wavelength widths have units m;constant-velocity widths have units m/s. CSV
keeps these distinct and does not call a wavelength width a velocity standard deviation.

## 3. Actual work and exposure

| Temperature / K | Actual optimization forward calls | Ceiling | Child duration / s | Status |
|---:|---:|---:|---:|---|
| 14500 | 2143 | 14400 | 169.608 | completed |
| 16500 | 2115 | 14400 | 169.828 | completed |
| 19000 | 2047 | 14400 | 169.814 | completed |
| Batch | 6305 | 43200 | 552.630 | completed |

Aggregate duration includes coordination,source verification and sealing,so exceeds the sum of
child durations.

| Counter | Actual | Ceiling |
|---|---:|---:|
| Backend builds | 3 | 3 |
| Generation CPU propagations | 6 | 6 |
| Generation fast predictions | 6 | 6 |
| Scaled mean rows | 6 | 6 |
| Noise draws | 12 | 12 |
| Optimizer attempts | 108 | 108 |
| Optimization forward calls | 6305 | 43200 |
| Preselected endpoint CPU propagations | 12 | 12 |
| Full CPU propagations (generation+endpoint) | 18 | 18 |

All six40k execution plans selected0.4s. All six60k controls retained infeasible_interval.
Their minimum exposure requirements were approximately0.536–0.555s,while full-well/noise margins
allowed maxima approximately0.462–0.479s. At each point,the minimum exceeds the maximum;
lengthening exposure cannot satisfy both constraints. These are retained infeasible controls,not
missing executions or suppressed failures.

Across six sources,the largest CPU/fast relative L2 was7.0884×10⁻⁵,and the largest active-pixel
relative difference was7.2068×10⁻⁴,below the existing1×10⁻³/7×10⁻³ tolerances. All12 preselected
noise-off model endpoints also passed CPU checks. These verify agreement of the discrete CPU and
fast paths,not completeness of the physical model. Noisy endpoints were not independently CPU
checked and cannot inherit the noise-off pass count.

## 4. Noise-off recovery and noisy limitations

The following table contains only noise-off observations and the constant-velocity law matching
the generation model.

| Declared T_exc / K | Declared σ_v / m/s | Recovered T_exc / K | Recovered σ_v / m/s |
|---:|---:|---:|---:|
| 14500 | 9000 | 14500.013 | 9008.148 |
| 14500 | 11500 | 14500.009 | 11506.438 |
| 16500 | 9000 | 16500.017 | 9008.162 |
| 16500 | 11500 | 16500.012 | 11506.448 |
| 19000 | 9000 | 19000.022 | 9008.175 |
| 19000 | 11500 | 19000.015 | 11506.458 |

The six noise-off matched fits had maximum absolute temperature error0.02197K and maximum
absolute relative velocity-sigma error0.09084%. These are synthetic design errors under a fixed
nominal model,not guarantees of experimental accuracy. Velocity error is not exactly zero.

For12 noisy matched fits,the maximum absolute temperature error was1439.824K:draw1 at
16500K/9000m/s recovered17939.824K. Maximum absolute relative velocity-sigma error was1.7052%:
draw2 at19000K/11500m/s recovered11696.093m/s. All fits converged,but not every parameter was
accurately recovered. Two noisy draws per point do not support confidence intervals,coverage
claims,temperature-trend conclusions or reliable model-selection guarantees.

Models use the same observation,weights and mask to compute
Δχ²=χ²(constant wavelength)−χ²(constant velocity). All18 pairs have finite costs;17 differences
are positive and one negative. The negative case is16500K/9000m/s,draw1,Δχ²≈−4.96717:the
wavelength-law fit had lower cost for this noise realization. It remains in the report. Other
positive differences do not justify discarding it or interpreting Δχ² as model probability.

## 5. Reading the four figures

### Common-reference spectra

![Reference spectra](../../reports/m1_local_batch_comparison_20261008_v0.1.1/reference-spectra.png)

Rows distinguish9000/11500m/s;colors distinguish temperatures. Left panels show the recovery band,
right panels native pixels around811.5nm. Curves are saved CPU expected means at a common0.1s
exposure,including dark counts,not0.4s noisy observations or continuous intrinsic spectra. Stairs
use original native edges,without interpolation or forward replay.

### Relative temperature response

![Temperature response](../../reports/m1_local_batch_comparison_20261008_v0.1.1/temperature-response.png)

Each width references14500K. Displayed native pixels lie inside the fit band and have reference
counts at least1% of the reference peak:24/25 display pixels for9000/11500m/s. This is not a
replacement for the1365-pixel recovery mask. The ordinate is relative expected-count change at
the same pixel,not CPU/fast agreement error. On these display subsets,19000K versus14500K has
relative L2 approximately1.822%/1.819% and maximum pixel relative changes6.028%/6.024%.
Nearly overlapping absolute curves therefore do not mean temperature was unchanged. These
display metrics do not directly determine identifiability or confidence intervals.

### Matched-law errors and paired costs

![Recovery errors](../../reports/m1_local_batch_comparison_20261008_v0.1.1/matched-recovery-errors.png)

Blue circles are noise-off,orange crosses noisy. Small horizontal offsets improve visibility without
changing declared temperatures. Top panels show signed temperature errors;bottom panels matched
velocity-sigma relative errors. Zero lines are not confidence bounds.

![Paired costs](../../reports/m1_local_batch_comparison_20261008_v0.1.1/paired-cost-differences.png)

Negative cost differences are retained. Positive differences indicate lower velocity-law cost for
this local fit,not global optimality or probability that a physical model is true. T_exc is not electron
temperature;σ_v is not mean flow or directly gas temperature.

## 6. Software delivery,verification and next step

A new saved-result renderer and independent command leave frozen scientific kernels unchanged.
It verifies common instrument,fixed source parameters,policies,widths,native geometry,wavelength
medium and reference exposure before array decoding. Inconsistent inputs are rejected rather
than converted/interpolated. The final report decodes six saved NPZ files and adds zero CPU or
optimization calls. Layout draftv0.1.0 is retained,not overwritten;its generator subsequently
changed,so it is not a valid current-source delivery. Delivery isv0.1.1. All four PNGs were visually
inspected;there was no independent browser HTML-layout review.
The initial focused run had four failures/six passes because the old software fixture lacked original
task/instrument metadata. The fixture,not scientific inputs/results,was repaired. Final10 tests
passed in235.34s;strict checks on two sources and Ruff passed. Both prior archive-state pins and
the preparation receipt remain unchanged. See the [execution receipt](../../reports/m1_local_batch_execution_evidence_20261008_v0.1.0/execution-receipt.json).

```powershell
# Read terminal state only; a completed batch cannot run again
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch status reports/m1_local_batch_20261008_v0.1.0
.venv/Scripts/python.exe -X utf8 -m workflows.render_scenario_batch status reports/m1_local_batch_comparison_20261008_v0.1.1
```

Overall:local independence,the single-case loop,actual finite-scan execution and cross-scenario
reporting are complete. Next:register the three terminal children and batch comparison in local
read-only platform navigation,tables and figures so old/new results can be compared through one
entry point. Do not rerun this batch or archived cases.
