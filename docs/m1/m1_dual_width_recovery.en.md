# Known instrument width versus joint dual-width recovery

Step148;2026-10-20. [中文版](m1_dual_width_recovery.zh.md).

## 1. Purpose and scope

This step turns stages146/147's width/sampling diagnostics into actual recovery. Compare
provided instrument width with jointly estimated instrument/LOS velocity widths using
the same saved spectra. No repeated old scan, new source, random noise or CPU convolution;
platform defaults remain unchanged.

This is a bounded noiseless-expectation study, not measured precision or complete plasma
inference. Line centers, exposure, affine response tilt and Gaussian form are known;
source continuum is excluded.

## 2. Saved data and paired arms

P3/P4×2048/4096/8192/16384 pixels×phases0/0.5 give16 source/sampling combinations.
All16 saved analytic means are used;9 combinations also have admitted saved CPU means.
Twenty-five input arrays×two arms give50 fits, three starts each.

There are still two source points. Analytic/CPU arrays are two numerical realizations
of the same conditions, not25 independent plasma conditions or50 independent observations.
Generator groups are reported separately.

| Arm | Nonlinear unknowns | Individual line strengths |
|---|---|---|
| known_ilsf | LOS velocity sigma | Independently nonnegative fitted |
| joint_widths | Velocity sigma and Gaussian ILSF FWHM | Independently nonnegative fitted |

Known ILSF0.10 nm is declared, not measured calibration. Response tilt0.04 and exposure
0.4 s are inherited assumptions. Both arms share native pixels, mask and saved shot/read/
ADC weights. No residual-based reweighting, additional prior or window narrowing.

## 3. Keeping truth outside the optimizer

The native-pixel design matrixA maps unit integrated line radiances to counts. Independent
nonnegative line strengths form vectora; true strengths are not supplied.

\[
\widehat a(v,W)=\arg\min_{a\ge0}\|D^{-1}[A(v,W)a-y]\|_2^2,
\qquad
\min_{v,W}\|D^{-1}[A(v,W)\widehat a(v,W)-y]\|_2^2.
\]

D holds fixed saved standard deviations. Known-ILSF fixesW and optimizes onlyv. NNLS
profiles amplitudes at each bounded least-squares width evaluation. Weighted columns
are normalized before NNLS, then radiance units restored. The affine pre-convolution
response first moment is retained, not applied afterward to output pixels.

\[
\sigma_{\lambda,j}=\lambda_j\sigma_v/c,\qquad
\sigma_{\rm combined,j}^2=\sigma_{\lambda,j}^2+[W/(2\sqrt{2\ln2})]^2.
\]

Optimizer inputs are observations, weights, a matrix function, bounds/starts and explicit
provided ILSF. No true velocity, true line radiances or true excitation temperature.
Truth widths enter error scoring only after the optimizer returns. Existing air/local
constant-index approximation remains; velocity is not converted into gas/electron temperature.

```mermaid
flowchart LR
    A[16 saved analytic means] --> C[Same native pixels and fixed weights]
    B[9 saved CPU means] --> C
    C --> D[Known ILSF Velocity only]
    C --> E[Joint velocity and ILSF]
    D --> F[Independent NNLS strengths each evaluation]
    E --> F
    F --> G[Three starts Bounds Budgets Degeneracy states]
    G --> H[Saved parameters strengths predictions residuals]
    I[Truth Evaluation only] --> J[Post-fit reference errors]
    H --> J
```

## 4. Numerical protocol and interpretation

Support:velocity6000–12000 m/s;ILSF FWHM0.05–0.25 nm. Positive widths map logarithmically
to[0,1]. Starts:(0.2,0.8),(0.5,0.5),(0.8,0.2); known mode uses only the velocity coordinate.
Starts do not use true widths or another arm's result.

Each start has at most80 optimization function evaluations and300 actual basis calls,
including finite-difference Jacobians and the counted final endpoint. Total ceiling:
50 fits/150 starts/45000 basis calls.

Statuses distinguish consistent interior, boundary limitation, competitive-start ambiguity,
local rank deficiency, partial start failure and no converged start. Budget-limited
attempts retain best evaluated objectives without calling them converged. Rank uses the
optimizer's numerical Jacobian; it is neither global identifiability nor confidence intervals.

Zero known-arm ILSF error is a supplied input, not a measurement. Small noiseless closure
error does not establish noisy reliability. Analytic means test matched operators; CPU
means test numerical-generation discrepancy. Neither establishes physical validation.

## 5. Software and verification approach

Additive matrix operator, reusable solver, saved-observation coordinator and saved-only
renderer leave frozen modules intact. Run claims use exclusive creation: a second caller
cannot overwrite ownership or write run state. Claimed directories do not replay/resume.

Tests preceded implementation. Coverage includes independent Gaussian CDF, tilted-response
quadrature, widths with unknown amplitudes, single-line degeneracy, boundaries, actual
budgets, starts, metadata-only preparation, inventory/overwrite/replay refusal, claim
contention and retained-failure rendering. Review findings on rank bookkeeping and claims
were reproduced before repair. Temporarily removing the affine first moment made its
quadrature test fail; restoration passed. No mutation entered the frozen production run.

Verification follows the approved finite scope: new contracts, not a claimed full-suite
regression or replay of historical science. Execution checks and figure review are
summarized below without rewriting scientific arrays after creation.

## 6. Execution and results

One scientific run completed in92.816 seconds:50 fits,150 starts and3923 actual basis
calls, below the45000 ceiling. All50 fits were recorded as interior-consistent and all150
starts converged, without boundary, competing-start or numerical-failure states. The
parent archive and instrument configuration were each loaded once. This supports numerical
consistency for the prescribed starts, not absence of other solutions over the support.

| Input | Method | Fits | Maximum absolute velocity error (m/s) | Maximum absolute ILSF FWHM error (nm) |
|---|---|---:|---:|---:|
| Analytic mean | Known ILSF | 16 | 1.64×10⁻¹¹ | 0 (provided) |
| Analytic mean | Joint widths | 16 | 2.36×10⁻¹¹ | 5.17×10⁻¹⁷ |
| Saved CPU mean | Known ILSF | 9 | 8.35049 | 0 (provided) |
| Saved CPU mean | Joint widths | 9 | 0.0566973 | 2.90836×10⁻⁵ |

Matched analytic generation and fitting produce near-roundoff closure, not measured
instrument precision. For saved discretely convolved CPU means, fixing ILSF places more
generation discrepancy into velocity. With both widths free, instrument width can absorb
part of that discrepancy and velocity reference error decreases. This is consistent with
additional numerical broadening, but no grid refinement was performed to establish a
unique cause. A smaller joint-fit residual does not prove a truer instrument width or
better recovery with noisy observations.

Partial separation is physically possible because the velocity contribution increases
with wavelength whereas this model's instrument width is constant in nm. Separated lines
therefore supply different combinations, but coupling remains. The smallest normalized
local Jacobian singular-value ratio in the joint arm was about0.03524. Convergence is not
precise joint measurement. No noise repetitions, confidence intervals or calibration claims.

### 6.1 Figures and data

![Recovered widths](../../reports/m1_dual_width_recovery_20261020_v0.1.0/recovered-widths.png)

Top panels:velocity sigma, with9000/11500 m/s references. Bottom:ILSF FWHM, reference
0.10 nm. The CPU ILSF panel uses an offset scientific axis:an approximately3×10⁻⁵ nm
deviation means about0.10003 nm, not an approximately3 nm instrument width. All points
come from the saved50 fits, not new observations.

![Error by sampling](../../reports/m1_dual_width_recovery_20261020_v0.1.0/width-errors-by-sampling.png)

Analytic and CPU inputs are separate. Analytic errors are near roundoff, so their ordering
has no physical significance. Only phases0/0.5 are used here; this does not replace the
complete four-phase comparison of stage147.

![Native residuals](../../reports/m1_dual_width_recovery_20261020_v0.1.0/native-residuals.png)

Each generator's largest saved objective is selected afterward for illustration, not an
additional independent check. Residuals use fixed synthetic standard deviations. Without
random noise, they are not an empirical goodness-of-fit test.

- [Saved results](../../reports/m1_dual_width_recovery_20261020_v0.1.0/results.en.md)
- [50 fits](../../reports/m1_dual_width_recovery_20261020_v0.1.0/fit-summary.csv)
- [150 starts](../../reports/m1_dual_width_recovery_20261020_v0.1.0/attempts.csv)
- [600 fitted line radiances](../../reports/m1_dual_width_recovery_20261020_v0.1.0/line-radiances.csv)
- [Separate delivery receipt](../../reports/m1_dual_width_evidence_20261020_v0.1.0/execution-receipt.json)

### 6.2 Software checks and provenance

Final targeted tests:21 passed; strict typing covered5 new source files and Ruff covered
7 new code/test files. No full-suite regression is claimed. Before the run, fixes addressed
missing budget fields in a test fixture, empty CPU-panel logarithmic limits, typing/style,
and review findings concerning local-rank bookkeeping and concurrent claim acquisition.
Development red/green checks are not scientific-run failures.

Read-only delivery checks passed:16 artifact hashes,832 source bindings and175 array
fields with expected shapes/finite values. All25 observations and weights exactly match
the parent;600 fitted radiances are nonnegative, and predictions/residuals agree with saved
objectives. The new and parent archives were opened once each for this audit, with no
scientific replay. Three PNGs were directly reviewed without regeneration. Runtime:
Python3.13.15,NumPy2.5.3,SciPy1.18.1,Pydantic2.13.5. No web registration, browser acceptance
or default changes; historical frozen code, outputs and migration index remain unchanged.

Read saved status with this command; do not run again in the already claimed directory:

```powershell
./.venv/Scripts/python.exe workflows/run_dual_width_recovery.py status reports/m1_dual_width_recovery_20261020_v0.1.0
```

## 7. Overall position and next step

This advances local width/sampling diagnostics to actual dual-width recovery with unknown
independent line strengths. M1 has controlled forward simulation, instrument response and
sampling, saved-data inference and traceable results. It remains a model-internal prototype,
not completion of the annual research or full temperature/electron-density inference.

Next is roadmap item2:consolidate the code-preparation edition with reproducible end-to-end
entry points, configuration examples, environment instructions and paired bilingual operating
guides. Users should get spectra and recovery outputs from a configuration, reusing this
batch as an example rather than adding similar scans. Preserve modular experimental-data
import boundaries. Noisy dual-width reliability, improved collisional-radiative inputs and
other line shapes remain separate later studies, not additional work in this step.
