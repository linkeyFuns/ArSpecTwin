# M1 multi-instrument common-band grouped regression baseline

Executed on 2026-10-04. Two saved simulation batches now feed an actual learning baseline:
training, validation-only hyperparameter selection, model freezing, test predictions and
target-wise error comparisons. This adds a learning baseline, not a physical process or
spectrum generator. Existing physical sources, instruments, spectra and earlier models are unchanged.

The result is mixed: column-density scale and source-background amplitude improve over a
train-mean predictor, but the six-target average error does not. Excitation temperature,
intrinsic width and response tilt remain weak. Six-parameter recovery is not declared complete.

## 1. Purpose and position

Purpose: determine what the saved common-band inputs can predict across the registered
instrument configurations, and measure the effect of nominal instrument metadata. A replayable
low-complexity model with a trivial comparator helps identify the next useful observation features.

```mermaid
flowchart LR
    A[Two saved native-spectrum batches] --> B[30 common bands and conditional covariance]
    B --> C[Logical concatenation; retain every slot]
    C --> D[Frozen physical-group splits and equal-group weights]
    D --> E[Train-only transforms and Ridge fits]
    E --> F[Validation-only regularization selection]
    F --> G[Freeze models and selection manifest]
    G --> H[Test predictions and train-mean comparison]
    A --> I[Next: native local-line shape features]
    I --> J[Separate capability compared with the frozen baseline]
    H --> J
```

This is development simulation under the M1 upper-level population model. Excitation
temperature is the slope parameter of the selected upper-level distribution, not electron
temperature. Effective column density scales the selected upper-level set, not all argon particles.
The 10 nm integrated-band rates are instrument observations, not calibrated source radiance;
the common vector does not homogenize response or spectral resolution.

## 2. Inputs, eligibility and groups

Inputs:

- Earlier batch: [common-band artifact](../../reports/m1_common_band_dataset_20261004_v0.1.0/common-bands.en.md).
- Expansion batch: [common-band artifact](../../reports/m1_common_band_expansion_20261004_v0.1.0/common-bands.en.md).
- Physical assumptions, instruments and ranges: [expansion guide](m1_shared_expansion.en.md).

Thirty disjoint 10 nm bands cover 650–950 nm; internal edges are in metres. Input rates are
already exposure-normalized counts/s and are not divided by exposure again. Valid negative
observations remain signed. Incomplete features are not imputed or extrapolated from partial support.

| Item | Actual count / shape | Meaning |
|---|---:|---|
| Original observation slots | 132 | 30 + 102; all retained |
| Common-band rates | `132×30` | Separate logical input snapshot; no source overwrite |
| Conditional covariance | `132×30×30` | Full off-diagonal information retained, not inverted for this fit |
| Eligible noisy rows | 66 | Separate baseline eligibility preserves upstream eligibility |
| Excluded slots | 66 | Mainly noise-off controls here; reasons and NaN predictions retained |
| Distinct physical groups | 21 | Same physical truth across instruments/reference batches remains one group |
| Train / validation / test groups | 15 / 3 / 3 | Inherited pre-generation splits, no random observation split |
| Eligible rows by split | 48 / 9 / 9 | Observation count is not independent physical-condition count |
| Cross-batch duplicate noise-off reference slots | 3 | Explicit pointers, no silent deletion |

Source context, band edges, wavelength medium, label units, feature semantics and same-name
instrument identity must agree. Conflicting truth or splits within a physical group are rejected.
Repeated deterministic observations are checked and retained with duplicate relationships;
excluded noise-off controls do not gain eligibility. The two batches use different noise roots,
so their noisy reference observations are not identical realizations.

### Equal physical-group weights

With $G$ training groups and $n_g$ eligible observations in group $g$:

\[
w_i=\frac{1}{G n_g},\qquad \sum_i w_i=1.
\]

The reference has six noisy observations; other groups have three. Every training group
still has total weight $1/15$. Extra reference repeats do not double its influence.
Statistics, fitting and metrics use equal group weights, then equal weights within each group.
This is not inverse-noise-variance weighting and does not produce prediction confidence intervals.

## 3. Input ablation and train-only transforms

| Mode | Components | Actual dimensions |
|---|---|---:|
| `bands_only` | 30 transformed band rates + log exposure | 31 |
| `instrument_aware` | Those 31 + four nominal coordinates + 30×4 interactions | 155 |

Metadata contains nominal pixel width, constant Gaussian ILSF FWHM, lower wavelength bound
and upper bound, all explicitly in metres. The first two use logarithms relative to 1 m;
the bounds are divided by 1 m. Coordinates are standardized with training statistics.
Only nominal constant ILSF is accepted; arbitrary wavelength-dependent ILSF is not supported here.
The simulated response tilt is a target and is **not** provided as an input.

For each band $j$, compute a weighted training RMS rate scale and signed transform:

\[
s_j=\sqrt{\sum_{i\in\mathrm{train}}w_i r_{ij}^2},\qquad
u_{ij}=\operatorname{asinh}(r_{ij}/s_j).
\]

Zero RMS has an explicit positive-scale fallback. Exposure contributes $\log(t_i/(1\,\mathrm{s}))$.
Base features, metadata and the expanded interaction vector have separate train-only
centres/scales, saved in the model. Validation/test transforms do not refit statistics.

Interactions multiply standardized band features by standardized metadata, allowing different
linear mappings under different nominal instruments. They do not deconvolve spectra,
calibrate instruments or reconstruct radiance. There remain only 15 training physical groups;
155 input coordinates are not 155 independently identifiable pieces of information.

Six targets use weighted training means and standard deviations, without target logarithms
or output clipping. Constant targets are rejected. Predictions return the original SI convention:

| Order | Target | Units and interpretation |
|---:|---|---|
| 1 | Excitation temperature | K; not electron temperature |
| 2 | Selected upper-level column-density scale | m^-2 |
| 3 | Intrinsic Gaussian standard deviation | m; not FWHM or a unique broadening-mechanism diagnosis |
| 4 | Source continuum amplitude | W m^-2 sr^-1 m^-1 |
| 5 | Instrument response tilt | Dimensionless; native instrument endpoint convention |
| 6 | Source-background slope | Dimensionless |

## 4. Fit, selection and test isolation

For centered/standardized features $X$ and six targets $Z$:

\[
\min_B\;\sum_iw_i\lVert Z_i-X_iB\rVert_2^2+\alpha\lVert B\rVert_F^2,
\qquad (X^\mathsf{T}WX+\alpha I)B=X^\mathsf{T}WZ.
\]

NumPy CPU solves the primal normal equations; centering represents an unpenalized intercept.
The recorded relative stationarity tolerance is `1e-10`. No plasma forward evaluation or
multistart physical recovery is invoked. The pre-fixed candidates are
`0.0001 / 0.001 / 0.01 / 0.1 / 1 / 10`. Each mode selects its lowest validation six-target
mean group-weighted NRMSE. Failed trials retain status and errors.

\[
\mathrm{NRMSE}_k=\frac{\sqrt{\sum_iw_i(\hat y_{ik}-y_{ik})^2}}{\sigma_{k,\mathrm{train}}},
\qquad S=\frac{1}{6}\sum_k\mathrm{NRMSE}_k.
\]

NRMSE is scaled by training standard deviation, not percentage relative error; $1-S$ is not
an accuracy. Equal target weighting is this baseline's declared score, not an approved
experimental utility function.

```mermaid
sequenceDiagram
    participant F as Frozen inputs
    participant T as Training groups
    participant V as Validation groups
    participant M as Model manifest
    participant E as Test groups
    F->>T: Fixed groups, eligibility and transform policy
    T->>V: Six candidates per mode; statistics learned from train only
    V->>M: Select by fixed score; save models and hashes
    M->>E: Evaluate after freeze; no train-plus-validation refit
    E-->>M: Retain all predictions, statuses and per-target errors
```

The train-mean comparator also uses training statistics only. Test truth does not select α,
choose a mode or remove difficult targets. No candidate policy changed and no retraining
occurred after test errors were observed. Both modes remain recorded; test scores do not crown a winner.

## 5. Actual results

Twelve Ridge candidate fits completed, zero failed. Selected α values are 0.01 for `bands_only`
and 0.1 for `instrument_aware`. Relative normal-equation residuals are
`1.08343e-15 / 8.21471e-16`. The recorded training/plotting/output phase took 2.276 s;
this excludes earlier input loading/checks and is not total development or upstream CPU time.
New forward evaluations and noise draws: zero. Two models retain 132 slots each, with 264
status records. Each model gives finite predictions for 66 eligible rows; no numerical
failure or out-of-physical-domain prediction occurred. Being in bounds does not establish accuracy.

| Model | Train S | Validation S | Test S |
|---|---:|---:|---:|
| Train mean | 1.000000 | 1.024004 | 0.690701 |
| Bands + exposure | 0.382203 | 0.610810 | 0.763812 |
| Nominal metadata + interactions | 0.437467 | 0.649665 | 0.735589 |

Only three distinct physical groups and nine observations form the test partition. All three
registered instruments occur in training and test; this is not unseen-instrument leave-one-out.
Disjoint physical groups do not create a real-experiment scientific benchmark. These development
conditions were already shown in earlier coverage/spectrum reports.

| Test group-weighted RMSE | Bands + exposure | With instrument metadata | Train mean |
|---|---:|---:|---:|
| Excitation temperature / K | 3990.27 | 3788.10 | 1169.21 |
| Column-density scale / m^-2 | `3.72657e8` | `4.71645e8` | `4.41998e9` |
| Intrinsic standard deviation / m | `6.41655e-12` | `5.69311e-12` | `4.00103e-12` |
| Source-background amplitude / W m^-2 sr^-1 m^-1 | 654.01 | 623.94 | 8283.27 |
| Response tilt / 1 | 0.047033 | 0.051306 | 0.015881 |
| Background slope / 1 | 0.096643 | 0.100064 | 0.097833 |

Both fits improve column density and background amplitude. Metadata slightly lowers the test
aggregate versus the bands-only fit, but it remains worse than the train mean and does not
improve response/background tilt errors. This is not an across-the-board gain. This small
comparison cannot uniquely identify the cause of temperature/width weakness: limited feature
information, parameter coupling, coverage and model expressiveness may contribute. A separate
local-feature comparison should investigate these possibilities rather than assume a cause.

![Every eligible test prediction versus truth](../../reports/m1_common_band_baseline_20261004_v0.1.0/prediction-parity.png)

Horizontal axis: truth; vertical: unclipped predictions; dashed line: equality. Three observations
at a group truth correspond to the three instruments. Excluded slots remain in the full arrays
and status table, not plotted as artificial zeros.

![Six group-weighted normalized target errors](../../reports/m1_common_band_baseline_20261004_v0.1.0/target-errors.png)

Blue/orange: the Ridge modes; grey: train mean; lower is better. The narrow test-temperature
range can produce strongly negative R². The manifest retains MAE, RMSE, NRMSE and R² rather
than reducing interpretation to one R² or average score.

## 6. Batch-roundoff replay issue and treatment

The original validator actually failed with `selected validation metric mismatch`; it is not
reported as passing. Selection predicts a nine-row validation batch, whereas final evaluation
predicts all 66 eligible rows together and then slices validation. Changing CPU matrix-multiply
batch shape produces tiny roundoff, and the original check compares metric dictionaries exactly.
The actual bands-only temperature MAE difference is `4.54747e-13 K`; temperature R² differs by
`3.55271e-15`.

To preserve frozen source hashes, the numerical core and runner are unchanged. A separate,
read-only compatibility replay does the following:

1. Executes the original source/input/transform/stationarity/prediction/metric/status checks.
2. Accepts only that named terminal exact-comparison error; any other error still rejects.
3. Replays the original nine-row validation batch; selected metrics match exactly for both modes.
4. Compares cross-batch predictions in training-target standard-deviation units using the
   already fixed `1e-10` tolerance.
5. Compares SI errors in the same training units, with strict inventory/count/null semantics
   and an explicit relative scale for R².
6. Executes the bilingual checks that follow the original error, checks source hashes again,
   and writes a separate receipt.

The actual maximum normalized prediction difference is `1.86058e-15`; the maximum scaled
metric difference is `2.32572e-16`. Both are zero for the metadata mode. Compatibility replay
passes while preserving the original failure message. No model, prediction, score or training
source was changed; no new training/simulation occurred. Replay integrity is not accuracy approval.

## 7. APIs, artifacts and reproduction

Numerics: [m1_common_ridge.py](../../src/arspectwin/learn/m1_common_ridge.py).
File workflow: [m1_common_ridge_run.py](../../src/arspectwin/learn/m1_common_ridge_run.py).
Batch compatibility: [m1_common_ridge_replay.py](../../src/arspectwin/learn/m1_common_ridge_replay.py).
Workflows call package APIs; algorithms are not confined to a notebook or command script.

Actual output: [frozen baseline report](../../reports/m1_common_band_baseline_20261004_v0.1.0/common-ridge.en.md).

| File | Role |
|---|---|
| `run-inputs.manifest.json` | Inputs, configuration and source context frozen before training |
| `combined-inputs.npz` / `combined-index.csv` | All rates, covariance, truth, groups, eligibility and training weights |
| `model-selection.manifest.json` | Candidate histories and model hashes frozen before test evaluation |
| Two `model.*.npz` files | Coefficients and all training-transform statistics |
| `predictions.npz` / `predictions.csv` | Every slot and eligibility/failure status, without clipping |
| `common-ridge.manifest.json` / `common-ridge.state.json` | Source bindings, metrics, terminal status and timestamped phases |
| `prediction-parity.png` / `target-errors.png` | Two figures from saved actual results |

The input freeze and model freeze are timestamped. The baseline binds 178 source files;
the separate replay receipt binds 194. No extra files were appended to frozen source directories.
Baseline manifest file SHA-256:
`f336937beadde1db1d676723e7d490f77ad72a893656c2b44e1f17d599241df1`.
Compatibility manifest file SHA-256:
`be9018b5d9430cd6896871d38f2f5e9a138ce126b65d0c05cac79c0efddb1d17`.

Run from the repository; outputs must name nonexistent, separate directories:

```powershell
# Read saved models and write only a separate receipt; no training.
.venv/Scripts/python -m workflows.replay_common_band_baseline reports/m1_common_band_baseline_20261004_v0.1.0 reports/another_new_replay_receipt

# Entry point for a deliberately requested new training run; already executed this step.
.venv/Scripts/python -m workflows.run_common_band_baseline train configs/learn/ar_i_m1_common_ridge_v0.1.0.yaml reports/another_new_common_baseline
```

The frozen original `run_common_band_baseline validate` still reports the exact-comparison
issue. Use the separate `replay_common_band_baseline` entry for the actual current artifact;
the original validator is not falsely described as fixed.

## 8. Verification scope and next capability

Thirty-one distinct targeted tests passed this step: 15 numerical/assembly tests, five file
workflow tests, eight legacy Ridge regressions and three replay compatibility tests. They cover
CPU equation agreement, group weights, train-only transforms, save/load, metadata ablation,
failed candidates, all-slot retention, source drift, overlap guards and no-refit replay;
unrelated validator failures are not accepted. Fixtures are algebraic software data, not
physical input or accuracy evidence. Scoped Ruff and strict Mypy pass for the new modules
and workflows. No whole-repository test or release-wheel rebuild is claimed. Actual figures
were generated and inspected; unexecuted code is not described as validated.

Overall: multi-instrument simulation → common features → grouped regression → frozen prediction
comparison is connected. The new learning module runs, but effective prediction of all six
targets has not been demonstrated.

Next, add native local-line features as one independent capability:

1. Predefine line windows/sidebands using existing hash-bound line locations and nominal
   instrument metadata, not simulated target truth.
2. Extract local integrals, background contrasts and shape information from native saved
   pixels, retaining masks, support and failures; do not interpolate nonexistent detail or
   feed labels into features.
3. Compare target-wise with this frozen baseline, emphasizing excitation temperature and
   intrinsic width. Further work on already viewed partitions remains development, not a
   newly unseen final test set.

No new external physical data entered this step. Atomic-source rights and line-review status
remain inherited; running software is not third-party-rights or experimental-science approval.
