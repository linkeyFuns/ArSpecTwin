# M1 instrument-width simulation figures

These figures consume a validated, saved `m1-width-ablation` report; they do not generate atomic data, calibration values, or experimental observations. The spectral figure shows full-CPU expected counts for one selected scenario: the upper panel zooms around the strongest fit pixel, and the lower panel gives the count difference from the first available spectrum. The window center is the maximum count within the fit mask, with a half-width of seven pixel pitches. This is a display window, not a new line selection or fit mask.

The error figure covers every saved scenario and truth ILSF width. It shows signed relative errors in excitation temperature, total upper-state column density, and intrinsic Gaussian standard deviation only where `fixed_ilsf` has a numeric estimate. Circles mark interior fits; crosses mark boundary-limited fits. `no_constraint` has no estimate and is never drawn as zero error. Unavailable fixed fits and spectra are listed in the manifest. Connecting lines guide the eye across discrete simulated cases; they are not a physical interpolation model.

```powershell
.venv\Scripts\arspec simulate render-m1-width-ablation <saved-width-report-dir> <new-figure-dir> [--scenario-id <scenario-ID>]
```

The output contains `m1-width-spectra.png`, `m1-width-errors.png`, and a SHA-256-bound manifest. Export first replays the source report; validation checks that report, the plotted summary, and figure hashes. The output directory cannot be overwritten. These errors are relative to synthetic truth, not experimental errors or diagnostic accuracy. In the 8192-pixel example, a pixel is about 0.11 nm wide, close to the nominal 0.10 nm instrument FWHM; the local curve is not a well-sampled continuous line profile.

Local example figures are in `reports/pre_experiment_ar_i_m1_width_figures_v0.1.0/`. Their source report contains three truth ILSF widths, three scenarios, and nine explicitly non-identifiable states. All six fixed-width mismatch fits are boundary-limited, so their parameter errors describe the chosen bounds rather than stable unconstrained bias.
