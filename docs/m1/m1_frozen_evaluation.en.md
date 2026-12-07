# Frozen-model evaluation on new operating conditions

## Purpose and delivered capability

Earlier comparisons relied largely on a previously viewed development holdout. This study
freezes model files, parameter ranges, seeds, scales and evaluation rules before generating
new combinations. It asks how existing models behave on new same-domain conditions and
whether summary/branching model ranking is stable. No retraining or new default selection.

Added `m1_evaluation_protocol.py` and `m1_frozen_evaluation.py` for freezing and evaluation.
Existing physics, feature implementations and saved models remain unchanged.

```mermaid
flowchart TD
    M[Frozen models and original data lineage] --> P[Preregister identities and training scales]
    D[Eight new joint source vectors] --> P
    P --> U[Check no overlap with 33 previously viewed groups]
    U --> C[Existing CPU forward and coarse/fine QC]
    C --> O[36 observations: retain failed slots]
    O --> E[Exclude ideal and fixed references: request 24 rows]
    E --> F[Apply frozen models without fitting]
    F --> Q[Common finite rows, coverage and six-target errors]
    Q --> R[Delete one physical group at a time]
    R --> H[Report/log: do not rewrite previous selection]
```

## Preregistered settings

`protocol.json` and `protocol.sha256` were written before CPU generation, recording creation
time, source/model/weight identities and hashes of protocol, inference and CPU algorithms.
The reporting layout does not select models. Model and metric choices did not change after
observing outcomes.

| Item | Frozen setting |
|---|---|
| Domain | Same six source-parameter and exposure ranges as the original simulation assumptions |
| Design | Eight Sobol points, design seed 20261011 |
| Noise | Seed 20261012; three noisy observations plus one ideal per condition |
| Models | pixel_ridge, summary_ridge and explicit branch_background arm |
| Scales | Six target standard deviations from original training data, never new evaluation labels |
| Exclusions | Every ideal row and all fixed-reference replicates; stored but not ranked |
| Overlap | Maximum component difference normalized by frozen scales ≤ 1e-12; compare all old splits |
| Failures | Retain every slot; report individual finite coverage and common evaluable rows |
| Stability | Remove one physical group, recompute fixed metrics without fitting |

All eight source vectors are distinct and do not overlap any of the 33 previously viewed
conditions. Exposure/noise aliases are not independent physical groups. Instrument, atomic
snapshot, selected lines and forward assumptions are inherited. External source version,
access date and content hashes remain in nested provenance. No new external physical data;
existing rights/human-review limits remain, and local numerical artifacts are not release data.

For compatibility, the source generator still writes legacy train/validation/test fields and
assigns the fixed reference to train. Those fields do not govern this study: its protocol
marks **all eight novel joint cases evaluation-only**, with no training/selection on any of
them. The fixed reference is excluded because it overlaps the earlier training reference.

## Executed generation and results

Nine CPU cases were calculated: eight novel points plus a fixed reference, producing 36
8192-pixel observations. Of 27 new noise draws, 24 belong to novel cases and three to the
repeated control; not all 27 are independent new-condition evaluation. Nine ideal rows plus
three noisy reference rows make 12 exclusions, leaving 24 requested observations.

The inherited 180001/360001-point source grids yielded nine ready cases, no saturation or
model/sampling failures. Maximum final-pixel coarse/fine relative L2 was `0.000434616655`
(0.04346%), below 0.1%; this is discretization QC, not experimental validation.
Every model produced 24 finite estimates; common coverage is 24 rows/eight physical groups.
Failed and finite nonphysical estimates are zero. Warning-bearing predictions number 3/4/8;
warnings are not parameter uncertainty estimates.

| Model | Mean normalized RMSE | Excitation-temperature RMSE / K | Background-slope RMSE | Slope R² |
|---|---:|---:|---:|---:|
| Pixel ridge | 0.584015 | 1826.53 | 0.133851 | 0.407694 |
| Summary ridge | 0.480629 | 1472.94 | 0.110521 | 0.596177 |
| Branch/background | 0.482159 | 1502.81 | 0.107439 | 0.618384 |

Combined-arm background-amplitude RMSE is 1055.61 versus summary 1388.17; temperature,
column and response-tilt errors are slightly higher. It does not improve every target.
Response-tilt R² values are -0.257569/0.138402/0.036158, a remaining weakness.
New-condition slope R² exceeds that on the earlier holdout, but the models did not change:
different evaluated conditions and target variance cannot be presented as an algorithmic
improvement made during this step.

## Metrics and ranking interpretation

For common requested rows with finite predictions from every model, use G physical groups
and n_g accepted replicates per group:

$$
w_i=\frac{1}{G n_{g(i)}},\qquad
\mathrm{RMSE}_k=\sqrt{\sum_iw_i(\widehat\theta_{ik}-\theta_{ik})^2},\qquad
S=\frac{1}{6}\sum_{k=1}^6\frac{\mathrm{RMSE}_k}{s_k}.
$$

s_k is the frozen original training standard deviation. Six targets receive equal weight
across differing units; S is not an average relative percentage error. Temperature is
effective excitation temperature in kelvin, not electron temperature. Other SI target
definitions are in [the inference guide](m1_saved_prediction.en.md). R² uses the same group
weights and evaluated truth variance; zero-variance targets receive an explicit undefined value.

Failed predictions are never replaced by zero error. Common-finite ranking can depend on
successful coverage, so individual finite counts, source failures, requested/common rows and
groups remain visible. Finite nonphysical estimates remain in errors and are separately
flagged without clipping. Here all requested rows succeeded, so coverage differs between no models.

Summary's composite advantage over combined is only `0.001530`. Eight single-group deletions
favor summary six times and combined twice: their ordering is unstable. Both low-dimensional
models retain their composite advantage over pixel ridge in all eight deletions, but this
is small-batch sensitivity, not confidence intervals, statistical significance or universal
ranking. The earlier default model is unchanged. Once used to guide subsequent changes,
this batch becomes viewed development evidence; further independent evaluation requires
separately frozen, unseen conditions.

![Errors and group-deletion sensitivity](../../reports/pre_experiment_ar_i_m1_frozen_evaluation_v0.1.0/evaluation-summary.png)

The panels show six-target normalized errors, predicted versus configured slope and scores
after group deletion. Crossing low-dimensional curves expose ranking fragility; noise
replicates have not been counted as independent groups.

## Commands and artifacts

Three separate steps; existing protocol/results are never overwritten:

```powershell
.venv/Scripts/arspec simulate freeze-m1-evaluation reports/pre_experiment_ar_i_m1_frozen_evaluation_v0.1.0 configs/learn/ar_i_m1_frozen_evaluation_v0.1.0.yaml
.venv/Scripts/arspec simulate generate-m1-joint-design reports/pre_experiment_ar_i_m1_frozen_evaluation_v0.1.0/simulation configs/simulate/ar_i_m1_independent_design_v0.1.0.yaml
.venv/Scripts/arspec simulate evaluate-m1-frozen reports/pre_experiment_ar_i_m1_frozen_evaluation_v0.1.0
```

Read-only validation: `arspec simulate validate-m1-frozen-evaluation <evaluation-directory>`.
It generates no spectra/noise. Existing source observations can be evaluated without rerunning
CPU forwards. Changed protocols/sources are rejected; a new design needs a new version/directory,
not edits to old hashes.

| Output | Content |
|---|---|
| `protocol.json` / `protocol.sha256` | Pregeneration identities, values, models and rules |
| `simulation/` | Nine CPU cases, all 36 observation slots, QC and spectral figures |
| `evaluation.npz` | Truth, 36×3×6 predictions, requested/common masks and row metadata |
| `evaluation.csv` | All 108 observation/model slots, source statuses, exclusions, truth/estimates |
| `metrics.csv` | Six-target SI MAE/RMSE, normalized RMSE and R² |
| `evaluation-summary.png` / `.svg` | Error, slope and ranking-sensitivity figure |
| `index.zh.html` / `.en.html` | Separate bilingual offline entry points |
| `frozen-evaluation.zh.md` / `.en.md` | Executed-run summary |
| `frozen-evaluation.manifest.json` | Sources, coverage, ranking, deletions and all statuses |

Seven new tests plus saved-interface tests give 18 passing targeted tests. They cover overlap,
group weighting, common coverage, empty results, protocol changes, actual saved-source reporting
and rehashed prediction tampering. Ruff, two-module Mypy, actual CPU generation/evaluation
and read-only replay passed; not the whole repository suite. Arithmetic fixtures do not
represent fabricated atomic, calibration or experimental observations.

## Progress and next step

The simulation/learning/inference/offline-viewing path now includes preregistered new-condition
evaluation. This batch supports a composite advantage of low-dimensional models over pixel
ridge, not a stable ordering between summary and combined models.
Next, expand development-condition coverage and train a new baseline, targeting response-tilt
and background-slope errors. Preserve this protocol/models/evaluation as history; do not
overwrite them or continue calling these now-viewed conditions blind evidence.
