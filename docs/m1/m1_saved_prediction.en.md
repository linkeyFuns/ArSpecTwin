# M1 frozen-model batch inference

## Purpose and delivered capability

The pixel, spectral-summary and branching-ablation workflows previously exposed prediction
through separate training runs. A single inference API now accepts observation counts,
validity masks, exposure and instrument identity, and returns six SI parameters with
per-row QC. The new observations need no truth labels.

Added `src/arspectwin/learn/saved_prediction.py`, two CLI commands and a configuration.
Existing physics, feature algorithms and saved models remain unchanged. No models were
fitted and no spectra or noise were generated. This is a software interface, not a new
physical process or an improvement in diagnostic accuracy.

```mermaid
flowchart TD
    I[Counts + masks + exposure + wavelength axis] --> C{Global input contract}
    M[Saved models and source hashes] --> C
    C -->|Mismatch| X[Explicit error: no interpolation or unit guessing]
    C -->|Match| Q[Per-row QC]
    Q -->|Failed or excluded| F[Retain slot, NaN estimates, explicit status]
    Q -->|Usable| P[Pixel ridge]
    Q -->|Usable| S[40-summary ridge]
    Q -->|Usable| B[Branching arm, combined by default]
    P --> O[Six SI estimates and warnings]
    S --> O
    B --> O
    F --> R[NPZ + CSV + separate bilingual MD and HTML]
    O --> R
```

## Executed result

On 2026-10-01, ran `configs/learn/ar_i_m1_saved_prediction_v0.1.0.yaml` on the existing
132-row, 804-pixel dataset: 33 physical conditions, each with one ideal reference and
three noisy observations.

| Frozen model | Predicted | Predicted with warnings | Excluded reference | Failed / nonphysical |
|---|---:|---:|---:|---:|---:|
| pixel_ridge | 91 | 8 | 33 | 0 / 0 |
| summary_ridge | 82 | 17 | 33 | 0 / 0 |
| branch_ablation, branch_background | 69 | 30 | 33 | 0 / 0 |

The prediction array is `132 × 3 × 6`. CSV retains all 396 observation/model slots;
excluded and failed parameters are NaN in NPZ and blank in CSV, never replaced by zero.
Reference exclusions inherit dataset policy, not new failures.

| Warning | Pixel | Summary | Combined branching |
|---|---:|---:|---:|
| Exposure outside training range | 3 | 3 | 3 |
| At least one estimate outside training target range | 5 | 8 | 10 |
| Invalid features filled using frozen training means | 0 | 9 | 20 |

Warnings can overlap. Range flags are neither uncertainty estimates nor comprehensive
out-of-distribution detection; an unfamiliar spectrum can produce in-range estimates.
Internally recorded runtime was 6.31 s, including source validation and inference, excluding
command startup and subsequent read-only replay. This local run is not a performance benchmark.
All 99 predictions per model were also compared against the respective historical outputs:
maximum differences normalized by frozen training target scales were `6.10e-15`, `1.86e-15`
and `1.86e-15`, below the recorded `1e-10` absolute tolerance. No fitting was involved.

## Commands and artifacts

From the repository root:

```powershell
.venv/Scripts/arspec simulate predict-m1-saved reports/pre_experiment_ar_i_m1_saved_prediction_v0.1.0 configs/learn/ar_i_m1_saved_prediction_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-saved-predictions reports/pre_experiment_ar_i_m1_saved_prediction_v0.1.0
```

Prediction refuses an existing output directory; choose a new directory for another run.
Validation is read-only. Relative input/model paths resolve against the configuration directory.
Models may be chosen individually, with unique `model_id` values. Branching references may
explicitly set `arm: base`, `branch` or `branch_background`; omission uses the saved
`selected_arm`. Its current combined-arm validation advantage is only about 0.000405,
so default selection is provisional, not evidence of stable superiority.

| File | Purpose |
|---|---|
| `index.zh.html` / `index.en.html` | Standalone per-row tables with no external resources |
| `saved-predictions.zh.md` / `.en.md` | Compact status summaries |
| `predictions.csv` | Model, observation, status, warnings and six parameters |
| `saved-predictions.npz` | SI estimates, requested mask, exposure and original sample indices |
| `saved-predictions.manifest.json` | Sources, model order, resolved arms, QC and output hashes |

Array model ordering follows `model_order`; interpret NaN together with status.
Run manifest SHA-256: `7a180a6e2060a54cf88d04874eeb3adc8ef7b6751015f480c8a7d346bccaa57b`.
Array SHA-256: `b2f507da8cd03632fe36c69bfb1cd4b325b40d316318ae57602eb6f9a29cd55b`.

## Outputs and physical interpretation

| Public target | Meaning | SI unit |
|---|---|---|
| `excitation_temperature_K` | Effective M1 upper-level excitation temperature, not electron temperature | K |
| `total_upper_column_density_m2` | Total column of selected upper levels, not total argon density; legacy m2 name means inverse area | m⁻² |
| `intrinsic_gaussian_sigma_m` | Intrinsic Gaussian standard deviation, not instrument FWHM | m |
| `source_background_amplitude_W_m2_sr_m` | Source spectral-radiance background amplitude | W m⁻² sr⁻¹ m⁻¹ |
| `response_tilt_fraction` | Response tilt in the model's coordinate convention | 1 |
| `background_slope_fraction` | Source-background slope in the model's coordinate convention | 1 |

Branching/background proxies remain approximate observation descriptors under the inherited
energy convention, not calibration measurements. Air/vacuum handling is not changed.

## Package API and later observation adapters

`ModelReference` specifies identity, kind, directory and optional arm.
`load_saved_predictor` validates the frozen model, original dependencies and historical replay,
then loads coefficients, feature geometry and training ranges. The loader still needs the
original dependency bundle; copying a standalone model NPZ is insufficient.
`SpectrumBatch` describes new observations only; `predict` accepts no target labels and fits nothing.

```python
from arspectwin.learn.saved_prediction import ModelReference, SpectrumBatch, load_saved_predictor

predictor = load_saved_predictor(ModelReference(
    model_id="summary", kind="summary_ridge", directory=saved_model_directory))
batch = SpectrumBatch(
    counts=counts,                          # N × P, integrated detector counts, not counts/s
    usable_mask=usable_mask,                # N × P, boolean
    exposure_s=exposure_s,                  # N, seconds
    wavelength_m=wavelength_m,              # P, metres
    wavelength_medium=wavelength_medium,    # explicit air / vacuum
    count_definition="detector_integrated_counts",
    instrument_source_hash=verified_instrument_source_hash,
    sample_ids=sample_ids,                  # optional unique string tuple
    requested=requested,                   # optional N-element boolean mask
    saturated_mask=saturated_mask,          # optional N × P or P
    bad_pixel_mask=bad_pixel_mask,          # optional N × P or P
)
result = predictor.predict(batch)
parameters_SI, quality_records = result.predictions_SI, result.records
```

Variables above are supplied by an upstream adapter, not fabricated example physical data.
That adapter must document actual instrument identity and transformations. Copying the
expected hash into unverified measurements does not establish compatibility: the API checks
declared identity, not whether a new observation is physically calibrated.

Accepted axes are the exactly saved 804-pixel selection or exactly saved 8192-pixel native
axis. The latter selects the frozen 804 indices without interpolation, reordering or guessing
units/medium/exposure. Another instrument, resolution, wavelength drift, dark-subtracted counts
or response-corrected counts needs a separately reviewed adapter/model contract. Pixels marked
bad or saturated must also be marked unusable.

## Failure handling and verification limits

Wrong structures, types, axes, count definitions or instrument identities cause global contract
errors. Once accepted, each row independently checks exclusions, exposure, mask conflicts,
usable-pixel count, finite usable counts, unmasked saturation, adequate summaries, numerical
errors and finite predictions. Inputs are not mutated. Missing usable features are imputed
only with saved training means, never recomputed from the prediction batch.

Finite estimates violating existing M1 positivity/tilt bounds are retained unchanged and
marked `predicted_nonphysical`; bounds are not a complete physical validity test.
Failed and excluded rows remain distinct from nonphysical or warning-bearing predictions.

Read-only validation checks source/output hashes and replays predictions, statuses, contracts,
CSV, HTML and MD. Rehashing modified estimates cannot bypass numerical replay. This is not a
new generalization evaluation. Eleven new tests were written first; 45 targeted data/learning
tests, Ruff, single-module Mypy, actual commands and read-only validation passed. The whole
repository test suite was not run. Third-party atomic data remain excluded from distribution,
with the existing license-review boundary unchanged.

## Overall status and next step

The simulation-domain path now connects forward spectra, generic instrument observations,
joint datasets, three frozen model families and unified batch inference. It is a runnable
research prototype, not a formal release or completion of the full one-year study.

Next: a unified demonstration entry point joining existing spectral plots, estimates and QC
on one page with a single launch command, rather than additional repeated training ablations.
Independent operating-condition expansion and background-slope/ranking stability follow later.
