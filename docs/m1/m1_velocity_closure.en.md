# Deterministic simulation–recovery closure for a known velocity source

Stage119; 2026-10-05. [中文版](m1_velocity_closure.zh.md). This stage adds controlled synthetic inputs and post-fit scoring, executing 3 velocity points, 6 inputs and 12 fitting branches. The previous observation recovery is neither replayed nor modified.

## 1. Purpose

The previous stage compared width hypotheses on saved observations without known-source error scoring. Here a declared source generates both CPU total-spectrum inputs and fast self-consistent controls. Each is independently recovered under both width laws. This separates optimizer closure, finite-grid CPU/fast transport differences, and residual/parameter effects of a mismatched width law.

New numbers are explicitly labelled synthetic development settings, not invented atomic data, calibration or experimental observations. No new physical process is added. The [forward width-law](m1_velocity_width.en.md) and [six-parameter recovery](m1_width_law_recovery.en.md) contracts are reused.

```mermaid
flowchart TD
    A[Declared source state/three LOS velocity sigmas] --> B[Same atomic snapshot/intrinsic spectrum]
    B --> C[CPU: line plus source continuum in one transport]
    B --> D[Fast model: self-consistent control]
    C --> E[Deterministic expected counts/CPU-defined fixed weights]
    D --> F[Fast expected counts/same weights and mask]
    E --> G[Six-field observation packet: no target parameters]
    F --> G
    G --> H[Constant velocity/constant wavelength; three declared starts each]
    H --> I[Persist every branch and attempt]
    I --> J[CPU total checks at selected endpoints]
    J --> K[Read generating parameters for scoring only after all fitting]
    K --> L[Spectra/parameter errors/cost and numerical-discrepancy plots]
```

## 2. Generation design and physical conditions

Only velocity width varies across the three source points. Fixed settings are excitation temperature 16500 K, effective selected-upper-level column 1.1×10^10 m^-2, source continuum amplitude 30000 W m^-2 sr^-1 m^-1, response tilt 0.04, background slope 0.10 and exposure 0.1 s. Velocity standard deviations are 8000, 9500 and 11000 m/s, not drift velocities, FWHM values or thermal temperatures.

| Item | Study condition |
|---|---|
| Lines | The existing 12 selected Ar I air-wavelength lines |
| Intrinsic profile | Zero-mean Gaussian, σ_lambda,j = λ_j σ_v / c; Lorentz width zero |
| Instrument | Existing 200–1100 nm, 4096-pixel model; fixed nominal Gaussian ILSF FWHM 100 pm |
| Fit | 650–950 nm, 1365 native pixels per input; no interpolation |
| CPU source grid | 200–1100 nm, 360001 points, 2.5 pm spacing |
| Background | Linear source continuum added before response and convolution |
| Detector output | Linear expected counts, dark once; no random sampling or ADC quantization |
| Comparison | CPU total and fast self-control at each point, fitted under both width laws |

CPU generation evaluates the source density

\[
L_\lambda(\lambda)=\sum_j L_j\phi_j(\lambda;\sigma_{\lambda,j})
+B\,[1+b\,\xi(\lambda)],\qquad
\sigma_{\lambda,j}=\lambda_j\sigma_v/c.
\]

ξ maps the 200–1100 nm source interval linearly to [-1,1]. Response multiplies the source before ILSF convolution and pixel integration; dark counts are added last. Integrated line areas, strengths, response and wavelength-medium conventions are inherited, with no new physical-data import. Fast controls combine the analytic line operator and saved continuum basis: they are explicitly self-consistent software controls, not independent physical evidence.

Air wavelengths use the declared local constant-index approximation without dispersion. Excitation temperature is not electron temperature; the velocity domain is not a claim about typical purely thermal speeds in low-temperature plasma. NIST ASD 5.12, access date 2026-09-11 and snapshot SHA-256 `5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f` remain source-bound. Human review and license approval are pending; no external-release readiness is claimed.

## 3. Weights, recovery and truth separation

No random noise is drawn. A common count-space comparison scale is defined from each CPU expectation:

\[
s_k=\sqrt{y_{k,\mathrm{CPU}}+\sigma_{\mathrm{read}}^2+q^2/12},\qquad
q=\frac{C_{\mathrm{fullwell}}}{2^{n_{\mathrm{ADC}}}-1}.
\]

This reuses the existing development weighting function. Both inputs share these weights and one mask. Read noise and quantization are not actually applied, so deterministic costs are not random χ² significance tests, model probabilities or confidence intervals.

Stage118 supports are retained: 20–35 pm wavelength sigma, 6000–12000 m/s velocity sigma, and unchanged other five-coordinate domains. Width supports are not equivalent, but all 12 selected solutions are interior in this study. Three declared support fractions 0.25, 0.50 and 0.75 initialize each branch. Bounded TRF WLS, two-point Jacobian, per-start `max_nfev=120` and a 400 actual-prediction cap are unchanged.

`generation.manifest.json` stores declared source parameters. `observations/observations.npz` contains only pixel centers, pixel edges, observed counts, standard deviations, usable masks and exposures. For this study `observed_counts` carries deterministic expected counts; no extra truth, prediction or estimate arrays are attached. The separate `recovery-request.json` has no source state or generating velocity points. They are not initial values. The fitting phase does not parse the generation manifest; scoring reads it only after every fit has returned.

Failed generation, failed CPU admission or saturated fit pixels block and retain the sample and available diagnostics. Strong peaks are not dropped to repair it. Numerical failures, budget exhaustion, bounds and inconsistent starts keep their existing statuses. New tests cover preservation of not-yet-started attempts after partial fitting failure.

## 4. Executed results

All 3 points pass CPU/fast total-spectrum admission; all 6 inputs are usable. All 12 branches and 36 starts converge, with no boundary or inconsistent-start result. The table gives CPU-input recovery.

| Declared σ_v / m s^-1 | Matched recovered σ_v / m s^-1 | Relative velocity error | Matched cost | Constant-wavelength mismatch cost |
|---:|---:|---:|---:|---:|
| 8000 | 8009.1413 | +0.11427% | 1.31905×10^-5 | 2.52418 |
| 9500 | 9507.7430 | +0.08150% | 1.10394×10^-5 | 4.18616 |
| 11000 | 11006.7257 | +0.06114% | 9.10899×10^-6 | 6.18852 |

Matched recovery on fast self-controls closes to floating-point/termination precision: maximum selected velocity error is about 3.64×10^-12 m/s, costs 1.61×10^-26–5.07×10^-26. This establishes optimization closure for these three self-consistent cases, not physical measurement at such precision.

Matched CPU-input recovery retains small deterministic offsets: velocity is high by 6.73–9.14 m/s, excitation temperature by 0.0141–0.0196 K, and upper-column relative errors are about -0.00031% to -0.00037%. Transport implementations and discretizations differ; the control contrast indicates numerical-implementation sensitivity. No finer-grid sweep is performed, so the entire difference is not assigned to one error source. Passing a spectral tolerance does not imply zero parameter bias.

Five adjustable nuisance parameters do not eliminate the mismatched width pattern.

| Declared σ_v / m s^-1 | Mismatched σ_lambda / pm | ΔT_exc / K | ΔN_upper / % | Δresponse tilt | Δbackground slope |
|---:|---:|---:|---:|---:|---:|
| 8000 | 21.2213 | -3.6030 | +0.16193 | -0.004994 | +0.005883 |
| 9500 | 25.1419 | -3.4041 | +0.21117 | -0.006603 | +0.007762 |
| 11000 | 29.0475 | -2.0619 | +0.26273 | -0.008337 | +0.009786 |

Mismatched residual L2 norms are about 1.589, 2.046 and 2.488, versus pre-fit CPU/fast differences of 0.02777, 0.02581 and 0.02390 in the same weighted metric. Mismatch residuals are 57–104 times larger for these points. This supports a mismatch residual in this example, not guaranteed discrimination in actual noisy observations.

## 5. Three figure families

![CPU expected spectra and residuals](../../reports/m1_velocity_closure_20261005_v0.1.0/velocity-closure-spectra.png)

Left panels retain native-pixel steps; both fitted curves nearly overlap over 750–753 nm. Right panels show deterministic residuals across the full fit window. Constant-wavelength fits leave line-associated structure, whereas matched velocity fits are near zero. Similar count curves do not establish unbiased recovery of every parameter.

![Six-parameter errors for CPU inputs and fast controls](../../reports/m1_velocity_closure_20261005_v0.1.0/velocity-closure-errors.png)

Blue is wavelength mismatch, orange matched velocity; solid curves are CPU inputs and dashed curves fast controls. The width panel compares equivalent sigma at 800 nm after unit conversion. Constant-wavelength fits have no genuine velocity estimate, so no fabricated velocity error is reported. Other panels show excitation temperature, upper column, background amplitude and response/background shape errors. There are no error bars or confidence intervals.

![Deterministic costs and transport discrepancy](../../reports/m1_velocity_closure_20261005_v0.1.0/velocity-closure-costs.png)

The left logarithmic plot applies a display-only 10^-20 floor to the matched self-control curve; stored costs are untouched. The right plot compares fitted residuals and pre-fit CPU/fast differences in the same weighted L2 metric. It distinguishes mismatch from numerical scales, not noise significance.

## 6. Execution scope, software and artifacts

Actual execution: 3 CPU generation propagations, 3 fast control predictions, 36 optimizations, 1926 actual full predictions inside optimization, 12 selected CPU endpoint checks and 12 post-fit scores. Caps are 14400 optimization predictions and 15 total CPU propagations; supports, budgets and tolerances are unchanged. One builder uses saved continuum corners. There are 24 NPZ item reads: 1 old basis item, 12 items across two observation-packet loads, and 11 new plotting items. No old observation/prediction arrays, random noise, training or learned predictions are used.

Preparation has zero array/scientific calls. Guards cover 29 restricted aliases and 21 CPU aliases, allowing only this study's generation/endpoint CPU entry and the controlled existing optimizer. Across generation and 12 endpoint checks, maximum total-spectrum relative L2 discrepancy is about 7.519×10^-5 and active-pixel relative discrepancy 7.721×10^-4, below declared 10^-3 and 7×10^-3 tolerances. This covers three source points and twelve endpoints, not the entire domain; no new grid-convergence sweep is claimed.

The scoped suite passes 90 tests: 24 new plus 66 related, 17.63 s. Ruff over 6 files, strict Mypy over 4 sources and CLI help pass. This is not a full-repository suite. Three initial failures from omitted instrument-factory fixture arguments were corrected and retained in evidence, without scientific reruns or tolerance changes. Scientific execution takes 296.737 s including CPU propagation, persistence and plotting, not a throughput benchmark.

Generation/scoring live in `arspectwin.simulate.m1_velocity_closure`; task and isolated recovery in `arspectwin.infer.m1_velocity_closure_run`. Figures read saved results only. No notebook-only algorithm, frozen-platform change or new browser entry is claimed.

```powershell
# Inspect the completed study without recomputation
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_closure status reports/m1_velocity_closure_20261005_v0.1.0

# Only for explicitly requested new computation: use a nonexistent independent directory
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_closure prepare configs/simulate/ar_i_m1_velocity_closure_v0.1.0.yaml reports/velocity-closure-new
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_closure run reports/velocity-closure-new
```

The [result directory](../../reports/m1_velocity_closure_20261005_v0.1.0) binds 695 input sources and contains generation metadata, a six-field packet, an independent recovery request, state/detailed results, an 11-key result NPZ, 72 SI parameter rows, 36 attempt rows, bilingual short reports and 3 PNG/SVG families. All three PNGs were manually inspected. See [scientific execution](../../reports/m1_velocity_closure_evidence_20261005_v0.1.0/execution-receipt.json) and [software checks](../../reports/m1_velocity_closure_evidence_20261005_v0.1.0/software-checks.json). Stage118 sources and outputs remain unchanged.

## 7. Overall progress and next step

The width-simulation track now has declared sources → CPU/fast generation → truth-separated recovery → endpoint CPU checks → synthetic-error scoring. Optimizer closure, transport discrepancy and physical-hypothesis mismatch are distinguished. Results are not experimental accuracy or electron-temperature diagnoses.

Next, add a small predeclared fixed-seed paired noise ensemble on the same sources. Matched/mismatched laws share each count draw; retain every success, boundary and failed sample. Report velocity bias/scatter and whether mismatch residuals remain visible under noise. Reuse saved CPU expectations rather than repeat these deterministic fits, then decide whether broader sampling/instrument studies are justified.
