# M1 spectral scenario comparison

This module compares expected detector-pixel spectra when assumed excitation temperature,
total selected-upper-level column density, or intrinsic Gaussian width changes. Each scenario
recomputes line radiance and intrinsic profiles from the bound atomic snapshot, then runs the
generic response, instrument line-spread function, pixel integration, and detector model. It
does not merely shift or rescale a saved curve. Every scenario is rerun on a midpoint-refined
source grid; the pixel-signal relative L1 change, maximum-pixel change relative to the peak, and
minimum grid resolution are checked.
Nonconvergent cases retain `qc_failed`, while exceptions retain `model_failed`; neither is
represented as zero signal.

Example using the local atomic snapshot (keep derived figures local if redistribution rights
remain unresolved):

```powershell
.venv\Scripts\arspec simulate compare-m1-scenarios `
  configs\simulate\ar_i_m1_scenario_comparison_v0.1.0.yaml `
  configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml `
  data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml `
  configs\models\ar_i_m0_line_selection_v0.1.0.yaml `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_m1_scenarios
.venv\Scripts\arspec simulate validate-m1-scenarios reports\my_m1_scenarios
```

The non-overwriting output directory contains a PNG, an NPZ with per-scenario pixel counts,
signed pixel-difference spectra and
per-line radiances, and a JSON manifest recording source hashes, assumptions, grid/QC/failure
statuses, and output hashes. The upper panel shows expected signal after subtracting fixed dark
counts; the middle panel is the per-pixel ratio to the **first configured scenario**; the lower
panel shows signed differences on a symmetric-log display scale. Ratios are
undefined where that reference has no signal.
To avoid amplifying numerical noise in near-zero tails, ratios are plotted only where the
reference signal exceeds `1e-3` of its peak.
If the configured reference fails, it is never replaced by another successful scenario:
comparison status is `reference_unavailable` and difference arrays remain `NaN`. Other failed
scenarios remain `scenario_unavailable`.

The manifest adds three deterministic summaries: `relative_l1_difference` is the sum of absolute
pixel-signal differences divided by total reference signal; `peak_absolute_difference_counts`
is the largest absolute pixel difference; `shape_total_variation` is half the L1 distance between
unit-total signal spectra, from 0 to 1. The last metric separates an overall brightness change
from a shape change. Doubling column density, for example, gives a relative L1 difference of 1
and essentially zero shape difference. These are **not** signal-to-noise, detection-significance,
or retrieval-accuracy estimates. New artifacts use schema `1.1.0`; the validator still accepts
earlier `1.0.0` artifacts.

Values such as 1.5 and 2.0 eV in the example are software comparison assumptions.
**Excitation temperature is not electron temperature.** Intrinsic width is an input, not a
deduction from gas temperature, pressure, or electron density. The plots are not measurements,
calibration results, uncertainty estimates, or M2 collisional-radiative predictions.

The local [four-scenario figure](../../reports/pre_experiment_ar_i_m1_scenario_comparison_view_v0.1.4/m1-scenarios.png)
uses these assumptions. All four scenarios converged with no saturated pixels. Their refined-grid
relative L1 pixel-signal differences were `1.02–1.05 × 10^-4` and maximum-pixel differences
relative to the peak were `9.25–9.41 × 10^-5`, both below the `1 × 10^-3` threshold.
The reference peak expected count was about 9,175; doubling column density gave about 18,349.
The higher-temperature and wider-intrinsic-line cases peaked around 9,046 and 9,093 respectively.
Relative to the reference, the temperature change gives about 1.72% relative L1 difference and
0.00861 shape total variation; the width change gives about 0.989% and 0.00495. Doubling column
density gives 100% relative L1 difference and effectively zero shape variation.
These are local model responses, not argon-discharge accuracy or calibration results. The figure
derives from a local atomic snapshot with unresolved redistribution rights and is not released.
