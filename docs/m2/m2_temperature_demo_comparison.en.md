# Electron-temperature spectra under fixed conditions

[中文](m2_temperature_demo_comparison.zh.md) · [Single-case demo](m2_simulation_demo.en.md)

Compare Te=1, 2, 3, 4 and 5 eV with ne=1e16 m^-3, beta(1s4)=0.01, beta(1s2)=0.1, clipped_table onset policy and 0.1 s exposure. Argon density, path length, line widths and instrument settings remain those of D. Only electron temperature changes; no other coordinate is compensated or fitted.

![Five-temperature absolute and normalized spectra](../../reports/m2_temperature_demo_check_20261024_v0.1.0/temperature-spectra.png)

Four new cases and the reused3eV result completed in48.651752s. Total line radiances are1.6731921e-5,0.017146094,0.19836742,0.73502722,1.6905761W m^-2 sr^-1;0.1s pixel peaks are0.127,137.82,2056.05,9127.59,23554.59counts, all unsaturated. The1eV expected peak lies below the assumed3count read-noise standard deviation; plotting an expected spectrum does not establish single-frame measurability.

The [29-line fraction heatmap](../../reports/m2_temperature_demo_check_20261024_v0.1.0/line-fractions.png) makes relative-line changes visible. Each row sums to1. Columns are equally spaced transition categories; labels give actual air wavelengths, so horizontal distance is not wavelength separation. The811.5311/750.3869nm radiance ratios are1.0548,1.2693,1.7929,2.4290,3.0708. Lines do not increase by a common factor. This controlled comparison is not an independent temperature diagnostic formula.

## Run and reuse

From the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_temperature_demo_comparison reports/m2_temperature_demo_comparison_20261024_v0.1.0
```

The output directory must be new. Te=3 eV reuses frame index1 (zero-based), exposure0.1 s and actual seed20261025 from `m2_simulation_demo_20261024_v0.1.0`. The other four Te nodes each use the same D entry for one full forward, with one0.1s frame and seed20261025. No collision-rate averaging or Te interpolation occurs. Reuse requires intact manifest, output and source hashes. Collection checks effective physical conditions, frame seed, complete instrument request, state/transition identities and source/pixel coordinates. Inconsistencies fail without resampling or data repair.

The common seed serves reproducibility, not independent noise replication. Plots use unclipped expectations instead of noisy ADC, so the deterministic forward response is compared before interpreting a particular noise realization.

## Four panels

| Panel | Data / ordinate | Interpretation |
|---|---|---|
| a: absolute intrinsic spectra | W m^-2 sr^-1 nm^-1, log scale | Total radiation and individual line changes; zeros omitted and tiny tails limited for display only |
| b: normalized intrinsic spectra | Source divided by640–1200nm integral, nm^-1 | Area is1; compare relative lines after removing amplitude |
| c: pixel means |650–1100nm,0.1s, including dark, log scale | Absolute response after instrument broadening and pixel integration; means remain unclipped |
| d: normalized pixel signal | Subtract0.02dark counts/pixel then divide by signal sum, dimensionless | Instrument-space shape; never normalize saturated ADC or noisy negative values |

The source denominator includes all29branches, including the out-of-band1148.8109nm branch; the pixel denominator includes detector-band signal only. Panels b and d therefore are not pointwise equivalents. Line positions use air wavelengths, while photon energy uses atomic level gaps. Te changes electron collision coefficients and CR populations, which determine upper-state radiation. Lines need not change by a common factor. Escape factors remain specified inputs rather than solved radiation transport.

These are reduced argon-model results with an assumed instrument. Intrinsic widths and instrument resolution are fixed across Te; this isolates excitation/population effects and does not model self-consistent gas-temperature broadening. A Te-dependent spectrum does not establish unique Te recovery with unknown ne, beta and instrument parameters.

## Data and status

The [formal result](../../reports/m2_temperature_demo_comparison_20261024_v0.1.0/results.en.md) includes `comparison.npz`: ordered temperatures,15-state populations,29line integrals, intrinsic absolute/unit-area spectra, pixel means/dark-subtracted signals/unit-sum shapes and noisy ADC. `summary.csv` reports total line radiance, peak and saturation counts. Source and normalized-source arrays are per metre; figures convert to per nm. Pixel unit-sum shapes sum over pixels, not wavelength-integrate.

`configs/` and `cases/` retain the four new inputs and complete D results; the existing3eV directory is referenced by manifest. `comparison.state.json` is updated after each completed case with progress/errors. The final `comparison.manifest.json` records status, operation counts, source hashes and recursive output hashes. Failures/interruption retain available artifacts; this command does not overwrite or append to an old directory.

Independent verification and exact test commands are recorded in the [execution plan](../../tasks/engineering_audit_20261023.en.md). No new accuracy, significance or identifiability gate is introduced.

41related tests, focused Ruff/format and mypy323sources passed. [Independent verification](../../reports/m2_temperature_demo_check_20261024_v0.1.0/verification.json) checked279source bindings,56recursive outputs,75populations/145radiances, all normalizations and5exact seeded ADC frames. Maximum independently reconstructed basis relativeL2=1.803e-15. An in-memory mutation omitting dark subtraction was caught; no full forward was rerun.

The original automatic log-axis upper bound was distorted by tiny Gaussian tails and automatic margins. That original file is retained. The display above sets explicit limits from saved arrays without changing data. The [verification/display script](../../reports/m2_temperature_demo_check_20261024_v0.1.0/verify_and_plot.py) resides in a separate report directory and explicitly adds the project root for direct-script `workflows` imports. Its initial missing-path failure did not affect the main calculation. Full suite, CI, installation and experiments were not run this turn.
