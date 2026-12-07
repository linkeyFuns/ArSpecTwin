# Finite-precision response constraints on the same saved noisy observations

Step 140, 2026-10-08. Chinese: [中文](m1_response_constraint_recovery.zh.md).

## 1. Purpose

Step 139 found a weak joint source-point direction involving excitation temperature,
response tilt and background slope. Exact fixed-response projections suggested a benefit,
but did not execute nonlinear noisy recovery with finite-precision information.

This step fits an explicitly labelled Gaussian response constraint on the same 48 saved
step 138 noisy observations. Each new matched-velocity result is paired with the corresponding
saved unconstrained result. It measures temperature bias, dispersion, RMSE and boundary
status, plus the spectral-cost trade-off. No new noise, source generation, baseline refitting
or support enlargement. The main line advances from local geometry to actual constrained
nonlinear recovery, not a claim that every observation improves.

```mermaid
flowchart LR
    A[Step 138 sealed packet\n48 native noisy observations] --> C[New constrained matched fits\n3 support starts each]
    B[Constraint snapshot\nvalue/precision/origin/hash] --> C
    C --> D[Spectrum + constraint costs\njoint candidate selection]
    C --> E[6 preselected endpoint\nindependent CPU checks]
    F[48 saved matched baseline results\nno refitting] --> G[Pair by point/draw/observation]
    D --> G
    E --> G
    G --> H[Bias/SD/RMSE/limits\nbilingual figures and sealed evidence]
```

## 2. Physical model, observations and declared information

The frozen M1 Ar I lines and source continuum pass through response, ILSF and pixel
integration into expected detector counts. The matched six parameters remain:

| Parameter | Meaning | Unit |
|---|---|---|
| T_exc | M1 excitation temperature | K |
| N_upper | Total upper-level column-density scale | m^-2 |
| sigma_v | Line-of-sight Gaussian velocity standard deviation; wavelength-dependent width | m/s |
| B | Source-continuum amplitude | W m^-2 sr^-1 m^-1 |
| r | Relative instrument-response tilt | dimensionless |
| b | Continuum slope | dimensionless |

Excitation temperature is not electron temperature; velocity sigma is not gas temperature.
No population-model upgrade or single thermal-Doppler interpretation is introduced here.
Definitions and SI transport remain those of the frozen forward implementation.

Nominal instrument coverage is 200–1100 nm / 4096 pixels, with the existing 0.10 nm Gaussian ILSF
setting. Fits use 650–950 nm / 1365 active pixels and 0.4 s exposure. Original saved sigma and masks
are unchanged. Fixed weights are development oracle-mean weights, not updated during fitting.
The six sources are 14500 / 16500 / 19000 K crossed with 9000 / 11500 m/s, each with 8 saved noisy draws.

The declared constraint is r_cal=0.04, sigma_r=0.01. Sigma_r is an absolute dimensionless
scale for this one tilt parameter: not 1% temperature precision, independent 1% uncertainties
at every response wavelength, or a replacement for absolute response/wavelength/ILSF calibration.

The snapshot explicitly states synthetic_oracle and independently_measured=false. Its center
comes from known synthetic source-design information, and its precision is an ablation setting.
Neither is measured calibration or inferred from the 48 OES observations. This information is
intentionally supplied, not disguised as a prior-free or fully truth-blind recovery.

## 3. Objective and implementation

The original fixed-sigma weighted spectrum cost receives one Gaussian response residual:

$$
\chi^2_{joint}=\chi^2_{spectrum}+\chi^2_{constraint}
=\sum_{i\in mask}\left(\frac{\mu_i(p)-y_i}{\sigma_i}\right)^2
+\left(\frac{r-r_{cal}}{\sigma_r}\right)^2.
$$

For genuinely independent Gaussian calibration information, the additional term is its
quadratic negative-log information. This run only declares synthetic controlled information;
no measurement independence/distribution/precision is validated. Fixed-weight spectral WLS
is also not the full Poisson likelihood.
[Official SciPy least_squares documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html)
supports the residual-vector/linear-loss convention, not plasma accuracy or calibration precision.

The frozen six-parameter optimizer is reused through an augmented residual wrapper. A labelled
virtual target r_cal+1, prediction r+1 and sigma_r yield exactly (r-r_cal)/sigma_r. The shift only
satisfies the existing nonnegative-input boundary. At least 7 active native pixels are required
before augmentation. The virtual datum is not a detector pixel: returned predictions, residuals
and per-start predictions are stripped to native 48×4096 and 48×3×4096 arrays; the constraint residual
is stored separately as a scalar.

r remains fitted within [-0.15,0.15], not hard fixed. Other supports, log normalization of the first
four positive parameters, support-fraction starts 0.25 / 0.50 / 0.75 and numerical tolerances are unchanged.
Each start has max_nfev=120 and at most 400 actual forward calls, including finite-difference Jacobians
and endpoint evaluations. There are 144 starts and a 57600-forward ceiling. Optimizer convergence
does not imply an interior fit, global optimality or physical accuracy.

Candidates minimize joint cost, while spectrum/constraint/joint chi-square are separately saved.
Only new spectrum cost is compared with old spectrum cost. Baseline spectrum chi-square and new
joint chi-square are not interchangeable objectives.

## 4. Interfaces and execution management

ResponseConstraint contains value, standard deviation, parameter name/unit, origin,
independently-measured flag, current-OES-use flag, declared review status and evidence hashes.
Invalid precision/NaN/out-of-support centers and oracle-as-measurement declarations are rejected
before computation. Independent calibration additionally requires declared review and pinned
evidence. A hash checks file identity, not measurement quality, independence or actual human review.
Current report prose concerns this controlled oracle run; measured versions require matching
scientific descriptions and evidence.

The fitting request supplies packet path, supports, constraint and budgets, not source vectors,
old estimates, seeds or scoring targets. Starts come only from support fractions. Synthetic truth
scoring occurs after all recovery completes. The known-response oracle remains explicitly permitted
information; it is not correct to claim that no source information entered the fit.

```mermaid
flowchart TD
    A[Metadata preview\nidentities + complete ceilings] --> B[Fresh preparation\nall actual counters zero]
    B --> C[Run-once claim\nno overwrite/resume/replay]
    C --> D[1 backend + 1 original packet]
    D --> E[Counted multi-start optimization]
    E --> F[draw0 at each source\npreselected CPU checks]
    F --> G[Post-recovery synthetic scoring]
    G --> H[Terminal arrays/results/inventory sealed]
    H --> I[Independent saved-scalar report\n0 forward calls/0 array decodes]
```

Failures, limits, boundaries and unexecuted entries retain their declared denominators. No
replacement draws, support relaxation or automatic replay. Packet geometry, medium, masks and
bad pixels must match. Source/output hashes are checked at run and reporting boundaries. Reviews
are stored independently, never written into a sealed scientific directory. New wrapper/coordinator
and saved-only report modules extend the frozen kernel without modifying it.

## 5. Actual execution

One scientific execution took 245.142 s, with no task error. Terminal status is
completed_with_retained_blocks_or_limits: 48 finite new fits, 47 interior converged and 1 temperature
boundary; 144/144 optimizer starts converged. Actual forwards 7795/57600, backend 1/1, packet load 1/1.
New noise/source generations/baseline refits are all zero.

All 6 preselected endpoints passed independent CPU checks: relative L2 ~6.130e-5–7.170e-5 and active
maximum relative discrepancy ~5.802e-4–7.329e-4 within original tolerances. The other 42 endpoints have
not been independently CPU-propagated. Checks concern native spectra, not the appended constraint.

| Source T / K | Source sigma_v / m/s | Baseline bias / K | Constrained bias / K | Baseline SD / K | Constrained SD / K | Baseline RMSE / K | Constrained RMSE / K | RMSE decrease |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 14500 | 9000 | 461.82 | 182.02 | 430.20 | 337.57 | 612.55 | 364.47 | 40.5% |
| 14500 | 11500 | -92.96 | -48.12 | 462.31 | 338.09 | 442.33 | 319.89 | 27.7% |
| 16500 | 9000 | 209.42 | 93.37 | 967.22 | 642.88 | 928.67 | 608.56 | 34.5% |
| 16500 | 11500 | 379.67 | 266.37 | 357.40 | 398.03 | 505.89 | 457.80 | 9.5% |
| 19000 | 9000 | 540.37 | 196.00 | 791.77 | 537.85 | 916.81 | 539.94 | 41.1% |
| 19000 | 11500 | -353.55 | -367.64 | 802.14 | 537.49 | 829.46 | 622.85 | 24.9% |

Each row describes the same 8 observations, including finite boundary estimates. Bias is mean signed
error; SD uses ddof=1. All 6 RMSEs decreased 9.5%–41.1%, but only 5 SDs decreased: the 16500 K / 11500 m/s SD
increased 11.4%. The 19000 K / 11500 m/s absolute bias slightly increased. Not every metric improves.

Of 48 pairs, 28 have lower absolute T error, 19 higher and 1 a numerical tie within 1e-6 K. Paired mean absolute
error changes 562.57→398.76 K (mean change -163.81 K). Max single absolute error 1795.09→1216.31 K.
These describe this six-source stress set, not a population probability, confidence interval or
experimental precision promise. Velocity-error changes are small; improved broadening accuracy
is not established by this run.

The same boundary entry remains 14500 K / 11500 m/s, draw 5, observation 13: T=13925.421746 K. Response
tilt moves 0.01038→0.03535 but the T boundary remains. Boundary count 1→1: no claim of eliminating
low-temperature support effects.

Constrained r spans 0.03419–0.04537, with pull ~-0.581 to 0.537 in declared sigma_r units. Spectrum
chi-square changes are all positive, ~0.0000696–3.9773; constraint costs ~0.00000551–0.33758.
Response information trades a little spectral fit quality for some temperature-error improvement,
not a universal reduction of every objective. These numbers do not estimate calibration truth,
probability or actual precision.

## 6. Deliverables and debugging record

- Final aggregate 16 unique focused software contracts passed: initial 13 in 48.30 s, additional 3 in 30.57 s.
  An initial zero-error fixture emitted equal-axis-limit warnings; after a minimum display-range
  guard, 2 report/statistics contracts passed 32.67 s without those warnings. Tiny fixtures are software
  evidence, not plasma-model accuracy evidence.
- Strict checks of 4 new code files and Ruff passed. Scientific kernels/supports/tolerances unchanged.
  One science run only; layout fixes did not refit or repeat CPU checks.
- Science: 6 files / 797 source bindings include step 138's 782 sources and 11 science files, unchanged.
- Final independent report v0.1.1 has 14 files: 3 PNG/SVG sets, 4 CSVs, JSON, bilingual MD, manifest.
  Reporting: 0 science / 0 NPZ decodes. All 3 final PNGs visually reviewed, with the review recorded separately
  from the creation-time manifest status.
- Draft v0.1.0 is retained after its scatter legend overlapped the title. Final v0.1.1 separates title,
  legend and data cells and improves Chinese wording; the draft is not current-source delivery.
  The final report is not yet registered on the platform homepage.

[Chinese results](../../reports/m1_response_constraint_report_20261008_v0.1.1/results.zh.md),
[English results](../../reports/m1_response_constraint_report_20261008_v0.1.1/results.en.md),
[execution receipt](../../reports/m1_response_constraint_evidence_20261008_v0.1.0/execution-receipt.json).

![Six-source temperature comparison](../../reports/m1_response_constraint_report_20261008_v0.1.1/point-temperature-statistics.png)

## 7. Entry point and next step

[Execution configuration](../../configs/infer/ar_i_m1_response_constraint_stage140_v0.1.0.yaml),
[synthetic snapshot](../../configs/calibration/ar_i_m1_response_oracle_stage140_v0.1.0.yaml).

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_response_constraint_recovery status reports/m1_response_constraint_recovery_20261008_v0.1.0
```

Main line: local independence→simulation/recovery closure→finite batch→noisy robustness→local
identifiability→finite-precision response-constrained recovery. This controlled module is complete,
not the entire one-year research program.

Next priority is a two-arm response-center-offset comparison: centers 0.02 / 0.06 with sigma_r=0.01,
reusing this saved 0.04 result and the same 48 observations. It checks whether a strong but biased
constraint transfers systematic bias into temperature, before deciding precision ablations.
New ceilings, identities and output directories must be declared first. Those arms are not executed
yet; do not blindly add sampling or repeat completed checks.
