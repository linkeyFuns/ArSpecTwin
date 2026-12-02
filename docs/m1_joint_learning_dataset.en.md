# Direct learning interface for joint simulated observations

Date: 2026-10-01. Module: `arspectwin.datasets.m1_joint_learning`.

## Purpose and implementation

Export saved joint six-parameter CPU observations without first optimizing every spectrum.
Generating truth is not represented as a numerical inverse result. The existing
observation-plus-executed-baseline path remains available. Both paths share truth conversion,
physical-group isolation, pixel QC, eligibility and NumPy views, avoiding divergent unit/mask rules.

```mermaid
flowchart LR
    A[Joint case manifest and frozen splits] --> D[Observation assembly core]
    B[Raw counts, sigma, exposure and quality] --> D
    C[Fixed upstream candidate pixels and hashes] --> D
    D --> E[Retain all raw rows]
    E --> F[Eligible train, validation and test views]
    F -.next step.-> G[Simple learned baseline]
    B -.separate comparison.-> H[Numerical inversion]
```

This step generates no physical spectra/noise, fits no normalization, performs no parameter
optimization and trains no model. Candidate pixels come from the prior demo's fixed selection;
its selector is read, not its inverse estimates as labels. Learned prediction and numerical
comparison in the diagram are future work, not completed results here.

## Actual export inventory

The source is joint simulation `v0.1.1`, a presentation revision with identical numerical
arrays to `v0.1.0`. All 132 rows, 804 candidate pixels and six SI truth columns are stored.
Each row retains exposure, weights, QC, source status, physical group and original index.
Every present row has 804 usable candidate pixels.

| Split | Independent physical groups | Stored rows | Default noisy model view |
| --- | ---: | ---: | ---: |
| Train | 25 | 100 | 75 |
| Validation | 4 | 16 | 12 |
| Test | 4 | 16 | 12 |
| Total | 33 | 132 | 99 |

Thirty-three ideal references remain stored but are excluded from model views by default.
`include_noise_off` explicitly enables them; comparisons must state that policy change.
There are no current source-failed or insufficient-pixel rows; the implementation retains
such states and tests include deliberate algebraic failures. All six targets vary globally
and in training. This closes a coverage-contract gap, not proof that every parameter is
uniquely recoverable or meets an accuracy threshold. Ninety-nine noisy repeats are not
ninety-nine independent physical cases; there are thirty-three groups.

## Data and version contracts

| Array | Shape | Content |
| --- | --- | --- |
| spectra_counts / sigma_counts | (132,804) | Unnormalized observations and count weights |
| feature_mask / saturated_mask | (132,804) | Usability and saturation per observation |
| targets_SI | (132,6) | Generating truth: K, m⁻², m, W m⁻² sr⁻¹ m⁻¹, 1, 1 |
| source_truth_physical | (132,6) | Original API parameters; temperature explicitly in eV |
| exposure_s / eligible_for_model | (132,) | Known exposure and model eligibility |
| feature_pixel_indices / feature_wavelength_m | (804,) | Original pixel indices and wavelength coordinates |
| baseline_estimates_SI | (132,0,6) | Empty arm axis for unexecuted inverse comparisons, not zero estimates |

Truth comes from actual generating `case_records.truth_physical`, not recomputed ideal design
coordinates or fits. Temperature conversion uses recorded physical constants; excitation
temperature remains distinct from electron temperature. Effective features intersect fixed
selection, upstream usability, finite counts and finite positive sigma. Model views zero-fill
unusable count positions while returning masks and raw counts; these zeros are not measured darkness.

Format `1.1.0` adds `source_mode=joint_observations_without_recovery`,
`baseline_arm_order=[]` and per-row `baseline_status={}`. Existing `1.0.0` datasets,
two-arm numerical estimates and CLI remain readable without overwriting old results.
The common loader and validator recognize both versions. Consumers must inspect arm
inventory before accessing `baseline_estimates_SI[:,0,:]`.

File entry uses `source_binding=files_with_hashes`, binding export configuration, source
manifest/arrays, selector manifest/arrays and inherited provenance. The in-memory API uses
`in_memory_unbound`: internal contracts can be checked, but disk-source identity is not
established. This mode is primarily useful for software tests.

## Commands and API

From the repository root, with a nonexistent output directory:

```powershell
.venv\Scripts\arspec simulate build-m1-joint-learning-dataset reports\pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0 configs\datasets\ar_i_m1_joint_learning_dataset_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-learning-dataset reports\pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0
```

Configuration specifies only the source directory, ideal-reference switch and minimum usable
features; it does not separately list split membership. Assignments inherit from the source,
with repeated group-isolation checks, not outcome-dependent repartitioning. The minimum is
32 usable features by default. Failed/ineligible rows remain; filtering changes views only.

```python
from arspectwin.datasets.m1_learning import load_m1_learning_dataset

dataset = load_m1_learning_dataset(
    "reports/pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0"
)
train = dataset.view("train")
validation = dataset.view("validation")
test = dataset.view("test")

# train.spectra_counts: (75, 804), train.targets_SI: (75, 6)
# Use train.feature_mask and train.exposure_s alongside counts.
# train.raw_spectra_counts retains values before mask filling.
```

Loading validates saved results before returning independently copied view arrays. Checks
cover source/output hashes, axes/masks, truth units, groups, eligibility and frozen splits.
File-bound exports are reassembled from the original observations and selector: changing
data and recomputing output hashes still cannot bypass source agreement. None of these
checks calls spectrum generation, noise sampling, an optimizer or learning training.

## Executed checks

Thirty-nine targeted tests passed across direct export, legacy learning interface, joint
design, operating generation and recovery. Both dataset modules passed Mypy, targeted Ruff
passed, and actual export/view loading succeeded. The old thirty-row bundle passed compatibility
validation. No whole-repository suite was run. Output manifest SHA-256:
`d4855f0cff6f2e6ed7f745cccd567ddcbbc7e3edb900157d33a73f1a69ddeaf2`.

- [English data entry](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0/index.en.html)
- [Joint simulation guide](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/docs/m1_joint_design.en.md)

Artifacts contain local external-source identities and remain ignored local outputs, not
automatically released datasets. Export success does not change input human-review, rights
or physical-applicability boundaries.

## Next work

Train a simple reproducible baseline with counts, masks and exposure explicitly represented.
Fit scaling on train only, select on validation, then freeze before test evaluation. Report
per-target errors, hard cases and costs, retaining an independent numerical-comparison
interface. This is a small development batch; learned accuracy must come from executed
evaluation, not inferred from successful export.
