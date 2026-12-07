# Per-pixel spectral contrast for M1 ILSF width

This analysis reuses three saved deterministic forward previews with assumed Gaussian ILSF FWHM values of 0.09, 0.10, and 0.11 nm. The builder requires identical atomic snapshot, line selection, source assumptions, intrinsic spectrum, and 8192-pixel axis. Every instrument-model field except ILSF width must agree. Thus the plotted differences isolate these **assumed** widths; they are not observed calibration errors. No new physical process or parameter refit is introduced.

For each pixel, `Δnarrow = μ(0.09 nm) − μ(0.10 nm)` and `Δbroad = μ(0.11 nm) − μ(0.10 nm)`, in counts. The descriptive noise scale reuses the existing count-weighting formula: `σ² = μ(0.10 nm) + σ_read² + Δ_ADC²/12`. This run assumes 3-count read noise, a 65,535-count full well, 16-bit ADC, and 0.1 s exposure. The third plot panel shows `Δ/σ`; dashed ±1 lines are only per-pixel scale references, **not detection limits, confidence intervals, or a joint spectral significance test**. The comparison uses line-only preview expected counts without source continuum, so it does not include all experimental background, drift, or correlated-error effects.

```powershell
.venv\Scripts\arspec simulate compare-m1-ilsf-widths <new-output-dir> <0.09nm-preview-dir> <0.10nm-preview-dir> <0.11nm-preview-dir>
.venv\Scripts\arspec simulate validate-m1-ilsf-contrast <output-dir>
```

The local result is in `reports/pre_experiment_ar_i_m1_ilsf_pixel_contrast_v0.1.0/`, with a manifest, per-pixel NPZ, and figure. Relative to 0.10 nm, the 0.09 nm branch has a maximum absolute difference of 420.46 counts and maximum per-pixel `|Δ|/σ` of 6.76; the 0.11 nm branch yields 409.86 counts and 7.29. Within the union of ±0.5 nm windows around selected lines (108 pixels), 37/7 pixels in the 0.09 nm branch exceed 1/3 nominal sigma; the 0.11 nm branch has 40/10. Pixels below 1 sigma may contribute jointly, while a pixel above 3 sigma does not by itself establish practical instrument resolution. The local figure near the strongest selected line at 811.531 nm shows the expected opposite-sign changes in line core and wings.

This step quantifies count redistribution on the present simulated grid. Identifiability still depends on the existing two-width inversion and constraint ablation, not on a single-pixel ratio. Real ILSF, response, and correlated noise require later calibration. Excitation temperature is not electron temperature. Atomic-source licensing and line-selection review status are unchanged.
