# Low-dimensional spectral-summary baseline

## Purpose and delivery

The previous baseline used 804 pixel values, 804 masks and exposure. Its very small train
errors did not transfer well to held-out temperature targets. This step uses fixed spectral
summaries to reduce dimension and adds traceable extraction, persistence and target-wise
comparison. No physical process, external data, spectrum, noise draw or inverse recovery was
added. New modules: `src/arspectwin/learn/spectral_features.py` and
`src/arspectwin/learn/m1_summary_ridge.py`; recipe:
`configs/learn/ar_i_m1_summary_ridge_v0.1.0.yaml`. The previous model code/artifacts are unchanged.

```mermaid
flowchart TD
    D[132 saved CPU observation rows] --> G[Source-bound wavelength axis / 12 line centers]
    G --> F[Fixed-window extraction / no truth labels]
    F --> A[12 log line integrals]
    F --> R[11 log ratios to first line]
    F --> W[12 log observed second moments]
    F --> B[4 background coefficients + exposure]
    A --> S[40 summaries + 40 validity channels]
    R --> S
    W --> S
    B --> S
    S --> T[Train-only transforms / validation alpha selection]
    T --> P[Freeze / persist predictions and feature statuses]
    P --> C[Compare identical accepted rows and target scales]
```

## Fixed geometry and units

Centers inherit the dataset's hash-bound `line_selection` source and are wavelength-sorted.
No atomic data are re-entered or searched. Source, version, access date and content hashes
inherit existing physical inputs. Selection remains provisional machine-parsed, pending human
review. Learning improvements do not change review status. Calculations use meters; window
widths are analysis choices, not new atomic constants or calibration measurements.

| Setting | Value | Role |
|---|---:|---|
| Core half-width | 0.45 nm | Sum complete background-subtracted core pixels |
| Inner sideband boundary | 0.65 nm | Separate from core; also exclude from global background fit |
| Outer sideband boundary | 2.0 nm | Local affine-background fitting limit |
| Global background degree | 3 | Four detector-side smooth-background coefficients |
| Reference line index | 0 | First inherited line, not selected by outcome |
| Minimum valid integrals | 8 | Row eligibility; failed source rows remain stored |
| Ratios / moments | Both on | Independent off switches for later ablation |

Cores cannot overlap and must contain at least three contiguous detector pixels. Continuity
uses the candidate axis's minimum pixel spacing, assuming a subset of a uniform detector grid.
Nonuniform, resampled or another instrument's axes are not directly supported. Resolution and
response remain those of the current simulated batch; cross-instrument validity is untested.

## Extraction algorithm

1. Convert counts to pixel rates $q_{ij}=c_{ij}/t_i$, in counts/s.
2. Fit a local affine background using valid sideband pixels, excluding other line cores.
3. Sum residuals over a fully valid core: $I_{ik}=\sum_{j\in core(k)}s_{ij}$.
   Positive integrals yield $\ln[I/(1\,counts/s)]$.
4. Form eleven log ratios $\ln(I_k/I_0)$. Invalid numerator/reference invalidates that ratio.
5. Compute moments about the fixed nominal center:
   $M_{ik}=\sum_j s_{ij}(\lambda_j-\lambda_k)^2/I_{ik}$ in m².
   Positive moments yield $\ln[M/(10^{-18}\,m^2)]$; the denominator is the SI conversion
   of 1 nm², not a physical input.
6. Fit global cubic background on valid candidate pixels at least 0.65 nm from every center,
   using $u=(\lambda-\lambda_{mid})/\lambda_{halfspan}$. Its four coefficients have units
   counts/s. Include $\ln(t/1\,s)$ as the final feature.

The integral sums already pixel-integrated count rates, without multiplying by sparse candidate
spacing. It is not radiance or absolute emitted line intensity. Moments retain instrument
convolution, pixel integration, center offsets, noise and background-subtraction effects;
they are not intrinsic line widths. Detector-background coefficients are not interpreted as
source-background physical parameters. These are observation descriptors used to learn the
six-target mapping.

Negative residual pixels are not clipped. Nonpositive integrals are invalid with a reason;
nonpositive moments invalidate that moment only, not a still-positive integral. Raw integrals,
moments, validity and line reasons are saved. Missing core pixels do not trigger fabricated
complete-flux extrapolation.

## Training and persistence

Forty summaries plus forty validity flags give 80 channels, about 95% fewer than 1609.
Invalid summaries use valid training-column means; entirely unavailable train columns use
numerical zero but keep the validity flag. Imputation and input/target scaling use train only.
Six SI targets retain their definitions: excitation temperature, selected upper-state total
column, intrinsic Gaussian sigma, source-background amplitude, response tilt and background
slope. Excitation temperature is not electron temperature.

Use the same CPU ridge and penalties 0.01, 0.1, 1, 10, 100. Validation group-weighted error
selected alpha=10; no train-plus-validation refit. Pixel-baseline comparison is recomputed on
the same accepted rows and summary train-target scales. Normalized error is not percent error;
noise replicates are not independent operating cases.

All 132 slots remain, with all 99 noisy spectra accepted and 33 ideal references explicitly
excluded. Source failures and inadequate summaries keep empty predictions and statuses.
Finite nonphysical predictions are retained without clipping. Nonfinite predictions explicitly
fail evaluation; partial numerical prediction-failure aggregation is not implemented.

## Executed results

| Split | Accepted rows / independent groups | Summary | Previous pixel model | Train mean |
|---|---:|---:|---:|---:|
| Train | 75 / 25 | 0.316900 | 0.002621 | 1.000000 |
| Validation | 12 / 4 | 0.425937 | 0.556584 | 0.884248 |
| Previously viewed test | 12 / 4 | 0.439113 | 0.559172 | 0.858847 |

Scores average six RMSE/train-deviation values. Test mean normalized error decreased about
21.5%, not a 21.5% experimental-accuracy improvement. Higher train error with lower holdout
error is more useful here than pursuing tiny train residuals.

| Test target | Previous RMSE | Summary RMSE | Summary R² |
|---|---:|---:|---:|
| Excitation temperature K | 2431.06 | 1025.60 | 0.754501 |
| Selected upper-state total column m⁻² | 6.77222×10⁸ | 8.69359×10⁸ | 0.747382 |
| Intrinsic Gaussian sigma m | 3.46245×10⁻¹² | 2.95417×10⁻¹² | 0.626535 |
| Background amplitude W m⁻² sr⁻¹ m⁻¹ | 759.421 | 1799.00 | 0.877662 |
| Response tilt | 0.0683466 | 0.0619091 | 0.422396 |
| Background slope | 0.109388 | 0.105536 | -1.028633 |

Temperature improves most; width and response tilt also improve. Column and background
amplitude regress. Background-slope R² remains negative: six-target recovery is not solved.
Average improvements cannot hide target tradeoffs or attribute contributions to individual
feature types; ablation is needed for that. Only four independent cases exist in each holdout.
The test was viewed previously and is explicitly a development holdout, not a new blind test.

Across 132×12 line summaries, ten nonpositive moments were retained and marked missing.
No integrals were nonpositive, no noisy row failed feature eligibility, and no finite prediction
was nonphysical. Missing moments were not converted into supposedly normal widths.
Local extraction/five-candidate selection took about 0.170 s, excluding previous spectrum
generation, validation, plots and output.

![Error comparison: blue is summary model; lower is better](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_summary_ridge_v0.1.0/error-comparison.png)

## Execution, API and checks

```powershell
.venv/Scripts/arspec simulate train-m1-summary-ridge reports/pre_experiment_ar_i_m1_summary_ridge_v0.1.0 configs/learn/ar_i_m1_summary_ridge_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-summary-ridge reports/pre_experiment_ar_i_m1_summary_ridge_v0.1.0
```

The destination must not exist. Re-execution needs a new version directory.

| Artifact | Contract |
|---|---|
| `summary-model.npz` | Imputation, transforms, target scales, alpha and coefficients |
| `summaries-and-predictions.npz` | All 132 summaries/masks, integrals/moments, reasons, eligibility, axes, truths, predictions |
| `predictions.csv` | Original index, case, split, status, valid-line count, predictions |
| `prediction-parity.png/svg` | Six-target parity plots |
| `error-comparison.png/svg` | Target-wise model comparison; PNG inspected |
| `m1-summary-ridge.zh/en.md` | Separate execution reports |
| `m1-summary-ridge.manifest.json` | Recipe, feature definitions, alpha grid, versions, hashes and provenance |

`extract_features(geometry, counts, mask, exposure_s)` needs no labels.
Restore the model with `SummaryRidgeModel.from_arrays`, then use `predict(values, valid)`.
Verify saved wavelengths, centers, windows and count definitions; a forty-element array alone
does not establish compatibility with external data.

Read-only validation re-extracts summaries and train statistics, replays predictions/metrics,
and checks normal-equation stationarity without fitting models. Prediction absolute tolerance
is $10^{-10}$ after train-target-deviation normalization; normal-equation relative tolerance is
$10^{-10}$. Bound sources include config, dataset, selection, both new modules, shared ridge
module and prior-model manifest. The prior model is validated too; different dataset identities
are rejected. Unselected alpha scores remain execution records, not retrained checks.

Twenty-nine targeted tests passed; both new modules passed Mypy and Ruff. Actual training
and read-only replay succeeded; no whole-repository suite was run. One local integration test
uses a copy of actual source-bound outputs and rejects rehashed altered integrals; it skips
when local external-data artifacts are absent. Numerical tests cover areas, ratios, moments,
backgrounds, exposure, missingness, nonpositive areas, overlap, ablation switches, train-only
imputation and model roundtrip. Small CPU primal/dual coefficients agree within
rtol=atol=$10^{-10}$.

Executed manifest SHA-256:
`208a1fcc4de721c963e8c19d9f3d8c5b288a8973bf18da0365d11a315ebc571b`.
Outputs remain ignored local research artifacts; upstream input rights and review are unchanged.

## Next step

Add same-upper-state branching ratios and response/background separation features to target
weak response tilt and background slope. Include an off-switch ablation, make choices using
validation, and retain this model as a reference. Formal independent generalization needs a
new frozen batch unused in development. The mainline now includes executed dimensional
reduction with improved temperature and average holdout error; next work targets parameter
separation rather than repeating identical checks.
