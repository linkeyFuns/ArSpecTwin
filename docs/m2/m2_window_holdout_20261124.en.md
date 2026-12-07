# M2 custom-window comparison for the 2.5 eV holdout

[中文](m2_window_holdout_20261124.zh.md) · [Original detector holdout](m2_te2p5_holdout.en.md)

The original 650–1100 nm library uses 8192 detector pixels. The current retrieval interface rejects both custom requests, 750–850 nm with 1024 pixels and 700–900 nm with 2048 pixels, with `observed and library spectrum contract mismatch`. Cropping or interpolating the old per-pixel counts cannot reproduce the integrals over the new pixel intervals.

This comparison uses the same 2.5 eV neutral argon holdout and five temperature candidates at a prescribed electron density of $10^{16}\,\mathrm{m^{-3}}$ and escape factors of 0.01 and 0.1. Each onset policy is evaluated separately. The 29 unit line radiances are propagated to the target pixels. Saved line radiances then give the query and candidate count expectations. The detector span and pixel count vary across settings. Exposure is 0.1 s in each case and scoring uses all pixels in that window. The saved wall-return spectra provide full-forward references for verifying the response basis. The ranked spectra come from the neutral argon holdout and existing library.

| Air wavelength span | Pixels | First, fixed brightness | First, profiled brightness | Profiled relative L2, 3 eV / 2 eV (zero onset) | Profiled relative L2, 3 eV / 2 eV (clipped table) |
|---|---:|---:|---:|---:|---:|
| 650–1100 nm | 8192 | 2 eV | 3 eV | 7.984% / 8.520% | 8.834% / 9.257% |
| 750–850 nm | 1024 | 2 eV | 3 eV | 8.167% / 8.704% | 9.011% / 9.424% |
| 700–900 nm | 2048 | 2 eV | 3 eV | 8.201% / 8.726% | 9.035% / 9.432% |

Relative L2 divides the residual L2 norm by the query L2 norm after subtraction of known dark counts. Profiling fits one nonnegative scale to the source signal. Both new windows preserve the full five-candidate ranking under both onset policies. The 2 and 3 eV alternatives remain close after profiling. The comparison covers one deterministic holdout, discrete candidates and these three sampling configurations. Fixed and profiled brightness scores answer different questions. The simultaneous changes to span and pixel width prevent isolating either contribution from these scores. Cross-section source review remains `unreviewed`.

Each window used 29 line-response propagations and 10 analytic brightness projections, with zero new rate averages, population solves, full forwards or noise realizations. The largest relative L2 difference against the four saved full-forward spectra was $2.151\times10^{-16}$ using the existing CPU agreement tolerance. Readback verified 40 scores, the rankings and both output manifests. All 31 related tests passed, along with Ruff and formatting checks.

From the repository root in the project environment, run the commands below with new output directories.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_holdout reports/m2_cli_window_750_850_20261120_v0.1.0 reports/m2_holdout_window_750_850_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_holdout reports/m2_instrument_window_700_900_20261119_v0.1.0 reports/m2_holdout_window_700_900_NEW
```

[750–850 nm scores](../../reports/m2_holdout_window_750_850_20261124_v0.1.0/scores.csv) · [750–850 nm manifest](../../reports/m2_holdout_window_750_850_20261124_v0.1.0/manifest.json) · [700–900 nm scores](../../reports/m2_holdout_window_700_900_20261124_v0.1.0/scores.csv) · [700–900 nm manifest](../../reports/m2_holdout_window_700_900_20261124_v0.1.0/manifest.json)
