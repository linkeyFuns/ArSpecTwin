# First M1 inverse-learning baseline

## Delivered capability

The platform now trains six targets directly from saved joint CPU observations, persists the
model, row predictions, errors and provenance, and replays predictions without retraining.
Entry: `arspec simulate train-m1-ridge`; implementation:
`src/arspectwin/learn/m1_ridge.py`; recipe: `configs/learn/ar_i_m1_ridge_v0.1.0.yaml`.
No physical process, external physical data or dependency was added. No spectra or noise
were regenerated. This is a simulation-domain method baseline, not a final diagnostic model.

```mermaid
flowchart TD
    A[132 saved observations / 804 candidate pixels] --> B[Eligibility / inherited physical-group splits]
    B --> T[Train: 75 rows / 25 groups]
    B --> V[Validation: 12 rows / 4 groups]
    B --> H[Test: 12 rows / 4 groups]
    B --> X[33 ideal references retained / excluded by default]
    T --> S[Train-only input and target transforms]
    S --> R[Five ridge penalties]
    R --> C[Validation group-weighted score]
    V --> C
    C --> F[Select and freeze model]
    F --> E[Test metrics / six-target plot / hard cases / statuses]
    H --> E
```

## Inputs and targets

Target order: excitation temperature K; total column density of the selected upper states
m⁻²; intrinsic Gaussian sigma m; source-background amplitude W m⁻² sr⁻¹ m⁻¹; response-tilt
fraction; background-slope fraction. Column density is not the total argon-gas particle column.
Excitation temperature is not electron temperature. Labels are generation truth, not recovered
inverse estimates. Each observation supplies 804 counts, 804 validity flags and exposure in
seconds. Instrument and physics conditions remain those of the joint batch. Generalization
across instruments, atomic-data versions and physical models has not been evaluated.

## Transforms and solver

For valid counts $c_{ij}$, exposure $t_i$ and mask $m_{ij}$, train-only rate scaling is:

$$
q_{ij}=c_{ij}/t_i,\qquad
s_j=\sqrt{\frac{\sum_{i\in train}m_{ij}q_{ij}^2}
                       {\max(1,\sum_{i\in train}m_{ij})}}.
$$

Rates have units counts/s. A zero scale falls back numerically to 1 counts/s, not a calibration
measurement. Valid values become $z_{ij}=\operatorname{asinh}(q_{ij}/s_j)$; negative noisy
counts are allowed, not clipped. Masked values use the valid training-column transformed mean,
or zero for a column with no valid training value. The mask is retained as a separate channel.
Concatenate $[z,m,\ln(t/1\,s)]$: 1609 features. Rate normalization removes simple exposure
scaling, not exposure-dependent noise; exposure therefore remains an input. This is not a
strict denoiser and introduces no unknown experimental calibration coefficient.

Standardize each feature using train mean and population standard deviation; deviations at
or below $10^{-12}$ use scale 1. Six SI labels use train means/deviations only. Constant train
targets explicitly fail rather than becoming misleading tasks. Internal dimensionless learning
coordinates are converted back to SI for predictions.

$$
\widehat W=\arg\min_W\|XW-Y\|_F^2+\alpha\|W\|_F^2,
\qquad \widehat W=X^T(XX^T+\alpha I)^{-1}Y.
$$

NumPy CPU solves the system without an explicit inverse. Centering leaves the intercept
unpenalized. The dual system is 75×75 for this small, high-dimensional batch.
Penalties 0.01, 0.1, 1, 10 and 100 were specified before evaluation; validation selects one,
using configuration order to break ties. There is no train-plus-validation refit.
Training weights observation rows equally. Each current group has three noisy replicates,
so current train groups have equal weight; this is not automatic group-weighted training
for future batches with unequal replicate counts.

## Metrics and executed result

Evaluation weights groups equally and replicates equally within each group. Noise repetitions
are not independent operating cases. Each target has MAE, RMSE, R² and RMSE/train standard
deviation. Selection score averages the six normalized RMSE values; it is not percent error.
Undefined R² is reported as null. A constant predictor uses training target means and the same
evaluation policy.

The selected penalty was $\alpha=1$. All validation candidate scores are persisted.

| Split | Noisy rows / independent groups | Ridge mean normalized RMSE | Train-mean control |
|---|---:|---:|---:|
| Train | 75 / 25 | 0.002621 | 1.000000 |
| Validation | 12 / 4 | 0.556584 | 0.884248 |
| Test | 12 / 4 | 0.559172 | 0.858847 |

| Test target | RMSE (SI) | R² |
|---|---:|---:|
| Excitation temperature | 2431.06 K | -0.379385 |
| Selected upper-state total column | 6.77222×10⁸ m⁻² | 0.846705 |
| Intrinsic Gaussian sigma | 3.46245×10⁻¹² m | 0.486965 |
| Source-background amplitude | 759.421 W m⁻² sr⁻¹ m⁻¹ | 0.978200 |
| Response-tilt fraction | 0.0683466 | 0.296028 |
| Background-slope fraction | 0.109388 | -1.179429 |

Average improvement over the train-mean control does not imply all targets work well.
Negative test R² for temperature and background slope means squared error exceeds the
test-target-mean reference; that reference is different from the training-mean predictor above.
The large train/holdout gap directly demonstrates limited generalization here. Small training
coverage, high input dimension and parameter nonlinearity/coupling are plausible contributors,
not experimentally distinguished causes. These results do not establish physical
non-identifiability.

The plot uses simulation truth horizontally and prediction vertically. The dashed line is
equality; gray/orange/blue indicate train/validation/test. Groups have multiple noisy replicates.
Column density and background amplitude track equality more closely than temperature and
background slope.

![Six-target predictions](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0/prediction-parity.png)

## Execution, persistence and management

```powershell
.venv/Scripts/arspec simulate train-m1-ridge reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0 configs/learn/ar_i_m1_ridge_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-ridge reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0
```

The destination must not exist. Re-execution needs a new version directory, never overwrite.

| File | Contract |
|---|---|
| `model.npz` | Alpha, rate scales, imputation means, feature/target transforms and coefficients |
| `predictions.npz` | All 132 predictions/truth rows, eligibility, indices and 804-pixel wavelength axis |
| `predictions.csv` | Row statuses and six predictions |
| `prediction-parity.png/svg` | Six-target plots; PNG actually inspected |
| `m1-ridge.zh/en.md` | Separate execution reports with target errors and hard cases |
| `m1-ridge.manifest.json` | Configuration, source/output hashes, grid results, statuses, versions, timing |

All 99 noisy rows have predictions. All 33 ideal references retain their original slots,
with NaN predictions and explicit excluded status. Source-failed rows remain explicitly excluded;
finite nonphysical predictions are saved without clipping or removal. Nonfinite predictions
explicitly fail evaluation; partial prediction-failure aggregation is not implemented yet.
The current nonphysical count is zero.
The status checks positivity and fraction bounds, not full physical consistency.

`predict(counts, mask, exposure_s)` does not need labels. Load NPZ through
`RidgeModel.from_arrays` after file validation. The caller must verify wavelengths in
`predictions.npz`, candidate order and count definitions; identical feature counts do not make
another instrument compatible. `sigma_counts` is not yet used for weighted training and remains
available in the source dataset for later extension.

Read-only validation checks hashes, recomputes train transforms, checks the regularized normal
equation residual, and replays predictions, metrics and statuses. Prediction absolute tolerance
is $10^{-10}$ after normalizing each target by its training deviation, not one permissive absolute
SI tolerance across six dimensions. Normal-equation relative tolerance is $10^{-10}$.
Candidate order and the selected score are checked; other grid scores are execution records,
not independently verified by retraining every candidate.

Twenty-two targeted tests passed across this model and both dataset paths. Ruff and learning
module Mypy passed; no whole-repository suite ran. The dual solution agrees with a small CPU
primal normal-equation golden at coefficient rtol=atol=$10^{-10}$. Tests cover mask invariance,
exposure contracts, model roundtrip, constant columns, group metrics, retained excluded rows,
unclipped predictions, identities and rejection of rehashed changed coefficients.
Five candidate fits/selection took approximately 0.047 s locally, excluding source checks,
plots/output and original spectrum generation; this is not end-to-end project cost.
Executed manifest SHA-256:
`7b0fe9b262771ee680df0482ce0538c5cebcf08507b5440293cb3162390a7c00`.
Local outputs inherit upstream physical-input review and rights boundaries, not automatic release.

## Next capability

Build low-dimensional features from line integrals, line ratios and background shape to reduce
the opportunity to memorize training rows through 1609 channels. Fit transforms on train and
select on validation, without tuning to increase test scores. The current test has now been
viewed: repeated comparison is development diagnosis, not a new blind evaluation. Formal
independent generalization needs a separately frozen, previously unused operating-case batch.

The mainline has advanced from simulation/data interfaces to executed training, persisted models
and evaluation. Next work prioritizes generalization rather than repeated validation of this run.
