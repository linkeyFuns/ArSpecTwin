# Paired noisy M1 recovery with source-propagated background

An interior solution in a noise-free inverse does not establish stable recovery with noisy counts. This step adds the source-propagated background to full-CPU expected line counts and samples the existing detector model. **The same count draw is fitted by both the modeled-background and ignored-background arms.** Fit pixels, weights, physical bounds, and starts stay fixed, so the distinction between arms is still whether source-background amplitude is fitted.

The switch has three modes: `off` retains unquantized noise-free expected counts; `shot_only` draws Poisson shot noise; `shot_read` also adds zero-mean Gaussian read noise. The latter two clip to the generic detector full-well range and apply ADC quantization. Cosmic rays are excluded, and instrument nonlinearity must be zero. A draw is reproducible from the base seed, original scenario index, and replicate index. A saturated fit pixel produces an explicit `saturated_fit_pixel` row without forcing a fit; other failures likewise retain their status and `NaN` parameters.

```powershell
.venv\Scripts\arspec simulate recover-m1-source-background-noise `
  reports\pre_experiment_ar_i_m1_source_continuum_v0.1.0 `
  configs\infer\ar_i_m1_source_background_noise_v0.1.0.yaml `
  reports\my_source_background_noise
.venv\Scripts\arspec simulate validate-m1-source-background-noise reports\my_source_background_noise
```

The local pilot uses the reference and two ±10% joint-perturbation scenarios, with 12 draws per scenario: 36 observations and 72 paired fits. “Interior/boundary” classifies optimizer solutions, not confidence intervals. The noise-off arm uses one draw per scenario.

| Mode | Modeled: interior/boundary | Ignored: interior/boundary | Median modeled weighted sum of squares | Median ignored weighted sum of squares |
|---|---:|---:|---:|---:|
| `off`, 3 observations | 3 / 0 | 0 / 3 | `≈2.18×10⁻¹⁰` | `≈3600` |
| `shot_only`, 36 observations | 6 / 30 | 0 / 36 | `≈63.85` | `≈3655` |
| `shot_read`, 36 observations | 6 / 30 | 0 / 36 | `≈66.56` | `≈3693` |

All 150 optimizations returned a solution, but 135 were boundary-limited. “Solved” therefore does not imply identified parameters: under this exposure, mask, and bounds, shot noise often pushes intrinsic width and other estimates to an allowed edge. Adding read noise changed individual draws and residuals but not the boundary count in these 36 draws. Twelve draws per scenario are a sensitivity pilot, not enough for reliable coverage probabilities or experimental error bars. Background amplitude and instrument properties remain simulation assumptions, the atomic snapshot's redistribution rights are pending, and excitation temperature is not electron temperature.

The artifact preserves every full-detector count draw, each arm's parameters and status, every optimizer start, input paths, and SHA-256 hashes. Noise-off reproduces the earlier deterministic pair; disabled background or unavailable source scenarios retain explicit rows rather than disappearing.
