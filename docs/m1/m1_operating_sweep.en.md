# Configuration-driven operating-scenario spectra

## Purpose and scope

Move from browsing fixed results to changing configuration and generating new spectra. This capability
reuses source-bound Ar I atomic snapshots, line selections and an assumed instrument while varying
temperature, column density, intrinsic Gaussian width and exposure. No physical process or inverse
fit was added. Output follows the previous offline bilingual HTML/figure/CSV/NPZ/provenance structure.

Configuration: `configs/simulate/ar_i_m1_operating_sweep_v0.1.0.yaml`.
The reference is the previous demo's `control` case, not an estimate from new noisy observations:
excitation temperature 1.5 eV, total upper-level column density 1e10 m⁻², intrinsic Gaussian sigma
0.020 nm and exposure 0.1 s. Source-background amplitude, response tilt and background slope remain
at reference values. Column density refers to the upper levels modeled by M1, not total gas density
or electron density.

## Design

The first case must be an unchanged reference. Subsequent factors are declared before generation,
not selected from outcomes.

| Group | Variation | Other inputs |
| --- | --- | --- |
| Reference | None | Reference values |
| Excitation temperature | 1.2, 1.8 eV | Fixed column, width, background and exposure |
| Upper-level column | 5e9, 2e10 m⁻² | Fixed temperature, width, background and exposure |
| Intrinsic Gaussian sigma | 0.015, 0.040 nm | Fixed temperature, column, background and exposure |
| Exposure | 0.05, 0.20 s | Fixed source spectrum and instrument response |
| Saturation check | 0.80 s | Explicit saturation-state/mask retention |

Ten cases each retain one noise-off reference and two independent noisy observations: 30 samples.
Set `noisy_replicates: 0` to disable random noise while retaining all CPU references.
Set `background_amplitude_factor: 0` for the existing source-background switch-off path.
Gaussian width factors must not automatically be interpreted as gas-temperature factors; this
capability adds no condition-based Doppler/pressure-broadening inversion.

## Calculation and statuses

Each case uses existing package M1 spectrum generation and general-spectrometer CPU propagation:
upper-level populations/radiation → intrinsic lines and source background → response → instrumental
broadening → pixel integration → counts. Exposure is passed into the instrument model, so dark counts
change consistently; the implementation does not merely scale a final peak array. Under current
optically thin M1 assumptions, column density scales lines, not the independently specified background.

The bound preview configuration supplies 180001- and 360001-point grids over 200–1100 nm,
with spacings 0.005 and 0.0025 nm. Both count arrays are retained and checked using
`||coarse−fine||₂ / ||fine−dark||₂ ≤ 1e-3`. This finite grid check is not atomic-model or experimental
physics validation. No new performance backend or optimization is used.

Noisy samples reuse shot/read noise and ADC quantization. Seeds are
`[random_seed, case_index, draw_index]`; fixed ordering, seeds and inputs give reproducible results.
Noise-off rows are **unbounded ideal linear CPU expectations**, not quantized noise-free detector
outputs. Noisy rows include ADC clipping. Labels distinguish these so overexposed ideal peaks cannot
be confused with detector outputs.

`saturated_mask` includes both expected full-well exceedances and samples reaching full well;
`usable_mask` excludes those and bad pixels. `sigma_counts` follows upstream count-weight conventions,
not parameter confidence intervals; saturated pixels must not enter an ordinary Gaussian likelihood.
Case statuses are `ready`, `saturation_limited`, `grid_qc_failed`, and `model_failed`; samples also record
`source_failed` / `sample_failed`. Every declared case/sample slot is retained. Failed slots contain
NaN with explicit manifest reasons, never a fabricated zero spectrum.

## Commands and outputs

```powershell
.venv\Scripts\arspec simulate generate-m1-operating-sweep reports\pre_experiment_ar_i_m1_operating_sweep_v0.1.0 configs\simulate\ar_i_m1_operating_sweep_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-operating-sweep reports\pre_experiment_ar_i_m1_operating_sweep_v0.1.0
```

Existing directories cannot be overwritten. Use a new directory after changing inputs; source data
and previous results remain untouched. Validation reads saved arrays/statuses, source/output hashes
and page contents without regenerating CPU spectra, sampling or fitting.

- `index.zh.html` / `index.en.html`: visually consistent offline entries.
- `operating-overview.png`: four-group 650–950 nm comparison.
- `operating-detail.png`: local pixel counts and each case's first noisy draw. Connecting lines join
  discrete pixels, not continuous intrinsic profiles.
- `scenario-summary.csv`: all actual simulation inputs, exposures, grid errors and statuses.
- `m1-operating-sweep.npz`: pixel axis, coarse/fine CPU counts, observations, weights, saturation/usable/
  bad-pixel masks and sample-to-case mapping.
- `m1-operating-sweep.manifest.json`: all statuses, seeds, source version/access-date/hash identities,
  input bindings and output hashes.
- `m1-operating-sweep.zh.md` / `m1-operating-sweep.en.md`: equivalent summaries.

The overexposure check is retained in the status table, separate from normal comparison panels.
Local NIST-derived outputs are excluded from releases and still require redistribution-rights review.
The model covers selected Ar I lines; excitation temperature is not electron temperature.

## Next

Executed output: ten cases and 30 samples, including 20 new noisy draws and zero optimizer attempts.
Nine regular cases are `ready`; the 0.8 s stress case is `saturation_limited`, with one saturated pixel
in its reference and both noisy samples. All cases pass the declared coarse/fine grid check;
maximum relative L2 difference is 0.000427608 (about 0.04276%). Saved 0.05/0.20 s expectations equal
0.5/2 times the reference. The two column-density cases satisfy the affine-combination check with
relative peak-scaled residual 3.88e-16; both width cases have total-signal ratios approximately one.
These checks apply only to these data, grids and models. Seven new-interface tests passed; a related
targeted run covering the demo, previous scenario generation and noise implementation passed 26 tests
(including the interface's earlier five tests). Code passed Ruff/Mypy, the actual bundle passed
validation, and the local-detail figure was visually inspected.

Connect new observations to existing inversion APIs for configuration-fixed batch recovery, retaining
the no-prior comparison and saturation exclusions. Compare recovery errors and failure reasons across
new conditions instead of repeatedly processing the previous nine observations.
