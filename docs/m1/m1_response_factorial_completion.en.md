# M1 complete paired response-center and precision comparison

Step 144, 2026-10-08. Chinese version: [中文](m1_response_factorial_completion.zh.md).

## 1. Delivered scope

The missing center `0.04`, declared standard deviation `0.03` case is now complete. Only
48 new fits were performed on the same 48 saved noisy observations. The previous six cases,
288 fits, were reused, completing three centers by two precision levels plus an unconstrained
reference. The old observations, noise, science kernel, instrument model, weights, exposures,
support, initial points and solver budgets were not changed.

Comparing a weak offset case with the strong aligned case changes both center and precision.
The new cell allows separate comparisons of precision at a fixed center and center at a fixed
precision.

| Response-constraint center | Standard deviation 0.01 | Standard deviation 0.03 |
|---:|---|---|
| 0.02, low offset | 48 saved step-141 fits | 48 saved step-142 fits |
| 0.04, source-aligned | 48 saved step-140 fits | **48 new fits in this step** |
| 0.06, high offset | 48 saved step-141 fits | 48 saved step-142 fits |

The unconstrained reference reuses 48 matched-model fits from step 138. The seven cases
display 336 fits of the same 48 observations, not 336 independent observations. Eight draws
per source point are used; the six points are:

| Source point | Excitation temperature / K | Line-of-sight velocity standard deviation / (m/s) |
|---|---:|---:|
| P1 | 14500 | 9000 |
| P2 | 14500 | 11500 |
| P3 | 16500 | 9000 |
| P4 | 16500 | 11500 |
| P5 | 19000 | 9000 |
| P6 | 19000 | 11500 |

These temperatures are model excitation temperatures, not electron temperatures. The velocity
parameter is not automatically a gas temperature. Center 0.04 is known from the synthetic
source design; 0.03 is a declared control precision. Neither is measured calibration.

## 2. Construction and physical interpretation

The frozen spectrum-plus-response-constraint solver uses the joint objective:

\[
\chi^2_{\mathrm{joint}}=\chi^2_{\mathrm{spectrum}}
 +\left(\frac{r-c}{\sigma_r}\right)^2.
\]

Here `r` is the fitted dimensionless instrument-response tilt and `c` is its constraint center.
The constraint does not fix `r` exactly at 0.04. At the same displacement `r-c`, changing sigma
from 0.01 to 0.03 reduces its quadratic weight to 1/9. This does not directly determine how
the nonlinear optimum temperature changes. Spectrum, constraint and joint costs are saved
separately; joint cost does not rank calibration truth or model probabilities.

```mermaid
flowchart LR
    O[Same 48 saved noisy observations] --> F[Only new center 0.04 / sigma 0.03\nOriginal weights, support and three starts]
    C[Frozen forward and constraint solver] --> F
    F --> S[48 new saved fits\n47 interior + 1 boundary]
    R[Six old cases / 288 saved fits] --> A[Saved-scalar aggregation\nNo spectral decode or new fitting]
    S --> A
    A --> P[Fixed-center precision contrasts\nFixed-precision center contrasts\nFour-case interactions]
    P --> D[8 CSV / 3 PNG-SVG sets\nJSON / bilingual reports]
```

The additive coordinator verifies the saved aligned-strong and precision-sweep sources and
the new configuration before preparation. Inconsistent center, precision, weights, support,
starts, budget, observation identity or old sources are rejected. Neither old solutions nor
source truth initialize the optimizer. Truth is used only for post-fit synthetic error scoring.
The original run-once claim, checkpoints and budget protocol are retained, without support
expansion, additional runs or removal of limited outcomes.

New source modules are `m1_response_factorial_completion.py` and
`m1_response_factorial_report.py`, with independent execution and saved-report workflows.
Versioned configurations are under `configs/infer/*stage144_v0.1.0.yaml` and
`configs/calibration/*stage144_v0.1.0.yaml`.

## 3. Actual execution

One scientific run completed in 265.131 s with status
`completed_with_retained_blocks_or_limits` and no task error. All 48 results are finite:
47 interior converged solutions and one retained original temperature lower bound. All
144 optimizer starts converged. There were 8096/57600 optimization forwards, one backend
build and one observation-packet load. New noise, source generations, old-case refits and
training calls were all zero.

Six CPU endpoints were selected before execution and all passed unchanged backend-agreement
tolerances: relative L2 approximately `6.130e-5–7.169e-5`, active-pixel maximum relative
difference approximately `5.802e-4–7.331e-4`. The other 42 new endpoints were not independently
propagated on CPU. This checks selected numerical backends, not physical accuracy.

The retained boundary is observation 13, P2, draw 5: source 14500 K / 11500 m/s, fitted
temperature 13925.421746 K with its lower bound active. It remains in finite descriptive
statistics and is separately labeled, not counted as an interior fit. Multi-start convergence
does not prove a global minimum or parameter uniqueness.

## 4. Results and interpretation

| Case | Center | Standard deviation | Mean absolute T error / K | Mean signed T error / K |
|---|---:|---:|---:|---:|
| Unconstrained reference | — | — | 562.570 | 190.797 |
| Low-center strong | 0.02 | 0.01 | 424.354 | -193.937 |
| Low-center weak | 0.02 | 0.03 | 437.756 | -53.977 |
| Source-aligned strong | 0.04 | 0.01 | 398.756 | 53.666 |
| Source-aligned weak, new | 0.04 | 0.03 | 452.145 | 100.948 |
| High-center strong | 0.06 | 0.01 | 477.716 | 307.342 |
| High-center weak | 0.06 | 0.03 | 487.906 | 259.024 |

At center 0.04, relaxing precision raises mean absolute error by 53.388 K and shifts mean
temperature by +47.281 K. Absolute errors are lower/higher/tied in 20/27/1 observations;
the numerical tie tolerance is 1e-6 K. Five source-point sample SDs and five RMSEs increase.
Only P4 decreases in both; boundary count stays 1→1. Weak aligned aggregate error is still
below the unconstrained reference, but this does not establish superiority over the strong
case or performance in all real settings.

At each fixed precision, comparing offset centers against their aligned reference gives:

| Target minus same-precision aligned case | Mean T shift at sigma 0.01 / K | Mean T shift at sigma 0.03 / K | Weak minus strong interaction / K |
|---|---:|---:|---:|
| Center 0.02 minus 0.04 | -247.603 | -154.924 | +92.679 |
| Center 0.06 minus 0.04 | +253.676 | +158.076 | -95.600 |

Absolute source-point mean center contrasts decrease at all six points. The weak fits follow
the offset centers less closely in this sample, but this is not a temperature-accuracy gain
or a continuous sensitivity derivative. The four-case interaction is defined as:

\[
(T_{\mathrm{offset,weak}}-T_{\mathrm{aligned,weak}})
 -(T_{\mathrm{offset,strong}}-T_{\mathrm{aligned,strong}}).
\]

Low-center weak mean absolute error, 437.756 K, is even below the aligned-weak value,
452.145 K. This finite noisy-sample outcome, with coupled parameters and bounded support,
does not justify choosing the biased center as physical truth. Pooled signed means can
shrink through cancellation between sources and do not replace pointwise errors or RMSE.

![Seven-case source-point bias, scatter and RMSE](../../reports/m1_response_factorial_report_20261008_v0.1.0/seven-case-point-statistics.png)

![Same-precision center differences and interactions](../../reports/m1_response_factorial_report_20261008_v0.1.0/center-precision-interactions.png)

Lines connect discrete source points, not continuous parameter trajectories. SD uses ddof=1
and is not a confidence interval. No model probabilities, population confidence intervals or
experimental precision were computed. Default constraint precision was not changed.

## 5. Saved report and software checks

[Chinese results](../../reports/m1_response_factorial_report_20261008_v0.1.0/results.zh.md) /
[English results](../../reports/m1_response_factorial_report_20261008_v0.1.0/results.en.md) /
[Execution and review receipt](../../reports/m1_response_factorial_evidence_20261008_v0.1.0/execution-receipt.json).

The final report has 18 files: three PNG/SVG sets, eight CSVs, summary JSON, bilingual
Markdown and a manifest. It preserves 336 fit rows, 42 point-case groups, 336 explicitly
referenced paired rows, 96 four-case interaction rows and 12 point interaction means.
Repeated comparisons do not add observations or fits.

The actual report execution prohibited `numpy.load` and the scientific-run entry point:
zero spectral array decodes and zero scientific calls. The six new science files were
byte-identical before and after reporting. All 854 science and 866 report source bindings
matched. All three actual PNGs were directly visually reviewed, without regeneration.
The creation manifest retains `rendered_pending_visual_review`; the subsequent review is
separate. Old science, reports, frozen code, platform and migration index were not rewritten.

Nine unique preparation/design contracts ultimately passed. The first run had eight passes
and one metadata-fixture failure. Correcting parent INPUTS/RESULT filenames in that fixture
required only the failed test to be repeated: one pass in 5.46 s. Four saved-scalar report
contracts passed in 9.14 s, covering the complete grid, paired identities, actual sigma
denominators, interaction algebra, finite boundaries and missing states. Strict typing of
four new source files and Ruff on six code/test files passed. Type annotations/imports were
corrected before report generation. No kernel edits, full-suite or old-science replays were
performed; software fixtures are not plasma-accuracy evidence. The inherited Python-location
warning remained, with successful commands and no install or environment change.

## 6. Query and next step

Read the already saved status only:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_response_factorial_completion status reports/m1_response_factorial_completion_20261008_v0.1.0
```

The actual run is complete; do not invoke run again on this directory. Any fresh report
requires a new output directory, not an overwrite. Ordinary viewing should use the existing
files directly.

Overall science chain: simulation/inversion loop → finite noisy research → local coupling
diagnostics → finite-precision response information → complete paired center/precision
contrasts. This closes the controlled response module, not the entire one-year research plan.
Step 144 is currently delivered as a standalone report, not yet registered in the step-143
read-only research overview.

Next: add a versioned read-only adapter and registration for the seven-case report, showing
pointwise statistics, both comparison references and interaction differences with bilingual
explanations and original downloads. Preserve the sealed step-143 adapter and old entry point.
No fitting, forward propagation, array decoding or scientific plot regeneration; no further
repetition of this constraint campaign. This next step has not been executed.
