# M1 intelligent-inversion dataset interface

## Delivered capability

The adapter packages the existing operating-scenario spectra for learning models.
Each record includes detector counts, count uncertainty, a valid-pixel mask, exposure,
configured truth, source status and numerical-inversion baselines.
No spectra, noise draws, inverse fits or trained models were created in this step.

Implementation: `src/arspectwin/datasets/m1_learning.py`.
Configuration: `configs/datasets/ar_i_m1_learning_dataset_v0.1.0.yaml`.
The NumPy interface does not require PyTorch or a particular network architecture.

## Executed export

Output: `reports/pre_experiment_ar_i_m1_learning_dataset_v0.1.0`.
Open `index.en.html` or `index.zh.html` for separate offline language pages.
All 30 source records are retained; the default model views include 20 noisy observations.
Each spectrum contains 804 fixed candidate pixels. Full-detector records remain upstream.

| Partition | Cases | Distinct six-parameter groups | Stored rows | Model-eligible rows |
| --- | ---: | ---: | ---: | ---: |
| Train | 7 | 4 | 21 | 14 |
| Validation | 1 | 1 | 3 | 2 |
| Test | 2 | 2 | 6 | 4 |

Training cases are reference, short/long/saturation exposure, low temperature,
low column density and high width. Validation uses high column density;
test uses high temperature and low width. This is a predefined interface split,
not an independently sampled IID benchmark. Some held-out settings are outside the
corresponding training parameter range and represent limited extrapolation checks.

## Leakage control

Reference and all three exposure variants have identical six-parameter truth.
Splitting by case name alone could place exposure variants of a known source spectrum
into different partitions. The adapter hashes the canonical six-parameter vector and
requires every exposure/noise alias of that group to remain in one partition.
Distinct values are not rounded together. Configuration must cover the exact inventory
without duplicate or missing cases. This adapter binds one instrument family;
it establishes no cross-instrument generalization.

With `include_noise_off: false`, ten ideal linear noise-off references stay in the raw
bundle and index but are omitted from model views. Enable this switch only for an
explicitly labeled interface check or ablation. These references are not quantized
physical detector observations. No normalization statistics are fitted here.
Future input/target scalers must be fitted on training records only and then frozen
for validation and test; full-dataset means and variances would leak information.

## Fields and units

`targets_SI` has six columns in this fixed order:

| Field | Unit | Meaning |
| --- | --- | --- |
| `excitation_temperature_K` | K | M1 population excitation temperature, not electron temperature |
| `total_upper_column_density_m2` | m⁻² | Total column in the selected upper-level set, not electron density |
| `intrinsic_gaussian_sigma_m` | m | Intrinsic Gaussian standard deviation, not FWHM |
| `source_background_amplitude_W_m2_sr_m` | W m⁻² sr⁻¹ m⁻¹ | Source continuum spectral-radiance amplitude |
| `response_tilt_fraction` | 1 | Simulated relative-response tilt |
| `background_slope_fraction` | 1 | Simulated continuum slope |

The upstream eV temperature parameter is converted using `T_exc_K = T_exc_eV * e / k_B`.
Constants and the SciPy version are recorded; original vectors remain separately in
`source_truth_physical`. Labels come only from configured simulation truth.
Numerical estimates are separate `baseline_estimates_SI` arrays of shape `(30, 2, 6)`,
with arm order `no_prior`, `weak_response_prior`; they are not training labels.

Inputs are `spectra_counts`, `sigma_counts`, `exposure_s` and `feature_wavelength_m`.
Stored arrays preserve masked raw counts; a model view zero-fills those positions and
returns `feature_mask`. Zero-filled positions are not valid observations: the consumer
must use a mask channel or another explicit masking method. `sigma_counts` preserves raw
values; weighted losses must select valid entries before arithmetic involving NaN.
Exposure must accompany spectra so an exposure-driven count change is not confused with
a column-density change.

## Saturation, failures and status

Masks reuse upstream QC and require finite counts and finite positive sigma.
Saturated and bad pixels cannot be valid features. Each noisy saturation-stress spectrum
has 803 usable positions after one exclusion and remains eligible; other eligible rows
have 804. Upstream QC includes simulated expected full-well exceedance flags and is not
an experimentally validated QC procedure.

Every raw record remains in the bundle. The index retains `sample_status`, `case_status`,
`eligibility_reason` and per-arm `baseline_status`. Failed source records or records with
too few usable pixels are explicitly excluded from model views, not deleted.
An inverse-fit failure makes the corresponding baseline unavailable but does not remove
an otherwise eligible observation or its true label. No source simulation failed in the
actual export; software fixture tests executed the failure-preservation contract.

## Commands and API

```powershell
.venv\Scripts\arspec simulate build-m1-learning-dataset reports\pre_experiment_ar_i_m1_learning_dataset_v0.1.0 configs\datasets\ar_i_m1_learning_dataset_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-learning-dataset reports\pre_experiment_ar_i_m1_learning_dataset_v0.1.0
```

Existing output directories are never overwritten. Validation checks source/output hashes,
units, masks, labels and group isolation, and compares against arrays reassembled from
upstream records. It does not optimize or sample.

```python
from arspectwin.datasets.m1_learning import load_m1_learning_dataset

dataset = load_m1_learning_dataset(
    "reports/pre_experiment_ar_i_m1_learning_dataset_v0.1.0"
)
train = dataset.view("train")
validation = dataset.view("validation")
test = dataset.view("test")

assert train.spectra_counts.shape == (14, 804)
assert validation.targets_SI.shape == (2, 6)
assert test.targets_SI.shape == (4, 6)
# Inputs: spectra_counts, feature_mask, exposure_s. Labels: targets_SI.
# raw_spectra_counts preserves excluded values, not valid observations.
```

The bundle includes NPZ, a full-record CSV, source/output hash manifest, bilingual
Markdown summaries and offline pages. NIST ASD 5.12 snapshot version, access date,
content hash and pending human-review status are inherited. Its rights status remains
`unknown`; local derived arrays are excluded from releases.

## Checks and next step

Seven adapter tests were executed. The targeted adapter, operating-generation,
operating-recovery and simulation-demo run passed 29 tests. Ruff and module Mypy passed;
the actual export and model views were checked. The entire repository suite was not rerun.

Only excitation temperature, column density and intrinsic width vary in this bundle.
Continuum amplitude, response tilt and continuum slope are constant both globally and
in training; the manifest names these targets explicitly. This bundle cannot teach their
variation or establish credible six-parameter generalization accuracy.
Overall, M1 forward simulation, noisy observations, numerical inversion, display and the
learning-data interface are connected; no learning model has been trained.
Next expand the joint six-parameter sampling domain and noise repetitions using the same
truth/mask/group interface, then establish the first learned baseline and compare it
with numerical inversion on identical observations and masks.
