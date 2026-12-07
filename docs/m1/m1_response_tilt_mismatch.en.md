# Wavelength-dependent instrument-response mismatch on paired noisy exposures

This step reuses eight saved exposures from the 0.10 nm ILSF branch. Truth generation uses flat unit relative response. Fitting uses the matched response, a `−0.2` tilt with higher short-wave sensitivity, or a `+0.2` tilt with higher long-wave sensitivity. For tilt `s`, response at the two instrument-curve endpoints is `1−s` and `1+s`, with linear interpolation and midpoint response 1. The ±0.2 values are prespecified simulation sensitivity cases, not calibration uncertainty or measured response.

The same exposure counts, noise realizations, fit pixels, atomic data, excitation-temperature/column model, ILSF, parameter bounds, and starts are retained. Only the **relative-response assumption in the fit** is switched. Physically, response multiplies the source spectrum before ILSF convolution and pixel integration. The new affine-response Gaussian-line analytic backend retains the intrinsic Gaussian first-moment term under response slope; it does not merely multiply output pixels by a tilt. A numerical test requires relative L2 difference below `5×10⁻⁴` against the general CPU forward model. The continuum source unit response is recomputed under each tilted instrument using the general CPU model, while its radiance amplitude remains free. Excitation temperature is not electron temperature.

| Fitted response tilt | States | Median absolute relative excitation-T error | Upper column | Intrinsic σ | Background amplitude | Median paired T-error change |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 0, matched | 8/8 `recovered` | 6.45% | 0.31% | 1.69% | 3.06% | — |
| −0.2, short-wave high | 5 `recovered`, 3 boundary | 18.13% | 6.88% | 1.60% | 2.90% | +12.90 percentage points |
| +0.2, long-wave high | 5 `recovered`, 3 boundary | 15.74% | 6.21% | 1.80% | 8.49% | +11.97 percentage points |

Each alternative's propagated unit continuum differs from the flat-response unit by about 6.49% relative L2 on fit pixels. A “paired change” takes the median of the within-exposure differences in absolute errors; it is not the difference of marginal medians. Boundary estimates remain in the error inventory; any failed fit retains an explicit status and null estimate. For this one scenario, one seed, and eight exposures, a response slope produces substantial excitation-temperature and column-density bias. It does not establish an error distribution or experimental precision for general instruments. Per-exposure parameters, optimization attempts, provenance hashes, and propagated unit-background arrays are saved in `reports/pre_experiment_ar_i_m1_response_tilt_mismatch_v0.1.0/`.

```powershell
.venv\Scripts\arspec simulate ablate-m1-response-tilt <new-output-dir> reports/pre_experiment_ar_i_m1_width_background_eight_fit_v0.1.0 configs/simulate/ar_i_m1_response_tilt_mismatch_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-response-tilt <output-dir>
```

Response-tilt scale now has a [seven-level discrete sweep](m1_response_tilt_sweep.en.md). Next is distinguishability from background slope and ILSF width. These systematic terms must not be combined into a single “validated error” at this stage.
