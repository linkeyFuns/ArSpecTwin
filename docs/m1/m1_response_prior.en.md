# Response-prior interface and simulated-constraint ablation

## Purpose

Adding background pixels did not remove temperature-bound hits. This step introduces a switchable response-tilt constraint and compares no, weak and stronger penalties on identical saved spectra, the same 804 pixels and the same count weights. It adds a response penalty without changing forward physics or fabricating calibration observations.

Both constraints remove the temperature-bound hits in six noisy spectra. However, the stronger flat-response assumption shifts nonflat-response mismatch into temperature and background slope. Improved optimizer status does not mean every physical parameter is more accurate. Excitation temperature is not electron temperature.

## Mathematics and interface

The original six parameters remain excitation temperature, upper-state column density, intrinsic Gaussian sigma, continuum amplitude, response tilt `r` and background slope `b`. Data WLS is `χ²_data = Σ[(predicted counts−observed counts)/count sigma]²`. Add `χ²_prior = [(r−μ_r)/σ_r]²` and minimize `χ²_total = χ²_data + χ²_prior`.

Response endpoints are `1−r` and `1+r` on the response grid. Both prior mean and standard deviation are dimensionless fractions, not wavelength, counts or background slope. The constraint adds one standardized residual, not a detector pixel; saturation checks remain restricted to observed count pixels.

`infer/response_prior.py` exposes the mathematical `ResponseTiltGaussianPrior(mean_fraction, standard_deviation_fraction)`, which certifies no calibration provenance. Pass it to `fit_joint_shape_observation(..., response_prior=...)`; `None` disables the penalty exactly. Only the signed response parameter is penalized. No extra penalties are placed on the other five parameters, and enormous variances are not used to approximate their absence. The prior requires joint-shape fitting rather than a fixed-response arm.

This is Gaussian-constrained penalized WLS, not a complete Bayesian posterior or credible-interval computation. Log parameterization is not treated as additional measurement information. The first four positive parameters remain log-encoded; source physics, instrument propagation and the continuum interaction are unchanged.

## Locked design

`configs/simulate/ar_i_m1_response_prior_v0.1.0.yaml` fixes both priors before fitting. Every case uses the same center; neither truth nor preliminary fits determine its value.

| Arm | Mean μ_r | Sigma σ_r | Provenance |
| --- | ---: | ---: | --- |
| No prior | None | None | Reused 804-pixel fits |
| Weak flat-response constraint | 0 | 0.10 | Explicit simulation assumption |
| Stronger flat-response constraint | 0 | 0.02 | Explicit simulation assumption |

Response truths are `0,+0.1,−0.1`. Thus the prior matches the control and mismatches the two nonflat cases, furnishing a bias check rather than independently verified calibration. Configuration permits only `simulation_assumption`; this artifact cannot be labeled measured calibration.

All nine spectra and noise draws are reused. The nine no-prior fits are not optimized again. Two added arms each fit nine spectra from three identical starts: 18 new fits and 54 retained attempts. The inventory has 27 fit rows. Every new attempt succeeded in this run; boundaries and cross-start separation remain separately recorded.

## Executed results

All six noisy pairs have estimates in all three arms. Boundary estimates are included; poor outcomes are not filtered. Fraction errors below are absolute fraction differences, not relative percentages.

| Metric | No prior | Weak | Stronger |
| --- | ---: | ---: | ---: |
| Interior convergence | 4/6 | 6/6 | 6/6 |
| Temperature-bound hits | 2/6 | 0/6 | 0/6 |
| Median absolute excitation-temperature relative error | 11.26% | 8.88% | 8.79% |
| Median absolute response-fraction error | 0.05435 | 0.03833 | 0.08762 |
| Median absolute background-fraction error | 0.03537 | 0.02600 | 0.10389 |

The stronger constraint slightly lowers temperature median error while raising response and background errors. This does not select it as the correct model, and six spectra do not establish population accuracy.

Noise-off results isolate mismatched-prior bias:

| True response | No-prior T error | Weak T error | Stronger T error |
| --- | ---: | ---: | ---: |
| 0 | Approximately 0% | Approximately 0% | Approximately 0% |
| +0.1 | Approximately 0% | −2.83% | −7.23% |
| −0.1 | Approximately 0% | +3.04% | +9.03% |

Without stochastic noise, unpenalized fitting is already close to truth, yet a wrong flat-response constraint introduces temperature bias. This is a conditional constraint/compensation effect, not a newly drawn noise fluctuation.

## Artifacts, replay and provenance

Executed directory: `reports/pre_experiment_ar_i_m1_response_prior_v0.1.0/`. It contains separate Chinese/English summaries, paired-error figure, NPZ and JSON manifest. NPZ retains observations, weights, mask and three-arm predictions. JSON retains source hashes, configuration, case-specific paired summaries, every attempt and split data/prior/total objectives. The best successful attempt minimizes the total objective, not data residual alone.

Validation recomputes attempt and best-fit residuals, prior penalties and totals, checking starts, boundaries, separation, truth errors and baseline reuse. It does not optimize, resample or output covariance/confidence intervals. Total objectives under different penalties do not directly rank physical correctness: their penalty definitions and omitted probability normalizations differ.

Forward calculations retain the affine Gaussian line operator and CPU four-corner continuum basis. Prior source-bound CPU audits are checked; no new performance backend is added. Atomic data still use the existing NIST ASD 5.12 snapshot with version, access date and content hash. No atomic constants, cross sections, calibration or experimental data are introduced.

Tests cover the analytic response-only solution, absence of extra penalties on other parameters, split-objective identity, negative centers, invalid widths, retained failed starts, simulation-only provenance, artifact round trips, rehashed semantic tampering and CLI missing inputs.

```powershell
.venv\Scripts\arspec simulate fit-m1-response-prior <new-output-dir> configs/simulate/ar_i_m1_response_prior_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-response-prior <output-dir>
```

## Overall progress and next step

Forward spectra, instrument/noise, response/background mismatch, joint fitting, background-pixel selection and the response-prior interface are connected. Both benefits and bias have executed records; numerical stability is not experimental identifiability.

Next, expose these modules through a unified simulation-demo entry, collecting noise-off spectra, noisy spectra, fits and key ablations for direct pre-experiment inspection. Keep package APIs and source hashes rather than advancing by repeatedly running the same fit.
