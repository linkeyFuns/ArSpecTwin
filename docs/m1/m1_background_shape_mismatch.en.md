# Source-background shape mismatch on saved noisy exposures

This step reuses eight saved simulated exposures from the 0.10 nm ILSF branch. The generating source-continuum slope fraction is 0.2; the fit uses the matched 0.2, flat 0.0, or steeper 0.4 template. All arms share the identical photon/read-noise draws, line model, instrument, fit pixels, parameter bounds, and starts. Source-background radiance amplitude remains a free fit parameter. Thus only the **assumed fitted source-continuum shape** changes; exposures are not resampled and the instrument is not changed. The linear continuum is a simulation assumption, not a measured plasma continuum.

Alternative templates are loaded from existing source-continuum forward artifacts. Their pixel grid, CPU line spectrum, fit mask, instrument invariants, and source hashes are checked. Each differs from the matched template by about 6.01% relative L2 over the fit pixels. Every selected exposure/template has a retained fit row. Boundary estimates contribute errors; failed or unestimated rows remain null. A paired error change is calculated only when both the matched and alternative arms have estimates on the same exposure. Excitation temperature is not electron temperature.

| Fit slope fraction | Fit state | Median absolute relative excitation-T error | Median absolute relative background-amplitude error | Median paired T-error change |
| --- | --- | ---: | ---: | ---: |
| 0.2, matched | 8/8 `recovered` | 6.45% | 3.06% | — |
| 0.0, flat | 8/8 `recovered` | 6.55% | 2.49% | +0.47 percentage points |
| 0.4, steeper | 8/8 `recovered` | 6.00% | 8.14% | −0.44 percentage points |

The paired change is the median of per-exposure differences, not the difference of the two marginal medians. The wrong steeper template's slightly smaller temperature error does not make it physically preferable: the free background amplitude and other parameters can compensate. One simulation truth scenario, one seed, and eight selected exposures cannot establish a universal error, confidence interval, or experimental precision. The complete per-row statuses, estimates, optimization attempts, provenance hashes, and bilingual reports are in `reports/pre_experiment_ar_i_m1_background_shape_mismatch_v0.1.0/`.

```powershell
.venv\Scripts\arspec simulate ablate-m1-background-shape <new-output-dir> reports/pre_experiment_ar_i_m1_width_background_eight_fit_v0.1.0 configs/simulate/ar_i_m1_background_shape_mismatch_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-background-shape <output-dir>
```

A [separate paired wavelength-response tilt ablation](m1_response_tilt_mismatch.en.md) is now available. Without independent calibration, it still must not be interpreted as measured instrument error.
