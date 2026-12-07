# M2 configurable spectrum simulation demo

[中文](m2_simulation_demo.zh.md)

For browser operation, use the [bilingual M2 simulation page](m2_platform.en.md) for parameter entry, background execution, plots and downloads.

This standalone command connects the existing rate matrices, CR populations, line radiation and generic spectrometer. A JSON file controls a reproducible spectrum calculation. Existing platform default entries are unchanged.

## Run

From the project root, use the prepared isolated environment:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_simulation_demo configs/m2_simulation_demo.json reports/m2_simulation_demo_20261024_v0.1.0
```

The output directory must not exist. For another calculation, copy or edit the config and choose a new directory, such as `reports/my_simulation_001`. Historical outputs are never overwritten. Saved matrix provenance is checked before running; missing or changed sources fail explicitly. Runtime failures are recorded in `demo.manifest.json`; preflight errors raise without creating output.

## Input contract

| JSON field | Unit / domain | Meaning |
|---|---|---|
| `schema_version` | `1.0.0` | Configuration version |
| `temperature_eV` | 1, 2, 3, 4, 5 eV | Select an existing Maxwellian coefficient set; no Te interpolation |
| `electron_density_m3` | 1e15 to 1e17 m^-3 | Scale the electron matrix by ne/1e16 |
| `beta_1s4`, `beta_1s2` | 0 to 1 | Specified resonance escape factors; zero is a mathematical boundary |
| `onset_policy` | `zero_onset` or `clipped_table` | Existing cross-section onset policies |
| `exposures_s` | 1 to 8 positive finite seconds | Independent exposures of one stationary source, in input order |
| `noise_seed` | Nonnegative integer | Frame i uses seed+i, starting at zero |

The example sets Te=3 eV, ne=1e16 m^-3, beta(1s4)=0.01, beta(1s2)=0.1 and exposures 0.01/0.1/1 s. Unknown fields, invalid values and unsupported Te nodes fail. Strings and booleans are not physical numeric inputs.

## Calculation

```mermaid
flowchart LR
  A[JSON and frozen provenance] --> B[Te and onset matrix selection]
  B --> C[Density and escape-factor scaling]
  C --> D[15-state stationary CR and normalization]
  D --> E[29 line radiances and intrinsic Voigt source]
  E --> F[Response and instrument convolution and pixel integration]
  F --> G[Exposure-scaled signal and dark means]
  G --> H[Shot and read noise and saturation and ADC]
  H --> I[Arrays and CSV and figures and bilingual results]
```

`M=(ne/1e16)Me+Mr+beta_1s4*M4+beta_1s2*M2` uses the saved `m2_continuous_refinement_20261023_v0.1.0/compiled-models.npz`. Original normalization and residual checks apply. No collision-rate averaging is repeated. Photon energy comes from upper-minus-lower atomic level energies, not hc divided by an air wavelength. Line radiance is in W m^-2 sr^-1; source arrays are per metre and plots convert to per nm.

The saved `m2_temperature_populations_20261022_v0.1.0/request.snapshot.json` specifies total argon density 1e21 m^-3, path length 0.01 m, intrinsic Gaussian sigma 0.02 nm and Lorentz HWHM zero; source grid 640–1200 nm in 0.002 nm steps. The assumed generic instrument uses air wavelengths 650–1100 nm, 8192 pixels, Gaussian instrument FWHM 0.1 nm, flat relative response, conversion 1e6 counts m² sr/J, dark rate 0.2 counts/s/pixel, read noise 3 counts, full well 65535 counts and 16-bit ADC. All parameters are saved. This is a selected argon red/NIR model, not all OES species or bands.

One CR solve and one full source/instrument calculation are performed. The entire mean, including dark counts, scales with exposure, and noise is drawn separately per frame. This assumes a stationary source and the existing linear detector; nonzero nonlinear curvature is rejected. All 29 source branches are retained, including the out-of-band 1148.8109 nm branch. Full means are compared with the saved response basis using the existing CPU relative L2 tolerance 5e-4; no quality gate is added.

## Outputs and index

`simulation.png`/`.svg` show intrinsic spectra, 29 line integrals, and the first/last pixel frames. `spectra.npz` saves every frame, rate matrix, population fractions, intrinsic coordinates/density, pixel centres, unclipped means, quantized counts, and nominal/sampled saturation masks. ADC arrays retain count units. In this example full well equals the largest 16-bit code, so values also happen to be integer codes. `population.csv`, `lines.csv` and `frames.csv` support inspection and external plots.

`request.snapshot.json` freezes the effective config and instrument. `demo.manifest.json` records source/output hashes, status, duration and operation counts. The editable input JSON is preserved by content and original hash in the snapshot, not treated as a live dependency of old results. A change during a run fails that run. Provenance retains local paths; copying only the result directory does not imply portable replay.

Instrument count summaries in `diagnostics.json` refer to the original full-forward reference exposure of 0.1 s (`instrument.exposure_s` in the snapshot). Configured frame peaks and saturation counts are in `frames.csv`; complete per-pixel values are in NPZ. Reference count summaries are not a sum over configured frames.

The independent [verification record](../../reports/m2_simulation_demo_check_20261024_v0.1.0/verification.json) and [script](../../reports/m2_simulation_demo_check_20261024_v0.1.0/verify.py) reconstruct populations, 29 line radiances, integrals and three noisy frames from saved matrices, atomic energies/A values and count arrays. They do not rerun the full forward. The verification record is a one-off result and refuses overwrite.

| Topic | Existing result |
|---|---|
| This complete simulation | [Figure and result](../../reports/m2_simulation_demo_20261024_v0.1.0/results.en.md) |
| Fixed-ne/beta Te1–5eV spectra | [Four panels and line fractions](m2_temperature_demo_comparison.en.md) |
| Fixed-Te continuous ne/beta refinement | [Results and boundaries](../../reports/m2_continuous_refinement_20261023_v0.1.0/results.en.md) |
| ne/beta compensation and local identifiability | [Parameter profiles](../../reports/m2_parameter_profiles_20261024_v0.1.0/results.en.md) |
| Ideal known-beta control | [Fixed beta](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md) |
| Integration and saturation trade-off | [Exposure design](../../reports/m2_density_exposure_design_20261024_v0.1.1/results.en.md) |

Results are conditional on the reduced argon model and assumed instrument. Specified escape factors do not solve radiation transport. Forward calculation, correct Te ranking and unique ne/beta recovery are distinct conclusions. The demo claims no experimental accuracy, statistical confidence intervals or inverse uniqueness.
