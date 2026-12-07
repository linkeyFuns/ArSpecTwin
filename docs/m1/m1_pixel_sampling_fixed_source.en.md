# M1 pixel sampling with fixed source radiance

## Question and controls

The preceding scan narrowed the assumed Gaussian ILSF to 0.10 nm FWHM while retaining 2048 pixels across 200–1100 nm. Here the ILSF, band, 0.10 s exposure, transitions, and three physical scenarios are fixed, while pixel count changes to 2048, 4096, and 8192 (approximately 0.439, 0.220, and 0.110 nm/pixel). Each case reruns the CPU forward model, fast-backend audit, source background, and paired noisy inverse. The 4096/8192 source grid uses 180001→360001 points; all three scenarios satisfy the preset 10⁻³ relative-L1 convergence tolerance, and each fast backend passes its CPU-agreement tolerance in 3/3 scenarios. Integrated line signal is conserved across pixel grids to floating-point precision.

The original background construction is confounded here: it normalizes the **midpoint pixel count** to 1% of that grid's line peak. Narrower pixels therefore require roughly 3.0×10⁴, 4.5×10⁴, and 8.4×10⁴ W m⁻² sr⁻¹ m⁻¹ of source spectral radiance. Not all differences in that original scan can be attributed to pixel sampling.

The new `--amplitude-reference` switch instead takes the **absolute source spectral radiance** from the validated 2048-pixel source artifact for all three grids. Each grid then propagates that radiance through its own response, ILSF, and pixel integration. This value is a local simulation assumption, not a measurement. The source artifact, atomic snapshot, line selection, physical scenario truth, and file hashes are checked. Reference scenario indices provide common random seed streams across grids; within each grid both inverse arms share the same detector draw. Weights are rebuilt from the actual expected counts. Omitting the switch retains the original relative-normalization behavior as an ablation path.

## Fixed-radiance results

Each grid has three scenarios × 12 simulated draws. An *interior* solution is not parameter-boundary limited; an *accurate interior* solution also has ≤10% absolute relative intrinsic-width error. Failed, saturated, and boundary-limited samples remain in the artifact.

| Pixels | Modeled interior /36 | Modeled accurate interior /36 | Ignored interior /36 | Ignored accurate interior /36 | Median width error among modeled interior |
|---:|---:|---:|---:|---:|---:|
| 2048 | 34 | 25 | 0 | 0 | 5.88% |
| 4096 | 34 | 33 | 0 | 0 | 3.20% |
| 8192 | 36 | 36 | 15 | 0 | 2.10% |

The table above uses seed `40812` only. No fit-window pixel is expected or sampled saturated, and all optimizer calls returned solutions. Under the previously stated two-part pilot screen (≥90% modeled interior and ≥90% modeled accurate interior), 2048 passes only the first criterion, while 4096 and 8192 pass both. At 8192, ignoring background yields 15 interior solutions but no width-accurate interior solutions: being interior is not a proxy for accuracy. A later independent seed, `72417`, gives 4096 only `32/36` interior and `29/36` accurate interior—**a failure**—while 8192 remains `35/36` and `35/36`. See the [two-seed check](m1_electronics_seed_sweep.en.md).

This is a **numerical pilot under specific assumptions**, not an instrument procurement recommendation or experimental error guarantee. Per-pixel read noise, full well, and count conversion are held fixed; a real increase in pixel count can also change these quantities, optical throughput, and sampling geometry. Twelve draws per scenario do not establish coverage. The smooth source background, ILSF, response, and atomic inputs are not measured calibrations. Excitation temperature is not electron temperature.

## Reproduction and next step

The ignored local source artifacts are `reports/pre_experiment_ar_i_m1_resolution_0p10_source_v0.1.0/` and `reports/pre_experiment_ar_i_m1_pixel_sampling_{4096,8192}px_source_v0.1.0/`. Controlled inverse artifacts are `reports/pre_experiment_ar_i_m1_pixel_sampling_{2048,4096,8192}px_fixed_source_noise_v0.1.0/`. Example for 4096 pixels:

```powershell
.venv\Scripts\arspec simulate recover-m1-source-background-noise `
  reports\pre_experiment_ar_i_m1_pixel_sampling_4096px_source_v0.1.0 `
  configs\infer\ar_i_m1_source_background_noise_v0.1.0.yaml `
  reports\my_4096px_fixed_source_noise `
  --amplitude-reference reports\pre_experiment_ar_i_m1_resolution_0p10_source_v0.1.0
.venv\Scripts\arspec simulate validate-m1-source-background-noise `
  reports\my_4096px_fixed_source_noise
```

## Machine-validated three-grid summary

`compare-m1-pixel-sampling` and `validate-m1-pixel-sampling` now rebuild the pilot comparison from saved artifacts. The builder validates each upstream noise, source, and CPU/fast-backend artifact and requires a common reference-source hash, atomic snapshot, line selection, inverse settings, seed, scenario truth, background configuration, and physical source band. Instrument response, ILSF, exposure, conversion factor, read noise, full well, and other settings must agree; only the count of uniform pixels may vary. It sums each CPU line spectrum after subtracting dark counts and requires ≤`10⁻⁶` relative total-signal drift against the coarsest grid. Both 90% pilot criteria are recomputed. The validator rebuilds these values from upstream artifacts rather than trusting the summary hash alone.

The observed maximum relative total-line-count drifts are `0, 3.30×10⁻¹⁶, 4.95×10⁻¹⁶`, respectively. The first passing grid **at seed 40812** is 4096 pixels; this is not a stable configuration conclusion. At the second seed, 8192 is the first passing grid. The count result establishes numerical signal conservation, not constant throughput or electronics in a real higher-pixel-count instrument. The first ignored local summary artifact is `reports/pre_experiment_ar_i_m1_pixel_sampling_comparison_v0.1.0/`. Reproduce it with:

```powershell
.venv\Scripts\arspec simulate compare-m1-pixel-sampling `
  reports\my_pixel_summary `
  reports\pre_experiment_ar_i_m1_pixel_sampling_2048px_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_pixel_sampling_4096px_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_pixel_sampling_8192px_fixed_source_noise_v0.1.0
.venv\Scripts\arspec simulate validate-m1-pixel-sampling reports\my_pixel_summary
```

Subsequent [one-factor electronics tests](m1_electronics_sensitivity.en.md) and a [two-seed check](m1_electronics_seed_sweep.en.md) show that the 4096-pixel baseline decision flips across seeds; the one-seed pass here cannot be extrapolated into a design threshold. Redistribution rights for the local atomic snapshot remain pending, so these numerical artifacts are not release assets.
