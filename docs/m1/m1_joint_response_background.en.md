# Joint M1 response-tilt and source-background-slope recovery

## Purpose

The preceding study compared local spectral directions. This step generates finite-amplitude CPU spectra and jointly fits six quantities: excitation temperature, upper-state column density, intrinsic Gaussian standard deviation, source-background amplitude, response tilt, and background slope. A four-parameter fit with both shape fractions fixed is the ablation.

This is a conditional simulation study, not a new atomic database or a response calibration. Transitions retain the existing NIST ASD 5.12 snapshot, whose provenance includes version, access date and content hash; the new artifact binds its file hash. Excitation temperature is not electron temperature.

## Model and implementation

The continuum is `A(1+b x_source)` and relative response is `1+r x_response`. The dimensionless coordinates use the source-grid and response-grid endpoints respectively; they need not coincide. Response multiplies the source before ILSF convolution, pixel integration and count conversion. The continuum therefore includes an `r b x_response x_source` interaction; adding two separate perturbations would omit it.

For this linear detector, continuum counts are exactly bilinear in `r,b`. `instrument/bilinear_continuum.py` propagates four rectangle corners with the general CPU model, then combines them inside that rectangle. This retains the interaction without repeating dense-grid propagation during optimization. Dark counts are removed from the continuum corners and added only once through the line model. Extrapolation, nonlinear detectors and a non-unit/non-flat baseline response are rejected.

The line contribution uses the existing affine-response Gaussian analytic operator. At fixed temperature, column and width, counts are also affine in response tilt, allowing endpoint-operator combination. The restricted model requires constant Gaussian ILSF, zero intrinsic Lorentz width and affine response; it is not a fast replacement for arbitrary instrument curves.

The first four positive parameters are natural-log encoded; signed `r,b` remain linear. Core density, wavelength and width calculations use SI, while the established excitation-temperature interface explicitly names eV. Background amplitude is in `W m^-2 sr^-1 m^-1`. Diagonal WLS weights use observed-count shot/read/ADC variance approximations, not an exact Poisson likelihood.

## Prespecified design and executed results

Configuration: `configs/simulate/ar_i_m1_joint_response_background_v0.1.0.yaml`. The 0.10 nm ILSF, 8192-pixel instrument uses the existing 292 fit pixels. Reference truth: 1.5 eV excitation temperature, `1e10 m^-2` column, `2e-11 m` intrinsic sigma, and approximately `30186.57 W m^-2 sr^-1 m^-1` common continuum amplitude.

Response bounds are `[-0.3,0.3]`, background-slope bounds `[-0.6,0.6]`. Three starts and positive-parameter bounds are fixed before fitting.

| Case | True response r | True background b | Noise-off joint fit | Noise-off fixed-shape temperature error |
| --- | ---: | ---: | --- | ---: |
| Control | 0.0 | 0.2 | Converged, close to truth | Approximately 0% |
| Positive response, steeper background | +0.1 | 0.4 | Converged, close to truth | −8.50% |
| Negative response, flat background | −0.1 | 0.0 | Converged, close to truth | +10.83% |

Each case has one noise-off expectation and two noisy spectra. Noise-off bypasses ADC; noisy draws include shot/read noise, ADC quantization and clipping. Seed 52931 is extended by case and draw indices; noise realizations are not claimed to be identical across cases. Both fit arms use exactly the same spectrum. All 9 spectra, 18 fit rows and 54 optimization attempts are retained.

Among six noisy joint fits, four converge without a boundary and two hit the 1.8 eV temperature upper bound. All six fixed-shape fits converge, but convergence does not remove their possible systematic bias. The second noisy negative-response case estimates `r≈+0.0226` instead of −0.1, together with `b≈−0.2608` instead of zero. More free parameters can reduce residuals without recovering the correct parameters.

Noise-off joint recovery is not mathematically exact: intrinsic-sigma relative error is approximately +0.130%, excitation-temperature relative error approximately `2.92e-7`, and both absolute shape-fraction errors are below `1.6e-7`. Finite CPU-grid versus analytic-line differences are retained rather than modifying truth to match the fit.

This small study demonstrates mechanisms and software behavior, not population accuracy, confidence-interval coverage or global uniqueness. Optimizer convergence is not described as reliable parameter recovery.

## Numerical evidence and status contract

All three truths have executed CPU comparisons. The maximum coarse/fine (180001/360001 source points) count-relative L2 difference is approximately `4.06e-4`. The analytic-line plus bilinear-continuum prediction differs from fine-grid CPU by at most approximately `1.37e-4`, below the recorded `1e-3` limit. Continuum-basis versus independent CPU propagation differs by approximately `6.1e-16`, below `1e-10`. These checks cover the three truth points, not the entire six-dimensional fit domain.

- `converged`: successful best fit, no active bound, and no cross-start separation beyond the preset threshold.
- `boundary_limited`: best successful solution hits a bound; cross-start inconsistency remains separately recorded.
- `inconsistent_solutions`: best solution is interior but successful starts exceed the scaled separation threshold.
- `fit_failed`, `sample_failed`, `saturated_fit_pixel`: retained with reasons; unavailable fit predictions remain NaN.

Positive quantities use signed relative errors. Shape errors use absolute fraction differences, avoiding division by zero truth. Each attempt retains start/end parameters, objective, active bounds and exceptions.

## Commands and artifacts

```powershell
.venv\Scripts\arspec simulate fit-m1-joint-response-background <new-output-dir> configs/simulate/ar_i_m1_joint_response_background_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-joint-response-background <output-dir>
```

Executed artifact: `reports/pre_experiment_ar_i_m1_joint_response_background_v0.1.0/`. NPZ saves coarse/fine CPU spectra, fast truth predictions, observations, weights, both fit predictions, mask and four continuum corners. JSON saves design, input/output hashes, numerical comparisons and all optimizer attempts. Separate Chinese and English summaries are emitted.

Validation checks hashes, sample/fit topology, seed replay, fixed parameters and bounds, best-attempt records, truth errors, predictions and chi-square. It does not rerun optimization or repeatedly fit to select attractive results. New tests cover the interaction, signed parameters, fixed-shape ablation, boundaries, failed attempts/samples, domain rejection, overwrite refusal and hash tampering.

## Next step

Add off-line continuum pixels from the same saved spectra and compare line-window-only fitting against line windows plus background regions. The objective is additional shape-constraining information, not simply more fits. Test whether it reduces response/background/temperature compensation while retaining this study as the ablation baseline.

This comparison is now executed; see [background-pixel ablation](m1_background_pixels.en.md). Adding 512 pixels did not remove either temperature-bound hit. Next is an independent-response prior interface with explicitly labeled simulation assumptions.
