# Local new-scenario simulation and recovery report

Step 133, 2026-10-08. Chinese version: [中文](m1_local_scenario_execution.zh.md).

## 1. Outcome and purpose

The fresh post-migration prepared scenario was explicitly executed once in the current workspace.
Its terminal state is `completed`. This generated new CPU expectations, exposure plans, observations,
paired width-law fits, parameter tables and three figure sets; it was not a replay of step 129 or
merely a read of imported results. Physical kernels were unchanged. All 25 files of the historical
case matched their pre-run hashes.

The purpose was to produce a complete new simulation result locally and compare width assumptions.
The method reused frozen atomic data, the nominal instrument and existing support domains:
full CPU generation → exposure planning → sampling → same-observation, same-mask, same-weight
multi-start fitting. Generation truth was read for scoring only after fitting.

[Chinese offline result](../../reports/m1_local_prepared_20261008_v0.1.0/review/index.zh.html) /
[English offline result](../../reports/m1_local_prepared_20261008_v0.1.0/review/index.en.html) /
[Independent execution receipt](../../reports/m1_local_scenario_execution_evidence_20261008_v0.1.0/execution-receipt.json).

## 2. Scenario and physical scope

| Quantity | Setting |
|---|---|
| Excitation temperature | 16,500 K |
| Total upper-state column density | 1.10×10¹⁰ m⁻² |
| Line-of-sight Gaussian velocity sigma | point-000: 9,000 m/s; point-001: 11,500 m/s |
| Source background amplitude | 30,000 W·m⁻²·sr⁻¹·m⁻¹ |
| Response tilt / background slope | 0.04 / 0.10 |
| Random seed | 202610081 |
| Instrument coverage / native pixels | 200–1100 nm / 4096 pixels, air wavelengths |
| Nominal instrument profile | Gaussian ILSF, FWHM 0.10 nm |
| Fit window / usable pixels per observation | 650–950 nm / 1365 |
| Electronics | Read noise 3 counts, full well 65535 counts, 16-bit ADC, linear expectation response |
| Observations | One ideal mean plus two shot/read draws per source point |

This is the existing selected-line Ar I M1 synthetic model, not a complete all-species/transition
catalogue over 200–1100 nm. Excitation temperature characterizes the current upper-state population
model; it is not directly electron temperature. Velocity sigma is not mean flow, and no gas
temperature was inferred. Instrument settings are nominal assumptions, not measured calibration.

The constant-velocity law gives wavelength-dependent Gaussian wavelength widths. The
constant-wavelength law assigns one wavelength sigma to all selected lines. The implementation
retains the existing constant-index air-wavelength approximation, not a new exact dispersion model.
Width errors are converted to a common wavelength-sigma coordinate at the 800 nm display pivot;
metres and metres per second are never directly subtracted.

```mermaid
flowchart LR
    A[Frozen local recipe and 694 sources] --> B[2 CPU source generations]
    B --> C[Exposure plans\nPrimary 0.4 s; control infeasible]
    C --> D[6 native-pixel observations]
    D --> E[2 width laws\n12 branches and 36 starts]
    E --> F[4 preselected off CPU endpoint checks]
    F --> G[Post-fit truth scoring\nSI tables, figures, bilingual reports]
```

## 3. Exposure planning

The target is the strongest fit-window pixel's net expected count. Full-well protection uses all
native pixels and the declared noise margin. The following intervals satisfy engineering count
and protection constraints; they are not parameter confidence intervals.

| Source | Net peak target | Required minimum / s | Allowed maximum / s | Outcome |
|---|---:|---:|---:|---|
| point-000 | 40,000 | 0.360023 | 0.465739 | Candidate 0.4 s selected |
| point-001 | 40,000 | 0.367454 | 0.475352 | Candidate 0.4 s selected |
| point-000 | 60,000 | 0.540034 | 0.465739 | Infeasible; retained, not sampled |
| point-001 | 60,000 | 0.551181 | 0.475352 | Infeasible; retained, not sampled |

Both primary plans were executable. The control requires more time than protection permits,
so its `infeasible_interval` is retained, not a software execution failure. The actual peak need
not equal 40,000 exactly: exposure is chosen from discrete candidates and plotted counts include
background rather than only the net line signal.

## 4. Actual computation and checks

| Item | Actual / upper bound |
|---|---:|
| Backend builds | 1 / 1 |
| CPU source generations / fast source controls | 2 / 2; 2 / 2 |
| Scaled means / noisy draws | 2 / 2; 4 / 4 |
| Optimizer starts | 36 / 36 |
| Optimization forward calls | 1,912 / 14,400 |
| Preselected endpoint CPU propagations | 4 / 4 |
| Total full CPU propagations | 6 / 6 |

Coordinator time was 167.475 seconds, about 2 min 47 s, for this machine and run only. All 12
branches converged in the support interior; all 36 starts converged. No branch hit a boundary or
triggered the multi-start inconsistency flag. The four preselected off endpoints were
`within_tolerance`. No noisy endpoint received an independent full CPU check.

Source-generation CPU–fast relative L2 errors were 7.07693×10⁻⁵ and 6.18288×10⁻⁵; active-pixel
maximum relative errors were 7.20510×10⁻⁴ and 5.89616×10⁻⁴. Endpoint relative L2 errors ranged
from 6.18070×10⁻⁵ to 7.15761×10⁻⁵. Existing gates were L2≤10⁻³ and active maximum≤7×10⁻³;
neither tolerances nor budgets were relaxed.

Saved observations have shape 6×4096, all finite counts and 1365 usable fit pixels per row.
The runner's terminal identity/input/inventory/hash inspection passed. Evidence and logs are
outside the sealed scientific task directory.

## 5. Recovery and interpretation

The table shows the constant-velocity model, matching the declared generation law.
All source excitation temperatures were 16,500 K.

| Point / draw | Observation | Recovered T_exc / K | Recovered velocity sigma / m·s⁻¹ | Δχ²: wavelength−velocity |
|---|---|---:|---:|---:|
| 000 / 0 | Ideal mean | 16500.017 | 9008.162 | 14.561 |
| 000 / 1 | Noisy | 16493.782 | 8977.442 | 15.708 |
| 000 / 2 | Noisy | 15500.626 | 8942.356 | 7.510 |
| 001 / 0 | Ideal mean | 16500.012 | 11506.448 | 28.024 |
| 001 / 1 | Noisy | 17077.088 | 11455.518 | 36.358 |
| 001 / 2 | Noisy | 16579.948 | 11630.551 | 23.005 |

Matched-law ideal velocity errors were about +8.162/+6.448 m/s and temperature errors
+0.017/+0.012 K. These are numerical recovery under this model-matched synthetic case, not
measurement-accuracy claims. Ideal constant-wavelength fits also converged, but their costs
were 14.560880 and 28.023821 versus 4.76642×10⁻⁵ and 3.46058×10⁻⁵ for constant velocity.

All six paired cost differences were positive: constant velocity had lower cost under the saved
weights and masks. This is neither a model probability nor a significance test. Noisy point
000/draw2 had about −999 K temperature error, and point 001/draw1 about +577 K; both width laws
showed temperature shifts on those observations. Optimizer convergence does not guarantee accurate
recovery of every parameter. Two noisy draws per point are descriptive only. No confidence interval,
population-bias guarantee or global-minimum guarantee is provided.

## 6. Reading the figures

![New native-pixel spectra](../../reports/m1_local_prepared_20261008_v0.1.0/review/native-spectra.png)

Left panels show saved counts over the instrument range; right panels zoom near 811.5 nm. Steps
represent native pixel integration, not continuous intrinsic line profiles. Nominal pixel spacing
is about 0.2197 nm; these steps must not be read as a resolved high-resolution continuous linewidth.

![Paired fits on the same observation](../../reports/m1_local_prepared_20261008_v0.1.0/review/paired-fits.png)

Only preselected draw1 is shown per point; panels are not selected by fit quality. Left panels
compare saved observations with both predictions. Right panels show `(prediction−observation)/saved
sigma`. Similar-looking curves still require whole-window costs and parameter tables for comparison.

![Ideal and noisy recovery diagnostics](../../reports/m1_local_prepared_20261008_v0.1.0/review/recovery-diagnostics.png)

Top-left: paired cost differences. Top-right: declared and recovered velocity sigma. Bottom-left:
temperature errors. Bottom-right: equivalent width errors at 800 nm. Labels such as 0/0 and 0/1
mean point/draw. Ideal and stochastic rows remain separate; ideal means are not random replicates.
All three PNGs were inspected: axes, units, legends and scope notes are readable. No separate HTML
browser layout review was performed. The original pending-review rendering receipt is unchanged;
manual PNG inspection is recorded in the independent execution receipt.

Full six-parameter results, all 36 starts, paired costs and planning outcomes are available in
[SI parameters](../../reports/m1_local_prepared_20261008_v0.1.0/parameters-SI.csv),
[starts](../../reports/m1_local_prepared_20261008_v0.1.0/attempts.csv),
[cost differences](../../reports/m1_local_prepared_20261008_v0.1.0/paired-costs.csv) and
[exposure plans](../../reports/m1_local_prepared_20261008_v0.1.0/planning.csv). Figures include PNG and SVG.

## 7. Viewing, progress and next step

The directory retains its preparation-time name `m1_local_prepared_20261008_v0.1.0`, but the actual
state is now completed. Do not rerun it because the name contains prepared. Read-only terminal check:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_pipeline status reports/m1_local_prepared_20261008_v0.1.0
```

No physical kernels changed, so the full test suite was not replayed and no model was retrained.
Runtime source/endpoint controls, terminal inventory inspection, saved-array loading and figure
inspection are this step's acceptance evidence. The Python location warning still appeared, but
execution exited successfully. No system policy change, dependency installation or old-root deletion.

Overall progress: the current workspace now produces a new configuration → simulation → exposure
→ noise → paired recovery → bilingual report cycle, in addition to reading migrated results.
Completion applies to this scenario and declared model scope, not the entire research programme.
Next: register this completed result in the local scenario catalogue and expose new/old saved-report
navigation with budget/actual counters. That integration will consume saved results without rerunning.
