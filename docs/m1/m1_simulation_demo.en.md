# Unified Ar I spectrum simulation demo

## Deliverable

Saved forward results, noisy observations, six-parameter fits and two ablations now form one
offline bundle. Open
`reports/pre_experiment_ar_i_m1_simulation_demo_v0.1.0/index.en.html`;
the Chinese counterpart is `index.zh.html`. No server, network or third-party scripts are required.

No noise was redrawn and no optimization was rerun. All nine observations, 27 fits and 54 upstream
prior-fit attempts remain in the inventory. Plots use fixed zero-based indices 1, 4 and 7,
the first noisy observation of each case, not samples selected by recovery error.

## Reading the figures

Each case contains three panels:

1. Detector counts over 650–950 nm, comparing CPU noise-off expectations with noisy observations.
   A symmetric-log ordinate shows both weak background and strong peaks.
2. A linear-scale 749.5–752.5 nm detail comparing no-prior, weak flat-response prior and stronger
   flat-response prior fits.
3. Standardized residuals `(observation−fit)/sigma_counts` on the actual 804 fitted pixels only.
   Points are not connected across excluded regions.

Local-panel lines connect discrete pixel counts; they are not continuous intrinsic line shapes.
Pixel integration and instrumental broadening both affect the apparent peaks.
`sigma_counts` contains upstream count-fitting weights, not parameter error bars.
Similar peak curves do not establish unique excitation-temperature, response-tilt or background
slope estimates. The two subsequent ablation figures show the trade-offs from background pixels
and response priors.

## Scope and data interface

This is the M1 model of selected Ar I lines with assumed background and instrument models,
not complete multi-species OES. Excitation temperature must not be called electron temperature.
CPU truth is a simulation reference, not part of the fit objective. Priors are fixed simulation
assumptions, not calibration observations. Atomic source/version/access-date/hash records remain
in the upstream provenance chain. No atomic, cross-section or experimental data were introduced.

Outputs:

- `index.zh.html` / `index.en.html`: offline entries.
- `spectrum-001.png`, `spectrum-004.png`, `spectrum-007.png`: fixed case figures.
- `fit-summary.csv`: all six parameters, noise modes, prior arms, statuses and data/prior/total objectives.
- `m1-simulation-demo.npz`: all 8192 pixels, nine observations, fitting weights, three CPU expectations,
  fitting/background masks and full-pixel fit curves with shape `(9, 3, 8192)`.
- `m1-simulation-demo.manifest.json`: sample/fit statuses, attempt records, source/output hashes,
  upstream CPU tolerances and summaries.
- `m1-simulation-demo.zh.md` / `m1-simulation-demo.en.md`: equivalent bilingual summaries.

Failed samples and fits are never dropped. Fits without estimates retain NaN array slots and
explicit status records. Empty failed-parameter CSV cells must not be interpreted as zero.
Existing package forward APIs replay the saved estimates; agreement on the original 804 fitting
pixels requires `rtol=1e-12, atol=1e-9 counts`. This is a saved-result replay tolerance, not a
replacement for upstream CPU physics/numerical tolerances. Redistribution of figures, NPZ and
source data still requires a separate rights review; local demo directories are excluded from releases.

## Commands

```powershell
.venv\Scripts\arspec simulate build-m1-demo reports\pre_experiment_ar_i_m1_simulation_demo_v0.1.0 configs\simulate\ar_i_m1_simulation_demo_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-demo reports\pre_experiment_ar_i_m1_simulation_demo_v0.1.0
```

Existing output directories cannot be overwritten. Use a new path after changing configuration.
Validation checks complete inventories, source/output hashes, observation/curve arrays, pages and
status tables. It replays forward calculations without optimization or noise generation.
The implementation is in `arspectwin.simulate.m1_simulation_demo`, not a notebook.

Executed checks: bundle generation and complete replay validation passed; 39 targeted tests across
the demo, response priors, joint six-parameter fitting and background pixels passed. New contract
tests cover retained failures, changed sources, altered outputs, CSV contents, overwrite refusal
and offline asset paths. Relevant code passed Ruff and Mypy. All three case figures were generated
and a representative figure was visually inspected. These are software/numerical replay checks,
not experimental physics validation.

## Next capability

The M1 simulation → noise → fitting → ablation → browsable-results path is connected.
Next, generate new configuration-driven scenarios and feed them into this output format so that
temperature, column density, width and exposure changes yield new spectra instead of repeatedly
refitting the existing nine observations.
