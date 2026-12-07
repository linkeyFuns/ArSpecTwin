# M1 development expansion and updated learning baselines

## 1. Purpose and outcome

The previous eight-condition evaluation exposed weak response-tilt and background-slope
recovery. This step adds development information while keeping the forward physics and
learning algorithms unchanged. It is not another computation of the old results.

Sixteen new same-domain source combinations and one control produced 68 observations.
The union retains 200 observations and 49 unique physical groups. Eligible training spectra
increased from 75 to 114. Old models, datasets and the evaluation snapshot were not overwritten.

On identical development test rows, the updated summary model's composite error decreased
from 0.437761 to 0.416113, approximately 4.95%. Response-tilt RMSE decreased by 11.63% and
background-slope RMSE by 2.82%, while excitation-temperature and column-scale errors grew.
The old combined model still has lower composite test error. No default model was changed.

## 2. Generation and physical scope

Existing CPU forward simulation and Sobol sampling were used. Design/noise/partition seeds
are `20261021`/`20261022`/`20261023`. New groups were assigned to train/validation/test as
12/2/2 before generation; the control belongs to training. Each case retains one ideal
spectrum and three independent noisy observations.

| Parameter | Sampling range | Distribution |
|---|---:|---|
| Excitation temperature, K | 13925.4217458601–20888.13261879015 | Linear |
| Upper-column scale, m⁻² | 5×10⁹–2×10¹⁰ | Log |
| Intrinsic Gaussian σ, m | 1.5×10⁻¹¹–4×10⁻¹¹ | Log |
| Source background, W m⁻² sr⁻¹ m⁻¹ | 1.5×10⁴–4.5×10⁴ | Log |
| Response-tilt fraction, 1 | −0.15–0.15 | Linear |
| Background-slope fraction, 1 | −0.25–0.35 | Linear |
| Exposure, s | 0.06–0.16 | Log |

The domain is identical to the original joint design. The same 8192-pixel generic OES
instrument, twelve Ar I lines and fixed 804-pixel selector are reused. No spectral extension
or new physical process was added. M1 excitation temperature is an effective population
parameter, not electron temperature. The legacy column-density API name denotes the M1
upper-column normalization, not a measured total argon density.

Before generation, all sixteen source vectors were checked against the original 33 groups
and reserved eight evaluation groups: no overlap. All seventeen CPU cases were ready and
all 68 observations sampled, without saturation or failure. Maximum coarse/fine relative
L2 was 0.000429571, below 0.001. There were 51 new noise draws: 48 novel-case and three
control draws; no per-spectrum inverse optimization.

## 3. Union and leakage prevention

```mermaid
flowchart LR
    A[Original development: 132 rows / 33 groups] --> C[Source-bound union schema 1.2]
    B[New batch: 68 rows / 17 cases] --> C
    C --> D[Train: 114 eligible rows / 37 groups]
    C --> E[Validation: 18 rows / 6 groups]
    C --> F[Test: 18 rows / 6 groups]
    H[Reserved evaluation: 8 groups] -. overlap deny-list only .-> C
```

| Split | Stored cases | Unique physical groups | Stored rows | Eligible noisy rows |
|---|---:|---:|---:|---:|
| train | 38 | 37 | 152 | 114 |
| validation | 6 | 6 | 24 | 18 |
| test | 6 | 6 | 24 | 18 |
| Total | 50 | 49 | 200 | 150 |

Raw counts, uncertainties, masks, truth, exposures, statuses and parent partitions are
preserved. No resampling, repartitioning or normalization fitting occurs during assembly.
All fifty ideal observations remain stored but model-ineligible. Each row retains its
parent dataset index, original case ID and original sample index.

The only allowed physical alias is the fixed control. Its six noisy rows from two batches
remain in training without deduplication or altered row-based training weights; these are
one physical group, not two. Other exact/near aliases, control aliases crossing partitions,
different wavelength axes or mismatched instrument/context hashes are rejected. Near-alias
tolerance is 10⁻¹² in maximum component distance normalized by original training scales.

Reserved evaluation vectors are used only as a deny-list, not their errors as selection
inputs. Their already-viewed results motivated this development step; future reuse would
not constitute another blind test. The present six test groups comprise four old development
test groups and two new groups and are explicitly development diagnosis.

## 4. Training and fixed-scale comparison

Algorithms, feature windows and regularization candidates are unchanged; only the training
dataset changes.

| Family | New candidate fits | Validation choice |
|---|---:|---|
| Pixel ridge | 5 | α=10 |
| Forty-summary ridge | 5 | α=10 |
| Branch/background ablation | 10; base reuses summary | base |

Scaling/imputation use training rows only; validation selects α and the ablation arm.
Ablation validation scores are base 0.374719, branch 0.381751 and branch_background
0.376370. These internally use the updated training scales, so they must not be directly
compared to historical old-model scores.

All six saved old/new models processed the same 200 input slots: each has 150 finite
predictions and fifty explicit exclusions, with zero failed or nonphysical estimates.
Warning-bearing predictions are 13/15 for old/new pixel, 31/29 for summary, and 48/29 for
old/new selected arms. QC warnings are not confidence intervals and were not removed to
improve scores.

The comparison uses one fixed denominator: standard deviations of the original 75 training
truth rows. Physical groups receive equal weight and their repeated rows equal within-group
weight. Metrics use common finite rows, with coverage retained separately. Validation and
test each have eighteen common rows in six physical groups.

| Family | Validation, old → new fixed-scale score | Test, old → new fixed-scale score |
|---|---:|---:|
| Pixel | 0.508342 → 0.484463 | 0.525904 → 0.527035 |
| Summary | 0.389162 → 0.374818 | 0.437761 → 0.416113 |
| Validation-selected ablation arm | 0.385063 → 0.374818 | 0.399991 → 0.416113 |

The last row compares old branch_background with new base, not a strict same-arm single-factor
data ablation. New base predictions equal new summary predictions; they are not independent
evidence of a second model improvement.

Updated summary versus old summary test RMSE, with negative percentages indicating improvement:

| Target | Old RMSE | New RMSE | Change |
|---|---:|---:|---:|
| Excitation temperature, K | 1120.12 | 1191.33 | +6.36% |
| Upper-column scale, m⁻² | 8.22513×10⁸ | 9.05285×10⁸ | +10.06% |
| Intrinsic σ, m | 2.44485×10⁻¹² | 2.18261×10⁻¹² | −10.73% |
| Source background, W m⁻² sr⁻¹ m⁻¹ | 1767.99 | 1376.39 | −22.15% |
| Response-tilt fraction, 1 | 0.0640287 | 0.0565824 | −11.63% |
| Background-slope fraction, 1 | 0.106706 | 0.103698 | −2.82% |

Summary improvement retains its composite direction through all six single-group deletions,
but the smallest margin is only 0.000741. Pixel and selected-arm old/new directions can
reverse. Small-sample deletion diagnostics are not statistical significance.

![Fixed-scale development test errors](../../reports/pre_experiment_ar_i_m1_expanded_comparison_v0.1.0/test-comparison.png)

## 5. Software, execution and artifacts

New `datasets.m1_merged_learning` implements source-bound union. The generic loader adds
only a schema-1.2 dispatch; old 1.0/1.1 numerical behavior remains unchanged.
New `learn.m1_expanded_comparison` reads saved predictions, verifies paired training dataset
identities and writes fixed-scale metrics, paired changes, deletion diagnostics and PNG/SVG.
Existing forward physics, summary features, model algorithms and evaluation protocol were
not modified.

Execute the following in order using this step's development/merged/expanded YAML files in
`configs/simulate`, `configs/datasets` and `configs/learn`. Existing outputs are refused;
reproduction requires new run identities/directories rather than deleting old artifacts.

```text
arspec simulate generate-m1-joint-design OUTPUT DESIGN_CONFIG
arspec simulate build-m1-joint-learning-dataset OUTPUT DATASET_CONFIG
arspec simulate merge-m1-learning-datasets OUTPUT MERGE_CONFIG
arspec simulate train-m1-ridge OUTPUT RIDGE_CONFIG
arspec simulate train-m1-summary-ridge OUTPUT SUMMARY_CONFIG
arspec simulate ablate-m1-branch-features OUTPUT BRANCH_CONFIG
arspec simulate predict-m1-saved OUTPUT PREDICTION_CONFIG
arspec simulate compare-m1-expanded-models OUTPUT COMPARISON_CONFIG
```

Local outputs:

- [Simulated spectra](../../reports/pre_experiment_ar_i_m1_development_expansion_v0.1.0/index.en.html).
- [Merged partitions](../../reports/pre_experiment_ar_i_m1_merged_learning_v0.1.0/index.en.html).
- [All predictions and QC](../../reports/pre_experiment_ar_i_m1_expanded_prediction_v0.1.0/index.en.html).
- [Detailed comparison](../../reports/pre_experiment_ar_i_m1_expanded_comparison_v0.1.0/expanded-comparison.en.md).

Arrays and local third-party-bound data remain outside release distribution. Existing NIST
ASD 5.12 snapshot provenance, access date and hashes are reused; no atomic, cross-section,
calibration or experimental data were added. Human provenance review remains pending.

The first merge output failed acceptance because Windows CSV reading translated line
endings. After fixing the reader, the union was reassembled. Failed output and bilingual
notes remain in `pre_experiment_ar_i_m1_merged_learning_failed_validation_v0.1.0`; this output
was not used for training. Validation reconstructs exact parent arrays, partitions and
reports and rejects count tampering even after output hashes are recomputed. No forward
simulation or training is performed during validation.

All sixty targeted tests passed, covering union, old dataset interfaces, three model families,
saved inference and evaluation arithmetic. New tests exercise retained controls, forbidden
cross-split aliases, nonreference overlap, axis mismatch and rehashed array/metric tampering.
The new modules were preceded by failing tests and repaired before acceptance.
Scoped Ruff and three-module Mypy passed. Generation, export, union, training, inference
and comparison were executed. Old datasets, models and the evaluation snapshot retain valid
scientific source hashes. This does not imply a whole-repository test run or replay of every
historical research step.
Read-only source, metric and report replay of the actual comparison artifact also passed,
without additional training, physical simulation or noise draws.

## 6. Overall progress and next step

The project now supports traceable multi-batch development unions, expanded training and
paired model diagnosis, beyond its original single-batch baseline. This is software/simulation
evidence, not final acceptance of experimental accuracy or real-plasma physics.

Next, connect these simulations and comparisons to the unified offline demonstration entry,
showing new-case spectra, old/new errors and per-spectrum parameter reports. Preserve old
snapshots rather than using repeated training/replay as a substitute for progress.
