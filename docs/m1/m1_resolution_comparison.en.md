# M1 Gaussian ILSF-width comparison on a fixed pixel grid

The preceding exposure sweep still had many intrinsic-width boundary fits at 0.60 s, while the original fit window was expected-saturated at 0.80 s. This step holds exposure at `0.10 s`, the `200–1100 nm / 2048` pixel grid, detector electronics, flat response, Ar I scenarios, and seed fixed, and varies only the **assumed pure-Gaussian ILSF FWHM**: `0.50, 0.25, 0.10 nm`. At each width we rerun full-CPU line propagation, analytic-backend agreement, the 1%-of-line-peak smooth-background ablation, source-background propagation, and the same three-scenario × 12-draw paired inverse. Source-background amplitude is renormalized by the same 1%-of-peak midpoint-count rule at each width; the fixed assumption is relative background strength, not identical absolute source radiance. No measured ILSF or calibration is introduced.

The original `45,001→90,001` source-grid check at 0.10 nm missed the `10⁻³` tolerance (relative L1 difference `1.68×10⁻³`), so that run was not used for inference. Recomputing on `90,001→180,001` points converged for all three scenarios, with maximum relative L1 difference `1.09×10⁻⁴`; the 0.25 nm maximum was `2.17×10⁻⁴`. Each new analytic backend met the existing CPU agreement tolerances in 3/3 scenarios (relative L2 ≤`10⁻³`, active-pixel maximum relative difference ≤`7×10⁻³`). The source-background grid checks also passed. These are **numerical agreement** results, not experimental validation of the physics.

| Assumed ILSF FWHM / nm | Modeled interior /36 | Modeled interior with ≤10% width error /36 | Ignored interior /36 | Median absolute relative width error* |
|---:|---:|---:|---:|---:|
| 0.50 | 6 | 2 | 0 | 25.0% |
| 0.25 | 25 | 11 | 0 | 13.6% |
| 0.10 | 34 | 25 | 0 | 6.0% |

\*The median includes all 36 modeled optimizer solutions, including boundary-limited ones; it is not an experimental error bar.

The summary uses an explicit two-part pilot screen: at least 90% interior modeled solutions and at least 90% that are **both interior and within 10% intrinsic-width error**, with no saturation. The 0.10 nm case meets the first rule (34/36), not the second (25/36); neither wider case passes. Thus, **narrower ILSF substantially helps under these particular simulation assumptions**, but none meets the specified width-accuracy screen. Pixel spacing is about `0.439 nm`, much larger than the `~0.02 nm` intrinsic width; fixed-pixel integration may still limit information even with a narrower ILSF, but this experiment does not isolate that contribution. Twelve draws per scenario cannot establish uncertainty coverage or general instrument-design conclusions. Excitation temperature is not electron temperature.

The reproducible path uses existing CLI stages at each instrument configuration: `compare-m1-scenarios`, `audit-m1-joint-backend`, `ablate-m1-background`, `compare-m1-source-continuum`, and `recover-m1-source-background-noise`, followed by:

```powershell
.venv\Scripts\arspec simulate compare-m1-resolution `
  reports\my_resolution_comparison `
  reports\my_0p50_noise reports\my_0p25_noise reports\my_0p10_noise
.venv\Scripts\arspec simulate validate-m1-resolution reports\my_resolution_comparison
```

Complete local artifacts are under ignored `reports/pre_experiment_ar_i_m1_resolution_*_v0.1.0/` paths and `reports/pre_experiment_ar_i_m1_resolution_comparison_v0.1.0/`. The summary validator checks input hashes, scenario truth, common randomization, all instrument parameters other than ILSF width, each source-grid result, and CPU-backend agreement, and refuses overwrite. Redistribution rights for the local atomic snapshot remain pending.
