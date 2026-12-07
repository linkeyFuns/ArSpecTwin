# M1 one-factor electronics sensitivity at 4096 pixels

The original comparison table below uses seed `40812` only. A later independent seed makes the 4096-pixel baseline fail the same screen, so a single-seed “pass” here must not be read as a stable configuration result; see the [two-seed check](m1_electronics_seed_sweep.en.md).

The 4096-pixel case passed the two-part 90% pilot screen under fixed source spectral radiance, an assumed 0.10 nm Gaussian ILSF, a 200–1100 nm band, and 0.10 s exposure. This step tests its dependence on per-pixel detector assumptions. The baseline has `3 counts` read-noise standard deviation, `65535 counts` full well, and `1.0×10⁸ counts m² sr J⁻¹` effective count conversion. Three **hypothetical one-factor stress cases** set, respectively, read noise to `30 counts`, full well to `10000 counts`, or conversion to `5.0×10⁷ counts m² sr J⁻¹`. They are not measured calibrations or purchasable specifications. The conversion factor also folds in collection geometry and must not be interpreted solely as quantum efficiency.

Each case reruns the full CPU line forward model, CPU-versus-fast-backend audit, detector-background ablation, source-continuum propagation, and paired noisy inverse over three scenarios × 12 draws. Absolute source-background radiance still comes from the same validated 2048-pixel reference. Transitions, physical truth, seed, pixel grid, and fit settings are held fixed. Each variant's fast backend passes its recorded CPU tolerance in 3/3 scenarios. The summary also enforces exactly one electronics change: dark-subtracted CPU integrated line counts must remain unchanged for read-noise or full-well changes and scale by 0.5 for half conversion, within `10⁻⁶`. This is a numerical transport check, not physical calibration.

| 4096-pixel case | Modeled interior /36 | Interior with ≤10% width error /36 | Sampled saturation /36 | Two-part 90% screen |
|---|---:|---:|---:|---|
| Baseline: read 3, well 65535, conversion 1.0×10⁸ | 34 | 33 | 0 | Pass |
| Read noise only: 30 counts | 31 | 27 | 0 | Fail |
| Full well only: 10000 counts | 32 | 30 | 3 | Saturated; fail |
| Conversion only: 0.5× baseline | 34 | 33 | 0 | Pass |

All three full-well stress draws that saturated are retained as `saturated_fit_pixel`, not discarded. Counts for the remaining interior and width-accurate solutions are also recorded; any saturation makes this pilot screen `saturated`. Passing at half conversion means only that the screen did not flip for **this fixed seed, 12 draws per scenario, and these parameter bounds**. It does not establish tolerance to arbitrary efficiency loss. Failure at 30-count read noise does not identify a real detector specification threshold. Excitation temperature is not electron temperature.

The ignored local summary is `reports/pre_experiment_ar_i_m1_electronics_sensitivity_v0.1.0/`. The three instrument configurations are `configs/instruments/generic_silicon_oes_4096px_{read_noise_30counts,full_well_10000counts,half_conversion}_v0.1.0.yaml`, with complete local artifacts under `reports/pre_experiment_ar_i_m1_electronics_*_v0.1.0/`. Rebuild the summary with:

```powershell
.venv\Scripts\arspec simulate compare-m1-electronics `
  reports\my_electronics_summary `
  reports\pre_experiment_ar_i_m1_pixel_sampling_4096px_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_electronics_read_noise_30counts_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_electronics_full_well_10000counts_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_electronics_half_conversion_fixed_source_noise_v0.1.0
.venv\Scripts\arspec simulate validate-m1-electronics reports\my_electronics_summary
```

The ordered stress points and second independent seed have now been run; see the [two-seed check](m1_electronics_seed_sweep.en.md). The baseline decision flips across seeds, so neither a recommended range nor a design threshold follows. Redistribution rights for the local atomic snapshot remain pending, so numerical artifacts are not release assets.
